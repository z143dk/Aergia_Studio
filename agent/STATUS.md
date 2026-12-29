Task: Wayfarer Tongue — Week 1 Go/No-Go Probe (`wayfarer-tongue/`, first build in Aergia Companion / Aergia Studio)
State: BLOCKED_ON_HARDWARE_AND_CI_RUNNER (iOS DAT 1.2.0 probe app + free macOS cloud build built and pushed; physical Blayzer Optics Gen 2 test and GitHub Actions macOS ARM64 runner acquisition pending)
Updated: 2026-12-29 14:32 ET (19:32 UTC)
Probe Build Commits: `9360b2c` (iOS probe + privacy doc + workflow), `044ab17` (switch CI pool to `xcode-27`)
Spend Incurred: $0.00 (Apple Developer Program $99/yr NOT enrolled, NOT paid; zero paid APIs; public repo free CI)

---

## 1. Week 1 Go/No-Go Report (Direct Answers)

1. **Does the Meta Wearables DAT session connect on Daniel's Blayzer Optics (Gen 2)?**
   - **NOT YET PROVEN ON PHYSICAL HARDWARE.** This cloud Linux environment has no physical iPhone 14 Pro Max or Blayzer Optics Gen 2 attached, and physical testing is gated by Meta's Dec 9, 2026 IDV verification requirement + sideloading onto Daniel's phone.
   - **SDK / Hardware Compatibility Confirmed (Meta DAT `1.2.0`):** Ray-Ban Meta Blayzer Optics (Gen 2) is officially supported (`Ray-Ban Meta Optics`, `GlassesModel.rayBanMetaOptics` in `MWDATMockDevice`), requiring **Meta AI iOS app >= v302** and **glasses firmware >= v130**.
   - Built the complete minimal Swift 6 / iOS 17.2+ Week 1 probe app ([`wayfarer-tongue/ios/`](../wayfarer-tongue/ios/)) wired to `meta-wearables-dat-ios` `v1.2.0` (`Wearables.configure()`, `startRegistration()`, `handleUrl(_:)`, `AutoDeviceSelector`, `DeviceSession`, `DeviceState`, and `MockDeviceKit` unit tests).

2. **Does microphone audio stream from the Blayzer to the iPhone app?**
   - **NOT YET PROVEN ON PHYSICAL HARDWARE.**
   - **Critical Architectural Finding from Meta's Official DAT Audio Docs (updated Oct 12, 2026):** Meta glasses expose **three** distinct microphone/speech paths with very different translation behavior; all three are implemented and instrumented side-by-side in `WayfarerTongueProbe` so Daniel's single 3-minute test settles which path to use for Speech Mode vs. Phrase-Back:
     - **Path A — Bluetooth HFP (`AVAudioSession` `.allowBluetoothHFP` + `AVAudioEngine` tap, [`HFPGlassesAudioProbe.swift`](../wayfarer-tongue/ios/WayfarerTongueProbe/Audio/HFPGlassesAudioProbe.swift)):**
       - Works with **$0 Free Apple Personal Team** (no paid entitlements, no camera stream required). Enforces strict `.bluetoothHFP` input port verification (never silently falls back to iPhone mic).
       - **MAJOR CAVEAT for Live Translation:** Meta documents that in HFP mode the glasses apply **wearer beamforming**, which *significantly reduces the volume of ambient sounds and other speakers* (expected hardware behavior, not a bug). HFP also forces mono 8/16 kHz voice quality on speaker output (disabling A2DP stereo). **Implication:** HFP is ideal for Daniel's own voice (Phrase-Back), but may severely attenuate a Spanish/Vietnamese/Mandarin conversation partner across the table — must be tested live on Blayzer.
     - **Path B — DAT Camera In-Stream 16 kHz PCM (`MWDATCamera` `StreamConfiguration.audioCodec = .pcm(sampleRate: .rate16000, numberOfChannels: 1)` + `stream.audioFramePublisher`, experimental in DAT `1.0–1.2.0`):**
       - Meta documents that in-stream audio is **NOT beamformed** down to the wearer's voice, preserving ambient/bystander speech at natural levels AND keeping **A2DP** high-fidelity speaker playback AND automatically turning the **white capture LED ON** (aligning directly with Wayfarer Tongue's privacy design).
       - Configured to run over **Bluetooth Classic** (`UISupportedExternalAccessoryProtocols = com.meta.ar.wearable`, `UIBackgroundModes` includes `external-accessory`) with **zero paid Apple entitlements** so it installs via free Apple ID sideloading and keeps the iPhone on its own Wi-Fi/cellular internet (unlike DAT's Wi-Fi softAP mode, which requires paid `HotspotConfiguration` and kicks the iPhone off home Wi-Fi).
       - Caveat: Experimental (dev/beta channels only; not yet permitted in Meta production release channels).
     - **Path C — `MWDATSpeech` (`session.addSpeech()`, experimental in DAT `1.0–1.2.0`):**
       - Optional on-device ASR probe (`Permission.microphone`) wired in [`DATProbeViewModel.swift`](../wayfarer-tongue/ios/WayfarerTongueProbe/Probe/DATProbeViewModel.swift) to test if Blayzer exposes on-device transcription and measure latency.

3. **Measured Latency**
   - **Physical hardware latency: NOT YET MEASURED** (awaiting Daniel's on-device run on iPhone 14 Pro Max + Blayzer Optics Gen 2).
   - **Instrumentation built into `WayfarerTongueProbe`** (exported in one tap via **Copy Markdown Report**):
     - `registrationDurationMs` (Meta AI handoff round-trip)
     - `sessionStartMs` (`DeviceSession.start()` -> `.started`)
     - Path A (HFP): `routeSettleMs`, `firstBufferMs`, `meanCallbackIntervalMs`, `p95CallbackIntervalMs`, negotiated Hz, buffer frame count, live RMS dBFS
     - Path B (DAT PCM): `streamStartMs`, `firstAudioFrameMs`, `meanAudioIntervalMs`, `p95AudioIntervalMs`, PCM & video frame counts, live RMS dBFS
     - Path C (`MWDATSpeech`): `speechStartMs`, `firstResultMs`, locale, transcript
   - **External community baseline (NOT Daniel's Blayzer; Meta DAT iOS Discussion #297 & Issue #376):** ~0.6 s camera stream start over Bluetooth Classic, ~111 ms median glasses-to-phone Wi-Fi frame latency, ~1.2–2.0 %/min glasses battery burn during continuous camera streaming.

4. **Blockers Audit (Verification Status, Developer Mode, Signing, Cloud Build)**

   | Blocker | Severity | Status | Exact Details & Path Through |
   |---|---|---|---|
   | **Meta Developer Verification (IDV/BV)** | **HARD BLOCKER (for physical test)** | **Action required by Daniel** | **Effective Dec 9, 2026**, Meta requires Identity Verification (**IDV**: government photo ID + live selfie, free) or Business Verification in [Wearables Developer Center](https://wearables.developer.meta.com/) AND designating Daniel's personal Meta account under *Team > Members > Connect* **before** Developer Mode can be turned on in the Meta AI app. Attestation/ID stays Daniel's. |
   | **Meta AI Developer Mode & Firmware** | **HARD BLOCKER (for physical test)** | **Action required by Daniel** | Requires **Meta AI iOS >= v302**, **Blayzer Optics Gen 2 firmware >= v130** (DAT `1.2.0` matrix), and Developer Mode toggled ON (*Meta AI > Settings > App Info > tap App Version 5x*). Known Blayzer pitfall (Meta DAT Issue #165: `RegistrationError code=1` on misconfigured `ClientToken`/`MetaAppID`) is mitigated in our `Info.plist` by matching Meta's `1.2.0` `CameraAccess` unexpanded placeholder pattern. |
   | **iOS Code Signing & `$99/yr` Apple Developer Program** | **MITIGATED FOR WEEK 1 ($0)** | **Bypassed via Free-Sideload** | **NOT enrolled, NOT paid.** Omitted paid entitlements (`HotspotConfiguration`, `wifi-info`, `wifi-aware`) and enabled Bluetooth Classic + HFP so the unsigned `.ipa` can be signed on Windows via **Sideloadly / AltStore / SideStore** with Daniel's **free Apple ID** (7-day Personal Team cert; requires iPhone Developer Mode + trusting developer profile). *Week 2+ flag:* TestFlight distribution (e.g., to Kevin's iPhone) and Wi-Fi camera transport require paid `$99/yr` Apple Developer Program (remains flagged/unapproved). Note also Meta does not yet allow App Store publishing of DAT apps. |
   | **Cloud macOS Build Runner (No Mac)** | **ACTIVE INFRA BLOCKER** | **GitHub macOS ARM64 capacity outage** | `z143dk/Aergia_Studio` is **PUBLIC**, so GitHub Actions macOS runners are **$0 free**. Run [`52593855045`](https://github.com/z143dk/Aergia_Studio/actions/runs/52593855045) (`macos-26`, commit `9360b2c`) queued **15m 02s** and was cancelled by GitHub with 0 steps executed: `"Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times."` / `"The job was not acquired by Runner of type hosted even after multiple attempts"` (active GitHub-wide incident reported Dec 29, 2026 in Community Discussion #211885). Switched workflow default to `xcode-27` (`044ab17`); run [`52596643096`](https://github.com/z143dk/Aergia_Studio/actions/runs/52596643096) is currently queued in GitHub Actions and will build + upload `WayfarerTongueProbe-FreeSideload-IPA` automatically once a runner frees up. **Zero-cost backup:** Codemagic free tier (500 M2 macOS min/month, no card; requires Daniel's OAuth sign-in). |

---

## 2. Deliverables Built & Pushed

- **Week 1 iOS DAT 1.2.0 Probe App (`wayfarer-tongue/ios/`):**
  - [`project.yml`](../wayfarer-tongue/ios/project.yml): XcodeGen spec targeting iOS 17.2+, Swift 6.0, pinning `meta-wearables-dat-ios` `1.2.0` (`MWDATCore`, `MWDATCamera`, `MWDATSpeech`, `MWDATMockDevice`), zero paid entitlements.
  - [`WayfarerTongueProbe/Info.plist`](../wayfarer-tongue/ios/WayfarerTongueProbe/Info.plist): Validated XML with `wayfarertongue://`, `MWDAT` Developer Mode config, `MWDAT > Analytics > OptOut = true`, `com.meta.ar.wearable`, `bluetooth-central`/`external-accessory`/`audio` background modes.
  - [`WayfarerTongueProbeApp.swift`](../wayfarer-tongue/ios/WayfarerTongueProbe/WayfarerTongueProbeApp.swift): Calls `Wearables.configure()` and forwards `metaWearablesAction` URL callbacks to `Wearables.shared.handleUrl(_:)`.
  - [`Audio/EphemeralPCMReplayBuffer.swift`](../wayfarer-tongue/ios/WayfarerTongueProbe/Audio/EphemeralPCMReplayBuffer.swift): 15-second RAM-only circular PCM buffer (zero disk writes, explicit memory zeroing on `wipe()`), `LatencyAccumulator`, and thread-safe `PCMStreamMetricsTracker`.
  - [`Audio/HFPGlassesAudioProbe.swift`](../wayfarer-tongue/ios/WayfarerTongueProbe/Audio/HFPGlassesAudioProbe.swift): Strict Bluetooth HFP glasses-only microphone capture with route-settle, first-buffer, mean/p95 callback interval, and live RMS dBFS telemetry.
  - [`Probe/DATProbeViewModel.swift`](../wayfarer-tongue/ios/WayfarerTongueProbe/Probe/DATProbeViewModel.swift): Full DAT registration, `DeviceSession`, Path A (HFP), Path B (DAT 16 kHz PCM), Path C (`MWDATSpeech`), `MockDeviceKit` (`.rayBanMetaOptics`) simulation, and one-tap Markdown telemetry export.
  - [`Views/ProbeDashboardView.swift`](../wayfarer-tongue/ios/WayfarerTongueProbe/Views/ProbeDashboardView.swift): iPhone 14 Pro Max test runner UI with privacy guardrails banner and live event log.
  - [`WayfarerTongueProbeTests/DATProbeMockTests.swift`](../wayfarer-tongue/ios/WayfarerTongueProbeTests/DATProbeMockTests.swift): XCTest suite covering RAM replay buffer wipe, latency stats, simulated `.rayBanMetaOptics` DAT session start, 16 kHz PCM stream negotiation, and simulated Spanish `MWDATSpeech` transcription.
- **Free Cloud iOS Build Workflow:** [`.github/workflows/wayfarer-tongue-ios-build.yml`](../.github/workflows/wayfarer-tongue-ios-build.yml) (`xcode-27` / `macos-26` selectable via `workflow_dispatch`, XcodeGen + SPM `1.2.0` + Simulator XCTests + unsigned `WayfarerTongueProbe-FreeSideload.ipa` packaging + bundle audit + 90-day artifact upload).
- **Runbook & Privacy Design on Paper:**
  - [`wayfarer-tongue/README.md`](../wayfarer-tongue/README.md): Daniel's 5-step zero-Mac, \$0 sideload + Blayzer hardware test runbook.
  - [`wayfarer-tongue/docs/PRIVACY_DESIGN.md`](../wayfarer-tongue/docs/PRIVACY_DESIGN.md): Privacy design on paper (capture LED always on, 15s RAM-only bystander audio buffer zeroed on stop, zero face recognition, zero surveillance, DAT analytics opt-out) + mandatory API cost-cap guardrails before any Week 2+ live translation test.

---

## 3. Verification Status

- **Local Linux Static Verification (PASSED):** Verified `Info.plist` XML structure and required DAT/Bluetooth Classic/privacy keys + all `Assets.xcassets` JSON manifests via Python `plistlib`/`json`; audited Swift 6 concurrency isolation and DAT `1.2.0` API signatures directly against Meta's official `meta/meta-wearables-dat-ios` `1.2.0` `CameraAccess` sample and `plugins/mwdat-ios/skills/`.
- **Cloud Xcode Build & MockDeviceKit XCTests (PENDING RUNNER):** Blocked by GitHub Actions macOS ARM64 capacity shortage on Dec 29, 2026 (`52593855045` cancelled after 15m02s queue; `52596643096` queued on `xcode-27`).
- **Physical Blayzer Optics Gen 2 Hardware Test (PENDING DANIEL):** Awaits Daniel completing Meta IDV + Developer Mode + sideloading the `.ipa` artifact onto iPhone 14 Pro Max via Sideloadly/AltStore and tapping **Copy Markdown Report**.

---

## 4. Guardrails Check & Actions Owned by Daniel

- **Guardrails honored:** \$0.00 spent; Apple Developer Program (\$99/yr) NOT enrolled/paid; zero submissions, grant applications, or outreach; zero cloud translation APIs active; nothing protected displaced (ODU/March registration, SPECS + Twilio Jan 25, Kevin's hub Dec 31).
- **Next steps owned by Daniel:**
  1. Complete **Meta Wearables Developer Center IDV** (gov photo ID + live selfie) and connect your personal Meta account under *Team > Members > Connect*.
  2. Confirm **Meta AI iOS >= v302**, **Blayzer Optics Gen 2 firmware >= v130**, and enable **Developer Mode** in Meta AI.
  3. Check GitHub Actions run [`52596643096`](https://github.com/z143dk/Aergia_Studio/actions/runs/52596643096) (or tap **Run workflow** once GitHub's macOS pool clears) to download `WayfarerTongueProbe-FreeSideload-IPA`.
  4. Sideload `WayfarerTongueProbe-FreeSideload.ipa` onto iPhone 14 Pro Max from Windows using **Sideloadly** (or AltStore/SideStore) + free Apple ID (\$0), run the 3-minute probe wearing Blayzer, and paste the copied Markdown report back so we lock the Week 1 Go/No-Go verdict with real hardware latency numbers.
