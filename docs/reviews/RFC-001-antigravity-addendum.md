# RFC-001 Addendum: Adversarial Hardening & Local Baseline Notes

**Author:** Antigravity (`agy/rfc-001-addendum`)  
**Status:** Proposed for cross-review alongside `T-02a` (Claude) and `T-02b` (Codex)  
**Scope:** Concrete refinements to `docs/RFC-001.md` and Phase 1 repo hygiene prior to `T-03` implementation.

---

## 1. Verified Local Host Baseline (macOS `aarch64`)

Inspected directly on the host before `T-02b`:
- **`uv` binary:** `/Users/conor123/.local/bin/uv`
- **Installed Python runtimes (`uv python list --only-installed`):**
  - Default host: `3.14.7` (`/usr/local/bin/python3`)
  - Phase 1 `<=3.13` candidates already present: `3.13.0`, `3.12.5` (Homebrew), `3.12.1`, `3.11.16` (`uv`), `3.11.9` (Homebrew), `3.10.20` (`uv`)
- **Git inside restricted sandboxes:** `/usr/bin/git` is an Apple `xcrun` shim that reads `/var/db/xcode_select_link` (which can fail in sandboxed subprocesses). Direct binary `/Library/Developer/CommandLineTools/usr/bin/git` is present and executes read commands inside the sandbox without touching `/var/db/xcode_select_link`.

---

## 2. Hardening Proposals for `T-02a` / `T-02b` Resolution

### A. Enforce "Start with 3" in Weeks 1–2
To avoid stalling Week 1 on C++/NumPy/Numba wheel conflicts across `ArcticDB` + `OpenBB` + `vectorbt`:
1. **Storage/Data (Weeks 1–2):** Local **Parquet + DuckDB** (native SQL `as_of_ts` filtering, zero C++ ABI friction) fed by direct Alpaca + `ccxt` historical loaders.
2. **Backtest:** `vectorbt` (or pure NumPy/Pandas fallback if `numba` pins block Python 3.12/3.13).
3. **Paper Execution:** Thin Python Alpaca Paper SDK wrapper.

Keep `StorageBackend` and `MarketDataAdapter` strictly behind typed Python protocols in `T-03` so `ArcticDB` (`lmdb://`) and `OpenBB` swap in cleanly after the Phase 1 tournament validates an edge.

### B. Lock Tournament Statistical & Microstructure Parity
Scaling Sharpe/Sortino across 252 equity days vs. 365 crypto days is necessary but insufficient:
- **Pre-registered Hypotheses:** Cap Phase 1 tournament sweeps to 2–3 simple strategy archetypes with coarse grids (preventing multiple-testing winner's curse).
- **Equities Gap-Through Stop Modeling:** Daily-bar OHLC backtests must fill stops at `min(stop_price, next_open)` on adverse overnight/earnings gaps rather than assuming exact stop-price execution.
- **Crypto Survivorship Bound:** Explicitly define the Phase 1 crypto majors universe rule upfront and document any residual survivorship bias if historical top-N constituents are approximated.
- **Walk-Forward & Cost Stress:** Require purged walk-forward out-of-sample splits, minimum OOS trade count (e.g., >= 100 trades per asset class), and survivability at 2x baseline fee + slippage assumptions.

### C. Eliminate Backtest-to-Paper Divergence via 3-Ledger Shadow Tracking
Historical backtests run zero LLM calls and zero HITL gates, whereas forward paper trading introduces both Bear-Agent vetoes and Human approvals. To verify agents/HITL add rather than destroy expectancy, track three parallel paper ledgers from Day 1:
1. `Shadow-Det`: All deterministic, risk-sized setups (matches backtest logic).
2. `Shadow-Agent`: Setups surviving the Bear-Agent falsification gate.
3. `Live-Paper`: Setups approved by HITL.

Measure `Agent Alpha = Shadow-Agent - Shadow-Det` and `Human Alpha = Live-Paper - Shadow-Agent`. If either gate consistently subtracts OOS expectancy over a meaningful sample, demote it from trade gating to post-mortem / R&D only.

### D. Bracket-Order Reality & Secret Isolation
- **Non-Bracket Instruments:** Native OCO/bracket orders are typically unsupported for fractional US equity shares and spot crypto pairs. Either restrict Phase 1 paper trading to integer-share bracket-eligible US Equities first, or implement a deterministic synthetic-OCO & position-reconciliation watcher that flags `UNPROTECTED_ALERT` states on startup/reconnect.
- **Split Credential Boundaries:** Never store brokerage keys in the same `.env` file visible to research agents. Use separate `.env.research` (zero brokerage access) and `.env.paper` / macOS Keychain templates (`.env.research.example`, `.env.paper.example`).

### E. Multi-Agent Workflow Conflict Prevention
- Parallel tasks (`T-02a`, `T-02b`, etc.) should write outputs to `docs/reviews/<task>.md` and avoid editing `PLAN.md` directly on feature branches; update `PLAN.md` status and Cross-Review Log once on `main` at merge time.

---

## 3. Google Agent Ecosystem Triage Additions (Added to `docs/RFC-001.md`)

From the 20-repo Google/Gemini agent ecosystem review, **3 high-signal items** were added to `docs/RFC-001.md` (§2 & §5) while keeping the remaining frameworks/protocols (`adk-python`, `ax`, `genkit`, `A2A`, `agentmesh`, `gemini-cli`, etc.) out of Phase 1 to preserve *"Start with 3, not 20"*:
1. **`google/langextract` (Late Phase 1 / Phase 2):** Source-span-grounded extraction for `ResearchDossier` filings/news so PIT (`as_of_ts`) and post-mortem claims trace back to exact source passages.
2. **`googleapis/mcp-toolbox` (Late Phase 1–3, Read-Only):** Parameterized read-only SQL MCP server for DuckDB/SQLite/PostgreSQL so Research Agents never touch raw DB shells or write credentials.
3. **`google/elephant-goldfish-model` (Phase 1 Pattern Only):** Zero-dependency fresh-context isolation applied to **Coder → Reviewer** diffs and **Bull Thesis → Bear Falsifier** debates.

