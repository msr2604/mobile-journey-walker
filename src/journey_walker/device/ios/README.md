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
**runner** ([`runner/`](runner), shipped inside the package), runs on the simulator in a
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
`WALKER_IOS_XCTESTRUN` to a built `.xctestrun`).

## Preparing an app

An app from the App Store does not run on the simulator: build it from its source.

1. **Build it for the simulator**, without signing:

   ```bash
   xcodebuild build -scheme App -destination 'generic/platform=iOS Simulator' \
     -derivedDataPath build CODE_SIGNING_ALLOWED=NO
   ```

   If `-sdk iphonesimulator` fails on a project, leave it out and keep the
   `generic/platform=iOS Simulator` destination.
2. **Give it back its app groups.** A build without signing has no entitlements. An app
   that keeps its data in an app-group folder (most apps with a widget or a share
   extension) then crashes at start. Its log names a missing container or a nil URL.
   List the groups from the project's `.entitlements` file, put them in a file like the
   one below, and sign the build for the simulator with it:

   ```xml
   <plist version="1.0"><dict>
   <key>com.apple.security.application-groups</key>
   <array><string>group.org.example.app</string></array>
   </dict></plist>
   ```

   ```bash
   codesign --force --sign - --entitlements app.entitlements build/…/App.app
   ```
3. **Install it and open it once by hand** (`xcrun simctl install booted App.app`, then
   `xcrun simctl launch booted BUNDLE_ID`). A walk can only find out the app crashes;
   it cannot fix it.

What a walk cannot set up shows as `partial` journeys, not as faults in the app:

- **Location is denied**, as every permission is. A map or "nearby" app opens on the
  middle of its region, which may be sea or countryside. The model is told to search an
  address or zoom in over a city.
- **No accounts on the simulator**: no Mail account to write feedback with, no Apple
  Watch, no Siri, no home-screen widgets.
- **Every journey starts from a fresh install**, so the app's first-launch pages come
  every time. One page the guard refuses there stops every journey: walk one journey
  first and read how it ended.
