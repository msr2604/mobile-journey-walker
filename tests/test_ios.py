# ruff: noqa: S310  (the tests talk to the local bridge over http)
"""The iOS simulator adapter, without a simulator: the tree reader, the bridge, the
language parser, and the device over a fake simctl and bridge."""

import json
import shutil
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from journey_core.errors import DeviceError, NotRestoredError
from journey_core.platform import IOS
from journey_core.screen import Observation

from journey_walker.device.ios import tree
from journey_walker.device.ios.bridge import Bridge
from journey_walker.device.ios.device import (
    CONTENT_SIZES,
    IOSDevice,
    content_size,
    parse_languages,
    text_scale,
)
from journey_walker.device.ios.simctl import cached_runner
from journey_walker.safety import Guard

APP = "org.example.app"


def node(kind: int, label: str = "", frame: tuple[float, ...] = (0, 0, 100, 40),
         **more: Any) -> dict[str, Any]:
    return {"type": kind, "label": label, "frame": list(frame), **more}


SCREEN = node(2, "Example", (0, 0, 402, 874), children=[
    node(1, "", (0, 0, 402, 874), children=[            # a bare layout frame: not listed
        node(9, "Search", (10, 60, 50, 40)),
        node(1, "Vertical scroll bar, 1 page", (390, 0, 10, 800)),
        node(26, "", (0, 100, 402, 700), children=[
            node(75, "", (0, 100, 402, 60), children=[
                node(48, "Ada Lovelace", (16, 110, 200, 20)),
                node(48, "English mathematician", (16, 132, 200, 20)),
            ]),
        ]),
        node(9, "Saved", (300, 60, 50, 40), children=[node(48, "Saved", (300, 60, 50, 40))]),
        node(49, "Name", (10, 820, 380, 40), value="Ada", placeholder="Your name"),
        node(50, "Password", (10, 760, 380, 40)),
        node(40, "Wi-Fi", (300, 700, 60, 30), value="1"),
        node(19, "", (0, 600, 402, 274), children=[node(20, "q")]),       # the keyboard
    ]),
])


def by_label(elements: list[Any], label: str) -> Any:
    return next(e for e in elements if e.label == label)


def test_the_tree_is_listed_in_pixels_without_layout_frames_or_scroll_bars() -> None:
    elements = tree.parse(SCREEN, APP, 3.0)
    labels = [e.label for e in elements]
    assert "Example" not in labels                      # the app itself
    assert not any("scroll bar" in label for label in labels)
    assert "q" not in labels                            # the keyboard's keys
    search = by_label(elements, "Search")
    assert search.bounds == (30, 180, 180, 300)
    assert search.clickable
    assert search.package == APP
    assert search.kind == "Button"
    assert [e.index for e in elements] == list(range(len(elements)))


def test_rows_of_a_list_are_in_list_and_a_nameless_row_reads_its_texts() -> None:
    elements = tree.parse(SCREEN, APP, 1.0)
    row = next(e for e in elements if e.kind == "Cell")
    assert row.in_list
    assert row.clickable
    assert row.focusable                 # Full Keyboard Access moves to what can be pressed
    assert row.label == "Ada Lovelace English mathematician"
    texts = [e for e in elements if e.kind == "StaticText" and e.in_list]
    assert {e.owner for e in texts} == {row.index}
    table = next(e for e in elements if e.kind == "Table")
    assert table.scrollable
    assert not table.in_list
    assert not any(e.focusable for e in texts)


def test_a_text_a_button_already_says_is_owned_by_it() -> None:
    elements = tree.parse(SCREEN, APP, 1.0)
    saved = [e for e in elements if e.label == "Saved"]
    button, text = saved
    assert button.kind == "Button"
    assert text.owner == button.index


def test_fields_switches_and_passwords() -> None:
    elements = tree.parse(SCREEN, APP, 1.0)
    name = by_label(elements, "Name")
    assert name.editable
    assert name.text == "Ada"
    assert name.focusable
    assert by_label(elements, "Password").password
    wifi = by_label(elements, "Wi-Fi")
    assert wifi.checkable
    assert wifi.checked


def test_a_web_page_is_listed_before_what_is_in_it_and_is_not_pressable() -> None:
    """A web view without a name was dropped, so its content was judged as the app's own."""
    page = node(2, "Example", (0, 0, 402, 874), children=[
        node(58, "", (0, 100, 402, 700), children=[
            node(42, "A link", (10, 120, 100, 20)), node(48, "Some text", (10, 160, 200, 20))]),
        node(9, "Share", (10, 820, 60, 40))])
    web, link, text, share = tree.parse(page, APP, 1.0)
    assert (web.kind, web.index, web.bounds) == ("WebView", 0, (0, 100, 402, 800))
    assert not web.clickable
    assert not web.focusable
    assert web.index < link.index < text.index < share.index


def test_a_text_view_that_holds_text_is_judged_by_its_words_until_it_is_typed_in() -> None:
    """Every text view counted as a field: a tap on "Sign in to continue" was never judged,
    and a text to read made "Submit" a form's."""
    page = node(2, "Example", (0, 0, 402, 874), children=[
        node(52, "", (0, 100, 402, 100), value="Sign in to continue"),
        node(9, "Submit", (0, 400, 402, 60))])
    guard = Guard(APP, platform=IOS)

    def look(keyboard: bool) -> Observation:
        return Observation(png=b"", elements=tuple(tree.parse(page, APP, 1.0, keyboard)),
                           foreground=APP, size=(402, 874))

    text, submit = look(keyboard=False).elements
    assert not text.editable
    assert text.clickable
    assert text.text == "Sign in to continue"
    assert "sign in" in guard.check_tap(look(False), *text.center, text).reason
    assert guard.check_tap(look(False), *submit.center, submit).ok
    assert look(keyboard=True).elements[0].editable          # an editor, being typed in


@pytest.mark.parametrize(("more", "keyboard", "field"), [
    ({}, False, True),                                       # an empty note
    ({"placeholder": "Start writing"}, False, True),
    ({"label": "Markdown editor"}, True, True),
    ({"label": "And so the whole story of the episode was told."}, True, False),
])
def test_which_text_views_are_fields(more: dict[str, Any], keyboard: bool, field: bool) -> None:
    raw = {"type": 52, "frame": [0, 0, 100, 40], "label": "", **more}
    assert tree.parse(raw, APP, 1.0, keyboard)[0].editable is field


def test_an_empty_tree_lists_nothing() -> None:
    assert tree.parse(None, APP, 3.0) == []


def test_the_first_language_is_read_from_defaults() -> None:
    assert parse_languages('(\n    "en-US",\n    fr\n)') == "en-US"
    assert parse_languages("(\n    fr\n)") == "fr"
    assert parse_languages("") == ""


# ---- the bridge -----------------------------------------------------------------------
def runner(bridge: Bridge, answers: dict[str, dict[str, Any]], rounds: int) -> threading.Thread:
    """A stand-in for the runner on the simulator: ask, answer, `rounds` times."""

    def loop() -> None:
        done = 0
        while done < rounds:
            with urllib.request.urlopen(f"{bridge.url}/command", timeout=30) as reply:
                command = json.load(reply)
            if command["op"] == "none":
                continue
            body = json.dumps({"id": command["id"], **answers.get(command["op"], {}),
                               "got": command}).encode()
            request = urllib.request.Request(f"{bridge.url}/result", data=body,
                                             headers={"content-type": "application/json"})
            urllib.request.urlopen(request, timeout=30).close()
            done += 1

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread


def test_the_bridge_hands_a_command_to_the_runner_and_returns_its_answer() -> None:
    bridge = Bridge()
    try:
        thread = runner(bridge, {"tap": {}, "type": {"error": "no keyboard focus"}}, 2)
        reply = bridge.send("tap", x=1.5, y=2.0, timeout=10)
        assert reply["got"]["x"] == 1.5
        assert reply["got"]["op"] == "tap"
        with pytest.raises(DeviceError, match="no keyboard focus"):
            bridge.send("type", text="hi", timeout=10)
        thread.join(5)
        assert bridge.seen.is_set()
    finally:
        bridge.close()


def test_a_runner_that_does_not_answer_is_a_device_error() -> None:
    bridge = Bridge()
    try:
        with pytest.raises(DeviceError, match="did not answer"):
            bridge.send("tree", timeout=0.2)
    finally:
        bridge.close()


def asked(url: str, data: bytes | None = None) -> int:
    """The status a program on the Mac gets for a request."""
    request = urllib.request.Request(url, data=data, headers={
        "origin": "https://example.org", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as reply:
            return int(reply.status)
    except urllib.error.HTTPError as refused:
        return refused.code


def test_a_stranger_on_the_mac_cannot_speak_for_the_phone() -> None:
    """A plain POST with a guessed id was taken for the phone's screen, and a plain GET
    took a command off the queue."""
    bridge = Bridge()
    try:
        port = bridge.url.split("/")[2]
        answers: list[dict[str, Any]] = []
        walk = threading.Thread(target=lambda: answers.append(bridge.send("tree", timeout=10)))
        walk.start()
        made_up = json.dumps({"id": 1, "foreground": APP, "tree": None}).encode()
        for path in ("result", "wrong/result"):
            assert asked(f"http://{port}/{path}", made_up) == 404
        assert asked(f"http://{port}/command") == 404
        assert not bridge.seen.is_set()
        runner(bridge, {"tree": {"foreground": "the real one"}}, 1).join(10)
        walk.join(10)
        assert [a["foreground"] for a in answers] == ["the real one"]
    finally:
        bridge.close()


def test_a_command_the_walk_gave_up_on_is_never_handed_over() -> None:
    """A tap that timed out stayed in the queue and was made later, on another screen."""
    bridge = Bridge()
    try:
        with pytest.raises(DeviceError, match="did not answer"):
            bridge.send("tap", x=1, y=1, timeout=0.1)
        thread = runner(bridge, {"tree": {}}, 1)
        assert bridge.send("tree", timeout=10)["got"]["op"] == "tree"
        thread.join(5)
    finally:
        bridge.close()


# ---- the device, over fakes ------------------------------------------------------------
class FakeSim:
    """simctl over one simulator. `app`: the app's bundle, when it is installed."""

    def __init__(self, app: Path | None = None) -> None:
        self.udid = ""
        self.calls: list[tuple[str, ...]] = []
        self.app = app
        self.installs = True                 # False: an install fails
        self.installed_from = ""

    def text(self, *args: str, timeout: float = 60) -> str:
        self.calls.append(args)
        if args[:2] == ("list", "devices"):
            return json.dumps({"devices": {"iOS-26": [
                {"udid": "U1", "name": "iPhone 17", "state": "Booted"},
                {"udid": "U2", "name": "iPhone 17 Pro", "state": "Shutdown"}]}})
        if args[:3] == ("ui", "{udid}", "content_size"):
            return "large\n"
        if args[:2] == ("ui", "{udid}"):
            return "light\n"
        if args[0] == "get_app_container":
            if self.app is None or not self.app.exists():
                raise DeviceError("No such file or directory")
            return f"{self.app}\n"
        if args[0] == "uninstall" and self.app is not None:
            shutil.rmtree(self.app)
        if args[0] == "install":
            if not self.installs:
                raise DeviceError("simctl install: no space left")
            self.installed_from = args[2]
            shutil.copytree(args[2], str(self.app))
        return ""

    def run(self, *args: str, timeout: float = 60) -> bytes:
        return self.text(*args).encode()


class FakeBridge:
    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.seen = threading.Event()
        self.answers: dict[str, dict[str, Any]] = {}     # op -> what the runner says

    def send(self, op: str, timeout: float = 120, **extra: Any) -> dict[str, Any]:
        self.sent.append((op, extra))
        if op in self.answers:
            return self.answers[op]
        if op == "front":
            return {"foreground": APP, "front": "app"}
        if op == "hello":
            return {"width": 402.0, "height": 874.0}
        if op == "tree":
            return {"foreground": APP, "tree": SCREEN,
                    "keyboard": node(19, "", (0, 600, 402, 274))}
        return {}

    def close(self) -> None:
        pass


def png(width: int, height: int) -> bytes:
    return (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + width.to_bytes(4, "big")
            + height.to_bytes(4, "big") + b"\x08\x06\x00\x00\x00")


def device(monkeypatch: pytest.MonkeyPatch, serial: str = "") -> tuple[IOSDevice, FakeBridge]:
    monkeypatch.setattr("journey_walker.device.ios.device.CLAIMS",
                        __import__("pathlib").Path(__import__("tempfile").mkdtemp()))
    bridge = FakeBridge()
    phone = IOSDevice(APP, serial=serial, sim=FakeSim(), sleep=lambda s: None,
                      bridge=bridge)  # type: ignore[arg-type]
    monkeypatch.setattr(phone, "screenshot", lambda: png(1206, 2622))
    phone.claim()
    return phone, bridge


def test_the_one_booted_simulator_is_picked_and_named_ones_are_found(
        monkeypatch: pytest.MonkeyPatch) -> None:
    phone, _ = device(monkeypatch)
    assert phone.serial == "U1"
    named, _ = device(monkeypatch, "iPhone 17 Pro")
    assert named.serial == "U2"


def test_sizes_come_from_the_screenshot_and_input_goes_in_points(
        monkeypatch: pytest.MonkeyPatch) -> None:
    phone, bridge = device(monkeypatch)
    assert phone.screen_size() == (1206, 2622)
    assert phone.units_per_pixel() == pytest.approx(1 / 3)
    phone.tap(300, 600)
    assert bridge.sent[-1] == ("tap", {"bundle": APP, "x": 100.0, "y": 200.0})
    phone.press_back()                                   # the swipe from the left edge
    op, extra = bridge.sent[-1]
    assert op == "swipe"
    assert extra["x1"] < 3
    assert extra["x2"] > 200


def test_a_look_lists_the_app_and_keeps_the_keyboard_as_an_overlay(
        monkeypatch: pytest.MonkeyPatch) -> None:
    phone, _ = device(monkeypatch)
    look = phone.observe()
    assert look.foreground == APP
    assert look.size == (1206, 2622)
    assert look.keyboard
    assert look.keyboard_top == 1800
    assert [o.bounds for o in look.overlays] == [(0, 1800, 1206, 2622)]
    assert by_label(list(look.elements), "Search").bounds == (30, 180, 180, 300)


def test_the_size_is_the_screens_as_the_app_has_it_now(monkeypatch: pytest.MonkeyPatch) -> None:
    """It was read once, so after the phone was turned the guard's edges were wrong."""
    phone, bridge = device(monkeypatch)
    sideways = node(2, "Example", (0, 0, 874, 402), children=[node(9, "Play", (800, 10, 50, 40))])
    bridge.answers = {"tree": {"foreground": APP, "front": "app", "tree": sideways}}
    look = phone.observe()
    assert look.size == phone.screen_size() == (2622, 1206)
    bridge.answers = {"tree": {"foreground": BOARD, "front": "alert", "tree": ALERT}}
    assert phone.observe().size == (2622, 1206)              # an alert does not turn it
    bridge.answers = {}
    assert phone.observe().size == (1206, 2622)


MENU = node(4, "", (0, 0, 402, 874), children=[               # closed: past the right edge
    node(1, "", (0, 0, 402, 874), children=[node(48, "Version: 2.0.7", (569, 810, 91, 18))])])
KEYS = node(4, "", (0, 0, 402, 874), children=[               # the keyboard's own window
    node(9, "Emoji", (8, 776, 68, 69)), node(19, "", (0, 600, 402, 226))])


@pytest.mark.parametrize(("listed", "nothing"), [
    ([MENU], True), ([], True), ([MENU, KEYS], True),
    ([MENU, node(4, "", (0, 0, 402, 874), children=[node(9, "Close", (10, 60, 44, 44))])], False),
    ([node(4, "", (0, 0, 402, 874), children=[node(9, "", (10, 60, 44, 44))])], False),
])
def test_a_list_shows_nothing_when_all_of_it_is_past_the_edge(
        listed: list[dict[str, Any]], nothing: bool) -> None:
    """An open menu, also one whose buttons have no names, is something."""
    assert tree.shows_nothing(node(2, "BART", (0, 0, 402, 874), children=listed)) is nothing


def test_a_page_hidden_by_a_closed_menu_is_read_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    phone, bridge = device(monkeypatch)
    bridge.answers = {"tree": {"foreground": APP, "front": "app",
                               "tree": node(2, "BART", (0, 0, 402, 874), children=[MENU])}}
    phone.observe()
    asked = [extra.get("whole", False) for op, extra in bridge.sent if op == "tree"]
    assert asked == [False, True]                            # once more, and only once
    bridge.sent.clear()
    bridge.answers = {}
    phone.observe()
    bridge.answers = {"tree": {"foreground": BOARD, "front": "alert", "tree": ALERT}}
    phone.observe()
    assert not any("whole" in extra for _, extra in bridge.sent)


def test_a_touch_off_the_screen_is_not_made(monkeypatch: pytest.MonkeyPatch) -> None:
    phone, bridge = device(monkeypatch)
    before = len(bridge.sent)
    for touch in (lambda: phone.tap(500, 4525), lambda: phone.long_press(-3, 500),
                  lambda: phone.swipe(585, 2700, 585, 1500)):
        with pytest.raises(DeviceError, match="not on the screen"):
            touch()
    assert len(bridge.sent) == before
    phone.tap(2500, 1100)                                    # an alert on a phone held sideways


def test_light_mode_is_the_simulators_appearance(monkeypatch: pytest.MonkeyPatch) -> None:
    phone, _ = device(monkeypatch)
    assert phone.night_mode() == "no"
    phone.set_night_mode("yes")
    assert ("ui", "{udid}", "appearance", "dark") in phone._sim.calls  # type: ignore[attr-defined]


def test_text_size_is_the_simulators_content_size(monkeypatch: pytest.MonkeyPatch) -> None:
    phone, _ = device(monkeypatch)
    assert phone.get_setting("system", "font_scale") == ""          # the default size
    phone.put_setting("system", "font_scale", "2.0")                # Android's largest
    phone.put_setting("system", "font_scale", "")                   # put back
    sizes = [c[3] for c in phone._sim.calls  # type: ignore[attr-defined]
             if c[:3] == ("ui", "{udid}", "content_size") and len(c) > 3]
    assert sizes == ["accessibility-large", "large"]
    with pytest.raises(DeviceError):
        phone.put_setting("global", "animator_duration_scale", "0")


@pytest.mark.parametrize("size", sorted(CONTENT_SIZES))
def test_every_content_size_survives_the_round_trip(size: str) -> None:
    assert content_size(text_scale(size)) == size


# ---- who is in front -------------------------------------------------------------------
BOARD = "com.apple.springboard"
ALERT = node(7, "Allow this?", (20, 300, 360, 200), children=[
    node(9, "Don\u2019t Allow", (30, 440, 160, 44)), node(9, "Allow", (200, 440, 160, 44))])


@pytest.mark.parametrize("reply", [
    {"foreground": BOARD, "front": "other", "tree": None},
    {"foreground": BOARD},                               # a runner built before `front`
])
def test_another_app_in_front_is_not_taken_for_an_alert(
        monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any]) -> None:
    """Pocket Casts' "Funding" opened a PayPal page in Safari, and the walk went on as if
    the app were still there."""
    phone, bridge = device(monkeypatch)
    bridge.answers = {"tree": reply, "front": {k: v for k, v in reply.items() if k != "tree"},
                      "state": {"state": 2}}
    guard = Guard(APP, platform=IOS)
    look = phone.observe()
    assert guard.left_app(look.foreground)
    assert guard.left_app(phone.foreground())
    assert not guard.check_tap(look, 100, 900).ok


@pytest.mark.parametrize("reply", [
    {"foreground": BOARD, "front": "alert", "tree": ALERT},
    {"foreground": BOARD, "tree": ALERT},                # a runner built before `front`
])
def test_an_alert_of_the_system_is_over_the_app_not_away_from_it(
        monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any]) -> None:
    phone, bridge = device(monkeypatch)
    bridge.answers = {"tree": reply, "front": {k: v for k, v in reply.items() if k != "tree"},
                      "state": {"state": 4}}
    look = phone.observe()
    assert look.foreground == phone.foreground() == BOARD
    assert not Guard(APP, platform=IOS).left_app(look.foreground)
    assert len(look.elements) == 3
    with pytest.raises(DeviceError, match="alert"):      # back does not close it
        phone.press_back()


def test_the_way_back_from_another_app_is_never_a_swipe_in_it(
        monkeypatch: pytest.MonkeyPatch) -> None:
    phone, bridge = device(monkeypatch)
    bridge.answers = {"front": {"foreground": BOARD, "front": "other"}}
    phone.press_back()
    assert bridge.sent[-1] == ("activate", {"bundle": APP})
    assert "swipe" not in [op for op, _ in bridge.sent]


def test_a_runner_built_from_older_source_is_built_again(tmp_path: Path) -> None:
    project = tmp_path / "runner" / "Runner.xcodeproj"
    project.mkdir(parents=True)
    (project / "project.pbxproj").write_text("// project")
    swift = tmp_path / "runner" / "RunnerTests.swift"
    swift.write_text("// one")
    builds: list[str] = []

    def build(project: Path, derived: Path, log: Path) -> Path:
        builds.append(swift.read_text())
        made = derived / "Build" / "Products" / "Runner_27.xctestrun"
        made.parent.mkdir(parents=True, exist_ok=True)
        made.write_text(swift.read_text())
        return made

    def runner_now() -> str:
        return cached_runner(project, tmp_path / "cache", "*.xctestrun", build).read_text()

    old = tmp_path / "cache" / "Build" / "Products" / "Runner_26.xctestrun"
    old.parent.mkdir(parents=True)
    old.write_text("built by an older walker, which left no mark")
    assert runner_now() == "// one"
    assert runner_now() == "// one"
    assert builds == ["// one"]                          # the second time it was there
    swift.write_text("// two")
    assert runner_now() == "// two"


# ---- the app, put back as freshly installed --------------------------------------------
def simulator_with_app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path
                       ) -> tuple[IOSDevice, FakeSim, Path]:
    kept = tmp_path / "kept"
    monkeypatch.setattr("journey_walker.device.ios.device.KEPT", kept)
    app = tmp_path / "sim" / "Example.app"
    app.mkdir(parents=True)
    (app / "Info.plist").write_text("plist")
    sim = FakeSim(app)
    return IOSDevice(APP, sim=sim, sleep=lambda s: None), sim, kept


def test_clearing_data_installs_the_app_again_and_then_drops_the_kept_bundle(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    phone, sim, kept = simulator_with_app(monkeypatch, tmp_path)
    phone.clear_app_data(APP)
    assert (tmp_path / "sim" / "Example.app" / "Info.plist").exists()
    assert sim.installed_from.startswith(str(kept))
    assert not list(kept.rglob("Example.app"))


def test_the_bundle_is_kept_until_the_new_install_is_seen(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """It may be the only copy: it was in a temporary folder that went away with a failed
    install."""
    phone, sim, kept = simulator_with_app(monkeypatch, tmp_path)
    sim.installs = False
    with pytest.raises(NotRestoredError, match="Its bundle is kept") as said:
        phone.clear_app_data(APP)
    bundle = kept / "U1" / "Example.app"
    assert (bundle / "Info.plist").exists()
    assert str(bundle) in str(said.value)
