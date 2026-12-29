import SwiftUI

struct ProbeDashboardView: View {
  @Bindable var viewModel: DATProbeViewModel
  @State private var copiedBanner = false

  var body: some View {
    NavigationStack {
      ScrollView {
        VStack(alignment: .leading, spacing: 14) {
          verdictCard
          deviceCard
          step1RegistrationCard
          step2SessionCard
          step3MicrophoneCard
          privacyBannerCard
          exportCard
          mockModeCard
          logCard
        }
        .padding()
      }
      .background(Color(.systemGroupedBackground))
      .navigationTitle("Wayfarer Tongue · W1")
      .navigationBarTitleDisplayMode(.inline)
    }
  }

  private var verdictCard: some View {
    VStack(alignment: .leading, spacing: 6) {
      Text("WEEK 1 GO / NO-GO PROBE")
        .font(.caption.weight(.bold))
        .foregroundStyle(.secondary)
      Text(viewModel.verdictBanner)
        .font(.headline.weight(.bold))
        .foregroundStyle(viewModel.datSessionConnected && viewModel.anyMicStreaming ? .green : .orange)
      Text("Blayzer Optics Gen 2 · iPhone 14 Pro Max · DAT 1.2.0 · $0 Free-Sideload")
        .font(.caption)
        .foregroundStyle(.secondary)
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var deviceCard: some View {
    VStack(alignment: .leading, spacing: 6) {
      Text("Device & Compatibility")
        .font(.subheadline.weight(.semibold))
      LabeledContent("Active Device", value: viewModel.activeDeviceName)
      LabeledContent("Compatibility", value: viewModel.deviceCompatibilityText)
      LabeledContent("Battery", value: viewModel.batteryLevel.map { "\($0)%" } ?? "—")
      LabeledContent("Thermal / Hinge / Don", value: "\(viewModel.thermalLevelText) · \(viewModel.hingeStateText) · \(viewModel.donStateText)")
      if viewModel.requiresFirmwareUpdate {
        Text("Glasses firmware update required (minimum v130 for DAT 1.2.0).")
          .font(.caption)
          .foregroundStyle(.red)
      }
      if viewModel.requiresDATGlassesAppUpdate {
        Text("Update on-glasses DAT component in Meta AI > App Connections.")
          .font(.caption)
          .foregroundStyle(.red)
      }
    }
    .font(.caption)
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var step1RegistrationCard: some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack {
        Text("1. Meta AI Registration")
          .font(.subheadline.weight(.semibold))
        Spacer()
        Text("\(String(describing: viewModel.registrationState))")
          .font(.caption.monospaced())
          .foregroundStyle(viewModel.registrationState == .registered ? .green : .secondary)
      }
      HStack(spacing: 10) {
        Button("Register via Meta AI") {
          Task { await viewModel.registerWithMetaAI() }
        }
        .buttonStyle(.borderedProminent)
        Button("Unregister") {
          Task { await viewModel.unregisterFromMetaAI() }
        }
        .buttonStyle(.bordered)
      }
      if let ms = viewModel.registrationDurationMs {
        Text(String(format: "Registration latency: %.1f ms", ms))
          .font(.caption.monospaced())
          .foregroundStyle(.secondary)
      }
    }
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var step2SessionCard: some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack {
        Text("2. DAT DeviceSession")
          .font(.subheadline.weight(.semibold))
        Spacer()
        Text(viewModel.sessionState.description)
          .font(.caption.monospaced())
          .foregroundStyle(viewModel.datSessionConnected ? .green : .secondary)
      }
      HStack(spacing: 10) {
        Button("Start Session") {
          viewModel.startDATSession()
        }
        .buttonStyle(.borderedProminent)
        .disabled(viewModel.datSessionConnected)

        Button("Stop Session") {
          viewModel.stopDATSession()
        }
        .buttonStyle(.bordered)
        .disabled(viewModel.sessionState == .idle || viewModel.sessionState == .stopped)
      }
      if let ms = viewModel.sessionStartMs {
        Text(String(format: "Session connect latency: %.1f ms", ms))
          .font(.caption.monospaced())
          .foregroundStyle(.green)
      }
      if let err = viewModel.lastSessionError {
        Text(err)
          .font(.caption)
          .foregroundStyle(.red)
      }
    }
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var step3MicrophoneCard: some View {
    VStack(alignment: .leading, spacing: 12) {
      Text("3. Glasses Microphone Streaming")
        .font(.subheadline.weight(.semibold))

      // Path A: Bluetooth HFP
      VStack(alignment: .leading, spacing: 6) {
        Text("Path A · Bluetooth HFP Mic (Wearer-Beamformed)")
          .font(.caption.weight(.semibold))
        HStack(spacing: 10) {
          Button("Start HFP Mic") {
            Task { await viewModel.startHFPMicProbe() }
          }
          .buttonStyle(.borderedProminent)
          .disabled(viewModel.hfpTelemetry.isRunning)

          Button("Stop HFP") {
            viewModel.stopHFPMicProbe()
          }
          .buttonStyle(.bordered)
          .disabled(!viewModel.hfpTelemetry.isRunning)
        }
        Text("Port: \(viewModel.hfpTelemetry.activeInputPortName) · \(Int(viewModel.hfpTelemetry.sampleRateHz)) Hz · Buffers: \(viewModel.hfpTelemetry.totalBuffersReceived) · RMS: \(String(format: "%.1f dBFS", viewModel.hfpTelemetry.latestRmsDb))")
          .font(.caption2.monospaced())
        Text("Settle: \(fmtMs(viewModel.hfpTelemetry.routeSettleMs)) · First buf: \(fmtMs(viewModel.hfpTelemetry.firstBufferMs)) · Mean/P95: \(fmtMs(viewModel.hfpTelemetry.meanCallbackIntervalMs)) / \(fmtMs(viewModel.hfpTelemetry.p95CallbackIntervalMs))")
          .font(.caption2.monospaced())
          .foregroundStyle(.secondary)
        if let err = viewModel.hfpTelemetry.lastError {
          Text(err).font(.caption2).foregroundStyle(.red)
        }
      }

      Divider()

      // Path B: DAT Camera In-Stream 16 kHz PCM
      VStack(alignment: .leading, spacing: 6) {
        Text("Path B · DAT In-Stream 16 kHz PCM (Ambient/Bystander · LED ON)")
          .font(.caption.weight(.semibold))
        HStack(spacing: 10) {
          Button("Start DAT PCM") {
            Task { await viewModel.startDATInStreamAudio() }
          }
          .buttonStyle(.borderedProminent)
          .disabled(!viewModel.datSessionConnected || viewModel.datAudioTelemetry.isStreaming)

          Button("Stop DAT PCM") {
            viewModel.stopDATInStreamAudio()
          }
          .buttonStyle(.bordered)
          .disabled(viewModel.datAudioTelemetry.streamState == "stopped")
        }
        Text("State: \(viewModel.datAudioTelemetry.streamState) · PCM frames: \(viewModel.datAudioTelemetry.audioFrameCount) · Video frames: \(viewModel.datAudioTelemetry.videoFrameCount) · RMS: \(String(format: "%.1f dBFS", viewModel.datAudioTelemetry.latestRmsDb))")
          .font(.caption2.monospaced())
        Text("Start: \(fmtMs(viewModel.datAudioTelemetry.streamStartMs)) · First PCM: \(fmtMs(viewModel.datAudioTelemetry.firstAudioFrameMs)) · Mean/P95: \(fmtMs(viewModel.datAudioTelemetry.meanAudioIntervalMs)) / \(fmtMs(viewModel.datAudioTelemetry.p95AudioIntervalMs))")
          .font(.caption2.monospaced())
          .foregroundStyle(.secondary)
        if let err = viewModel.datAudioTelemetry.lastError {
          Text(err).font(.caption2).foregroundStyle(.red)
        }
      }

      Divider()

      // Path C: MWDATSpeech
      VStack(alignment: .leading, spacing: 6) {
        Text("Path C · MWDATSpeech On-Device ASR (Experimental)")
          .font(.caption.weight(.semibold))
        HStack(spacing: 10) {
          Button("Start Speech") {
            Task { await viewModel.startDATSpeech() }
          }
          .buttonStyle(.bordered)
          .disabled(!viewModel.datSessionConnected)

          Button("Stop Speech") {
            viewModel.stopDATSpeech()
          }
          .buttonStyle(.bordered)
        }
        Text("State: \(viewModel.datSpeechTelemetry.speechState) · Locale: \(viewModel.datSpeechTelemetry.localeIdentifier) · First: \(fmtMs(viewModel.datSpeechTelemetry.firstResultMs))")
          .font(.caption2.monospaced())
        if !viewModel.datSpeechTelemetry.latestTranscript.isEmpty {
          Text("Transcript: \(viewModel.datSpeechTelemetry.latestTranscript)")
            .font(.caption)
            .foregroundStyle(.green)
        }
        if let err = viewModel.datSpeechTelemetry.lastError {
          Text(err).font(.caption2).foregroundStyle(.red)
        }
      }
    }
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var privacyBannerCard: some View {
    VStack(alignment: .leading, spacing: 4) {
      Text("Privacy Guardrails Active")
        .font(.caption.weight(.bold))
      Text("• Capture LED hardware-enforced during DAT camera/PCM streams\n• Ephemeral 15s RAM-only replay buffer (0 bytes audio written to disk; zeroed on stop)\n• Zero face recognition · Zero cloud translation API spend ($0.00)")
        .font(.caption2)
        .foregroundStyle(.secondary)
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var exportCard: some View {
    VStack(alignment: .leading, spacing: 8) {
      Text("4. Export Results for agent/STATUS.md")
        .font(.subheadline.weight(.semibold))
      Button {
        viewModel.copyReportToClipboard()
        copiedBanner = true
      } label: {
        Label(copiedBanner ? "Copied Markdown Report" : "Copy Markdown Report", systemImage: "doc.on.doc")
          .frame(maxWidth: .infinity)
      }
      .buttonStyle(.borderedProminent)
    }
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var mockModeCard: some View {
    VStack(alignment: .leading, spacing: 8) {
      Text("Pre-Hardware Simulator (MockDeviceKit · .rayBanMetaOptics)")
        .font(.caption.weight(.semibold))
        .foregroundStyle(.secondary)
      HStack(spacing: 8) {
        Button("Pair Mock Blayzer") {
          viewModel.enableMockBlayzerOptics()
        }
        .buttonStyle(.bordered)

        Button("Sim Spanish") {
          viewModel.simulateMockSpanishSpeech()
        }
        .buttonStyle(.bordered)
        .disabled(!viewModel.isMockModeActive)

        Button("Disable Mock") {
          Task { await viewModel.disableMockBlayzer() }
        }
        .buttonStyle(.bordered)
        .disabled(!viewModel.isMockModeActive)
      }
      .font(.caption)
    }
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private var logCard: some View {
    VStack(alignment: .leading, spacing: 6) {
      Text("Event Log (\(viewModel.logs.count))")
        .font(.caption.weight(.semibold))
      ForEach(viewModel.logs.prefix(20)) { entry in
        Text("[\(entry.timestamp)] \(entry.message)")
          .font(.caption2.monospaced())
          .foregroundStyle(.secondary)
      }
    }
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding()
    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
  }

  private func fmtMs(_ value: Double?) -> String {
    guard let value else { return "—" }
    return String(format: "%.1f ms", value)
  }
}
