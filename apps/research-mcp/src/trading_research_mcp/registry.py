"""Static read-only tool registry for the research MCP process.

The upstream Alpaca MCP server registers order, position, account, and
watchlist write tools. The research process builds it with market-data
toolsets only, then hides every tool outside ``READ_ONLY_TOOLS``. Research
agents run without brokerage keys, so the process refuses to start if any
are present.
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from alpaca_mcp_server.server import build_server
from fastmcp import FastMCP
from fastmcp.server.transforms.visibility import Visibility

RESEARCH_TOOLSETS = ("assets", "corporate-actions", "crypto-data", "news", "stock-data")

READ_ONLY_TOOLS = frozenset({
    "get_all_assets",
    "get_asset",
    "get_calendar",
    "get_clock",
    "get_corporate_action_announcement",
    "get_corporate_action_announcements",
    "get_corporate_actions",
    "get_crypto_bars",
    "get_crypto_latest_bar",
    "get_crypto_latest_orderbook",
    "get_crypto_latest_quote",
    "get_crypto_latest_trade",
    "get_crypto_quotes",
    "get_crypto_snapshot",
    "get_crypto_trades",
    "get_market_movers",
    "get_most_active_stocks",
    "get_news",
    "get_stock_bars",
    "get_stock_latest_bar",
    "get_stock_latest_quote",
    "get_stock_latest_trade",
    "get_stock_quotes",
    "get_stock_snapshot",
    "get_stock_trades",
})

BROKERAGE_KEY_VARS = ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")


@contextmanager
def _environment(values: Mapping[str, str]) -> Iterator[None]:
    saved = {name: os.environ.get(name) for name in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def build_read_only_server() -> FastMCP:
    """Build the Alpaca MCP server restricted to ``READ_ONLY_TOOLS``."""
    present = [name for name in BROKERAGE_KEY_VARS if os.environ.get(name)]
    if present:
        raise RuntimeError(f"research process must not hold brokerage keys: {present}")
    with _environment({"ALPACA_TOOLSETS": ",".join(RESEARCH_TOOLSETS),
                       "ALPACA_PAPER_TRADE": "true"}):
        server = build_server()
    server.add_transform(Visibility(False, match_all=True))
    server.add_transform(Visibility(True, names=set(READ_ONLY_TOOLS), components={"tool"}))
    return server
