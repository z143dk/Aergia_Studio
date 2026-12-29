import MWDATCore
import SwiftUI

@main
struct WayfarerTongueProbeApp: App {
  @State private var viewModel: DATProbeViewModel

  init() {
    var configured = false
    var configError: String?
    do {
      try Wearables.configure()
      configured = true
    } catch {
      configError = error.localizedDescription
    }
    let vm = DATProbeViewModel(
      wearables: Wearables.shared,
      sdkConfigured: configured,
      sdkConfigError: configError
    )
    self._viewModel = State(wrappedValue: vm)
  }

  var body: some Scene {
    WindowGroup {
      ProbeDashboardView(viewModel: viewModel)
        .onOpenURL { url in
          Task {
            await viewModel.handleIncomingURL(url)
          }
        }
    }
  }
}
