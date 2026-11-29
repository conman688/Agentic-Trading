import pytest
from pydantic import ValidationError
from trading_contracts import DatasetManifest, ManifestFile, canonical_wire, parse_wire

from .conftest import T0, digest


def file(seq: int, path: str | None = None) -> ManifestFile:
    return ManifestFile(path=path or f"parts/{seq:08d}.parquet", sha256=digest(str(seq)),
                        row_count=3, publication_seq=seq)


def manifest(seq: int, files, parent=None) -> DatasetManifest:
    return DatasetManifest(dataset_id="us_equity.daily", publication_seq=seq,
                           published_at_ts=T0, parent_manifest_sha256=parent, files=files)


def test_manifest_round_trip():
    second = manifest(2, (file(1), file(2)), parent=digest("m1"))
    assert parse_wire(DatasetManifest, canonical_wire(second)) == second


@pytest.mark.parametrize(("seq", "files", "parent", "message"), [
    (1, (file(1),), digest("m0"), "no parent"),
    (2, (file(1), file(2)), None, "no parent"),
    (2, (file(2), file(1)), digest("m1"), "ordered"),
    (2, (file(1),), digest("m1"), "end with this publication"),
    (2, (file(1, "parts/a"), file(2, "parts/a")), digest("m1"), "unique"),
])
def test_manifest_chain_rules(seq, files, parent, message):
    with pytest.raises(ValidationError, match=message):
        manifest(seq, files, parent)


@pytest.mark.parametrize("path", ["parts/../../etc/passwd", "parts//x", "parts/./x"])
def test_manifest_path_must_be_normalized(path):
    with pytest.raises(ValidationError, match="relative and normalized"):
        file(1, path)
