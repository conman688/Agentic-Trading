# RFC-001 Addendum: Adversarial Hardening & Local Baseline Notes

**Author:** Antigravity (`agy/rfc-001-addendum`)
**Status:** Updated per Codex cross-review (`task-174`)
**Scope:** Concrete refinements to `docs/RFC-001.md` and Phase 1 repo hygiene prior to `T-03` implementation.

---

## 1. Verified Local Host Baseline (macOS 15.0.1 `arm64`)

Inspected directly on the host before `T-02b`:
- **`uv` binary:** `/Users/conor123/.local/bin/uv` (`uv 0.11.8`)
- **Installed Python runtimes (`uv python list --only-installed`):**
  - Default host: `3.14.7` (`/usr/local/bin/python3`)
  - Phase 1 `<=3.13` candidates already present: `3.13.0`, `3.12.5` (Homebrew), `3.12.1`, `3.11.16` (`uv`), `3.11.9` (Homebrew), `3.10.20` (`uv`)
  - **Standardized Phase 1 runtime:** Pin **CPython `3.12.5`** for `apps/paper`, `apps/quant`, and `apps/research-mcp`, with `3.13` evaluated in a separate disposable lock.
- **Git inside restricted sandboxes:** `/usr/bin/git` is an Apple `xcrun` shim that reads `/var/db/xcode_select_link` (which fails in sandboxed subprocesses). Direct binary `/Library/Developer/CommandLineTools/usr/bin/git` executes **read** commands inside the sandbox without hitting `/var/db/xcode_select_link`; **write** operations touching `.git/` or sibling worktrees are separate and still require host/sandbox permission.

---

## 2. Hardening Proposals for `T-02a` / `T-02b` Resolution

### A. Enforce "Start with 3" in Weeks 1–2 (With Wheel & JIT Gates)
To avoid stalling Week 1 on heavy dependency trees (`OpenBB`, `ArcticDB`) while still verifying native extensions (`DuckDB`, `PyArrow`, `NumPy`, `Numba`, `llvmlite`):
1. **Storage/Data (Weeks 1–2):** Local **Parquet + DuckDB** fed by direct `alpaca-py` + keyless `ccxt` historical loaders, using append-only revisions with explicit `available_at_ts <= as_of_ts` filtering and immutable published manifests.
2. **Backtest:** `vectorbt` in an isolated `apps/quant` `uv.lock` environment. Require wheel-only `uv sync --locked --no-build`, Parquet/DuckDB timestamp+decimal round-trip checks, and a Numba `njit` + `vectorbt` portfolio smoke test in `T-03`.
3. **Paper Execution:** Thin `alpaca-py` Paper adapter in the root `apps/paper` workspace, strictly isolated from `apps/quant` and `apps/research-mcp` locks.

Keep `StorageBackend` and `MarketDataAdapter` behind typed Python protocols so `ArcticDB` (`lmdb://`) and `OpenBB` can be qualified in separate storage/provider labs later.

### B. Lock Tournament Statistical & Microstructure Parity
Scaling Sharpe/Sortino across 252 equity days vs. 365 crypto days is necessary but insufficient:
- **Pre-registered Hypotheses:** Cap Phase 1 tournament sweeps to 2–3 simple strategy archetypes with coarse grids (preventing multiple-testing winner's curse). Exact sample floors, dependence adjustments, multiple-testing corrections, and confidence criteria are owned by `T-02a`.
- **Equities Gap & Intraday Ambiguity Rules:** Apply `min(stop_trigger, eligible_open)` **only** to already-active stops eligible to execute at a tradable open. Enforce entry-limit bounds, halted-session pauses, adverse tie-breaking when both target and stop are reachable within a daily bar, and explicit fee/slippage/liquidity modeling.
- **Crypto Survivorship Bound & No-Winner Condition:** Define a reproducible PIT crypto majors universe rule upfront; document residual survivorship caveats and specify an explicit **no-winner** outcome if data coverage or the preregistered `T-02a` statistical bar fails.
- **Walk-Forward & Cost Stress:** Require purged walk-forward out-of-sample splits with embargo and survivability under both baseline and stressed (e.g., 2x) cost schedules.

### C. Eliminate Backtest-to-Paper Divergence via 3-Ledger Shadow Tracking
Historical backtests run zero LLM calls and zero HITL gates, whereas forward paper trading introduces Bear-Agent vetoes and Human approvals. Track three parallel paper ledgers over aligned calendar clocks and identical start capital from Day 1, using a stable `setup_id` cohort key that retains vetoes, rejections, and expiries in the denominator:
1. `shadow_det`: All eligible deterministic setups.
2. `shadow_agent`: Setups surviving a timely Bear-Agent pass.
3. `live_paper`: Actual broker paper fills for timely human-approved, preflight-verified setups (US equities whole shares; crypto majors recorded via forward simulation).

Use matched simulations to separate selection/sizing effects from delay/fill effects, keeping raw ledger differences explicitly labeled as end-to-end policy effects. **Mandatory HITL confirmation remains non-negotiable for every Phase 1 broker paper entry**—negative `Agent Alpha` or `Human Alpha` triggers strategy/prompt review rather than auto-bypassing human approval.

### D. Self-Contained Process, Execution & Credential Controls
- **Phase 1 Broker Paper Path:** Restrict Phase 1 broker paper execution to **long-only, whole-share US equity native brackets** on a dedicated Alpaca paper account; evaluate crypto majors through deterministic backtest and forward simulation (`shadow_only`) until native OCO/reconciler parity is built in Phase 2.
- **Deterministic Outbox & Lifecycle Controls (Self-Contained Baseline):**
  - Persist approvals, preflight checks, and outbox intents in a single-writer SQLite WAL journal owned exclusively by the trusted paper process, generating deterministic `idempotency_key`s. **Prohibit automatic resubmission of ambiguous `submit_unknown` creates unconditionally**—require read-only client-order-ID lookup, full broker position/order reconciliation, and explicit verified resolution before any fresh approval.
  - Handle **partial entry exposure** by canceling the entry remainder **immediately when a partial fill is detected** (never waiting until TTL, since Alpaca activates native bracket exits only after a full entry fill) and attaching a single exit-only OCO only after old children are confirmed terminal; also cancel any remaining unfilled entry at TTL; verify **stop eligibility on reconnect** (marking coverage `unknown` or `unprotected_alert` and freezing new entries on missing/mismatched stops); freeze symbols across **splits/corporate actions** until unit-basis reconciliation completes; reconcile **double exits** before any reduce-only cleanup; and enforce `max_slippage_bps` + quote staleness bounds at preflight.
  - *(Merge ordering note: detailed Pydantic contracts and broker reconciliation fixtures are specified in `codex/rfc-001-spec`, which must also be reviewed/merged for `T-03`.)*
- **Three Process Identities & Egress Restrictions:**
  1. **Research Sandbox + Read MCP:** Zero brokerage/paper credentials, no general outbound network, no shell/filesystem write access, and no access to `proposals.sqlite`. Exposes only static allowlisted read handlers (`get_daily_bars`, `get_universe_snapshot`, `get_market_calendar`, `get_corporate_actions`, and sanitized account/position projections) with mandatory `as_of_ts` filtering.
  2. **Data Collector:** Pulls historical data via fixed allowlisted read methods (HTTPS GET to pinned provider origins via a private egress gateway; no redirects or unrestricted hosts) and publishes immutable Parquet manifests.
  3. **Trusted Paper App:** Exclusively holds `.env.paper` / macOS Keychain credentials, validates `TRADING_MODE`, `ALLOW_LIVE_TRADING`, and `ALPACA_PAPER_BASE_URL` against a fixed hard-coded paper policy at startup, restricts egress to fixed paper HTTPS endpoints, and redacts credential-bearing headers from all logs.

### E. Multi-Agent Workflow Conflict Prevention
- Parallel branches (`T-02a`, `T-02b`, etc.) write only to their assigned review/spec artifacts (`docs/reviews/<task>.md`) and leave `PLAN.md` untouched on feature branches.
- Record final cross-review verdicts in `PLAN.md` once on `main` at merge time, after the independent review completes.

---

## 3. Google Agent Ecosystem Triage Additions (Added to `docs/RFC-001.md`)

From the 20-repo Google/Gemini agent ecosystem review, **3 high-signal items** were added to `docs/RFC-001.md` (§2 & §5) while keeping the remaining frameworks/protocols (`adk-python`, `ax`, `genkit`, `A2A`, `agentmesh`, `gemini-cli`, etc.) out of Phase 1 to preserve *"Start with 3, not 20"*:
1. **`google/langextract` (Late Phase 1 / Phase 2):** Source-span-grounded extraction for `ResearchDossier` filings/news; reject ungrounded extractions by requiring verified character/text spans before accepting evidence into PIT (`as_of_ts`) or post-mortem records (isolated outside `apps/paper`).
2. **`googleapis/mcp-toolbox` (Late Phase 1–3, Read-Only Projections):** Parameterized, `as_of_ts`-scoped read-only SQL queries over **published read-only SQLite (Phase 1–2) and PostgreSQL (Phase 3) projections** (never the raw `proposals.sqlite` execution journal). Keep DuckDB behind the existing static Python read adapter unless Toolbox support is qualified.
3. **`google/elephant-goldfish-model` (Phase 1 Pattern Only):** Zero-dependency fresh-context isolation applied to **Coder → Reviewer** diffs and **Bull Thesis → Bear Falsifier** debates.
