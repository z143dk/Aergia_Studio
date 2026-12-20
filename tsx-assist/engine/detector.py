"""
End-to-end TSX Assist detector pipeline and CLI.

Runs real frame-by-frame lane detection + lead-car detection + warning threshold
evaluation + false-alarm logging on any local MP4/MOV video clip, writing:
    - <clip_stem>_frames.jsonl        (frame-by-frame telemetry with timestamps)
    - <clip_stem>_summary.json        (trip metrics, episodes, thresholds, metadata)
    - <clip_stem>_false_alarms.jsonl  (false-alarm log seeded with auto-candidates + reviews)
    - <clip_stem>_trip_log.csv        (flat spreadsheet export of frame telemetry)
    - <clip_stem>_annotated.mp4       (optional H.264 video with advisory overlays)

Usage:
    python -m engine.detector samples/sample_hampton_gloucester_simulated.mp4
    python -m engine.detector clips/my_commute.mp4 --source-label "REAL_COMMUTE"

SAFETY BOUNDARY:
    Warnings only. Never steers, brakes, or controls throttle.
    Zero vehicle-control code exists anywhere in this module.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import SAFETY_MODE, VEHICLE_CONTROL_CAPABLE
from .false_alarm_log import FalseAlarmLog
from .lane_detector import LaneDetector
from .lead_car_detector import LeadCarDetector
from .thresholds import SAFETY_STATEMENT, WarningEvaluator, WarningThresholds
from .video_io import (
    AnnotatedVideoWriter,
    inspect_video,
    iter_video_frames,
    render_annotated_frame,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = BASE_DIR / "outputs"


def infer_footage_label(video_path: Path, explicit_label: Optional[str] = None) -> str:
    if explicit_label:
        return explicit_label
    name = video_path.name.lower()
    if "synthetic" in name:
        return "SYNTHETIC_TEST_CLIP"
    if "simulated" in name or "sample" in name:
        return "SIMULATED_SAMPLE_CLIP"
    return "USER_RECORDED_FOOTAGE"


def run_detector(
    video_path: Path | str,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    target_fps: float = 15.0,
    write_annotated: bool = True,
    thresholds: Optional[WarningThresholds] = None,
    footage_label: Optional[str] = None,
    max_frames: int = 0,
) -> Dict[str, Any]:
    """Run the complete TSX Assist vision pipeline on a video file."""
    vpath = Path(video_path).resolve()
    if not vpath.exists():
        raise FileNotFoundError(f"Video clip not found: {vpath}")

    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = vpath.stem

    meta = inspect_video(vpath)
    lane_det = LaneDetector()
    lead_det = LeadCarDetector()
    evaluator = WarningEvaluator(thresholds=thresholds)

    frames_jsonl_path = out_dir / f"{stem}_frames.jsonl"
    summary_json_path = out_dir / f"{stem}_summary.json"
    false_alarm_path = out_dir / f"{stem}_false_alarms.jsonl"
    csv_path = out_dir / f"{stem}_trip_log.csv"
    annotated_mp4_path = out_dir / f"{stem}_annotated.mp4"

    t0 = time.perf_counter()
    prev_ts: Optional[float] = None
    frame_records: List[Dict[str, Any]] = []

    lane_state_counts: Dict[str, int] = {}
    warning_code_frames: Dict[str, int] = {}
    min_lead_distance: Optional[float] = None
    lead_detected_frames = 0
    max_abs_offset = 0.0
    glare_frames = 0

    writer: Optional[AnnotatedVideoWriter] = None
    out_fps = min(int(round(meta.fps or 15)), int(round(target_fps))) if meta.fps else int(round(target_fps))
    out_fps = max(1, out_fps)

    if write_annotated:
        writer = AnnotatedVideoWriter(annotated_mp4_path, width=640, height=360, fps=out_fps)

    try:
        for frame_idx, ts_s, pil_img in iter_video_frames(vpath, target_fps=target_fps, max_frames=max_frames):
            dt_s = (ts_s - prev_ts) if (prev_ts is not None and ts_s > prev_ts) else (1.0 / out_fps)
            prev_ts = ts_s

            lane_obs = lane_det.detect(pil_img)
            lead_obs = lead_det.detect(pil_img, lane_obs=lane_obs, dt_s=dt_s)
            lane_state, warnings, highest_sev = evaluator.evaluate_frame(
                frame_idx=frame_idx,
                timestamp_s=ts_s,
                dt_s=dt_s,
                lane_offset=lane_obs.lane_offset,
                lane_confidence=lane_obs.lane_confidence,
                glare_ratio=lane_obs.glare_ratio,
                lead_car_detected=lead_obs.detected,
                lead_distance_m=lead_obs.distance_m,
                closing_rate_mps=lead_obs.closing_rate_mps,
                ttc_s=lead_obs.ttc_s,
                brake_lights_cue=lead_obs.brake_lights_cue,
            )

            lane_state_counts[lane_state] = lane_state_counts.get(lane_state, 0) + 1
            if lane_obs.lane_offset is not None and lane_obs.lane_confidence >= evaluator.t.min_lane_confidence:
                max_abs_offset = max(max_abs_offset, abs(lane_obs.lane_offset))
            if lane_obs.glare_ratio >= evaluator.t.glare_warning_ratio:
                glare_frames += 1
            if lead_obs.detected and lead_obs.distance_m is not None:
                lead_detected_frames += 1
                if min_lead_distance is None or lead_obs.distance_m < min_lead_distance:
                    min_lead_distance = lead_obs.distance_m

            for w in warnings:
                warning_code_frames[w.code] = warning_code_frames.get(w.code, 0) + 1

            rec = {
                "frame_idx": frame_idx,
                "timestamp_s": round(ts_s, 3),
                "lane_state": lane_state,
                "lane_offset": lane_obs.lane_offset,
                "lane_confidence": lane_obs.lane_confidence,
                "lane_width_px": lane_obs.lane_width_px,
                "glare_ratio": lane_obs.glare_ratio,
                "lead_car_detected": lead_obs.detected,
                "lead_car_confidence": lead_obs.confidence,
                "lead_car_distance_m": lead_obs.distance_m,
                "lead_car_bbox": list(lead_obs.bbox) if lead_obs.bbox else None,
                "closing_rate_mps": lead_obs.closing_rate_mps,
                "ttc_s": lead_obs.ttc_s,
                "brake_lights_cue": lead_obs.brake_lights_cue,
                "warnings": [w.to_dict() for w in warnings],
                "highest_severity": highest_sev,
            }
            frame_records.append(rec)

            if writer is not None:
                annotated = render_annotated_frame(
                    frame=pil_img,
                    timestamp_s=ts_s,
                    lane_obs=lane_obs,
                    lead_obs=lead_obs,
                    lane_state=lane_state,
                    warnings=warnings,
                    highest_severity=highest_sev,
                )
                writer.write(annotated)
    finally:
        if writer is not None:
            writer.close()

    episodes = evaluator.finalize()
    fa_log = FalseAlarmLog(false_alarm_path)
    fa_records = fa_log.seed_from_episodes(clip_name=vpath.name, episodes=episodes)
    fa_summary = fa_log.summarize()

    # Write frame-by-frame JSONL log
    with frames_jsonl_path.open("w", encoding="utf-8") as f:
        for rec in frame_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # Write flat CSV trip log
    csv_fields = [
        "frame_idx",
        "timestamp_s",
        "lane_state",
        "lane_offset",
        "lane_confidence",
        "glare_ratio",
        "lead_car_detected",
        "lead_car_distance_m",
        "closing_rate_mps",
        "ttc_s",
        "brake_lights_cue",
        "highest_severity",
        "warning_codes",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        cw = csv.DictWriter(f, fieldnames=csv_fields)
        cw.writeheader()
        for rec in frame_records:
            cw.writerow(
                {
                    "frame_idx": rec["frame_idx"],
                    "timestamp_s": rec["timestamp_s"],
                    "lane_state": rec["lane_state"],
                    "lane_offset": rec["lane_offset"] if rec["lane_offset"] is not None else "",
                    "lane_confidence": rec["lane_confidence"],
                    "glare_ratio": rec["glare_ratio"],
                    "lead_car_detected": rec["lead_car_detected"],
                    "lead_car_distance_m": (
                        rec["lead_car_distance_m"] if rec["lead_car_distance_m"] is not None else ""
                    ),
                    "closing_rate_mps": (
                        rec["closing_rate_mps"] if rec["closing_rate_mps"] is not None else ""
                    ),
                    "ttc_s": rec["ttc_s"] if rec["ttc_s"] is not None else "",
                    "brake_lights_cue": rec["brake_lights_cue"],
                    "highest_severity": rec["highest_severity"],
                    "warning_codes": ";".join(w["code"] for w in rec["warnings"]),
                }
            )

    elapsed_s = round(time.perf_counter() - t0, 3)
    processed_frames = len(frame_records)
    duration_s = round(frame_records[-1]["timestamp_s"], 3) if frame_records else 0.0

    summary: Dict[str, Any] = {
        "schema_version": "tsx-assist.trip.v1",
        "safety_mode": SAFETY_MODE,
        "vehicle_control_capable": VEHICLE_CONTROL_CAPABLE,
        "safety_statement": SAFETY_STATEMENT,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "clip_stem": stem,
        "clip_name": vpath.name,
        "footage_label": infer_footage_label(vpath, footage_label),
        "source_video_rel": _safe_rel(vpath, BASE_DIR),
        "video_meta": {
            "width": meta.width,
            "height": meta.height,
            "native_fps": meta.fps,
            "processed_fps": out_fps,
            "duration_s": duration_s,
            "processed_frames": processed_frames,
        },
        "processing_runtime_s": elapsed_s,
        "processing_fps": round(processed_frames / max(0.001, elapsed_s), 2),
        "thresholds": evaluator.t.to_dict(),
        "metrics": {
            "lane_state_counts": lane_state_counts,
            "max_abs_lane_offset": round(max_abs_offset, 3),
            "lead_detected_frames": lead_detected_frames,
            "lead_detected_pct": round(100.0 * lead_detected_frames / max(1, processed_frames), 1),
            "min_lead_distance_m": round(min_lead_distance, 2) if min_lead_distance is not None else None,
            "glare_frames": glare_frames,
            "warning_episode_count": len(episodes),
            "warning_code_frames": warning_code_frames,
            "false_alarm_summary": fa_summary,
        },
        "episodes": [ep.to_dict() for ep in episodes],
        "false_alarm_records": fa_records,
        "artifacts": {
            "frames_jsonl": _safe_rel(frames_jsonl_path, BASE_DIR),
            "summary_json": _safe_rel(summary_json_path, BASE_DIR),
            "false_alarms_jsonl": _safe_rel(false_alarm_path, BASE_DIR),
            "trip_log_csv": _safe_rel(csv_path, BASE_DIR),
            "annotated_mp4": _safe_rel(annotated_mp4_path, BASE_DIR) if write_annotated else None,
        },
    }

    with summary_json_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    return summary


def _safe_rel(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve())).replace("\\", "/")
    except ValueError:
        return str(path.name)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="TSX Assist — Local-first warnings-only lane & lead-car detector."
    )
    parser.add_argument("video", type=str, help="Path to local .mp4/.mov video clip")
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(DEFAULT_OUTPUT_DIR),
        help="Output directory for telemetry logs and annotated clip",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=15.0,
        help="Target processing FPS (default: 15.0)",
    )
    parser.add_argument(
        "--no-annotated-video",
        action="store_true",
        help="Skip rendering annotated MP4 (logs only)",
    )
    parser.add_argument(
        "--source-label",
        type=str,
        default=None,
        help="Optional footage provenance label (e.g. REAL_COMMUTE, SIMULATED_SAMPLE_CLIP)",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Optional frame cap for quick smoke tests (0 = full clip)",
    )
    args = parser.parse_args(argv)

    summary = run_detector(
        video_path=Path(args.video),
        output_dir=Path(args.output_dir),
        target_fps=args.fps,
        write_annotated=not args.no_annotated_video,
        footage_label=args.source_label,
        max_frames=args.max_frames,
    )

    m = summary["metrics"]
    print(f"TSX Assist Detector Complete — {summary['clip_name']} [{summary['footage_label']}]")
    print(f"Safety Boundary: {summary['safety_statement']}")
    print(
        f"Frames: {summary['video_meta']['processed_frames']} "
        f"({summary['video_meta']['duration_s']:.2f}s) in {summary['processing_runtime_s']:.2f}s "
        f"({summary['processing_fps']:.1f} fps)"
    )
    print(f"Lane States: {m['lane_state_counts']}")
    print(
        f"Lead Car: detected {m['lead_detected_pct']}% of frames | "
        f"min distance: {m['min_lead_distance_m']} m"
    )
    print(
        f"Warning Episodes: {m['warning_episode_count']} | "
        f"False-Alarm Summary: {m['false_alarm_summary']}"
    )
    for ep in summary["episodes"]:
        flag = " [AUTO-FALSE-ALARM-CANDIDATE]" if ep["auto_false_alarm_candidate"] else ""
        print(
            f"  - {ep['event_id']} {ep['start_s']:05.2f}s–{ep['end_s']:05.2f}s "
            f"[{ep['severity']}] {ep['code']}: {ep['message']}{flag}"
        )
    print(f"Outputs written to: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
