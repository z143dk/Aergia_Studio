"""
Integration tests for tsx-assist/server.py local API, byte-range streaming,
false-alarm review persistence, and trip log export endpoints.
"""

from __future__ import annotations

import json
import sys
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from server import create_server  # noqa: E402


class ServerApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server(host="127.0.0.1", port=0)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _get_json(self, path: str) -> dict:
        with urlopen(f"{self.base_url}{path}") as resp:
            self.assertEqual(resp.status, 200)
            return json.loads(resp.read().decode("utf-8"))

    def test_health_and_clips(self) -> None:
        health = self._get_json("/api/health")
        self.assertTrue(health["ok"])
        self.assertEqual(health["safety_mode"], "WARNINGS_ONLY_ADVISORY")
        self.assertIs(health["vehicle_control_capable"], False)

        clips = self._get_json("/api/clips")["clips"]
        stems = {c["clip_stem"] for c in clips}
        self.assertIn("synthetic_highway_test", stems)
        self.assertIn("sample_hampton_gloucester_simulated", stems)

    def test_trip_payload_range_streaming_and_exports(self) -> None:
        stem = "sample_hampton_gloucester_simulated"
        trip = self._get_json(f"/api/trips/{stem}")
        self.assertGreater(len(trip["frames"]), 300)
        self.assertIsNotNone(trip["video_urls"]["annotated"])

        # Byte-range video request for HTML5 seeking
        req = Request(
            f"{self.base_url}{trip['video_urls']['annotated']}",
            headers={"Range": "bytes=0-1023"},
        )
        with urlopen(req) as resp:
            self.assertEqual(resp.status, 206)
            self.assertEqual(len(resp.read()), 1024)

        # Trip log exports
        for fmt in ("json", "csv", "false_alarms_jsonl", "false_alarms_csv"):
            with urlopen(f"{self.base_url}/api/export/{stem}?format={fmt}") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("attachment;", resp.headers.get("Content-Disposition", ""))
                self.assertGreater(len(resp.read()), 50)

    def test_false_alarm_review_roundtrip(self) -> None:
        stem = "synthetic_highway_test"
        trip = self._get_json(f"/api/trips/{stem}")
        rec = trip["false_alarm_records"][0]
        orig_status = rec["review_status"]
        orig_reason = rec.get("reason_tag", "")
        orig_note = rec.get("note", "")

        try:
            body = json.dumps(
                {
                    "event_id": rec["event_id"],
                    "review_status": "CONFIRMED",
                    "reason_tag": "",
                    "note": "Verified in automated API test",
                }
            ).encode("utf-8")
            req = Request(
                f"{self.base_url}/api/false-alarms/{stem}",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["record"]["review_status"], "CONFIRMED")
        finally:
            # Restore prior review state cleanly so repo artifacts stay deterministic
            restore = json.dumps(
                {
                    "event_id": rec["event_id"],
                    "review_status": orig_status,
                    "reason_tag": orig_reason,
                    "note": orig_note,
                }
            ).encode("utf-8")
            req = Request(
                f"{self.base_url}/api/false-alarms/{stem}",
                data=restore,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req):
                pass


if __name__ == "__main__":
    unittest.main()
