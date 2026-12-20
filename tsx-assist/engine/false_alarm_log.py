"""
False-alarm log storage and review workflow for TSX Assist.

Tracks both:
    1. Automatically flagged false-alarm candidates (e.g., transient <0.55s spikes,
       severe sun-glare frames, or marginal lane-confidence events).
    2. Driver / reviewer classifications (CONFIRMED, FALSE_ALARM, NEEDS_REVIEW)
       with structured reason codes (shadow, bridge_joint, sun_glare, merge_lane,
       construction, camera_shake, other) persisted locally in JSONL.

SAFETY BOUNDARY:
    Logging and diagnostic calibration only. Zero vehicle-control capability.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .thresholds import WarningEpisode

VALID_STATUSES = {"UNREVIEWED", "AUTO_FLAGGED_CANDIDATE", "CONFIRMED", "FALSE_ALARM", "NEEDS_REVIEW"}
VALID_REASONS = {
    "",
    "shadow",
    "bridge_joint",
    "sun_glare",
    "merge_lane",
    "construction",
    "camera_shake",
    "transient_short_duration",
    "high_sun_glare_frame",
    "low_lane_confidence_margin",
    "other",
}


class FalseAlarmLog:
    """Persistent JSONL log of warning reviews and false-alarm annotations per clip."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def seed_from_episodes(self, clip_name: str, episodes: List[WarningEpisode]) -> List[Dict[str, Any]]:
        """
        Merge detector episodes with any existing user reviews for this clip.
        Auto-flagged candidates are always logged so judges and Daniel can inspect
        false-alarm behavior immediately after a detector run.
        """
        existing = {rec["event_id"]: rec for rec in self.load_all() if rec.get("clip_name") == clip_name}
        merged: List[Dict[str, Any]] = []

        for ep in episodes:
            prior = existing.get(ep.event_id)
            if prior and prior.get("review_status") in {"CONFIRMED", "FALSE_ALARM", "NEEDS_REVIEW"}:
                record = dict(prior)
                record.update(
                    {
                        "code": ep.code,
                        "severity": ep.severity,
                        "category": ep.category,
                        "start_s": ep.start_s,
                        "end_s": ep.end_s,
                        "duration_s": ep.duration_s,
                        "peak_value": ep.peak_value,
                        "unit": ep.unit,
                        "auto_false_alarm_candidate": ep.auto_false_alarm_candidate,
                        "auto_flag_reasons": ep.auto_flag_reasons,
                    }
                )
            else:
                record = {
                    "clip_name": clip_name,
                    "event_id": ep.event_id,
                    "code": ep.code,
                    "severity": ep.severity,
                    "category": ep.category,
                    "message": ep.message,
                    "start_s": ep.start_s,
                    "end_s": ep.end_s,
                    "duration_s": ep.duration_s,
                    "peak_value": ep.peak_value,
                    "unit": ep.unit,
                    "auto_false_alarm_candidate": ep.auto_false_alarm_candidate,
                    "auto_flag_reasons": ep.auto_flag_reasons,
                    "review_status": (
                        "AUTO_FLAGGED_CANDIDATE" if ep.auto_false_alarm_candidate else "UNREVIEWED"
                    ),
                    "reason_tag": ep.auto_flag_reasons[0] if ep.auto_flag_reasons else "",
                    "note": (
                        "Auto-flagged by false-alarm heuristic — verify in video playback."
                        if ep.auto_false_alarm_candidate
                        else ""
                    ),
                    "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
            merged.append(record)

        self._write_all(merged)
        return merged

    def update_review(
        self,
        clip_name: str,
        event_id: str,
        review_status: str,
        reason_tag: str = "",
        note: str = "",
    ) -> Optional[Dict[str, Any]]:
        """Update a single warning event's review classification and persist."""
        if review_status not in VALID_STATUSES:
            raise ValueError(f"Invalid review_status: {review_status}")
        if reason_tag not in VALID_REASONS:
            reason_tag = "other"

        records = self.load_all()
        updated: Optional[Dict[str, Any]] = None
        for rec in records:
            if rec.get("clip_name") == clip_name and rec.get("event_id") == event_id:
                rec["review_status"] = review_status
                rec["reason_tag"] = reason_tag
                rec["note"] = note.strip()[:280]
                rec["updated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                updated = rec
                break

        if updated is not None:
            self._write_all(records)
        return updated

    def load_all(self) -> List[Dict[str, Any]]:
        if not self.log_path.exists():
            return []
        rows: List[Dict[str, Any]] = []
        with self.log_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return rows

    def summarize(self) -> Dict[str, Any]:
        rows = self.load_all()
        counts = {
            "total_events": len(rows),
            "confirmed": 0,
            "false_alarms": 0,
            "auto_flagged_candidates": 0,
            "needs_review": 0,
            "unreviewed": 0,
        }
        for r in rows:
            st = r.get("review_status", "UNREVIEWED")
            if st == "CONFIRMED":
                counts["confirmed"] += 1
            elif st == "FALSE_ALARM":
                counts["false_alarms"] += 1
            elif st == "AUTO_FLAGGED_CANDIDATE":
                counts["auto_flagged_candidates"] += 1
            elif st == "NEEDS_REVIEW":
                counts["needs_review"] += 1
            else:
                counts["unreviewed"] += 1
        return counts

    def _write_all(self, records: List[Dict[str, Any]]) -> None:
        with self.log_path.open("w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
