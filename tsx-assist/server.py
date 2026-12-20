"""
Local-first HTTP server for the TSX Assist Dashboard.

Binds strictly to 127.0.0.1 (never exposes LAN IPs). Serves:
    - Static dashboard UI from tsx-assist/dashboard/
    - Byte-range video streaming (HTTP 206) for smooth HTML5 <video> seeking
    - Real detector telemetry APIs (/api/clips, /api/trips/<stem>, /api/run)
    - Persistent false-alarm review API (/api/false-alarms/<stem>)
    - Trip log export downloads (JSON, CSV, False-Alarm JSONL & CSV)

SAFETY BOUNDARY:
    Warnings-only advisory dashboard & log viewer. Zero vehicle-control routes
    or capabilities exist anywhere in this server.

Usage:
    cd tsx-assist
    python server.py
    # Open http://127.0.0.1:5180/ (override with TSX_ASSIST_PORT=5181)
"""

from __future__ import annotations

import csv
import io
import json
import mimetypes
import os
import re
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from engine import SAFETY_MODE, VEHICLE_CONTROL_CAPABLE  # noqa: E402
from engine.detector import DEFAULT_OUTPUT_DIR, infer_footage_label, run_detector  # noqa: E402
from engine.false_alarm_log import FalseAlarmLog  # noqa: E402
from engine.thresholds import SAFETY_STATEMENT  # noqa: E402

DASHBOARD_DIR = BASE_DIR / "dashboard"
SAMPLES_DIR = BASE_DIR / "samples"
CLIPS_DIR = BASE_DIR / "clips"
OUTPUTS_DIR = DEFAULT_OUTPUT_DIR

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
SAFE_STEM_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _discover_clips() -> List[Dict[str, Any]]:
    clips: List[Dict[str, Any]] = []
    seen_stems = set()
    for folder, kind in [(CLIPS_DIR, "clips"), (SAMPLES_DIR, "samples")]:
        if not folder.exists():
            continue
        for p in sorted(folder.iterdir()):
            if not p.is_file() or p.suffix.lower() not in VIDEO_EXTS:
                continue
            stem = p.stem
            if stem in seen_stems:
                continue
            seen_stems.add(stem)
            summary_path = OUTPUTS_DIR / f"{stem}_summary.json"
            summary_preview: Optional[Dict[str, Any]] = None
            if summary_path.exists():
                try:
                    data = json.loads(summary_path.read_text(encoding="utf-8"))
                    summary_preview = {
                        "duration_s": data.get("video_meta", {}).get("duration_s"),
                        "processed_frames": data.get("video_meta", {}).get("processed_frames"),
                        "warning_episode_count": data.get("metrics", {}).get("warning_episode_count"),
                        "min_lead_distance_m": data.get("metrics", {}).get("min_lead_distance_m"),
                        "generated_at_utc": data.get("generated_at_utc"),
                        "footage_label": data.get("footage_label"),
                    }
                except (OSError, json.JSONDecodeError):
                    summary_preview = None

            clips.append(
                {
                    "clip_stem": stem,
                    "clip_name": p.name,
                    "folder": kind,
                    "clip_rel": f"{kind}/{p.name}",
                    "raw_video_url": f"/media/{kind}/{p.name}",
                    "footage_label": (
                        summary_preview["footage_label"]
                        if summary_preview and summary_preview.get("footage_label")
                        else infer_footage_label(p)
                    ),
                    "processed": summary_preview is not None,
                    "preview": summary_preview,
                }
            )
    # Show simulated Hampton-Gloucester first if no real clip is present, or real clips first
    clips.sort(
        key=lambda c: (
            0 if c["folder"] == "clips" else 1,
            0 if "hampton_gloucester" in c["clip_stem"] else 1,
            c["clip_stem"],
        )
    )
    return clips


def _load_trip(stem: str) -> Optional[Dict[str, Any]]:
    if not SAFE_STEM_RE.match(stem):
        return None
    summary_path = OUTPUTS_DIR / f"{stem}_summary.json"
    frames_path = OUTPUTS_DIR / f"{stem}_frames.jsonl"
    fa_path = OUTPUTS_DIR / f"{stem}_false_alarms.jsonl"
    if not summary_path.exists() or not frames_path.exists():
        return None

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    frames: List[Dict[str, Any]] = []
    with frames_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                frames.append(json.loads(line))

    fa_log = FalseAlarmLog(fa_path)
    fa_records = fa_log.load_all()
    summary["false_alarm_records"] = fa_records
    summary["metrics"]["false_alarm_summary"] = fa_log.summarize()

    ann_rel = summary.get("artifacts", {}).get("annotated_mp4")
    ann_url = f"/media/{ann_rel}" if ann_rel and (BASE_DIR / ann_rel).exists() else None
    raw_rel = summary.get("source_video_rel")
    raw_url = f"/media/{raw_rel}" if raw_rel and (BASE_DIR / raw_rel).exists() else None

    return {
        "summary": summary,
        "frames": frames,
        "false_alarm_records": fa_records,
        "video_urls": {
            "annotated": ann_url,
            "raw": raw_url,
        },
    }


def _resolve_media_path(rel_parts: List[str]) -> Optional[Path]:
    if len(rel_parts) != 2:
        return None
    bucket, filename = rel_parts
    if not SAFE_STEM_RE.match(filename):
        return None
    roots = {
        "outputs": OUTPUTS_DIR,
        "samples": SAMPLES_DIR,
        "clips": CLIPS_DIR,
    }
    root = roots.get(bucket)
    if root is None:
        return None
    candidate = (root / filename).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


class TSXAssistHandler(BaseHTTPRequestHandler):
    server_version = "TSXAssistLocal/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep terminal output concise
        if os.environ.get("TSX_ASSIST_VERBOSE"):
            super().log_message(format, *args)

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self,
        body: bytes,
        content_type: str,
        status: int = 200,
        download_name: Optional[str] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        self.wfile.write(body)

    def _serve_file_with_range(self, file_path: Path) -> None:
        size = file_path.stat().st_size
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            ctype = "video/mp4" if file_path.suffix.lower() == ".mp4" else "application/octet-stream"

        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            spec = range_header[6:].split(",")[0].strip()
            start_s, _, end_s = spec.partition("-")
            try:
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
            except ValueError:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            start = max(0, start)
            end = min(size - 1, end)
            if start > end or start >= size:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            length = end - start + 1
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with file_path.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with file_path.open("rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _read_json_body(self) -> Optional[Dict[str, Any]]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > 2_000_000:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/api/health":
            self._send_json(
                {
                    "ok": True,
                    "safety_mode": SAFETY_MODE,
                    "vehicle_control_capable": VEHICLE_CONTROL_CAPABLE,
                    "safety_statement": SAFETY_STATEMENT,
                }
            )
            return

        if path == "/api/clips":
            self._send_json({"clips": _discover_clips()})
            return

        if path.startswith("/api/trips/"):
            stem = path[len("/api/trips/") :].strip("/")
            trip = _load_trip(stem)
            if trip is None:
                self._send_json({"error": f"Processed trip not found for clip '{stem}'"}, status=404)
                return
            self._send_json(trip)
            return

        if path.startswith("/api/export/"):
            stem = path[len("/api/export/") :].strip("/")
            qs = parse_qs(parsed.query)
            fmt = (qs.get("format", ["json"])[0] or "json").lower()
            self._handle_export(stem, fmt)
            return

        if path.startswith("/media/"):
            rel_parts = [p for p in path[len("/media/") :].split("/") if p]
            target = _resolve_media_path(rel_parts)
            if target is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Media file not found")
                return
            self._serve_file_with_range(target)
            return

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return

        # Serve static dashboard files
        rel = "index.html" if path in {"", "/"} else path.lstrip("/")
        candidate = (DASHBOARD_DIR / rel).resolve()
        try:
            candidate.relative_to(DASHBOARD_DIR.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self._serve_file_with_range(candidate)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/api/run":
            body = self._read_json_body()
            if not body or not isinstance(body.get("clip_rel"), str):
                self._send_json({"error": "Missing clip_rel"}, status=400)
                return
            parts = [p for p in body["clip_rel"].split("/") if p]
            video_path = _resolve_media_path(parts)
            if video_path is None or parts[0] not in {"samples", "clips"}:
                self._send_json({"error": "Clip not found in samples/ or clips/"}, status=404)
                return
            summary = run_detector(
                video_path=video_path,
                output_dir=OUTPUTS_DIR,
                write_annotated=True,
            )
            self._send_json({"ok": True, "summary": summary})
            return

        if path.startswith("/api/false-alarms/"):
            stem = path[len("/api/false-alarms/") :].strip("/")
            if not SAFE_STEM_RE.match(stem):
                self._send_json({"error": "Invalid clip stem"}, status=400)
                return
            body = self._read_json_body()
            if not body:
                self._send_json({"error": "Invalid JSON body"}, status=400)
                return
            summary_path = OUTPUTS_DIR / f"{stem}_summary.json"
            fa_path = OUTPUTS_DIR / f"{stem}_false_alarms.jsonl"
            if not summary_path.exists():
                self._send_json({"error": "Trip summary not found"}, status=404)
                return

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            fa_log = FalseAlarmLog(fa_path)
            try:
                updated = fa_log.update_review(
                    clip_name=summary["clip_name"],
                    event_id=str(body.get("event_id", "")),
                    review_status=str(body.get("review_status", "UNREVIEWED")),
                    reason_tag=str(body.get("reason_tag", "")),
                    note=str(body.get("note", "")),
                )
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
                return

            if updated is None:
                self._send_json({"error": "Event ID not found"}, status=404)
                return

            summary["false_alarm_records"] = fa_log.load_all()
            summary["metrics"]["false_alarm_summary"] = fa_log.summarize()
            summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
            self._send_json(
                {
                    "ok": True,
                    "record": updated,
                    "false_alarm_summary": summary["metrics"]["false_alarm_summary"],
                }
            )
            return

        self._send_json({"error": "Endpoint not found"}, status=404)

    def _handle_export(self, stem: str, fmt: str) -> None:
        trip = _load_trip(stem)
        if trip is None:
            self._send_json({"error": "Trip not found"}, status=404)
            return

        if fmt == "json":
            export_obj = {
                "exported_from": "TSX Assist Local Dashboard",
                "safety_statement": SAFETY_STATEMENT,
                "summary": trip["summary"],
                "frames": trip["frames"],
            }
            payload = json.dumps(export_obj, indent=2, ensure_ascii=False).encode("utf-8")
            self._send_bytes(
                payload,
                "application/json; charset=utf-8",
                download_name=f"{stem}_trip_export.json",
            )
            return

        if fmt == "csv":
            csv_path = OUTPUTS_DIR / f"{stem}_trip_log.csv"
            if csv_path.exists():
                self._send_bytes(
                    csv_path.read_bytes(),
                    "text/csv; charset=utf-8",
                    download_name=f"{stem}_trip_log.csv",
                )
                return

        if fmt == "false_alarms_jsonl":
            fa_path = OUTPUTS_DIR / f"{stem}_false_alarms.jsonl"
            content = fa_path.read_bytes() if fa_path.exists() else b""
            self._send_bytes(
                content,
                "application/x-ndjson; charset=utf-8",
                download_name=f"{stem}_false_alarms.jsonl",
            )
            return

        if fmt == "false_alarms_csv":
            buf = io.StringIO()
            fields = [
                "clip_name",
                "event_id",
                "code",
                "severity",
                "category",
                "start_s",
                "end_s",
                "duration_s",
                "peak_value",
                "unit",
                "auto_false_alarm_candidate",
                "review_status",
                "reason_tag",
                "note",
                "updated_at_utc",
            ]
            writer = csv.DictWriter(buf, fieldnames=fields)
            writer.writeheader()
            for r in trip["false_alarm_records"]:
                writer.writerow({k: r.get(k, "") for k in fields})
            self._send_bytes(
                buf.getvalue().encode("utf-8"),
                "text/csv; charset=utf-8",
                download_name=f"{stem}_false_alarms.csv",
            )
            return

        self._send_json({"error": f"Unsupported export format: {fmt}"}, status=400)


def create_server(host: str = "127.0.0.1", port: int = 5180) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), TSXAssistHandler)


def main() -> int:
    port = int(os.environ.get("TSX_ASSIST_PORT", "5180"))
    host = "127.0.0.1"
    server = create_server(host=host, port=port)
    print(f"TSX Assist local dashboard running at http://{host}:{port}/")
    print(f"Safety Boundary: {SAFETY_STATEMENT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down TSX Assist server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
