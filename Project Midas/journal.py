"""
Midas Recursive Learning Loop v1 — Paper-Only Trade Journal Module.

Persists structured paper-trade journal entries as JSONL (`trade_journal.jsonl`
by default in `Project Midas/`), grades setups strictly against the written
Cash-Secured Put (CSP) plan rules + pre-trade dilution screen, appends one-line
lessons to `lessons_learned.md`, and routes journal summarization (cheap/fast
lane) and post-trade strategy reasoning (reasoning lane) through `MidasRouter`
(`router/` PolicyEngine + Planner).

CSP Plan Rules (graded as written — do not alter targets here):
  1. Earnings window: 14–17 days before option expiry (inclusive)
  2. Strike distance: 2.0%–3.0% out-of-the-money (inclusive)
  3. Put delta magnitude: 0.15–0.25 (inclusive; accepts signed -0.20 or unsigned 0.20)
  4. Cash-secured: True (hard safety gate — naked puts grade F)
  5. Position size: exactly 1 contract
  6. Cycle profit target: $2,000.00 per cycle (preserved verbatim as written;
     known mismatch: 1-contract premiums typically run $30–$190)
  7. Pre-trade dilution screen: must be PASS (hard safety gate — FLAG grades F)

Paper-only: contains zero order-placement or broker-login code paths.
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union

_MIDAS_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_MIDAS_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
if _MIDAS_DIR not in sys.path:
    sys.path.insert(0, _MIDAS_DIR)

DEFAULT_JOURNAL_PATH = os.path.join(_MIDAS_DIR, "trade_journal.jsonl")
DEFAULT_LESSONS_PATH = os.path.join(_MIDAS_DIR, "lessons_learned.md")

# Written CSP Plan constants (preserved verbatim)
CSP_EARNINGS_DAYS_MIN = 14
CSP_EARNINGS_DAYS_MAX = 17
CSP_OTM_PCT_MIN = 2.0
CSP_OTM_PCT_MAX = 3.0
CSP_DELTA_MIN = 0.15
CSP_DELTA_MAX = 0.25
CSP_REQUIRED_CONTRACTS = 1
CSP_CYCLE_PROFIT_TARGET_USD = 2000.0


@dataclass
class CSPSetup:
    """Structured setup parameters evaluated against the written CSP plan."""

    earnings_days_before_expiry: Optional[int] = None
    strike_otm_pct: Optional[float] = None
    delta: Optional[float] = None
    cash_secured: bool = True
    contracts: int = 1
    spot_price: Optional[float] = None
    strike_price: Optional[float] = None
    premium_usd: Optional[float] = None
    realized_pnl_usd: Optional[float] = None
    cycle_profit_target_usd: float = CSP_CYCLE_PROFIT_TARGET_USD

    def resolved_otm_pct(self) -> Optional[float]:
        """Return explicit strike_otm_pct, or compute put OTM% from spot & strike."""
        if self.strike_otm_pct is not None:
            return round(float(self.strike_otm_pct), 4)
        if (
            self.spot_price is not None
            and self.strike_price is not None
            and self.spot_price > 0
        ):
            return round(((self.spot_price - self.strike_price) / self.spot_price) * 100.0, 4)
        return None

    def resolved_abs_delta(self) -> Optional[float]:
        """Normalize put delta to positive magnitude (e.g. -0.20 -> 0.20)."""
        if self.delta is None:
            return None
        return round(abs(float(self.delta)), 4)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["resolved_otm_pct"] = self.resolved_otm_pct()
        data["resolved_abs_delta"] = self.resolved_abs_delta()
        return data


@dataclass
class GradeEvaluation:
    """Detailed rule-by-rule grading output against the written CSP plan."""

    grade: str  # "A", "B", "C", "D", "F"
    setup_rules_passed: int
    setup_rules_total: int
    rule_checks: Dict[str, Optional[bool]]
    violations: List[str]
    dilution_status: str
    cycle_profit_target_usd: float
    cycle_profit_target_met: Optional[bool]
    profit_evaluated_usd: Optional[float]
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _extract_dilution_status(dilution_result: Any) -> str:
    """Normalize dilution screen result (str, dict, or DilutionScreenResult) to PASS/FLAG/UNKNOWN."""
    if dilution_result is None:
        return "UNKNOWN"
    if isinstance(dilution_result, str):
        val = dilution_result.strip().upper()
        return val if val in ("PASS", "FLAG") else "UNKNOWN"
    if isinstance(dilution_result, dict):
        val = str(dilution_result.get("status", "UNKNOWN")).strip().upper()
        return val if val in ("PASS", "FLAG") else "UNKNOWN"
    status = getattr(dilution_result, "status", None)
    if status:
        val = str(status).strip().upper()
        return val if val in ("PASS", "FLAG") else "UNKNOWN"
    return "UNKNOWN"


def _normalize_dilution_payload(dilution_result: Any) -> Dict[str, Any]:
    if isinstance(dilution_result, dict):
        payload = dict(dilution_result)
        payload["status"] = _extract_dilution_status(payload)
        return payload
    if hasattr(dilution_result, "to_dict"):
        return dilution_result.to_dict()
    return {"status": _extract_dilution_status(dilution_result)}


def evaluate_csp_setup(
    setup: Union[CSPSetup, Dict[str, Any]],
    dilution_result: Any = "PASS",
) -> GradeEvaluation:
    """
    Evaluate a CSP setup against the 5 CSP entry rules, the dilution screen gate,
    and the written $2,000-per-cycle profit target.

    Grading rules:
      - Hard risk gates (automatic F):
          * dilution_result == "FLAG"
          * cash_secured is False (naked put)
      - Entry rule compliance (5 rules):
          1. earnings_14_17_days: 14 <= earnings_days_before_expiry <= 17
          2. strike_2_3_pct_otm: 2.0 <= strike_otm_pct <= 3.0
          3. delta_015_025: 0.15 <= abs(delta) <= 0.25
          4. cash_secured: True
          5. one_contract: contracts == 1
      - Written $2,000/cycle target:
          * Evaluated whenever realized_pnl_usd or premium_usd is provided.
          * Missing the $2,000 target reduces an otherwise passing grade by one
            letter step (e.g., 5/5 setup rules + $120 premium -> B instead of A),
            explicitly surfacing the plan-vs-1-contract mismatch without mutating
            the written $2,000 target.
    """
    csp = setup if isinstance(setup, CSPSetup) else CSPSetup(**setup)
    dilution_status = _extract_dilution_status(dilution_result)

    violations: List[str] = []

    # 1. Earnings 14–17 days before expiry
    earnings_ok = (
        csp.earnings_days_before_expiry is not None
        and CSP_EARNINGS_DAYS_MIN <= int(csp.earnings_days_before_expiry) <= CSP_EARNINGS_DAYS_MAX
    )
    if not earnings_ok:
        violations.append(
            f"Earnings window violation: got {csp.earnings_days_before_expiry} days before expiry "
            f"(plan requires {CSP_EARNINGS_DAYS_MIN}-{CSP_EARNINGS_DAYS_MAX} days)."
        )

    # 2. Strike 2–3% OTM
    otm_pct = csp.resolved_otm_pct()
    otm_ok = otm_pct is not None and CSP_OTM_PCT_MIN <= otm_pct <= CSP_OTM_PCT_MAX
    if not otm_ok:
        violations.append(
            f"Strike OTM% violation: got {otm_pct}% (plan requires {CSP_OTM_PCT_MIN:.1f}-{CSP_OTM_PCT_MAX:.1f}% OTM)."
        )

    # 3. Delta 0.15–0.25
    abs_delta = csp.resolved_abs_delta()
    delta_ok = abs_delta is not None and CSP_DELTA_MIN <= abs_delta <= CSP_DELTA_MAX
    if not delta_ok:
        violations.append(
            f"Delta violation: got {abs_delta} (plan requires {CSP_DELTA_MIN:.2f}-{CSP_DELTA_MAX:.2f})."
        )

    # 4. Cash-secured
    cash_secured_ok = bool(csp.cash_secured)
    if not cash_secured_ok:
        violations.append("Hard gate violation: position is NOT cash-secured.")

    # 5. 1 contract
    one_contract_ok = int(csp.contracts) == CSP_REQUIRED_CONTRACTS
    if not one_contract_ok:
        violations.append(
            f"Contract size violation: got {csp.contracts} contracts (plan requires exactly {CSP_REQUIRED_CONTRACTS})."
        )

    # 6. Dilution screen gate
    dilution_ok = dilution_status == "PASS"
    if dilution_status == "FLAG":
        violations.append("Hard gate violation: pre-trade dilution screen returned FLAG.")
    elif dilution_status != "PASS":
        violations.append(f"Dilution screen not cleared (status={dilution_status}).")

    # 7. Written $2,000-per-cycle profit target (evaluated when premium or realized P&L is supplied)
    profit_eval: Optional[float] = (
        float(csp.realized_pnl_usd)
        if csp.realized_pnl_usd is not None
        else (float(csp.premium_usd) if csp.premium_usd is not None else None)
    )
    target = float(csp.cycle_profit_target_usd)
    target_met: Optional[bool] = None
    if profit_eval is not None:
        target_met = profit_eval >= target
        if not target_met:
            violations.append(
                f"Cycle profit target shortfall: ${profit_eval:,.2f} < ${target:,.2f} written cycle target."
            )

    rule_checks: Dict[str, Optional[bool]] = {
        "earnings_14_17_days": earnings_ok,
        "strike_2_3_pct_otm": otm_ok,
        "delta_015_025": delta_ok,
        "cash_secured": cash_secured_ok,
        "one_contract": one_contract_ok,
        "dilution_screen_pass": dilution_ok,
        "cycle_profit_target_2000": target_met,
    }

    setup_checks = [earnings_ok, otm_ok, delta_ok, cash_secured_ok, one_contract_ok]
    passed = sum(1 for c in setup_checks if c)
    total = len(setup_checks)

    # Determine letter grade
    if dilution_status == "FLAG" or not cash_secured_ok:
        grade = "F"
    else:
        # Base grade from 5 CSP setup rules
        base_scale = ["F", "F", "D", "C", "B", "A"]
        grade_idx = passed  # 0..5 -> base_scale[grade_idx]
        # Map to ordered ranks for optional target/unknown-dilution penalty
        rank_order = ["F", "D", "C", "B", "A"]
        base_letter = base_scale[grade_idx]
        rank = rank_order.index(base_letter)

        if target_met is False and rank > 0:
            rank -= 1
        if dilution_status != "PASS" and rank > 0:
            rank -= 1

        grade = rank_order[rank]

    summary = (
        f"Grade {grade}: {passed}/{total} CSP setup rules passed; "
        f"dilution={dilution_status}; "
        + (
            f"cycle_target(${target:,.0f})={'MET' if target_met else 'MISSED'} (${profit_eval:,.2f})"
            if target_met is not None and profit_eval is not None
            else f"cycle_target(${target:,.0f})=NOT_EVALUATED"
        )
    )

    return GradeEvaluation(
        grade=grade,
        setup_rules_passed=passed,
        setup_rules_total=total,
        rule_checks=rule_checks,
        violations=violations,
        dilution_status=dilution_status,
        cycle_profit_target_usd=target,
        cycle_profit_target_met=target_met,
        profit_evaluated_usd=profit_eval,
        summary=summary,
    )


def sanitize_one_line_lesson(lesson: str) -> str:
    """Collapse whitespace/newlines so every journal lesson is strictly one line."""
    cleaned = re.sub(r"\s+", " ", (lesson or "").strip())
    return cleaned or "No lesson recorded."


@dataclass
class JournalEntry:
    """Structured paper-trade journal entry persisted to JSONL."""

    date: str
    ticker: str
    strategy: str
    setup: Dict[str, Any]
    dilution_screen: Dict[str, Any]
    expectation: str
    outcome: str
    grade: str
    one_line_lesson: str
    rule_checks: Dict[str, Optional[bool]] = field(default_factory=dict)
    violations: List[str] = field(default_factory=list)
    paper_only: bool = True
    entry_id: str = ""

    def __post_init__(self) -> None:
        self.ticker = self.ticker.strip().upper()
        self.one_line_lesson = sanitize_one_line_lesson(self.one_line_lesson)
        if not self.entry_id:
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            self.entry_id = f"{self.ticker}_{self.date}_{ts}"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JournalEntry":
        return cls(
            date=data["date"],
            ticker=data["ticker"],
            strategy=data["strategy"],
            setup=data.get("setup", {}),
            dilution_screen=data.get("dilution_screen", {"status": "UNKNOWN"}),
            expectation=data.get("expectation", ""),
            outcome=data.get("outcome", ""),
            grade=data.get("grade", "F"),
            one_line_lesson=data.get("one_line_lesson", ""),
            rule_checks=data.get("rule_checks", {}),
            violations=data.get("violations", []),
            paper_only=bool(data.get("paper_only", True)),
            entry_id=data.get("entry_id", ""),
        )


def append_lesson_to_markdown(
    entry: JournalEntry,
    lessons_path: str = DEFAULT_LESSONS_PATH,
) -> str:
    """
    Append the entry's one-line lesson to `lessons_learned.md` in Project Midas.
    Returns the formatted markdown block that was appended.
    """
    lesson_line = sanitize_one_line_lesson(entry.one_line_lesson)
    block = (
        f"\n## Trade {entry.ticker} ({entry.date}) [{entry.strategy} | Grade: {entry.grade}]\n"
        f"**Lesson**: {lesson_line}\n"
        f"---\n"
    )
    os.makedirs(os.path.dirname(os.path.abspath(lessons_path)), exist_ok=True)
    with open(lessons_path, "a", encoding="utf-8") as fh:
        fh.write(block)
    return block


class TradeJournal:
    """JSONL-backed paper trade journal with grading and lessons_learned.md sink."""

    def __init__(
        self,
        journal_path: str = DEFAULT_JOURNAL_PATH,
        lessons_path: str = DEFAULT_LESSONS_PATH,
    ) -> None:
        self.journal_path = journal_path
        self.lessons_path = lessons_path

    def build_entry(
        self,
        ticker: str,
        strategy: str,
        setup: Union[CSPSetup, Dict[str, Any]],
        dilution_screen: Any,
        expectation: str,
        outcome: str,
        one_line_lesson: str,
        date: Optional[str] = None,
        grade_override: Optional[str] = None,
    ) -> JournalEntry:
        """Build and grade a structured JournalEntry without persisting yet."""
        entry_date = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        csp = setup if isinstance(setup, CSPSetup) else CSPSetup(**setup)
        evaluation = evaluate_csp_setup(csp, dilution_result=dilution_screen)

        return JournalEntry(
            date=entry_date,
            ticker=ticker,
            strategy=strategy,
            setup=csp.to_dict(),
            dilution_screen=_normalize_dilution_payload(dilution_screen),
            expectation=expectation,
            outcome=outcome,
            grade=grade_override if grade_override is not None else evaluation.grade,
            one_line_lesson=one_line_lesson,
            rule_checks=evaluation.rule_checks,
            violations=evaluation.violations,
            paper_only=True,
        )

    def append_entry(
        self,
        entry: JournalEntry,
        append_lesson: bool = False,
    ) -> JournalEntry:
        """Persist a JournalEntry as one JSON line in the JSONL journal file."""
        os.makedirs(os.path.dirname(os.path.abspath(self.journal_path)), exist_ok=True)
        with open(self.journal_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry.to_dict(), sort_keys=False) + "\n")

        if append_lesson:
            append_lesson_to_markdown(entry, lessons_path=self.lessons_path)

        return entry

    def record_trade(
        self,
        ticker: str,
        strategy: str,
        setup: Union[CSPSetup, Dict[str, Any]],
        dilution_screen: Any,
        expectation: str,
        outcome: str,
        one_line_lesson: str,
        date: Optional[str] = None,
        grade_override: Optional[str] = None,
        append_lesson: bool = True,
    ) -> JournalEntry:
        """Grade, persist to JSONL, and optionally append lesson to lessons_learned.md."""
        entry = self.build_entry(
            ticker=ticker,
            strategy=strategy,
            setup=setup,
            dilution_screen=dilution_screen,
            expectation=expectation,
            outcome=outcome,
            one_line_lesson=one_line_lesson,
            date=date,
            grade_override=grade_override,
        )
        return self.append_entry(entry, append_lesson=append_lesson)

    def load_entries(self, ticker: Optional[str] = None) -> List[JournalEntry]:
        """Read persisted JournalEntry rows from the JSONL file."""
        if not os.path.exists(self.journal_path):
            return []
        entries: List[JournalEntry] = []
        target_ticker = ticker.strip().upper() if ticker else None
        with open(self.journal_path, "r", encoding="utf-8") as fh:
            for line in fh:
                raw = line.strip()
                if not raw:
                    continue
                entry = JournalEntry.from_dict(json.loads(raw))
                if target_ticker is None or entry.ticker == target_ticker:
                    entries.append(entry)
        return entries

    def summarize_recent(self, limit: int = 10, midas_router: Any = None) -> str:
        """
        Summarize recent journal entries using the Aergia router's cheap/fast lane
        (`MidasRouter.summarize_journal` -> `task_type="speed"`).
        """
        entries = self.load_entries()[-limit:]
        if not entries:
            return "No journal entries to summarize."

        from midas_router import get_midas_router

        router_client = midas_router if midas_router is not None else get_midas_router()
        digest_lines = [
            f"- {e.date} | {e.ticker} | {e.strategy} | Grade {e.grade} | "
            f"Dilution: {e.dilution_screen.get('status')} | Lesson: {e.one_line_lesson}"
            for e in entries
        ]
        prompt = (
            "Summarize recurring strengths, CSP plan violations, and actionable lessons "
            "from these paper-trade journal entries:\n"
            + "\n".join(digest_lines)
        )
        res = router_client.summarize_journal(prompt)
        return res.content

    def critique_entry(self, entry: JournalEntry, midas_router: Any = None) -> str:
        """
        Run deep strategy critique on a trade entry using the Aergia router's
        reasoning lane (`MidasRouter.reason_strategy` -> `task_type="reasoning"`).
        """
        from midas_router import get_midas_router

        router_client = midas_router if midas_router is not None else get_midas_router()
        prompt = (
            f"Critique this paper trade against the written CSP plan:\n"
            f"{json.dumps(entry.to_dict(), indent=2)}\n\n"
            "Return concise feedback and one improved rule-adherence action for the next cycle."
        )
        res = router_client.reason_strategy(prompt)
        return res.content
