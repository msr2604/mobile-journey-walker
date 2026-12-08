# device/ios

Empty on purpose. An adapter that drives an iOS simulator would go here, next to
[`android/`](../android/README.md), behind the same interface
([`port.py`](../port.py)).

| Item | What |
|---|---|
| **Takes in** | (would) a booted iOS simulator |
| **Gives back** | (would) what `Device` promises: the screen as elements, the code screens in front, the few inputs a walk needs |
| **Depends on** | (would) `journey_walker.device`, `journey_core.screen`, `journey_core.errors`, `journey_core.platform` (the iOS profile) |

What it would need to bring, each in its own file like the Android adapter:

- a way to read the screen's accessibility tree and turn it into `journey_core.screen.Element`s
- the names of the app's code screens in front, as plain names
- how to put the simulator under each `journey_walker.device.conditions.Condition` (text size,
  dark mode, one app's language) and back again

Nothing outside `device/` would change, except `journey_walker/walk.py` picking it for iOS.
The steps are in [CONTRIBUTING.md](../../../../CONTRIBUTING.md).

Flutter and React Native apps need no adapter of their own: on a simulator they are iOS
apps, and their accessibility tree is read the same way.
