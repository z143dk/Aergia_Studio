import MWDATCamera
import MWDATCore
import MWDATMockDevice
import MWDATSpeech
import XCTest
@testable import WayfarerTongueProbe

@MainActor
final class DATProbeMockTests: XCTestCase {
  override func setUp() async throws {
    try await super.setUp()
    try? Wearables.configure()
  }

  override func tearDown() async throws {
    await MockDeviceKit.shared.disable()
    try await super.tearDown()
  }

  func testRAMReplayBufferEnforcesDurationCapAndWipesToZero() {
    let buffer = EphemeralPCMReplayBuffer(durationSeconds: 1.0, sampleRateHz: 100.0)
    buffer.append(samples: [Float](repeating: 0.5, count: 150))

    XCTAssertEqual(buffer.bufferedSampleCount, 100)
    XCTAssertEqual(buffer.bufferedSeconds, 1.0, accuracy: 0.001)
    XCTAssertEqual(buffer.lifetimeSampleCount, 150)

    let snapBefore = buffer.snapshot()
    XCTAssertEqual(snapBefore.count, 100)
    XCTAssertEqual(snapBefore.first ?? 0, 0.5, accuracy: 0.0001)

    buffer.wipe()
    XCTAssertEqual(buffer.bufferedSampleCount, 0)
    XCTAssertEqual(buffer.bufferedSeconds, 0.0, accuracy: 0.001)
    XCTAssertTrue(buffer.snapshot().isEmpty)
  }

  func testLatencyAccumulatorComputesMeanAndP95() {
    var acc = LatencyAccumulator(maxSamples: 100)
    for ms in [10.0, 20.0, 30.0, 40.0, 100.0] {
      acc.record(intervalMs: ms)
    }
    XCTAssertEqual(acc.count, 5)
    XCTAssertEqual(acc.meanMs ?? -1, 40.0, accuracy: 0.01)
    XCTAssertEqual(acc.p95Ms ?? -1, 40.0, accuracy: 60.01)
    XCTAssertEqual(acc.maxMs ?? -1, 100.0, accuracy: 0.01)
  }

  func testMockBlayzerOpticsSessionConnectsAndNegotiatesAudioAndSpeech() async throws {
    let vm = DATProbeViewModel(wearables: Wearables.shared, sdkConfigured: true, sdkConfigError: nil)
    vm.enableMockBlayzerOptics()

    // Wait for AutoDeviceSelector to observe the powered-on, unfolded mock Blayzer Optics.
    let deviceReady = await waitUntil(timeoutSeconds: 5.0) { vm.hasActiveDevice }
    XCTAssertTrue(deviceReady, "Expected MockDeviceKit .rayBanMetaOptics to become active device")

    vm.startDATSession()
    let sessionStarted = await waitUntil(timeoutSeconds: 5.0) { vm.datSessionConnected }
    XCTAssertTrue(sessionStarted, "Expected DAT DeviceSession to reach .started on mock Blayzer Optics")
    XCTAssertNotNil(vm.sessionStartMs)

    // Verify experimental Camera + 16 kHz PCM audio stream attaches without throwing.
    await vm.startDATInStreamAudio()
    XCTAssertNil(vm.datAudioTelemetry.lastError)
    vm.stopDATInStreamAudio()

    // Verify experimental MWDATSpeech attaches and receives simulated Spanish transcription.
    await vm.startDATSpeech()
    try? await Task.sleep(for: .milliseconds(250))
    vm.simulateMockSpanishSpeech()

    let gotSpanish = await waitUntil(timeoutSeconds: 5.0) {
      vm.datSpeechTelemetry.latestTranscript.contains("estación de tren")
    }
    XCTAssertTrue(gotSpanish, "Expected simulated Spanish transcription to flow through MWDATSpeech")

    let report = vm.generateStatusMarkdown()
    XCTAssertTrue(report.contains("**DAT Session Connects:** YES"))
    XCTAssertTrue(report.contains("MockDeviceKit (.rayBanMetaOptics simulation"))
    XCTAssertTrue(report.contains("estación de tren"))

    vm.stopDATSession()
    _ = await waitUntil(timeoutSeconds: 5.0) { vm.sessionState == .stopped || vm.sessionState == .idle }
  }

  private func waitUntil(timeoutSeconds: Double, condition: () -> Bool) async -> Bool {
    let deadline = Date().addingTimeInterval(timeoutSeconds)
    while Date() < deadline {
      if condition() { return true }
      try? await Task.sleep(for: .milliseconds(50))
    }
    return condition()
  }
}
