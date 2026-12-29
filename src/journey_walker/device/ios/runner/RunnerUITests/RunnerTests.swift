import UIKit
import XCTest

/// The iOS half of the walker's simulator adapter (journey_walker.device.ios).
///
/// Only a UI test may read another app's screen and touch it, so this "test" is a loop: ask
/// the walker for a command, do it, send back the result. The walker decides everything;
/// this only reads the screen and performs raw input, as the Android adapter does with adb.
final class RunnerTests: XCTestCase {
    /// What went wrong in the command being run. A failed action (typing with nothing
    /// focused) is the walker's to handle: it is sent back, not recorded as a failed test,
    /// which would end the loop.
    nonisolated(unsafe) private var issue: String?

    override func record(_ issue: XCTIssue) {
        self.issue = issue.compactDescription
    }

    @MainActor
    func testBridge() throws {
        continueAfterFailure = true
        guard let base = ProcessInfo.processInfo.environment["WALKER_BRIDGE"] else {
            throw XCTSkip("Started by journey-walker, which sets TEST_RUNNER_WALKER_BRIDGE.")
        }
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        while true {
            let command = try Bridge.get("\(base)/command")
            var reply: [String: Any] = ["id": command["id"] as? Int ?? -1]
            issue = nil
            let op = command["op"] as? String ?? ""
            let bundle = command["bundle"] as? String ?? ""
            do {
                switch op {
                case "hello":
                    // the screen in points; the walker gets the scale from a screenshot
                    let frame = springboard.frame
                    reply["width"] = Double(frame.width)
                    reply["height"] = Double(frame.height)
                    // the phone's language (a real iPhone has no simctl to ask)
                    reply["language"] = Locale.preferredLanguages.first ?? ""
                case "voiceover":
                    // asked before every swipe of a listen: without VoiceOver the swipe is the app's
                    reply["voiceover"] = UIAccessibility.isVoiceOverRunning
                case "launch":
                    XCUIApplication(bundleIdentifier: bundle).launch()
                case "activate":
                    XCUIApplication(bundleIdentifier: bundle).activate()
                case "terminate":
                    XCUIApplication(bundleIdentifier: bundle).terminate()
                case "front":
                    let app = XCUIApplication(bundleIdentifier: bundle)
                    let front = whatIsInFront(alert: springboard.alerts.firstMatch.exists, app)
                    reply["front"] = front
                    reply["foreground"] = front == "app" ? bundle : "com.apple.springboard"
                case "state":
                    reply["state"] = XCUIApplication(bundleIdentifier: bundle).state.rawValue
                case "tree":
                    // An alert from the system (a permission prompt) is SpringBoard's, drawn
                    // over the app: then it is SpringBoard's screen that is in front.
                    let app = XCUIApplication(bundleIdentifier: bundle)
                    let alert = springboard.alerts.firstMatch
                    reply["front"] = whatIsInFront(alert: alert.exists, app)
                    if alert.exists {
                        reply["foreground"] = "com.apple.springboard"
                        reply["tree"] = try node(alert.snapshot())
                    } else {
                        let front = app.state == .runningForeground
                        reply["foreground"] = front ? bundle : "com.apple.springboard"
                        reply["tree"] = front ? try node(command["whole"] as? Bool ?? false
                                                         ? whole(app) : app.snapshot()) : nil
                        let keyboard = app.keyboards.firstMatch
                        if front && keyboard.exists { reply["keyboard"] = try node(keyboard.snapshot()) }
                    }
                case "tap":
                    point(springboard, command, "x", "y").tap()
                case "long_press":
                    point(springboard, command, "x", "y").press(forDuration: 1.0)
                case "swipe":
                    let seconds = max((command["ms"] as? Double ?? 400) / 1000, 0.05)
                    let dx = (command["x2"] as? Double ?? 0) - (command["x1"] as? Double ?? 0)
                    let dy = (command["y2"] as? Double ?? 0) - (command["y1"] as? Double ?? 0)
                    let speed = max((dx * dx + dy * dy).squareRoot() / seconds, 100)
                    point(springboard, command, "x1", "y1")
                        .press(forDuration: 0.05, thenDragTo: point(springboard, command, "x2", "y2"),
                               withVelocity: XCUIGestureVelocity(rawValue: speed),
                               thenHoldForDuration: 0.0)
                case "none":
                    continue // the long poll ran out with nothing to do: ask again
                case "type":
                    XCUIApplication(bundleIdentifier: bundle).typeText(command["text"] as? String ?? "")
                case "delete":
                    let count = command["count"] as? Int ?? 0
                    XCUIApplication(bundleIdentifier: bundle)
                        .typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: count))
                case "stop":
                    try Bridge.post("\(base)/result", reply)
                    return
                default:
                    reply["error"] = "unknown op \(op)"
                }
            } catch {
                reply["error"] = "\(error)"
            }
            if let issue, reply["error"] == nil { reply["error"] = issue }
            try Bridge.post("\(base)/result", reply)
        }
    }

    /// "alert": the system asks something. "app": the app under test is in front. "other":
    /// neither, so another app or the home screen is (iOS does not say which).
    @MainActor
    private func whatIsInFront(alert: Bool, _ app: XCUIApplication) -> String {
        alert ? "alert" : app.state == .runningForeground ? "app" : "other"
    }

    /// The app's screen with what a modal view hides. XCTest asks iOS to honour modal views,
    /// also one that is closed and past the edge; for this one reading it does not. There is
    /// no public way to ask: where XCTest has changed, this is the usual reading.
    @MainActor
    private func whole(_ app: XCUIApplication) throws -> XCUIElementSnapshot {
        let selector = NSSelectorFromString("defaultParameters")
        guard let reader = NSClassFromString("XCAXClient_iOS"),
              let method = class_getInstanceMethod(reader, selector) else {
            NSLog("journey-walker: XCTest cannot list what a modal view hides")
            return try app.snapshot()
        }
        typealias Defaults = @convention(c) (AnyObject, Selector) -> NSDictionary?
        let kept = method_getImplementation(method)
        let defaults = unsafeBitCast(kept, to: Defaults.self)
        let changed: @convention(block) (AnyObject) -> NSDictionary = { me in
            let all = NSMutableDictionary(dictionary: defaults(me, selector) ?? [:])
            all["snapshotKeyHonorModalViews"] = false
            return all
        }
        let block = imp_implementationWithBlock(changed)
        method_setImplementation(method, block)
        defer {
            method_setImplementation(method, kept)
            imp_removeBlock(block)
        }
        return try app.snapshot()
    }

    /// A point on the screen, in points from its top left, whatever app is in front.
    private func point(_ root: XCUIApplication, _ command: [String: Any], _ x: String,
                       _ y: String) -> XCUICoordinate {
        root.coordinate(withNormalizedOffset: .zero).withOffset(
            CGVector(dx: command[x] as? Double ?? 0, dy: command[y] as? Double ?? 0))
    }

    /// One element and everything under it, as plain data. The type is sent as its number;
    /// the walker names it (journey_walker.device.ios.tree).
    private func node(_ s: XCUIElementSnapshot) throws -> [String: Any] {
        var out: [String: Any] = [
            "type": s.elementType.rawValue,
            "frame": [s.frame.origin.x, s.frame.origin.y, s.frame.size.width, s.frame.size.height],
        ]
        if !s.identifier.isEmpty { out["id"] = s.identifier }
        if !s.label.isEmpty { out["label"] = s.label }
        if let value = s.value { out["value"] = "\(value)" }
        if let placeholder = s.placeholderValue, !placeholder.isEmpty { out["placeholder"] = placeholder }
        if !s.isEnabled { out["enabled"] = false }
        if s.isSelected { out["selected"] = true }
        if s.hasFocus { out["focus"] = true }
        let children = try s.children.map { try node($0) }
        if !children.isEmpty { out["children"] = children }
        return out
    }
}

/// Blocking HTTP helpers. The test body runs on the main actor; URLSession calls back on its own queue.
enum Bridge {
    static func get(_ url: String) throws -> [String: Any] {
        var request = URLRequest(url: URL(string: url)!)
        request.timeoutInterval = 3600 // long poll: wait for the next command
        return try send(request)
    }

    static func post(_ url: String, _ body: [String: Any]) throws {
        var request = URLRequest(url: URL(string: url)!)
        request.httpMethod = "POST"
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        request.setValue("application/json", forHTTPHeaderField: "content-type")
        _ = try send(request)
    }

    private static func send(_ request: URLRequest) throws -> [String: Any] {
        let done = DispatchSemaphore(value: 0)
        nonisolated(unsafe) var result: Result<Data, Error> = .failure(URLError(.unknown))
        URLSession.shared.dataTask(with: request) { data, _, error in
            result = error.map { .failure($0) } ?? .success(data ?? Data())
            done.signal()
        }.resume()
        done.wait()
        let data = try result.get()
        return (try? JSONSerialization.jsonObject(with: data) as? [String: Any]) ?? [:]
    }
}
