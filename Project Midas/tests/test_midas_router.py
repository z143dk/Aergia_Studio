"""Unit tests verifying Project Midas strategy calls route via router/ PolicyEngine + Planner."""

from __future__ import annotations

import json
import os
import sys
import unittest
import warnings

_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_MIDAS_DIR = os.path.dirname(_TESTS_DIR)
_REPO_ROOT = os.path.dirname(_MIDAS_DIR)
for p in (_REPO_ROOT, _MIDAS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from router.executor import ExecutionEngine
from router.planner import Planner
from router.policy import PolicyEngine
from router.registry import ProviderIDs

from deepseek_brain import DeepSeekBrain
from midas_router import MidasRouter
from midas_strategist import MidasStrategist


class _MockProvider:
    def __init__(self, provider_id: str, model: str, response_fn=None, fail: bool = False):
        self.provider_id = provider_id
        self.model = model
        self.response_fn = response_fn
        self.fail = fail
        self.calls = []

    def generate(self, prompt: str, system_prompt: str = "", **kwargs):
        self.calls.append({"prompt": prompt, "system_prompt": system_prompt, "kwargs": kwargs})
        if self.fail:
            raise RuntimeError(f"simulated failure on {self.provider_id}")
        content = self.response_fn(prompt, system_prompt) if self.response_fn else f"reply:{self.provider_id}"
        return {"content": content, "model": self.model, "raw": {"provider": self.provider_id}}


class _MockRegistry:
    def __init__(self, providers):
        self._providers = dict(providers)

    def has(self, provider_id: str) -> bool:
        return provider_id in self._providers

    def get(self, provider_id: str):
        if provider_id not in self._providers:
            raise KeyError(provider_id)
        return self._providers[provider_id]

    def list_ids(self):
        return list(self._providers.keys())


class TestMidasRouterWiring(unittest.TestCase):
    def _build_router(self, fail_r1: bool = False):
        plan_json = json.dumps(
            {
                "goal": "Evaluate MSFT CSP",
                "steps": [
                    {
                        "step_id": 1,
                        "task_type": "speed",
                        "prompt": "Scan MSFT dilution and IV",
                        "depends_on": [],
                        "output_key": "scan_out",
                    },
                    {
                        "step_id": 2,
                        "task_type": "reasoning",
                        "prompt": "Reason CSP trade given {{scan_out}}",
                        "depends_on": [1],
                        "output_key": "decision",
                    },
                ],
            }
        )

        def r1_reply(prompt, _sys):
            if "Aergia Orchestrator Planner" in prompt:
                return plan_json
            return "R1_STRATEGY_REASONING"

        providers = {
            ProviderIDs.OLLAMA_LOCAL: _MockProvider(ProviderIDs.OLLAMA_LOCAL, "gemma2:2b"),
            ProviderIDs.GOOGLE_GEMINI_FLASH: _MockProvider(ProviderIDs.GOOGLE_GEMINI_FLASH, "gemini-1.5-flash"),
            ProviderIDs.OPENROUTER_DEEPSEEK_V3: _MockProvider(ProviderIDs.OPENROUTER_DEEPSEEK_V3, "deepseek/deepseek-chat"),
            ProviderIDs.OPENROUTER_DEEPSEEK_R1: _MockProvider(
                ProviderIDs.OPENROUTER_DEEPSEEK_R1,
                "deepseek/deepseek-r1",
                response_fn=r1_reply,
                fail=fail_r1,
            ),
        }
        reg = _MockRegistry(providers)
        policy = PolicyEngine(reg)
        executor = ExecutionEngine(reg, policy)
        planner = Planner(executor)
        return MidasRouter(registry=reg, policy=policy, executor=executor, planner=planner), providers

    def test_scan_and_journal_summary_use_cheap_fast_lane(self):
        mr, _ = self._build_router()
        scan_res = mr.scan("Scan watchlist for 2-3% OTM CSPs")
        sum_res = mr.summarize_journal("Summarize last 5 paper trades")

        self.assertEqual(scan_res.provider_id, ProviderIDs.OLLAMA_LOCAL)
        self.assertEqual(sum_res.provider_id, ProviderIDs.OLLAMA_LOCAL)
        self.assertNotEqual(scan_res.provider_id, ProviderIDs.OPENROUTER_DEEPSEEK_R1)

    def test_strategy_reasoning_uses_reasoning_lane_with_fallback(self):
        mr, _ = self._build_router(fail_r1=False)
        res = mr.reason_strategy("Evaluate MSFT 410P CSP")
        self.assertEqual(res.provider_id, ProviderIDs.OPENROUTER_DEEPSEEK_R1)
        self.assertFalse(res.used_fallback)
        self.assertEqual(res.content, "R1_STRATEGY_REASONING")

        # When primary reasoning provider fails, PolicyEngine fallback takes over automatically
        mr_fb, _ = self._build_router(fail_r1=True)
        fb_res = mr_fb.reason_strategy("Evaluate MSFT 410P CSP")
        self.assertEqual(fb_res.provider_id, ProviderIDs.GOOGLE_GEMINI_FLASH)
        self.assertTrue(fb_res.used_fallback)

    def test_planner_multi_step_strategy_execution(self):
        mr, _ = self._build_router()
        out = mr.plan_and_execute_strategy("Evaluate MSFT CSP")
        self.assertEqual(len(out["steps"]), 2)
        self.assertEqual(out["steps"][0]["task_type"], "speed")
        self.assertEqual(out["steps"][0]["provider_id"], ProviderIDs.OLLAMA_LOCAL)
        self.assertEqual(out["steps"][1]["task_type"], "reasoning")
        self.assertEqual(out["steps"][1]["provider_id"], ProviderIDs.OPENROUTER_DEEPSEEK_R1)
        self.assertIn("reply:ollama_local", out["steps"][1]["prompt"])

    def test_paper_only_guard_blocks_broker_lanes(self):
        mr, _ = self._build_router()
        for blocked in ("trading", "finance", "financial_analysis", "stock", "crypto"):
            with self.assertRaises(ValueError):
                mr.decide(blocked)

    def test_midas_strategist_routes_via_policy_and_planner(self):
        mr, providers = self._build_router()
        bot = MidasStrategist(midas_router=mr)

        scan_reply = bot.ask("Scan for liquid options", mode="scan")
        strat_reply = bot.ask("Evaluate CSP setup", mode="strategy")
        plan_out = bot.plan("Evaluate MSFT CSP")

        self.assertEqual(scan_reply, "reply:ollama_local")
        self.assertEqual(strat_reply, "R1_STRATEGY_REASONING")
        self.assertEqual(len(plan_out["steps"]), 2)
        self.assertGreaterEqual(len(providers[ProviderIDs.OPENROUTER_DEEPSEEK_R1].calls), 2)

    def test_deepseek_brain_compat_wrapper_warns_and_routes_reasoning(self):
        mr, _ = self._build_router()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            brain = DeepSeekBrain(midas_router=mr)
            self.assertTrue(any(issubclass(w.category, DeprecationWarning) for w in caught))

        out = brain.reason("MSFT dilution PASS, delta -0.20", "Does this meet CSP plan?")
        self.assertEqual(out, "R1_STRATEGY_REASONING")
        self.assertEqual(brain.scan("MSFT", "Quick check"), "reply:ollama_local")
        self.assertEqual(brain.summarize("3 trades logged"), "reply:ollama_local")


if __name__ == "__main__":
    unittest.main()
