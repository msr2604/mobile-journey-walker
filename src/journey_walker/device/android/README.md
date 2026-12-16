# device/android

An Android emulator driven through `adb`, behind `journey_walker.device.Device`.

| Item | What |
|---|---|
| **Takes in** | one running emulator (a physical phone is refused; `allow_physical=True` is for the adapter's own tests) |
| **Gives back** | the screen as elements, the app's screens in front, input, settings set and put back |
| **Depends on** | `journey_walker.device`, `journey_core.screen`, `journey_core.errors`, `journey_core.platform`; optional `uiautomator2` (`fast`) |

A look with a screenshot takes a second, compressed dump too. What the app keeps from
screen readers (a closed side menu) is missing there, and is marked `hidden`: the guard
still judges it, and a screen reader check can leave it out. When that dump fails or is slow
twice, it is not asked for again in the walk, and nothing is marked. A quick look, as while
a screen settles, never takes it.

Nothing is installed. `fast` pushes one helper to `/data/local/tmp` and removes it.

## 🧩 Use it in code

```python
from journey_walker.device.android import AndroidDevice
from journey_walker.device.android.settings import applied
from journey_walker.device.conditions import DARK

phone = AndroidDevice()
with applied(phone, DARK):        # dark mode for a moment, then back
    screen = phone.observe()
phone.close()
```

## 📂 Inside

| File | Job |
|---|---|
| `adb.py` | run one adb command; pick the one emulator |
| `device.py` | `AndroidDevice`: look, input, snapshots, the emulator lock |
| `reader.py`, `uitree.py` | the screen's XML, as elements named the way TalkBack reads them |
| `showing.py` | the activity and fragments in front |
| `appdata.py` | the app's permissions; `pm clear` |
| `settings.py` | text size, theme, language; `applied` puts them back |
