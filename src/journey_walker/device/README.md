# device

The phone, behind a small interface: read the screen, touch it.

| Item | What |
|---|---|
| **Takes in** | an Android emulator (through `adb`) or an iOS simulator (through Xcode) |
| **Gives back** | plain data: the screen (screenshot and elements), the app's screens in front, input |
| **Uses a model** | no |
| **Depends on** | `journey_core.screen`, `journey_core.errors`; Android also `journey_core.platform` |

## 🧩 Use it in code

```python
from journey_walker.device.android import AndroidDevice

phone = AndroidDevice()        # the only emulator; a physical phone is refused
screen = phone.observe()       # screenshot + elements, as a screen reader gets them
phone.close()
```

## 📂 Inside

| File | Job |
|---|---|
| `port.py` | `Device`: `observe`, `tap`, `swipe`, `type_text`, `press_back`... `Phone`: that, plus the app's data, snapshots and settings |
| `conditions.py` | settings by meaning: text size, theme, app language |
| [`android/`](android/README.md) | `AndroidDevice`, through adb |
| [`ios/`](ios/README.md) | `IOSDevice`, through `simctl` and a small UI test |

Only the executor calls the touch methods, after the guard. Adding a platform:
[CONTRIBUTING.md](../../../CONTRIBUTING.md).
