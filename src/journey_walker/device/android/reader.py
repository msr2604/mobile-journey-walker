"""How the screen's element tree is read. Two ways, one interface.

- `DumpReader`: `uiautomator dump` through adb. Needs nothing installed anywhere, and is
  slow: every read starts a process on the device and waits for the screen to go idle.
- `HelperReader`: the uiautomator2 helper. It keeps one accessibility connection open on
  the device, so a read takes a fraction of the time. It needs the optional `uiautomator2`
  package on this machine and pushes one helper file to the device's temp folder, which
  `close()` removes again.

`best_reader` picks the helper when the package is installed and falls back to the dump
otherwise.

Each can also give the screen as Android leaves it to a screen reader (`heard`): a
*compressed* dump, without what the app marked as not important for accessibility (a closed
side menu, the page behind a panel). It is an extra: it is never tried twice, and after
`HEARD_MISSES` answers that failed or were slow it is not asked for again in this walk.

If the helper stops answering mid-run (an emulator snapshot load kills it), the
reader reconnects once and then hands over to the dump reader for good: a slower run beats
a dead one.
"""

import importlib
import importlib.util
import logging
import time
from collections.abc import Callable
from typing import Any, Protocol

from journey_core.errors import DeviceError

from journey_walker.device.android.adb import AdbRunner

log = logging.getLogger(__name__)

DUMP_PATH = "/sdcard/journey_window.xml"
DUMP_TRIES = 3
# The helper stops at 50 levels unless told: a deeply nested screen (React Native, Compose)
# would lose its innermost controls, and the guard cannot judge what is not in the tree.
MAX_DEPTH = 500
HELPER_FILES = ("/data/local/tmp/u2.jar", "/data/local/tmp/u2")


HEARD_SECONDS = 10.0         # the longest a compressed dump may take
HEARD_MISSES = 2             # ...and how many may fail, or take that long, in one walk


class TreeReader(Protocol):
    name: str

    def tree(self) -> str:
        """The screen as UiAutomator XML, or "" when it could not be read."""
        ...

    def heard(self) -> str:
        """The same screen without what is kept from screen readers, as XML. "" when it
        could not be read, or is not asked for any more: then nothing is known about it."""
        ...

    def close(self) -> None: ...


class _Extra:
    """The compressed dump, asked for once each time and given up on when it does not pay:
    a walk is never stopped, and not much slowed, by it."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._misses = 0

    def ask(self, read: Callable[[], str]) -> str:
        if self._misses >= HEARD_MISSES:
            return ""
        began = self._clock()
        try:
            xml = read()
        except Exception as err:             # whatever it was, the walk goes on without it
            log.debug("the compressed dump failed: %s", err)
            xml = ""
        if not xml or self._clock() - began >= HEARD_SECONDS:
            self._misses += 1
            if self._misses == HEARD_MISSES:
                log.info("compressed dumps are not asked for any more in this walk")
        return xml


class DumpReader:
    name = "uiautomator dump"

    def __init__(self, adb: AdbRunner, sleep: Callable[[float], None],
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._adb = adb
        self._sleep = sleep
        self._extra = _Extra(clock)

    def tree(self) -> str:
        """`uiautomator dump` can fail ("could not get idle state") and still exit 0, so
        the old file is removed first and a failed dump is retried, never reused."""
        for _ in range(DUMP_TRIES):
            self._adb.text("shell", "rm", "-f", DUMP_PATH)
            try:
                out = self._adb.text("shell", "uiautomator", "dump", DUMP_PATH, timeout=40)
            except DeviceError:
                out = ""
            if "dumped to" in out or "hierarchy" in out.lower() or "hierchary" in out:
                return self._adb.text("exec-out", "cat", DUMP_PATH)
            self._sleep(0.5)
        return ""                         # an animated screen: the screenshot still shows it

    def heard(self) -> str:
        return self._extra.ask(self._compressed)

    def _compressed(self) -> str:
        self._adb.text("shell", "rm", "-f", DUMP_PATH)
        out = self._adb.text("shell", "uiautomator", "dump", "--compressed", DUMP_PATH,
                             timeout=HEARD_SECONDS)
        if "dumped to" not in out:
            return ""
        return self._adb.text("exec-out", "cat", DUMP_PATH)

    def close(self) -> None:
        """Leave nothing behind: the last dump is the app's screen, text and all."""
        try:
            self._adb.text("shell", "rm", "-f", DUMP_PATH)
        except DeviceError as err:
            log.debug("removing the last screen dump: %s", err)


class HelperReader:
    name = "uiautomator2 helper"

    def __init__(self, adb: AdbRunner, fallback: TreeReader,
                 connect: Callable[[str], Any] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._adb = adb
        self._fallback = fallback
        self._connect = connect or _connect
        self._helper: Any = None
        self._gave_up = False
        self._extra = _Extra(clock)
        self._had: tuple[str, ...] | None = None     # helper files on the device before us

    def tree(self) -> str:
        if self._gave_up:
            return self._fallback.tree()
        for attempt in (1, 2):
            try:
                if self._helper is None:
                    if self._had is None:
                        self._had = self._present()
                    self._helper = self._connect(self._adb.serial)
                xml = self._helper.dump_hierarchy(compressed=False, max_depth=MAX_DEPTH)
                if isinstance(xml, str) and xml.strip():
                    return xml
                raise DeviceError("the helper returned an empty screen")
            except Exception as err:
                log.warning("screen helper failed (try %d): %s", attempt, err)
                self._helper = None          # reconnect once: a snapshot load kills it
        log.warning("screen helper is gone; reading with %s from now on", self._fallback.name)
        self._gave_up = True
        self.name = self._fallback.name
        return self._fallback.tree()

    def heard(self) -> str:
        if self._gave_up:
            return self._fallback.heard()
        if self._helper is None:                 # `tree` connects it, not this
            return ""
        return self._extra.ask(self._compressed)

    def _compressed(self) -> str:
        xml = self._helper.dump_hierarchy(compressed=True, max_depth=MAX_DEPTH)
        return xml if isinstance(xml, str) else ""

    def close(self) -> None:
        """Stop the helper and remove what it put on the device."""
        if self._helper is not None:
            try:
                self._helper.stop_uiautomator()
            except Exception as err:
                log.debug("stopping the screen helper: %s", err)
            self._helper = None
        # only what this walk put there: a helper someone installed before stays
        ours = tuple(f for f in HELPER_FILES if f not in (self._had or ()))
        try:
            if self._had is not None and ours:
                self._adb.text("shell", "rm", "-rf", *ours)
        except DeviceError as err:
            log.debug("removing the screen helper's files: %s", err)
        self._fallback.close()

    def _present(self) -> tuple[str, ...]:
        """The helper files already on the device. When that cannot be read, all of them
        are taken to be someone's own, so none is removed."""
        script = "; ".join(f'[ -e "{f}" ] && echo "{f}"' for f in HELPER_FILES) + "; true"
        try:
            out = self._adb.text("shell", script)
        except DeviceError:
            return HELPER_FILES
        return tuple(f for f in HELPER_FILES if f in out.split())


def helper_available() -> bool:
    return importlib.util.find_spec("uiautomator2") is not None


def _connect(serial: str) -> Any:
    return importlib.import_module("uiautomator2").connect(serial)


def best_reader(adb: AdbRunner, sleep: Callable[[float], None]) -> TreeReader:
    dump = DumpReader(adb, sleep)
    return HelperReader(adb, dump) if helper_available() else dump
