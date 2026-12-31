import ExpoModulesCore
import UIKit

public final class FavbreadShareModule: Module {
  public func definition() -> ModuleDefinition {
    Name("FavbreadShare")
    // The page offers the story size only to an app that takes it.
    Constants(["story": true])
    AsyncFunction("share") { (encoded: [String], promise: Promise) in
      guard (1...10).contains(encoded.count),
            encoded.reduce(0, { $0 + $1.utf8.count }) <= 5_500_000 else {
        promise.resolve("failed")
        return
      }
      var images = [UIImage]()
      for page in encoded {
        guard let data = Data(base64Encoded: page), data.starts(with: [0xff, 0xd8, 0xff]),
              let image = UIImage(data: data), image.size.width == 1080, [1350, 1920].contains(image.size.height) else {
          promise.resolve("failed")
          return
        }
        images.append(image)
      }
      guard UIApplication.shared.applicationState == .active,
            let host = self.appContext?.utilities?.currentViewController(),
            let view = host.viewIfLoaded, view.window != nil, host.presentedViewController == nil else {
        promise.resolve("failed")
        return
      }
      let sheet = UIActivityViewController(activityItems: images, applicationActivities: nil)
      if let popover = sheet.popoverPresentationController {
        popover.sourceView = view
        popover.sourceRect = CGRect(x: view.bounds.midX, y: view.bounds.midY, width: 1, height: 1)
        popover.permittedArrowDirections = []
      }
      sheet.completionWithItemsHandler = { _, completed, _, error in
        promise.resolve(error != nil ? "failed" : (completed ? "opened" : "cancelled"))
      }
      host.present(sheet, animated: true)
    }.runOnQueue(.main)
  }
}
