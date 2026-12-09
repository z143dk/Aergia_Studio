import os
import sys

# Ensure Project Midas and Aergia_Studio root are on sys.path
_MIDAS_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_MIDAS_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
if _MIDAS_DIR not in sys.path:
    sys.path.insert(0, _MIDAS_DIR)

from midas_router import (
    MidasRouter,
    TASK_CODE,
    TASK_SCAN,
    TASK_STRATEGY_REASONING,
    get_midas_router,
)


class MidasStrategist:
    """
    Paper-only strategy and ThinkScript assistant routed through Aergia's
    `router/` package (`PolicyEngine` + `ExecutionEngine` + `Planner`).
    """

    def __init__(self, midas_router: MidasRouter = None):
        try:
            self.midas_router = midas_router if midas_router is not None else get_midas_router()
            self.registry = self.midas_router.registry
            print("Midas Brain ONLINE. Connected via Aergia Router (PolicyEngine + Planner).")
        except Exception as e:
            print(f"CRITICAL WARNING: Router Init Failed: {e}")
            self.midas_router = None
            self.registry = None

    def _task_type_for_mode(self, mode: str) -> str:
        normalized = (mode or "study").strip().lower()
        if normalized == "strategy":
            return TASK_STRATEGY_REASONING
        if normalized in ("scan", "explain", "summary", "summarize"):
            return TASK_SCAN
        return TASK_CODE

    def ask(self, prompt, mode="study"):
        """
        Routes a strategy/scan/ThinkScript request through Aergia's PolicyEngine.
        mode: 'study' (coding), 'scan' / 'explain' (cheap/fast speed), 'strategy' (reasoning)
        """
        # Pre-baked Expert Requests (Shortcuts)
        if "option hacker" in prompt.lower() or "unusual flow" in prompt.lower():
            prompt = (
                "Write a thinkScript for an Option Hacker scan that finds options where "
                "the current volume is at least 2x the open interest and the volume is greater than 1,000 contracts. "
                "Explain how to paste this into the Custom Filter."
            )
            mode = "scan"
        elif "flow sentiment" in prompt.lower() or "ask vs bid" in prompt.lower():
            prompt = (
                "Write a thinkScript column for a ToS Watchlist that shows the percentage of trades "
                "hitting the Ask vs the Bid for the current day to measure Flow Sentiment."
            )
            mode = "study"
        elif "alert" in prompt.lower() and "block" in prompt.lower():
            prompt = (
                "Write a thinkScript alert for ToS that triggers when a single trade exceeds 5,000 contracts "
                "and the IV is increasing. Set Notify to Push."
            )
            mode = "study"

        base_instruction = ""

        if mode == "study" or mode == "scan":
            base_instruction = (
                "You are an expert ThinkScript developer for Thinkorswim. "
                "Output ONLY valid ThinkScript code that accomplishes the user's request. "
                "Include comments explaining how to use it (e.g., 'Paste into Scan tab'). "
            )
        elif mode == "strategy":
            base_instruction = (
                "You are an expert Options Strategist (paper-only). "
                "Evaluate or design a backtestable strategy with strict risk management "
                "and check every rule in the written trading plan."
            )
        elif mode == "explain":
            base_instruction = (
                "You are a helpful Options Mentor. Explain this concept simply and clearly. "
                "Use bullet points."
            )

        if not self.midas_router:
            return "Error: Brain Offline."

        task_type = self._task_type_for_mode(mode)
        try:
            result = self.midas_router.run_task(
                prompt=prompt,
                task_type=task_type,
                system_prompt=base_instruction,
            )
            return result.content
        except Exception as e:
            return f"Error contacting Midas Brain: {e}"

    def plan(self, goal: str):
        """Creates and executes a multi-step paper strategy plan via router Planner."""
        if not self.midas_router:
            return {"error": "Brain Offline."}
        return self.midas_router.plan_and_execute_strategy(goal)


if __name__ == "__main__":
    bot = MidasStrategist()
    print("Midas Strategist Initialized via PolicyEngine + Planner.")

