"""
Warning thresholds, hysteresis state machine, and telemetry data models for TSX Assist.

SAFETY BOUNDARY:
    This module produces advisory warning signals only.
    It contains zero vehicle-control, steering, braking, or throttle logic.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

SAFETY_STATEMENT = (
    "WARNINGS ONLY — Advisory driver assistance overlay. "
    "Never steers, brakes, or controls throttle."
)

SEVERITY_ORDER = {
    "NONE": 0,
    "ADVISORY": 1,
    "CAUTION": 2,
    "WARNING": 3,
}


@dataclass(frozen=True)
class WarningThresholds:
    """Configurable thresholds and debounce durations for warnings-only alerts."""

    # Lane offset is normalized: -1.0 = on left lane line, 0.0 = centered, +1.0 = on right lane line
    lane_drift_enter: float = 0.36
    lane_drift_exit: float = 0.27
    lane_drift_hold_s: float = 0.30

    lane_departure_enter: float = 0.54
    lane_departure_exit: float = 0.43
    lane_departure_hold_s: float = 0.22

    # Lead-car distance & headway thresholds
    following_caution_m: float = 28.0
    following_caution_exit_m: float = 31.5
    following_caution_headway_s: float = 1.6
    following_caution_hold_s: float = 0.30

    fcw_distance_m: float = 15.5
    fcw_distance_exit_m: float = 18.5
    fcw_ttc_s: float = 2.4
    fcw_ttc_max_distance_m: float = 32.0
    fcw_hold_s: float = 0.20

    # Auxiliary brake-light caution cue
    brake_cue_max_distance_m: float = 36.0
    brake_cue_hold_s: float = 0.20

    # Lane visibility / glare / shadow reliability floor
    min_lane_confidence: float = 0.35
    lane_lost_hold_s: float = 0.90
    glare_warning_ratio: float = 0.14

    # Nominal highway cruise speed (m/s) used when no GPS speed track is provided (~55 mph = 24.6 m/s)
    nominal_speed_mps: float = 24.6

    # Automatic false-alarm candidate heuristic thresholds
    transient_max_duration_s: float = 0.55

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ActiveWarning:
    code: str
    severity: str  # ADVISORY | CAUTION | WARNING
    category: str  # lane | following | visibility
    message: str
    value: Optional[float] = None
    unit: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WarningEpisode:
    event_id: str
    code: str
    severity: str
    category: str
    message: str
    start_s: float
    end_s: float
    duration_s: float
    start_frame: int
    end_frame: int
    peak_value: Optional[float]
    unit: Optional[str]
    min_lane_confidence: float
    max_glare_ratio: float
    auto_false_alarm_candidate: bool
    auto_flag_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class WarningEvaluator:
    """
    Stateful temporal debouncer / hysteresis evaluator.
    Converts raw frame-by-frame lane and lead-car observations into debounced
    advisory warnings and discrete warning episodes for trip + false-alarm logging.
    """

    def __init__(self, thresholds: Optional[WarningThresholds] = None) -> None:
        self.t = thresholds or WarningThresholds()
        self._timers: Dict[str, float] = {}
        self._active: Dict[str, bool] = {}
        self._open_episodes: Dict[str, Dict[str, Any]] = {}
        self.episodes: List[WarningEpisode] = []
        self._episode_counter = 0

    def _update_hysteresis(
        self,
        key: str,
        enter_cond: bool,
        stay_cond: bool,
        hold_s: float,
        dt_s: float,
    ) -> bool:
        was_active = self._active.get(key, False)
        if was_active:
            if stay_cond:
                return True
            self._active[key] = False
            self._timers[key] = 0.0
            return False

        if enter_cond:
            elapsed = self._timers.get(key, 0.0) + dt_s
            self._timers[key] = elapsed
            if elapsed >= hold_s:
                self._active[key] = True
                return True
        else:
            self._timers[key] = 0.0
        return False

    def evaluate_frame(
        self,
        frame_idx: int,
        timestamp_s: float,
        dt_s: float,
        lane_offset: Optional[float],
        lane_confidence: float,
        glare_ratio: float,
        lead_car_detected: bool,
        lead_distance_m: Optional[float],
        closing_rate_mps: Optional[float],
        ttc_s: Optional[float],
        brake_lights_cue: bool,
    ) -> tuple[str, List[ActiveWarning], str]:
        """
        Evaluate a single frame and return:
            (lane_state, active_warnings, highest_severity)
        """
        t = self.t
        warnings: List[ActiveWarning] = []

        # 1. Lane visibility / confidence
        low_conf = lane_confidence < t.min_lane_confidence
        lane_lost_active = self._update_hysteresis(
            "LANE_LOST",
            enter_cond=low_conf,
            stay_cond=low_conf,
            hold_s=t.lane_lost_hold_s,
            dt_s=dt_s,
        )

        # 2. Lane drift & departure (only evaluated when lane confidence is usable)
        abs_off = abs(lane_offset) if (lane_offset is not None and not low_conf) else 0.0
        dep_active = self._update_hysteresis(
            "LANE_DEPARTURE",
            enter_cond=(not low_conf and abs_off >= t.lane_departure_enter),
            stay_cond=(not low_conf and abs_off >= t.lane_departure_exit),
            hold_s=t.lane_departure_hold_s,
            dt_s=dt_s,
        )
        drift_active = self._update_hysteresis(
            "LANE_DRIFT",
            enter_cond=(not low_conf and abs_off >= t.lane_drift_enter),
            stay_cond=(not low_conf and abs_off >= t.lane_drift_exit),
            hold_s=t.lane_drift_hold_s,
            dt_s=dt_s,
        )

        if low_conf:
            lane_state = "LANE_LOST"
        elif dep_active and lane_offset is not None:
            lane_state = "DEPARTURE_LEFT" if lane_offset < 0 else "DEPARTURE_RIGHT"
        elif drift_active and lane_offset is not None:
            lane_state = "DRIFT_LEFT" if lane_offset < 0 else "DRIFT_RIGHT"
        else:
            lane_state = "CENTERED"

        if lane_lost_active:
            warnings.append(
                ActiveWarning(
                    code="LOW_VISIBILITY_LANE_LOST",
                    severity="ADVISORY",
                    category="visibility",
                    message=(
                        "Lane markings obscured (glare/shadow) — warnings paused"
                        if glare_ratio >= t.glare_warning_ratio
                        else "Low lane-marking confidence — driver stay centered"
                    ),
                    value=round(lane_confidence, 2),
                    unit="conf",
                )
            )
        elif dep_active and lane_offset is not None:
            side = "LEFT" if lane_offset < 0 else "RIGHT"
            warnings.append(
                ActiveWarning(
                    code=f"LANE_DEPARTURE_{side}",
                    severity="WARNING",
                    category="lane",
                    message=f"Lane departure {side.lower()} (offset {lane_offset:+.2f})",
                    value=round(lane_offset, 3),
                    unit="norm_offset",
                )
            )
        elif drift_active and lane_offset is not None:
            side = "LEFT" if lane_offset < 0 else "RIGHT"
            warnings.append(
                ActiveWarning(
                    code=f"LANE_DRIFT_{side}",
                    severity="CAUTION",
                    category="lane",
                    message=f"Drifting {side.lower()} toward lane line (offset {lane_offset:+.2f})",
                    value=round(lane_offset, 3),
                    unit="norm_offset",
                )
            )

        # 3. Lead-car distance & forward-collision warning
        headway_s = (
            lead_distance_m / t.nominal_speed_mps
            if (lead_car_detected and lead_distance_m is not None and t.nominal_speed_mps > 0)
            else None
        )
        fcw_enter = bool(
            lead_car_detected
            and lead_distance_m is not None
            and (
                lead_distance_m <= t.fcw_distance_m
                or (
                    ttc_s is not None
                    and ttc_s <= t.fcw_ttc_s
                    and lead_distance_m <= t.fcw_ttc_max_distance_m
                )
            )
        )
        fcw_stay = bool(
            lead_car_detected
            and lead_distance_m is not None
            and (
                lead_distance_m <= t.fcw_distance_exit_m
                or (
                    ttc_s is not None
                    and ttc_s <= (t.fcw_ttc_s + 0.5)
                    and lead_distance_m <= t.fcw_ttc_max_distance_m
                )
            )
        )
        fcw_active = self._update_hysteresis(
            "FCW",
            enter_cond=fcw_enter,
            stay_cond=fcw_stay,
            hold_s=t.fcw_hold_s,
            dt_s=dt_s,
        )

        follow_enter = bool(
            lead_car_detected
            and lead_distance_m is not None
            and (
                lead_distance_m <= t.following_caution_m
                or (headway_s is not None and headway_s <= t.following_caution_headway_s)
            )
        )
        follow_stay = bool(
            lead_car_detected
            and lead_distance_m is not None
            and lead_distance_m <= t.following_caution_exit_m
        )
        follow_active = self._update_hysteresis(
            "FOLLOWING_CAUTION",
            enter_cond=follow_enter,
            stay_cond=follow_stay,
            hold_s=t.following_caution_hold_s,
            dt_s=dt_s,
        )

        if fcw_active and lead_distance_m is not None:
            ttc_note = f", TTC {ttc_s:.1f}s" if ttc_s is not None else ""
            warnings.append(
                ActiveWarning(
                    code="FORWARD_COLLISION_WARNING",
                    severity="WARNING",
                    category="following",
                    message=f"Close lead vehicle ({lead_distance_m:.1f} m{ttc_note}) — increase gap",
                    value=round(lead_distance_m, 2),
                    unit="m",
                )
            )
        elif follow_active and lead_distance_m is not None:
            warnings.append(
                ActiveWarning(
                    code="FOLLOWING_DISTANCE_CAUTION",
                    severity="CAUTION",
                    category="following",
                    message=f"Following distance tightening ({lead_distance_m:.1f} m)",
                    value=round(lead_distance_m, 2),
                    unit="m",
                )
            )

        # 4. Brake-light cue ahead
        brake_enter = bool(
            lead_car_detected
            and brake_lights_cue
            and lead_distance_m is not None
            and lead_distance_m <= t.brake_cue_max_distance_m
        )
        brake_active = self._update_hysteresis(
            "BRAKE_LIGHT_AHEAD",
            enter_cond=brake_enter,
            stay_cond=brake_enter,
            hold_s=t.brake_cue_hold_s,
            dt_s=dt_s,
        )
        if brake_active and lead_distance_m is not None:
            warnings.append(
                ActiveWarning(
                    code="LEAD_BRAKE_LIGHTS_CUE",
                    severity="ADVISORY",
                    category="following",
                    message=f"Lead vehicle brake lights visible ({lead_distance_m:.1f} m ahead)",
                    value=round(lead_distance_m, 2),
                    unit="m",
                )
            )

        # Track discrete episodes for event log + false-alarm review
        self._track_episodes(
            frame_idx=frame_idx,
            timestamp_s=timestamp_s,
            warnings=warnings,
            lane_confidence=lane_confidence,
            glare_ratio=glare_ratio,
        )

        highest = "NONE"
        for w in warnings:
            if SEVERITY_ORDER[w.severity] > SEVERITY_ORDER[highest]:
                highest = w.severity

        return lane_state, warnings, highest

    def _track_episodes(
        self,
        frame_idx: int,
        timestamp_s: float,
        warnings: List[ActiveWarning],
        lane_confidence: float,
        glare_ratio: float,
    ) -> None:
        current_by_code = {w.code: w for w in warnings}

        # Close episodes no longer active
        for code in list(self._open_episodes.keys()):
            if code not in current_by_code:
                self._close_episode(code)

        # Open or update active episodes
        for code, w in current_by_code.items():
            if code not in self._open_episodes:
                self._episode_counter += 1
                self._open_episodes[code] = {
                    "event_id": f"evt_{self._episode_counter:03d}",
                    "code": code,
                    "severity": w.severity,
                    "category": w.category,
                    "message": w.message,
                    "start_s": timestamp_s,
                    "end_s": timestamp_s,
                    "start_frame": frame_idx,
                    "end_frame": frame_idx,
                    "peak_value": w.value,
                    "unit": w.unit,
                    "min_lane_confidence": lane_confidence,
                    "max_glare_ratio": glare_ratio,
                }
            else:
                ep = self._open_episodes[code]
                ep["end_s"] = timestamp_s
                ep["end_frame"] = frame_idx
                ep["min_lane_confidence"] = min(ep["min_lane_confidence"], lane_confidence)
                ep["max_glare_ratio"] = max(ep["max_glare_ratio"], glare_ratio)
                if w.value is not None:
                    if ep["peak_value"] is None:
                        ep["peak_value"] = w.value
                    elif w.category == "lane" and abs(w.value) > abs(ep["peak_value"]):
                        ep["peak_value"] = w.value
                        ep["message"] = w.message
                    elif w.category == "following" and w.value < ep["peak_value"]:
                        ep["peak_value"] = w.value
                        ep["message"] = w.message

    def _close_episode(self, code: str) -> None:
        ep = self._open_episodes.pop(code)
        duration_s = round(max(0.0, ep["end_s"] - ep["start_s"]), 3)
        reasons: List[str] = []
        if duration_s < self.t.transient_max_duration_s:
            reasons.append("transient_short_duration")
        if ep["max_glare_ratio"] >= self.t.glare_warning_ratio and code != "LOW_VISIBILITY_LANE_LOST":
            reasons.append("high_sun_glare_frame")
        if ep["category"] == "lane" and ep["min_lane_confidence"] < 0.48:
            reasons.append("low_lane_confidence_margin")

        self.episodes.append(
            WarningEpisode(
                event_id=ep["event_id"],
                code=ep["code"],
                severity=ep["severity"],
                category=ep["category"],
                message=ep["message"],
                start_s=round(ep["start_s"], 3),
                end_s=round(ep["end_s"], 3),
                duration_s=duration_s,
                start_frame=ep["start_frame"],
                end_frame=ep["end_frame"],
                peak_value=ep["peak_value"],
                unit=ep["unit"],
                min_lane_confidence=round(ep["min_lane_confidence"], 3),
                max_glare_ratio=round(ep["max_glare_ratio"], 3),
                auto_false_alarm_candidate=bool(reasons),
                auto_flag_reasons=reasons,
            )
        )

    def finalize(self) -> List[WarningEpisode]:
        for code in list(self._open_episodes.keys()):
            self._close_episode(code)
        self.episodes.sort(key=lambda e: (e.start_s, e.event_id))

        # Caution transitions immediately adjacent (<= 0.25s) to a same-category WARNING
        # represent smooth escalation or recovery rather than isolated transient false alarms.
        warnings_by_cat: Dict[str, List[WarningEpisode]] = {}
        for ep in self.episodes:
            if ep.severity == "WARNING":
                warnings_by_cat.setdefault(ep.category, []).append(ep)

        for ep in self.episodes:
            if ep.severity == "CAUTION" and "transient_short_duration" in ep.auto_flag_reasons:
                siblings = warnings_by_cat.get(ep.category, [])
                adjacent = any(
                    (abs(ep.end_s - w.start_s) <= 0.25 or abs(ep.start_s - w.end_s) <= 0.25)
                    for w in siblings
                )
                if adjacent:
                    ep.auto_flag_reasons = [r for r in ep.auto_flag_reasons if r != "transient_short_duration"]
                    ep.auto_false_alarm_candidate = bool(ep.auto_flag_reasons)

        return self.episodes
