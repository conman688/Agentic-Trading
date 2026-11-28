# RFC-001 engineering specification

**T-02b · Proposed for T-03 and T-04 · 2026-11-28**

Use CPython 3.12, Parquet and DuckDB, direct market-data adapters, and vectorbt for the first tournament. Keep the deterministic risk and execution code in its own dependency environment. Start broker paper orders with long, whole-share US equity brackets on a dedicated Alpaca paper account. Run crypto majors through the same contracts and portfolio accounting in backtest and forward simulation. Require human approval for each new broker paper entry.

## 1. Python and dependency compatibility

The host is Apple Silicon on macOS 15.0.1. The installed CPython 3.12.5 is the local smoke-test baseline. Pin the exact security-patched 3.12 build in CI and in the deployment image when T-03 provisions them. Keep the project line at 3.12 and use a separate experiment lock to qualify 3.13. A universal2 wheel with an arm64 slice is suitable for this host. A macOS 26 tag, an x86-only wheel, or a free-threaded Python tag is insufficient. The table describes specific releases and distinguishes direct wheel evidence from the transitive install check.

| Distribution and audited release | CPython 3.10 | 3.11 | 3.12 | 3.13 | Placement and constraints |
| --- | --- | --- | --- | --- | --- |
| [ArcticDB 7.0.0](https://pypi.org/project/arcticdb/7.0.0/#files) | Wheel | Wheel | Wheel | Wheel | Native macOS 15 arm64 wheels. Defer to a storage lab. Test the locked NumPy/pandas stack, LMDB round-trip and PIT queries before promotion. Version history records writes and still requires a separate data-availability policy. |
| [vectorbt 0.28.5](https://pypi.org/project/vectorbt/0.28.5/#files) | Metadata | Candidate | Candidate | Candidate | Universal wheel, Python ≥3.10. The effective floor and ceiling depend on the compiled numerical stack. The starter NumPy 2.3.5 pin requires ≥3.11. Pin Numba 0.63.1 and llvmlite 0.46.0 together, and run the JIT and portfolio smoke test. Use the base distribution. |
| [OpenBB 4.6.0](https://pypi.org/project/openbb/4.6.0/#files) | Metadata | Metadata | Candidate | Metadata | Universal wheel, Python ≥3.10,<3.14. In a separate provider lab, lock the actual router and provider dependencies and smoke-test the enabled adapter. Review data rights and package license when selecting public providers. |
| [CCXT 4.5.55](https://pypi.org/project/ccxt/4.5.55/#files) | Metadata | Metadata | Candidate | Metadata | Universal wheel. Check the resolved async networking and crypto dependencies on the host, and use public spot OHLCV with keys absent. Rate limits, candle availability, and final-bar handling are venue-specific. |
| [NautilusTrader 1.231.0](https://pypi.org/project/nautilus-trader/1.231.0/#files) | Outside range | Outside range | OS blocked | OS blocked | Requires ≥3.12,<3.15 and the macOS arm64 wheels require macOS 26. [1.229.0](https://pypi.org/project/nautilus-trader/1.229.0/#files) has macOS 15 arm64 wheels for 3.12 and 3.13 and is a historical compatibility candidate. Phase 2 should qualify a maintained release on a matching macOS or Linux runner. |
| [Qlib via pyqlib 0.9.7](https://pypi.org/project/pyqlib/0.9.7/#files) | Wheel | Wheel | Wheel | No host wheel | macOS universal2 through 3.12. Import name is `qlib`. Test native extensions and the SciPy, MLflow and model dependencies together in an offline Phase 2 lab. |
| [Alpaca MCP Server 2.4.1](https://pypi.org/project/alpaca-mcp-server/2.4.1/#files) | Metadata | Metadata | Candidate | Metadata | Universal wheel, Python ≥3.10 in the tagged manifest. It pins FastMCP 3.4.7. Resolve in the MCP project and test that exact tool inventory against the local allowlist. [Tagged manifest](https://github.com/alpacahq/alpaca-mcp-server/blob/v2.4.1/pyproject.toml) |
| [DuckDB 1.4.4](https://pypi.org/project/duckdb/1.4.4/#files) and [PyArrow 23.0.1](https://pypi.org/project/pyarrow/23.0.1/#files) | Wheels | Wheels | Wheels | Wheels | Week 1–2 storage and I/O. Use fixed-unit UTC timestamps and decimal columns, a single publisher, and versioned manifests. Verify Parquet timestamp and decimal round-trips through DuckDB. |
| [alpaca-py 0.43.4](https://pypi.org/project/alpaca-py/0.43.4/#files) | Metadata | Metadata | Candidate | Metadata | Universal wheel. Check Pydantic v2, pandas, and resolved networking wheels, including native transitive wheels. Use historical data clients in ingestion and the trading client only in the trusted paper process. |

**Evidence.** “Wheel” describes the direct distribution on macOS 15 arm64. “Metadata” describes the direct release's Python and wheel eligibility. “Candidate” also identifies an environment proposed for a resolver and import test. Package eligibility is separate from ABI and runtime compatibility. PyPI DNS was unavailable to the terminal and its local cache lacked the full lean dependency set. The pins below are an initial lock input, with an online wheel-only lock and import check required for T-03. [vectorbt dependencies](https://github.com/polakowo/vectorbt/blob/v0.28.5/pyproject.toml) · [Numba compatibility table](https://numba.readthedocs.io/en/0.63.1/user/installing.html#version-support-information) · [Numba wheels](https://pypi.org/project/numba/0.63.1/#files) · [llvmlite wheels](https://pypi.org/project/llvmlite/0.46.0/#files) · [NumPy wheels](https://pypi.org/project/numpy/2.3.5/#files) · [pandas wheels](https://pypi.org/project/pandas/2.3.3/#files)

### Project boundaries and initial manifests

A uv workspace shares one resolution and, by default, one environment. Put only the paper application and shared contracts in the root workspace. Excluded projects have independent `uv.lock` files and environments. They depend on the same contract source through a local path. Build the contract and paper packages from the reviewed commit for deployment. Runtime processes exchange versioned JSON or published data files. [uv workspace documentation](https://docs.astral.sh/uv/concepts/workspaces/) · [uv project configuration](https://docs.astral.sh/uv/concepts/projects/config/)

```text
pyproject.toml                         # virtual workspace, root uv.lock
packages/contracts/pyproject.toml       # src/trading_contracts/__init__.py
apps/paper/pyproject.toml               # src/trading_paper/__init__.py
apps/quant/pyproject.toml               # standalone, own uv.lock and .venv
apps/research-mcp/pyproject.toml        # standalone, own uv.lock and .venv
labs/<experiment>/pyproject.toml        # independent project when needed
```

`pyproject.toml`

```toml
[project]
name = "agentic-trading"
version = "0.1.0"
requires-python = "==3.12.*"
dependencies = []

[tool.uv]
package = false
required-version = "==0.11.8"
environments = ["sys_platform == 'darwin' and platform_machine == 'arm64'"]
required-environments = ["sys_platform == 'darwin' and platform_machine == 'arm64'"]

[tool.uv.workspace]
members = ["packages/contracts", "apps/paper"]
exclude = ["apps/quant", "apps/research-mcp", "labs/*"]
```

`packages/contracts/pyproject.toml`

```toml
[build-system]
requires = ["hatchling==1.33.0"]
build-backend = "hatchling.build"

[project]
name = "trading-contracts"
version = "0.1.0"
requires-python = ">=3.11,<3.14"
dependencies = ["pydantic==2.14.3"]
```

`apps/paper/pyproject.toml`

```toml
[build-system]
requires = ["hatchling==1.33.0"]
build-backend = "hatchling.build"

[project]
name = "trading-paper"
version = "0.1.0"
requires-python = "==3.12.*"
dependencies = ["trading-contracts", "alpaca-py==0.43.4"]

[tool.uv.sources]
trading-contracts = { workspace = true }
```

`apps/quant/pyproject.toml`

```toml
[project]
name = "trading-quant"
version = "0.1.0"
requires-python = "==3.12.*"
dependencies = [
    "trading-contracts",
    "duckdb==1.4.4", "pyarrow==23.0.1",
    "alpaca-py==0.43.4", "ccxt==4.5.55",
    "vectorbt==0.28.5", "numpy==2.3.5", "pandas==2.3.3",
    "numba==0.63.1", "llvmlite==0.46.0",
]

[tool.uv]
package = false
required-version = "==0.11.8"
environments = ["sys_platform == 'darwin' and platform_machine == 'arm64'"]
required-environments = ["sys_platform == 'darwin' and platform_machine == 'arm64'"]

[tool.uv.sources]
trading-contracts = { path = "../../packages/contracts" }
```

`apps/research-mcp/pyproject.toml`

```toml
[project]
name = "trading-research-mcp"
version = "0.1.0"
requires-python = "==3.12.*"
dependencies = ["trading-contracts", "alpaca-mcp-server==2.4.1", "fastmcp==3.4.7"]

[tool.uv]
package = false
required-version = "==0.11.8"
environments = ["sys_platform == 'darwin' and platform_machine == 'arm64'"]
required-environments = ["sys_platform == 'darwin' and platform_machine == 'arm64'"]

[tool.uv.sources]
trading-contracts = { path = "../../packages/contracts" }
```

Use uv 0.11.8 and record the selected interpreter in `.python-version` at each project root. Generate and commit the locks on the target architecture. In CI, start with empty environments, run the sync steps with `--locked`, and fail on platform drift or a source-only registry dependency. Local packages still need the pinned build backend to build. `required-environments` expresses the platform to the resolver. The sync and smoke checks also exercise the installed wheels on the actual OS.

```sh
uv python pin 3.12.5
uv lock
uv sync --python 3.12.5 --locked --package trading-paper --no-build --no-install-local
uv sync --python 3.12.5 --locked --package trading-paper
uv run --locked --package trading-paper python -c 'import trading_contracts, trading_paper, alpaca.trading'

(
    cd apps/quant
    uv python pin 3.12.5
    uv lock
    uv sync --python 3.12.5 --locked --no-build --no-install-local
    uv sync --python 3.12.5 --locked
    uv run --locked python -c 'import alpaca.data, ccxt, duckdb, pyarrow, vectorbt, numba, numpy, pandas, trading_contracts'
)
(
    cd apps/research-mcp
    uv python pin 3.12.5
    uv lock
    uv sync --python 3.12.5 --locked --no-build --no-install-local
    uv sync --python 3.12.5 --locked
    uv run --locked python -c 'import alpaca_mcp_server, fastmcp, trading_contracts'
)
```

On the quant path, exercise a Parquet write and DuckDB read, compile and run an `njit` function, and verify a tiny vectorbt portfolio against expected fills and cash. On the paper path, verify the loaded dependency tree excludes the research-only packages and the order adapter passes recorded fixture tests without keys. For a 3.13 trial, clone only the manifests into a disposable project, change the 3.12 constraint, and repeat the wheel-only sync and smoke checks. If Numba or vectorbt fails, fix the quant lock or switch the experiment to an explicitly versioned NumPy/pandas reference runner with the same fixture results and score by that runner for both markets.

### Point-in-time storage

Publish append-only Parquet revisions with a manifest hash and a monotonically assigned publication sequence. Each row has a business key, event time or effective interval, revision identity, source, and `available_at_ts`. The latter is the earliest time the specific revision was usable under the recorded ingest policy. For forward data use the maximum of source publication and validated local availability. For historical backfills, use trustworthy revision-level historical availability with a recorded lag policy, or use acquisition time and mark the data ineligible for earlier replays. Keep ingestion time and source publication time as separate metadata.

Select a pinned manifest. Filter for completed bars, effective membership at the requested time, and `available_at_ts <= as_of_ts` before choosing the last eligible revision per business key. Apply deletions after revision selection. Require full interval coverage and a known PIT universe before scoring. Never infer historical constituents from present-day membership or feed final adjusted prices into an earlier replay. Version splits and dividends with their own availability and effective dates. Persist raw prices for execution and derive adjusted or total-return series with the adjustments known at each cutoff. Publish a manifest atomically after all named files and hashes exist. Consumers query immutable files with bounded parameters. The proposal, approval, and order journal use a separate SQLite database owned by the trusted paper process.

## 2. Market-agnostic Pydantic v2 contracts

Place the following module in `packages/contracts/src/trading_contracts/__init__.py`. Version 1 models one asset class per artifact. `calendar_days_per_year` is the RFC's name for the annualization factor. It means 252 daily sessions for US equities and 365 daily periods for spot crypto. It does not generate sessions. The calendar service supplies actual trading dates, early closes, and DST transitions. The venue and immutable instrument ID identify the asset. A display symbol can change without changing the instrument ID. USD is the Phase 1 reporting currency. The schema gives every monetary quantity an explicit quote currency through its instrument or scorecard.

`as_of_ts` is the inclusive knowledge cutoff. For a receipt it is the cutoff for observations used by the reducer. `available_at_ts` belongs to each source revision. `effective_at_ts` identifies the membership instant for a universe snapshot. Historical signals consume completed bars and can generate a fill only at a later eligible execution event. In forward trading the draft, approval, preflight, and broker events each have independent timestamps.

The JSON boundary uses UTC strings and decimal strings. Python callers may use aware UTC datetimes and `Decimal` values. Convert vendor floats using an explicit adapter precision rule before validation. Never silently round an execution quantity or price for validation. The broker adapter maps using the approved instrument metadata and lot and tick rules. Only validated, canonically serialized bodies may be hashed or approved. `parse_wire` is the ingress entry point. [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/)

```python
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Literal, Self, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, model_validator


UTC = timezone.utc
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
            if self.asset_class != "us_equity" or self.quantity != self.quantity.to_integral_value():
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
            if self.entry_state in {"working", "partially_filled", "filled"} and not self.parent_order_id:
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
```

### Checks that span artifacts or processes

- The deterministic store resolves each reference by ID and checks its hash, producer and record type. For evidence about a scheduled event, use the observation timestamp in `event_ts` and store the scheduled date separately. A signal must reference the exact universe snapshot and manifest used at the signal cutoff. Its instrument must be eligible in that snapshot. The store checks the bar/session mapping, feed completeness, adjustment manifest, and availability of every consumed revision. A research dossier must match the signal, setup and instrument, and its references must exist in the permitted snapshot. Assign its decision time at trusted ingestion. Agent-supplied prose stays untrusted.
- The risk service alone creates `TradeProposal` and `RiskAuditResult`. A proposal must follow its matching eligible signal and, for broker paper, a timely `pass` dossier. Align valid-from and expiry with the signal window, market calendar, and draft TTL. Tie the audit to the proposal digest, account, instrument, quantity, and the active policy. Record missing input as a failed check with no estimate where appropriate. Use the full latest account and instrument observations in preflight. Position and P&L limits apply to current holdings, working orders and pending reservations together. Never infer eligibility, authenticity, or approval solely from a shape-valid JSON body.
- Keep `setup_id` stable for the same opportunity. Hash a versioned canonical tuple of strategy version, immutable instrument ID, dataset snapshot, and decision timestamp. Allocate a new immutable proposal ID on edit. Derive `idempotency_key` from a separately domain-tagged canonical tuple of environment, account and proposal ID. Enforce uniqueness and save the canonical proposal bytes and their digest. Reuse a key only with the exact stored body. An edit supersedes the prior draft and invalidates its unconsumed approval. An in-flight order requires reconciliation before a replacement proposal can become executable.
- Hash canonical contract bodies using `wire_sha256`. Compare canonical proposal bytes with the immutable approved body before dispatch. `intent_sha256` hashes the exact normalized order parameters persisted in the outbox. It binds the account and order side, class, quantity, limits, TIF and client order ID. A distinct operation or child leg gets its own deterministic operation ID. Reject unknown schema versions and validate old artifacts with their original version during replay. Keep unbounded event history in storage. A receipt exposes bounded related IDs and an event cursor for the journal snapshot.
- Record account-level trades, fee and funding cashflows, corporate actions, corrections, and realized and unrealized P&L in typed journal records. A receipt is a versioned projection with quantities expressed in the unit basis named by `unit_basis_id`. `entry_state` describes the parent. A flat receipt describes observed inventory and stop coverage. Closing a lifecycle also requires confirmed terminal state for every related order and an agreed journal and broker position. Missing broker data yields unknown protection and pauses entry.

### Three forward paper ledgers

Publish one append-only cohort row per `setup_id` and posted strategy version before research. Include the deterministic size, simulated order policy, initial risk amount, and decision cutoff. Save separate bitemporal decisions for the agent and human with their actor, reason, deadline, evidence and decision time. Keep vetoes, abstentions, missing responses, rejected or expired approvals, and paper preflight failures in the cohort. Size edits link to the same setup and a new proposal. Each ledger starts with its own identical budget for equivalent markets, reserves cash independently and applies the same deterministic portfolio constraints in event order.

| Ledger | Entry eligibility and fill source |
| --- | --- |
| `shadow_det` | All eligible deterministic setups. Simulate at the first executable event after the daily signal and policy time window. |
| `shadow_agent` | Same cohort after a timely agent pass. Simulate only after the recorded decision becomes available. |
| `live_paper` | Actual broker paper fills for timely human-approved, rechecked setups. Record the approved quantity and broker fees separately from the cost model. Crypto records human decisions in forward simulation separately and has no broker-paper receipts in Phase 1. |

Publish effects over aligned calendar intervals and start capital, with daily net NAV and marked open positions. Report each gate's counts, acted and missed setups, fill rate, and exposure. For the agent gate, compute paired cohort P&L or R deltas with skipped setups contributing zero incremental P&L on the common initial-risk denominator. For the human gate, replay the approved decision and size on the same market observations and simulator as the agent ledger. Report selection, delay and size effects using matched simulations, then bridge modeled fills to actual paper fills as execution and cost differences. Keep raw ledger differences as end-to-end policy effects. Shared holdings, differing entry times and paper fill mechanics limit causal attribution. Review underperformance against a preregistered sample and uncertainty rule. Preserve the RFC's human gate for broker paper entries.

Annualize each asset sleeve's net daily excess returns using its own calendar and the square root of its annual periods. Use the same marked-return convention and downside target for Sortino. Compute net expectancy as mean realized net P&L divided per trade by its initial modeled loss, closing or separately marking all trades under the registered OOS boundary rule. Report undefined ratios as null. Score SPY and a reproducible BTC spot benchmark using matched dates and documented total-return and trading-cost assumptions. Use preregistered purged walk-forward folds with an embargo that covers overlapping outcomes. Freeze data, strategy, cost schedule, fold definitions and the acceptance rule before OOS scoring. Record portfolio results under baseline and stressed costs. Aggregate common-window comparisons on the same dates, and specify a no-winner outcome if data coverage or the preregistered statistical bar fails. T-02a owns the exact statistical thresholds.

## 3. MCP permissions and paper approval

### Three process identities

| Process | Identity and reachable resources |
| --- | --- |
| Research sandbox and read MCP | Run without paper credentials, general outbound network, shell tools, approval socket, writable data or code mounts, or the journal. The agent client reaches only the dedicated read MCP over stdio. If model or document access is needed, use separately scoped gateways. |
| Data collector | Publishes immutable PIT datasets. It may call a private Alpaca MCP 2.4.1 worker over stdio using the constraints below. Schedule and parameters come from trusted configuration. The agent has no channel to the worker or collector. |
| Trusted paper application | Owns authenticated approval, broker state, and the order journal. It holds the dedicated Alpaca paper credential and a single private SDK adapter. Restrict egress to fixed HTTPS paper and approved read/data hosts. Verify the allowed paper account at startup, disable redirects and automatic mutation retries, and reject any requested change of account, URL or mode. Keep the approval UI on a separate local identity and socket with peer authentication. |

Use different OS identities or containers with enforced file and network rules. Launch with a fresh environment and reviewed working directories. Mount no home directory, Keychain socket, paper environment file or paper SQLite directory into research. The read server has no generic HTTP, command, URL fetch, filesystem, upstream-tool passthrough or plugin-loading tool. Research can return a dossier through a schema-checked orchestrator response. The orchestrator has no approval or execution credential.

### Static read tool registry

The read server registers only the following handlers. Each takes a mandatory UTC `as_of_ts` and a small, typed argument object with unknown fields forbidden. The research session binds the allowed manifest, its maximum cutoff, and its instrument and account scopes outside the tool arguments. Expose only records available by the requested cutoff. Return `data_unavailable` if a complete permitted view cannot be reconstructed. Market-data calls accept up to 25 scoped instrument IDs and 366 days. For bounded results, issue a continuation token tied to the session, query and manifest and cap the response size. The pilot can use a smaller date range to keep the response under the limit.

| Public tool | Input beyond `as_of_ts` | Data it reads |
| --- | --- | --- |
| `get_daily_bars` | Instrument IDs, `start_ts`, `end_ts` | Final daily bars from the assigned manifest. Require `start_ts < end_ts <= as_of_ts`. |
| `get_universe_snapshot` | Asset class, `effective_at_ts` | Recorded membership under the assigned rule and manifest. |
| `get_market_calendar` | Calendar ID, bounded session-date range | The pinned calendar revision known at the cutoff. Calendar schedules may include future sessions when published by the cutoff. |
| `get_corporate_actions` | Instrument IDs, bounded effective-date range | Known action revisions, including scheduled future events with publication no later than the cutoff. |
| `get_paper_account_summary` | None | The session's paper account projection with timestamp, NAV, cash and aggregate exposure. |
| `get_paper_positions` | None | Instrument IDs, quantities and allowed exposure fields from the same account snapshot. |

The trusted paper app publishes the last two projections with their observed and available timestamps, account scope and a monotonic snapshot version. Publish as one atomic account snapshot and expose the minimum fields. Historical sessions lack paper scope. `tools/list` reads the static registry. `tools/call` matches the exact case-sensitive registry key, checks session scope, validates arguments before dispatch and validates and bounds responses. Return a structured tool error for unknown names or invalid scope. MCP resources, prompts, roots and sampling offer no path to additional capabilities. Fresh quotes for approval come from the trusted app's broker data adapter. The Phase 1 research registry needs neither option Greeks nor current broker order inspection.

### Private upstream Alpaca worker

Pin `alpaca-mcp-server==2.4.1` and use the launch configuration `ALPACA_PAPER_TRADE=true` and `ALPACA_TOOLSETS=stock-data,crypto-data,corporate-actions`. The collector calls only `get_stock_bars`, `get_crypto_bars`, and `get_corporate_actions`. Bind their schemas to the pinned release and snapshot-test the name, operation and argument mapping. Allow only HTTPS **GET** on the associated literal routes at `data.alpaca.markets` (stock bars `/v2/stocks/bars`, crypto bars `/v1beta3/crypto/us/bars`, and actions `/v1/corporate-actions`). Route the worker through a private egress gateway. Launch with its `DATA_API_URL` set to the gateway and block direct internet access from the worker. The gateway validates the literal method, normalized path and query schema, then constructs a new request to the fixed provider origin. It rejects redirects, alternate upstream hosts and generic CONNECT. Run it in the collector trust boundary, and keep its socket or private listener outside the research sandbox. Verify the actual route mappings for this release in the transport test, including crypto location. Reject a startup or upgrade if an expected read tool is missing, a mapping changes, or an unexpected capability crosses the boundary. Ignore the upstream discovery inventory as an input to the public registry. The default upstream configuration enables all toolsets, and valuable portfolio reads are grouped with other account and trading operations. The upstream toolset filter is defense in depth. [Tagged toolsets](https://github.com/alpacahq/alpaca-mcp-server/blob/v2.4.1/src/alpaca_mcp_server/toolsets.py) · [Tagged server](https://github.com/alpacahq/alpaca-mcp-server/blob/v2.4.1/src/alpaca_mcp_server/server.py) · [Tagged tool names](https://github.com/alpacahq/alpaca-mcp-server/blob/v2.4.1/README.md#available-tools) · [Alpaca historical stock bars](https://docs.alpaca.markets/us/reference/stockbars) · [Alpaca historical crypto bars](https://docs.alpaca.markets/us/reference/cryptobars-1) · [Alpaca corporate actions](https://docs.alpaca.markets/us/reference/corporateactions-1)

The gateway holds the verified vendor data-scoped credential and adds the provider headers. The worker holds only an internal gateway identity. Strip all provider authorization headers presented by the worker. Renaming unrestricted keys provides no scope. When provider data access requires the paper credential, fetch the needed data through fixed read methods in the trusted paper process and export the immutable records. Keep the optional worker disabled for those requests. Week 1–2 can use those fixed read methods and the direct SDK and CCXT ingestion paths. The public MCP interface stays the same. A provider request end date and Alpaca's stock symbol `asof` parameter do not prove PIT availability. The collector records available revisions and the wrapper serves the validated snapshots.

### Approval is a durable authorization

1. A trusted process renders the persisted normalized ticket with instrument, order terms, risk estimate, policy, expiry and dossier evidence. The user confirms in the authenticated UI. Size edits rerun risk and create a new proposal. Reject and snooze append user decisions with timestamps.
2. The approval service issues a one-use, audience-bound token or equivalent server-side authorization record. Bind actor, paper account, proposal body digest, policy hash, approved strategy scope, expiry, nonce and idempotency key. Include the limited safety actions in the confirmed terms, including entry remainder cancellation and reattaching the same stops and targets to confirmed partial fills. Use server-generated nonce and time. On accepted dispatch, persist the bounded safety authority with the order lifecycle. It remains available after entry expiry until all related orders are terminal. A supplied proposal or dossier grants no authority.
3. At approval and immediately before order dispatch, require valid TTL, scope and policy version. Look up the exact approved body. Refresh account, instrument, session, status, bid and ask and check cash reservations, concentration, loss budgets, action blackout, pending orders and protection. Persist the preflight audit. In the transaction that queues the intent, consume the approval nonce and reserve buying power once. If another state change invalidates the conditions before send, void the queued entry and require a fresh approval for new exposure.
4. Confirm that the read namespace is isolated with process-level tests. Attempt direct calls to order placement, replacement, cancellation, position closure, account config and watchlist writes. Assert no dispatch and no broker request even when the private upstream advertises them or external content requests them. Exercise forged or replayed approvals, expired proofs, modified draft fields, guessed account IDs, write-host egress, inherited environment scrubbing and read requests beyond the PIT cutoff.

## 4. Bracket behavior and deterministic reconciliation

### Paper entry policy and risk checks

Use cash, long-only, whole-share, USD US equities, one strategy-managed position or entry per instrument and a dedicated paper account. Send a regular-session, `gtc` native bracket with a capped limit buy, stop-market sell trigger and take-profit limit sell. Write the absolute entry expiry in the journal and run a watcher that cancels remaining entry quantity when that window ends. Broker GTC can outlast a local deadline during worker or broker outages. Never submit a queued entry after its TTL. Reconcile immediately on reconnect and record late fills as real paper exposure. Verify the exact Alpaca order combination and its state transitions in the paper adapter's integration fixtures before use. The entry price bound applies to the entry limit. The stop can fill through its trigger and maximum stop loss is an estimate. Alpaca activates native bracket children only after full entry fill, can fill both exits during a race, and sends bracket legs with DNR/DNC instructions. Paper results omit several real execution frictions and dividends. [Alpaca order behavior](https://docs.alpaca.markets/us/docs/orders-at-alpaca) · [Alpaca paper trading](https://docs.alpaca.markets/us/docs/paper-trading)

Use the first eligible regular-session execution window following the decision. Require a current source quote and instrument status with compatible feed entitlements. The initial paper defaults are a 2-second maximum quote age, a 2-second preflight-to-send budget, and a 25 bps maximum entry drift cap. Use the lower of the approved and current policy caps. Version the policy. Check exchange and receive timestamps, including clock skew, bid ≤ ask, nonzero prices and sizes, absolute drift from the approved ask, spread, marketability and depth limits. The ask must be inside the approved bracket and at or below the approved entry limit. Missing, delayed, crossed or out-of-window data suppresses entry. Recompute the risk budget using rounded proposal terms and latest account data, and fail the preflight if the approved size is above the new cap. Include spread, fees and a configured adverse exit gap in the modeled loss. Divide the available risk budget by stressed per-unit loss, then floor to the venue lot after applying cash, liquidity and concentration caps. Reject zero size and requote for any approved size or price change.

### Journal, dispatch and recovery

SQLite uses WAL, durable commits, foreign keys, unique keys for approvals and order operations, and one active mutation worker for the dedicated account. Hold an exclusive process lock for the worker's lifetime. A second worker may take ownership after the original process is confirmed stopped. A time-based lease alone cannot fence an already issued broker request. Transactional records include source event IDs, observed timestamps, order parent/legs and replacement links, exact intent bytes, broker acknowledgments, fee/account activity IDs, typed issues and the projection version. Persist fill/account updates and their cursor together. Keep sufficient reserved cash while an order could still fill.

1. Insert one outbox entry and stable client order ID for the approved intent. Insert or compare the immutable payload digest in the same transaction. Use the root key for the initial entry and domain-specific deterministic keys for each OCO repair or other operation. Respect the provider's client order ID length. Every leg, canceled order and replacement retains its broker ID mapping.
2. Mark the operation `dispatching` durably before the network call. Send the exact saved payload once. A valid response links the broker parent and known legs. A transport timeout, 5xx, or crash after claiming the operation becomes `submit_unknown`. An explicit trusted rejection with no uncertainty becomes rejected. A duplicate-ID response is ambiguous until lookup. The same ambiguity rule applies to cancel and repair actions. A successful cancel response is a request acknowledgment.
3. Use read-only retries with bounded backoff and jitter. Look up the ambiguous entry by client order ID, query recent closed and open orders with nested legs, and reconcile broker positions and activities. Check provider group IDs, role and replacement links when available. A single 404, empty stream, or missing child is insufficient evidence of absence. Keep unknown intents reserved and pause new entries for the affected instrument. If buying power or positions cannot be reconciled account-wide, pause the account. Require provider confirmation or an explicit operator resolution with recorded evidence before creating a fresh approval. Never resend an ambiguous Alpaca create request automatically. [Alpaca client order ID lookup](https://docs.alpaca.markets/us/reference/getorderbyclientorderid) · [Alpaca order replacement](https://docs.alpaca.markets/us/reference/patchorderbyorderid-1) · [Alpaca timeout guidance](https://docs.alpaca.markets/us/docs/brokerapi-trading)
4. On startup, disconnect, update gap, order event or periodic poll, reconcile the full managed account. Use the stream as a low-latency trigger and poll even when it appears healthy. Start with a 5-second poll for in-flight or unprotected exposure and 30 seconds otherwise during market hours, subject to rate limits. Back off reads if throttled and mark coverage unknown when the configured freshness deadline passes. Page recent and open orders and fill/fee activities back through the durable cursor with overlap. Buffer live events during the read and reconcile again if they overlap or the reads disagree. Resume entry only after a consistent fresh pass. Keep scheduled monitoring across session transitions and pre-open checks. [Alpaca trade updates](https://docs.alpaca.markets/us/docs/websocket-streaming)
5. Deduplicate executions by broker account and stable execution or activity ID. If stream and REST identifiers differ, use the authoritative fill journal for P&L and use stream updates only as provisional state. Treat order `filled_qty` as a cumulative observation per broker order, with replacement-chain carry-forward handled by the adapter. Never sum successive cumulative snapshots. Append explicit busts or corrections and replay them. A lower cumulative reading or older state requires reconciliation before changing accepted fill totals. Do not treat `done_for_day`, `held`, `pending_cancel`, `pending_replace`, or unknown states as proof that an order cannot execute. Follow every replacement to its working or confirmed terminal successor.
6. Compute expected inventory in the current unit basis from entry fills, exit fills, splits and any valid inventory adjustments. Compare to the broker position. Compute coverage from the live stop's remaining quantity and status, correct price and unit basis, and its association with the proposal. Treat linked OCO siblings as alternative exit claims. Unlinked sell orders reserve quantity independently. Require a consistent broker view with an exact stop quantity and no conflicting exits before publishing `native_stop`. Use `unprotected_alert` for a known nonzero position with a confirmed missing or invalid stop. Use `unknown` while the position or executable order set is ambiguous. Freeze new entries and page the operator in both cases. Flag negative balances, excess executable quantity, unmatched orders and position drift. A resolved incident needs reconciled inventory, accounted cashflows and acceptable protection or a flat position with all related orders terminal.

### US equity failure modes

| Event | Deterministic behavior |
| --- | --- |
| Open gap through the entry or stop | Skip if the opening price and current quote fail preflight. A working limit caps the buy price. For an existing long with a stop market, a tradeable open below the stop gives a modeled stop fill at the open minus exit slippage. Intraday use the trigger minus slippage under the registered OHLC model. Halt or missing liquidity moves execution to the next eligible event. Stop limits can remain unfilled when price gaps through the limit. Use observed broker fills in paper. |
| Halt, early close, outage or extended hours | On missing status, halt, or session close, block entry. Working protective orders can be held or unavailable until the regular session and auction reopen, so record provisional or unknown coverage and the session risk. Observe the opening trade and order state before managing risk. Mark prices stale when eligible marks are absent and omit modeled fills during closures or halts. |
| Split, reverse split, symbol change | Freeze the affected instrument for entry and repair. Compare effective actions, position quantity, order group and replacement status using the stable asset ID. For a split of `r` new per old, project quantity × `r` and prices ÷ `r` on a new unit basis. Reconcile broker units, tick rounding and cash-in-lieu before any new orders. DNR/DNC leaves old stop/target levels unsafe to assume adjusted. If actions, orders or quantities disagree, maintain the incident and require operator review. Repair with a revalidated position and explicitly authorized prices. |
| Cash dividend | Record announcement availability, entitlement date, payable date and cashflow identity. Simulate the ex-date price move on raw prices and book the cash or receivable once under the published accounting policy. Maintain distinct modeled and broker-reported P&L because Alpaca paper omits dividends. Use an action blackout for new entries and retain the approved bracket economics until any revised levels receive authorization. |
| Fractional quantities or dust | Round down new risk size to full shares. If less than one share is eligible, produce no broker proposal. A split can create fractional residuals even after whole-share entry. Quarantine residuals and use the reported broker quantity and applicable fractional capability in an operator-approved remediation. Do not round a position up to close. [Alpaca fractional trading](https://docs.alpaca.markets/us/docs/fractional-trading) |
| Partial entry | A fill can be exposed with both children held. Freeze the symbol, alert, and use the approved safety action to cancel the entry remainder immediately. Poll until the entry is terminal or the parent fills in the race. Recompute actual net and inspect child statuses. If a fully filled bracket is active and exact, adopt it. For a terminal partial entry, wait for original exits to be confirmed terminal or absent through a reconciled order group. Attach one native exit-only OCO for the confirmed residual at the approved levels only if the safety authority, quantity, prices and current market state validate. Record the repair as a distinct idempotent operation. |
| Rejected or missing child, partial exit, or both exits fill | Reconcile all legs first. For a partial exit, verify remaining stop coverage against actual net even when Alpaca reports automatic resizing. Mark an invalid stop or extra sell as an incident. Before any OCO repair, confirm all old conflicting exits are terminal, reconcile fills again, and validate the position and market. If a stop has already been crossed, the venue refuses the repair, the repair authority is invalid, or an unexpected short exists, freeze and route to a separately authorized reduce-only recovery where supported. Use an explicitly authorized tightly sized close after conflicting orders are terminal for this paper adapter. Never send a new opposing order based on stale or ambiguous position data. |

For daily OHLC simulations, evaluate an existing position's opening gap before intraday touches. If both the target and stop are reachable on the same bar and ordering is unavailable, use the adverse path and log the ambiguity. For an entry and exit in the same bar, use an explicit event path model that separates prices before and after fill, or replay higher-resolution trades. Stress-test plausible orderings. Fill a gap-through long stop at `min(stop_trigger, eligible_open)` only when that open is available to an already-active stop. Apply slippage, book fees and liquidity effects separately, and use the actual eligible reopen if the open is halted.

### Crypto majors failure modes

Use public spot markets and keyless CCXT data access for Phase 1. Use UTC midnight-to-midnight finalized candles with weekend handling, no derivatives or leverage, and a documented PIT membership rule. Spot positions accrue trading fees and no perpetual funding. Maintain funding as a separately timed cashflow only for a future perpetual experiment. Alpaca documents spot orders as simple market, limit and stop-limit orders. The capability matrix must match the exact venue and product before enabling any broker-paper crypto write. [Alpaca crypto orders](https://docs.alpaca.markets/us/docs/crypto-orders) · [Alpaca crypto spot fees](https://docs.alpaca.markets/us/docs/crypto-fees)

| Event | Deterministic behavior |
| --- | --- |
| 24/7 sessions and candle gaps | Confirm venue clock, service status and finalized candle cadence independent of the calendar date. Pause new entries on maintenance or feed gaps. Never assume an omitted candle means zero daily return or an executable opening price. Mark NAV with the last valid price and a stale flag until current marks resume. |
| Tick, lot, min notional, dust and fees | Version venue rules per market and effective timestamp. Validate price increment, quantity increment and minimum notional after rounding. Round buy maximum price and quantity down to feasible increments, and bind every rounded level before approval. Recheck exit executability under the configured dust and price stress. Track gross fills, fee asset/amount, inventory net of base-denominated fees, cashflows, and fee conversion at a PIT mark. Persist maker/taker classification and the fee schedule, and conservatively use taker rates when unknown. Carry unsellable dust in inventory and P&L. [Alpaca crypto instrument constraints](https://docs.alpaca.markets/us/docs/crypto-trading-1) · [CCXT precision and limits](https://github.com/ccxt/ccxt/wiki/Manual#precision-and-limits) |
| Non-native OCO or bracket | Simulate paired triggers in one deterministic reducer with one exit reservation per position. On first trigger reserve exit quantity atomically and disarm the sibling for that quantity. A stop-limit can remain queued after a gap. Carry an explicit unprotected flag during loss of monitoring. For a future venue without native OCO, require an independently reviewed always-on reconciler and durable first-trigger claim. Allow at most one executable external exit at a time. A resting target can be canceled before a stop only after confirmed terminal status and a new position read. Broker reduce-only can help when supported. Never assume spot reduce-only or uninterrupted connectivity. |
| Partial entry or exit | Recompute from individual executions and fees after every fill. Arm modeled protection for actual net filled quantity. Reduce the same reservation as exit fills arrive and rearm uncovered residual only when the prior exit is terminal and current quantity is known. Cap fills by modeled accessible liquidity. Track any remainder below venue minimum as dust. |
| Disconnect, stale quote, or data divergence | Block new entries and new trigger actions from stale data. Keep native venue orders in the projection until reconciled. Preserve ambiguous operations and exposures, then read order, fill, balance and current market status before resuming. Use the first confirmed eligible quote or trade after recovery in forward simulation. Events observed late can repair P&L and evidence history, and cannot grant a favorable synthetic fill while the watcher was unable to act. |

### Implementation acceptance cases

- Replay a duplicate stream fill and an older snapshot after a newer fill. Confirm the fill journal, cash, exposure and receipt match a single application. Replay a broker bust and a replaced order with carried fills.
- Simulate a drop after submission, initial 404 from lookup and later broker acceptance. Assert one create call, reserved cash during ambiguity and adoption by client ID. Crash between durable claim and send and verify the same conservative recovery. Repeat with cancellation and OCO attachment.
- Run fixtures for held children on partial fill, full fill racing cancel, take-profit partial fill with resized and stale stops, rejected repair, sibling double fill, short drift, split with fraction, cash dividend, after-hours gap, halted open, early close and a GTC entry that fills after local expiry.
- Exercise stale, invalid and crossed quotes, instrument metadata changes, large gaps, fee charged in base asset, weekend continuity, crypto minimum-notional rounding, disconnect during a trigger and a stop-limit that remains unfilled. Assert that any simulated fill has a supporting eligible event and that broker-paper crypto placement stays disabled.
- Rebuild each receipt and all three ledgers from the authoritative journal and pinned inputs. Assert identical canonical hashes for a repeated replay, including approval declines and timeouts. The paper adapter's separate sandbox integration test must demonstrate accepted brackets and recoverable partial outcomes using only the dedicated paper account.

## 5. Cross-review verdict on Antigravity's a4f738b

**Request Changes.** The lean Weeks 1–2 stack, split templates and one-document branch ownership fit Phase 1. Resolve the following before merging the addendum into `main`.

1. **A and host baseline.** Replace the unconditional ABI claim with wheel and JIT gates. DuckDB, PyArrow, NumPy, Numba and llvmlite ship native artifacts. Use CPython 3.12 and separate uv locks for execution and research. Qualify storage with availability-time revisions and immutable manifests. The direct Git binary's write capability is a separate test from its read capability.
2. **B.** Apply the gap formula only to stops already eligible to execute. Include entry limits, halted sessions, both-touch daily bars, fees and missing liquidity. Require reproducible PIT membership and a stated no-winner condition when the approximation is inadmissible. Record sample floors, dependence, multiple tests and confidence rules in T-02a before selecting the market.
3. **C.** Use stable cohort keys, same-clock NAV and matched simulation to distinguish selection and sizing from fill and delay effects. Keep rejected setups in the denominator. The raw differences in paper ledgers are policy effects. Remove the suggestion that an expectancy result alone can demote mandatory human approval.
4. **D.** Select the Phase 1 whole-share equity path and document partial entry exposure, stop eligibility on reconnect, corporate-action handling, double exits and lost acknowledgments. Separate environment templates are appropriate for file hygiene. Enforce the split with credentials, process identities, allowlisted read methods and egress restrictions. Remove or document the `ALPACA_READONLY_*` placeholders as requiring broker-enforced scope. The example paper URL and live-trading toggle are deployment inputs only if fixed paper policy independently validates them. Avoid logging raw credential-bearing request data.
5. **E.** Keep feature branch edits to their assigned review artifacts. Record the final Claude or Antigravity review in `PLAN.md` at merge time, after the review occurs.
