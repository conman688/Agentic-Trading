"""Append-only point-in-time bar store on Parquet files queried with DuckDB.

Layout under ``root/<dataset_id>``:

- ``parts/<seq>-<sha256 prefix>.parquet``: one immutable file per publication.
- ``manifests/<seq>.json``: canonical ``DatasetManifest`` listing every file
  published up to and including ``seq``.

Files are created with a hard link from a temporary name, so an existing part
or manifest is never overwritten. A manifest is written only after its part
file and hash exist. Readers pin a manifest, verify every file hash, and
select the last revision per bar with ``available_at_ts <= as_of_ts``.
Deletions and corporate-action adjustments are out of scope for this skeleton.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Sequence
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from trading_contracts import (
    UTC,
    DatasetManifest,
    EvidenceRef,
    Instrument,
    ManifestFile,
    MarketBar,
    canonical_wire,
    parse_wire,
    wire_sha256,
)

TIMESTAMP = pa.timestamp("us", tz="UTC")
# The contracts allow at most 12 fractional digits and 16 integer digits.
DECIMAL = pa.decimal128(38, 12)
PRICE_FIELDS = ("open", "high", "low", "close", "volume")
BAR_SCHEMA = pa.schema([
    ("publication_seq", pa.int64()),
    ("schema_version", pa.int64()),
    ("asset_class", pa.string()),
    ("calendar_days_per_year", pa.int64()),
    ("calendar_id", pa.string()),
    ("instrument_id", pa.string()),
    ("venue", pa.string()),
    ("symbol", pa.string()),
    ("quote_currency", pa.string()),
    ("bar_start_ts", TIMESTAMP),
    ("bar_end_ts", TIMESTAMP),
    ("source", pa.string()),
    ("revision", pa.string()),
    ("event_ts", TIMESTAMP),
    ("available_at_ts", TIMESTAMP),
    ("price_basis", pa.string()),
    ("adjustment_manifest", pa.string()),
    *[(name, DECIMAL) for name in PRICE_FIELDS],
])

SELECT_AS_OF = """
SELECT * EXCLUDE (publication_seq)
FROM read_parquet($files)
WHERE available_at_ts <= $as_of
QUALIFY row_number() OVER (
    PARTITION BY instrument_id, price_basis, bar_start_ts
    ORDER BY available_at_ts DESC, publication_seq DESC
) = 1
ORDER BY instrument_id, price_basis, bar_start_ts
"""


def _row(bar: MarketBar, seq: int) -> dict[str, object]:
    return {
        "publication_seq": seq,
        "schema_version": bar.schema_version,
        "asset_class": bar.asset_class,
        "calendar_days_per_year": bar.calendar_days_per_year,
        "calendar_id": bar.calendar_id,
        **bar.instrument.model_dump(exclude={"asset_class"}),
        "bar_start_ts": bar.bar_start_ts,
        "bar_end_ts": bar.bar_end_ts,
        **bar.source.model_dump(),
        "price_basis": bar.price_basis,
        "adjustment_manifest": bar.adjustment_manifest,
        **{name: getattr(bar, name) for name in PRICE_FIELDS},
    }


def _bar(row: dict[str, object], as_of_ts: datetime) -> MarketBar:
    return MarketBar(
        schema_version=row["schema_version"],
        as_of_ts=as_of_ts,
        asset_class=row["asset_class"],
        calendar_days_per_year=row["calendar_days_per_year"],
        calendar_id=row["calendar_id"],
        instrument=Instrument(
            instrument_id=row["instrument_id"], asset_class=row["asset_class"],
            venue=row["venue"], symbol=row["symbol"], quote_currency=row["quote_currency"],
        ),
        bar_start_ts=row["bar_start_ts"],
        bar_end_ts=row["bar_end_ts"],
        source=EvidenceRef(
            source=row["source"], revision=row["revision"],
            event_ts=row["event_ts"], available_at_ts=row["available_at_ts"],
        ),
        price_basis=row["price_basis"],
        adjustment_manifest=row["adjustment_manifest"],
        **{name: row[name] for name in PRICE_FIELDS},
    )


def _file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


class ParquetDuckDBStore:
    """Single-publisher ``StorageBackend`` for one bar dataset."""

    def __init__(
        self, root: Path, dataset_id: str,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.dataset_dir = Path(root).resolve() / dataset_id
        self.dataset_id = dataset_id
        self.clock = clock
        (self.dataset_dir / "parts").mkdir(parents=True, exist_ok=True)
        (self.dataset_dir / "manifests").mkdir(parents=True, exist_ok=True)

    def latest_manifest(self) -> DatasetManifest | None:
        names = sorted(p.name for p in (self.dataset_dir / "manifests").glob("*.json"))
        return self.load_manifest(int(names[-1].removesuffix(".json"))) if names else None

    def load_manifest(self, seq: int) -> DatasetManifest:
        raw = (self.dataset_dir / "manifests" / f"{seq:08d}.json").read_bytes()
        manifest = parse_wire(DatasetManifest, raw)
        if manifest.dataset_id != self.dataset_id or manifest.publication_seq != seq:
            raise ValueError("manifest does not match its dataset and sequence")
        return manifest

    def publish_bars(self, bars: Sequence[MarketBar]) -> DatasetManifest:
        if not bars:
            raise ValueError("a publication requires at least one bar")
        keys = [(b.instrument.instrument_id, b.price_basis, b.bar_start_ts) for b in bars]
        if len(set(keys)) != len(keys):
            raise ValueError("a publication may hold one revision per bar")
        parent = self.latest_manifest()
        seq = 1 if parent is None else parent.publication_seq + 1

        table = pa.Table.from_pylist([_row(bar, seq) for bar in bars], schema=BAR_SCHEMA)
        tmp = self._temp_path()
        pq.write_table(table, tmp)
        digest = _file_sha256(tmp)
        part = f"parts/{seq:08d}-{digest[:16]}.parquet"
        self._link_new(tmp, part, allow_identical=True)

        manifest = DatasetManifest(
            dataset_id=self.dataset_id,
            publication_seq=seq,
            published_at_ts=self.clock(),
            parent_manifest_sha256=None if parent is None else wire_sha256(parent),
            files=(*(() if parent is None else parent.files), ManifestFile(
                path=part, sha256=digest, row_count=table.num_rows, publication_seq=seq,
            )),
        )
        tmp = self._temp_path()
        tmp.write_bytes(canonical_wire(manifest))
        self._link_new(tmp, f"manifests/{seq:08d}.json")
        return manifest

    def read_bars(self, manifest: DatasetManifest, as_of_ts: datetime) -> tuple[MarketBar, ...]:
        if manifest.dataset_id != self.dataset_id:
            raise ValueError("manifest belongs to another dataset")
        if wire_sha256(self.load_manifest(manifest.publication_seq)) != wire_sha256(manifest):
            raise ValueError("manifest differs from the published manifest")
        paths = []
        for item in manifest.files:
            path = self._resolve(item.path)
            if _file_sha256(path) != item.sha256:
                raise ValueError(f"file hash mismatch: {item.path}")
            paths.append(str(path))
        with duckdb.connect() as con:
            con.execute("SET TimeZone = 'UTC'")
            cursor = con.execute(SELECT_AS_OF, {"files": paths, "as_of": as_of_ts})
            columns = [column[0] for column in cursor.description]
            rows = [dict(zip(columns, values, strict=True)) for values in cursor.fetchall()]
        return tuple(_bar(row, as_of_ts) for row in rows)

    def _temp_path(self) -> Path:
        fd, name = tempfile.mkstemp(dir=self.dataset_dir, prefix=".tmp-")
        os.close(fd)
        return Path(name)

    def _resolve(self, relative: str) -> Path:
        path = (self.dataset_dir / relative).resolve()
        if not path.is_relative_to(self.dataset_dir):
            raise ValueError(f"path escapes the dataset: {relative}")
        return path

    def _link_new(self, tmp: Path, relative: str, allow_identical: bool = False) -> None:
        target = self._resolve(relative)
        try:
            os.link(tmp, target)
        except FileExistsError:
            # A retried publication may find its own content-addressed part.
            if not (allow_identical and _file_sha256(target) == _file_sha256(tmp)):
                raise
        finally:
            tmp.unlink()
