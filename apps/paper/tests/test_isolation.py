"""The trusted paper process must not load research or quant packages."""

import importlib.metadata as metadata

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

FORBIDDEN = {
    "alpaca-mcp-server", "arcticdb", "ccxt", "duckdb", "fastmcp", "langextract",
    "mcp", "mcp-toolbox", "numba", "openbb", "pyarrow", "vectorbt",
}


def runtime_closure(root: str) -> set[str]:
    seen: set[str] = set()
    pending = [root]
    while pending:
        name = canonicalize_name(pending.pop())
        if name in seen:
            continue
        seen.add(name)
        for text in metadata.requires(name) or []:
            requirement = Requirement(text)
            if requirement.marker is None or requirement.marker.evaluate({"extra": ""}):
                pending.append(requirement.name)
    return seen


def test_direct_dependencies():
    names = {canonicalize_name(Requirement(r).name) for r in metadata.requires("trading-paper")}
    assert names == {"trading-contracts", "alpaca-py"}


def test_runtime_closure_excludes_research_packages():
    closure = runtime_closure("trading-paper")
    assert {"trading-contracts", "alpaca-py", "pydantic"} <= closure
    assert not closure & FORBIDDEN


@pytest.mark.parametrize("name", sorted(FORBIDDEN))
def test_forbidden_package_not_installed(name):
    with pytest.raises(metadata.PackageNotFoundError):
        metadata.distribution(name)


def test_imports():
    import alpaca.trading  # noqa: F401
    import trading_contracts  # noqa: F401
    import trading_paper  # noqa: F401
