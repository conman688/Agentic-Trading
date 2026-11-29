"""Point-in-time manifest schemas and the data adapter and storage protocols.

A dataset is published as append-only Parquet files. Each publication writes
one immutable manifest that lists every file published so far, so a consumer
that pins a manifest sees a fixed, hash-verified set of revisions.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Protocol, Self, runtime_checkable

from pydantic import Field, model_validator

from .wire import Count, Digest, Id, Instrument, MarketBar, Ts, WireModel

PublicationSeq = Annotated[int, Field(ge=1)]


class ManifestFile(WireModel):
    path: Id
    sha256: Digest
    row_count: Count
    publication_seq: PublicationSeq

    @model_validator(mode="after")
    def check_path(self) -> Self:
        if any(part in {"", ".", ".."} for part in self.path.split("/")):
            raise ValueError("manifest paths must be relative and normalized")
        return self


class DatasetManifest(WireModel):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    dataset_id: Id
    publication_seq: PublicationSeq
    published_at_ts: Ts
    parent_manifest_sha256: Digest | None
    files: Annotated[tuple[ManifestFile, ...], Field(min_length=1, max_length=100_000)]

    @model_validator(mode="after")
    def check_chain(self) -> Self:
        if (self.parent_manifest_sha256 is None) != (self.publication_seq == 1):
            raise ValueError("only the first publication has no parent manifest")
        seqs = [item.publication_seq for item in self.files]
        if seqs != sorted(seqs) or seqs[-1] != self.publication_seq:
            raise ValueError("files must be ordered and end with this publication")
        if len({item.path for item in self.files}) != len(self.files):
            raise ValueError("manifest file paths must be unique")
        return self


@runtime_checkable
class MarketDataAdapter(Protocol):
    """Source of closed bars that were available at ``as_of_ts``."""

    def fetch_bars(
        self, instrument: Instrument, start_ts: Ts, end_ts: Ts, as_of_ts: Ts
    ) -> Sequence[MarketBar]: ...


@runtime_checkable
class StorageBackend(Protocol):
    """Append-only point-in-time bar store."""

    def publish_bars(self, bars: Sequence[MarketBar]) -> DatasetManifest: ...

    def read_bars(self, manifest: DatasetManifest, as_of_ts: Ts) -> tuple[MarketBar, ...]:
        """Return the last revision per bar with ``available_at_ts <= as_of_ts``."""
        ...
