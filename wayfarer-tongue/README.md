# Wayfarer Tongue — Week 1 Go/No-Go Probe (iOS, Cloud-Built, No Mac)

First build in **Aergia Companion** (Aergia Studio).

- **Full-build goal:** Live translation on Daniel's **Ray-Ban Meta Blayzer Optics (Gen 2)** + **iPhone 14 Pro Max** — Speech Mode (Spanish, Vietnamese, Mandarin first), Sign Mode, Phrase-Back, quiet by default with ephemeral replay buffer, and timestamped transcript export.
- **Week 1 scope ONLY:** Prove a **Meta Wearables Device Access Toolkit (DAT 1.2.0)** session connects and **glasses microphone audio streams** to the iPhone app, with measured latency and an honest blocker audit — **cloud-built, no Mac, \$0 spend**.

---

## Architecture & Critical Findings (Week 1)

1. **Zero-Mac, \$0 Cloud Build:** `.github/workflows/wayfarer-tongue-ios-build.yml` runs on GitHub Actions `macos-26` (Apple Silicon, Xcode 26.4+, free on this public repo), generates the Xcode project via `XcodeGen`, executes `MockDeviceKit` unit tests simulating `.rayBanMetaOptics` (Blayzer Optics), and publishes an unsigned **`WayfarerTongueProbe-FreeSideload.ipa`** artifact.
2. **Zero Paid Apple Entitlements (\$99/yr NOT Enrolled):**
   - Meta's Wi-Fi camera transport (`HotspotConfiguration` + `wifi-info`) requires a **paid** Apple Developer account (and takes the iPhone off home Wi-Fi onto the glasses' softAP).
   - For Week 1 Go/No-Go, this build omits `HotspotConfiguration` and enables **Bluetooth LE + Bluetooth Classic (`com.meta.ar.wearable` + `external-accessory`) + Bluetooth HFP (`AVAudioSession` `.allowBluetoothHFP`)**, which works on a **Free Apple Personal Team (\$0)** via **Sideloadly / AltStore / SideStore** on Windows (7-day personal cert).
3. **Three Microphone Paths Instrumented Side-by-Side (Crucial for Translation!):**
   - **Path A — Bluetooth HFP Mic (`AVAudioSession` `.allowBluetoothHFP`):** Works without starting camera video, zero paid entitlements. **Important Meta caveat:** HFP uses **wearer beamforming** that attenuates ambient / conversation-partner voices (great for Daniel's Phrase-Back, risky for listening to a Spanish/Vietnamese/Mandarin speaker across the table).
   - **Path B — DAT Camera In-Stream 16 kHz PCM (`MWDATCamera` `StreamConfiguration.audioCodec` + `audioFramePublisher`):** Experimental 1.0+/1.2.0 path. Audio is **NOT beamformed** down to the wearer's voice, capturing conversation partners naturally while preserving A2DP TTS playback and keeping the white capture LED ON. Tested over Bluetooth Classic on Free Apple ID.
   - **Path C — `MWDATSpeech` (`session.addSpeech()`):** Experimental on-device speech recognition capability in DAT 1.0+/1.2.0, tested as an optional third probe.

---

## Daniel's 5-Step Hardware Verification Runbook (No Mac, \$0 Spend)

### Step 1 — Meta Wearables Developer Verification (Mandatory Since Dec 9, 2026)
> **Blocker to clear first:** Starting **December 9, 2026**, Meta requires developer account verification before Developer Mode can be enabled in the Meta AI app.
1. Sign in to the [Meta Wearables Developer Center](https://wearables.developer.meta.com/) and accept the Acceptable Use Policy.
2. Create an organization and complete **Identity Verification (IDV)** (individual developer: government photo ID + live selfie; free).
3. Go to **Team > Members > Connect** on your row, enter the email of the personal Meta account signed into your Meta AI iOS app, and accept the link to designate it as your test account.

### Step 2 — Check Versions & Enable Developer Mode in Meta AI (iPhone 14 Pro Max)
For DAT **1.2.0**, Meta's version matrix requires:
- **Meta AI iOS app:** `v302` or higher
- **Blayzer Optics (Gen 2) firmware:** `v130` or higher (check under *Meta AI > Devices > Settings > General > About > Version*)
- Enable Developer Mode: *Meta AI > Settings > App Info > tap App Version 5× > toggle Developer Mode ON*.

### Step 3 — Sideload the Cloud-Built `.ipa` from Windows (\$0, Free Apple ID)
1. Download **`WayfarerTongueProbe-FreeSideload.ipa`** from the latest green **Wayfarer Tongue iOS Cloud Build** run in GitHub Actions.
2. On Windows, open **[Sideloadly](https://sideloadly.io/)** (or AltStore/SideStore), plug in the iPhone 14 Pro Max via USB, drag in `WayfarerTongueProbe-FreeSideload.ipa`, enter your free Apple ID (2FA code stays on your device), and click **Start**.
3. On iPhone 14 Pro Max:
   - Trust your developer profile: *Settings > General > VPN & Device Management > Trust*.
   - Enable iOS Developer Mode (if not already on): *Settings > Privacy & Security > Developer Mode*.

### Step 4 — Run the 3-Minute Go/No-Go Probe on Blayzer Optics Gen 2
1. Wear the Blayzer Optics Gen 2 (unfolded, paired to Meta AI, Bluetooth ON).
2. Open **Wayfarer Probe** on iPhone 14 Pro Max:
   - Tap **1. Register via Meta AI** -> approve handoff -> confirm callback returns to `wayfarertongue://` and state becomes `registered`.
   - Tap **2. Start Session** -> confirm `DeviceSession` reaches `started` and note **Session connect latency (ms)**.
   - Tap **3. Start HFP Mic** -> speak for 5s and have a partner speak 4–6 ft away -> note **Port**, **Sample Rate**, **Settle ms**, **Mean/P95 interval**, **RMS dBFS**, and whether partner speech is attenuated. Stop HFP.
   - Tap **3. Start DAT PCM** -> approve `.camera` & `.microphone` in Meta AI -> confirm white capture LED turns on and **PCM frames** increment -> note **Stream start ms**, **First PCM ms**, **Mean/P95 interval**. Stop DAT PCM.
   - *(Optional)* Tap **3. Start Speech** to test `MWDATSpeech` on Blayzer.

### Step 5 — Export Results
Tap **4. Copy Markdown Report** and paste the telemetry block back into this chat (or directly into `agent/STATUS.md`) to lock the Week 1 Go/No-Go decision.

---

## Privacy & Guardrails
See [`docs/PRIVACY_DESIGN.md`](docs/PRIVACY_DESIGN.md) for the privacy architecture (LED always on, 15s RAM-only replay buffer, zero face recognition, zero surveillance) and API cost-cap policy.
