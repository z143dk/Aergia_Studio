"""
Static & runtime safety-boundary audit for TSX Assist.

Verifies the non-negotiable ForgeHacks boundary:
    - Warnings only; never steering, brake, or throttle.
    - Zero vehicle-control imports, functions, or CAN/OBD actuator patterns anywhere.
    - Safety boundary and Dec 17 baseline disclosure explicitly present in README & demo script.
"""

from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from engine import SAFETY_MODE, VEHICLE_CONTROL_CAPABLE  # noqa: E402

FORBIDDEN_IMPORTS = {
    "can",
    "cantools",
    "obd",
    "python_can",
    "udsoncan",
    "j1939",
    "carla",
    "opendbc",
    "cereal",
}

FORBIDDEN_CODE_PATTERNS = [
    re.compile(r"\b(?:set|apply|send|write|command)_(?:steer|steering|brake|braking|throttle|torque|accel)\b", re.I),
    re.compile(r"\b(?:engage|activate)_(?:autopilot|steering|braking|cruise)\b", re.I),
    re.compile(r"\bsend_can_(?:msg|frame|message)\b", re.I),
    re.compile(r"\bobd_write\b", re.I),
]


class SafetyBoundaryTests(unittest.TestCase):
    def test_runtime_safety_flags(self) -> None:
        self.assertEqual(SAFETY_MODE, "WARNINGS_ONLY_ADVISORY")
        self.assertIs(VEHICLE_CONTROL_CAPABLE, False)

    def test_no_vehicle_control_imports_or_code(self) -> None:
        checked_files = 0
        for ext in ("*.py", "*.js"):
            for path in BASE_DIR.rglob(ext):
                if path.name == "test_safety_boundary.py":
                    continue
                checked_files += 1
                text = path.read_text(encoding="utf-8")
                for pat in FORBIDDEN_CODE_PATTERNS:
                    self.assertIsNone(
                        pat.search(text),
                        f"Forbidden vehicle-control pattern {pat.pattern} found in {path}",
                    )
                if path.suffix == ".py":
                    tree = ast.parse(text, filename=str(path))
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            for alias in node.names:
                                root = alias.name.split(".")[0].lower()
                                self.assertNotIn(root, FORBIDDEN_IMPORTS, f"Forbidden import {root} in {path}")
                        elif isinstance(node, ast.ImportFrom) and node.module:
                            root = node.module.split(".")[0].lower()
                            self.assertNotIn(root, FORBIDDEN_IMPORTS, f"Forbidden from-import {root} in {path}")

        self.assertGreaterEqual(checked_files, 10)

    def test_readme_and_demo_disclosures(self) -> None:
        readme = (BASE_DIR / "README.md").read_text(encoding="utf-8").lower()
        demo = (BASE_DIR / "docs" / "DEMO_SCRIPT.md").read_text(encoding="utf-8").lower()

        for phrase in [
            "warnings only",
            "steering",
            "brake",
            "throttle",
            "dec 17",
            "dashboard mockup",
            "architecture map",
            "offline lane-detection starter",
            "synthetic-video test",
            "dec 20–27",
        ]:
            self.assertIn(phrase, readme, f"README missing required disclosure/safety phrase: {phrase}")

        for phrase in ["warnings only", "never steers", "never brakes", "dec 17", "draft for daniel"]:
            self.assertIn(phrase, demo, f"DEMO_SCRIPT missing required safety/draft phrase: {phrase}")


if __name__ == "__main__":
    unittest.main()
