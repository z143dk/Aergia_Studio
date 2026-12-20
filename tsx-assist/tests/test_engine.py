"""
End-to-end and unit tests for the TSX Assist CV engine, warning thresholds,
and false-alarm logging.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from engine.detector import run_detector  # noqa: E402
from engine.false_alarm_log import FalseAlarmLog  # noqa: E402
from engine.sample_generator import generate_synthetic_highway_test  # noqa: E402
from engine.thresholds import WarningEvaluator, WarningThresholds  # noqa: E402


class EnginePipelineTests(unittest.TestCase):
    def test_synthetic_clip_end_to_end(self) -> None:
        clip_path = BASE_DIR / "samples" / "synthetic_highway_test.mp4"
        if not clip_path.exists():
            clip_path = generate_synthetic_highway_test(clip_path)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            summary = run_detector(
                video_path=clip_path,
                output_dir=out_dir,
                write_annotated=True,
            )

            self.assertEqual(summary["safety_mode"], "WARNINGS_ONLY_ADVISORY")
            self.assertIs(summary["vehicle_control_capable"], False)
            self.assertGreaterEqual(summary["video_meta"]["processed_frames"], 200)

            # Verify all expected output artifacts were written
            stem = clip_path.stem
            frames_path = out_dir / f"{stem}_frames.jsonl"
            summary_path = out_dir / f"{stem}_summary.json"
            fa_path = out_dir / f"{stem}_false_alarms.jsonl"
            csv_path = out_dir / f"{stem}_trip_log.csv"
            ann_path = out_dir / f"{stem}_annotated.mp4"

            for p in (frames_path, summary_path, fa_path, csv_path, ann_path):
                self.assertTrue(p.exists() and p.stat().st_size > 0, f"Missing or empty artifact: {p}")

            # Verify frame schema includes lane state, lead-car distance, warnings & timestamps
            first_line = json.loads(frames_path.read_text(encoding="utf-8").splitlines()[0])
            for key in ("timestamp_s", "lane_state", "lane_offset", "lead_car_distance_m", "warnings"):
                self.assertIn(key, first_line)

            # Verify expected real maneuvers fired real warnings
            codes = {ep["code"] for ep in summary["episodes"]}
            self.assertIn("LANE_DEPARTURE_LEFT", codes)
            self.assertIn("LANE_DRIFT_RIGHT", codes)
            self.assertIn("FORWARD_COLLISION_WARNING", codes)
            self.assertIn("LEAD_BRAKE_LIGHTS_CUE", codes)

            # Minimum measured lead distance should match the ~12m braking scenario within tolerance
            min_d = summary["metrics"]["min_lead_distance_m"]
            self.assertIsNotNone(min_d)
            self.assertTrue(9.0 <= min_d <= 15.5, f"Unexpected min_lead_distance_m: {min_d}")

    def test_simulated_hampton_gloucester_outputs(self) -> None:
        summary_path = BASE_DIR / "outputs" / "sample_hampton_gloucester_simulated_summary.json"
        self.assertTrue(summary_path.exists(), "Simulated Hampton-Gloucester output summary missing")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(summary["footage_label"], "SIMULATED_SAMPLE_CLIP")
        codes = {ep["code"] for ep in summary["episodes"]}
        self.assertIn("LANE_DEPARTURE_RIGHT", codes)
        self.assertIn("LANE_DEPARTURE_LEFT", codes)
        self.assertIn("FORWARD_COLLISION_WARNING", codes)
        self.assertIn("LOW_VISIBILITY_LANE_LOST", codes)
        self.assertGreaterEqual(summary["metrics"]["false_alarm_summary"]["auto_flagged_candidates"], 1)

    def test_hysteresis_and_false_alarm_log(self) -> None:
        ev = WarningEvaluator(WarningThresholds())
        # Brief 1-frame spike should NOT trigger lane departure (debounced)
        state, warns, sev = ev.evaluate_frame(
            frame_idx=0,
            timestamp_s=0.0,
            dt_s=0.067,
            lane_offset=-0.70,
            lane_confidence=0.90,
            glare_ratio=0.0,
            lead_car_detected=False,
            lead_distance_m=None,
            closing_rate_mps=None,
            ttc_s=None,
            brake_lights_cue=False,
        )
        self.assertEqual(state, "CENTERED")
        self.assertEqual(warns, [])
        self.assertEqual(sev, "NONE")

        # Sustained drift >= 0.25s DOES trigger lane departure
        for i in range(1, 8):
            state, warns, sev = ev.evaluate_frame(
                frame_idx=i,
                timestamp_s=i * 0.067,
                dt_s=0.067,
                lane_offset=-0.68,
                lane_confidence=0.90,
                glare_ratio=0.0,
                lead_car_detected=False,
                lead_distance_m=None,
                closing_rate_mps=None,
                ttc_s=None,
                brake_lights_cue=False,
            )
        self.assertEqual(state, "DEPARTURE_LEFT")
        self.assertEqual(sev, "WARNING")
        episodes = ev.finalize()
        self.assertGreaterEqual(len(episodes), 1)

        with tempfile.TemporaryDirectory() as tmp:
            fa = FalseAlarmLog(Path(tmp) / "fa.jsonl")
            fa.seed_from_episodes("unit_clip.mp4", episodes)
            updated = fa.update_review(
                clip_name="unit_clip.mp4",
                event_id=episodes[0].event_id,
                review_status="FALSE_ALARM",
                reason_tag="shadow",
                note="Overhead bridge beam",
            )
            self.assertIsNotNone(updated)
            self.assertEqual(updated["review_status"], "FALSE_ALARM")
            summary = fa.summarize()
            self.assertEqual(summary["false_alarms"], 1)


if __name__ == "__main__":
    unittest.main()
