"""Unit tests for Project Midas pre-trade dilution screen (fixture & parser tests)."""

from __future__ import annotations

import os
import sys
import unittest

_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_MIDAS_DIR = os.path.dirname(_TESTS_DIR)
_REPO_ROOT = os.path.dirname(_MIDAS_DIR)
for p in (_REPO_ROOT, _MIDAS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from dilution_screen import (
    evaluate_dilution_metrics,
    parse_atm_from_filing_text,
    screen_dilution,
)


class TestDilutionScreenFixtures(unittest.TestCase):
    def test_soun_reference_case_flags(self):
        res = screen_dilution("SOUN", mode="fixture")
        self.assertEqual(res.ticker, "SOUN")
        self.assertEqual(res.status, "FLAG")
        self.assertEqual(res.data_source, "fixture")
        self.assertEqual(res.shares_start, 241_000_000)
        self.assertEqual(res.shares_end, 390_000_000)
        self.assertGreater(res.shares_change_pct, 60.0)
        self.assertTrue(res.active_atm)
        self.assertEqual(res.atm_program_usd, 300_000_000.0)
        self.assertTrue(any("ATM" in r for r in res.reasons))
        self.assertTrue(any("Shares outstanding expanded" in r for r in res.reasons))

    def test_clean_control_ticker_msft_passes(self):
        res = screen_dilution("MSFT", mode="fixture")
        self.assertEqual(res.ticker, "MSFT")
        self.assertEqual(res.status, "PASS")
        self.assertEqual(res.data_source, "fixture")
        self.assertFalse(res.active_atm)
        self.assertLess(res.shares_change_pct, 0.0)

    def test_clean_control_ticker_aapl_passes(self):
        res = screen_dilution("aapl", mode="fixture")
        self.assertEqual(res.ticker, "AAPL")
        self.assertEqual(res.status, "PASS")
        self.assertFalse(res.active_atm)
        self.assertLess(res.shares_change_pct, -1.0)

    def test_unknown_ticker_in_fixture_mode_fails_safe(self):
        res = screen_dilution("UNKNOWN_XYZ", mode="fixture")
        self.assertEqual(res.status, "FLAG")
        self.assertEqual(res.data_source, "fixture_missing")


class TestDilutionEvaluationLogic(unittest.TestCase):
    def test_share_growth_alone_triggers_flag(self):
        res = evaluate_dilution_metrics(
            ticker="TEST",
            shares_series=[
                {"date": "2024-01-01", "shares": 100_000_000},
                {"date": "2025-01-01", "shares": 115_000_000},
            ],
            active_atm=False,
        )
        self.assertEqual(res.status, "FLAG")
        self.assertEqual(res.shares_change_pct, 15.0)

    def test_active_atm_alone_triggers_flag(self):
        res = evaluate_dilution_metrics(
            ticker="TEST",
            shares_series=[
                {"date": "2024-01-01", "shares": 100_000_000},
                {"date": "2025-01-01", "shares": 101_000_000},
            ],
            active_atm=True,
            atm_program_usd=150_000_000.0,
        )
        self.assertEqual(res.status, "FLAG")
        self.assertTrue(res.active_atm)

    def test_missing_share_data_fails_safe(self):
        res = evaluate_dilution_metrics(
            ticker="EMPTY",
            shares_series=[],
            active_atm=False,
        )
        self.assertEqual(res.status, "FLAG")


class TestATMFilingTextParser(unittest.TestCase):
    def test_detects_soun_300m_equity_atm(self):
        text = (
            "<p>This registration statement contains a base prospectus and a "
            "sales agreement prospectus for the purpose of implementing a "
            "$300,000,000 &ldquo;at-the-market&rdquo; offering program of our "
            "Class A common stock under an equity distribution agreement.</p>"
        )
        active, amount, evidence = parse_atm_from_filing_text(text)
        self.assertTrue(active)
        self.assertEqual(amount, 300_000_000.0)
        self.assertTrue(len(evidence) >= 1)

    def test_guards_against_sec_double_million_typo(self):
        text = (
            "a sales agreement prospectus for the purpose of implementing a "
            "$250,000,000 million at-the-market offering program of common stock."
        )
        active, amount, _ = parse_atm_from_filing_text(text)
        self.assertTrue(active)
        self.assertEqual(amount, 250_000_000.0)

    def test_ignores_debt_only_shelf_boilerplate(self):
        text = (
            "Underwriters may be involved in any at the market offering of debt securities "
            "by or on our behalf. Underwriters may sell debt securities to or through dealers."
        )
        active, amount, evidence = parse_atm_from_filing_text(text)
        self.assertFalse(active)
        self.assertIsNone(amount)
        self.assertEqual(evidence, [])


if __name__ == "__main__":
    unittest.main()
