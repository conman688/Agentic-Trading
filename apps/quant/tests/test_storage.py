from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256

import pytest
from trading_contracts import (
    UTC,
    EvidenceRef,
    Instrument,
    MarketBar,
    MarketDataAdapter,
    StorageBackend,
    canonical_wire,
)
from trading_quant.storage import ParquetDuckDBStore

AAPL = Instrument(instrument_id="alpaca:us_equity:AAPL", asset_class="us_equity",
                  venue="XNAS", symbol="AAPL", quote_currency="USD")
BAR_START = datetime(2026, 11, 2, 14, 30, tzinfo=UTC)
BAR_END = datetime(2026, 11, 2, 21, 0, 0, 123456, tzinfo=UTC)
FIRST_SEEN = BAR_END + timedelta(minutes=5)
REVISED = BAR_END + timedelta(hours=12)


def bar(close: str, available_at: datetime, revision: bytes, start=BAR_START, end=BAR_END):
    return MarketBar(
        as_of_ts=available_at, asset_class="us_equity", calendar_days_per_year=252,
        calendar_id="XNYS", instrument=AAPL, bar_start_ts=start, bar_end_ts=end,
        source=EvidenceRef(source="alpaca.sip", revision=sha256(revision).hexdigest(),
                           event_ts=end, available_at_ts=available_at),
        price_basis="raw", open=Decimal("187.000000000001"), high=Decimal("190.5"),
        low=Decimal("186.25"), close=Decimal(close),
        volume=Decimal("999999999999999.999999999999"),
    )


class FixtureAdapter:
    def __init__(self, bars: Sequence[MarketBar]) -> None:
        self.bars = bars

    def fetch_bars(self, instrument, start_ts, end_ts, as_of_ts):
        return [b for b in self.bars if b.instrument == instrument
                and start_ts <= b.bar_start_ts and b.bar_end_ts <= end_ts
                and b.source.available_at_ts <= as_of_ts]


def at(cutoff: datetime, original: MarketBar) -> bytes:
    return canonical_wire(original.model_copy(update={"as_of_ts": cutoff}))


@pytest.fixture
def store(tmp_path):
    clock = iter(datetime(2026, 11, 3, h, tzinfo=UTC) for h in range(24))
    return ParquetDuckDBStore(tmp_path, "us_equity.daily", clock=lambda: next(clock))


def test_protocols(store):
    assert isinstance(store, StorageBackend)
    assert isinstance(FixtureAdapter([]), MarketDataAdapter)


def test_late_revision_round_trip(store):
    v1 = bar("189.123456789012", FIRST_SEEN, b"v1")
    v2 = bar("189.5", REVISED, b"v2")
    adapter = FixtureAdapter([v1, v2])
    m1 = store.publish_bars(adapter.fetch_bars(AAPL, BAR_START, BAR_END, FIRST_SEEN))
    m2 = store.publish_bars([v2])
    assert m2.parent_manifest_sha256 is not None and len(m2.files) == 2

    assert store.read_bars(m2, FIRST_SEEN - timedelta(microseconds=1)) == ()
    between = REVISED - timedelta(microseconds=1)
    assert [canonical_wire(b) for b in store.read_bars(m2, between)] == [at(between, v1)]
    later = REVISED + timedelta(days=1)
    assert [canonical_wire(b) for b in store.read_bars(m2, later)] == [at(later, v2)]
    # A pinned older manifest never sees later publications.
    assert [canonical_wire(b) for b in store.read_bars(m1, later)] == [at(later, v1)]


def test_timestamp_and_decimal_fidelity(store):
    original = bar("189.123456789012", FIRST_SEEN, b"v1")
    manifest = store.publish_bars([original])
    (read,) = store.read_bars(manifest, FIRST_SEEN)
    assert read.bar_end_ts == BAR_END and read.bar_end_ts.utcoffset() == timedelta(0)
    assert read.close == Decimal("189.123456789012")
    assert read.volume == Decimal("999999999999999.999999999999")
    assert canonical_wire(read) == canonical_wire(original)


def test_multiple_bars_sorted(store):
    next_start = BAR_START + timedelta(days=1)
    next_end = BAR_END + timedelta(days=1)
    late = bar("190", next_end + timedelta(minutes=1), b"d2", next_start, next_end)
    early = bar("189", FIRST_SEEN, b"d1")
    manifest = store.publish_bars([late, early])
    read = store.read_bars(manifest, next_end + timedelta(hours=1))
    assert [b.bar_start_ts for b in read] == [BAR_START, next_start]


def test_tampered_file_is_rejected(store):
    manifest = store.publish_bars([bar("189", FIRST_SEEN, b"v1")])
    part = store.dataset_dir / manifest.files[0].path
    part.chmod(0o644)
    part.write_bytes(part.read_bytes() + b"x")
    with pytest.raises(ValueError, match="hash mismatch"):
        store.read_bars(manifest, REVISED)


def test_forged_manifest_is_rejected(store):
    manifest = store.publish_bars([bar("189", FIRST_SEEN, b"v1")])
    forged = manifest.model_copy(update={"published_at_ts": REVISED})
    with pytest.raises(ValueError, match="differs"):
        store.read_bars(forged, REVISED)


def test_manifest_is_append_only(store):
    manifest = store.publish_bars([bar("189", FIRST_SEEN, b"v1")])
    with pytest.raises(FileExistsError):
        store._link_new(store._temp_path(), f"manifests/{manifest.publication_seq:08d}.json")
    assert store.load_manifest(1) == manifest


def test_duplicate_bar_in_one_publication_is_rejected(store):
    with pytest.raises(ValueError, match="one revision per bar"):
        store.publish_bars([bar("189", FIRST_SEEN, b"a"), bar("190", REVISED, b"b")])
