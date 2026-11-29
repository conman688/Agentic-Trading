"""Version 1 wire contracts from RFC-001 section 2 (Codex spec, T-02b)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Literal, Self, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, model_validator

UTC_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z")
DECIMAL_TEXT = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
ANNUAL_PERIODS = {"us_equity": 252, "crypto_spot": 365}
MAX_WIRE_BYTES = 1024 * 1024


def utc_datetime(value: object) -> datetime:
    if isinstance(value, str) and UTC_TEXT.fullmatch(value):
        return datetime.fromisoformat(value)
    if isinstance(value, datetime) and value.utcoffset() == timedelta(0):
        return value.astimezone(UTC)
    raise ValueError("use a UTC timestamp with at most microsecond precision")


def exact_decimal(value: object) -> Decimal:
    if isinstance(value, str) and len(value) <= 40 and DECIMAL_TEXT.fullmatch(value):
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("use a finite fixed-point decimal string or Decimal")
    if value.is_zero():
        return Decimal(0)
    exponent = value.as_tuple().exponent
    if exponent < -12 or value.adjusted() >= 16:
        raise ValueError("decimal is outside the supported scale or range")
    return value


def decimal_text(value: Decimal) -> str:
    fixed = format(value, "f")
    return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed


Ts = Annotated[
    datetime,
    BeforeValidator(utc_datetime, json_schema_input_type=str),
    PlainSerializer(
        lambda value: value.isoformat(timespec="microseconds").replace("+00:00", "Z"),
        return_type=str,
        when_used="json",
    ),
]
Number = Annotated[
    Decimal,
    Field(allow_inf_nan=False),
    BeforeValidator(exact_decimal, json_schema_input_type=str),
    PlainSerializer(decimal_text, return_type=str, when_used="json"),
]
Positive = Annotated[Number, Field(gt=0)]
NonNegative = Annotated[Number, Field(ge=0)]
Bps = Annotated[int, Field(ge=0, le=10_000)]
Count = Annotated[int, Field(ge=0)]
Id = Annotated[str, Field(min_length=1, max_length=96, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
Text = Annotated[str, Field(min_length=1, max_length=4000, pattern=r"\S")]
AssetClass = Literal["us_equity", "crypto_spot"]
Ledger = Literal["shadow_det", "shadow_agent", "live_paper"]


class WireModel(BaseModel):
    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", validate_default=True,
        revalidate_instances="always",
    )


class AsOf(WireModel):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    as_of_ts: Ts
    asset_class: AssetClass
    calendar_days_per_year: Annotated[int, Field(ge=252, le=365)]
    calendar_id: Id

    @model_validator(mode="after")
    def check_annualization(self) -> Self:
        if self.calendar_days_per_year != ANNUAL_PERIODS[self.asset_class]:
            raise ValueError("annualization must match asset class")
        return self


class Instrument(WireModel):
    instrument_id: Id
    asset_class: AssetClass
    venue: Id
    symbol: Id
    quote_currency: Currency


class InstrumentAsOf(AsOf):
    instrument: Instrument

    @model_validator(mode="after")
    def check_instrument(self) -> Self:
        if self.instrument.asset_class != self.asset_class:
            raise ValueError("instrument class must match artifact class")
        return self


class EvidenceRef(WireModel):
    source: Id
    revision: Digest
    event_ts: Ts
    available_at_ts: Ts

    @model_validator(mode="after")
    def check_availability(self) -> Self:
        if self.event_ts > self.available_at_ts:
            raise ValueError("source observation must precede availability")
        return self


class MarketBar(InstrumentAsOf):
    bar_start_ts: Ts
    bar_end_ts: Ts
    source: EvidenceRef
    price_basis: Literal["raw", "pit_split_adjusted"]
    adjustment_manifest: Digest | None = None
    open: Positive
    high: Positive
    low: Positive
    close: Positive
    volume: NonNegative

    @model_validator(mode="after")
    def check_bar(self) -> Self:
        if not (self.bar_start_ts < self.bar_end_ts == self.source.event_ts
                <= self.source.available_at_ts <= self.as_of_ts):
            raise ValueError("bar must be closed and available at the cutoff")
        if not (self.low <= min(self.open, self.close)
                <= max(self.open, self.close) <= self.high):
            raise ValueError("OHLC values are inconsistent")
        if (self.price_basis == "raw") != (self.adjustment_manifest is None):
            raise ValueError("adjusted bars require an adjustment manifest")
        return self


class UniverseSnapshot(AsOf):
    snapshot_id: Digest
    dataset_manifest: Digest
    selection_rule_hash: Digest
    effective_at_ts: Ts
    source: EvidenceRef
    constituents: Annotated[tuple[Instrument, ...], Field(max_length=5000)]

    @model_validator(mode="after")
    def check_membership(self) -> Self:
        if max(self.effective_at_ts, self.source.available_at_ts) > self.as_of_ts:
            raise ValueError("membership must be effective and known at the cutoff")
        ids = [instrument.instrument_id for instrument in self.constituents]
        if ids != sorted(set(ids)):
            raise ValueError("constituents must be unique and sorted by instrument_id")
        if any(item.asset_class != self.asset_class for item in self.constituents):
            raise ValueError("constituents must match the snapshot asset class")
        return self


class QuantSignalPacket(InstrumentAsOf):
    signal_id: Digest
    setup_id: Digest
    universe_snapshot_id: Digest
    dataset_manifest: Digest
    strategy_version: Digest
    bar_end_ts: Ts
    max_input_available_at_ts: Ts
    earliest_entry_ts: Ts
    expires_at_ts: Ts
    action: Literal["enter_long", "flat"]
    reference_price: Positive

    @model_validator(mode="after")
    def check_signal(self) -> Self:
        if not (self.bar_end_ts <= self.max_input_available_at_ts <= self.as_of_ts
                < self.earliest_entry_ts < self.expires_at_ts):
            raise ValueError("signal inputs and entry window are out of order")
        return self


class TournamentScorecard(AsOf):
    experiment_id: Digest
    strategy_version: Digest
    protocol_hash: Digest
    dataset_manifest: Digest
    oos_start_ts: Ts
    oos_end_ts: Ts
    benchmark: Instrument
    reporting_currency: Currency
    daily_observations: Annotated[int, Field(ge=2)]
    closed_trades: Count
    stressed_closed_trades: Count
    net_total_return: Annotated[Number, Field(ge=-1)]
    benchmark_total_return: Annotated[Number, Field(ge=-1)]
    net_annualized_sharpe: Number | None
    net_annualized_sortino: Number | None
    max_drawdown: Annotated[Number, Field(ge=0, le=1)]
    net_expectancy_r: Number | None
    stressed_expectancy_r: Number | None

    @model_validator(mode="after")
    def check_score_window(self) -> Self:
        if not self.oos_start_ts < self.oos_end_ts <= self.as_of_ts:
            raise ValueError("OOS evaluation must end by the cutoff")
        if self.benchmark.asset_class != self.asset_class:
            raise ValueError("benchmark must match the asset class")
        if (self.net_expectancy_r is None) != (self.closed_trades == 0):
            raise ValueError("baseline expectancy requires closed baseline trades")
        if (self.stressed_expectancy_r is None) != (self.stressed_closed_trades == 0):
            raise ValueError("stressed expectancy requires closed stressed trades")
        return self


class ResearchDossier(InstrumentAsOf):
    dossier_id: Digest
    signal_id: Digest
    setup_id: Digest
    producer_version: Id
    completed_at_ts: Ts
    bull_case: Text
    bear_case: Text
    invalidation: Text
    disposition: Literal["pass", "veto", "abstain"]
    evidence: Annotated[tuple[EvidenceRef, ...], Field(min_length=1, max_length=64)]

    @model_validator(mode="after")
    def check_evidence(self) -> Self:
        if self.completed_at_ts < self.as_of_ts:
            raise ValueError("completion must occur at or after the knowledge cutoff")
        if any(item.available_at_ts > self.as_of_ts for item in self.evidence):
            raise ValueError("research cites evidence unavailable at the cutoff")
        return self


class TradeProposal(InstrumentAsOf):
    proposal_id: Id
    signal_id: Digest
    setup_id: Digest
    dossier_id: Digest | None
    policy_hash: Digest
    instrument_spec_hash: Digest
    intent_mode: Literal["broker_paper", "shadow_only"]
    account_id: Id
    side: Literal["buy"]
    idempotency_key: Digest
    valid_from_ts: Ts
    expires_at_ts: Ts
    reference_quote_ts: Ts
    reference_ask: Positive
    max_slippage_bps: Bps
    quantity: Positive
    entry_limit: Positive
    stop_trigger: Positive
    take_profit_limit: Positive

    @model_validator(mode="after")
    def check_intent(self) -> Self:
        if not self.reference_quote_ts <= self.as_of_ts <= self.valid_from_ts < self.expires_at_ts:
            raise ValueError("quote, cutoff, and approval window are inconsistent")
        if not self.stop_trigger < min(self.reference_ask, self.entry_limit):
            raise ValueError("long stop must be below the ask and entry limit")
        if not max(self.reference_ask, self.entry_limit) < self.take_profit_limit:
            raise ValueError("long target must be above the ask and entry limit")
        limit_n, limit_d = self.entry_limit.as_integer_ratio()
        ask_n, ask_d = self.reference_ask.as_integer_ratio()
        if limit_n * ask_d * 10_000 > ask_n * limit_d * (10_000 + self.max_slippage_bps):
            raise ValueError("entry limit exceeds the approved slippage bound")
        if self.intent_mode == "broker_paper":
            whole = self.quantity == self.quantity.to_integral_value()
            if self.asset_class != "us_equity" or not whole:
                raise ValueError("Phase 1 broker paper requires whole US equity shares")
            if self.dossier_id is None:
                raise ValueError("broker paper requires a research gate decision")
        return self


CheckCode = Literal[
    "provenance", "session", "market_data", "instrument", "event_blackout",
    "liquidity", "position_size", "portfolio_limits", "loss_limits",
    "buying_power", "bracket_support",
]
REQUIRED_CHECKS = frozenset({
    "provenance", "session", "market_data", "instrument", "event_blackout",
    "liquidity", "position_size", "portfolio_limits", "loss_limits",
    "buying_power", "bracket_support",
})


class RiskCheck(WireModel):
    code: CheckCode
    passed: bool
    detail: Text


class RiskAuditResult(InstrumentAsOf):
    audit_id: Id
    proposal_id: Id
    proposal_sha256: Digest
    idempotency_key: Digest
    policy_hash: Digest
    account_snapshot_hash: Digest
    stage: Literal["draft", "preflight"]
    allowed: bool
    checked_quantity: Positive
    estimated_stop_loss: Positive | None
    risk_budget: NonNegative | None
    checks: Annotated[tuple[RiskCheck, ...], Field(min_length=1, max_length=11)]

    @model_validator(mode="after")
    def check_verdict(self) -> Self:
        codes = {check.code for check in self.checks}
        if len(codes) != len(self.checks) or codes != REQUIRED_CHECKS:
            raise ValueError("risk audit requires one result for each mandated check")
        expected = (
            self.estimated_stop_loss is not None and self.risk_budget is not None
            and self.estimated_stop_loss <= self.risk_budget
            and all(check.passed for check in self.checks)
        )
        if self.allowed != expected:
            raise ValueError("risk decision must match checks and budget")
        return self


class ExecutionReceipt(InstrumentAsOf):
    receipt_id: Id
    revision: Annotated[int, Field(gt=0)]
    proposal_id: Id
    proposal_sha256: Digest
    idempotency_key: Digest
    setup_id: Digest
    ledger: Ledger
    account_id: Id
    intent_sha256: Digest
    event_cursor: Id
    unit_basis_id: Digest
    parent_order_id: Id | None
    related_order_ids: Annotated[tuple[Id, ...], Field(max_length=64)]
    entry_state: Literal[
        "pending_dispatch", "submit_unknown", "working", "partially_filled",
        "filled", "canceled", "expired", "rejected",
    ]
    protection: Literal[
        "flat", "native_stop", "simulated_stop", "unprotected_alert", "unknown",
    ]
    cumulative_entry_qty: NonNegative
    cumulative_exit_qty: NonNegative
    position_qty: Number | None
    covered_stop_qty: NonNegative | None

    @model_validator(mode="after")
    def check_receipt(self) -> Self:
        ids = self.related_order_ids
        if ids != tuple(sorted(set(ids))) or self.parent_order_id in ids:
            raise ValueError("related order IDs must be unique and exclude the parent")
        if self.ledger == "live_paper":
            if self.asset_class != "us_equity" or self.protection == "simulated_stop":
                raise ValueError("broker paper requires equity and broker-derived protection")
            working = self.entry_state in {"working", "partially_filled", "filled"}
            if working and not self.parent_order_id:
                raise ValueError("known broker working or filled order requires a parent ID")
        elif self.protection == "native_stop" or self.parent_order_id is not None or ids:
            raise ValueError("shadow receipts carry no broker order or broker protection")
        if self.entry_state in {"partially_filled", "filled"} and self.cumulative_entry_qty == 0:
            raise ValueError("a fill state requires a positive cumulative entry quantity")
        if self.protection == "unknown":
            if self.covered_stop_qty is not None:
                raise ValueError("unknown protection cannot assert coverage")
        else:
            if self.position_qty is None or self.covered_stop_qty is None:
                raise ValueError("known protection requires position and coverage")
            if self.protection == "flat" and (self.position_qty != 0 or self.covered_stop_qty != 0):
                raise ValueError("flat requires a zero position and zero coverage")
            if self.protection in {"native_stop", "simulated_stop"}:
                if not self.position_qty > 0 or self.covered_stop_qty != self.position_qty:
                    raise ValueError("protected long requires an exact stop quantity")
            if self.protection == "unprotected_alert" and self.position_qty == 0:
                raise ValueError("unprotected exposure requires a nonzero position")
        return self


Model = TypeVar("Model", bound=WireModel)


def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> object:
    raise ValueError(f"invalid JSON constant: {value}")


def parse_wire(model: type[Model], raw: bytes) -> Model:
    if len(raw) > MAX_WIRE_BYTES:
        raise ValueError("artifact exceeds the wire size limit")
    body = raw.decode("utf-8")
    # Check the wire grammar before Pydantic applies JSON-mode tuple validation.
    json.loads(body, object_pairs_hook=reject_duplicate_keys, parse_constant=reject_constant)
    return model.model_validate_json(body)


def canonical_wire(model: WireModel) -> bytes:
    validated = type(model).model_validate(model)
    return json.dumps(
        validated.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
        ensure_ascii=True, allow_nan=False,
    ).encode("ascii")


def wire_sha256(model: WireModel) -> str:
    return sha256(canonical_wire(model)).hexdigest()
