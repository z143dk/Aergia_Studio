import AVFoundation
import Foundation
import os

/// Snapshot of live Bluetooth HFP glasses microphone telemetry.
struct HFPAudioTelemetry: Sendable {
  var isRunning: Bool = false
  var isGlassesHFPActive: Bool = false
  var activeInputPortName: String = "None"
  var activeInputPortType: String = "None"
  var activeOutputPortName: String = "None"
  var sampleRateHz: Double = 0
  var channelCount: Int = 0
  var bufferFrameSize: Int = 0
  var routeSettleMs: Double?
  var firstBufferMs: Double?
  var meanCallbackIntervalMs: Double?
  var p95CallbackIntervalMs: Double?
  var totalBuffersReceived: Int = 0
  var totalFramesReceived: Int = 0
  var latestRmsDb: Double = -96.0
  var bufferedReplaySeconds: Double = 0
  var lastError: String?
}

/// Captures raw PCM audio strictly from the glasses' Bluetooth HFP microphone using
/// AVAudioSession + AVAudioEngine (never silently falling back to the built-in iPhone mic).
/// Follows Meta Wearables DAT ordering: settle HFP before starting any DAT camera stream.
final class HFPGlassesAudioProbe: @unchecked Sendable {
  private static let logger = Logger(subsystem: "com.aergiastudio.wayfarertongue", category: "HFPAudioProbe")
  private static let tapBufferSize: AVAudioFrameCount = 1024

  private struct InternalState {
    var engine = AVAudioEngine()
    var isRunning: Bool = false
    var startUptimeNs: UInt64 = 0
    var lastBufferUptimeNs: UInt64 = 0
    var telemetry = HFPAudioTelemetry()
    var latency = LatencyAccumulator(maxSamples: 500)
    var routeChangeObserver: NSObjectProtocol?
    var interruptionObserver: NSObjectProtocol?
    var onTelemetryUpdate: (@Sendable (HFPAudioTelemetry) -> Void)?
  }

  private let lock = NSLock()
  private var internalState = InternalState()
  let replayBuffer = EphemeralPCMReplayBuffer(durationSeconds: 15.0, sampleRateHz: 16_000.0)

  deinit {
    stop(wipeReplayBuffer: true)
  }

  func setTelemetryCallback(_ callback: @escaping @Sendable (HFPAudioTelemetry) -> Void) {
    lock.lock()
    internalState.onTelemetryUpdate = callback
    lock.unlock()
  }

  /// Configures AVAudioSession for Bluetooth HFP, waits up to `settleTimeoutMs` for the
  /// glasses HFP route to stabilize, installs an AVAudioEngine tap, and begins measuring latency.
  func start(settleTimeoutMs: Int = 1500) async -> HFPAudioTelemetry {
    stop(wipeReplayBuffer: false)

    let granted = await requestMicPermissionIfNeeded()
    guard granted else {
      return updateTelemetry { t in
        t.isRunning = false
        t.lastError = "iOS microphone permission denied. Enable in Settings > Privacy > Microphone."
      }
    }

    let startNs = DispatchTime.now().uptimeNanoseconds
    lock.lock()
    internalState.startUptimeNs = startNs
    internalState.lastBufferUptimeNs = 0
    internalState.latency.reset()
    internalState.telemetry = HFPAudioTelemetry()
    lock.unlock()

    let session = AVAudioSession.sharedInstance()
    do {
      try session.setCategory(
        .playAndRecord,
        mode: .voiceChat,
        options: [.allowBluetoothHFP, .mixWithOthers]
      )
      try session.setPreferredSampleRate(16_000)
      try session.setPreferredIOBufferDuration(0.02)
      try session.setActive(true)

      if let hfpInput = session.availableInputs?.first(where: { $0.portType == .bluetoothHFP }) {
        try session.setPreferredInput(hfpInput)
      }
    } catch {
      Self.logger.error("AVAudioSession HFP configuration failed: \(error.localizedDescription)")
      return updateTelemetry { t in
        t.isRunning = false
        t.lastError = "AVAudioSession HFP error: \(error.localizedDescription)"
      }
    }

    // Wait for Bluetooth HFP route negotiation to settle (required before starting DAT camera stream).
    var settled = false
    let deadlineNs = DispatchTime.now().uptimeNanoseconds + UInt64(max(settleTimeoutMs, 100)) * 1_000_000
    while DispatchTime.now().uptimeNanoseconds < deadlineNs {
      if session.currentRoute.inputs.contains(where: { $0.portType == .bluetoothHFP }) {
        settled = true
        break
      }
      try? await Task.sleep(for: .milliseconds(50))
    }

    let settleMs = Double(DispatchTime.now().uptimeNanoseconds - startNs) / 1_000_000.0
    let activeInput = session.currentRoute.inputs.first
    let activeOutput = session.currentRoute.outputs.first

    if !settled {
      let portDesc = activeInput.map { "\($0.portName) (\($0.portType.rawValue))" } ?? "None"
      return updateTelemetry { t in
        t.isRunning = false
        t.isGlassesHFPActive = false
        t.activeInputPortName = activeInput?.portName ?? "None"
        t.activeInputPortType = activeInput?.portType.rawValue ?? "None"
        t.activeOutputPortName = activeOutput?.portName ?? "None"
        t.routeSettleMs = settleMs
        t.lastError = "No Bluetooth HFP glasses input settled (active input: \(portDesc)). Pair & wear Blayzer glasses, then retry. Phone mic is intentionally NOT used as fallback."
      }
    }

    installObservers()

    let engine = AVAudioEngine()
    let inputNode = engine.inputNode
    let format = inputNode.inputFormat(forBus: 0)
    guard format.sampleRate > 0, format.channelCount > 0 else {
      return updateTelemetry { t in
        t.isRunning = false
        t.isGlassesHFPActive = true
        t.activeInputPortName = activeInput?.portName ?? "Bluetooth HFP"
        t.activeInputPortType = activeInput?.portType.rawValue ?? "BluetoothHFP"
        t.routeSettleMs = settleMs
        t.lastError = "Audio input format invalid (sampleRate=\(format.sampleRate), ch=\(format.channelCount))."
      }
    }

    inputNode.installTap(onBus: 0, bufferSize: Self.tapBufferSize, format: format) { [weak self] buffer, _ in
      self?.handleIncomingBuffer(buffer)
    }

    do {
      engine.prepare()
      try engine.start()
    } catch {
      inputNode.removeTap(onBus: 0)
      return updateTelemetry { t in
        t.isRunning = false
        t.lastError = "AVAudioEngine start failed: \(error.localizedDescription)"
      }
    }

    lock.lock()
    internalState.engine = engine
    internalState.isRunning = true
    lock.unlock()

    return updateTelemetry { t in
      t.isRunning = true
      t.isGlassesHFPActive = true
      t.activeInputPortName = activeInput?.portName ?? "Bluetooth HFP"
      t.activeInputPortType = activeInput?.portType.rawValue ?? "BluetoothHFP"
      t.activeOutputPortName = activeOutput?.portName ?? "None"
      t.sampleRateHz = format.sampleRate
      t.channelCount = Int(format.channelCount)
      t.routeSettleMs = settleMs
      t.lastError = nil
    }
  }

  func stop(wipeReplayBuffer: Bool = true) {
    lock.lock()
    let engine = internalState.engine
    let wasRunning = internalState.isRunning
    internalState.isRunning = false
    if let obs = internalState.routeChangeObserver {
      NotificationCenter.default.removeObserver(obs)
      internalState.routeChangeObserver = nil
    }
    if let obs = internalState.interruptionObserver {
      NotificationCenter.default.removeObserver(obs)
      internalState.interruptionObserver = nil
    }
    lock.unlock()

    if wasRunning || engine.isRunning {
      engine.inputNode.removeTap(onBus: 0)
      engine.stop()
    }

    if wipeReplayBuffer {
      replayBuffer.wipe()
    }

    try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)

    _ = updateTelemetry { t in
      t.isRunning = false
      t.bufferedReplaySeconds = replayBuffer.bufferedSeconds
    }
  }

  func currentTelemetry() -> HFPAudioTelemetry {
    lock.lock()
    defer { lock.unlock() }
    return internalState.telemetry
  }

  private func requestMicPermissionIfNeeded() async -> Bool {
    switch AVAudioApplication.shared.recordPermission {
    case .granted:
      return true
    case .denied:
      return false
    case .undetermined:
      return await AVAudioApplication.requestRecordPermission()
    @unknown default:
      return false
    }
  }

  private func handleIncomingBuffer(_ buffer: AVAudioPCMBuffer) {
    let nowNs = DispatchTime.now().uptimeNanoseconds
    let frameCount = Int(buffer.frameLength)
    guard frameCount > 0 else { return }

    var samples: [Float] = []
    var sumSquares: Double = 0

    if let floatPtr = buffer.floatChannelData?[0] {
      samples = Array(UnsafeBufferPointer(start: floatPtr, count: frameCount))
      for s in samples {
        let d = Double(s)
        sumSquares += d * d
      }
    } else if let int16Ptr = buffer.int16ChannelData?[0] {
      samples.reserveCapacity(frameCount)
      let scale = 1.0 / 32768.0
      for i in 0..<frameCount {
        let f = Float(Double(int16Ptr[i]) * scale)
        samples.append(f)
        let d = Double(f)
        sumSquares += d * d
      }
    }

    let rms = sqrt(sumSquares / Double(max(frameCount, 1)))
    let rmsDb = rms > 1e-7 ? max(-96.0, 20.0 * log10(rms)) : -96.0
    if !samples.isEmpty {
      replayBuffer.append(samples: samples)
    }

    let bufferedSec = replayBuffer.bufferedSeconds

    lock.lock()
    if internalState.telemetry.firstBufferMs == nil, internalState.startUptimeNs > 0 {
      internalState.telemetry.firstBufferMs = Double(nowNs - internalState.startUptimeNs) / 1_000_000.0
    }
    if internalState.lastBufferUptimeNs > 0 {
      let deltaMs = Double(nowNs - internalState.lastBufferUptimeNs) / 1_000_000.0
      internalState.latency.record(intervalMs: deltaMs)
    }
    internalState.lastBufferUptimeNs = nowNs
    internalState.telemetry.bufferFrameSize = frameCount
    internalState.telemetry.totalBuffersReceived += 1
    internalState.telemetry.totalFramesReceived += frameCount
    internalState.telemetry.latestRmsDb = rmsDb
    internalState.telemetry.meanCallbackIntervalMs = internalState.latency.meanMs
    internalState.telemetry.p95CallbackIntervalMs = internalState.latency.p95Ms
    internalState.telemetry.bufferedReplaySeconds = bufferedSec
    let shouldEmit = internalState.telemetry.totalBuffersReceived <= 3
      || internalState.telemetry.totalBuffersReceived % 5 == 0
    let snapshot = internalState.telemetry
    let callback = internalState.onTelemetryUpdate
    lock.unlock()

    if shouldEmit {
      callback?(snapshot)
    }
  }

  private func installObservers() {
    let routeObs = NotificationCenter.default.addObserver(
      forName: AVAudioSession.routeChangeNotification,
      object: AVAudioSession.sharedInstance(),
      queue: .main
    ) { [weak self] _ in
      guard let self else { return }
      let route = AVAudioSession.sharedInstance().currentRoute
      let hasHFP = route.inputs.contains(where: { $0.portType == .bluetoothHFP })
      _ = self.updateTelemetry { t in
        t.isGlassesHFPActive = hasHFP
        t.activeInputPortName = route.inputs.first?.portName ?? "None"
        t.activeInputPortType = route.inputs.first?.portType.rawValue ?? "None"
        t.activeOutputPortName = route.outputs.first?.portName ?? "None"
      }
    }

    let interruptObs = NotificationCenter.default.addObserver(
      forName: AVAudioSession.interruptionNotification,
      object: AVAudioSession.sharedInstance(),
      queue: .main
    ) { [weak self] note in
      guard
        let self,
        let rawType = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
        let type = AVAudioSession.InterruptionType(rawValue: rawType)
      else { return }
      if type == .began {
        _ = self.updateTelemetry { t in
          t.lastError = "Audio session interrupted by iOS."
        }
      }
    }

    lock.lock()
    internalState.routeChangeObserver = routeObs
    internalState.interruptionObserver = interruptObs
    lock.unlock()
  }

  @discardableResult
  private func updateTelemetry(_ mutate: (inout HFPAudioTelemetry) -> Void) -> HFPAudioTelemetry {
    lock.lock()
    mutate(&internalState.telemetry)
    let snapshot = internalState.telemetry
    let callback = internalState.onTelemetryUpdate
    lock.unlock()
    callback?(snapshot)
    return snapshot
  }
}
