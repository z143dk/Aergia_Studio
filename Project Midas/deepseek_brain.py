"""
Compatibility wrapper for legacy `DeepSeekBrain` imports.

DEPRECATED: Prefer `MidasRouter` (from `midas_router.py`), which routes directly
through Aergia Studio's `router/` package (`PolicyEngine` + `ExecutionEngine` + `Planner`)
without hard-wiring a single model or provider.
"""

import logging
import os
import sys
import warnings

# Ensure Project Midas and Aergia_Studio root are on sys.path
_MIDAS_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_MIDAS_DIR)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
if _MIDAS_DIR not in sys.path:
    sys.path.insert(0, _MIDAS_DIR)

from midas_router import MidasRouter, get_midas_router


class DeepSeekBrain:
    """
    Deprecated compatibility facade.

    Delegates all calls to `MidasRouter` (`router/` PolicyEngine + Planner)
    so no single model is hard-wired.
    """

    def __init__(self, midas_router: MidasRouter = None):
        warnings.warn(
            "DeepSeekBrain is deprecated; use MidasRouter from midas_router.py "
            "(routed via router/ PolicyEngine + Planner).",
            DeprecationWarning,
            stacklevel=2,
        )
        self.midas_router = midas_router if midas_router is not None else get_midas_router()
        # Preserve legacy `.router` attribute for callers inspecting it
        self.router = self.midas_router
        logging.info("DeepSeekBrain initialized via MidasRouter (PolicyEngine + Planner).")

    def reason(self, context, prompt):
        """
        Routes strategy reasoning through PolicyEngine using the 'reasoning' task type.

        Args:
            context (str): Market data, dilution screen, setup summary, etc.
            prompt (str): The specific strategy question.
        Returns:
            str: The reasoning output content.
        """
        full_system_prompt = (
            "You are a specialized Quant Trader AI (paper-only). "
            "You analyze market data logically and conservatively. "
            "You protect capital above all else."
        )
        full_user_prompt = f"CONTEXT:\n{context}\n\nQUESTION:\n{prompt}"
        result = self.midas_router.reason_strategy(
            prompt=full_user_prompt,
            system_prompt=full_system_prompt,
        )
        return result.content

    def scan(self, context, prompt):
        """Routes lightweight scanning through PolicyEngine using the cheap/fast task type."""
        full_user_prompt = f"CONTEXT:\n{context}\n\nSCAN:\n{prompt}"
        result = self.midas_router.scan(prompt=full_user_prompt)
        return result.content

    def summarize(self, text):
        """Routes journal/notes summarization through PolicyEngine using the cheap/fast task type."""
        result = self.midas_router.summarize_journal(prompt=text)
        return result.content


if __name__ == "__main__":
    brain = DeepSeekBrain()
    print("DeepSeekBrain compatibility wrapper initialized via MidasRouter.")

