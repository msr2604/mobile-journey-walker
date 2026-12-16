"""Listen to one screen with the real VoiceOver on a real iPhone.

This needs a real iPhone, named, with VoiceOver and its Caption Panel already on (Settings >
Accessibility > VoiceOver > Caption Panel): the walker does not turn VoiceOver on, and
leaves it as it was. (Xcode 27 can drive VoiceOver on a simulator, XCUIVoiceOverService;
this tool does not use it yet.) Then:

1. **Swipes.** While VoiceOver is on, the runner's quick swipe right is VoiceOver's own
   "next item" gesture, as a finger's would be. While it is off, the same swipe is an action
   in the app (a message swiped away), on a person's own phone. So the phone is asked
   before every swipe whether VoiceOver runs, and when it does not say yes, nothing is
   swiped. Text at the bottom of the screen proves nothing: the app may draw it.
2. **Speech.** The Caption Panel shows what VoiceOver says, on one line at the bottom of
   the screen. It is read from each screenshot with the Mac's own text recognition
   (runner/Caption/CaptionText.swift, built once). It can show a phrase a second late,
   so each stop waits for it to change; a long phrase scrolls through it in pieces, and
   the longest piece is kept.

What this cannot hear: the Caption Panel is one line, so a long phrase is cut short; the
item and its hint come as one phrase; and two stops that say the same words in a row are
heard as one. A listen only ever swipes right: it moves the focus and never activates
anything.

Takes in:   an IOSDevice on a real iPhone (claimed), how many stops to hear at most
Gives back: `Heard`: each stop's words, and why the listen ended
Depends on: journey_walker.device.listening (the listen loop), journey_core.heard
"""

import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from journey_core.errors import ConfigError, DeviceError
from journey_core.heard import Heard, Stop

from journey_walker.device.ios.simctl import find_xcrun
from journey_walker.device.listening import MAX_STOPS, Phrase, listen, quiet

SOURCE = Path(__file__).resolve().parent / "runner" / "Caption" / "CaptionText.swift"
TOOL = Path.home() / ".cache" / "journey-walker" / "caption-text"
PART = 0.04                     # the share of the screen, from the bottom, the panel is in
SWIPE_MS = 100                  # quick: VoiceOver takes it for a flick, not a drag
TURN_ON = ("turn VoiceOver on, and its Caption Panel (Settings > Accessibility > VoiceOver > "
           "Caption Panel)")
WAIT_SECONDS = 1.5              # each look takes a screenshot (about a second) as well


class Phone(Protocol):
    serial: str

    def voiceover_on(self) -> bool: ...
    def screenshot(self) -> bytes: ...
    def screen_size(self) -> tuple[int, int]: ...
    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 400) -> None: ...


def caption_tool(source: Path = SOURCE, tool: Path = TOOL) -> Path:
    """The caption reader, built from its source when it is missing or older."""
    if tool.exists() and tool.stat().st_mtime >= source.stat().st_mtime:
        return tool
    tool.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([find_xcrun(), "swiftc", "-O", str(source), "-o", str(tool)],
                          capture_output=True, timeout=300, check=False)
    if done.returncode or not tool.exists():
        raise DeviceError("the caption reader did not build: "
                          + done.stderr.decode(errors="ignore")[-300:])
    return tool


def caption_of(png: bytes, tool: Path) -> str:
    """The Caption Panel's words in a screenshot ("" when it shows none)."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "screen.png"
        path.write_bytes(png)
        done = subprocess.run([str(tool), str(path), str(PART)], capture_output=True,
                              timeout=30, check=False)
    return done.stdout.decode(errors="ignore").strip() if not done.returncode else ""


class CaptionSpeech:
    """What VoiceOver said since the last look: the panel's words, when they changed."""

    def __init__(self, phone: Phone, read: Callable[[bytes], str]) -> None:
        self._phone = phone
        self._read = read
        self._last = ""

    def take(self) -> list[Phrase]:
        words = self._read(self._phone.screenshot())
        if not words or words == self._last:
            return []
        self._last = words
        return [Phrase(words)]


def longest(said: list[Phrase]) -> Stop | None:
    """One stop from what the panel showed after one swipe. A long phrase scrolls through
    the panel, so it is shown in pieces: the longest piece is kept."""
    texts = [p.text for p in said if p.text]
    return Stop(max(texts, key=len)) if texts else None


class Flick:
    """VoiceOver's "next item": a quick swipe right across the middle of the screen, made
    only while the phone says that VoiceOver is on."""

    def __init__(self, phone: Phone) -> None:
        self._phone = phone

    def swipe_right(self) -> None:
        if not self._phone.voiceover_on():
            raise ConfigError(f"VoiceOver is off on {self._phone.serial}, so nothing was "
                              f"swiped: {TURN_ON}")
        w, h = self._phone.screen_size()
        self._phone.swipe(w // 4, h // 2, w * 3 // 4, h // 2, ms=SWIPE_MS)


def listen_on_iphone(phone: Phone, *, reader: str = "VoiceOver",
                     max_stops: int = MAX_STOPS,
                     read: Callable[[bytes], str] | None = None,
                     sleep: Callable[[float], None] = time.sleep) -> Heard:
    """Listen to the screen in front of the iPhone. VoiceOver and its Caption Panel must
    be on: when nothing at all is shown, ConfigError says how to turn them on."""
    if read is None:
        tool = caption_tool()
        read = lambda png: caption_of(png, tool)       # noqa: E731
    if not read(phone.screenshot()):
        Flick(phone).swipe_right()                 # the panel shows only once a thing
        sleep(WAIT_SECONDS)                        # is said
        if not read(phone.screenshot()):
            raise ConfigError(f"no VoiceOver caption is shown on {phone.serial}: {TURN_ON}")
    speech = CaptionSpeech(phone, read)
    quiet(speech, sleep)                          # the phrase on show now is not a stop
    return listen(Flick(phone), speech, reader=reader, platform="ios",
                  max_stops=max_stops, wait=WAIT_SECONDS, stop_of=longest, sleep=sleep)
