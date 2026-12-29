import Foundation
import MWDATCore
import SwiftUI

@main
struct WayfarerTongueProbeApp: App {
  @State private var viewModel: DATProbeViewModel?
  private let configError: String?

  init() {
    do {
      try Wearables.configure()
      let vm = DATProbeViewModel(
        wearables: Wearables.shared,
        sdkConfigured: true,
        sdkConfigError: nil
      )
      self._viewModel = State(wrappedValue: vm)
      self.configError = nil
    } catch {
      let msg = "Wearables.configure() failed: \(error) (\(error.localizedDescription))"
      NSLog("[WayfarerTongueProbe] \(msg)")
      self._viewModel = State(wrappedValue: nil)
      self.configError = msg
    }
  }

  var body: some Scene {
    WindowGroup {
      if let viewModel {
        ProbeDashboardView(viewModel: viewModel)
          .onOpenURL { url in
            Task {
              await viewModel.handleIncomingURL(url)
            }
          }
      } else {
        VStack(alignment: .leading, spacing: 12) {
          Text("Wayfarer Tongue · DAT Configuration Error")
            .font(.headline)
            .foregroundStyle(.red)
          Text(configError ?? "Unknown Wearables.configure() error")
            .font(.caption.monospaced())
            .textSelection(.enabled)
          Text("Verify Info.plist MWDAT keys (AppLinkURLScheme, MetaAppID, ClientToken, TeamID) and CFBundleURLSchemes.")
            .font(.caption)
            .foregroundStyle(.secondary)
        }
        .padding()
      }
    }
  }
}
