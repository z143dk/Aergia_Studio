Task: Midas Recursive Learning Loop v1 — journal, dilution screen, router wiring
State: DONE

## What happened

Implemented the paper-only Midas Recursive Learning Loop v1 inside `Project Midas/` and verified all 24 unit tests passing before committing and pushing to `main`:

1. **Trade Journal Module (`Project Midas/journal.py`)**
   - Added structured `CSPSetup`, `GradeEvaluation`, `JournalEntry`, and `TradeJournal` with fields: `date`, `ticker`, `strategy`, `setup` (vs. CSP plan rules), `dilution_screen`, `expectation`, `outcome`, `grade`, and `one_line_lesson` (sanitized to a single line).
   - Persists entries as JSONL (`Project Midas/trade_journal.jsonl` by default, matching the repo's JSON logging style and avoiding `*.db` in `.gitignore`).
   - Added `append_lesson_to_markdown()` (and `TradeJournal.record_trade(..., append_lesson=True)`) to append formatted one-line lessons to `Project Midas/lessons_learned.md`.
   - Grades strictly against the written CSP plan rules:
     - Earnings 14–17 days before expiry (inclusive)
     - Strike 2.0–3.0% OTM (direct or computed from `spot_price` / `strike_price`)
     - Put delta magnitude 0.15–0.25 (accepts signed `-0.20` or unsigned `0.20`)
     - Cash-secured = `True` (hard gate: naked puts grade `F`)
     - Contracts = `1`
     - Pre-trade dilution screen = `PASS` (hard gate: `FLAG` grades `F`)
     - **$2,000-per-cycle profit target preserved verbatim** (`CSP_CYCLE_PROFIT_TARGET_USD = 2000.0`).
   - **Known CSP plan mismatch (reported, not altered)**: Realistic 1-contract CSP premiums run **$30–$190**, which cannot reach the written **$2,000/cycle** profit target on 1 contract. Because the grader evaluates strictly against the plan as written, a 5/5 setup-compliant single-contract trade with a realistic $30–$190 premium is graded `B` with an explicit `Cycle profit target shortfall` violation rather than silently lowering the target.
   - Wired `TradeJournal.summarize_recent()` to the cheap/fast router lane (`"speed"`) and `TradeJournal.critique_entry()` to the `"reasoning"` lane.

2. **Pre-Trade Dilution Screen (`Project Midas/dilution_screen.py`)**
   - Checks both **shares-outstanding trend** (flags >= 10% expansion over lookback) and **active equity ATM offerings** (parses shelf/prospectus/periodic filings for equity distribution / at-the-market common stock programs while ignoring debt-only shelf boilerplate such as `"at the market offering of debt securities"`).
   - Returns structured `DilutionScreenResult` with `status` (`"PASS"` or `"FLAG"`), share-count figures, percentage change, ATM flag/program size, filing evidence, and `data_source`.
   - **Live vs. Fixture Data (plain accounting)**:
     - **Live SEC EDGAR (`sec_edgar_live`) — WORKING in sandbox**: Uses public, no-key SEC EDGAR JSON APIs (`sec.gov/files/company_tickers.json`, `data.sec.gov/api/xbrl/companyfacts/`, `data.sec.gov/submissions/`, and primary filing text) via Python stdlib `urllib.request` (no paid services, no broker login). Verified live in this sandbox:
       - `SOUN` -> **`FLAG`**: shares expanded `+33.56%` (`326,166,633` on `2024-09-30` -> `435,623,278` on `2026-09-30`, `WeightedAverageNumberOfSharesOutstandingBasic`) AND active **`$300,000,000`** equity ATM offering detected from `2026-05-11 S-3ASR` and `2026-11-09 10-Q`.
       - `MSFT` -> **`PASS`**: shares `-0.12%` (`7,434,880,776` -> `7,426,194,552`), no active equity ATM.
       - `AAPL` -> **`PASS`**: shares `-3.26%` (`15,022,073,000` -> `14,532,182,000`), no active equity ATM.
     - **Yahoo Finance / `yfinance` — NOT available live in sandbox**: `yfinance` is not pre-installed in the sandbox Python environment and direct Yahoo Finance HTTP requests returned `HTTP 429`. An optional `yfinance` share-count fallback hook is included in `dilution_screen.py` for environments where `yfinance` is installed.
     - **Documented Fixtures (`DILUTION_FIXTURES`, `mode="fixture"` or offline `"auto"` fallback)**: Included for deterministic unit tests and offline operation:
       - `SOUN` reference fixture: `241,000,000` -> `390,000,000` (`+61.83%`), active `$300,000,000` ATM -> **`FLAG`**.
       - `MSFT` & `AAPL` clean control fixtures: shrinking share counts, no active ATM -> **`PASS`**.

3. **Aergia Router Wiring (`Project Midas/midas_router.py`, `midas_strategist.py`, `deepseek_brain.py`)**
   - Added `Project Midas/midas_router.py` (`MidasRouter`), wired directly to `router/` (`ProviderRegistry` + `PolicyEngine` + `ExecutionEngine` + `Planner`).
   - Task-type mapping:
     - Scanning (`scan`) and journal summarization (`summarize_journal`) -> cheap/fast lane (`task_type="speed"`).
     - Strategy reasoning (`reason_strategy`) -> reasoning lane (`task_type="reasoning"`).
     - Multi-step strategy workflows (`create_strategy_plan` / `plan_and_execute_strategy`) -> `router.planner.Planner`.
   - Enforced a paper-only guard in `MidasRouter` that raises `ValueError` for broker/order task types (`trading`, `finance`, `financial_analysis`, `stock`, `crypto`, `market`).
   - Updated `Project Midas/midas_strategist.py` to route through `MidasRouter` (`PolicyEngine` + `Planner`) instead of hard-wiring `ProviderIDs.GOOGLE_GEMINI_FLASH` via `ProviderRegistry` directly. Existing `MidasStrategist().ask(...)` callers remain fully compatible.
   - **Deprecation notice — `Project Midas/deepseek_brain.py`**: Marked **DEPRECATED** (emits `DeprecationWarning` on instantiation) because its class name implies a single hard-wired model and it previously routed reasoning calls to `TaskType.CODING`. Kept working and import-compatible by delegating to `MidasRouter` (`reason()` -> `"reasoning"`, plus `scan()` / `summarize()` -> `"speed"`), so no existing imports break silently.
   - **Live LLM inference note**: No LLM provider API keys (`OPENROUTER_API_KEY`, `GOOGLE_API_KEY`) or local Ollama server are present in this sandbox; router wiring was verified with real `PolicyEngine`, `ExecutionEngine`, and `Planner` classes backed by deterministic mock providers.

4. **Unit Tests (`Project Midas/tests/`)**
   - Added `Project Midas/tests/test_journal.py`, `Project Midas/tests/test_dilution_screen.py`, and `Project Midas/tests/test_midas_router.py`.
   - Ran `python3 -m pytest -v "Project Midas/tests"` and `python3 -m unittest discover -s "Project Midas/tests" -v`: **24/24 tests passing**.
   - Cleaned `.pytest_cache` before committing; no secrets, tokens, `.env`, or cache/lock files committed.
   - Verified zero live order-placement code paths, zero broker sign-ins, and zero Schwab credential usage.

## Questions

1. **CSP Plan $2,000/cycle target vs. 1-contract rule**: Since 1-contract CSP premiums typically run $30–$190, grading strictly against the $2,000/cycle target caps even rule-perfect 1-contract trades at `B`. Should v2 adjust the per-cycle target to match 1-contract sizing (e.g., percentage return on collateral / target credit per contract), keep $2,000 as a portfolio-level multi-ticker milestone, or keep grading strictly against $2,000 as-is?
2. **Dilution threshold tuning**: `dilution_screen.py` currently flags tickers with >= `10.0%` shares-outstanding expansion over ~24 months OR any active equity ATM program. Do you want a tighter/looser share-growth threshold (e.g. `5%` YoY) or additional checks (e.g. convertible debt / warrant overhang) for v2?
3. **LLM keys on Daniel's machine**: When running `MidasRouter.summarize_journal` / `reason_strategy` / `plan_and_execute_strategy` live outside this sandbox, confirm which provider keys (`OPENROUTER_API_KEY`, `GOOGLE_API_KEY`) or local Ollama model (`OLLAMA_MODEL`, e.g., Gemma) should be primary in your local `.env`.
4. **v2 integration**: Should the pre-trade dilution screen and `TradeJournal` be wired directly into `Project Midas/agents/strategy_coordinator.py` and `agents/coach.py` in paper-only shadow mode next?
