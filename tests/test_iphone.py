"""A real iPhone: finding it, the tunnel's Mac end, what it refuses, and the VoiceOver listen
read from the Caption Panel. All over fakes: no phone is needed."""

import json
from pathlib import Path
from typing import Any

import pytest
from journey_core.errors import ConfigError, DeviceError
from journey_core.heard import CAME_BACK, NO_NEW_STOP, Stop

from journey_walker.device.ios import IOSDevice
from journey_walker.device.ios.bridge import Bridge
from journey_walker.device.ios.caption import CaptionSpeech, listen_on_iphone, longest
from journey_walker.device.ios.devicectl import Iphone, find_iphone, mac_end
from journey_walker.device.listening import Phrase
from test_ios import FakeBridge, FakeSim, png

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
                      sleep=lambda s: None, bridge=bridge, ctl=ctl)  # type: ignore[arg-type]
    monkeypatch.setattr(phone, "screenshot", lambda: png(1170, 2532))
    phone.claim()
    return phone, ctl


def test_a_named_iphone_is_driven_and_its_own_settings_are_left_alone(
        monkeypatch: pytest.MonkeyPatch) -> None:
    phone, _ = iphone(monkeypatch, apps=[{"version": "3.1"}])
    assert phone.serial == UDID
    assert phone.iphone is not None
    assert phone.installed("org.example.app")
    assert phone.app_version("org.example.app") == "3.1"
    assert phone.get_setting("system", "font_scale") == ""
    with pytest.raises(DeviceError, match="simulator only"):
        phone.put_setting("system", "font_scale", "2.0")
    with pytest.raises(DeviceError, match="simulator only"):
        phone.set_night_mode("yes")
    phone.set_night_mode("")                               # nothing to put back: fine


def test_clearing_an_apps_data_on_an_iphone_needs_the_app_to_install_again(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    phone, ctl = iphone(monkeypatch)
    monkeypatch.delenv("WALKER_IOS_APP", raising=False)
    with pytest.raises(ConfigError, match="WALKER_IOS_APP"):
        phone.clear_app_data("org.example.app")
    other = tmp_path / "Other.app"
    other.mkdir()
    (other / "Info.plist").write_bytes(__import__("plistlib").dumps(
        {"CFBundleIdentifier": "org.example.other"}))
    monkeypatch.setenv("WALKER_IOS_APP", str(other))
    with pytest.raises(ConfigError, match=r"is not org\.example\.app"):
        phone.clear_app_data("org.example.app")
    (other / "Info.plist").write_bytes(__import__("plistlib").dumps(
        {"CFBundleIdentifier": "org.example.app"}))
    phone.clear_app_data("org.example.app")
    assert [c[:2] for c in ctl.calls[-2:]] == [("device", "uninstall"), ("device", "install")]


# ---- the VoiceOver listen -----------------------------------------------------------
class CaptionPhone:
    """A phone whose Caption Panel shows the next phrase after each swipe right."""

    serial = UDID

    def __init__(self, phrases: list[str]) -> None:
        self.phrases = phrases
        self.at = 0
        self.swipes: list[tuple[int, int, int, int, int]] = []

    def screenshot(self) -> bytes:
        return json.dumps(self.phrases[self.at % len(self.phrases)]).encode()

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
