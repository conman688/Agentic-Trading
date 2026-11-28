# RFC-001 Addendum: Adversarial Hardening & Local Baseline Notes

**Author:** Antigravity (`agy/rfc-001-addendum`)  
**Status:** Updated per Codex cross-review (`b945ade` §5)  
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

### D. Bracket-Order Reality & Secret Isolation
- **Phase 1 Broker Paper Path:** Restrict Phase 1 broker paper execution to **long-only, whole-share US equity native brackets** on a dedicated Alpaca paper account; evaluate crypto majors through deterministic backtest and forward simulation (`shadow_only`) until native OCO/reconciler parity is built in Phase 2.
- **Lifecycle & Incident Handling:** Enforce durable SQLite WAL outbox dispatch, reconnect reconciliation, partial-entry remainder cancellation & OCO repair, corporate-action freezes, double-exit detection, and `unprotected_alert` / `unknown` entry freezes as specified in `docs/reviews/RFC-001-codex-spec.md` §4.
- **Process & Credential Boundaries:** Research Agents receive data strictly through the read-only MCP registry / pinned Parquet manifests and hold **zero** vendor trading or raw Alpaca data credentials (`.env.research.example` contains only LLM/local paths). Paper credentials live in `.env.paper` / macOS Keychain owned solely by the trusted paper process, where `TRADING_MODE`, `ALLOW_LIVE_TRADING`, and `ALPACA_PAPER_BASE_URL` are validated against a fixed hard-coded paper policy and credential-bearing headers are never logged.

### E. Multi-Agent Workflow Conflict Prevention
- Parallel branches (`T-02a`, `T-02b`, etc.) write only to their assigned review/spec artifacts (`docs/reviews/<task>.md`) and leave `PLAN.md` untouched on feature branches.
- Record final cross-review verdicts in `PLAN.md` once on `main` at merge time, after the independent review completes.

---

## 3. Google Agent Ecosystem Triage Additions (Added to `docs/RFC-001.md`)

From the 20-repo Google/Gemini agent ecosystem review, **3 high-signal items** were added to `docs/RFC-001.md` (§2 & §5) while keeping the remaining frameworks/protocols (`adk-python`, `ax`, `genkit`, `A2A`, `agentmesh`, `gemini-cli`, etc.) out of Phase 1 to preserve *"Start with 3, not 20"*:
1. **`google/langextract` (Late Phase 1 / Phase 2):** Source-span-grounded extraction for `ResearchDossier` filings/news so PIT (`as_of_ts`) and post-mortem claims trace back to exact source passages (isolated outside `apps/paper`).
2. **`googleapis/mcp-toolbox` (Late Phase 1–3, Read-Only):** Parameterized read-only SQL MCP server for DuckDB/SQLite/PostgreSQL so Research Agents never touch raw DB shells or write credentials (isolated in `apps/research-mcp`).
3. **`google/elephant-goldfish-model` (Phase 1 Pattern Only):** Zero-dependency fresh-context isolation applied to **Coder → Reviewer** diffs and **Bull Thesis → Bear Falsifier** debates.
