"""Tool registries for the public research server and the private collector.

``build_research_server`` is the only interface research agents see. It
registers six static handlers that read session-bound PIT data through a
``ResearchDataProvider`` and never touch ``alpaca_mcp_server``.

``build_collector_worker`` wraps the upstream Alpaca MCP server for the
private Data Collector. It enables only market-data toolsets and hides every
tool outside ``COLLECTOR_TOOLS``. Agents have no channel to this worker.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from fastmcp import FastMCP
from fastmcp.tools import Tool, ToolResult
from mcp.types import ToolAnnotations
from pydantic.json_schema import SkipJsonSchema
from trading_contracts import MAX_WIRE_BYTES, WireModel, canonical_wire, parse_wire

from .schemas import (
    CorporateActions,
    CorporateActionsRequest,
    DailyBars,
    DailyBarsRequest,
    MarketCalendarRequest,
    PaperSnapshotRequest,
    ResearchDataProvider,
    SessionScope,
    UniverseSnapshotRequest,
)

BROKERAGE_KEY_VARS = ("ALPACA_API_KEY", "ALPACA_SECRET_KEY")

RESEARCH_TOOLS = frozenset({
    "get_daily_bars",
    "get_universe_snapshot",
    "get_market_calendar",
    "get_corporate_actions",
    "get_paper_account_summary",
    "get_paper_positions",
})

COLLECTOR_TOOLSETS = ("stock-data", "crypto-data", "corporate-actions")
COLLECTOR_TOOLS = frozenset({"get_stock_bars", "get_crypto_bars", "get_corporate_actions"})

READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


class ResearchToolError(Exception):
    """A refusal returned to the caller as a structured tool error."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _unavailable(detail: str) -> ResearchToolError:
    return ResearchToolError("data_unavailable", detail)


class StaticTool(Tool):
    """Tool whose arguments must parse as a strict ``WireModel`` request."""

    request_model: SkipJsonSchema[type[WireModel]]
    handler: SkipJsonSchema[Callable[[Any], WireModel]]

    async def run(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            try:
                raw = json.dumps(arguments, allow_nan=False).encode()
                request = parse_wire(self.request_model, raw)
            except (TypeError, ValueError) as error:
                raise ResearchToolError("invalid_arguments", str(error)) from error
            body = canonical_wire(self.handler(request))
            if len(body) > MAX_WIRE_BYTES:
                raise _unavailable("response exceeds the size limit; narrow the request")
        except ResearchToolError as error:
            payload = {"error": error.code, "detail": error.detail}
            return ToolResult(content=json.dumps(payload), structured_content=payload,
                              is_error=True)
        return ToolResult(content=body.decode(), structured_content=json.loads(body))


def _refuse_brokerage_keys() -> None:
    present = [name for name in BROKERAGE_KEY_VARS if name in os.environ]
    if present:
        raise RuntimeError(f"research process must not hold brokerage keys: {present}")


def build_research_server(provider: ResearchDataProvider, session: SessionScope) -> FastMCP:
    """Build the public research server with only the six static PIT handlers."""
    _refuse_brokerage_keys()
    scoped = frozenset(session.instrument_ids)

    def check_scope(as_of_ts, instrument_ids=()) -> None:
        if as_of_ts > session.max_as_of_ts:
            raise ResearchToolError("out_of_scope", "as_of_ts exceeds the session cutoff")
        if not scoped.issuperset(instrument_ids):
            raise ResearchToolError("out_of_scope", "instrument_ids outside the session scope")

    def paper_account(as_of_ts) -> str:
        check_scope(as_of_ts)
        if session.paper_account_id is None:
            raise _unavailable("session has no paper account scope")
        return session.paper_account_id

    def get_daily_bars(request: DailyBarsRequest) -> DailyBars:
        check_scope(request.as_of_ts, request.instrument_ids)
        bars = provider.daily_bars(request)
        if bars is None:
            raise _unavailable("daily bars")
        for bar in bars:
            if (bar.instrument.instrument_id not in request.instrument_ids
                    or bar.bar_start_ts < request.start_ts
                    or bar.bar_end_ts > request.end_ts
                    or bar.source.available_at_ts > request.as_of_ts):
                raise _unavailable("provider returned a bar outside the request bounds")
        return DailyBars(as_of_ts=request.as_of_ts, bars=tuple(bars))

    def get_universe_snapshot(request: UniverseSnapshotRequest):
        check_scope(request.as_of_ts)
        snapshot = provider.universe_snapshot(request)
        if snapshot is None:
            raise _unavailable("universe snapshot")
        if (snapshot.asset_class != request.asset_class
                or snapshot.effective_at_ts > request.effective_at_ts
                or snapshot.source.available_at_ts > request.as_of_ts):
            raise _unavailable("provider returned a snapshot outside the request bounds")
        return snapshot

    def get_market_calendar(request: MarketCalendarRequest):
        check_scope(request.as_of_ts)
        calendar = provider.market_calendar(request)
        if calendar is None:
            raise _unavailable("market calendar")
        if (calendar.calendar_id != request.calendar_id
                or calendar.source.available_at_ts > request.as_of_ts
                or any(not request.start_date <= item.session_date <= request.end_date
                       for item in calendar.sessions)):
            raise _unavailable("provider returned a calendar outside the request bounds")
        return calendar

    def get_corporate_actions(request: CorporateActionsRequest) -> CorporateActions:
        check_scope(request.as_of_ts, request.instrument_ids)
        actions = provider.corporate_actions(request)
        if actions is None:
            raise _unavailable("corporate actions")
        for action in actions:
            if (action.instrument_id not in request.instrument_ids
                    or not request.start_date <= action.ex_date <= request.end_date
                    or action.source.available_at_ts > request.as_of_ts):
                raise _unavailable("provider returned an action outside the request bounds")
        return CorporateActions(as_of_ts=request.as_of_ts, actions=tuple(actions))

    def get_paper_account_summary(request: PaperSnapshotRequest):
        account_id = paper_account(request.as_of_ts)
        summary = provider.paper_account_summary(account_id, request.as_of_ts)
        if summary is None:
            raise _unavailable("paper account summary")
        if summary.account_id != account_id or summary.available_at_ts > request.as_of_ts:
            raise _unavailable("provider returned an account snapshot outside the scope")
        return summary

    def get_paper_positions(request: PaperSnapshotRequest):
        account_id = paper_account(request.as_of_ts)
        positions = provider.paper_positions(account_id, request.as_of_ts)
        if positions is None:
            raise _unavailable("paper positions")
        if positions.account_id != account_id or positions.available_at_ts > request.as_of_ts:
            raise _unavailable("provider returned a positions snapshot outside the scope")
        return positions

    handlers = (
        (get_daily_bars, DailyBarsRequest,
         "Final daily bars available at as_of_ts for up to 25 scoped instruments."),
        (get_universe_snapshot, UniverseSnapshotRequest,
         "Recorded universe membership effective and known at the cutoff."),
        (get_market_calendar, MarketCalendarRequest,
         "Pinned market calendar sessions published by the cutoff."),
        (get_corporate_actions, CorporateActionsRequest,
         "Typed corporate action records published by the cutoff."),
        (get_paper_account_summary, PaperSnapshotRequest,
         "Sanitized paper account totals for the session account."),
        (get_paper_positions, PaperSnapshotRequest,
         "Sanitized paper position quantities for the session account."),
    )
    server = FastMCP(name="trading-research")
    for handler, model, description in handlers:
        server.add_tool(StaticTool(
            name=handler.__name__, description=description, annotations=READ_ONLY,
            parameters=model.model_json_schema(), request_model=model, handler=handler,
        ))
    return server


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


def build_collector_worker() -> FastMCP:
    """Build the private collector worker restricted to ``COLLECTOR_TOOLS``."""
    from alpaca_mcp_server.server import build_server
    from fastmcp.server.transforms.visibility import Visibility

    with _environment({"ALPACA_TOOLSETS": ",".join(COLLECTOR_TOOLSETS),
                       "ALPACA_PAPER_TRADE": "true"}):
        server = build_server()
    server.add_transform(Visibility(False, match_all=True))
    server.add_transform(Visibility(True, names=set(COLLECTOR_TOOLS), components={"tool"}))
    return server
