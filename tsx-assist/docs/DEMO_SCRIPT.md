# TSX Assist — Demo Video Script (<= 3 Minutes)

> **STATUS: DRAFT FOR DANIEL'S APPROVAL BEFORE RECORDING**  
> Target runtime: **2:45** (hard ceiling: **3:00**)  
> Safety reminder for recording: Record screen demo at desk; if inserting real Hampton–Gloucester commute clips, phone is mounted and recording started **before** putting the car in Drive (never handled while moving).

---

## 0:00–0:30 — The Problem & Hard Safety Boundary (30s)

**On Screen:** Quick photo/title card of an older Acura TSX / commuter highway + the TSX Assist Dashboard top bar showing **`WARNINGS ONLY — NO VEHICLE CONTROL`**.

**Spoken Script:**
> "Older reliable cars — like my Acura TSX — still run great, but they never got modern driver-assistance warnings like lane-departure or close-following alerts. You shouldn't have to buy a \$30,000 car just to get basic safety warnings.
>
> So for ForgeHacks, I built **TSX Assist**: a local-first, offline vision assistant that runs on windshield-mounted phone footage. One hard rule right up front: **TSX Assist is warnings only.** It never steers, never brakes, never touches throttle, and there is zero vehicle-control code anywhere in this repo."

---

## 0:30–0:55 — Pre-Drive Fatigue Check-In (N1 Pattern) (25s)

**On Screen:** Click the **Fatigue Check-In** tab (`http://127.0.0.1:5180/`). Show the prominent *Personal Self-Reflection Only — No Medical Advice* banner, enter `5.5h` sleep / `5/10` alertness to watch the transparent summary shift to **Take Extra Care**, then show the saved local check-in history + 14-day Sleep vs. Alertness SVG chart.

**Spoken Script:**
> "Safety starts while you're still parked. Before putting the car in Drive, the **Pre-Drive Fatigue Check-In** — built on my local-first N1 pattern — lets you log sleep, alertness, and your own pre-drive checklist right in the browser with zero cloud sync and **zero medical advice**. If you log a rough night, it reflects that back plainly so you can decide to pause before rolling out."

---

## 0:55–1:45 — Live Detector Run & Warnings Firing (50s)

**On Screen:** Terminal window running:
```bash
cd tsx-assist
python3 -m engine.detector samples/sample_hampton_gloucester_simulated.mp4
```
Show the live CLI output printing real frame count, FPS, lane states, minimum lead-car distance, and timestamped warning episodes (`LANE_DEPARTURE_RIGHT`, `LEAD_BRAKE_LIGHTS_CUE`, `FORWARD_COLLISION_WARNING`, `LOW_VISIBILITY_LANE_LOST`, plus `[AUTO-FALSE-ALARM-CANDIDATE]`). Then switch to the **Live Detector** tab and play the annotated clip (or click the SVG timeline to jump straight to `05.0s` right lane departure and `11.0s` braking lead car).

**Spoken Script:**
> "Here is the detector running locally from the command line — no GPU, no cloud upload, just Pillow and PyAV processing pixels at ~18 frames per second.
>
> *[Note honestly on footage: if recording with real commute clip, say 'Here it's running on my mounted-phone Hampton–Gloucester commute clip.' If recording with the included sample clip, say 'Because we kept this build reproducible offline, here it's running on our clearly-labeled simulated Hampton–Gloucester sample clip, and you can drop any real dashcam MP4 straight into the clips folder.']*
>
> Watch the dashboard — every single number here comes straight from the detector's real frame-by-frame JSONL log, zero mock values. At five seconds, we drift right and **`LANE_DEPARTURE_RIGHT`** fires with the live lateral offset gauge moving to +0.65. At ten seconds, the lead car hits its brakes — TSX Assist detects the red brake-light cue, tracks the gap dropping to 11 meters, and fires **`FORWARD_COLLISION_WARNING`**."

---

## 1:45–2:20 — False-Alarm Review Log & Trip Export (35s)

**On Screen:** Click **Warnings & False Alarms** tab. Point out an auto-flagged transient/glare candidate (e.g., `evt_003` bridge shadow or `evt_009` glare), select `False Alarm` + `Road / bridge shadow`, click **Save** (show counter increment), then jump back to **Live Detector** and click **Export Trip CSV** / **Export False-Alarm Log (JSONL)**.

**Spoken Script:**
> "Real driving has bridge shadows and sun glare, so honest driver-assist tools have to measure false alarms instead of hiding them. TSX Assist automatically flags short transient spikes and glare frames into a persistent **False-Alarm Log**. I can jump right to that timestamp in the video, tag whether it was a confirmed warning or a bridge-shadow false alarm, and export the complete trip telemetry and false-alarm log as JSON or CSV."

---

## 2:20–2:45 — Honest Limits, Dec 17 Disclosure & Close (25s)

**On Screen:** Click **Safety & Baseline** tab (showing the Dec 17 disclosure + active thresholds) and show `python3 -m unittest discover -s tests -v` passing (including `test_safety_boundary.py`).

**Spoken Script:**
> "Full transparency for the judges: a Dec 17 local scaffold existed before launch — just a mockup, architecture sketch, offline lane starter, and synthetic test. Everything you just saw — the full lane and lead-car distance engine, brake-light cues, false-alarm workflow, real-telemetry dashboard, trip exports, N1 fatigue check-in, and automated safety-boundary tests — was built during the Dec 20–27 window.
>
> Monocular distance has real physical limits — wide trucks, harsh glare, and night rain still need real-road tuning on my upcoming Hampton–Gloucester commute recordings. TSX Assist is honest, offline, warnings-only, and ready to run from a clean checkout. Thanks for watching."

---

## Pre-Recording Checklist for Daniel
- [ ] Approve script wording (update the 1:05 footage sentence if real Hampton–Gloucester clip is recorded before filming).
- [ ] Run `python3 -m unittest discover -s tests -v` in terminal so test output is clean.
- [ ] Start `python3 server.py` and confirm `http://127.0.0.1:5180/` loads with zero console errors.
- [ ] Keep screen recording at `1280×720` or `1920×1080` so HUD gauges and badges stay crisp.
- [ ] Verify total recorded length is `<= 3:00` before final submission tap.
