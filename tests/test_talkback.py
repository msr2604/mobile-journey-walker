"""Listening with the real TalkBack, with a fake phone: what it hears, when it stops, and
that TalkBack is always put back as it was."""

import io
import json
from typing import Any

import pytest
from journey_core.errors import ConfigError, DeviceError
from journey_core.heard import CAME_BACK, NO_NEW_STOP, NOTHING_HEARD, STOP_LIMIT, Heard, Stop

from journey_walker import cli
from journey_walker.device.android import talkback
from journey_walker.device.android.talkback import (
    SERVICE,
    LogSpeech,
    Phrase,
    listen,
    parse_speech,
    with_talkback,
)
from journey_walker.listen import told

LINE = ('12-10 22:01:02.345 D talkback: Actors: act() eventId=7 action=SPEAK '
        'text="Search Wikipedia, Button"  hint= null  hintSpeakOptions')
HINT = ('12-10 22:01:02.340 D talkback: Actors: act() eventId=7 action=SPEAK text=""  '
        'hint= Double-tap to activate  hintSpeakOptions')


def test_a_log_line_gives_what_was_spoken() -> None:
    assert parse_speech(LINE) == [Phrase("Search Wikipedia, Button")]
    assert parse_speech(HINT) == [Phrase("Double-tap to activate", hint=True)]
    assert parse_speech("D talkback: Pipeline: something else") == []


class Screen:
    """A screen reader on a fake screen: each swipe moves the focus to the next stop and
    says it; after the last stop it does what `at_end` says."""

    def __init__(self, stops: list[str], at_end: str = "wrap") -> None:
        self.stops, self.at_end, self.at, self.swipes = stops, at_end, -1, 0
        self.said: list[Phrase] = []

    def swipe_right(self) -> None:
        self.swipes += 1
        if self.at + 1 < len(self.stops):
            self.at += 1
        elif self.at_end == "wrap":
            self.at = 0
        elif self.at_end == "silent":
            return
        self.said = [Phrase(self.stops[self.at]), Phrase("Double-tap to activate", hint=True)]

    def take(self) -> list[Phrase]:
        said, self.said = self.said, []
        return said


def hear(screen: Screen, **kw: Any) -> Heard:
    return listen(screen, screen, reader="TalkBack 17", sleep=lambda s: None, **kw)


def test_the_focus_coming_back_round_means_the_whole_screen_was_heard() -> None:
    heard = hear(Screen(["Search", "Explore", "Saved"]))
    assert heard.ended == CAME_BACK
    assert heard.whole
    assert [s.text for s in heard.stops] == ["Search", "Explore", "Saved"]
    assert heard.stops[0].hint == "Double-tap to activate"


@pytest.mark.parametrize("at_end", ["stay", "silent"])
def test_a_focus_that_moves_nowhere_new_ends_the_listen(at_end: str) -> None:
    screen = Screen(["Search", "Explore"], at_end=at_end)
    heard = hear(screen)
    assert heard.ended == NO_NEW_STOP
    assert not heard.whole
    assert [s.text for s in heard.stops] == ["Search", "Explore"]
    assert screen.swipes == 5                          # two stops, then three that moved nowhere


def test_a_long_screen_stops_at_the_limit_and_says_so() -> None:
    heard = hear(Screen([f"item {n}" for n in range(100)]), max_stops=5)
    assert heard.ended == STOP_LIMIT
    assert len(heard.stops) == 5


def test_a_reader_that_says_nothing_is_told_apart_from_an_empty_screen() -> None:
    heard = hear(Screen([], at_end="silent"))
    assert heard.ended == NOTHING_HEARD
    assert heard.stops == ()
    assert "Verbose" in told(heard)


class FakeProc:
    def __init__(self, lines: list[str]) -> None:
        self.stdout = io.StringIO("".join(f"{line}\n" for line in lines))
        self.stopped = False

    def terminate(self) -> None:
        self.stopped = True


class LogAdb:
    def __init__(self, lines: list[str]) -> None:
        self.proc = FakeProc(lines)

    def follow(self, *args: str) -> FakeProc:
        assert args[0] == "logcat"
        return self.proc


def test_the_hint_logged_before_its_text_is_spoken_after_it() -> None:
    adb = LogAdb([HINT, "D other: noise", LINE])
    speech = LogSpeech(adb, "0.000")                    # type: ignore[arg-type]
    for _ in range(100):                                # the reader thread is quick
        said = speech.take()
        if said:
            break
    assert said == [Phrase("Search Wikipedia, Button"),
                    Phrase("Double-tap to activate", hint=True)]
    speech.close()
    assert adb.proc.stopped


def test_talkback_is_added_and_the_other_services_are_kept() -> None:
    assert with_talkback("null") == SERVICE
    assert with_talkback("a/b:c/d") == f"a/b:c/d:{SERVICE}"
    assert with_talkback(f"a/b:{SERVICE}") == f"a/b:{SERVICE}"


class PhoneAdb:
    """adb on a fake emulator: answers the questions a listen asks, and records settings."""

    def __init__(self, serial: str = "emulator-5554", services: str = "x/y",
                 accessibility: str | None = None) -> None:
        self.serial, self.services = serial, services
        self.accessibility = BOUND if accessibility is None else accessibility
        self.puts: list[str] = []

    def text(self, *args: str, timeout: float = 30) -> str:
        if args[:3] == ("shell", "dumpsys", "package"):
            return "versionName=17.0.0"
        if args[:3] == ("shell", "dumpsys", "accessibility"):
            return self.accessibility
        if args[:2] == ("shell", "wm"):
            return "Physical size: 1080x2400"
        if args[:2] == ("shell", "date"):
            return "100.000"
        if args[:4] == ("shell", "settings", "get", "secure"):
            return self.services
        if args[:3] == ("shell", "settings", "put") and args[4] == \
                "enabled_accessibility_services":
            self.services = args[5]
            self.puts.append(args[5])
        if args[:3] == ("shell", "settings", "delete"):
            self.services = "null"
        return ""

    def follow(self, *args: str) -> FakeProc:
        return FakeProc([])


class FakeConsole:
    def __init__(self, port: int) -> None:
        self.port = port

    def touch(self, x: float, y: float, down: bool) -> None:
        raise DeviceError("the emulator console closed")

    def close(self) -> None:
        pass


def test_talkback_is_put_back_as_it_was_even_when_the_listen_fails(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(talkback, "Console", FakeConsole)
    adb = PhoneAdb(services="x/y")
    with pytest.raises(DeviceError):
        talkback.listen_on_emulator(adb, sleep=lambda s: None)   # type: ignore[arg-type]
    assert adb.puts == [f"x/y:{SERVICE}", "x/y"]          # on for the listen, then as before
    assert adb.services == "x/y"


def test_a_phone_with_nothing_on_gets_nothing_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(talkback, "Console", FakeConsole)
    adb = PhoneAdb(services="null")
    with pytest.raises(DeviceError):
        talkback.listen_on_emulator(adb, sleep=lambda s: None)   # type: ignore[arg-type]
    assert adb.services == "null"


def test_listening_needs_an_emulator() -> None:
    with pytest.raises(ConfigError, match="emulator"):
        talkback.listen_on_emulator(PhoneAdb(serial="R58M123"))  # type: ignore[arg-type]


def test_the_command_prints_the_stops_and_writes_the_json(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    heard = Heard("TalkBack 17", "android", (Stop("Search", "Double-tap to activate"),),
                  CAME_BACK)
    monkeypatch.setattr(cli, "listen_here", lambda serial, most, platform: heard)
    out = io.StringIO()
    assert cli.main(["listen", "--out", str(tmp_path / "heard.json")], out=out) == 0
    assert "1  Search. Double-tap to activate" in out.getvalue()
    assert "went round" in out.getvalue() or "came back round" in out.getvalue()
    assert json.loads((tmp_path / "heard.json").read_text())["ended"] == CAME_BACK


def test_the_late_hint_line_is_a_hint() -> None:
    late = ('12-11 08:43:42.298 D talkback: Actors: act() eventId=null part=Part= delayMs=400  '
            'interruptGroup=0  speech= action=SPEAK  text="Double-tap to activate"  options= '
            'queueMode=QUEUE    hint= null  hintSpeakOptions= null')
    assert parse_speech(late) == [Phrase("Double-tap to activate", hint=True)]


def test_a_scrolled_list_that_comes_back_part_way_down_may_not_be_the_whole_screen() -> None:
    class Scrolled(Screen):
        """After the last stop the focus comes back to the third, as a scrolled list
        does on a real phone."""

        def swipe_right(self) -> None:
            super().swipe_right()
            if self.at == 0 and self.swipes > 1:
                self.at = 2
                self.said = [Phrase(self.stops[2])]

    heard = hear(Scrolled(["Search", "Network", "Apps", "Battery"]))
    assert heard.ended == NO_NEW_STOP
    assert not heard.whole
    assert "may not be the whole screen" in told(heard)
    assert [s.text for s in heard.stops] == ["Search", "Network", "Apps", "Battery"]


CONTACTS = ["Contacts, Heading", "Alice", "Delete, Button", "Bob", "Delete, Button", "Carol",
            "Delete, Button", "Send, Button"]


def test_a_name_heard_twice_does_not_end_the_listen() -> None:
    """Four of eight stops were heard, and the listen said it had heard every one."""
    heard = hear(Screen(CONTACTS))
    assert [s.text for s in heard.stops] == CONTACTS
    assert heard.ended == CAME_BACK
    ends = hear(Screen(CONTACTS[:-1], at_end="silent"))      # its last stop is a repeat too
    assert [s.text for s in ends.stops] == CONTACTS[:-1]
    assert ends.ended == NO_NEW_STOP


def test_rows_that_all_say_the_same_are_not_taken_for_a_whole_screen() -> None:
    rows = ["Play, Button", "Delete, Button"] * 30
    heard = hear(Screen([*rows, "Send, Button"]))
    assert heard.ended == NO_NEW_STOP
    assert not heard.whole


# ---- nothing is swiped without TalkBack ------------------------------------------------
BOUND = ("User state[\n     attributes:{id=0, touchExplorationEnabled=true}\n"
         "     Bound services:{Service[label=TalkBack, feedbackType[FEEDBACK_SPOKEN]]}\n"
         f"     Enabled services:{{{{{SERVICE}}}}}\n     Binding services:{{}}\n")


@pytest.mark.parametrize("says", [
    "",
    BOUND.replace("touchExplorationEnabled=true", "touchExplorationEnabled=false"),
    BOUND.replace("Service[label=TalkBack, feedbackType[FEEDBACK_SPOKEN]]", ""),
])
def test_nothing_is_swiped_while_android_does_not_say_talkback_runs(
        monkeypatch: pytest.MonkeyPatch, says: str) -> None:
    touched: list[float] = []

    class Touched(FakeConsole):
        def touch(self, x: float, y: float, down: bool) -> None:
            touched.append(x)

    monkeypatch.setattr(talkback, "Console", Touched)
    adb = PhoneAdb(services="x/y", accessibility=says)
    with pytest.raises(DeviceError, match="nothing was swiped"):
        talkback.listen_on_emulator(adb, sleep=lambda s: None)   # type: ignore[arg-type]
    assert touched == []
    assert adb.services == "x/y"


def test_a_talkback_that_stops_half_way_ends_the_swipes() -> None:
    running = iter([True, False])
    touched: list[float] = []

    class Touched(FakeConsole):
        def touch(self, x: float, y: float, down: bool) -> None:
            touched.append(x)

    fingers = talkback.ConsoleFingers(Touched(5554), 1080, 2400,   # type: ignore[arg-type]
                                      lambda: next(running), sleep=lambda s: None)
    fingers.swipe_right()
    once = len(touched)
    with pytest.raises(DeviceError, match="nothing was swiped"):
        fingers.swipe_right()
    assert len(touched) == once > 0
