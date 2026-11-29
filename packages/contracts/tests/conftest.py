from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256

import pytest
from trading_contracts import (
    REQUIRED_CHECKS,
    UTC,
    EvidenceRef,
    ExecutionReceipt,
    Instrument,
    MarketBar,
    QuantSignalPacket,
    ResearchDossier,
    RiskAuditResult,
    RiskCheck,
    TournamentScorecard,
    TradeProposal,
    UniverseSnapshot,
)

T0 = datetime(2026, 11, 2, 21, 0, tzinfo=UTC)


def digest(label: str) -> str:
    return sha256(label.encode()).hexdigest()


def ts(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


EQUITY = {"asset_class": "us_equity", "calendar_days_per_year": 252, "calendar_id": "XNYS"}
AAPL = Instrument(instrument_id="alpaca:us_equity:AAPL", asset_class="us_equity",
                  venue="XNAS", symbol="AAPL", quote_currency="USD")
MSFT = Instrument(instrument_id="alpaca:us_equity:MSFT", asset_class="us_equity",
                  venue="XNAS", symbol="MSFT", quote_currency="USD")
SPY = Instrument(instrument_id="alpaca:us_equity:SPY", asset_class="us_equity",
                 venue="ARCX", symbol="SPY", quote_currency="USD")
EVIDENCE = EvidenceRef(source="alpaca.sip", revision=digest("rev"), event_ts=T0,
                       available_at_ts=ts(5))


def build_all() -> dict[str, object]:
    base = {**EQUITY, "as_of_ts": ts(10), "instrument": AAPL}
    ids = {"signal_id": digest("signal"), "setup_id": digest("setup")}
    proposal = TradeProposal(
        **base, **ids, proposal_id="proposal-1", dossier_id=digest("dossier"),
        policy_hash=digest("policy"), instrument_spec_hash=digest("spec"),
        intent_mode="broker_paper", account_id="paper-1", side="buy",
        idempotency_key=digest("idem"), valid_from_ts=ts(20), expires_at_ts=ts(80),
        reference_quote_ts=ts(9), reference_ask=Decimal("100"), max_slippage_bps=25,
        quantity=Decimal("10"), entry_limit=Decimal("100.25"), stop_trigger=Decimal("95"),
        take_profit_limit=Decimal("110"),
    )
    return {
        "MarketBar": MarketBar(
            **base, bar_start_ts=ts(-390), bar_end_ts=T0, source=EVIDENCE, price_basis="raw",
            open=Decimal("99"), high=Decimal("101.5"), low=Decimal("98.25"),
            close=Decimal("100.123456789012"), volume=Decimal("1234567"),
        ),
        "UniverseSnapshot": UniverseSnapshot(
            **EQUITY, as_of_ts=ts(10), snapshot_id=digest("snap"),
            dataset_manifest=digest("manifest"), selection_rule_hash=digest("rule"),
            effective_at_ts=T0, source=EVIDENCE, constituents=(AAPL, MSFT),
        ),
        "QuantSignalPacket": QuantSignalPacket(
            **base, **ids, universe_snapshot_id=digest("snap"),
            dataset_manifest=digest("manifest"), strategy_version=digest("strategy"),
            bar_end_ts=T0, max_input_available_at_ts=ts(5), earliest_entry_ts=ts(11),
            expires_at_ts=ts(90), action="enter_long", reference_price=Decimal("100"),
        ),
        "TournamentScorecard": TournamentScorecard(
            **EQUITY, as_of_ts=ts(10), experiment_id=digest("exp"),
            strategy_version=digest("strategy"), protocol_hash=digest("protocol"),
            dataset_manifest=digest("manifest"), oos_start_ts=ts(-525600), oos_end_ts=T0,
            benchmark=SPY, reporting_currency="USD", daily_observations=252, closed_trades=40,
            stressed_closed_trades=40, net_total_return=Decimal("0.12"),
            benchmark_total_return=Decimal("0.08"), net_annualized_sharpe=Decimal("1.1"),
            net_annualized_sortino=None, max_drawdown=Decimal("0.07"),
            net_expectancy_r=Decimal("0.21"), stressed_expectancy_r=Decimal("-0.03"),
        ),
        "ResearchDossier": ResearchDossier(
            **base, **ids, dossier_id=digest("dossier"), producer_version="research-v1",
            completed_at_ts=ts(15), bull_case="Breakout on volume.",
            bear_case="Earnings next week.", invalidation="Close below 95.",
            disposition="pass", evidence=(EVIDENCE,),
        ),
        "TradeProposal": proposal,
        "RiskAuditResult": RiskAuditResult(
            **base, audit_id="audit-1", proposal_id="proposal-1",
            proposal_sha256=digest("proposal"), idempotency_key=digest("idem"),
            policy_hash=digest("policy"), account_snapshot_hash=digest("account"),
            stage="draft", allowed=True, checked_quantity=Decimal("10"),
            estimated_stop_loss=Decimal("52.5"), risk_budget=Decimal("100"),
            checks=tuple(RiskCheck(code=code, passed=True, detail="ok")
                         for code in sorted(REQUIRED_CHECKS)),
        ),
        "ExecutionReceipt": ExecutionReceipt(
            **base, receipt_id="receipt-1", revision=1, proposal_id="proposal-1",
            proposal_sha256=digest("proposal"), idempotency_key=digest("idem"),
            setup_id=digest("setup"), ledger="live_paper", account_id="paper-1",
            intent_sha256=digest("intent"), event_cursor="evt-1", unit_basis_id=digest("shares"),
            parent_order_id="order-parent", related_order_ids=("order-stop", "order-tp"),
            entry_state="filled", protection="native_stop", cumulative_entry_qty=Decimal("10"),
            cumulative_exit_qty=Decimal("0"), position_qty=Decimal("10"),
            covered_stop_qty=Decimal("10"),
        ),
    }


def rebuild(model, **changes):
    """Validate a copy of ``model`` with ``changes`` applied."""
    return type(model)(**{**model.model_dump(), **changes})


@pytest.fixture(scope="session")
def valid() -> dict[str, object]:
    return build_all()
