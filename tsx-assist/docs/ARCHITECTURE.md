# TSX Assist — System Architecture Map

**Safety Boundary (Hard Constraint):**
TSX Assist is strictly a **read-only, warnings-only advisory system**. It has zero CAN-bus writes, zero OBD-II actuator hooks, zero steering interfaces, zero brake interfaces, and zero throttle control anywhere in the codebase.

---

## End-to-End Dataflow

```mermaid
flowchart LR
    A["Mounted Phone / Dashcam MP4<br/>(started before driving)"] --> B["engine/video_io.py<br/>PyAV Frame Decoder (15fps)"]
    B --> C["engine/lane_detector.py<br/>Road ROI + White/Yellow Runs + RANSAC Fit"]
    B --> D["engine/lead_car_detector.py<br/>Ego Corridor + Underside Shadow + Rear Edges + Brake Cue"]
    C --> D
    C --> E["engine/thresholds.py<br/>Hysteresis & Debounce Warning Evaluator"]
    D --> E
    E --> F["outputs/*_frames.jsonl<br/>Frame-by-Frame Telemetry"]
    E --> G["outputs/*_summary.json<br/>Trip Metrics & Episodes"]
    E --> H["engine/false_alarm_log.py<br/>Auto-Candidates + Driver Review JSONL"]
    E --> I["outputs/*_annotated.mp4<br/>Advisory HUD Overlay Video"]
    F --> J["server.py (127.0.0.1:5180)<br/>Local-First API + Range Video"]
    G --> J
    H --> J
    I --> J
    J --> K["dashboard/ (Browser UI)<br/>Synced Video, Live HUD, False-Alarm Tagging, Exports"]
    L["dashboard/fatigue.js<br/>Pre-Drive Fatigue Check-In (N1 Pattern)"] --> M["Browser localStorage<br/>100% On-Device, Zero Medical Advice"]
```

---

## Module Ownership

| Path | Responsibility | Control Capability |
| --- | --- | --- |
| `engine/lane_detector.py` | Trapezoidal road ROI, adaptive asphalt luminance, white/yellow lane runs, pairwise RANSAC + OLS fit, glare ratio | **None (read-only)** |
| `engine/lead_car_detector.py` | Ego-lane forward corridor scan, underside shadow + 3D silhouette edge validation, pinhole distance, closing rate, TTC, red brake-light cue | **None (read-only)** |
| `engine/thresholds.py` | Debounced hysteresis state machine for lane drift/departure, following caution/FCW, brake-light advisory, low-visibility lane-lost, episode tracking | **None (warnings only)** |
| `engine/false_alarm_log.py` | Auto-flags transient/glare/low-confidence warnings and persists human review tags (`CONFIRMED`, `FALSE_ALARM`, `NEEDS_REVIEW`) in JSONL | **None (logging only)** |
| `engine/video_io.py` | PyAV frame decoding and H.264 `yuv420p` annotated advisory overlay rendering | **None (video I/O)** |
| `engine/detector.py` | CLI & Python pipeline producing JSONL, JSON summary, CSV, false-alarm JSONL, and annotated MP4 | **None (warnings only)** |
| `server.py` | Local-only `127.0.0.1` HTTP server with byte-range video streaming, live run trigger, review persistence, and downloads | **None (local HTTP)** |
| `dashboard/` | Real-telemetry HUD synced to video playback, SVG telemetry timeline, false-alarm review table, trip log export, and N1-style local Pre-Drive Fatigue Check-In | **None (display only)** |

---

## Calibrated Thresholds (`engine/thresholds.py`)

| Warning Code | Severity | Enter Condition | Hold Time | Clear Condition |
| --- | --- | --- | --- | --- |
| `LANE_DRIFT_LEFT` / `RIGHT` | CAUTION | `\|offset\| >= 0.36` | `0.30s` | `\|offset\| < 0.27` |
| `LANE_DEPARTURE_LEFT` / `RIGHT` | WARNING | `\|offset\| >= 0.54` | `0.22s` | `\|offset\| < 0.43` |
| `FOLLOWING_DISTANCE_CAUTION` | CAUTION | `distance <= 28.0 m` or `headway <= 1.6s` | `0.30s` | `distance > 31.5 m` |
| `FORWARD_COLLISION_WARNING` | WARNING | `distance <= 15.5 m` or (`TTC <= 2.4s` and `distance <= 32.0 m`) | `0.20s` | `distance > 18.5 m` |
| `LEAD_BRAKE_LIGHTS_CUE` | ADVISORY | Red brake-light cue + `distance <= 36.0 m` | `0.20s` | Cue clears |
| `LOW_VISIBILITY_LANE_LOST` | ADVISORY | `lane_confidence < 0.35` | `0.90s` | Confidence recovers |

---

## Privacy & Local-First Design

- **Zero cloud uploads:** Video clips, telemetry logs, false-alarm tags, and fatigue check-ins never leave the user's machine.
- **Zero external CDNs or paid APIs:** All charts (SVG), fonts (system stack), and detection run offline.
- **Localhost binding only:** `server.py` binds strictly to `127.0.0.1` (never `0.0.0.0` or LAN IPs).
