"""
Real pixel-level lane marking detector for TSX Assist.

Operates on raw RGB video frames (PIL.Image) downscaled to a standardized
320x180 analysis space so both 360p test clips and 1080p phone dashcam
recordings process consistently and quickly without heavy GPU dependencies.

Algorithm:
    1. Road-surface trapezoidal Region of Interest (ROI) in lower frame half.
    2. Row-adaptive asphalt luminance estimation to tolerate overcast/shadows.
    3. White & yellow lane-marking pixel extraction + contiguous run width
       filtering (rejecting wide glare blobs and car roofs).
    4. RANSAC-style line consensus fitting for left (negative slope) and right
       (positive slope) lane boundaries, refined by ordinary least squares.
    5. Exponential temporal smoothing + glare ratio estimation for false-alarm
       diagnostics.

SAFETY BOUNDARY:
    Read-only lane perception for advisory warnings only. Never steers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple
from PIL import Image

ANALYSIS_W = 320
ANALYSIS_H = 180


@dataclass
class LaneObservation:
    lane_offset: Optional[float]          # -1.0 (left line) .. 0.0 (centered) .. +1.0 (right line)
    lane_confidence: float                # 0.0 .. 1.0
    lane_width_px: Optional[float]        # pixel width at bottom reference row (in 320x180 space)
    left_line: Optional[Tuple[float, float]]   # (slope m, intercept b) for x = m*y + b in 320x180 space
    right_line: Optional[Tuple[float, float]]  # (slope m, intercept b) for x = m*y + b in 320x180 space
    left_inliers: int
    right_inliers: int
    glare_ratio: float                    # fraction of road ROI pixels saturated (>228 luma)


class LaneDetector:
    """Frame-by-frame lane line and lateral offset detector."""

    def __init__(self) -> None:
        self._smooth_left: Optional[Tuple[float, float]] = None
        self._smooth_right: Optional[Tuple[float, float]] = None
        self._left_miss_streak = 0
        self._right_miss_streak = 0
        self._last_lane_width: float = 196.0  # nominal lane width at y=166 in 320x180 space

    def reset(self) -> None:
        self._smooth_left = None
        self._smooth_right = None
        self._left_miss_streak = 0
        self._right_miss_streak = 0
        self._last_lane_width = 196.0

    def detect(self, frame: Image.Image) -> LaneObservation:
        if frame.size != (ANALYSIS_W, ANALYSIS_H) or frame.mode != "RGB":
            small = frame.convert("RGB").resize((ANALYSIS_W, ANALYSIS_H), Image.Resampling.BILINEAR)
        else:
            small = frame

        rgb = small.tobytes()
        w, h = ANALYSIS_W, ANALYSIS_H

        # Scanlines across the lower-half road trapezoid
        y_top = 102
        y_bot = 172
        y_ref = 166
        step_y = 3

        left_pts: List[Tuple[float, float]] = []
        right_pts: List[Tuple[float, float]] = []

        roi_pixels = 0
        glare_pixels = 0

        for y in range(y_top, y_bot, step_y):
            # Perspective trapezoid x-bounds widen as y approaches bottom of frame
            frac = (y - y_top) / max(1, (y_bot - y_top))
            x_min = max(4, int(92 - 86 * frac))
            x_max = min(w - 5, int(228 + 86 * frac))
            row_offset = y * w * 3

            # Compute row luminance samples + glare count
            lumas: List[int] = []
            row_r: List[int] = []
            row_g: List[int] = []
            row_b: List[int] = []

            for x in range(x_min, x_max):
                idx = row_offset + x * 3
                r = rgb[idx]
                g = rgb[idx + 1]
                b = rgb[idx + 2]
                luma = (77 * r + 150 * g + 29 * b) >> 8
                lumas.append(luma)
                row_r.append(r)
                row_g.append(g)
                row_b.append(b)
                roi_pixels += 1
                if luma >= 228:
                    glare_pixels += 1

            if len(lumas) < 20:
                continue

            # Robust asphalt background estimate via lower-middle quantile (35th percentile)
            sorted_luma = sorted(lumas)
            bg_luma = sorted_luma[len(sorted_luma) // 3]
            white_thresh = max(142, min(215, bg_luma + 42))
            max_run_width = int(6 + 11 * frac)

            # Extract bright white or yellow lane-marking runs on this scanline
            n = len(lumas)
            i = 0
            runs: List[Tuple[float, int, bool]] = []  # (center_x, width, is_yellow)
            while i < n:
                r = row_r[i]
                g = row_g[i]
                b = row_b[i]
                luma = lumas[i]
                spread = max(r, g, b) - min(r, g, b)
                is_white = (luma >= white_thresh and spread <= 55)
                is_yellow = (
                    r >= 145
                    and g >= 115
                    and b <= 125
                    and (r - b) >= 42
                    and (g - b) >= 24
                    and luma >= bg_luma + 22
                )
                if is_white or is_yellow:
                    start = i
                    yellow_hits = 1 if is_yellow else 0
                    i += 1
                    while i < n:
                        r2, g2, b2, l2 = row_r[i], row_g[i], row_b[i], lumas[i]
                        sp2 = max(r2, g2, b2) - min(r2, g2, b2)
                        w2 = (l2 >= white_thresh - 10 and sp2 <= 60)
                        y2 = (
                            r2 >= 140
                            and g2 >= 110
                            and b2 <= 130
                            and (r2 - b2) >= 38
                            and (g2 - b2) >= 20
                            and l2 >= bg_luma + 18
                        )
                        if w2 or y2:
                            if y2:
                                yellow_hits += 1
                            i += 1
                        else:
                            break
                    run_w = i - start
                    if 1 <= run_w <= max_run_width:
                        # Check contrast against immediate road neighbors (reject flat bright haze)
                        left_bg = lumas[max(0, start - 3)]
                        right_bg = lumas[min(n - 1, i + 2)]
                        peak_luma = max(lumas[start:i])
                        if peak_luma - min(left_bg, right_bg) >= 26:
                            cx = x_min + (start + i - 1) * 0.5
                            runs.append((cx, run_w, yellow_hits > (run_w // 2)))
                else:
                    i += 1

            # Partition runs into left and right candidate buckets using predicted center
            split_x = self._predicted_center_x(y)
            left_candidates = [r for r in runs if r[0] < split_x - 8]
            right_candidates = [r for r in runs if r[0] > split_x + 8]

            # Prefer innermost credible lane marking on each side (closest to ego lane)
            if left_candidates:
                # Prefer yellow markings on the left if present, otherwise innermost left run
                yellow_left = [r for r in left_candidates if r[2]]
                chosen = max(yellow_left or left_candidates, key=lambda item: item[0])
                left_pts.append((chosen[0], float(y)))
            if right_candidates:
                chosen = min(right_candidates, key=lambda item: item[0])
                right_pts.append((chosen[0], float(y)))

        glare_ratio = glare_pixels / max(1, roi_pixels)

        # If severe sun glare washes out the road ROI, attenuate line acceptance
        left_fit, left_inliers = self._fit_line_ransac(left_pts, slope_min=-2.4, slope_max=-0.28)
        right_fit, right_inliers = self._fit_line_ransac(right_pts, slope_min=0.28, slope_max=2.4)

        # Geometric sanity check between left and right lines at y_ref
        if left_fit is not None and right_fit is not None:
            lx = left_fit[0] * y_ref + left_fit[1]
            rx = right_fit[0] * y_ref + right_fit[1]
            width_at_ref = rx - lx
            if not (110.0 <= width_at_ref <= 290.0):
                # Keep the side with more inliers if geometry disagrees
                if left_inliers >= right_inliers:
                    right_fit, right_inliers = None, 0
                else:
                    left_fit, left_inliers = None, 0

        # Temporal exponential smoothing
        alpha = 0.50
        if left_fit is not None and left_inliers >= 4:
            if self._smooth_left is None:
                self._smooth_left = left_fit
            else:
                self._smooth_left = (
                    alpha * left_fit[0] + (1 - alpha) * self._smooth_left[0],
                    alpha * left_fit[1] + (1 - alpha) * self._smooth_left[1],
                )
            self._left_miss_streak = 0
        else:
            self._left_miss_streak += 1
            if self._left_miss_streak > 4:
                self._smooth_left = None

        if right_fit is not None and right_inliers >= 4:
            if self._smooth_right is None:
                self._smooth_right = right_fit
            else:
                self._smooth_right = (
                    alpha * right_fit[0] + (1 - alpha) * self._smooth_right[0],
                    alpha * right_fit[1] + (1 - alpha) * self._smooth_right[1],
                )
            self._right_miss_streak = 0
        else:
            self._right_miss_streak += 1
            if self._right_miss_streak > 4:
                self._smooth_right = None

        # Confidence scoring
        max_possible = (y_bot - y_top) / step_y
        left_score = min(1.0, left_inliers / max(1.0, max_possible * 0.55)) if left_fit else 0.0
        right_score = min(1.0, right_inliers / max(1.0, max_possible * 0.45)) if right_fit else 0.0

        # Penalize confidence under severe glare washout
        glare_penalty = max(0.0, (glare_ratio - 0.10) * 3.5)
        if left_fit and right_fit:
            confidence = max(0.0, min(1.0, 0.5 * (left_score + right_score) - glare_penalty))
        elif left_fit or right_fit:
            confidence = max(0.0, min(0.72, 0.72 * max(left_score, right_score) - glare_penalty))
        else:
            # Decay briefly if we only have smoothed memory
            memory_decay = max(0.0, 0.28 - 0.08 * min(self._left_miss_streak, self._right_miss_streak))
            confidence = max(0.0, memory_decay - glare_penalty)

        # Compute lateral offset at y_ref
        lane_offset: Optional[float] = None
        lane_width_px: Optional[float] = None
        frame_center_x = w * 0.5

        if self._smooth_left is not None and self._smooth_right is not None:
            lx = self._smooth_left[0] * y_ref + self._smooth_left[1]
            rx = self._smooth_right[0] * y_ref + self._smooth_right[1]
            width = rx - lx
            if 105.0 <= width <= 295.0:
                self._last_lane_width = 0.85 * self._last_lane_width + 0.15 * width
                lane_width_px = round(width, 2)
                lane_center = 0.5 * (lx + rx)
                lane_offset = max(-1.25, min(1.25, (frame_center_x - lane_center) / (width * 0.5)))
        elif self._smooth_left is not None:
            lx = self._smooth_left[0] * y_ref + self._smooth_left[1]
            lane_width_px = round(self._last_lane_width, 2)
            lane_center = lx + 0.5 * self._last_lane_width
            lane_offset = max(-1.25, min(1.25, (frame_center_x - lane_center) / (self._last_lane_width * 0.5)))
        elif self._smooth_right is not None:
            rx = self._smooth_right[0] * y_ref + self._smooth_right[1]
            lane_width_px = round(self._last_lane_width, 2)
            lane_center = rx - 0.5 * self._last_lane_width
            lane_offset = max(-1.25, min(1.25, (frame_center_x - lane_center) / (self._last_lane_width * 0.5)))

        return LaneObservation(
            lane_offset=round(lane_offset, 4) if lane_offset is not None else None,
            lane_confidence=round(confidence, 3),
            lane_width_px=lane_width_px,
            left_line=self._smooth_left,
            right_line=self._smooth_right,
            left_inliers=left_inliers,
            right_inliers=right_inliers,
            glare_ratio=round(glare_ratio, 4),
        )

    def _predicted_center_x(self, y: int) -> float:
        if self._smooth_left is not None and self._smooth_right is not None:
            lx = self._smooth_left[0] * y + self._smooth_left[1]
            rx = self._smooth_right[0] * y + self._smooth_right[1]
            if rx - lx > 30:
                return 0.5 * (lx + rx)
        return ANALYSIS_W * 0.5

    @staticmethod
    def _fit_line_ransac(
        pts: List[Tuple[float, float]],
        slope_min: float,
        slope_max: float,
        inlier_tol_px: float = 5.5,
    ) -> Tuple[Optional[Tuple[float, float]], int]:
        """Deterministic pairwise RANSAC line fit for x = m*y + b."""
        n = len(pts)
        if n < 3:
            return None, 0

        best_inliers: List[Tuple[float, float]] = []
        for i in range(n):
            x1, y1 = pts[i]
            for j in range(i + 1, n):
                x2, y2 = pts[j]
                dy = y2 - y1
                if abs(dy) < 6.0:
                    continue
                m = (x2 - x1) / dy
                if not (slope_min <= m <= slope_max):
                    continue
                b = x1 - m * y1
                inliers = [p for p in pts if abs(p[0] - (m * p[1] + b)) <= inlier_tol_px]
                if len(inliers) > len(best_inliers):
                    best_inliers = inliers

        if len(best_inliers) < 3:
            return None, 0

        # Refine with ordinary least squares over inliers (x as a function of y)
        mean_y = sum(p[1] for p in best_inliers) / len(best_inliers)
        mean_x = sum(p[0] for p in best_inliers) / len(best_inliers)
        var_y = sum((p[1] - mean_y) ** 2 for p in best_inliers)
        if var_y < 1e-6:
            return None, 0
        cov_xy = sum((p[1] - mean_y) * (p[0] - mean_x) for p in best_inliers)
        m = cov_xy / var_y
        if not (slope_min <= m <= slope_max):
            return None, 0
        b = mean_x - m * mean_y
        return (m, b), len(best_inliers)
