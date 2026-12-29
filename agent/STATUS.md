Task: Wayfarer Tongue — Week 1 Go/No-Go Probe (`wayfarer-tongue/`, first build in Aergia Companion / Aergia Studio)
State: READY_FOR_PHYSICAL_BLAYZER_TEST (Cloud iOS build GREEN, 3/3 MockDeviceKit XCTests passed, unsigned Free-Sideload IPA uploaded; Meta IDV, Developer Mode, Meta AI v304, and RB Meta 03JY pairing ALL CLEARED by Daniel)
Updated: 2026-12-29 18:36 ET (23:36 UTC)
Green CI Run: [`52629489616`](https://github.com/z143dk/Aergia_Studio/actions/runs/52629489616) (`xcode-27`, completed in 14m04s, 0 failures)
Downloadable IPA Artifact: **`WayfarerTongueProbe-FreeSideload-IPA`** — Artifact ID [`18193758298`](https://github.com/z143dk/Aergia_Studio/actions/runs/52629489616/artifacts/18193758298) (`4,530,958` bytes, SHA256 `54a08705f7595afad9bafc554bd4b64b5605d17abe1bfc7d741c08457ce4fcea`, expires `2027-03-29`)
Spend Incurred: $0.00 (Apple Developer Program $99/yr NOT enrolled, NOT paid; zero paid APIs; public repo free CI)

---

## 1. Week 1 Go/No-Go Status (Direct Answers)

1. **Does the Meta Wearables DAT session connect on Daniel's Blayzer Optics (Gen 2) (`RB Meta 03JY`)?**
   - **Simulated Blayzer (`.rayBanMetaOptics` via `MockDeviceKit` in CI):** **YES — VERIFIED GREEN** (`testMockBlayzerOpticsSessionConnectsAndNegotiatesAudioAndSpeech` passed in `0.688s` total suite runtime on `xcode-27` iOS Simulator: `Wearables.configure()` succeeded -> paired `.rayBanMetaOptics` -> `DeviceSession` reached `.started` -> `MWDATCamera` 16 kHz PCM stream negotiated -> `MWDATSpeech` received simulated Spanish `"Hola, ¿dónde está la estación de tren?"`).
   - **Physical hardware (`RB Meta 03JY` + iPhone 14 Pro Max):** **READY TO RUN NOW.** All account/device gates are cleared (Meta IDV Verified/Completed, personal Meta account connected for Developer Mode, Meta AI iOS `v304` >= `v302`, Developer Mode ON, `RB Meta 03JY` connected) and the unsigned `.ipa` artifact is live for $0 sideloading.

2. **Does microphone audio stream from the Blayzer to the iPhone app?**
   - **Physical hardware:** **READY TO RUN NOW** using the uploaded `WayfarerTongueProbe-FreeSideload.ipa`.
   - All **three** microphone/speech paths are compiled, embedded (`MWDATCore`, `MWDATCamera`, `MWDATSpeech`, `MWDATMockDevice`), and instrumented side-by-side:
     - **Path A — Bluetooth HFP (`AVAudioSession` `.allowBluetoothHFP` + `AVAudioEngine`):** Zero paid entitlements; strict `.bluetoothHFP` input port check (never silently falls back to iPhone mic). *Meta hardware caveat:* HFP uses **wearer beamforming** that attenuates other speakers (great for Phrase-Back, test live for conversation partners).
     - **Path B — DAT Camera In-Stream 16 kHz PCM (`MWDATCamera` `StreamConfiguration.audioCodec` + `audioFramePublisher`, experimental):** **Un-beamformed** ambient audio (captures conversation partners naturally), preserves A2DP TTS playback, and enforces the white capture LED ON. Uses Bluetooth Classic (`com.meta.ar.wearable`) so it needs **zero paid Apple entitlements** and keeps the iPhone on its own Wi-Fi/cellular internet.
     - **Path C — `MWDATSpeech` (`session.addSpeech()`, experimental):** On-device ASR probe (`Permission.microphone`).

3. **Measured Latency**
   - **Physical hardware latency:** Pending Daniel's 3-minute on-device run on iPhone 14 Pro Max + `RB Meta 03JY`. Tap **Copy Markdown Report** inside the app to capture exact `registrationDurationMs`, `sessionStartMs`, HFP `routeSettleMs`/`firstBufferMs`/`mean`/`p95`, DAT PCM `streamStartMs`/`firstAudioFrameMs`/`mean`/`p95`, and `MWDATSpeech` `firstResultMs`.

4. **Blockers & Resolution Log**

   | Gate / Blocker | Previous State | Current State | Exact Details |
   |---|---|---|---|
   | **Meta Individual IDV & Test Account** | Blocked | **CLEARED** | Daniel completed Meta individual IDV (Verified, Completed) and connected his personal Meta account for Developer Mode. |
   | **Meta AI App, Developer Mode & Pairing** | Pending | **CLEARED** | Meta AI iOS `v304` (>= `v302`), Developer Mode ON, glasses `RB Meta 03JY` connected. *(Confirm glasses firmware >= `v130` under Meta AI > Devices > Settings > General > About > Version if any update prompt appears.)* |
   | **iOS Code Signing (`$99/yr` Apple Program)** | Bypassed ($0) | **BYPASSED FOR WEEK 1 ($0)** | **NOT enrolled, NOT paid.** Unsigned `WayfarerTongueProbe-FreeSideload.ipa` built with zero paid entitlements (no `HotspotConfiguration`/`wifi-info`/`wifi-aware`) and audited clean; ready to sign on Windows via **Sideloadly / AltStore / SideStore** with free Apple ID (7-day Personal Team cert). |
   | **Cloud macOS Build (`52596643096` exit 65)** | Failed (exit 65) | **FIXED & GREEN (`52629489616`)** | Diagnosed and resolved three concrete issues across CI iterations (see Section 2 below). |

---

## 2. CI Diagnosis & Fixes Applied (Exit Code 65 -> Green Run `52629489616`)

1. **Swift 6 strict-concurrency & throwing API errors (Run `52596643096`):**
   - `HFPGlassesAudioProbe.swift`: Replaced `lock.lock()`/`lock.unlock()` inside `async func start(...)` with Swift 6 async-safe `lock.withLock { ... }`.
   - `DATProbeViewModel.swift`: Added `try?` to throwing `deviceSession?.removeSpeech()` and removed redundant `RegistrationError` cast warning.
   - `DATProbeMockTests.swift`: Aligned Markdown assertion to `**DAT Session Connects:** YES`.
2. **`Info.plist` Developer Mode defaults & safe `Wearables.configure()` guard (Run `52621637650`):**
   - Replaced unexpanded `$(META_APP_ID)`/`$(CLIENT_TOKEN)` with literal `"0"` (matching Meta DAT 1.2.0 `BirdSpotter-Info.plist`), added `NSCameraUsageDescription`, set `embed: false` on test-target SPM dependencies, and guarded `Wearables.shared` in `WayfarerTongueProbeApp.swift` so any configuration failure logs via `NSLog` and renders a clean on-screen error instead of crashing.
3. **iOS 27 Simulator Keychain `-34018` (`WearablesError(rawValue: 0)`) (Run `52624977411`):**
   - Passing `CODE_SIGNING_ALLOWED=NO` to `xcodebuild test` stripped the Simulator's ad-hoc signature, blocking Simulator Keychain access inside `Wearables.configure()`.
   - Switched only the Simulator `xcodebuild test` step in [`.github/workflows/wayfarer-tongue-ios-build.yml`](../.github/workflows/wayfarer-tongue-ios-build.yml) to ad-hoc signing (`CODE_SIGN_IDENTITY="-"`, `$0`, no Apple Developer Team), keeping the device `.ipa` build unsigned for Sideloadly.
4. **Green Verification (Run [`52629489616`](https://github.com/z143dk/Aergia_Studio/actions/runs/52629489616)):**
   - **Unit Tests (`WayfarerTongueProbeTests`):** **3 / 3 passed, 0 failures** in `0.688s` (`testLatencyAccumulatorComputesMeanAndP95`, `testRAMReplayBufferEnforcesDurationCapAndWipesToZero`, `testMockBlayzerOpticsSessionConnectsAndNegotiatesAudioAndSpeech`).
   - **Device Build (`iphoneos arm64`):** Built `WayfarerTongueProbe.app` cleanly, packaged `WayfarerTongueProbe-FreeSideload.ipa` (`4.4M`), verified embedded `MWDATCore.framework`, `MWDATCamera.framework`, `MWDATSpeech.framework`, `MWDATMockDevice.framework`, verified `Info.plist` keys (`AppLinkURLScheme => "wayfarertongue://"`, `MetaAppID => "0"`, `OptOut => true`, `bluetooth-central`, `external-accessory`, `com.meta.ar.wearable`, `NSMicrophoneUsageDescription`), zero paid entitlements, and uploaded Artifact `18193758298`.

---

## 3. Next Step Owned by Daniel (Final Week 1 Go/No-Go Hardware Check)

1. Download **`WayfarerTongueProbe-FreeSideload-IPA`** from run [`52629489616`](https://github.com/z143dk/Aergia_Studio/actions/runs/52629489616) (Artifact ID `18193758298`) and unzip `WayfarerTongueProbe-FreeSideload.ipa`.
2. Sideload onto iPhone 14 Pro Max from Windows using **Sideloadly** (or AltStore/SideStore) + free Apple ID (\$0; trust profile under *Settings > General > VPN & Device Management*; ensure *Settings > Privacy & Security > Developer Mode* is ON).
3. Put on `RB Meta 03JY`, open **Wayfarer Probe**, run steps **1 (Register via Meta AI) -> 2 (Start Session) -> 3 (HFP Mic, then DAT PCM, then optional Speech)**, and tap **4. Copy Markdown Report** to paste the real hardware telemetry back for the final Week 1 Go/No-Go sign-off.

---

## 4. Guardrails Check
- **Spend:** \$0.00. Apple Developer Program (\$99/yr) NOT enrolled, NOT paid.
- **Submissions / Grants / Outreach:** None.
- **API Cost Caps & Privacy Design:** Documented in [`wayfarer-tongue/docs/PRIVACY_DESIGN.md`](../wayfarer-tongue/docs/PRIVACY_DESIGN.md); zero live cloud translation APIs active in Week 1.
- **Protected Priorities:** ODU/March registration, SPECS + Twilio Jan 25, Kevin's hub Dec 31 — untouched / nothing displaced.
