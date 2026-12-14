# device/ios

Drives one iOS **simulator**, behind the same interface as
[`android/`](../android/README.md) ([`port.py`](../port.py)). Simulators only: it taps for
real.

| Item | What |
|---|---|
| **Takes in** | a simulator (booted, or booted here), with the app installed |
| **Gives back** | what `Device` promises: elements, who is in front, input |
| **Depends on** | `journey_walker.device`, `journey_core.screen`, `journey_core.errors` |
| **Needs** | Xcode (xcrun, simctl, xcodebuild) |

Only a UI test may read another app's screen and touch it. So a small UI test, the
**runner** ([`ios/`](../../../../ios) at the top of the repo), runs on the simulator in a
loop: it asks the walker for a command over HTTP, does it, and sends back the answer. The
walker decides everything; the runner only reads the screen and does raw input, as adb does
on Android.

| File | Job |
|---|---|
| `device.py` | `IOSDevice`: claim the simulator, start the runner, look, touch, reset the app |
| `bridge.py` | the local HTTP server the runner long-polls (`GET /command`, `POST /result`) |
| `tree.py` | the runner's element tree (points) as `Element`s (pixels, as the screenshot is) |
| `simctl.py` | the only file that starts programs: `xcrun simctl` and `xcodebuild` |

How iOS differs, and what is done about it:

| Android | iOS here |
|---|---|
| a back key | the swipe from the left edge (an app's own Back button is on screen too) |
| clear the app's data | the app's bundle kept aside, the app removed and installed again |
| emulator snapshots | none: every journey starts from a fresh install |
| "clickable" in the tree | taken from the kind: buttons, cells, links, switches, tabs, fields |
| the screens in front (`showing`) | not known: `()` |
| hide the keyboard | not done: the keyboard is an overlay, and the guard keeps off it |

The runner is built once into `~/.cache/journey-walker/ios-runner` (or set
`WALKER_IOS_XCTESTRUN` to a built `.xctestrun`). Apps built for the simulator without
signing lose their app-group folder and may crash at start; sign them for the simulator
with their own entitlements (`codesign --force --sign - --entitlements …`).
