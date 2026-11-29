import asyncio
import json
from datetime import date
from importlib.resources import files

import pytest
from alpaca_mcp_server.server import build_server
from alpaca_mcp_server.tool_registry import TOOL_NAMES
from fastmcp import Client
from fastmcp.exceptions import NotFoundError
from trading_contracts import EvidenceRef, Instrument, MarketBar, UniverseSnapshot
from trading_research_mcp.registry import (
    BROKERAGE_KEY_VARS,
    COLLECTOR_TOOLS,
    RESEARCH_TOOLS,
    build_collector_worker,
    build_research_server,
)
from trading_research_mcp.schemas import (
    CalendarSession,
    CorporateAction,
    MarketCalendar,
    PaperAccountSummary,
    PaperPosition,
    PaperPositions,
    SessionScope,
)

DIGEST = "a" * 64
AS_OF = "2026-01-10T00:00:00Z"
AAPL = Instrument(instrument_id="AAPL", asset_class="us_equity", venue="XNAS", symbol="AAPL",
                  quote_currency="USD")
SOURCE = EvidenceRef(source="alpaca", revision=DIGEST, event_ts="2026-01-06T21:00:00Z",
                     available_at_ts="2026-01-06T22:00:00Z")
BAR = MarketBar(
    as_of_ts="2026-01-06T22:00:00Z", asset_class="us_equity", calendar_days_per_year=252,
    calendar_id="XNYS", instrument=AAPL, bar_start_ts="2026-01-06T14:30:00Z",
    bar_end_ts="2026-01-06T21:00:00Z", source=SOURCE, price_basis="raw",
    open="10", high="12", low="9", close="11", volume="1000",
)
SCOPE = SessionScope(session_id="s1", max_as_of_ts=AS_OF, instrument_ids=("AAPL", "MSFT"))
PAPER_SCOPE = SessionScope(session_id="s2", max_as_of_ts=AS_OF, instrument_ids=("AAPL",),
                           paper_account_id="paper-1")
SNAPSHOT_TIMES = {"observed_at_ts": "2026-01-06T21:00:00Z",
                  "available_at_ts": "2026-01-06T22:00:00Z"}

WRITE_TOKENS = {
    "place", "cancel", "close", "replace", "create", "update", "delete", "add", "remove",
    "exercise", "order", "orders", "position", "positions", "account", "watchlist", "locate",
}


class Provider:
    def daily_bars(self, request):
        return [BAR]

    def universe_snapshot(self, request):
        return UniverseSnapshot(
            as_of_ts=request.as_of_ts, asset_class="us_equity", calendar_days_per_year=252,
            calendar_id="XNYS", snapshot_id=DIGEST, dataset_manifest=DIGEST,
            selection_rule_hash=DIGEST, effective_at_ts="2026-01-02T00:00:00Z",
            source=SOURCE, constituents=(AAPL,),
        )

    def market_calendar(self, request):
        return MarketCalendar(calendar_id="XNYS", source=SOURCE, sessions=(CalendarSession(
            session_date=date(2026, 1, 6), open_ts="2026-01-06T14:30:00Z",
            close_ts="2026-01-06T21:00:00Z"),))

    def corporate_actions(self, request):
        return [CorporateAction(action_id="ca-1", instrument_id="AAPL", action_type="forward_split",
                                ex_date=date(2026, 1, 7), old_rate="1", new_rate="4",
                                source=SOURCE)]

    def paper_account_summary(self, account_id, as_of_ts):
        return PaperAccountSummary(account_id=account_id, snapshot_version=3, currency="USD",
                                   nav="100000", cash="90000", gross_exposure="10000",
                                   net_exposure="10000", **SNAPSHOT_TIMES)

    def paper_positions(self, account_id, as_of_ts):
        return PaperPositions(account_id=account_id, snapshot_version=3, positions=(
            PaperPosition(instrument_id="AAPL", quantity="10", market_value="1100"),),
            **SNAPSHOT_TIMES)


class EmptyProvider:
    def __getattr__(self, name):
        return lambda *args: None


VALID_CALLS = {
    "get_daily_bars": {"as_of_ts": AS_OF, "instrument_ids": ["AAPL"],
                       "start_ts": "2026-01-01T00:00:00Z", "end_ts": "2026-01-09T00:00:00Z"},
    "get_universe_snapshot": {"as_of_ts": AS_OF, "asset_class": "us_equity",
                              "effective_at_ts": "2026-01-09T00:00:00Z"},
    "get_market_calendar": {"as_of_ts": AS_OF, "calendar_id": "XNYS",
                            "start_date": "2026-01-01", "end_date": "2026-01-31"},
    "get_corporate_actions": {"as_of_ts": AS_OF, "instrument_ids": ["AAPL"],
                              "start_date": "2026-01-01", "end_date": "2026-01-31"},
    "get_paper_account_summary": {"as_of_ts": AS_OF},
    "get_paper_positions": {"as_of_ts": AS_OF},
}


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for name in BROKERAGE_KEY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("ALPACA_TOOLSETS", raising=False)


def tool_names(server) -> set[str]:
    return {tool.name for tool in asyncio.run(server.list_tools())}


def call(server, name, arguments):
    return asyncio.run(server.call_tool(name, arguments))


def error_code(result):
    assert result.is_error
    return result.structured_content["error"]


def research(provider=None, scope=PAPER_SCOPE):
    return build_research_server(provider or Provider(), scope)


# Public research server


def test_research_lists_only_static_tools():
    assert RESEARCH_TOOLS == set(VALID_CALLS)
    assert tool_names(research()) == RESEARCH_TOOLS


def test_research_tools_are_read_only_and_closed():
    for tool in asyncio.run(research().list_tools()):
        assert tool.annotations.readOnlyHint is True
        assert tool.parameters["additionalProperties"] is False
        assert "as_of_ts" in tool.parameters["required"]


def test_research_never_builds_alpaca(monkeypatch):
    import alpaca_mcp_server.server as upstream

    monkeypatch.setattr(upstream, "build_server", lambda *a, **k: pytest.fail("alpaca built"))
    server = research()
    for name, arguments in VALID_CALLS.items():
        assert not call(server, name, arguments).is_error, name


def test_research_returns_typed_records():
    server = research()
    bars = call(server, "get_daily_bars", VALID_CALLS["get_daily_bars"]).structured_content
    assert bars["bars"][0]["close"] == "11"
    actions = call(server, "get_corporate_actions", VALID_CALLS["get_corporate_actions"])
    assert "description" not in actions.structured_content["actions"][0]
    summary = call(server, "get_paper_account_summary", {"as_of_ts": AS_OF}).structured_content
    assert summary["account_id"] == "paper-1" and summary["nav"] == "100000"
    positions = call(server, "get_paper_positions", {"as_of_ts": AS_OF}).structured_content
    assert positions["positions"] == [
        {"instrument_id": "AAPL", "quantity": "10", "market_value": "1100"}]


@pytest.mark.parametrize("name", sorted(VALID_CALLS))
def test_research_rejects_unknown_fields(name):
    arguments = {**VALID_CALLS[name], "feed": "sip"}
    assert error_code(call(research(), name, arguments)) == "invalid_arguments"


@pytest.mark.parametrize("name", sorted(VALID_CALLS))
def test_research_requires_as_of_ts(name):
    arguments = {key: value for key, value in VALID_CALLS[name].items() if key != "as_of_ts"}
    assert error_code(call(research(), name, arguments)) == "invalid_arguments"


@pytest.mark.parametrize("name", sorted(VALID_CALLS))
def test_research_enforces_session_cutoff(name):
    arguments = {**VALID_CALLS[name], "as_of_ts": "2026-01-10T00:00:00.000001Z"}
    assert error_code(call(research(), name, arguments)) == "out_of_scope"


def test_research_enforces_bar_window_order():
    arguments = {**VALID_CALLS["get_daily_bars"], "end_ts": "2026-01-11T00:00:00Z"}
    assert error_code(call(research(), "get_daily_bars", arguments)) == "invalid_arguments"
    arguments = {**VALID_CALLS["get_universe_snapshot"], "effective_at_ts": "2026-01-11T00:00:00Z"}
    assert error_code(call(research(), "get_universe_snapshot", arguments)) == "invalid_arguments"


def test_research_enforces_instrument_limits():
    ids = [f"SYM{index:02d}" for index in range(26)]
    wide = SessionScope(session_id="s3", max_as_of_ts=AS_OF, instrument_ids=tuple(ids))
    server = research(EmptyProvider(), wide)
    for name in ("get_daily_bars", "get_corporate_actions"):
        too_many = {**VALID_CALLS[name], "instrument_ids": ids}
        assert error_code(call(server, name, too_many)) == "invalid_arguments"
        allowed = {**VALID_CALLS[name], "instrument_ids": ids[:25]}
        assert error_code(call(server, name, allowed)) == "data_unavailable"
        unscoped = {**VALID_CALLS[name], "instrument_ids": ["TSLA"]}
        assert error_code(call(research(), name, unscoped)) == "out_of_scope"


def test_research_enforces_366_day_range():
    server = research(EmptyProvider())
    bars = {**VALID_CALLS["get_daily_bars"], "start_ts": "2025-01-07T23:59:59Z"}
    assert error_code(call(server, "get_daily_bars", bars)) == "invalid_arguments"
    bars["start_ts"] = "2025-01-08T00:00:00Z"
    assert error_code(call(server, "get_daily_bars", bars)) == "data_unavailable"
    for name in ("get_market_calendar", "get_corporate_actions"):
        arguments = {**VALID_CALLS[name], "start_date": "2025-01-01", "end_date": "2026-01-03"}
        assert error_code(call(server, name, arguments)) == "invalid_arguments"
        arguments["end_date"] = "2026-01-02"
        assert error_code(call(server, name, arguments)) == "data_unavailable"


@pytest.mark.parametrize("name", ["get_paper_account_summary", "get_paper_positions"])
def test_paper_tools_require_paper_scope(name):
    assert error_code(call(research(scope=SCOPE), name, VALID_CALLS[name])) == "data_unavailable"


@pytest.mark.parametrize("name", sorted(VALID_CALLS))
def test_missing_data_is_unavailable(name):
    result = call(research(EmptyProvider()), name, VALID_CALLS[name])
    assert error_code(result) == "data_unavailable"


def test_late_provider_records_are_unavailable():
    class Late(Provider):
        def paper_positions(self, account_id, as_of_ts):
            positions = super().paper_positions(account_id, as_of_ts)
            return PaperPositions.model_validate(
                {**dict(positions), "available_at_ts": positions.observed_at_ts.replace(day=9)})

    arguments = {"as_of_ts": "2026-01-08T00:00:00Z"}
    result = call(research(Late()), "get_paper_positions", arguments)
    assert error_code(result) == "data_unavailable"
    arguments = {**VALID_CALLS["get_daily_bars"], "as_of_ts": "2026-01-06T21:30:00Z",
                 "end_ts": "2026-01-06T21:30:00Z"}
    assert error_code(call(research(), "get_daily_bars", arguments)) == "data_unavailable"


def test_errors_reach_mcp_clients_as_structured_results():
    async def run():
        async with Client(research(scope=SCOPE)) as client:
            return await client.call_tool("get_paper_positions", {"as_of_ts": AS_OF},
                                          raise_on_error=False)

    result = asyncio.run(run())
    assert result.is_error
    assert result.structured_content == {"error": "data_unavailable",
                                         "detail": "session has no paper account scope"}


def test_research_hides_alpaca_tools():
    server = research()
    for name in ("get_news", "get_stock_snapshot", "get_stock_latest_bar", "place_stock_order"):
        with pytest.raises(NotFoundError):
            call(server, name, {})


@pytest.mark.parametrize("name", BROKERAGE_KEY_VARS)
def test_research_refuses_brokerage_keys(monkeypatch, name):
    monkeypatch.setenv(name, "x")
    with pytest.raises(RuntimeError, match="brokerage keys"):
        research()


# Private collector worker


def http_methods() -> dict[str, str]:
    methods = {}
    for spec in ("trading-api.json", "market-data-api.json"):
        doc = json.loads(files("alpaca_mcp_server").joinpath("specs", spec).read_text())
        for path_item in doc["paths"].values():
            for method, op in path_item.items():
                if isinstance(op, dict) and "operationId" in op:
                    methods[op["operationId"]] = method.upper()
    return methods


def test_collector_exposes_only_collector_tools():
    assert tool_names(build_collector_worker()) == COLLECTOR_TOOLS


def test_collector_allowlist_has_no_write_tools():
    assert not [name for name in COLLECTOR_TOOLS if WRITE_TOKENS & set(name.split("_"))]


def test_collector_hides_upstream_tools():
    upstream = tool_names(build_server())
    hidden = {"place_stock_order", "cancel_all_orders", "close_all_positions",
              "get_account_info", "get_news", "get_stock_snapshot", "get_stock_latest_bar"}
    assert hidden | COLLECTOR_TOOLS <= upstream
    server = build_collector_worker()
    for name in hidden:
        with pytest.raises(NotFoundError):
            call(server, name, {})


def test_every_collector_tool_is_get_and_read_only():
    by_name = {tool.name: tool for tool in asyncio.run(build_collector_worker().list_tools())}
    ops = {name: op for op, name in TOOL_NAMES.items()}
    methods = http_methods()
    for name in COLLECTOR_TOOLS:
        assert methods[ops[name]] == "GET", name
        # The OpenAPI-generated corporate actions tool carries no annotations upstream.
        hint = by_name[name].annotations and by_name[name].annotations.readOnlyHint
        assert hint is not False, name
    for name in ("get_stock_bars", "get_crypto_bars"):
        assert by_name[name].annotations.readOnlyHint is True, name
