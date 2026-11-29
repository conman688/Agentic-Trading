import asyncio
import json
from importlib.resources import files

import pytest
from alpaca_mcp_server.server import build_server
from alpaca_mcp_server.tool_registry import TOOL_NAMES
from fastmcp.exceptions import NotFoundError
from trading_research_mcp.registry import (
    BROKERAGE_KEY_VARS,
    READ_ONLY_TOOLS,
    build_read_only_server,
)

WRITE_TOKENS = {
    "place", "cancel", "close", "replace", "create", "update", "delete", "add", "remove",
    "exercise", "order", "orders", "position", "positions", "account", "watchlist", "locate",
}


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for name in BROKERAGE_KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("ALPACA_TOOLSETS", raising=False)


def tool_names(server) -> set[str]:
    return {tool.name for tool in asyncio.run(server.list_tools())}


def http_methods() -> dict[str, str]:
    methods = {}
    for spec in ("trading-api.json", "market-data-api.json"):
        doc = json.loads(files("alpaca_mcp_server").joinpath("specs", spec).read_text())
        for path_item in doc["paths"].values():
            for method, op in path_item.items():
                if isinstance(op, dict) and "operationId" in op:
                    methods[op["operationId"]] = method.upper()
    return methods


def test_exposed_tools_equal_allowlist():
    assert tool_names(build_read_only_server()) == READ_ONLY_TOOLS


def test_allowlist_has_no_write_tools():
    assert not [name for name in READ_ONLY_TOOLS if WRITE_TOKENS & set(name.split("_"))]


def test_upstream_write_tools_are_hidden():
    upstream = tool_names(build_server())
    assert {"place_stock_order", "cancel_all_orders", "close_all_positions"} <= upstream
    assert READ_ONLY_TOOLS <= upstream
    assert not tool_names(build_read_only_server()) & {"place_stock_order", "cancel_all_orders"}


def test_every_allowed_tool_is_read_only():
    server = build_read_only_server()
    by_name = {tool.name: tool for tool in asyncio.run(server.list_tools())}
    ops = {name: op for op, name in TOOL_NAMES.items()}
    methods = http_methods()
    for name in READ_ONLY_TOOLS:
        hint = by_name[name].annotations and by_name[name].annotations.readOnlyHint
        assert hint is True or methods[ops[name]] == "GET", name


def test_hidden_order_tool_cannot_be_called():
    server = build_read_only_server()
    for name in ("place_stock_order", "cancel_all_orders", "get_account_info"):
        with pytest.raises(NotFoundError):
            asyncio.run(server.call_tool(name, {}))


def test_refuses_brokerage_keys(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "x")
    with pytest.raises(RuntimeError, match="brokerage keys"):
        build_read_only_server()
