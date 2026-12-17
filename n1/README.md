# N1 — Track your rebuild

**Brand:** I am Daniel / Aergia Studio  
**Origin:** Built from Daniel's real-world rebuild at 54 — moving from **362.3 lb to 283.2 lb** (`-79.1 lb`) through steady daily self-tracking and transparent physician reviews.

---

## Problem

People rebuilding their health in midlife (50+) face three practical barriers with existing trackers:
1. **Fragmented logs:** Weight sits in one app, sleep in another, daily habits on paper, symptoms in notes, and labs buried in a patient portal — making it hard to see how sleep, routine adherence, symptoms, and labs actually relate.
2. **Cluttered, hard-to-read interfaces:** Most wellness apps are built around tiny text, aggressive upsells, social feeds, or noisy notifications rather than calm daily clarity.
3. **Unproductive 15-minute doctor visits:** Without a structured 30-day summary, patients end up trying to recall weeks of weight changes, symptoms, and habits from memory.

## Solution

**N1** is a calm, mobile-first, local-first personal health self-experiment tracker designed for 50+ readability and one-tap daily use:

- **Landing (`N1 — Track your rebuild.`):** Daniel's `362.3 lb -> 283.2 lb` rebuild story, safety promise, and live snapshot KPIs.
- **Daily Check-In:** Weight, sleep duration & quality (1–10), energy (1–10), pain (1–10), mood (1–10), notes, and automatic consecutive-day streak counter — saved locally.
- **Routine Builder:** User-entered **Morning / Afternoon / Night** clusters (item name, personal amount/dose label, time) with large-target daily check-offs and real-time adherence progress.
- **Symptom Log:** Symptom name, severity (1–10), start/end dates (or ongoing), and notes.
- **Labs:** Manual entry (marker name, value, unit, date) with an interactive per-marker longitudinal trend chart.
- **Charts:** Responsive, offline SVG charts for **Weight Trend** (`30d / 90d / Full Arc`), **Sleep vs. Energy**, and **14-Day Routine Adherence %**.
- **Doctor Export:** Clean **1-page print / PDF summary** of the last 30 days (vitals, compact weight trend, active routine + adherence %, recent manual labs, symptoms, and notes), plus explicit user-triggered JSON backup export.
- **Demo Mode:** Seeded, sanitized `362.3 lb -> 283.2 lb` journey arc for instant exploration, with 1-tap switching to a blank **My Local Log**.

## Safety Design

N1 is engineered around strict non-negotiable boundaries:

- **Education & self-tracking only:** Zero medical advice, zero diagnoses, zero dosing recommendations, zero reference-range interpretations, zero sourcing links, and zero compound sales.
- **Strictly user-entered routines & labs:** Routine Builder never prescribes compounds or doses — every label and amount is entered by the user for personal tracking.
- **Persistent disclaimer on every screen (and print export):** Clearly reminds users that N1 is for personal tracking and education only and to consult their physician before making health changes.
- **Local-first privacy:** All data stays strictly in the user's browser (`localStorage`). Zero external CDNs, zero third-party analytics, zero cloud sync. Data leaves the device **only** when the user explicitly triggers **Print / Save as PDF** or **Export JSON Backup**.
- **Calm, 50+ accessible UI:** `17px+` readable typography, WCAG-compliant contrast, large `>=48px` tap targets, and keyboard/screen-reader friendly controls.

## Run Locally

Zero external packages or build steps required (uses Python 3 standard library):

```bash
cd n1
python server.py
```

Then open **http://localhost:5173/** in your browser (or override the port with `N1_PORT=5174 python server.py`).

## Roadmap

- **v1 (Current):** Local-first SPA with Landing, Daily Check-In + Streak, Routine Builder, Symptom Log, Manual Labs + Trend Chart, Progress Charts, 1-Page Doctor Export (Print/PDF + JSON), and Demo Mode.
- **v1.1:** JSON backup import (restore from a previously exported `.json` file) + CSV export option for spreadsheets.
- **v1.2:** Self-experiment tagging (compare two 30-day blocks, e.g., before/after a sleep-schedule or walking habit change, strictly observational).
- **v1.3:** Offline PWA manifest + service worker for home-screen install on iOS/Android while keeping data 100% on-device.
- **v2.0:** Optional end-to-end encrypted device-to-device sync (explicit opt-in, zero server-readable plaintext).
