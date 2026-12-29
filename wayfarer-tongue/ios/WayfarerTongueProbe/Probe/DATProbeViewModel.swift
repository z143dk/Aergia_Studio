import AVFoundation
import Foundation
import MWDATCamera
import MWDATCore
import MWDATMockDevice
import MWDATSpeech
import Observation
import UIKit

/// Live telemetry for DAT Camera In-Stream PCM audio (experimental 1.0+/1.2.0 extension).
/// Unlike HFP, DAT in-stream audio is NOT beamformed down to the wearer's voice, so it captures
/// conversation partners naturally while keeping A2DP playback quality and capture LED active.
struct DATInStreamAudioTelemetry: Sendable {
  var streamState: String = "stopped"
  var isStreaming: Bool = false
  var streamStartMs: Double?
  var firstAudioFrameMs: Double?
  var audioFrameCount: Int = 0
  var videoFrameCount: Int = 0
  var meanAudioIntervalMs: Double?
  var p95AudioIntervalMs: Double?
  var sampleRateHz: Double = 16_000
  var channelCount: Int = 1
  var latestRmsDb: Double = -96.0
  var lastError: String?
}

/// Live telemetry for DAT On-Device Speech recognition (`MWDATSpeech`, experimental).
struct DATSpeechTelemetry: Sendable {
  var speechState: String = "idle"
  var localeIdentifier: String = "unknown"
  var speechStartMs: Double?
  var firstResultMs: Double?
  var resultCount: Int = 0
  var latestTranscript: String = ""
  var latestIsFinal: Bool = false
  var latestConfidence: Float = -1
  var lastError: String?
}

struct ProbeLogEntry: Identifiable, Sendable {
  let id = UUID()
  let timestamp: String
  let message: String
}

/// Coordinates the Week 1 Go/No-Go hardware probe on Daniel's iPhone 14 Pro Max + Blayzer Optics Gen 2:
/// 1. Meta AI registration (Developer Mode / verified IDV test account)
/// 2. DAT `DeviceSession` connection + latency measurement
/// 3. Glasses microphone streaming via:
///    - Path A: Bluetooth HFP (`AVAudioSession` `.allowBluetoothHFP`)
///    - Path B: DAT Camera In-Stream 16 kHz PCM (`StreamConfiguration.audioCodec` + `audioFramePublisher`)
///    - Path C: DAT On-Device Speech (`MWDATSpeech`)
@Observable
@MainActor
final class DATProbeViewModel {
  // MARK: - SDK & Registration State
  var sdkConfigured: Bool
  var sdkConfigError: String?
  var registrationState: RegistrationState
  var registrationDurationMs: Double?
  var lastCallbackURL: String?

  // MARK: - Device State
  var deviceIds: [DeviceIdentifier] = []
  var hasActiveDevice: Bool = false
  var activeDeviceName: String = "None"
  var deviceCompatibilityText: String = "Unknown"
  var batteryLevel: Int?
  var thermalLevelText: String = "Unknown"
  var hingeStateText: String = "Unknown"
  var donStateText: String = "Unknown"
  var isMockModeActive: Bool = false

  // MARK: - DAT Session State
  var sessionState: DeviceSessionState = .idle
  var sessionStartMs: Double?
  var lastSessionError: String?
  var requiresDATGlassesAppUpdate: Bool = false
  var requiresFirmwareUpdate: Bool = false

  // MARK: - Audio / Speech Telemetry
  var hfpTelemetry = HFPAudioTelemetry()
  var datAudioTelemetry = DATInStreamAudioTelemetry()
  var datSpeechTelemetry = DATSpeechTelemetry()

  // MARK: - Logs & Blockers
  var logs: [ProbeLogEntry] = []
  var recordedBlockers: [String] = []

  // MARK: - Private Handles
  @ObservationIgnored private let wearables: WearablesInterface
  @ObservationIgnored private let deviceSelector: AutoDeviceSelector
  @ObservationIgnored private var deviceSession: DeviceSession?
  @ObservationIgnored private var cameraCapability: MWDATCamera.Camera?
  @ObservationIgnored private var speechCapability: MWDATSpeech.Speech?
  @ObservationIgnored private let hfpProbe = HFPGlassesAudioProbe()
  @ObservationIgnored private let pcmMetrics = PCMStreamMetricsTracker()

  @ObservationIgnored private let sessionTokenBag = ListenerTokenBag()
  @ObservationIgnored private let streamTokenBag = ListenerTokenBag()
  @ObservationIgnored private let speechTokenBag = ListenerTokenBag()
  @ObservationIgnored private var deviceStateTokens: [DeviceIdentifier: AnyListenerToken] = [:]

  @ObservationIgnored private var registrationTask: Task<Void, Never>?
  @ObservationIgnored private var devicesTask: Task<Void, Never>?
  @ObservationIgnored private var activeDeviceTask: Task<Void, Never>?

  @ObservationIgnored private var registrationStartNs: UInt64 = 0
  @ObservationIgnored private var sessionStartNs: UInt64 = 0
  @ObservationIgnored private var streamStartNs: UInt64 = 0
  @ObservationIgnored private var speechStartNs: UInt64 = 0
  @ObservationIgnored private var mockGlasses: MockGlasses?

  private static let timeFormatter: DateFormatter = {
    let f = DateFormatter()
    f.dateFormat = "HH:mm:ss.SSS"
    return f
  }()

  init(wearables: WearablesInterface, sdkConfigured: Bool, sdkConfigError: String?) {
    self.wearables = wearables
    self.sdkConfigured = sdkConfigured
    self.sdkConfigError = sdkConfigError
    self.deviceSelector = AutoDeviceSelector(wearables: wearables)
    self.registrationState = wearables.registrationState
    self.deviceIds = wearables.devices

    hfpProbe.setTelemetryCallback { [weak self] snapshot in
      Task { @MainActor [weak self] in
        self?.hfpTelemetry = snapshot
      }
    }

    log("Wayfarer Tongue Week 1 Probe initialized (DAT configured=\(sdkConfigured))")
    if let sdkConfigError {
      recordBlocker("Wearables.configure() failed: \(sdkConfigError)")
    }
    startObservers()
  }

  isolated deinit {
    registrationTask?.cancel()
    devicesTask?.cancel()
    activeDeviceTask?.cancel()
    sessionTokenBag.clear()
    streamTokenBag.clear()
    speechTokenBag.clear()
    deviceStateTokens.removeAll()
    deviceSession?.stop()
  }

  // MARK: - Computed Verdict

  var datSessionConnected: Bool {
    sessionState == .started
  }

  var anyMicStreaming: Bool {
    hfpTelemetry.totalBuffersReceived > 0 || datAudioTelemetry.audioFrameCount > 0
  }

  var verdictBanner: String {
    if datSessionConnected && anyMicStreaming {
      return isMockModeActive ? "SIMULATED GO (MOCK DEVICE)" : "GO — DAT + MIC VERIFIED"
    }
    if datSessionConnected {
      return "PARTIAL — DAT CONNECTED, START MIC"
    }
    if !recordedBlockers.isEmpty {
      return "BLOCKER LOGGED — SEE DETAILS"
    }
    return "READY FOR BLAYZER TEST"
  }

  // MARK: - Observers

  private func startObservers() {
    registrationTask = Task { [weak self] in
      guard let self else { return }
      for await state in wearables.registrationStateStream() {
        self.registrationState = state
        self.log("Registration state -> \(state)")
        if state == .registered, self.registrationStartNs > 0, self.registrationDurationMs == nil {
          self.registrationDurationMs = Double(DispatchTime.now().uptimeNanoseconds - self.registrationStartNs) / 1_000_000.0
        }
      }
    }

    devicesTask = Task { [weak self] in
      guard let self else { return }
      for await devices in wearables.devicesStream() {
        self.deviceIds = devices
        self.refreshDeviceMetadata(devices)
      }
    }

    activeDeviceTask = Task { [weak self] in
      guard let self else { return }
      for await activeId in deviceSelector.activeDeviceStream() {
        self.hasActiveDevice = activeId != nil
        if let activeId, let dev = self.wearables.deviceForIdentifier(activeId) {
          self.activeDeviceName = dev.nameOrId()
          self.log("Active device selected: \(self.activeDeviceName)")
        } else {
          self.activeDeviceName = "None"
        }
      }
    }
  }

  private func refreshDeviceMetadata(_ devices: [DeviceIdentifier]) {
    let currentSet = Set(devices)
    deviceStateTokens = deviceStateTokens.filter { currentSet.contains($0.key) }

    for id in devices {
      guard let device = wearables.deviceForIdentifier(id) else { continue }
      activeDeviceName = device.nameOrId()
      let compat = device.compatibility()
      deviceCompatibilityText = String(describing: compat)
      requiresFirmwareUpdate = (compat == .deviceUpdateRequired)

      if deviceStateTokens[id] == nil {
        let token = device.addDeviceStateListener { [weak self] state in
          Task { @MainActor [weak self] in
            guard let self else { return }
            self.batteryLevel = state.batteryLevel
            self.thermalLevelText = String(describing: state.thermalLevel)
            self.hingeStateText = String(describing: state.hingeState)
            self.donStateText = String(describing: state.donState)
            self.deviceCompatibilityText = String(describing: state.compatibility)
            self.requiresFirmwareUpdate = (state.compatibility == .deviceUpdateRequired)
          }
        }
        deviceStateTokens[id] = token
      }
    }
  }

  // MARK: - Step 1: Meta AI Registration & URL Callback

  func registerWithMetaAI() async {
    registrationStartNs = DispatchTime.now().uptimeNanoseconds
    registrationDurationMs = nil
    log("Calling Wearables.shared.startRegistration()...")
    do {
      try await wearables.startRegistration()
      log("startRegistration() dispatched to Meta AI app")
    } catch let error as RegistrationError {
      let msg = "RegistrationError: \(error.description)"
      log(msg)
      recordBlocker(msg)
    } catch {
      let msg = "Registration failed: \(error.localizedDescription)"
      log(msg)
      recordBlocker(msg)
    }
  }

  func unregisterFromMetaAI() async {
    log("Calling Wearables.shared.startUnregistration()...")
    do {
      try await wearables.startUnregistration()
    } catch {
      log("Unregistration error: \(error.localizedDescription)")
    }
  }

  func handleIncomingURL(_ url: URL) async {
    lastCallbackURL = url.absoluteString
    guard
      let components = URLComponents(url: url, resolvingAgainstBaseURL: false),
      components.queryItems?.contains(where: { $0.name == "metaWearablesAction" }) == true
    else {
      log("Ignored non-DAT URL callback: \(url.scheme ?? "unknown")")
      return
    }
    log("Forwarding Meta AI callback URL to Wearables.shared.handleUrl(_:)")
    do {
      let handled = try await wearables.handleUrl(url)
      log("handleUrl(_:) returned \(handled)")
    } catch {
      let msg = "handleUrl error: \(error.localizedDescription)"
      log(msg)
      recordBlocker(msg)
    }
  }

  // MARK: - Step 2: DAT DeviceSession

  func startDATSession() {
    guard deviceSession == nil else {
      log("DeviceSession already exists (state=\(sessionState))")
      return
    }
    lastSessionError = nil
    requiresDATGlassesAppUpdate = false
    sessionStartMs = nil
    sessionStartNs = DispatchTime.now().uptimeNanoseconds

    do throws(DeviceSessionError) {
      let session = try wearables.createSession(deviceSelector: deviceSelector)
      deviceSession = session
      observeSession(session)
      sessionState = .starting
      log("Starting DAT DeviceSession...")
      try session.start()
    } catch {
      let msg = "DeviceSessionError: \(error.localizedDescription)"
      lastSessionError = msg
      sessionState = .idle
      cleanupSession()
      log(msg)
      recordBlocker(msg)
    }
  }

  func stopDATSession() {
    stopDATInStreamAudio()
    stopDATSpeech()
    guard let session = deviceSession else { return }
    log("Stopping DAT DeviceSession...")
    sessionState = .stopping
    session.stop()
  }

  private func observeSession(_ session: DeviceSession) {
    let sessionID = ObjectIdentifier(session)
    session.statePublisher.listen { [weak self] state in
      Task { @MainActor [weak self] in
        guard let self, let current = self.deviceSession, ObjectIdentifier(current) == sessionID else { return }
        self.sessionState = state
        self.log("DeviceSession state -> \(state.description)")
        if state == .started, self.sessionStartNs > 0, self.sessionStartMs == nil {
          self.sessionStartMs = Double(DispatchTime.now().uptimeNanoseconds - self.sessionStartNs) / 1_000_000.0
          if let ms = self.sessionStartMs {
            self.log(String(format: "DAT DeviceSession CONNECTED in %.1f ms", ms))
          }
        }
        if state == .stopped {
          self.cleanupSession()
        }
      }
    }.store(in: sessionTokenBag)

    session.errorPublisher.listen { [weak self] error in
      Task { @MainActor [weak self] in
        guard let self else { return }
        let msg = "DeviceSession error: \(error.localizedDescription)"
        self.lastSessionError = msg
        if error == .datAppOnTheGlassesUpdateRequired {
          self.requiresDATGlassesAppUpdate = true
        }
        self.log(msg)
        self.recordBlocker(msg)
      }
    }.store(in: sessionTokenBag)
  }

  private func cleanupSession() {
    streamTokenBag.clear()
    speechTokenBag.clear()
    sessionTokenBag.clear()
    cameraCapability = nil
    speechCapability = nil
    deviceSession = nil
  }

  // MARK: - Step 3A: Bluetooth HFP Microphone Probe

  func startHFPMicProbe() async {
    log("Starting Bluetooth HFP glasses microphone probe...")
    let telemetry = await hfpProbe.start(settleTimeoutMs: 1500)
    hfpTelemetry = telemetry
    if telemetry.isRunning {
      log(String(
        format: "HFP mic ACTIVE on '%@' (%.0f Hz, %d ch, route settle %.1f ms)",
        telemetry.activeInputPortName,
        telemetry.sampleRateHz,
        telemetry.channelCount,
        telemetry.routeSettleMs ?? -1
      ))
    } else if let err = telemetry.lastError {
      log("HFP mic did not start: \(err)")
      recordBlocker("HFP mic: \(err)")
    }
  }

  func stopHFPMicProbe() {
    hfpProbe.stop(wipeReplayBuffer: true)
    hfpTelemetry = hfpProbe.currentTelemetry()
    log("Stopped HFP mic probe & wiped RAM replay buffer")
  }

  // MARK: - Step 3B: DAT Camera In-Stream 16 kHz PCM Audio (Un-beamformed Ambient Audio)

  func startDATInStreamAudio() async {
    guard let session = deviceSession, session.state == .started else {
      let msg = "Start DAT DeviceSession first before starting in-stream PCM audio."
      datAudioTelemetry.lastError = msg
      log(msg)
      return
    }
    guard cameraCapability == nil else {
      log("DAT camera/audio stream already attached")
      return
    }

    do {
      if try await wearables.checkPermissionStatus(.camera) != .granted {
        log("Requesting DAT .camera permission via Meta AI...")
        guard try await wearables.requestPermission(.camera) == .granted else {
          let msg = "DAT .camera permission denied"
          datAudioTelemetry.lastError = msg
          recordBlocker(msg)
          return
        }
      }
      if try await wearables.checkPermissionStatus(.microphone) != .granted {
        log("Requesting DAT .microphone permission via Meta AI...")
        guard try await wearables.requestPermission(.microphone) == .granted else {
          let msg = "DAT .microphone permission denied"
          datAudioTelemetry.lastError = msg
          recordBlocker(msg)
          return
        }
      }
    } catch {
      let msg = "DAT permission check/request failed: \(error.localizedDescription)"
      datAudioTelemetry.lastError = msg
      log(msg)
      recordBlocker(msg)
      return
    }

    pcmMetrics.reset()

    datAudioTelemetry = DATInStreamAudioTelemetry()
    streamStartNs = DispatchTime.now().uptimeNanoseconds

    let config = StreamConfiguration(
      videoCodec: .raw,
      audioCodec: .pcm(sampleRate: .rate16000, numberOfChannels: 1),
      resolution: .low,
      frameRate: 15
    )

    do {
      guard let camera = try session.addCamera(config: config) else {
        let msg = "session.addCamera(config:) returned nil (session not started?)"
        datAudioTelemetry.lastError = msg
        log(msg)
        return
      }
      cameraCapability = camera
      let stream = camera.stream
      let tracker = pcmMetrics

      stream.statePublisher.listen { [weak self] state in
        Task { @MainActor [weak self] in
          guard let self else { return }
          self.datAudioTelemetry.streamState = String(describing: state)
          self.datAudioTelemetry.isStreaming = (state == .streaming)
          self.log("DAT stream state -> \(state)")
          if state == .streaming, self.datAudioTelemetry.streamStartMs == nil {
            self.datAudioTelemetry.streamStartMs = Double(DispatchTime.now().uptimeNanoseconds - self.streamStartNs) / 1_000_000.0
          }
          if state == .stopped {
            self.streamTokenBag.clear()
            self.cameraCapability = nil
          }
        }
      }.store(in: streamTokenBag)

      stream.audioFramePublisher.listen { [weak self] frame in
        let nowNs = DispatchTime.now().uptimeNanoseconds
        let snapshot = Self.processInStreamAudioFrame(frame, tracker: tracker, nowNs: nowNs)
        if snapshot.shouldEmit {
          Task { @MainActor [weak self] in
            guard let self else { return }
            if self.datAudioTelemetry.firstAudioFrameMs == nil, self.streamStartNs > 0 {
              self.datAudioTelemetry.firstAudioFrameMs = Double(nowNs - self.streamStartNs) / 1_000_000.0
            }
            self.datAudioTelemetry.audioFrameCount = snapshot.count
            self.datAudioTelemetry.meanAudioIntervalMs = snapshot.meanMs
            self.datAudioTelemetry.p95AudioIntervalMs = snapshot.p95Ms
            if snapshot.sampleRateHz > 0 { self.datAudioTelemetry.sampleRateHz = snapshot.sampleRateHz }
            if snapshot.channelCount > 0 { self.datAudioTelemetry.channelCount = snapshot.channelCount }
            self.datAudioTelemetry.latestRmsDb = snapshot.rmsDb
          }
        }
      }.store(in: streamTokenBag)

      stream.videoFramePublisher.listen { [weak self] _ in
        let result = tracker.recordVideoFrame()
        if result.shouldEmit {
          Task { @MainActor [weak self] in
            self?.datAudioTelemetry.videoFrameCount = result.count
          }
        }
      }.store(in: streamTokenBag)

      stream.errorPublisher.listen { [weak self] error in
        Task { @MainActor [weak self] in
          guard let self else { return }
          let msg = "DAT StreamError: \(error.localizedDescription)"
          self.datAudioTelemetry.lastError = msg
          self.log(msg)
          self.recordBlocker(msg)
        }
      }.store(in: streamTokenBag)

      log("Starting DAT camera + 16 kHz PCM audio stream...")
      stream.start()
    } catch {
      let msg = "Failed to add DAT camera+PCM stream: \(error.localizedDescription)"
      datAudioTelemetry.lastError = msg
      log(msg)
      recordBlocker(msg)
    }
  }

  func stopDATInStreamAudio() {
    streamTokenBag.clear()
    cameraCapability?.stop()
    cameraCapability = nil
    pcmMetrics.reset()
    datAudioTelemetry.isStreaming = false
    datAudioTelemetry.streamState = "stopped"
    log("Stopped DAT camera+PCM stream & wiped RAM replay buffer")
  }

  private nonisolated static func processInStreamAudioFrame(
    _ frame: AudioFrame,
    tracker: PCMStreamMetricsTracker,
    nowNs: UInt64
  ) -> PCMStreamMetricsTracker.AudioSnapshot {
    let pcmBuffer = frame.pcmBuffer
    let frameCount = Int(pcmBuffer.frameLength)
    let sampleRate = pcmBuffer.format.sampleRate
    let channels = Int(pcmBuffer.format.channelCount)

    var samples: [Float] = []
    if frameCount > 0 {
      if let floatPtr = pcmBuffer.floatChannelData?[0] {
        samples = Array(UnsafeBufferPointer(start: floatPtr, count: frameCount))
      } else if let int16Ptr = pcmBuffer.int16ChannelData?[0] {
        samples.reserveCapacity(frameCount)
        let scale = 1.0 / 32768.0
        for i in 0..<frameCount {
          samples.append(Float(Double(int16Ptr[i]) * scale))
        }
      }
    }
    return tracker.recordAudioFrame(
      samples: samples,
      sampleRate: sampleRate,
      channels: channels,
      nowNs: nowNs
    )
  }

  // MARK: - Step 3C: DAT On-Device Speech Recognition (Experimental)

  func startDATSpeech() async {
    guard let session = deviceSession, session.state == .started else {
      let msg = "Start DAT DeviceSession first before starting MWDATSpeech."
      datSpeechTelemetry.lastError = msg
      log(msg)
      return
    }
    guard speechCapability == nil else {
      log("MWDATSpeech already attached")
      return
    }

    do {
      if try await wearables.checkPermissionStatus(.microphone) != .granted {
        guard try await wearables.requestPermission(.microphone) == .granted else {
          let msg = "DAT .microphone permission denied for MWDATSpeech"
          datSpeechTelemetry.lastError = msg
          recordBlocker(msg)
          return
        }
      }
    } catch {
      let msg = "MWDATSpeech permission failed: \(error.localizedDescription)"
      datSpeechTelemetry.lastError = msg
      recordBlocker(msg)
      return
    }

    datSpeechTelemetry = DATSpeechTelemetry()
    speechStartNs = DispatchTime.now().uptimeNanoseconds

    do {
      guard let speech = try session.addSpeech() else {
        let msg = "session.addSpeech() returned nil"
        datSpeechTelemetry.lastError = msg
        log(msg)
        return
      }
      speechCapability = speech

      speech.statePublisher.listen { [weak self] state in
        Task { @MainActor [weak self] in
          guard let self else { return }
          self.datSpeechTelemetry.speechState = String(describing: state)
          self.log("MWDATSpeech state -> \(state)")
          if self.datSpeechTelemetry.speechStartMs == nil {
            self.datSpeechTelemetry.speechStartMs = Double(DispatchTime.now().uptimeNanoseconds - self.speechStartNs) / 1_000_000.0
          }
        }
      }.store(in: speechTokenBag)

      speech.localePublisher.listen { [weak self] locale in
        let localeDesc = String(describing: locale)
        Task { @MainActor [weak self] in
          self?.datSpeechTelemetry.localeIdentifier = localeDesc
        }
      }.store(in: speechTokenBag)

      speech.transcriptionPublisher.listen { [weak self] result in
        let nowNs = DispatchTime.now().uptimeNanoseconds
        Task { @MainActor [weak self] in
          guard let self else { return }
          if self.datSpeechTelemetry.firstResultMs == nil, self.speechStartNs > 0 {
            self.datSpeechTelemetry.firstResultMs = Double(nowNs - self.speechStartNs) / 1_000_000.0
          }
          self.datSpeechTelemetry.resultCount += 1
          self.datSpeechTelemetry.latestTranscript = result.text
          self.datSpeechTelemetry.latestIsFinal = result.isFinal
          self.datSpeechTelemetry.latestConfidence = result.confidence
          self.log("MWDATSpeech [\(result.isFinal ? "FINAL" : "partial")]: \(result.text)")
        }
      }.store(in: speechTokenBag)

      speech.errorPublisher.listen { [weak self] error in
        Task { @MainActor [weak self] in
          guard let self else { return }
          let msg = "MWDATSpeech error: \(error.localizedDescription)"
          self.datSpeechTelemetry.lastError = msg
          self.log(msg)
          self.recordBlocker(msg)
        }
      }.store(in: speechTokenBag)

      log("Starting MWDATSpeech...")
      speech.start()
    } catch {
      let msg = "session.addSpeech() failed: \(error.localizedDescription)"
      datSpeechTelemetry.lastError = msg
      log(msg)
      recordBlocker(msg)
    }
  }

  func stopDATSpeech() {
    speechTokenBag.clear()
    speechCapability?.stop()
    deviceSession?.removeSpeech()
    speechCapability = nil
    datSpeechTelemetry.speechState = "stopped"
    log("Stopped & removed MWDATSpeech")
  }

  // MARK: - MockDeviceKit Blayzer Optics Simulation (Pre-Hardware Verification)

  func enableMockBlayzerOptics() {
    do {
      MockDeviceKit.shared.enable()
      let device = try MockDeviceKit.shared.pairGlasses(model: .rayBanMetaOptics)
      device.powerOn()
      device.unfold()
      device.don()
      device.setBatteryLevel(92)
      mockGlasses = device
      isMockModeActive = true
      log("MockDeviceKit enabled: paired .rayBanMetaOptics (Blayzer Optics simulation), powered on, unfolded, donned.")
    } catch {
      log("MockDeviceKit error: \(error.localizedDescription)")
    }
  }

  func simulateMockSpanishSpeech() {
    guard let mockGlasses else {
      log("Enable Mock Blayzer first before simulating speech.")
      return
    }
    mockGlasses.services.speech.simulateTranscription(
      text: "Hola, ¿dónde está la estación de tren?",
      isFinal: true,
      confidence: 0.94
    )
    log("Injected simulated Spanish transcription into MockGlasses.")
  }

  func disableMockBlayzer() async {
    stopDATSession()
    await MockDeviceKit.shared.disable()
    mockGlasses = nil
    isMockModeActive = false
    log("MockDeviceKit disabled.")
  }

  // MARK: - Report Export

  func generateStatusMarkdown() -> String {
    let fmt: (Double?) -> String = { val in
      guard let val else { return "not measured" }
      return String(format: "%.1f ms", val)
    }
    let blockersText = recordedBlockers.isEmpty
      ? "- None recorded during this run"
      : recordedBlockers.map { "- \($0)" }.joined(separator: "\n")

    return """
    ### Wayfarer Tongue — Week 1 Go/No-Go Hardware Telemetry
    - **Mode:** \(isMockModeActive ? "MockDeviceKit (.rayBanMetaOptics simulation — NOT physical hardware)" : "Physical Hardware (iPhone + Blayzer Optics Gen 2)")
    - **Device:** \(activeDeviceName) | Compatibility: \(deviceCompatibilityText) | Battery: \(batteryLevel.map { "\($0)%" } ?? "unknown") | Thermal: \(thermalLevelText)
    - **Meta AI Registration:** \(registrationState) (duration: \(fmt(registrationDurationMs)))
    - **DAT Session Connects:** \(datSessionConnected ? "YES" : "NO") (state: \(sessionState.description), start latency: \(fmt(sessionStartMs)))
    - **Mic Path A (Bluetooth HFP):** \(hfpTelemetry.totalBuffersReceived > 0 ? "YES" : "NO") | Port: \(hfpTelemetry.activeInputPortName) (\(hfpTelemetry.activeInputPortType)) | Rate: \(Int(hfpTelemetry.sampleRateHz)) Hz | Route settle: \(fmt(hfpTelemetry.routeSettleMs)) | First buffer: \(fmt(hfpTelemetry.firstBufferMs)) | Mean / P95 interval: \(fmt(hfpTelemetry.meanCallbackIntervalMs)) / \(fmt(hfpTelemetry.p95CallbackIntervalMs)) | Buffers: \(hfpTelemetry.totalBuffersReceived) | RMS: \(String(format: "%.1f dBFS", hfpTelemetry.latestRmsDb))
    - **Mic Path B (DAT Camera In-Stream 16 kHz PCM):** \(datAudioTelemetry.audioFrameCount > 0 ? "YES" : "NO") | Stream state: \(datAudioTelemetry.streamState) | Stream start: \(fmt(datAudioTelemetry.streamStartMs)) | First audio frame: \(fmt(datAudioTelemetry.firstAudioFrameMs)) | Mean / P95 interval: \(fmt(datAudioTelemetry.meanAudioIntervalMs)) / \(fmt(datAudioTelemetry.p95AudioIntervalMs)) | Audio frames: \(datAudioTelemetry.audioFrameCount) | Video frames: \(datAudioTelemetry.videoFrameCount)
    - **Mic Path C (MWDATSpeech):** state=\(datSpeechTelemetry.speechState) | locale=\(datSpeechTelemetry.localeIdentifier) | first result=\(fmt(datSpeechTelemetry.firstResultMs)) | count=\(datSpeechTelemetry.resultCount) | last="\(datSpeechTelemetry.latestTranscript)"
    - **Blockers / Errors:**
    \(blockersText)
    """
  }

  func copyReportToClipboard() {
    UIPasteboard.general.string = generateStatusMarkdown()
    log("Copied Week 1 Go/No-Go Markdown report to clipboard.")
  }

  private func recordBlocker(_ message: String) {
    if !recordedBlockers.contains(message) {
      recordedBlockers.append(message)
    }
  }

  func log(_ message: String) {
    let ts = Self.timeFormatter.string(from: Date())
    logs.insert(ProbeLogEntry(timestamp: ts, message: message), at: 0)
    if logs.count > 80 {
      logs.removeLast(logs.count - 80)
    }
  }
}
