"""
Video I/O and annotated advisory-overlay rendering for TSX Assist.

Uses PyAV (FFmpeg bindings) + Pillow so standard H.264 MP4/MOV clips can be
decoded frame-by-frame and re-encoded with clean visual telemetry overlays
(detected lane lines, ego corridor, lead-car bounding box, distance readout,
active warning banner, and persistent WARNINGS-ONLY badge).

SAFETY BOUNDARY:
    Visual overlay rendering only. Zero vehicle-control logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Iterator, List, Tuple

import av
from PIL import Image, ImageDraw

from .lane_detector import ANALYSIS_H, ANALYSIS_W, LaneObservation
from .lead_car_detector import LeadCarObservation
from .thresholds import ActiveWarning


@dataclass
class VideoMeta:
    width: int
    height: int
    fps: float
    duration_s: float
    frame_count_est: int


def inspect_video(path: Path) -> VideoMeta:
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        fps = float(stream.average_rate or stream.guessed_rate or 15.0)
        duration_s = (
            float(stream.duration * stream.time_base)
            if stream.duration and stream.time_base
            else (float(container.duration) / 1_000_000.0 if container.duration else 0.0)
        )
        frames = int(stream.frames) if stream.frames else int(round(duration_s * fps))
        return VideoMeta(
            width=stream.width,
            height=stream.height,
            fps=round(fps, 3),
            duration_s=round(duration_s, 3),
            frame_count_est=frames,
        )


def iter_video_frames(
    path: Path,
    target_fps: float = 15.0,
    max_frames: int = 0,
) -> Iterator[Tuple[int, float, Image.Image]]:
    """
    Yield (frame_idx, timestamp_s, rgb_pil_image) sampled cleanly up to target_fps.
    Handles both 15fps synthetic clips and 30/60fps phone dashcam recordings smoothly.
    """
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        native_fps = float(stream.average_rate or stream.guessed_rate or 15.0)
        step = max(1, int(round(native_fps / target_fps))) if native_fps > target_fps * 1.25 else 1
        time_base = float(stream.time_base) if stream.time_base else (1.0 / native_fps)

        raw_idx = 0
        out_idx = 0
        for frame in container.decode(stream):
            if raw_idx % step == 0:
                ts = (
                    float(frame.pts * time_base)
                    if frame.pts is not None
                    else (raw_idx / native_fps)
                )
                img = frame.to_image().convert("RGB")
                yield out_idx, round(ts, 4), img
                out_idx += 1
                if max_frames > 0 and out_idx >= max_frames:
                    break
            raw_idx += 1


class AnnotatedVideoWriter:
    """Writes browser-compatible H.264 (yuv420p) annotated MP4 clips."""

    def __init__(self, out_path: Path, width: int = 640, height: int = 360, fps: int = 15) -> None:
        self.out_path = Path(out_path)
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        # Ensure even dimensions for H.264 yuv420p
        self.width = width - (width % 2)
        self.height = height - (height % 2)
        self.fps = max(1, int(round(fps)))
        self._container = av.open(str(self.out_path), mode="w")
        self._stream = self._container.add_stream("libx264", rate=self.fps)
        self._stream.width = self.width
        self._stream.height = self.height
        self._stream.pix_fmt = "yuv420p"
        self._stream.options = {"crf": "24", "preset": "veryfast", "movflags": "+faststart"}
        self._pts = 0

    def write(self, image: Image.Image) -> None:
        if image.size != (self.width, self.height):
            image = image.resize((self.width, self.height), Image.Resampling.BILINEAR)
        frame = av.VideoFrame.from_image(image.convert("RGB"))
        frame.pts = self._pts
        frame.time_base = Fraction(1, self.fps)
        self._pts += 1
        for packet in self._stream.encode(frame):
            self._container.mux(packet)

    def close(self) -> None:
        for packet in self._stream.encode():
            self._container.mux(packet)
        self._container.close()

    def __enter__(self) -> "AnnotatedVideoWriter":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def render_annotated_frame(
    frame: Image.Image,
    timestamp_s: float,
    lane_obs: LaneObservation,
    lead_obs: LeadCarObservation,
    lane_state: str,
    warnings: List[ActiveWarning],
    highest_severity: str,
    target_size: Tuple[int, int] = (640, 360),
) -> Image.Image:
    """Draw lane overlays, lead-car bounding box, and advisory HUD onto a copy of the frame."""
    canvas = frame.convert("RGBA").resize(target_size, Image.Resampling.BILINEAR)
    overlay = Image.new("RGBA", target_size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    w, h = target_size
    sx = w / ANALYSIS_W
    sy = h / ANALYSIS_H

    # 1. Draw detected lane corridor & lane boundaries
    y_top_a = 104
    y_bot_a = 174
    if lane_obs.left_line is not None and lane_obs.right_line is not None and lane_obs.lane_confidence >= 0.35:
        lm, lb = lane_obs.left_line
        rm, rb = lane_obs.right_line
        pts = [
            ((lm * y_top_a + lb) * sx, y_top_a * sy),
            ((rm * y_top_a + rb) * sx, y_top_a * sy),
            ((rm * y_bot_a + rb) * sx, y_bot_a * sy),
            ((lm * y_bot_a + lb) * sx, y_bot_a * sy),
        ]
        if "DEPARTURE" in lane_state:
            fill_col = (239, 68, 68, 62)
        elif "DRIFT" in lane_state:
            fill_col = (245, 158, 11, 56)
        else:
            fill_col = (20, 184, 166, 48)
        draw.polygon(pts, fill=fill_col)

    if lane_obs.left_line is not None and lane_obs.lane_confidence >= 0.30:
        lm, lb = lane_obs.left_line
        color = (250, 204, 21, 235) if "LEFT" not in lane_state else (239, 68, 68, 250)
        draw.line(
            [((lm * y_top_a + lb) * sx, y_top_a * sy), ((lm * y_bot_a + lb) * sx, y_bot_a * sy)],
            fill=color,
            width=4,
        )

    if lane_obs.right_line is not None and lane_obs.lane_confidence >= 0.30:
        rm, rb = lane_obs.right_line
        color = (45, 212, 191, 235) if "RIGHT" not in lane_state else (239, 68, 68, 250)
        draw.line(
            [((rm * y_top_a + rb) * sx, y_top_a * sy), ((rm * y_bot_a + rb) * sx, y_bot_a * sy)],
            fill=color,
            width=4,
        )

    # 2. Draw lead-car bounding box and distance tag
    if lead_obs.detected and lead_obs.bbox is not None:
        bx1, by1, bx2, by2 = lead_obs.bbox
        x1, y1, x2, y2 = int(bx1 * sx), int(by1 * sy), int(bx2 * sx), int(by2 * sy)
        dist = lead_obs.distance_m or 0.0
        if dist <= 15.5:
            box_col = (239, 68, 68, 255)
        elif dist <= 28.0:
            box_col = (245, 158, 11, 255)
        else:
            box_col = (56, 189, 248, 240)
        draw.rectangle([x1, y1, x2, y2], outline=box_col, width=3)

        tag = f"LEAD {dist:.1f}m"
        if lead_obs.ttc_s is not None and lead_obs.ttc_s <= 6.0:
            tag += f" | TTC {lead_obs.ttc_s:.1f}s"
        if lead_obs.brake_lights_cue:
            tag += " | BRAKE"
        tag_y = max(32, y1 - 18)
        draw.rectangle([x1, tag_y, min(w - 6, x1 + len(tag) * 7 + 10), tag_y + 16], fill=(15, 23, 42, 210))
        draw.text((x1 + 5, tag_y + 3), tag, fill=box_col)

    # 3. Bottom compact telemetry HUD bar
    draw.rectangle([0, h - 34, w, h], fill=(15, 23, 42, 212))
    off_txt = f"{lane_obs.lane_offset:+.2f}" if lane_obs.lane_offset is not None else "n/a"
    dist_txt = f"{lead_obs.distance_m:.1f}m" if (lead_obs.detected and lead_obs.distance_m is not None) else "--"
    hud_left = (
        f"t={timestamp_s:05.2f}s | LANE: {lane_state} ({off_txt}, conf {int(lane_obs.lane_confidence*100)}%) "
        f"| LEAD: {dist_txt}"
    )
    draw.text((10, h - 22), hud_left, fill=(226, 232, 240, 255))
    draw.text((w - 134, h - 22), "WARNINGS ONLY", fill=(148, 163, 184, 255))

    # 4. Top warning banner when active
    if warnings:
        top_w = warnings[0]
        if highest_severity == "WARNING":
            bg = (185, 28, 28, 228)
            fg = (255, 255, 255, 255)
        elif highest_severity == "CAUTION":
            bg = (180, 83, 9, 224)
            fg = (255, 251, 235, 255)
        else:
            bg = (30, 64, 175, 216)
            fg = (239, 246, 255, 255)
        draw.rectangle([10, 30, w - 10, 56], fill=bg)
        draw.text((18, 38), f"[{highest_severity}] {top_w.message}", fill=fg)

    out = Image.alpha_composite(canvas, overlay).convert("RGB")
    return out
