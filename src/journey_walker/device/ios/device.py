"""One iOS simulator, driven for a walk: what `Device` and a walk's phone need.

Looking and touching go through the runner (a UI test on the simulator, in ios/) by way of
the bridge; the app itself, the screenshot and the settings go through simctl. Positions
are in pixels, as the screenshot is; the runner works in points (pixels / scale).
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

from journey_core.errors import ConfigError, DeviceError
from journey_core.screen import Element, Observation

from journey_walker.device.ios import simctl, tree
from journey_walker.device.ios.bridge import Bridge

CLAIMS = Path.home() / ".journey" / "devices"
CACHE = Path.home() / ".cache" / "journey-walker" / "ios-runner"
PROJECT = Path(__file__).resolve().parent / "runner" / "Runner.xcodeproj"
SPRINGBOARD = "com.apple.springboard"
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
                 bridge: Bridge | None = None) -> None:
        self._sim = sim or simctl.Simctl()
        udid, self._state = simctl.find_udid(self._sim, serial)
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
            raise ConfigError(f"simulator {self.serial} is being driven by another journey "
                              "process; wait for it or name another with --serial") from None
        self._claim = handle
        if self._state != "Booted":
            self._sim.text("boot", "{udid}", timeout=180)
            self._sim.text("bootstatus", "{udid}", "-b", timeout=300)
            self._sleep(BOOT_SETTLE_S)
        if self._bridge is None:
            self._start_runner()
        hello = self._bridge.send("hello", timeout=START_S)          # type: ignore[union-attr]
        width = float(hello.get("width") or 0)
        png = self.screenshot()
        pixels_wide = int.from_bytes(png[16:20], "big")      # the PNG header's width
        if width <= 0 or pixels_wide <= 0:
            raise DeviceError("could not read the simulator's screen size")
        self._scale = pixels_wide / width
        self._size = (pixels_wide, int.from_bytes(png[20:24], "big"))

    def _start_runner(self) -> None:
        xctestrun = os.environ.get("WALKER_IOS_XCTESTRUN")
        if xctestrun:
            run_file = Path(xctestrun)
        else:
            found = sorted((CACHE / "Build" / "Products").glob("*.xctestrun"))
            if found:
                run_file = found[-1]
            elif PROJECT.exists():
                run_file = simctl.build_runner(PROJECT, CACHE, CACHE / "build.log")
            else:
                raise ConfigError("the iOS runner is not built and its project was not "
                                  "found; set WALKER_IOS_XCTESTRUN to its .xctestrun file")
        self._bridge = Bridge()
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
            raise DeviceError("the iOS runner is not started (claim the simulator first)")
        return self._bridge.send(op, timeout=timeout, bundle=bundle or self.bundle, **extra)

    # ---- looking -------------------------------------------------------------------
    def observe(self, screenshot: bool = True) -> Observation:
        reply = self._send("tree", timeout=90)
        foreground = str(reply.get("foreground") or "")
        elements = tree.parse(reply.get("tree"), foreground, self._scale)  # type: ignore[arg-type]
        keyboard = reply.get("keyboard")
        top = tree.pixels(keyboard.get("frame") or [], self._scale)[1] \
            if isinstance(keyboard, dict) else 0
        overlays = (Element(index=0, cls="Keyboard", desc="keyboard", package="keyboard",
                            bounds=(0, top, self._size[0], self._size[1])),) if top else ()
        return Observation(png=self.screenshot() if screenshot else b"",
                           elements=tuple(elements), foreground=foreground, size=self._size,
                           keyboard=bool(top), keyboard_top=top,
                           units_per_pixel=self.units_per_pixel(), overlays=overlays)

    def screenshot(self) -> bytes:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "screen.png"
            self._sim.text("io", "{udid}", "screenshot", "--type=png", str(path), timeout=30)
            png = path.read_bytes() if path.exists() else b""
        if not png.startswith(b"\x89PNG"):
            raise DeviceError("the simulator returned no screenshot")
        return png

    def foreground(self) -> str:
        return str(self._send("front", timeout=30).get("foreground") or "")

    def showing(self, package: str) -> tuple[str, ...]:
        return ()                            # iOS does not name the screens in front

    def screen_size(self) -> tuple[int, int]:
        return self._size

    def units_per_pixel(self) -> float | None:
        return 1 / self._scale if self._scale else None

    # ---- input (pixels in, points to the runner) -----------------------------------
    def _pt(self, v: int) -> float:
        return v / self._scale

    def tap(self, x: int, y: int) -> None:
        self._send("tap", x=self._pt(x), y=self._pt(y))

    def long_press(self, x: int, y: int) -> None:
        self._send("long_press", x=self._pt(x), y=self._pt(y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 400) -> None:
        self._send("swipe", x1=self._pt(x1), y1=self._pt(y1), x2=self._pt(x2),
                   y2=self._pt(y2), ms=float(ms))

    def type_text(self, text: str) -> None:
        self._send("type", text=text)

    def clear_text(self, chars: int) -> None:
        if chars > 0:
            self._send("delete", count=chars)

    def press_back(self) -> None:
        """iOS has no back key: the swipe from the left edge most screens go back with."""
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

    def installed(self, package: str) -> bool:
        try:
            self._sim.text("get_app_container", "{udid}", package, timeout=30)
        except DeviceError:
            return False
        return True

    def app_version(self, package: str) -> str:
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
        test, and only after the guard said so (journey_walker.walk)."""
        app = Path(self._sim.text("get_app_container", "{udid}", package).strip())
        with tempfile.TemporaryDirectory() as folder:
            kept = Path(folder) / app.name
            shutil.copytree(app, kept, symlinks=True)
            self._sim.text("uninstall", "{udid}", package, timeout=120)
            self._sim.text("install", "{udid}", str(kept), timeout=300)
        with contextlib.suppress(DeviceError):
            self._sim.text("privacy", "{udid}", "reset", "all", package)

    def accounts(self) -> tuple[str, ...]:
        return ()                            # a simulator has no accounts walks can read

    def load_snapshot(self, name: str) -> None:
        raise ConfigError("iOS simulators have no snapshots here; walk without --snapshot")

    # ---- settings ------------------------------------------------------------------
    # Only the text size: the one Android setting a condition names that iOS has
    # (TEXT_SCALE). Apps that follow Dynamic Type draw again at once, as on Android.
    def get_setting(self, namespace: str, key: str) -> str:
        if (namespace, key) != TEXT_SCALE:
            return ""
        return text_scale(self._sim.text("ui", "{udid}", "content_size").strip())

    def put_setting(self, namespace: str, key: str, value: str) -> None:
        if (namespace, key) != TEXT_SCALE:
            raise DeviceError(f"iOS has no setting {namespace}/{key}")
        self._sim.text("ui", "{udid}", "content_size", content_size(value))

    def night_mode(self) -> str:
        out = self._sim.text("ui", "{udid}", "appearance").strip()
        return {"dark": "yes", "light": "no"}.get(out, "")

    def set_night_mode(self, value: str) -> None:
        theme = {"yes": "dark", "no": "light"}.get(value)
        if theme:
            self._sim.text("ui", "{udid}", "appearance", theme)

    def phone_language(self) -> str:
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
