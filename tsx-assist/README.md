# TSX Assist — Offline Warnings-Only Driver Assistance for Older Cars

**ForgeHacks Submission (`tsx-assist/` in `Aergia_Studio`)**  
**Builder:** Daniel Alexander Austin Jr. (`I am Daniel / Aergia Studio`)  
**Hard Safety Boundary:** **Warnings only — never steering, brake, or throttle. Zero vehicle-control code exists anywhere in this project.**

---

## 1. The Problem

Millions of dependable older vehicles on the road today — including older daily commuters like an Acura TSX — still run strong mechanically but **never received modern factory driver-assistance warnings** (lane-departure alerts, forward-collision / following-distance cautions, or pre-drive fatigue reflection). Upgrading to a new vehicle just to get basic advisory safety alerts costs \$30,000+, and many aftermarket kits require cloud subscriptions or intrusive wiring.

**TSX Assist** brings **local-first, offline, advisory-only driver warnings** to older cars using a standard windshield-mounted phone/dashcam video feed and a lightweight Python computer-vision pipeline that runs on consumer hardware with zero cloud uploads, zero paid APIs, and zero vehicle control.

---

## 2. Honest Hackathon Disclosure (Dec 17 Baseline vs. Dec 20–27 Scored Work)

To keep judging 100% transparent, this submission draws a clean line between pre-window scaffolding and scored ForgeHacks build-window work (**Dec 20–27, 2026**):

### Pre-Existing Baseline (Dec 17 — Frozen & Disclosed)
- **Dec 17 scaffold only:** dashboard mockup, architecture map, offline lane-detection starter, and synthetic-video test passed.
- That Dec 17 scaffold remained uncommitted on Daniel's local laptop pending review (and was not present in the remote git repository prior to the Dec 20 launch).

### Scored ForgeHacks Build-Window Work (Dec 20–27)
1. **End-to-End Vision Engine (`engine/`):**
   - Pixel-level **lane-marking detector** (`engine/lane_detector.py`): road trapezoid ROI, adaptive asphalt luminance estimation, white + yellow lane run filtering, pairwise RANSAC + OLS line fitting, exponential smoothing, normalized lateral lane offset (`-1.0` left to `+1.0` right), and road glare-ratio diagnostics.
   - Pixel-level **lead-car & following-distance detector** (`engine/lead_car_detector.py`): ego-lane forward corridor scan fusing underside cast shadow, road-wide bridge-shadow rejection, 3D flank-edge & body contrast validation, pinhole camera distance calibration (`m`), closing rate (`m/s`), estimated TTC (`s`), and red brake-light chromatic cue detection.
   - **Temporal hysteresis & warning thresholds (`engine/thresholds.py`):** debounced states for `LANE_DRIFT_LEFT/RIGHT`, `LANE_DEPARTURE_LEFT/RIGHT`, `FOLLOWING_DISTANCE_CAUTION`, `FORWARD_COLLISION_WARNING`, `LEAD_BRAKE_LIGHTS_CUE`, and `LOW_VISIBILITY_LANE_LOST`.
   - **False-alarm logging & review (`engine/false_alarm_log.py`):** automatic flagging of transient spikes (`<0.55s`), high-glare frames, and marginal confidence events into persistent JSONL logs, plus human review classification (`CONFIRMED`, `FALSE_ALARM`, `NEEDS_REVIEW`) with reason tags (`shadow`, `bridge_joint`, `sun_glare`, `merge_lane`, `construction`, `camera_shake`).
   - **Annotated H.264 overlay renderer (`engine/video_io.py` & `engine/detector.py`):** outputs frame-by-frame JSONL (`*_frames.jsonl`), trip summary JSON (`*_summary.json`), spreadsheet CSV (`*_trip_log.csv`), false-alarm log (`*_false_alarms.jsonl`), and browser-playable annotated MP4 (`*_annotated.mp4`).
2. **Live Dashboard Wired to Real Detector Output (`server.py`, `dashboard/`):**
   - Zero mocked numbers — binds directly to real JSONL/JSON detector outputs via `server.py` (`127.0.0.1:5180`).
   - Synchronized H.264 video playback (with HTTP `206` byte-range seeking), live lane-offset gauge, lead-car distance/closing/TTC HUD, optional Web Audio warning chime, click-to-seek SVG telemetry timeline, interactive false-alarm tagging table, live **Re-Run Detector** button, and one-click Trip Log exports (JSON, CSV, False-Alarm JSONL/CSV, and Print Summary).
3. **Pre-Drive Fatigue Check-In (`dashboard/fatigue.js`):**
   - Built on the **N1 local-first pattern**: 50+-readable layout, large `>=48px` tap targets, browser `localStorage` persistence, user-entered pre-drive checklist, transparent non-medical self-check summary, 14-day offline Sleep vs. Alertness SVG trend chart, and JSON backup export. **Zero medical advice.**
4. **Verification & Documentation (`tests/`, `docs/`):**
   - Automated unit, integration, API, and **static safety-boundary tests** (`tests/test_safety_boundary.py`) proving zero vehicle-control code exists anywhere.
   - Architecture map (`docs/ARCHITECTURE.md`) and `<= 3 min` demo script draft (`docs/DEMO_SCRIPT.md`).

### Footage Provenance Status
- **Included test clips (clearly labeled):**
  1. `samples/synthetic_highway_test.mp4` — deterministic 16s calibration baseline clip.
  2. `samples/sample_hampton_gloucester_simulated.mp4` — clearly-labeled **simulated** 24s Hampton–Gloucester / Coleman Bridge scenario (**NOT real dashcam footage**), exercising lane drift/departure, braking lead vehicle, bridge-truss shadow handling, and sun-glare lane-loss advisories.
- **Real Hampton–Gloucester commute footage:** Not yet in the repo at launch; Daniel records with phone securely mounted and started **before** driving (never handled while moving) and drops the `.mp4`/`.mov` into `tsx-assist/clips/` to run the exact same detector pipeline without code changes.

---

## 3. Hard Safety Boundary

- **Warnings ONLY:** TSX Assist displays visual/audio advisory warnings and logs post-drive telemetry. It **never** steers, brakes, accelerates, writes to a CAN bus, or sends any OBD-II actuator command.
- **No Driving Distraction:** Phone must be mounted and recording started **before** shifting into Drive. Never touch, configure, or inspect the dashboard while the vehicle is moving.
- **No Medical Advice:** The pre-drive fatigue check-in is strictly personal self-reflection stored locally in the browser — never a clinical assessment or fitness-to-drive guarantee.

---

## 4. How to Run (Verified From a Clean Checkout)

Requires **Python 3.10+** and only two lightweight dependencies (`pillow` and `av`). No GPU, no cloud keys, no paid services, and no build step required.

```bash
# 1. Enter the project directory
cd tsx-assist

# 2. Install lightweight dependencies (skip if pillow and av are already installed)
pip install -r requirements.txt

# 3. Generate the two clearly-labeled test clips (if not already present)
python3 -m engine.sample_generator

# 4. Run the vision detector end-to-end on a named clip
python3 -m engine.detector samples/sample_hampton_gloucester_simulated.mp4
python3 -m engine.detector samples/synthetic_highway_test.mp4

# (Optional) Run on your own recorded commute clip:
# python3 -m engine.detector clips/your_commute.mp4 --source-label REAL_COMMUTE

# 5. Start the local-first dashboard (binds strictly to 127.0.0.1:5180)
python3 server.py
```

Then open **http://127.0.0.1:5180/** in your browser (override the port with `TSX_ASSIST_PORT=5181 python3 server.py`).

### Run the Automated Test Suite (Including Safety-Boundary Audit)

```bash
cd tsx-assist
python3 -m unittest discover -s tests -v
```

---

## 5. Outputs Produced Per Clip (`tsx-assist/outputs/`)

Running `python3 -m engine.detector <clip.mp4>` writes five local artifacts:
- `<stem>_frames.jsonl` — frame-by-frame timestamped lane state, offset, confidence, lead-car distance, closing rate, TTC, brake-light cue, and active warnings.
- `<stem>_summary.json` — full trip KPIs, thresholds, warning episodes, and false-alarm summary.
- `<stem>_false_alarms.jsonl` — auto-flagged false-alarm candidates + persisted human review classifications.
- `<stem>_trip_log.csv` — flat spreadsheet export of every analyzed frame.
- `<stem>_annotated.mp4` — H.264 playback video with real-time lane lines, ego corridor, lead-car box, distance tag, and warning banner.

---

## 6. Honest Limits & Next Steps

- **Monocular distance approximation:** Single-camera pinhole width estimation assumes a nominal passenger vehicle width (`1.82 m`); wide commercial trucks appear slightly closer and narrow motorcycles slightly farther than true ground-truth range.
- **Harsh glare & heavy shadows:** Direct low-angle sun glare or sharp bridge-truss shadows can briefly degrade lane contrast or trigger short transient candidates — which is why TSX Assist explicitly pauses lane warnings under low confidence and provides a first-class **False-Alarm Review Log** to measure and tune real-world precision.
- **No night/rain real-footage validation yet:** Threshold calibration on Daniel's real mounted-phone Hampton–Gloucester commute footage is the immediate next milestone once recorded safely.
- **Sponsor perks note:** Built 100% local-first with zero required paid services or credit cards; no sponsor perk gates running or judging this build.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full system diagram and [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) for the `<= 3 min` demo script draft.
