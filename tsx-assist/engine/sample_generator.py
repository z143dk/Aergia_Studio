"""
Deterministic test-clip generator for TSX Assist.

Generates two clearly-labeled H.264 MP4 clips (640x360 @ 15fps) so the vision
pipeline can be verified end-to-end from any clean checkout before Daniel records
real Hampton-Gloucester commute dashcam footage:

    1. samples/synthetic_highway_test.mp4 (16s)
       Clean calibration baseline: centered cruise, left departure, recovery,
       braking lead sedan closing to ~12m, mild right drift, recovery.

    2. samples/sample_hampton_gloucester_simulated.mp4 (24s)
       Clearly-labeled SIMULATED US-17 / Coleman Bridge commute scenario
       (NOT real dashcam footage): textured deck asphalt, York River horizon,
       overhead bridge-truss shadows, solid yellow left + dashed white right
       markings, right bridge-approach drift, heavy braking lead car, a brief
       afternoon sun-glare washout (exercises false-alarm/visibility logging),
       and a left drift + clean recovery.

SAFETY BOUNDARY:
    Generates test video files only. Zero vehicle-control code.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw

from .lead_car_detector import CAMERA_HEIGHT_M, FOCAL_PX, HORIZON_Y, VEHICLE_WIDTH_M
from .video_io import AnnotatedVideoWriter

BASE_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = BASE_DIR / "samples"

W, H = 640, 360
SCALE_X = W / 320.0
SCALE_Y = H / 180.0
HORIZON_PX = int(HORIZON_Y * SCALE_Y)  # 172


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 <= edge0:
        return 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _bump(t: float, t_start: float, t_peak_start: float, t_peak_end: float, t_end: float) -> float:
    if t <= t_start or t >= t_end:
        return 0.0
    if t < t_peak_start:
        return _smoothstep(t_start, t_peak_start, t)
    if t <= t_peak_end:
        return 1.0
    return 1.0 - _smoothstep(t_peak_end, t_end, t)


def _draw_road_scene(
    t: float,
    banner_text: str,
    lane_offset: float,
    lead_distance_m: float | None,
    lead_braking: bool,
    bridge_mode: bool = False,
    glare_strength: float = 0.0,
) -> Image.Image:
    """Render a realistic perspective roadway frame at 640x360."""
    img = Image.new("RGB", (W, H), (145, 182, 218))
    draw = ImageDraw.Draw(img)

    # 1. Sky gradient + distant horizon
    for y in range(0, HORIZON_PX):
        frac = y / max(1, HORIZON_PX)
        if bridge_mode:
            r = int(118 + 75 * frac)
            g = int(162 + 52 * frac)
            b = int(214 + 26 * frac)
        else:
            r = int(130 + 68 * frac)
            g = int(175 + 48 * frac)
            b = int(222 + 22 * frac)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    # Distant trees / York River water band near horizon
    if bridge_mode:
        # York River blue-slate horizon + distant Coleman Bridge truss silhouette
        draw.rectangle([0, HORIZON_PX - 16, W, HORIZON_PX], fill=(82, 114, 138))
        # Subtle distant steel bridge truss above horizon (strictly above road ROI)
        truss_col = (74, 86, 98)
        draw.line([(0, HORIZON_PX - 38), (W, HORIZON_PX - 38)], fill=truss_col, width=2)
        for bx in range(20, W, 56):
            draw.line([(bx, HORIZON_PX - 38), (bx + 28, HORIZON_PX - 12)], fill=truss_col, width=2)
            draw.line([(bx + 28, HORIZON_PX - 12), (bx + 56, HORIZON_PX - 38)], fill=truss_col, width=2)
    else:
        draw.rectangle([0, HORIZON_PX - 12, W, HORIZON_PX], fill=(76, 108, 84))

    # 2. Ground / shoulder + asphalt deck
    draw.rectangle([0, HORIZON_PX, W, H], fill=(74, 90, 68) if not bridge_mode else (106, 112, 118))

    # Perspective road geometry matching engine calibration
    # At y_ref = 166*2 = 332, nominal lane width = 196*2 = 392 px (half = 196)
    # When ego car drifts LEFT (lane_offset < 0), road shifts RIGHT in camera image
    half_lane_bot = 196.0
    half_lane_top = 18.0
    center_shift_bot = -lane_offset * half_lane_bot
    center_shift_top = -lane_offset * half_lane_top

    cx_top = W * 0.5 + center_shift_top
    cx_bot = W * 0.5 + center_shift_bot

    # Full 2-lane road surface polygon (wider than ego lane)
    road_poly = [
        (cx_top - half_lane_top * 2.4, HORIZON_PX),
        (cx_top + half_lane_top * 2.4, HORIZON_PX),
        (cx_bot + half_lane_bot * 1.95, H),
        (cx_bot - half_lane_bot * 1.95, H),
    ]
    asphalt_col = (84, 88, 94) if bridge_mode else (78, 82, 88)
    draw.polygon(road_poly, fill=asphalt_col)

    # Subtle asphalt texture bands & scrolling motion cues
    scroll_phase = (t * 26.0) % 1.0
    for band in range(14):
        p = ((band + scroll_phase) / 14.0) ** 1.85
        yy = int(HORIZON_PX + p * (H - HORIZON_PX))
        shade = asphalt_col[0] + (4 if band % 2 == 0 else -4)
        half_r = (half_lane_top * 2.3) * (1 - p) + (half_lane_bot * 1.9) * p
        cx_y = cx_top * (1 - p) + cx_bot * p
        draw.line([(cx_y - half_r, yy), (cx_y + half_r, yy)], fill=(shade, shade + 2, shade + 5), width=2)

    # Periodic overhead bridge-truss shadows across the asphalt in bridge mode
    # (Exercises shadow-rejection in the lead-car detector!)
    if bridge_mode:
        for s_idx in range(3):
            sp = ((s_idx / 3.0) + (t * 0.45)) % 1.0
            if 0.22 < sp < 0.88:
                p = sp ** 1.6
                sy1 = int(HORIZON_PX + p * (H - HORIZON_PX))
                sy2 = min(H - 1, sy1 + int(5 + 11 * p))
                half_r = (half_lane_top * 2.2) * (1 - p) + (half_lane_bot * 1.85) * p
                cx_y = cx_top * (1 - p) + cx_bot * p
                draw.rectangle([cx_y - half_r, sy1, cx_y + half_r, sy2], fill=(56, 60, 66))

    # 3. Left lane line (solid yellow US highway line) & Right lane line (dashed white)
    y_ref = 332.0
    # Compute exact left/right x(y) from horizon to bottom
    def lane_x(y_px: float, side: int) -> float:
        frac = (y_px - HORIZON_PX) / max(1.0, (y_ref - HORIZON_PX))
        cx = cx_top + (cx_bot - cx_top) * frac
        hw = half_lane_top + (half_lane_bot - half_lane_top) * frac
        return cx + side * hw

    # Solid yellow left lane marking (drawn as perspective trapezoid)
    ly_top_x = lane_x(HORIZON_PX + 6, -1)
    ly_bot_x = lane_x(H, -1)
    draw.polygon(
        [
            (ly_top_x - 2, HORIZON_PX + 6),
            (ly_top_x + 2, HORIZON_PX + 6),
            (ly_bot_x + 7, H),
            (ly_bot_x - 7, H),
        ],
        fill=(238, 198, 48),
    )

    # Dashed white right lane marking (scrolling toward camera)
    dash_count = 9
    dash_scroll = (t * 2.4) % 1.0
    for d in range(dash_count):
        f0 = ((d + dash_scroll) / dash_count) ** 1.55
        f1 = min(1.0, ((d + 0.56 + dash_scroll) / dash_count) ** 1.55)
        if f1 <= 0.04 or f0 >= 0.99:
            continue
        yy0 = HORIZON_PX + 6 + f0 * (H - HORIZON_PX - 6)
        yy1 = HORIZON_PX + 6 + f1 * (H - HORIZON_PX - 6)
        rx0 = lane_x(yy0, +1)
        rx1 = lane_x(yy1, +1)
        w0 = 1.5 + 4.5 * f0
        w1 = 1.5 + 5.5 * f1
        draw.polygon(
            [(rx0 - w0, yy0), (rx0 + w0, yy0), (rx1 + w1, yy1), (rx1 - w1, yy1)],
            fill=(242, 245, 248),
        )

    # 4. Lead vehicle rendered using exact pinhole perspective geometry
    if lead_distance_m is not None and 6.0 <= lead_distance_m <= 68.0:
        # Match engine pinhole calibration (in 320x180 space, then scaled 2x to 640x360)
        y2_a = HORIZON_Y + (CAMERA_HEIGHT_M * FOCAL_PX) / lead_distance_m
        car_w_a = (VEHICLE_WIDTH_M * FOCAL_PX) / lead_distance_m
        car_h_a = car_w_a * 0.72

        y2 = int(y2_a * SCALE_Y)
        car_w = max(20, int(car_w_a * SCALE_X))
        car_h = max(16, int(car_h_a * SCALE_Y))
        y1 = max(32, y2 - car_h)

        # Lead car stays centered in the ego lane
        lane_center_at_car = 0.5 * (lane_x(y2, -1) + lane_x(y2, +1))
        cx = int(lane_center_at_car)
        x1 = cx - car_w // 2
        x2 = cx + car_w // 2

        # Dark cast underside shadow right on the asphalt
        shadow_h = max(4, int(car_h * 0.14))
        draw.rectangle([x1 - 2, y2 - shadow_h // 2, x2 + 2, y2 + shadow_h], fill=(20, 22, 26))

        # Rear tires
        tire_w = max(4, int(car_w * 0.16))
        tire_h = max(5, int(car_h * 0.22))
        draw.rectangle([x1 + 2, y2 - tire_h, x1 + 2 + tire_w, y2 + 2], fill=(26, 28, 32))
        draw.rectangle([x2 - 2 - tire_w, y2 - tire_h, x2 - 2, y2 + 2], fill=(26, 28, 32))

        # Lower trunk / bumper body (silver-blue sedan)
        body_top = y1 + int(car_h * 0.36)
        draw.rounded_rectangle(
            [x1, body_top, x2, y2 - int(car_h * 0.10)],
            radius=max(2, car_w // 18),
            fill=(164, 174, 188) if not bridge_mode else (142, 152, 168),
            outline=(42, 48, 56),
            width=2,
        )

        # Upper cabin & dark tinted rear windshield
        cab_inset = max(4, int(car_w * 0.13))
        draw.polygon(
            [
                (x1 + cab_inset, y1),
                (x2 - cab_inset, y1),
                (x2 - max(2, cab_inset // 3), body_top + 2),
                (x1 + max(2, cab_inset // 3), body_top + 2),
            ],
            fill=(136, 146, 160),
            outline=(42, 48, 56),
        )
        win_inset = cab_inset + max(3, int(car_w * 0.04))
        draw.polygon(
            [
                (x1 + win_inset, y1 + max(2, int(car_h * 0.08))),
                (x2 - win_inset, y1 + max(2, int(car_h * 0.08))),
                (x2 - cab_inset, body_top - 2),
                (x1 + cab_inset, body_top - 2),
            ],
            fill=(36, 46, 62),
        )

        # Rear license plate rectangle (adds crisp internal structure)
        plate_w = max(6, int(car_w * 0.18))
        plate_h = max(4, int(car_h * 0.12))
        plate_y = body_top + int((y2 - body_top) * 0.34)
        draw.rectangle(
            [cx - plate_w // 2, plate_y, cx + plate_w // 2, plate_y + plate_h],
            fill=(230, 234, 240),
            outline=(60, 68, 78),
        )

        # Taillights / bright brake lights
        lamp_w = max(5, int(car_w * 0.19))
        lamp_h = max(4, int(car_h * 0.15))
        lamp_y1 = body_top + max(2, int(car_h * 0.08))
        lamp_y2 = lamp_y1 + lamp_h
        if lead_braking:
            lamp_col = (252, 34, 34)
            # Center high-mount stop lamp (CHMSL)
            chmsl_w = max(6, int(car_w * 0.22))
            draw.rectangle([cx - chmsl_w // 2, body_top - 3, cx + chmsl_w // 2, body_top + 1], fill=(255, 42, 42))
        else:
            lamp_col = (165, 38, 38)

        draw.rectangle([x1 + 3, lamp_y1, x1 + 3 + lamp_w, lamp_y2], fill=lamp_col)
        draw.rectangle([x2 - 3 - lamp_w, lamp_y1, x2 - 3, lamp_y2], fill=lamp_col)

    # 5. Optional afternoon sun glare washout (exercises visibility & false-alarm handling)
    if glare_strength > 0.01:
        glare_overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glare_overlay)
        alpha_wash = int(min(220, glare_strength * 215))
        gd.rectangle([0, 28, W, H], fill=(255, 250, 232, alpha_wash))
        img = Image.alpha_composite(img.convert("RGBA"), glare_overlay).convert("RGB")
        draw = ImageDraw.Draw(img)

    # 6. Top provenance banner (strictly in y < 26 sky strip, outside road ROI)
    draw.rectangle([0, 0, W, 24], fill=(15, 23, 42))
    draw.text((10, 7), banner_text, fill=(226, 232, 240))

    return img


def generate_synthetic_highway_test(out_path: Path | None = None) -> Path:
    """Generate 16-second calibration baseline synthetic highway test clip."""
    target = Path(out_path) if out_path else (SAMPLES_DIR / "synthetic_highway_test.mp4")
    fps = 15
    duration_s = 16.0
    total_frames = int(duration_s * fps)

    with AnnotatedVideoWriter(target, width=W, height=H, fps=fps) as writer:
        for i in range(total_frames):
            t = i / fps
            # Controlled lane maneuvers:
            # 3.2-6.6s: Left lane departure (-0.66)
            # 12.6-14.6s: Mild right drift (+0.44)
            offset = (
                -0.66 * _bump(t, 3.0, 4.1, 5.5, 6.8)
                + 0.44 * _bump(t, 12.4, 13.1, 14.0, 14.9)
            )
            # Lead vehicle: far ahead (44m), then brakes heavily 7.8-12.4s closing to 12.2m
            close_phase = _bump(t, 7.6, 10.6, 11.4, 13.4)
            lead_dist = 44.0 - 31.8 * close_phase
            braking = 8.0 <= t <= 11.8

            frame = _draw_road_scene(
                t=t,
                banner_text="SYNTHETIC HIGHWAY TEST CLIP — CALIBRATION BASELINE (NOT REAL DASHCAM)",
                lane_offset=offset,
                lead_distance_m=lead_dist,
                lead_braking=braking,
                bridge_mode=False,
                glare_strength=0.0,
            )
            writer.write(frame)
    return target


def generate_hampton_gloucester_sample(out_path: Path | None = None) -> Path:
    """
    Generate 24-second clearly-labeled SIMULATED Hampton-Gloucester commute scenario.
    Placeholder until Daniel records real US-17 / Coleman Bridge dashcam footage.
    """
    target = Path(out_path) if out_path else (SAMPLES_DIR / "sample_hampton_gloucester_simulated.mp4")
    fps = 15
    duration_s = 24.0
    total_frames = int(duration_s * fps)

    with AnnotatedVideoWriter(target, width=W, height=H, fps=fps) as writer:
        for i in range(total_frames):
            t = i / fps
            # Slight realistic road micro-sway + deliberate test maneuvers:
            # 3.8-7.4s: Right bridge-edge drift (+0.62 -> triggers caution + departure right)
            # 14.4-16.4s: Afternoon sun glare washout across deck (triggers low-visibility advisory)
            # 18.2-21.2s: Left drift (-0.58 -> triggers drift/departure left)
            micro_sway = 0.04 * math.sin(t * 1.1)
            offset = (
                micro_sway
                + 0.63 * _bump(t, 3.6, 4.7, 6.1, 7.4)
                - 0.59 * _bump(t, 18.0, 19.1, 20.1, 21.4)
            )

            # Lead vehicle in bridge traffic:
            # 0-8.5s: safe cruise ~46m
            # 8.5-14.2s: traffic slows on bridge, braking sedan closes to 11.8m
            # 14.2-17.5s: traffic opens back up
            # 17.5-24.0s: lead car settles around 34m
            close_phase = _bump(t, 8.4, 11.5, 12.6, 15.0)
            lead_dist = 46.0 - 34.2 * close_phase
            if t > 15.5:
                lead_dist = 36.0 + 4.0 * math.sin(t * 0.5)
            braking = 8.8 <= t <= 13.0

            # Glare spike around 14.5-16.5s (exercises visibility & false-alarm diagnostics)
            glare = 0.92 * _bump(t, 14.3, 14.8, 16.0, 16.7)

            frame = _draw_road_scene(
                t=t,
                banner_text="SIMULATED SAMPLE — HAMPTON-GLOUCESTER SCENARIO (NOT REAL DASHCAM)",
                lane_offset=offset,
                lead_distance_m=lead_dist,
                lead_braking=braking,
                bridge_mode=True,
                glare_strength=glare,
            )
            writer.write(frame)
    return target


def ensure_sample_clips() -> List[Path]:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    p1 = generate_synthetic_highway_test()
    p2 = generate_hampton_gloucester_sample()
    return [p1, p2]


if __name__ == "__main__":
    paths = ensure_sample_clips()
    for p in paths:
        print(f"Generated sample clip: {p}")
