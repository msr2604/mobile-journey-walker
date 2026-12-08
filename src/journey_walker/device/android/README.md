# device/android

An Android emulator driven through `adb`, behind `journey_walker.device.Device`. Nothing is
installed on the device; the optional `fast` extra pushes one helper file to its temp
folder and removes it again.

| Item | What |
|---|---|
| **Takes in** | one running emulator (a physical phone is refused; `allow_physical=True` exists for the adapter's own tests and is never set by the walker) |
| **Gives back** | the screen as `journey_core.screen` elements, the app's code screens in front as names, raw input, the walk's settings set and put back |
| **Depends on** | `journey_walker.device` (the port and the conditions), `journey_core.screen`, `journey_core.errors`, `journey_core.platform` (the Android profile: which classes scroll); optionally `uiautomator2` (the `fast` extra) |

## Use it alone

```python
from journey_walker.device.android import AndroidDevice
from journey_walker.device.android.settings import applied
from journey_walker.device.conditions import DARK

phone = AndroidDevice()
with applied(phone, DARK):              # dark mode for a moment, then back as it was
    screen = phone.observe()
phone.close()
```

## Inside

| File | Takes in | Gives back |
|---|---|---|
| `adb.py` | adb's location, a serial | `Adb`: one command run for one device; the one emulator to drive |
| `device.py` | an `Adb` | `AndroidDevice`: looking, input, the app, snapshots, the claim on the emulator; the density, read once from `wm density` (an override wins): dp per pixel is 160 / dpi |
| `reader.py` | an `Adb` | the screen's UiAutomator XML: `uiautomator dump`, or the faster helper |
| `uitree.py` | UiAutomator XML | a flat list of `Element`s, named as TalkBack would read them |
| `showing.py` | `dumpsys activity top` | the resumed activity and the fragments really visible |
| `appdata.py` | a package | the runtime permissions it holds (`dumpsys package`); its data cleared (`pm clear`) and those granted again |
| `settings.py` | a `Condition` | `settings put`, `cmd uimode`, `cmd locale`; `applied` puts them back; `not_english` |
