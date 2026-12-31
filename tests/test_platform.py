"""The platform profiles: what differs from Android to iOS, kept out of generic code."""

import pytest
from journey_core.platform import ANDROID, IOS, profile_for
from journey_core.screen import Element
from journey_core.testing import FakePhone

from journey_walker import walk
from journey_walker.device.android import AndroidDevice
from journey_walker.device.ios import IOSDevice
from journey_walker.device.port import Device, Phone
from journey_walker.explore.prompts import system
from journey_walker.safety import Guard

APP = "com.example"


def test_a_profile_is_picked_by_the_platforms_name() -> None:
    assert profile_for("android") is ANDROID
    assert profile_for("iOS") is IOS
    with pytest.raises(ValueError, match="no platform profile"):
        profile_for("symbian")


def test_an_element_names_its_kind_and_its_short_id() -> None:
    button = Element(0, "android.widget.ImageButton", resource_id=f"{APP}:id/more")
    assert (button.kind, button.short_id) == ("ImageButton", "more")
    plain = Element(1, "Button", resource_id="search")
    assert (plain.kind, plain.short_id) == ("Button", "search")


def test_android_ids_are_read_by_their_own_part() -> None:
    assert ANDROID.is_own_id(f"{APP}:id/search")
    assert not ANDROID.is_own_id("footnote-3")              # a web page's id is content
    assert ANDROID.short_id(f"{APP}:id/search") == "search"
    assert ANDROID.id_words(f"{APP}:id/btnPublish_now") == "btn Publish now"
    assert ANDROID.is_shared_id("android:id/button1")
    assert not ANDROID.is_shared_id(f"{APP}:id/button1")


def test_ios_identifiers_are_the_apps_own_and_written_whole() -> None:
    assert IOS.is_own_id("searchField")
    assert not IOS.is_own_id("")
    assert IOS.short_id("search/field") == "search/field"
    assert IOS.id_words("saveButton") == "save Button"
    assert not IOS.is_shared_id("android:id/button1")      # no id is shared by every app


def test_each_platform_names_its_own_scrolling_lists() -> None:
    table = Element(0, "XCUIElementTypeTable")
    recycler = Element(1, "androidx.recyclerview.widget.RecyclerView")
    assert IOS.is_scroller(table)
    assert not ANDROID.is_scroller(table)
    assert ANDROID.is_scroller(recycler)
    assert not IOS.is_scroller(recycler)


def test_the_agent_is_told_what_back_is_on_each_platform() -> None:
    assert "- back: the system back button. wait:" in system(ANDROID)
    told = " ".join(system(IOS).split())
    assert "iOS has no system back button" in told
    assert "the system back button. wait" not in told


def test_the_guard_takes_the_systems_own_apps_from_its_platform() -> None:
    android, ios = Guard(APP), Guard(APP, platform=IOS)
    assert android.platform is ANDROID
    assert not android.left_app("com.android.systemui")
    assert android.left_app("com.apple.springboard")
    assert not ios.left_app("com.apple.springboard")
    assert ios.left_app("com.android.systemui")


@pytest.mark.parametrize("adapter", [AndroidDevice, IOSDevice, FakePhone])
def test_every_phone_has_all_that_a_walk_needs(adapter: type) -> None:
    """One interface for every platform, and for the fake the tests walk with."""
    needed = {name for part in (Device, Phone) for name, what in vars(part).items()
              if callable(what) and not name.startswith("_")}
    assert {"observe", "tap", "clear_app_data", "close"} <= needed
    assert not {name for name in needed if not callable(getattr(adapter, name, None))}


def test_the_phone_a_walk_takes_is_the_one_in_the_port() -> None:
    assert walk.Phone is Phone
