# Wayfarer Tongue — Privacy Design & API Cost-Cap Policy

**Product:** Wayfarer Tongue (first build in Aergia Companion / Aergia Studio)  
**Hardware:** Ray-Ban Meta Blayzer Optics (Gen 2) + iPhone 14 Pro Max  
**Status:** Draft on paper (v0.1 — Week 1 Go/No-Go baseline)

---

## 1. Core Privacy Commitments

1. **Capture LED Always On (Hardware-Enforced Transparency)**
   - Whenever camera streaming or DAT in-stream PCM audio capture is active on the Blayzer Optics Gen 2, Meta's white front-facing capture LED illuminates automatically at the hardware/firmware level.
   - Wayfarer Tongue **never** attempts to suppress, mask, pulse-hide, or bypass the capture LED.
   - In Bluetooth HFP-only mode (wearer-beamformed audio where the camera LED is not engaged), the companion phone screen displays a persistent **"LISTENING"** indicator and spoken translation remains quiet by default unless explicitly activated by the wearer.

2. **Bystander Audio Retention & Deletion (Quiet-by-Default Ephemeral Buffer)**
   - **Zero raw audio written to disk by default:** Incoming PCM frames from HFP or DAT in-stream audio are held strictly in a fixed-size, RAM-only circular buffer (`EphemeralPCMReplayBuffer`, capped at **15 seconds** at 16 kHz mono).
   - **Automatic overwrite & instant wipe:** Audio older than the 15-second window is continuously overwritten in RAM. Stopping a session, folding the hinges, or backgrounding the app immediately calls `wipe()` to zero every float sample in memory.
   - **No cloud raw-audio storage:** When live cloud STT/translation APIs are added in Week 2+, only active utterance chunks are streamed over TLS to zero-data-retention (ZDR) endpoints; no raw audio recordings are uploaded to persistent cloud buckets.
   - **Explicit opt-in text transcript export only:** Timestamped text transcripts (`[HH:MM:SS] [ES->EN] ...`) are stored locally on the phone only while a session is open and exported only when the wearer explicitly taps Export.

3. **Zero Face Recognition & Zero Surveillance**
   - Sign Mode (OCR / menu & sign translation) processes **only user-triggered still frames** (or bounded sign-read bursts) for text extraction.
   - **Hard prohibition:** No face detection, no face embeddings, no identity matching, no people-tracking, no covert background recording, and no third-party telemetry (`MWDAT > Analytics > OptOut = true` in `Info.plist`).

---

## 2. API Cost-Cap Guardrails (Mandatory Before Any Live Week 2+ Test)

- **Week 1 Go/No-Go Spend:** **\$0.00** (zero cloud translation APIs wired; zero Apple Developer Program enrollment; free GitHub Actions public-repo macOS runner; free Apple ID sideloading).
- **Before any live translation API key is configured (Week 2+):**
  1. Provider-side hard monthly spend cap set in the provider billing console (default target: **\$5.00/month** during prototyping).
  2. Client-side per-session hard circuit breaker:
     - Max session duration timer (default 15 minutes continuous active audio).
     - Max estimated hourly API burn rate alarm + auto-stop (e.g., hard stop if projected spend exceeds **\$0.50/hr**).
     - Explicit on-screen cost counter (`$0.000` live estimate) and total token/audio-second ledger logged for the Done-Criteria metric (`API cost per hour`).
  3. **No spend without Daniel's explicit approval:** Apple Developer Program (\$99/yr for TestFlight and paid `HotspotConfiguration` Wi-Fi streaming) remains **flagged, NOT approved, and NOT enrolled**.
