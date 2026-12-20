"""
Real pixel-level lead-vehicle and following-distance detector for TSX Assist.

Operates inside the forward ego-lane corridor (in 320x180 analysis space) by
fusing four physical visual cues of a vehicle directly ahead:
    1. Dark cast underside shadow on the asphalt below the rear bumper.
    2. Vertical left/right body silhouette edges rising above the shadow band
       (distinguishing a 3D vehicle body from flat bridge/tree shadows).
    3. Perspective width-vs-row consistency (pinhole ground-plane geometry).
    4. Taillight / brake-light chromatic red signature in the upper-rear band.

Distance is estimated via calibrated pinhole geometry:
    distance_m = (VEHICLE_WIDTH_M * FOCAL_PX) / box_width_px
blended with ground-plane horizon-offset distance for stability, then
temporally filtered to produce closing rate (m/s) and estimated TTC (s).

SAFETY BOUNDARY:
    Read-only forward perception for advisory warnings only. Never brakes or
    modulates throttle.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple
from PIL import Image

from .lane_detector import ANALYSIS_H, ANALYSIS_W, LaneObservation

# Calibrated pinhole parameters in 320x180 analysis space (typical ~62 deg HFOV phone dashcam)
VEHICLE_WIDTH_M = 1.82      # Average passenger sedan rear track/body width
FOCAL_PX = 265.0            # Effective horizontal focal length at 320px width
HORIZON_Y = 86.0            # Nominal horizon row in 320x180 space
CAMERA_HEIGHT_M = 1.28      # Windshield-mounted phone height in a 2006-2014 Acura TSX


@dataclass
class LeadCarObservation:
    detected: bool
    confidence: float
    bbox: Optional[Tuple[int, int, int, int]]  # (x1, y1, x2, y2) in 320x180 analysis space
    distance_m: Optional[float]
    closing_rate_mps: Optional[float]          # positive = closing in on lead car
    ttc_s: Optional[float]                     # estimated time-to-collision when closing
    brake_lights_cue: bool
    brake_red_score: float


class LeadCarDetector:
    """Frame-by-frame lead vehicle detector inside the forward ego-lane corridor."""

    def __init__(self) -> None:
        self._smooth_distance: Optional[float] = None
        self._smooth_bbox: Optional[Tuple[float, float, float, float]] = None
        self._smooth_closing: float = 0.0
        self._miss_streak: int = 0

    def reset(self) -> None:
        self._smooth_distance = None
        self._smooth_bbox = None
        self._smooth_closing = 0.0
        self._miss_streak = 0

    def detect(
        self,
        frame: Image.Image,
        lane_obs: LaneObservation,
        dt_s: float,
    ) -> LeadCarObservation:
        if frame.size != (ANALYSIS_W, ANALYSIS_H) or frame.mode != "RGB":
            small = frame.convert("RGB").resize((ANALYSIS_W, ANALYSIS_H), Image.Resampling.BILINEAR)
        else:
            small = frame

        rgb = small.tobytes()
        w, h = ANALYSIS_W, ANALYSIS_H

        # Precompute grayscale luminance array for fast edge & shadow scoring
        luma = bytearray(w * h)
        for i in range(w * h):
            p = i * 3
            luma[i] = (77 * rgb[p] + 150 * rgb[p + 1] + 29 * rgb[p + 2]) >> 8

        # Estimate reference asphalt luminance from lower road strip
        asphalt_samples = []
        for y in range(138, 168, 4):
            row_start = y * w
            for x in range(95, 225, 6):
                asphalt_samples.append(luma[row_start + x])
        asphalt_samples.sort()
        road_bg = asphalt_samples[len(asphalt_samples) // 2] if asphalt_samples else 85

        best_score = 0.0
        best_cand: Optional[Tuple[int, int, int, int, float, float]] = None  # x1, y1, x2, y2, red_score, dist_m

        # Scan candidate vehicle contact rows y2 from near (158) up toward horizon (98)
        for y2 in range(158, 97, -2):
            dy_h = max(4.0, y2 - HORIZON_Y)
            # Ground-plane expected distance & corresponding expected sedan pixel width
            dist_from_y = (CAMERA_HEIGHT_M * FOCAL_PX) / dy_h
            expected_w = (VEHICLE_WIDTH_M * FOCAL_PX) / max(4.5, dist_from_y)
            if expected_w < 11.0 or expected_w > 155.0:
                continue

            # Ego-lane horizontal corridor bounds at row y2
            corr_l, corr_r = self._corridor_bounds(y2, lane_obs)
            if corr_r - corr_l < max(16, int(expected_w * 0.7)):
                continue

            # Find dark underside shadow runs across y2 (averaged over y2-1..y2+1 for stability)
            shadow_thresh = max(36, min(62, road_bg - 24))
            row0 = (y2 - 1) * w
            row1 = y2 * w
            row2 = min(h - 1, y2 + 1) * w

            x = corr_l
            while x < corr_r:
                lum_avg = (luma[row0 + x] + luma[row1 + x] + luma[row2 + x]) // 3
                if lum_avg <= shadow_thresh:
                    run_start = x
                    gap = 0
                    x += 1
                    while x < corr_r:
                        la = (luma[row0 + x] + luma[row1 + x] + luma[row2 + x]) // 3
                        if la <= shadow_thresh + 6:
                            gap = 0
                            x += 1
                        else:
                            gap += 1
                            if gap > 2:
                                break
                            x += 1
                    run_end = x - gap
                    run_w = run_end - run_start

                    # Reject runs that don't match expected vehicle width at this road row
                    if not (0.58 * expected_w <= run_w <= 1.52 * expected_w):
                        continue

                    # Reject road-wide horizontal shadows (e.g., bridge truss or powerline shadows)
                    # that continue dark beyond the ego-lane corridor flanks.
                    if (run_start - corr_l) <= 3 and (corr_r - run_end) <= 3:
                        out_l = max(0, run_start - 8)
                        out_r = min(w - 1, run_end + 8)
                        if luma[row1 + out_l] <= shadow_thresh + 10 and luma[row1 + out_r] <= shadow_thresh + 10:
                            continue

                    # Candidate rear bounding box above the underside shadow
                    box_h = max(10, int(run_w * 0.72))
                    y1 = max(28, y2 - box_h)
                    x1 = max(4, run_start)
                    x2 = min(w - 5, run_end)
                    box_w = x2 - x1
                    if box_w < 10 or (y2 - y1) < 8:
                        continue

                    # Verify underside shadow is genuinely darker than the lower bumper/trunk above it
                    shadow_mean = sum(luma[row1 + xx] for xx in range(x1 + 2, max(x1 + 3, x2 - 2), 2)) / max(
                        1, len(range(x1 + 2, max(x1 + 3, x2 - 2), 2))
                    )
                    bumper_y = max(y1 + 2, y2 - max(4, int(box_h * 0.30)))
                    bumper_row = bumper_y * w
                    bumper_samples = [luma[bumper_row + xx] for xx in range(x1 + 2, max(x1 + 3, x2 - 2), 2)]
                    bumper_mean = sum(bumper_samples) / max(1, len(bumper_samples))
                    if bumper_mean - shadow_mean < 22.0:
                        continue

                    # Verify it's a 3D vehicle silhouette, not a flat road shadow or bridge stripe:
                    # 1) Measure vertical boundary edge contrast along left/right flanks of box
                    edge_sum = 0
                    edge_cnt = 0
                    for yy in range(y1 + 2, y2 - 2, 2):
                        r_off = yy * w
                        left_grad = abs(luma[r_off + min(w - 1, x1 + 2)] - luma[r_off + max(0, x1 - 3)])
                        right_grad = abs(luma[r_off + max(0, x2 - 2)] - luma[r_off + min(w - 1, x2 + 3)])
                        edge_sum += left_grad + right_grad
                        edge_cnt += 2
                    flank_edge = edge_sum / max(1, edge_cnt)

                    # 2) Check internal rear-body contrast (rear window vs trunk/bumper vs roof)
                    cx = (x1 + x2) // 2
                    body_samples = []
                    for yy in range(y1 + 2, y2 - 2, 3):
                        r_off = yy * w
                        for xx in range(x1 + 2, x2 - 2, 3):
                            body_samples.append(luma[r_off + xx])
                    if not body_samples:
                        continue
                    body_mean = sum(body_samples) / len(body_samples)
                    body_var = sum((v - body_mean) ** 2 for v in body_samples) / len(body_samples)

                    # Flat road shadows are uniformly dark with low variance and weak flank edges above road
                    if flank_edge < 18.0 or body_var < 220.0:
                        continue

                    # 3) Check that the region just above the box isn't identical dark shadow
                    # (vehicle top edge contrasts against sky/horizon/distant road)
                    top_y_in = min(h - 1, y1 + 2)
                    top_y_out = max(28, y1 - 4)
                    top_diff = abs(luma[top_y_in * w + cx] - luma[top_y_out * w + cx])

                    # 4) Detect red taillight / brake-light clusters in rear lamp band (mid 38%-72% of box)
                    lamp_y1 = y1 + int(box_h * 0.34)
                    lamp_y2 = y1 + int(box_h * 0.74)
                    red_pixels = 0
                    bright_red_pixels = 0
                    lamp_total = 0
                    for yy in range(lamp_y1, max(lamp_y1 + 1, lamp_y2)):
                        r_off = yy * w * 3
                        for xx in range(x1, x2):
                            idx = r_off + xx * 3
                            rr = rgb[idx]
                            gg = rgb[idx + 1]
                            bb = rgb[idx + 2]
                            lamp_total += 1
                            red_excess = rr - max(gg, bb)
                            if rr >= 135 and red_excess >= 42:
                                red_pixels += 1
                                if rr >= 195 and red_excess >= 85:
                                    bright_red_pixels += 1

                    red_ratio = red_pixels / max(1, lamp_total)
                    bright_red_ratio = bright_red_pixels / max(1, lamp_total)

                    # 5) Symmetry & lane-centering bonus
                    corridor_center = 0.5 * (corr_l + corr_r)
                    center_err = abs(cx - corridor_center) / max(10.0, 0.5 * (corr_r - corr_l))
                    if center_err > 0.92:
                        continue

                    # Composite physical confidence score
                    width_fit = max(0.0, 1.0 - abs(box_w - expected_w) / (0.65 * expected_w))
                    edge_score = min(1.0, flank_edge / 42.0)
                    struct_score = min(1.0, (body_var ** 0.5) / 28.0)
                    top_score = min(1.0, top_diff / 30.0)
                    lamp_bonus = min(0.35, red_ratio * 3.0)
                    center_score = max(0.0, 1.0 - 0.55 * center_err)

                    score = (
                        0.28 * width_fit
                        + 0.25 * edge_score
                        + 0.20 * struct_score
                        + 0.12 * top_score
                        + 0.15 * center_score
                        + lamp_bonus
                    )

                    # Prefer closer legitimate vehicles if score is strong
                    if score > best_score and score >= 0.46:
                        dist_from_w = (VEHICLE_WIDTH_M * FOCAL_PX) / max(8.0, float(box_w))
                        blended_dist = 0.65 * dist_from_w + 0.35 * dist_from_y
                        best_score = score
                        best_cand = (
                            x1,
                            y1,
                            x2,
                            y2,
                            round(min(1.0, bright_red_ratio * 12.0 + red_ratio * 2.0), 3),
                            blended_dist,
                        )
                else:
                    x += 1

        if best_cand is not None:
            x1, y1, x2, y2, red_score, raw_dist = best_cand
            self._miss_streak = 0

            # Smooth bounding box and distance to reduce single-frame jitter
            alpha_d = 0.42
            prev_dist = self._smooth_distance
            if self._smooth_distance is None:
                self._smooth_distance = raw_dist
                self._smooth_bbox = (float(x1), float(y1), float(x2), float(y2))
                self._smooth_closing = 0.0
            else:
                self._smooth_distance = alpha_d * raw_dist + (1.0 - alpha_d) * self._smooth_distance
                sb = self._smooth_bbox
                self._smooth_bbox = (
                    alpha_d * x1 + (1.0 - alpha_d) * sb[0],
                    alpha_d * y1 + (1.0 - alpha_d) * sb[1],
                    alpha_d * x2 + (1.0 - alpha_d) * sb[2],
                    alpha_d * y2 + (1.0 - alpha_d) * sb[3],
                )
                if dt_s > 1e-4:
                    inst_closing = (prev_dist - self._smooth_distance) / dt_s
                    inst_closing = max(-25.0, min(25.0, inst_closing))
                    self._smooth_closing = 0.30 * inst_closing + 0.70 * self._smooth_closing

            ttc_s: Optional[float] = None
            if self._smooth_closing > 0.65 and self._smooth_distance is not None:
                ttc_s = round(min(25.0, self._smooth_distance / self._smooth_closing), 2)

            sb = self._smooth_bbox
            return LeadCarObservation(
                detected=True,
                confidence=round(min(1.0, best_score), 3),
                bbox=(int(round(sb[0])), int(round(sb[1])), int(round(sb[2])), int(round(sb[3]))),
                distance_m=round(self._smooth_distance, 2),
                closing_rate_mps=round(self._smooth_closing, 2),
                ttc_s=ttc_s,
                brake_lights_cue=(red_score >= 0.32),
                brake_red_score=red_score,
            )

        # Short occlusion grace period (up to 2 frames) before clearing lead-car lock
        self._miss_streak += 1
        if self._miss_streak <= 2 and self._smooth_distance is not None and self._smooth_bbox is not None:
            sb = self._smooth_bbox
            return LeadCarObservation(
                detected=True,
                confidence=0.35,
                bbox=(int(round(sb[0])), int(round(sb[1])), int(round(sb[2])), int(round(sb[3]))),
                distance_m=round(self._smooth_distance, 2),
                closing_rate_mps=round(self._smooth_closing, 2),
                ttc_s=(
                    round(min(25.0, self._smooth_distance / self._smooth_closing), 2)
                    if self._smooth_closing > 0.65
                    else None
                ),
                brake_lights_cue=False,
                brake_red_score=0.0,
            )

        self._smooth_distance = None
        self._smooth_bbox = None
        self._smooth_closing = 0.0
        return LeadCarObservation(
            detected=False,
            confidence=0.0,
            bbox=None,
            distance_m=None,
            closing_rate_mps=None,
            ttc_s=None,
            brake_lights_cue=False,
            brake_red_score=0.0,
        )

    @staticmethod
    def _corridor_bounds(y: int, lane_obs: LaneObservation) -> Tuple[int, int]:
        """Compute horizontal [left, right] search corridor inside the ego lane at row y."""
        if (
            lane_obs.lane_confidence >= 0.35
            and lane_obs.left_line is not None
            and lane_obs.right_line is not None
        ):
            lx = lane_obs.left_line[0] * y + lane_obs.left_line[1]
            rx = lane_obs.right_line[0] * y + lane_obs.right_line[1]
            if rx - lx >= 24:
                # Slight inward margin to ignore lane-paint artifacts while keeping full ego lane
                pad = max(2, int((rx - lx) * 0.04))
                return max(8, int(lx + pad)), min(ANALYSIS_W - 8, int(rx - pad))

        # Fallback calibrated center corridor if lanes are temporarily obscured
        frac = max(0.0, min(1.0, (y - HORIZON_Y) / (ANALYSIS_H - HORIZON_Y)))
        half_w = 24.0 + 92.0 * frac
        cx = ANALYSIS_W * 0.5
        return max(8, int(cx - half_w)), min(ANALYSIS_W - 8, int(cx + half_w))
