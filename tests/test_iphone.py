"""A real iPhone: finding it, the tunnel's Mac end, what it refuses, and the VoiceOver listen
read from the Caption Panel. All over fakes: no phone is needed."""

import json
from pathlib import Path
from typing import Any

import pytest
from journey_core.catalog import Platform
from journey_core.errors import ConfigError, DeviceError
from journey_core.heard import CAME_BACK, NO_NEW_STOP, Stop
from journey_core.testing import FakeLLM, failing

from journey_walker import walk as walking
from journey_walker.device.ios import IOSDevice
from journey_walker.device.ios.bridge import Bridge
from journey_walker.device.ios.caption import CaptionSpeech, listen_on_iphone, longest
from journey_walker.device.ios.devicectl import Iphone, find_iphone, mac_end
from journey_walker.device.listening import Phrase
from test_ios import FakeBridge, FakeSim, png
from walker_apps import EXAMPLES, find_app

UDID = "00008140-0000000000000000"
PHONE = {"identifier": "C0FFEE", "hardwareProperties": {"udid": UDID, "reality": "physical"},
         "deviceProperties": {"name": "Test iPhone", "osVersionNumber": "27.2"},
         "connectionProperties": {"tunnelState": "connected", "tunnelIPAddress": "fd00:1::1"}}
SIM = {"hardwareProperties": {"udid": "U9", "reality": "simulated"},
       "deviceProperties": {"name": "iPhone 17"}, "connectionProperties": {}}
IFCONFIG = """utun3: flags=8051<UP>
	inet6 fe80::1%utun3 prefixlen 64 scopeid 0x10
utun5: flags=8051<UP,POINTOPOINT>
	inet6 fd00:1::2 prefixlen 64
"""


class FakeCtl:
    def __init__(self, devices: list[dict[str, Any]], apps: list[dict[str, Any]] | None = None
                 ) -> None:
        self.udid = ""
        self.devices = devices
        self.apps = apps or []
        self.calls: list[tuple[str, ...]] = []

    def json(self, *args: str, timeout: float = 60) -> Any:
        self.calls.append(args)
        if args[:2] == ("list", "devices"):
            return {"devices": self.devices}
        if args[:3] == ("device", "info", "apps"):
            return {"apps": self.apps}
        return {}

    def run(self, *args: str, timeout: float = 60) -> bytes:
        self.calls.append(args)
        return b""


def test_a_real_iphone_is_found_by_name_or_udid_and_only_when_named() -> None:
    ctl = FakeCtl([SIM, PHONE])
    assert find_iphone(ctl, "Test iPhone") == Iphone(UDID, "Test iPhone", "fd00:1::1", "27.2")
    assert find_iphone(ctl, UDID) is not None
    assert find_iphone(ctl, "iPhone 17") is None             # a simulator is not one
    assert find_iphone(ctl, "") is None


def test_a_phone_without_its_cable_says_so() -> None:
    gone = {**PHONE, "connectionProperties": {"tunnelState": "disconnected"}}
    with pytest.raises(ConfigError, match="cable"):
        find_iphone(FakeCtl([gone]), "Test iPhone")


def test_the_bridge_listens_on_the_macs_end_of_the_tunnel() -> None:
    assert mac_end("fd00:1::1", IFCONFIG) == "fd00:1::2"
    with pytest.raises(DeviceError, match="tunnel"):
        mac_end("fd99::1", IFCONFIG)


def test_the_bridge_can_listen_on_ipv6() -> None:
    bridge = Bridge("::1")
    try:
        assert bridge.url.startswith("http://[::1]:")
    finally:
        bridge.close()


def iphone(monkeypatch: pytest.MonkeyPatch, apps: list[dict[str, Any]] | None = None
           ) -> tuple[IOSDevice, FakeCtl]:
    monkeypatch.setattr("journey_walker.device.ios.device.CLAIMS",
                        Path(__import__("tempfile").mkdtemp()))
    ctl = FakeCtl([PHONE], apps)
    bridge = FakeBridge()
    phone = IOSDevice("org.example.app", serial="Test iPhone", sim=FakeSim(),
                      sleep=lambda s: None, bridge=bridge, ctl=ctl, to_listen=True)  # type: ignore[arg-type]
    monkeypatch.setattr(phone, "screenshot", lambda: png(1170, 2532))
    phone.claim()
    return phone, ctl


def test_a_walk_on_a_persons_own_iphone_is_refused_before_anything_happens(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Resetting the app there would delete its data. No model call, no runner built,
    nothing pressed, nothing uninstalled."""
    ctl, sim, llm = FakeCtl([PHONE]), FakeSim(), FakeLLM(lambda request: failing())

    def phone(package: str, serial: str) -> IOSDevice:
        return IOSDevice(package, serial=serial, sim=sim, ctl=ctl)

    monkeypatch.setattr(walking, "IOSDevice", phone)
    (tmp_path / "book.json").write_text((EXAMPLES / "book.json").read_text(encoding="utf-8")
                                        .replace('"android"', '"ios"'), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"switched off.*delete the app's data.*simulator"):
        walking.walk(tmp_path, find_app("wikipedia"), platform=Platform.IOS,
                     serial="Test iPhone", llm=llm)
    assert llm.requests == []
    assert [c[:2] for c in ctl.calls] == [("list", "devices")]
    assert [c[:2] for c in sim.calls] == [("list", "devices")]


def test_an_iphone_that_is_listened_to_is_only_read_and_swiped(
        monkeypatch: pytest.MonkeyPatch) -> None:
    phone, ctl = iphone(monkeypatch, apps=[{"version": "3.1"}])
    assert phone.serial == UDID
    assert phone.iphone is not None
    assert phone.installed("org.example.app")
    assert phone.app_version("org.example.app") == "3.1"
    assert phone.get_setting("system", "font_scale") == ""
    with pytest.raises(DeviceError, match="simulator only"):
        phone.put_setting("system", "font_scale", "2.0")
    with pytest.raises(DeviceError, match="simulator only"):
        phone.set_night_mode("yes")
    for touch in (lambda: phone.tap(5, 5), lambda: phone.type_text("hi"),
                  lambda: phone.launch("org.example.app"),
                  lambda: phone.stop("org.example.app")):
        with pytest.raises(DeviceError, match="only listened to"):
            touch()
    with pytest.raises(ConfigError, match="switched off"):
        phone.clear_app_data("org.example.app")
    assert not [c for c in ctl.calls if "uninstall" in c]


def test_whether_an_iphone_is_signed_in_cannot_be_told(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """It answered "no accounts", on a phone with an Apple ID, mail and cards."""
    phone, _ = iphone(monkeypatch)
    with pytest.raises(DeviceError, match="does not say"):
        phone.accounts()


# ---- the VoiceOver listen -----------------------------------------------------------
class CaptionPhone:
    """A phone whose Caption Panel shows the next phrase after each swipe right."""

    serial = UDID

    def __init__(self, phrases: list[str], voiceover: bool = True) -> None:
        self.phrases = phrases
        self.voiceover = voiceover
        self.at = 0
        self.swipes: list[tuple[int, int, int, int, int]] = []

    def screenshot(self) -> bytes:
        return json.dumps(self.phrases[self.at % len(self.phrases)]).encode()

    def voiceover_on(self) -> bool:
        return self.voiceover

    def screen_size(self) -> tuple[int, int]:
        return (1170, 2532)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 400) -> None:
        self.swipes.append((x1, y1, x2, y2, ms))
        self.at += 1


def read(png: bytes) -> str:
    return str(json.loads(png))


def test_a_listen_hears_each_stop_until_the_focus_comes_back() -> None:
    phone = CaptionPhone(["History, Button", "Change Mode, Button", "Edit field, 0"])
    heard = listen_on_iphone(phone, reader="VoiceOver (iOS 27.2)", read=read,
                             sleep=lambda s: None)
    assert heard.platform == "ios"
    # the item in focus at the start is heard when the focus comes round to it
    assert [s.text for s in heard.stops] == ["Change Mode, Button", "Edit field, 0",
                                             "History, Button"]
    assert heard.ended == CAME_BACK
    x1, y1, x2, y2, ms = phone.swipes[0]
    assert x2 > x1                                  # a quick swipe right: "next item"
    assert y1 == y2
    assert ms <= 150


def test_a_focus_that_moves_nowhere_ends_the_listen() -> None:
    class Stuck(CaptionPhone):
        def swipe(self, *args: int, **kwargs: int) -> None:
            self.at = 1                             # one move, then stuck on the last item
    heard = listen_on_iphone(Stuck(["Back, Button", "Done, Button"]), read=read,
                             sleep=lambda s: None)
    assert [s.text for s in heard.stops] == ["Done, Button"]
    assert heard.ended == NO_NEW_STOP


def test_no_caption_at_all_says_how_to_turn_voiceover_on() -> None:
    with pytest.raises(ConfigError, match="Caption Panel"):
        listen_on_iphone(CaptionPhone([""]), read=read, sleep=lambda s: None)


def test_the_caption_is_a_new_phrase_only_when_it_changes() -> None:
    phone = CaptionPhone(["Back, Button"])
    speech = CaptionSpeech(phone, read)
    assert [p.text for p in speech.take()] == ["Back, Button"]
    assert speech.take() == []


def test_a_long_phrase_shown_in_pieces_is_one_stop_its_longest_piece() -> None:
    pieces = [Phrase("(long press to delete all)"), Phrase("Delete, Delete the last digit")]
    assert longest(pieces) == Stop("Delete, Delete the last digit")
    assert longest([]) is None


@pytest.mark.parametrize("phrases", [
    ["12 new messages", "11 new messages", "10 new messages"],    # changes with each swipe
    ["the app's own last line"],                                  # stays
    [""],                                                         # nothing at the bottom
])
def test_nothing_is_swiped_on_an_iphone_whose_voiceover_is_off(phrases: list[str]) -> None:
    """Text at the bottom of the screen was taken for the Caption Panel: 60 full swipes
    right, across the middle of whatever app was open."""
    phone = CaptionPhone(phrases, voiceover=False)
    with pytest.raises(ConfigError, match="VoiceOver is off"):
        listen_on_iphone(phone, read=read, sleep=lambda s: None)
    assert phone.swipes == []


def test_a_runner_that_does_not_say_whether_voiceover_is_on_is_not_a_yes(
        monkeypatch: pytest.MonkeyPatch) -> None:
    phone, _ = iphone(monkeypatch)                         # its fake runner answers nothing
    with pytest.raises(DeviceError, match="did not say"):
        phone.voiceover_on()
    phone._bridge.answers = {"voiceover": {"voiceover": True}}  # type: ignore[union-attr]
    assert phone.voiceover_on()
