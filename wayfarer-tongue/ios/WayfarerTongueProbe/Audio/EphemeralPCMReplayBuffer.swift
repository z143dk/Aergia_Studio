import Foundation

/// Ephemeral, RAM-only rolling PCM ring buffer for Wayfarer Tongue's quiet-by-default
/// replay window. Never writes audio to disk and zeroes its backing storage on wipe().
final class EphemeralPCMReplayBuffer: @unchecked Sendable {
  private let lock = NSLock()
  private let maxSamples: Int
  private let sampleRateHz: Double
  private var ring: [Float]
  private var writeIndex: Int = 0
  private var validCount: Int = 0
  private var totalWrittenSamples: Int = 0

  init(durationSeconds: Double = 15.0, sampleRateHz: Double = 16_000.0) {
    self.sampleRateHz = max(sampleRateHz, 1.0)
    self.maxSamples = max(Int(durationSeconds * self.sampleRateHz), 1)
    self.ring = [Float](repeating: 0, count: self.maxSamples)
  }

  func append(samples: [Float]) {
    guard !samples.isEmpty else { return }
    lock.lock()
    defer { lock.unlock() }

    for sample in samples {
      ring[writeIndex] = sample
      writeIndex = (writeIndex + 1) % maxSamples
      if validCount < maxSamples {
        validCount += 1
      }
      totalWrittenSamples += 1
    }
  }

  var bufferedSeconds: Double {
    lock.lock()
    defer { lock.unlock() }
    return Double(validCount) / sampleRateHz
  }

  var bufferedSampleCount: Int {
    lock.lock()
    defer { lock.unlock() }
    return validCount
  }

  var lifetimeSampleCount: Int {
    lock.lock()
    defer { lock.unlock() }
    return totalWrittenSamples
  }

  /// Returns a chronological snapshot of the current in-memory replay window.
  func snapshot() -> [Float] {
    lock.lock()
    defer { lock.unlock() }
    guard validCount > 0 else { return [] }

    if validCount < maxSamples {
      return Array(ring[0..<validCount])
    }
    var out = [Float]()
    out.reserveCapacity(maxSamples)
    out.append(contentsOf: ring[writeIndex..<maxSamples])
    out.append(contentsOf: ring[0..<writeIndex])
    return out
  }

  /// Immediately zeroes all PCM samples in RAM and resets indices.
  func wipe() {
    lock.lock()
    defer { lock.unlock() }
    for idx in 0..<ring.count {
      ring[idx] = 0
    }
    writeIndex = 0
    validCount = 0
  }
}

/// Computes streaming frame-arrival latency statistics (mean, p95, max, jitter) in milliseconds.
struct LatencyAccumulator: Sendable {
  private(set) var intervalsMs: [Double] = []
  private let maxSamples: Int

  init(maxSamples: Int = 500) {
    self.maxSamples = max(maxSamples, 1)
  }

  mutating func record(intervalMs: Double) {
    guard intervalMs.isFinite, intervalMs >= 0 else { return }
    if intervalsMs.count >= maxSamples {
      intervalsMs.removeFirst()
    }
    intervalsMs.append(intervalMs)
  }

  mutating func reset() {
    intervalsMs.removeAll(keepingCapacity: true)
  }

  var count: Int { intervalsMs.count }

  var meanMs: Double? {
    guard !intervalsMs.isEmpty else { return nil }
    return intervalsMs.reduce(0, +) / Double(intervalsMs.count)
  }

  var p95Ms: Double? {
    guard !intervalsMs.isEmpty else { return nil }
    let sorted = intervalsMs.sorted()
    let idx = min(Int(Double(sorted.count - 1) * 0.95), sorted.count - 1)
    return sorted[idx]
  }

  var maxMs: Double? {
    intervalsMs.max()
  }
}

/// Thread-safe accumulator for DAT in-stream audio & video frame arrival callbacks so
/// background SDK publisher closures never touch @MainActor-isolated properties.
final class PCMStreamMetricsTracker: @unchecked Sendable {
  struct AudioSnapshot: Sendable {
    let count: Int
    let meanMs: Double?
    let p95Ms: Double?
    let rmsDb: Double
    let sampleRateHz: Double
    let channelCount: Int
    let shouldEmit: Bool
  }

  private let lock = NSLock()
  private var latency = LatencyAccumulator(maxSamples: 500)
  private var lastAudioFrameNs: UInt64 = 0
  private var audioFrameCount: Int = 0
  private var videoFrameCount: Int = 0
  let replayBuffer = EphemeralPCMReplayBuffer(durationSeconds: 15.0, sampleRateHz: 16_000.0)

  func reset() {
    lock.lock()
    latency.reset()
    lastAudioFrameNs = 0
    audioFrameCount = 0
    videoFrameCount = 0
    lock.unlock()
    replayBuffer.wipe()
  }

  func recordVideoFrame() -> (count: Int, shouldEmit: Bool) {
    lock.lock()
    videoFrameCount += 1
    let c = videoFrameCount
    lock.unlock()
    return (c, c <= 3 || c % 15 == 0)
  }

  func recordAudioFrame(samples: [Float], sampleRate: Double, channels: Int, nowNs: UInt64) -> AudioSnapshot {
    var rmsDb = -96.0
    if !samples.isEmpty {
      replayBuffer.append(samples: samples)
      var sumSq = 0.0
      for s in samples {
        let d = Double(s)
        sumSq += d * d
      }
      let rms = sqrt(sumSq / Double(samples.count))
      rmsDb = rms > 1e-7 ? max(-96.0, 20.0 * log10(rms)) : -96.0
    }

    lock.lock()
    audioFrameCount += 1
    let count = audioFrameCount
    if lastAudioFrameNs > 0 {
      let deltaMs = Double(nowNs - lastAudioFrameNs) / 1_000_000.0
      latency.record(intervalMs: deltaMs)
    }
    lastAudioFrameNs = nowNs
    let meanMs = latency.meanMs
    let p95Ms = latency.p95Ms
    lock.unlock()

    return AudioSnapshot(
      count: count,
      meanMs: meanMs,
      p95Ms: p95Ms,
      rmsDb: rmsDb,
      sampleRateHz: sampleRate,
      channelCount: channels,
      shouldEmit: count <= 5 || count % 10 == 0
    )
  }
}
