# device/ios

Not yet. An iOS simulator adapter would go here, behind the same interface as
[`android/`](../android/README.md) ([`port.py`](../port.py)). Today `--platform ios` stops
at once.

| Item | What |
|---|---|
| **Takes in** | (would) a booted iOS simulator |
| **Gives back** | (would) what `Device` promises: elements, screens in front, input |
| **Depends on** | (would) `journey_walker.device`, `journey_core.screen`, `journey_core.errors`, `journey_core.platform` |

| It would need | Job |
|---|---|
| a screen reader | the accessibility tree as `Element`s |
| a "showing" reader | the app's screens in front |
| settings | each `Condition`, and back |

Steps: [CONTRIBUTING.md](../../../../CONTRIBUTING.md).
