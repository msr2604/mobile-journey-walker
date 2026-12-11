"""Listen to one screen with the real TalkBack on the emulator.

TalkBack is turned on, its focus is moved forward one swipe at a time, and what it says at
each stop is read from the phone's log. Then TalkBack is put back the way it was.

Two things make this work (the same two mweb-talkover uses for web pages):

1. **Swipes.** While TalkBack is on it ignores `adb shell input`. The emulator's console
   drives its touch screen instead (`event mouse X Y 0 1`), and TalkBack takes that for a
   finger. A swipe is 8 small moves 40 ms apart: faster ones are dropped.
2. **Speech.** With TalkBack's log level set to Verbose (TalkBack settings > Advanced >
   Developer settings > Log output level), each spoken phrase is logged as
   `Actors: act() ... action=SPEAK text="..."`, the usage hint on its own line before it.

A listen only ever swipes right: it moves the focus and never activates anything, so it
cannot press a button. It works on an emulator only (the console is the emulator's).

Takes in:   an emulator (adb + its console), and how many stops to hear at most
Gives back: `Heard`: each stop's text and hint, and why the listen ended
Depends on: journey_core.heard, journey_core.errors
"""

import contextlib
import queue
import re
import socket
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from journey_core.errors import ConfigError, DeviceError
from journey_core.heard import CAME_BACK, NO_NEW_STOP, NOTHING_HEARD, STOP_LIMIT, Heard, Stop

from journey_walker.device.android.adb import Adb, AdbRunner

TALKBACK = "com.google.android.marvin.talkback"
SERVICE = f"{TALKBACK}/{TALKBACK}.TalkBackService"
TOKEN_FILE = Path.home() / ".emulator_console_auth_token"

SWIPE_STEPS = 8
STEP_SECONDS = 0.04
SWIPE_LENGTH = 0.23            # half a swipe, as a share of the screen's width
WAIT_SECONDS = 5.0             # the longest TalkBack gets to speak after a swipe (it took
#                                2.3 s on an emulator with a map on screen)
TICK_SECONDS = 0.25            # how often the log is looked at meanwhile
START_SECONDS = 4.0            # "TalkBack on", and its first focus
MAX_STOPS = 60
STUCK_SWIPES = 3               # swipes in a row with nothing new before the listen stops

_TEXT = re.compile(r' text="([^"]*)"')
_HINT = re.compile(r" hint= (.*?)  hint")


@dataclass(frozen=True)
class Phrase:
    text: str
    hint: bool = False


def parse_speech(line: str) -> list[Phrase]:
    """What one log line says TalkBack spoke: its text, its usage hint, or nothing."""
    if "Actors: act()" not in line or "action=SPEAK" not in line:
        return []
    said: list[Phrase] = []
    text = _TEXT.search(line)
    if text and text.group(1).strip():
        # TalkBack 17 says the usage hint as its own line, a moment after the item: no
        # event of its own, and a delay ("delayMs=400")
        late_hint = "eventId=null" in line and "delayMs=" in line
        said.append(Phrase(text.group(1).strip(), hint=late_hint))
    hint = _HINT.search(line)
    if hint and hint.group(1).strip() not in ("", "null"):
        said.append(Phrase(hint.group(1).strip(), hint=True))
    return said


class Speech(Protocol):
    def take(self) -> list[Phrase]:
        """Everything spoken since the last take, in the order it was spoken."""
        ...


class Fingers(Protocol):
    def swipe_right(self) -> None: ...


def listen(fingers: Fingers, speech: Speech, *, reader: str, max_stops: int = MAX_STOPS,
           wait: float = WAIT_SECONDS,
           sleep: Callable[[float], None] = time.sleep) -> Heard:
    """Swipe right until the focus comes back to the first stop, stops finding anything
    new, or `max_stops` were heard. TalkBack must already be on, and its start-up speech
    already taken."""
    stops: list[Stop] = []
    seen: set[str] = set()                    # by text: a hint may come late, or not
    stuck = 0
    anything = False
    for _ in range(max_stops + STUCK_SWIPES):
        fingers.swipe_right()
        said = _hear(speech, wait, sleep)
        anything = anything or bool(said)
        stop = _stop_of(said)
        if stop is None or stop.text in seen:
            # an earlier stop again: the focus went round (a scrolled list can bring it
            # back part way down, not to the first). The last stop again: it is stuck.
            if stop is not None and stop.text != stops[-1].text:
                return Heard(reader, "android", tuple(stops), CAME_BACK)
            stuck += 1
            if stuck >= STUCK_SWIPES:
                break
            continue
        stuck = 0
        stops.append(stop)
        seen.add(stop.text)
        if len(stops) >= max_stops:
            return Heard(reader, "android", tuple(stops), STOP_LIMIT)
    return Heard(reader, "android", tuple(stops), NO_NEW_STOP if anything else NOTHING_HEARD)


def _hear(speech: Speech, wait: float, sleep: Callable[[float], None]) -> list[Phrase]:
    """What one swipe made TalkBack say: wait until it speaks, then until it is quiet for
    a tick, and never longer than `wait`."""
    said: list[Phrase] = []
    waited = 0.0
    while waited < wait:
        sleep(TICK_SECONDS)
        waited += TICK_SECONDS
        more = speech.take()
        if more:
            said += more
        elif said:
            break
    return said


def _quiet(speech: Speech, sleep: Callable[[float], None], *, quiet: float = 1.5,
           most: float = 10.0) -> None:
    """Throw away what TalkBack says until it has been quiet for `quiet` seconds."""
    still = waited = 0.0
    while still < quiet and waited < most:
        sleep(TICK_SECONDS)
        waited += TICK_SECONDS
        still = 0.0 if speech.take() else still + TICK_SECONDS


def _stop_of(said: list[Phrase]) -> Stop | None:
    """One stop from what one swipe made TalkBack say: its texts joined, then its hint."""
    texts = [p.text for p in said if not p.hint]
    hints = [p.text for p in said if p.hint]
    if not texts:
        return None
    return Stop(". ".join(texts), hints[-1] if hints else "")


# ---- the real phone ------------------------------------------------------------------
class Console:
    """The emulator's console (telnet, port 5554 for emulator-5554): one finger on its
    touch screen."""

    def __init__(self, port: int, token_file: Path = TOKEN_FILE, timeout: float = 5) -> None:
        try:
            token = token_file.read_text(encoding="utf-8").strip()
        except OSError:
            raise ConfigError(f"{token_file} is missing: start the emulator once from the "
                              "Android SDK so it writes its console token") from None
        try:
            self._sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        except OSError as err:
            raise DeviceError(f"the emulator console on port {port} did not answer: {err}"
                              ) from None
        self._buffer = b""
        self._reply()                                  # the greeting
        self.command(f"auth {token}")

    def command(self, line: str) -> None:
        self._sock.sendall(f"{line}\n".encode())
        reply = self._reply()
        if reply.startswith("KO"):
            raise DeviceError(f"emulator console: {reply}")

    def touch(self, x: float, y: float, down: bool) -> None:
        self.command(f"event mouse {round(x)} {round(y)} 0 {1 if down else 0}")

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self._sock.close()

    def _reply(self) -> str:
        """The console's last line: OK, or KO and why."""
        while True:
            lines = self._buffer.decode(errors="ignore").splitlines()
            for i, line in enumerate(lines):
                if line.startswith(("OK", "KO")):
                    self._buffer = "\n".join(lines[i + 1:]).encode()
                    return line.strip()
            try:
                chunk = self._sock.recv(4096)
            except OSError as err:
                raise DeviceError(f"emulator console: {err}") from None
            if not chunk:
                raise DeviceError("the emulator console closed (did the emulator stop?)")
            self._buffer += chunk


class ConsoleFingers:
    """Swipes through the console, across the middle of the screen."""

    def __init__(self, console: Console, width: int, height: int,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._console = console
        self._x, self._y, self._d = width / 2, height / 2, width * SWIPE_LENGTH
        self._sleep = sleep

    def swipe_right(self) -> None:
        x0, x1 = self._x - self._d, self._x + self._d
        for i in range(SWIPE_STEPS + 1):
            self._console.touch(x0 + (x1 - x0) * i / SWIPE_STEPS, self._y, True)
            self._sleep(STEP_SECONDS)
        self._console.touch(x1, self._y, False)


class LogSpeech:
    """TalkBack's speech, read from the full logcat stream (a tag filter drops TalkBack
    17's lines). The usage hint is logged before its text but spoken after: it is held
    back until the text comes."""

    def __init__(self, adb: Adb, since: str) -> None:
        self._proc = adb.follow("logcat", "-T", since)
        self._lines: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        if self._proc.stdout is None:
            return
        for line in self._proc.stdout:
            if "talkback" in line.lower() or "Actors: act()" in line:
                self._lines.put(line)

    def take(self) -> list[Phrase]:
        said: list[Phrase] = []
        held: list[Phrase] = []
        for line in _drain(self._lines):
            for phrase in parse_speech(line):
                if phrase.hint:
                    held.append(phrase)
                else:
                    said.append(phrase)
                    said.extend(held)
                    held.clear()
        return said + held

    def close(self) -> None:
        self._proc.terminate()


def _drain(lines: "queue.Queue[str]") -> Iterator[str]:
    while True:
        try:
            yield lines.get_nowait()
        except queue.Empty:
            return


def talkback_version(adb: AdbRunner) -> str:
    """TalkBack's version on the phone, or "" when it is not installed."""
    found = re.search(r"versionName=(\S+)", adb.text("shell", "dumpsys", "package", TALKBACK))
    return found.group(1) if found else ""


def services(adb: AdbRunner) -> str:
    """The accessibility services that are on, as Android keeps them ("null" for none)."""
    return adb.text("shell", "settings", "get", "secure",
                    "enabled_accessibility_services").strip()


def set_services(adb: AdbRunner, value: str) -> None:
    """Put the list of accessibility services back exactly as `value` (from `services`)."""
    if value in ("", "null"):
        adb.text("shell", "settings", "delete", "secure", "enabled_accessibility_services")
        adb.text("shell", "settings", "put", "secure", "accessibility_enabled", "0")
    else:
        adb.text("shell", "settings", "put", "secure", "enabled_accessibility_services", value)
        adb.text("shell", "settings", "put", "secure", "accessibility_enabled", "1")


def with_talkback(value: str) -> str:
    """The services list with TalkBack added, the others left as they were."""
    others = [s for s in value.split(":") if s and s not in ("null", SERVICE)]
    return ":".join([*others, SERVICE])


def listen_on_emulator(adb: Adb, *, max_stops: int = MAX_STOPS,
                       sleep: Callable[[float], None] = time.sleep) -> Heard:
    """Turn TalkBack on, listen to the screen in front, and put TalkBack back as it was,
    whatever happens."""
    if not adb.serial.startswith("emulator-"):
        raise ConfigError(f"listening needs an emulator (got {adb.serial!r})")
    version = talkback_version(adb)
    if not version:
        raise ConfigError("TalkBack is not on this emulator: use a Google Play system image")
    size = re.search(r"(\d+)x(\d+)", adb.text("shell", "wm", "size"))
    if not size:
        raise DeviceError("could not read the screen size")
    width, height = int(size.group(1)), int(size.group(2))
    console = Console(int(adb.serial.split("-")[1]))
    before = services(adb)
    since = adb.text("shell", "date", "+%s.000").strip()
    speech = LogSpeech(adb, since)
    try:
        set_services(adb, with_talkback(before))
        sleep(START_SECONDS)
        _quiet(speech, sleep)                          # "TalkBack on", its first focus, and
        #                                                that focus's late hint
        return listen(ConsoleFingers(console, width, height, sleep), speech,
                      reader=f"TalkBack {version}", max_stops=max_stops, sleep=sleep)
    finally:
        speech.close()
        console.close()
        set_services(adb, before)
