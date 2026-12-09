"""
Midas Router — Paper-Only Strategy & Learning Loop Routing Facade.

Routes all Project Midas LLM calls through Aergia Studio's `router/` package
(`ProviderRegistry` + `PolicyEngine` + `ExecutionEngine` + `Planner`) rather
than hard-wiring any single model or provider.

Task-type lanes:
  - Scanning & journal summarization -> cheap/fast lane (`task_type="speed"`)
  - Strategy reasoning & multi-step planning -> reasoning lane (`task_type="reasoning"`,
    plus `Planner` for multi-step plans)

Hard line (paper-only):
  - Rejects live brokerage/order task types (`trading`, `finance`, `financial_analysis`,
    `stock`, `crypto`, `market`) so no call through MidasRouter can hit Schwab or
    Coinbase execution endpoints.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any, Dict, Optional

# Ensure Aergia_Studio repo root is importable regardless of CWD
_MIDAS_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_MIDAS_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from router.executor import ExecutionEngine, ExecutionResult
from router.planner import Planner
from router.policy import PolicyEngine, RoutingDecision
from router.registry import ProviderRegistry
from router.schemas import OrchestrationPlan, TaskRequest

logger = logging.getLogger(__name__)

# Canonical task types aligned with router/policy.py
TASK_SCAN = "speed"
TASK_JOURNAL_SUMMARY = "speed"
TASK_STRATEGY_REASONING = "reasoning"
TASK_CODE = "coding"

# Hard-line paper-only guard: never route brokerage/order-capable lanes here.
_BLOCKED_BROKER_TASKS = frozenset(
    {"trading", "finance", "financial_analysis", "stock", "crypto", "market"}
)


class MidasRouter:
    """
    Paper-only routing layer for Project Midas built on `router/`:
      - `PolicyEngine` selects primary + fallback providers by task type.
      - `ExecutionEngine` executes `TaskRequest` with automatic fallback.
      - `Planner` breaks multi-step strategy goals into routed plan steps.
    """

    def __init__(
        self,
        registry: Optional[ProviderRegistry] = None,
        policy: Optional[PolicyEngine] = None,
        executor: Optional[ExecutionEngine] = None,
        planner: Optional[Planner] = None,
    ) -> None:
        self.registry = registry if registry is not None else ProviderRegistry()
        self.policy = policy if policy is not None else PolicyEngine(self.registry)
        self.executor = (
            executor if executor is not None else ExecutionEngine(self.registry, self.policy)
        )
        self.planner = planner if planner is not None else Planner(self.executor)

    def _guard_task_type(self, task_type: str) -> str:
        normalized = (task_type or "").strip().lower()
        if normalized in _BLOCKED_BROKER_TASKS:
            raise ValueError(
                f"Task type '{task_type}' is blocked in paper-only MidasRouter "
                "(no broker or order-placement routing allowed)."
            )
        return normalized or TASK_SCAN

    def decide(
        self,
        task_type: str,
        payload: Optional[Dict[str, Any]] = None,
        prefer: Optional[str] = None,
    ) -> RoutingDecision:
        """Inspect the PolicyEngine routing decision without executing."""
        safe_task = self._guard_task_type(task_type)
        return self.policy.decide(task_type=safe_task, payload=payload or {}, prefer=prefer)

    def run_task(
        self,
        prompt: str,
        task_type: str,
        system_prompt: str = "",
        cost_sensitivity: str = "medium",
        **payload: Any,
    ) -> ExecutionResult:
        """Execute a single prompt through PolicyEngine + ExecutionEngine."""
        safe_task = self._guard_task_type(task_type)
        req = TaskRequest(
            prompt=prompt,
            task_type=safe_task,
            system_prompt=system_prompt or "",
            cost_sensitivity=cost_sensitivity,
            payload=dict(payload),
        )
        return self.executor.execute(req)

    def scan(
        self,
        prompt: str,
        system_prompt: str = "",
        **payload: Any,
    ) -> ExecutionResult:
        """Cheap/fast lane for watchlist scanning and initial triage."""
        default_sys = (
            "You are a concise paper-trading market scanner for Project Midas. "
            "Surface objective setup metrics only. Paper analysis only; never place orders."
        )
        return self.run_task(
            prompt=prompt,
            task_type=TASK_SCAN,
            system_prompt=system_prompt or default_sys,
            cost_sensitivity="high",
            **payload,
        )

    def summarize_journal(
        self,
        prompt: str,
        system_prompt: str = "",
        **payload: Any,
    ) -> ExecutionResult:
        """Cheap/fast lane for summarizing trade journal entries and lessons."""
        default_sys = (
            "You are a concise trading journal summarizer for Project Midas. "
            "Distill recurring rule violations and one-line lessons."
        )
        return self.run_task(
            prompt=prompt,
            task_type=TASK_JOURNAL_SUMMARY,
            system_prompt=system_prompt or default_sys,
            cost_sensitivity="high",
            **payload,
        )

    def reason_strategy(
        self,
        prompt: str,
        system_prompt: str = "",
        **payload: Any,
    ) -> ExecutionResult:
        """Reasoning lane for CSP / options strategy evaluation and post-trade critique."""
        default_sys = (
            "You are a conservative quantitative options strategist for Project Midas (paper-only). "
            "Protect capital above all else and evaluate setups strictly against the written plan."
        )
        return self.run_task(
            prompt=prompt,
            task_type=TASK_STRATEGY_REASONING,
            system_prompt=system_prompt or default_sys,
            cost_sensitivity="low",
            **payload,
        )

    def create_strategy_plan(self, goal: str) -> OrchestrationPlan:
        """Use the router Planner to decompose a multi-step paper strategy goal."""
        return self.planner.create_plan(goal)

    def plan_and_execute_strategy(self, goal: str) -> Dict[str, Any]:
        """Create and execute a multi-step paper strategy plan via router Planner."""
        plan = self.create_strategy_plan(goal)
        for step in plan.steps:
            self._guard_task_type(step.task_type)
        return self.planner.execute_plan(plan)


_default_midas_router: Optional[MidasRouter] = None


def get_midas_router() -> MidasRouter:
    """Lazy singleton accessor so imports have zero side effects during tests."""
    global _default_midas_router
    if _default_midas_router is None:
        _default_midas_router = MidasRouter()
    return _default_midas_router
