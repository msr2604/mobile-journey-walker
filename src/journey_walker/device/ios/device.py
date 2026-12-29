"""One iOS simulator, driven for a walk: what `Device` and a walk's phone need. And a real
iPhone, for listening only.

Looking and touching go through the runner (a UI test on the phone, in ios/) by way of
the bridge; the app itself, the screenshot and the settings go through simctl. Positions
are in pixels, as the screenshot is; the runner works in points (pixels / scale).

A person's own iPhone is never walked. Every journey starts from a reset app, and on an
iPhone a reset means removing the app with all its data; nor can it be read whether the
phone is signed in. So it is refused here, as soon as it is found, before the runner is
built or anything is pressed. Only `listen` takes one (`to_listen`): it reads the screen
and swipes while VoiceOver is on, and every other command is refused (LISTENING).
"""

import contextlib
import fcntl
import os
import plistlib
import re
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO

from journey_core.errors import ConfigError, DeviceError, NotRestoredError
from journey_core.screen import Element, Observation

from journey_walker.device.ios import devicectl, simctl, tree
from journey_walker.device.ios.bridge import Bridge

CLAIMS = Path.home() / ".journey" / "devices"
CACHE = Path.home() / ".cache" / "journey-walker" / "ios-runner"
PHONE_CACHE = Path.home() / ".cache" / "journey-walker" / "ios-runner-iphone"
KEPT = Path.home() / ".cache" / "journey-walker" / "kept-apps"   # while an app is reset
NO_IPHONE_WALKS = ("{name} is a real iPhone, and walking on a person's own iPhone is switched "
                   "off: every journey starts from a reset app, and resetting it there would "
                   "delete the app's data. Walk on a simulator instead (boot one, or name it "
                   "with --serial)")
# what the runner may be asked on a real iPhone: to look, and to swipe for VoiceOver
LISTENING = frozenset({"hello", "voiceover", "tree", "front", "state", "swipe", "stop"})
NOT_ON_IPHONE = ("is set on a simulator only: on a real iPhone it is the phone owner's "
                 "setting, and is left alone")
PROJECT = Path(__file__).resolve().parent / "runner" / "Runner.xcodeproj"
SPRINGBOARD = "com.apple.springboard"
# Who is in front when it is neither the app under test nor an alert of the system: iOS does
# not say which app it is (Safari, Mail, the home screen). No package has this name, so the
# guard takes it for what it is, another app.
OUTSIDE = "another app"
RUNNING_FOREGROUND = 4               # XCUIApplication.State.runningForeground
START_S = 300                        # the runner may take this long to start
BOOT_SETTLE_S = 30                   # a runner started right after boot dies (Mach -308)
LAUNCH_SETTLE_S = 2.0
BACK_FROM = 0.005                    # an edge swipe starts this far in (share of the width)
# The text size a condition sets is Android's `font_scale` (journey_walker.device.android.
# settings); on iOS it is the preferred content size. Each size's body text, over the
# default ("large", 17 pt), is its scale: the largest text Android has (200%) is iOS's
# accessibility-large (33 pt).
TEXT_SCALE = ("system", "font_scale")
CONTENT_SIZES = {"extra-small": 14, "small": 15, "medium": 16, "large": 17,
                 "extra-large": 19, "extra-extra-large": 21, "extra-extra-extra-large": 23,
                 "accessibility-medium": 28, "accessibility-large": 33,
                 "accessibility-extra-large": 40, "accessibility-extra-extra-large": 47,
                 "accessibility-extra-extra-extra-large": 53}
DEFAULT_SIZE = "large"


def text_scale(size: str) -> str:
    """A content size as Android's font scale: "accessibility-large" -> "1.94"; "" for the
    default size, or one this table does not know."""
    points = CONTENT_SIZES.get(size)
    return "" if points is None or size == DEFAULT_SIZE else f"{points / 17:.2f}"


def content_size(scale: str) -> str:
    """The content size nearest a font scale ("2.0" -> "accessibility-large"); "" (not
    set) is the default size."""
    if not scale:
        return DEFAULT_SIZE
    try:
        want = float(scale) * CONTENT_SIZES[DEFAULT_SIZE]
    except ValueError:
        raise DeviceError(f"{scale!r} is not a text scale") from None
    return min(CONTENT_SIZES, key=lambda size: abs(CONTENT_SIZES[size] - want))


def parse_languages(out: str) -> str:
    """The first of `defaults read -g AppleLanguages`: '(\\n "en-US"\\n)' -> "en-US"."""
    m = re.search(r'"?([A-Za-z]{2,3}(?:[-_][A-Za-z0-9]+)*)"?\s*[,)]', out)
    return m.group(1) if m else ""


class _Reader:
    """What a run record names as the screen reader."""

    name = "xcuitest"

    def close(self) -> None:
        pass


class IOSDevice:
    def __init__(self, bundle: str, serial: str = "", sim: simctl.SimRunner | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic,
                 bridge: Bridge | None = None,
                 ctl: devicectl.CtlRunner | None = None, to_listen: bool = False) -> None:
        """`serial`: the simulator's name or UDID (default: the one that is booted). A real
        iPhone is taken only with `to_listen`; without it ConfigError says why not."""
        self._sim = sim or simctl.Simctl()
        self._ctl: devicectl.CtlRunner | None = None          # set for a real iPhone only
        self.iphone: devicectl.Iphone | None = None
        try:
            udid, self._state = simctl.find_udid(self._sim, serial)
        except ConfigError:
            if not serial:
                raise
            self._ctl = ctl or devicectl.DeviceCtl()
            self.iphone = devicectl.find_iphone(self._ctl, serial)
            if self.iphone is None:
                raise ConfigError(f"no simulator or connected iPhone is called {serial!r}; "
                                  "name one by its name or UDID") from None
            if not to_listen:
                raise ConfigError(NO_IPHONE_WALKS.format(
                    name=self.iphone.name or serial)) from None
            udid, self._state = self.iphone.udid, "Booted"
            self._ctl.udid = udid
        self._sim.udid = udid
        self.serial = udid
        self.bundle = bundle                 # the app under test: what the runner reads
        self._sleep = sleep
        self._clock = clock
        self._bridge = bridge
        self._runner: simctl.Runner | None = None
        self._claim: IO[str] | None = None
        self._scale = 3.0
        self._size = (0, 0)                  # pixels
        self._language = ""                  # the phone's, as the runner said it
        self.reader = _Reader()

    # ---- start and end -------------------------------------------------------------
    def claim(self) -> None:
        """Take this simulator for one walk (a lock per UDID), boot it if needed, and start
        the runner. Raises ConfigError when another walk drives it."""
        if self._claim is not None:
            return
        CLAIMS.mkdir(parents=True, exist_ok=True)
        handle = (CLAIMS / f"{self.serial}.lock").open("w", encoding="utf-8")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise ConfigError(f"{self.serial} is being driven by another journey "
                              "process; wait for it or name another with --serial") from None
        self._claim = handle
        if self._state != "Booted" and self.iphone is None:
            self._sim.text("boot", "{udid}", timeout=180)
            self._sim.text("bootstatus", "{udid}", "-b", timeout=300)
            self._sleep(BOOT_SETTLE_S)
        if self._bridge is None:
            self._start_runner()
        hello = self._bridge.send("hello", timeout=START_S)          # type: ignore[union-attr]
        # the shorter side of each: the phone may be held sideways for one of them
        width = min(float(hello.get(side) or 0) for side in ("width", "height"))
        self._language = str(hello.get("language") or "")
        png = self.screenshot()                              # a PNG's header has its size
        self._size = (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big"))
        if width <= 0 or min(self._size) <= 0:
            raise DeviceError("could not read the phone's screen size")
        self._scale = min(self._size) / width

    def _start_runner(self) -> None:
        given = os.environ.get("WALKER_IOS_XCTESTRUN")
        if self.iphone is None and given:
            run_file = Path(given)
        elif not PROJECT.exists():
            raise ConfigError("the iOS runner's project was not found; set "
                              "WALKER_IOS_XCTESTRUN to its .xctestrun file")
        elif self.iphone is not None:
            run_file = simctl.cached_runner(PROJECT, PHONE_CACHE, "*iphoneos*.xctestrun",
                                            devicectl.build_runner)
        else:
            run_file = simctl.cached_runner(PROJECT, CACHE, "*.xctestrun",
                                            simctl.build_runner)
        # a real iPhone reaches the Mac only through the cable's tunnel (devicectl.py)
        self._bridge = Bridge(devicectl.mac_end(self.iphone.tunnel)) \
            if self.iphone is not None else Bridge()
        log = CACHE / "logs" / f"runner-{self.serial}.log"
        self._runner = simctl.start_runner(run_file, self.serial, self._bridge.url, log)
        deadline = self._clock() + START_S
        while not self._bridge.seen.is_set():
            if not self._runner.alive():
                raise DeviceError(f"the iOS runner ended before it started; see {log}")
            if self._clock() > deadline:
                raise DeviceError(f"the iOS runner did not start in {START_S} s; see {log}")
            self._sleep(1)

    def close(self) -> None:
        if self._bridge is not None:
            with contextlib.suppress(DeviceError):
                self._bridge.send("stop", timeout=10)
        if self._runner is not None:
            self._runner.stop()
            self._runner = None
        if self._bridge is not None:
            self._bridge.close()
            self._bridge = None
        if self._claim is not None:
            fcntl.flock(self._claim, fcntl.LOCK_UN)
            self._claim.close()
            self._claim = None

    def _send(self, op: str, timeout: float = 120, bundle: str = "",
              **extra: object) -> dict[str, object]:
        if self._bridge is None:
            raise DeviceError("the iOS runner is not started (claim the phone first)")
        if self.iphone is not None and op not in LISTENING:
            raise DeviceError(f"{op!r} is never done on a real iPhone: it is only listened to")
        return self._bridge.send(op, timeout=timeout, bundle=bundle or self.bundle, **extra)

    # ---- looking -------------------------------------------------------------------
    def observe(self, screenshot: bool = True) -> Observation:
        reply = self._send("tree", timeout=90)
        foreground = self._in_front(reply)
        if foreground == self.bundle and tree.shows_nothing(
                reply.get("tree")):                              # type: ignore[arg-type]
            # behind a modal view that is open the page stays out of the list: it cannot be
            # touched. Only a closed one, off the screen, leaves a list with nothing on it
            reply = self._send("tree", timeout=90, whole=True)
            foreground = self._in_front(reply)
        keyboard = reply.get("keyboard")
        shown = reply.get("tree")
        if isinstance(shown, dict):
            self._turn(shown)
        elements = tree.parse(shown, foreground, self._scale,  # type: ignore[arg-type]
                              keyboard=isinstance(keyboard, dict))
        top = tree.pixels(keyboard.get("frame") or [], self._scale)[1] \
            if isinstance(keyboard, dict) else 0
        overlays = (Element(index=0, cls="Keyboard", desc="keyboard", package="keyboard",
                            bounds=(0, top, self._size[0], self._size[1])),) if top else ()
        return Observation(png=self.screenshot() if screenshot else b"",
                           elements=tuple(elements), foreground=foreground, size=self._size,
                           keyboard=bool(top), keyboard_top=top,
                           units_per_pixel=self.units_per_pixel(), overlays=overlays)

    def _turn(self, shown: dict[str, object]) -> None:
        """The screen's size as the app has it now: a journey may turn the phone, and then
        the two sides are swapped. Told by the app's own frame; an alert's says nothing."""
        if tree.kind_of(shown) != "Application":
            return
        _, _, w, h = tree.pixels(shown.get("frame") or [], self._scale)  # type: ignore[arg-type]
        wide, high = self._size
        if w > 0 and h > 0 and (w > h) != (wide > high):
            self._size = (high, wide)

    def screenshot(self) -> bytes:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "screen.png"
            if self._ctl is not None:
                self._ctl.run("device", "capture", "screenshot", "--device", "{udid}",
                              "--destination", str(path), "--quiet", timeout=60)
            else:
                self._sim.text("io", "{udid}", "screenshot", "--type=png", str(path),
                               timeout=30)
            png = path.read_bytes() if path.exists() else b""
        if not png.startswith(b"\x89PNG"):
            raise DeviceError("the phone returned no screenshot")
        return png

    def foreground(self) -> str:
        return self._in_front(self._send("front", timeout=30))

    def _in_front(self, reply: dict[str, object]) -> str:
        """Who is in front, from the runner's answer: the app under test, SpringBoard when
        an alert of the system is up, else OUTSIDE. The runner names SpringBoard for both of
        the last two; what tells them apart is its `front`. A runner built before it said
        that is known by what it does say: it reads the elements of an alert, and none of
        another app."""
        name = str(reply.get("foreground") or "")
        front = reply.get("front")
        if front is None and name == SPRINGBOARD and self.bundle != SPRINGBOARD:
            alert = reply.get("tree") if "tree" in reply else (
                self._send("state", timeout=30).get("state") == RUNNING_FOREGROUND)
            front = "alert" if alert else "other"
        return OUTSIDE if front == "other" else name

    def voiceover_on(self) -> bool:
        """VoiceOver runs on the phone, as iOS tells the runner. DeviceError when it does not
        say: that is never taken for a yes."""
        said = self._send("voiceover", timeout=30).get("voiceover")
        if not isinstance(said, bool):
            raise DeviceError("the iOS runner did not say whether VoiceOver is on")
        return said

    def showing(self, package: str) -> tuple[str, ...]:
        return ()                            # iOS does not name the screens in front

    def screen_size(self) -> tuple[int, int]:
        return self._size

    def units_per_pixel(self) -> float | None:
        return 1 / self._scale if self._scale else None

    # ---- input (pixels in, points to the runner) -----------------------------------
    def _pt(self, v: int) -> float:
        return v / self._scale

    def _on_glass(self, x: int, y: int) -> None:
        """A touch starts on the screen, whichever way the phone is held, or is not made: iOS
        takes one at the edge for a gesture of its own."""
        long, short = max(self._size), min(self._size)
        if short > 0 and not (0 <= min(x, y) < short and max(x, y) < long):
            raise DeviceError(f"the point {x},{y} is not on the screen: nothing was touched")

    def tap(self, x: int, y: int) -> None:
        self._on_glass(x, y)
        self._send("tap", x=self._pt(x), y=self._pt(y))

    def long_press(self, x: int, y: int) -> None:
        self._on_glass(x, y)
        self._send("long_press", x=self._pt(x), y=self._pt(y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 400) -> None:
        self._on_glass(x1, y1)
        self._send("swipe", x1=self._pt(x1), y1=self._pt(y1), x2=self._pt(x2),
                   y2=self._pt(y2), ms=float(ms))

    def type_text(self, text: str) -> None:
        self._send("type", text=text)

    def clear_text(self, chars: int) -> None:
        if chars > 0:
            self._send("delete", count=chars)

    def press_back(self) -> None:
        """iOS has no back key: the swipe from the left edge most screens go back with. Only
        ever made in the app under test: from another app the way back is to bring ours to
        the front, as a swipe there would be an action in that app. An alert of the system
        has no way back: it is answered."""
        front = self.foreground()
        if front == SPRINGBOARD:
            raise DeviceError("an alert of the system is in front, and back does not close "
                              "it: answer it")
        if front != self.bundle:
            self.launch(self.bundle)
            return
        w, h = self._size
        self.swipe(max(1, round(w * BACK_FROM)), h // 2, round(w * 0.7), h // 2, ms=300)

    def press_enter(self) -> None:
        self._send("type", text="\n")

    def hide_keyboard(self) -> bool:
        return False                         # no sure way; the guard keeps off the keys

    # ---- the app -------------------------------------------------------------------
    def launch(self, package: str) -> None:
        self._send("activate", bundle=package)
        self._sleep(LAUNCH_SETTLE_S)

    def stop(self, package: str) -> None:
        self._send("terminate", bundle=package)

    def _iphone_app(self, package: str) -> dict[str, object] | None:
        """What devicectl says of an app on the real iPhone (None when it is not there)."""
        if self._ctl is None:
            return None
        found = self._ctl.json("device", "info", "apps", "--device", "{udid}",
                               "--bundle-id", package, "--include-default-apps") or {}
        apps = found.get("apps") or []
        return apps[0] if apps else None

    def installed(self, package: str) -> bool:
        if self._ctl is not None:
            return self._iphone_app(package) is not None
        try:
            self._sim.text("get_app_container", "{udid}", package, timeout=30)
        except DeviceError:
            return False
        return True

    def app_version(self, package: str) -> str:
        if self._ctl is not None:
            with contextlib.suppress(DeviceError):
                return str((self._iphone_app(package) or {}).get("version") or "")
            return ""
        try:
            app = Path(self._sim.text("get_app_container", "{udid}", package).strip())
            info = plistlib.loads((app / "Info.plist").read_bytes())
        except (DeviceError, OSError, plistlib.InvalidFileException):
            return ""
        return str(info.get("CFBundleShortVersionString") or "")

    def granted_permissions(self, package: str) -> tuple[str, ...]:
        return ()

    def clear_app_data(self, package: str, grant: tuple[str, ...] = ()) -> None:
        """The app as freshly installed: its own bundle kept aside, the app removed (its
        data with it) and installed again, its privacy answers reset. Only the app under
        test, and only after the guard said so (journey_walker.walk). The kept bundle may be
        the only one there is, so it is removed only once the app is seen to be back; when
        it is not, NotRestoredError says where the bundle is."""
        if self.iphone is not None:
            raise ConfigError(NO_IPHONE_WALKS.format(name=self.iphone.name or self.serial))
        app = Path(self._sim.text("get_app_container", "{udid}", package).strip())
        mine = KEPT / self.serial
        shutil.rmtree(mine, ignore_errors=True)      # of an app that is installed now
        kept = mine / app.name
        shutil.copytree(app, kept, symlinks=True)
        self._sim.text("uninstall", "{udid}", package, timeout=120)
        why = "it is not there"
        try:
            self._sim.text("install", "{udid}", str(kept), timeout=300)
        except DeviceError as err:
            why = str(err)
        if not self.installed(package):
            raise NotRestoredError(
                f"{package} was removed to clear its data and could not be installed again "
                f"({why}). Its bundle is kept: xcrun simctl install {self.serial} '{kept}'")
        shutil.rmtree(mine, ignore_errors=True)
        with contextlib.suppress(DeviceError):
            self._sim.text("privacy", "{udid}", "reset", "all", package)

    def accounts(self) -> tuple[str, ...]:
        """() on a simulator: it is signed in to nothing unless someone signs it in. On a
        real iPhone it cannot be told, which is not the same as "none"."""
        if self.iphone is not None:
            raise DeviceError("iOS does not say whether a real iPhone is signed in")
        return ()

    def load_snapshot(self, name: str) -> None:
        raise ConfigError("iOS simulators have no snapshots here; walk without --snapshot")

    # ---- settings ------------------------------------------------------------------
    # Only the text size: the one Android setting a condition names that iOS has
    # (TEXT_SCALE). Apps that follow Dynamic Type draw again at once, as on Android.
    def get_setting(self, namespace: str, key: str) -> str:
        if (namespace, key) != TEXT_SCALE or self.iphone is not None:
            return ""
        return text_scale(self._sim.text("ui", "{udid}", "content_size").strip())

    def put_setting(self, namespace: str, key: str, value: str) -> None:
        if (namespace, key) != TEXT_SCALE:
            raise DeviceError(f"iOS has no setting {namespace}/{key}")
        if self.iphone is not None:
            raise DeviceError(f"the text size {NOT_ON_IPHONE}")
        self._sim.text("ui", "{udid}", "content_size", content_size(value))

    def night_mode(self) -> str:
        if self.iphone is not None:
            return ""
        out = self._sim.text("ui", "{udid}", "appearance").strip()
        return {"dark": "yes", "light": "no"}.get(out, "")

    def set_night_mode(self, value: str) -> None:
        theme = {"yes": "dark", "no": "light"}.get(value)
        if theme and self.iphone is not None:
            raise DeviceError(f"dark mode {NOT_ON_IPHONE}")
        if theme:
            self._sim.text("ui", "{udid}", "appearance", theme)

    def phone_language(self) -> str:
        if self.iphone is not None:
            return self._language
        try:
            out = self._sim.text("spawn", "{udid}", "defaults", "read", "-g",
                                 "AppleLanguages")
        except DeviceError:
            return ""
        return parse_languages(out)

    def app_language(self, package: str) -> str | None:
        return None

    def set_app_language(self, package: str, tags: str) -> None:
        pass
