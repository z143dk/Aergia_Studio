"""Unit tests for Project Midas trade journal and CSP plan grading logic."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_MIDAS_DIR = os.path.dirname(_TESTS_DIR)
_REPO_ROOT = os.path.dirname(_MIDAS_DIR)
for p in (_REPO_ROOT, _MIDAS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from dilution_screen import screen_dilution
from journal import (
    CSP_CYCLE_PROFIT_TARGET_USD,
    CSPSetup,
    TradeJournal,
    append_lesson_to_markdown,
    evaluate_csp_setup,
)


class _StubResult:
    def __init__(self, content: str, task_type: str):
        self.content = content
        self.task_type = task_type


class _StubMidasRouter:
    def __init__(self):
        self.calls = []

    def summarize_journal(self, prompt: str, **kwargs):
        self.calls.append(("speed", "summarize_journal", prompt))
        return _StubResult("Summary: stick to 14-17 DTE earnings window.", "speed")

    def reason_strategy(self, prompt: str, **kwargs):
        self.calls.append(("reasoning", "reason_strategy", prompt))
        return _StubResult("Critique: setup respected all 5 CSP rules.", "reasoning")


class TestCSPGrading(unittest.TestCase):
    def _clean_setup(self, **overrides) -> CSPSetup:
        base = dict(
            earnings_days_before_expiry=15,
            strike_otm_pct=2.5,
            delta=-0.20,
            cash_secured=True,
            contracts=1,
        )
        base.update(overrides)
        return CSPSetup(**base)

    def test_perfect_setup_meeting_written_target_grades_A(self):
        setup = self._clean_setup(premium_usd=2000.0)
        res = evaluate_csp_setup(setup, dilution_result="PASS")
        self.assertEqual(res.grade, "A")
        self.assertEqual(res.setup_rules_passed, 5)
        self.assertEqual(res.cycle_profit_target_usd, CSP_CYCLE_PROFIT_TARGET_USD)
        self.assertTrue(res.cycle_profit_target_met)
        self.assertEqual(res.violations, [])

    def test_perfect_setup_without_premium_grades_A(self):
        setup = self._clean_setup()
        res = evaluate_csp_setup(setup, dilution_result="PASS")
        self.assertEqual(res.grade, "A")
        self.assertIsNone(res.cycle_profit_target_met)
        self.assertEqual(res.rule_checks["dilution_screen_pass"], True)

    def test_realistic_single_contract_premium_flags_2000_target_gap(self):
        # 1-contract premiums run $30-$190; graded strictly against written $2,000 target
        setup = self._clean_setup(premium_usd=120.0)
        res = evaluate_csp_setup(setup, dilution_result="PASS")
        self.assertEqual(res.cycle_profit_target_usd, 2000.0)
        self.assertFalse(res.cycle_profit_target_met)
        self.assertEqual(res.setup_rules_passed, 5)
        self.assertEqual(res.grade, "B")
        self.assertTrue(any("2,000.00" in v for v in res.violations))

    def test_dilution_flag_forces_grade_F_even_with_perfect_setup(self):
        soun_screen = screen_dilution("SOUN", mode="fixture")
        self.assertEqual(soun_screen.status, "FLAG")
        setup = self._clean_setup(premium_usd=2000.0)
        res = evaluate_csp_setup(setup, dilution_result=soun_screen)
        self.assertEqual(res.grade, "F")
        self.assertFalse(res.rule_checks["dilution_screen_pass"])

    def test_not_cash_secured_forces_grade_F(self):
        setup = self._clean_setup(cash_secured=False, premium_usd=2000.0)
        res = evaluate_csp_setup(setup, dilution_result="PASS")
        self.assertEqual(res.grade, "F")
        self.assertFalse(res.rule_checks["cash_secured"])

    def test_rule_boundaries_earnings_otm_delta_contracts(self):
        # Exact inclusive boundaries pass
        low_edge = self._clean_setup(earnings_days_before_expiry=14, strike_otm_pct=2.0, delta=0.15)
        high_edge = self._clean_setup(earnings_days_before_expiry=17, strike_otm_pct=3.0, delta=-0.25)
        self.assertEqual(evaluate_csp_setup(low_edge, "PASS").grade, "A")
        self.assertEqual(evaluate_csp_setup(high_edge, "PASS").grade, "A")

        # Spot + strike OTM calculation: (100 - 97.5) / 100 = 2.5%
        computed = self._clean_setup(strike_otm_pct=None, spot_price=100.0, strike_price=97.5)
        self.assertEqual(evaluate_csp_setup(computed, "PASS").grade, "A")

        # Single-rule misses lower grade by 1 step (A -> B when target not evaluated)
        self.assertEqual(evaluate_csp_setup(self._clean_setup(earnings_days_before_expiry=10), "PASS").grade, "B")
        self.assertEqual(evaluate_csp_setup(self._clean_setup(strike_otm_pct=4.5), "PASS").grade, "B")
        self.assertEqual(evaluate_csp_setup(self._clean_setup(delta=-0.32), "PASS").grade, "B")
        self.assertEqual(evaluate_csp_setup(self._clean_setup(contracts=2), "PASS").grade, "B")

        # Two setup rule misses -> C
        two_misses = self._clean_setup(earnings_days_before_expiry=21, contracts=3)
        res = evaluate_csp_setup(two_misses, "PASS")
        self.assertEqual(res.setup_rules_passed, 3)
        self.assertEqual(res.grade, "C")


class TestTradeJournalPersistence(unittest.TestCase):
    def test_jsonl_persistence_and_lessons_markdown_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            jpath = os.path.join(tmp, "trade_journal.jsonl")
            lpath = os.path.join(tmp, "lessons_learned.md")
            journal = TradeJournal(journal_path=jpath, lessons_path=lpath)

            msft_screen = screen_dilution("MSFT", mode="fixture")
            entry = journal.record_trade(
                date="2026-12-09",
                ticker="msft",
                strategy="CSP",
                setup=CSPSetup(
                    earnings_days_before_expiry=16,
                    spot_price=420.0,
                    strike_price=410.0,  # 2.38% OTM
                    delta=-0.20,
                    cash_secured=True,
                    contracts=1,
                    premium_usd=165.0,
                ),
                dilution_screen=msft_screen,
                expectation="Collect $165 paper premium; expire OTM before earnings.",
                outcome="Expired worthless (+$165 paper).",
                one_line_lesson="Wait for dilution PASS\nand verify 2-3% OTM before entry.",
                append_lesson=True,
            )

            self.assertEqual(entry.ticker, "MSFT")
            self.assertEqual(entry.grade, "B")  # 5/5 setup rules, $165 < $2,000 target
            self.assertTrue(entry.paper_only)
            self.assertNotIn("\n", entry.one_line_lesson)

            loaded = journal.load_entries()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].ticker, "MSFT")
            self.assertEqual(loaded[0].dilution_screen["status"], "PASS")
            self.assertEqual(journal.load_entries(ticker="SOUN"), [])

            with open(lpath, "r", encoding="utf-8") as fh:
                md = fh.read()
            self.assertIn("## Trade MSFT (2026-12-09) [CSP | Grade: B]", md)
            self.assertIn("Wait for dilution PASS and verify 2-3% OTM before entry.", md)

            # Explicit standalone append_lesson_to_markdown call also works
            block = append_lesson_to_markdown(entry, lessons_path=lpath)
            self.assertIn("**Lesson**:", block)

    def test_journal_router_calls_use_expected_lanes(self):
        with tempfile.TemporaryDirectory() as tmp:
            jpath = os.path.join(tmp, "trade_journal.jsonl")
            lpath = os.path.join(tmp, "lessons_learned.md")
            journal = TradeJournal(journal_path=jpath, lessons_path=lpath)
            entry = journal.record_trade(
                date="2026-12-09",
                ticker="AAPL",
                strategy="CSP",
                setup=CSPSetup(
                    earnings_days_before_expiry=15,
                    strike_otm_pct=2.5,
                    delta=-0.18,
                    cash_secured=True,
                    contracts=1,
                    premium_usd=95.0,
                ),
                dilution_screen="PASS",
                expectation="Hold to 50% paper profit.",
                outcome="Closed at +$50 paper.",
                one_line_lesson="Clean AAPL CSP execution; track 1-contract vs $2k target gap.",
                append_lesson=False,
            )

            stub = _StubMidasRouter()
            summary = journal.summarize_recent(limit=5, midas_router=stub)
            critique = journal.critique_entry(entry, midas_router=stub)

            self.assertIn("Summary:", summary)
            self.assertIn("Critique:", critique)
            self.assertEqual(stub.calls[0][0], "speed")
            self.assertEqual(stub.calls[1][0], "reasoning")


if __name__ == "__main__":
    unittest.main()
