# Task: Midas Recursive Learning Loop v1 — journal, dilution screen, router wiring

Repo: z143dk/Aergia_Studio. Work in the "Project Midas" folder.

PROTOCOL: First write this task into agent/TASK.md in the repo (never edit TASK.md afterward). When finished, write agent/STATUS.md (sections: Task / State: DONE, PARTIAL, or BLOCKED / What happened / Questions), and commit and push STATUS.md plus all deliverables to main. Never commit secrets, keys, tokens, .env files, or cache/lock files. If a step needs a password, a one-time code, or a decision from Daniel, stop that step, record it in STATUS.md, and continue with the rest.

BUILD (paper-only):
1. Trade journal module (journal.py or the codebase's existing pattern): structured entries with fields — date, ticker, strategy, setup vs. the CSP plan rules (earnings 14-17 days before expiry? strike 2-3% OTM? delta 0.15-0.25? cash-secured? 1 contract?), dilution-screen result, expectation, outcome, grade, one-line lesson. Persist entries as JSONL or SQLite (match existing code style). Include a function that appends the lesson line to lessons_learned.md in Project Midas.
2. Pre-trade dilution screen (dilution_screen.py): given a ticker, check shares-outstanding trend and any active ATM offering using public data sources the codebase already uses (no new paid services, no broker login). Return PASS or FLAG with the figures found. Reference case: SOUN must FLAG (shares outstanding ~241M to ~390M, active $300M ATM program). If live data is unavailable in the sandbox, implement against a documented fixture for SOUN plus one clean control ticker, and state that clearly in STATUS.md.
3. Route strategy calls through the existing Aergia router (the router/ package: PolicyEngine + Planner) the way other projects in this repo do. Do NOT hard-wire a single model in deepseek_brain.py. Scanning and journal summarization use the cheap/fast task type; strategy reasoning uses the reasoning task type. Keep deepseek_brain.py working, or mark it deprecated in STATUS.md with the reason; do not break existing imports silently.
4. Tests: unit tests for the journal grade logic and the dilution screen (fixture-based is fine). All tests must pass before pushing.

OUT OF SCOPE — HARD LINES: Paper only. No live orders, no order-placement code paths, no broker sign-in, no Schwab credential use. Do not change the CSP plan's $2,000-per-cycle profit target — grade against the plan as written and report the known mismatch (1-contract premiums run $30-$190) in STATUS.md instead. No purchases, no account creation, no license acceptances.

DONE CRITERIA: agent/TASK.md and agent/STATUS.md committed and pushed; journal module and dilution screen present in Project Midas with tests passing; strategy calls go through router/; STATUS.md states plainly what was built, what is fixture vs. live data, and anything blocked on Daniel.
