"""Typed request, record, and scope schemas for the static research tools.

Every request carries a mandatory UTC ``as_of_ts`` and forbids unknown
fields. Records expose only numeric, enum, identifier, date, and timestamp
fields so provider free text never reaches agent context.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Annotated, Literal, Protocol, Self, runtime_checkable

from pydantic import Field, model_validator
from trading_contracts import EvidenceRef, MarketBar, UniverseSnapshot, WireModel
from trading_contracts.wire import (
    AssetClass,
    Currency,
    Id,
    NonNegative,
    Number,
    Positive,
    Ts,
)

MAX_INSTRUMENTS = 25
MAX_RANGE = timedelta(days=366)

InstrumentIds = Annotated[tuple[Id, ...], Field(min_length=1, max_length=MAX_INSTRUMENTS)]
SnapshotVersion = Annotated[int, Field(ge=1)]


def _check_ids(ids: tuple[str, ...]) -> None:
    if len(set(ids)) != len(ids):
        raise ValueError("instrument_ids must be unique")


def _check_dates(start: date, end: date) -> None:
    if not start <= end or end - start > MAX_RANGE:
        raise ValueError("date range must be ordered and at most 366 days")


class SessionScope(WireModel):
    """Research session bindings set by the orchestrator, never by tool arguments."""

    session_id: Id
    max_as_of_ts: Ts
    instrument_ids: Annotated[tuple[Id, ...], Field(max_length=5000)]
    paper_account_id: Id | None = None


class DailyBarsRequest(WireModel):
    as_of_ts: Ts
    instrument_ids: InstrumentIds
    start_ts: Ts
    end_ts: Ts

    @model_validator(mode="after")
    def check_window(self) -> Self:
        _check_ids(self.instrument_ids)
        if not self.start_ts < self.end_ts <= self.as_of_ts:
            raise ValueError("require start_ts < end_ts <= as_of_ts")
        if self.end_ts - self.start_ts > MAX_RANGE:
            raise ValueError("bar window must be at most 366 days")
        return self


class UniverseSnapshotRequest(WireModel):
    as_of_ts: Ts
    asset_class: AssetClass
    effective_at_ts: Ts

    @model_validator(mode="after")
    def check_effective(self) -> Self:
        if self.effective_at_ts > self.as_of_ts:
            raise ValueError("require effective_at_ts <= as_of_ts")
        return self


class MarketCalendarRequest(WireModel):
    as_of_ts: Ts
    calendar_id: Id
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def check_range(self) -> Self:
        _check_dates(self.start_date, self.end_date)
        return self


class CorporateActionsRequest(WireModel):
    as_of_ts: Ts
    instrument_ids: InstrumentIds
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def check_range(self) -> Self:
        _check_ids(self.instrument_ids)
        _check_dates(self.start_date, self.end_date)
        return self


class PaperSnapshotRequest(WireModel):
    as_of_ts: Ts


class DailyBars(WireModel):
    as_of_ts: Ts
    bars: tuple[MarketBar, ...]


class CalendarSession(WireModel):
    session_date: date
    open_ts: Ts
    close_ts: Ts

    @model_validator(mode="after")
    def check_session(self) -> Self:
        if not self.open_ts < self.close_ts:
            raise ValueError("session must open before it closes")
        return self


class MarketCalendar(WireModel):
    calendar_id: Id
    source: EvidenceRef
    sessions: Annotated[tuple[CalendarSession, ...], Field(max_length=400)]

    @model_validator(mode="after")
    def check_sessions(self) -> Self:
        days = [item.session_date for item in self.sessions]
        if days != sorted(set(days)):
            raise ValueError("sessions must be unique and sorted by date")
        return self


class CorporateAction(WireModel):
    action_id: Id
    instrument_id: Id
    action_type: Literal[
        "forward_split", "reverse_split", "cash_dividend", "stock_dividend",
        "spin_off", "merger", "delisting",
    ]
    ex_date: date
    record_date: date | None = None
    payable_date: date | None = None
    old_rate: Positive | None = None
    new_rate: Positive | None = None
    cash_amount: NonNegative | None = None
    currency: Currency | None = None
    source: EvidenceRef

    @model_validator(mode="after")
    def check_terms(self) -> Self:
        if (self.old_rate is None) != (self.new_rate is None):
            raise ValueError("split ratios require both old_rate and new_rate")
        if (self.cash_amount is None) != (self.currency is None):
            raise ValueError("cash amounts require a currency")
        return self


class CorporateActions(WireModel):
    as_of_ts: Ts
    actions: tuple[CorporateAction, ...]


class PaperAccountSummary(WireModel):
    account_id: Id
    snapshot_version: SnapshotVersion
    observed_at_ts: Ts
    available_at_ts: Ts
    currency: Currency
    nav: Number
    cash: Number
    gross_exposure: NonNegative
    net_exposure: Number

    @model_validator(mode="after")
    def check_times(self) -> Self:
        if self.observed_at_ts > self.available_at_ts:
            raise ValueError("snapshot must be observed before it is available")
        return self


class PaperPosition(WireModel):
    instrument_id: Id
    quantity: Number
    market_value: Number


class PaperPositions(WireModel):
    account_id: Id
    snapshot_version: SnapshotVersion
    observed_at_ts: Ts
    available_at_ts: Ts
    positions: Annotated[tuple[PaperPosition, ...], Field(max_length=500)]

    @model_validator(mode="after")
    def check_positions(self) -> Self:
        if self.observed_at_ts > self.available_at_ts:
            raise ValueError("snapshot must be observed before it is available")
        ids = [item.instrument_id for item in self.positions]
        if ids != sorted(set(ids)):
            raise ValueError("positions must be unique and sorted by instrument_id")
        return self


@runtime_checkable
class ResearchDataProvider(Protocol):
    """Session-bound reader over published PIT datasets and paper projections.

    Each method returns ``None`` when it cannot reconstruct a complete view
    at the requested cutoff.
    """

    def daily_bars(self, request: DailyBarsRequest) -> Sequence[MarketBar] | None: ...

    def universe_snapshot(self, request: UniverseSnapshotRequest) -> UniverseSnapshot | None: ...

    def market_calendar(self, request: MarketCalendarRequest) -> MarketCalendar | None: ...

    def corporate_actions(
        self, request: CorporateActionsRequest
    ) -> Sequence[CorporateAction] | None: ...

    def paper_account_summary(
        self, account_id: str, as_of_ts: Ts
    ) -> PaperAccountSummary | None: ...

    def paper_positions(self, account_id: str, as_of_ts: Ts) -> PaperPositions | None: ...
