"""After a reset the app is put back as the walk found it: the check that tells an emptied
start screen from the same one, and a journey that needs something saved first is told to
set it up."""

from typing import Any

import pytest
from journey_core.book import Journey, Origin
from journey_core.catalog import Platform
from journey_core.platform import ANDROID
from journey_core.screen import Observation
from journey_core.testing import el

from journey_walker.explore import mover, prompts
from journey_walker.explore.start_state import differs
from walker_apps import find_app

APP = find_app("wikipedia")
OWN = APP.android_package
BG = el(9, "", cls="android.widget.FrameLayout", clickable=False, bounds=(0, 0, 1080, 2400),
        package=OWN)


def button(index: int, label: str) -> Any:
    return el(index, label, package=OWN, resource_id=f"{OWN}:id/{label.lower()}")


MARKERS = [el(20 + i, "Stop", cls="android.view.View", package=OWN,
              bounds=(100 + 80 * i, 800, 160 + 80 * i, 860)) for i in range(8)]


@pytest.fixture(autouse=True)
def no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mover, "REPLAY_PACE_S", 0.0)


def home(*more: Any) -> list[Any]:
    return [BG, button(0, "Language"), button(1, "Search"), button(2, "Locate"), *more]


def test_the_check_tells_an_emptied_map_from_the_same_one() -> None:
    def look(*elements: Any) -> Observation:
        return Observation(png=b"", elements=tuple(elements), foreground=OWN,
                           size=(1080, 2400))

    full, empty = look(*home(*MARKERS)), look(*home())
    assert "8 View \"Stop\" items then, 0 now" in differs(full, empty, ANDROID)
    assert differs(full, full, ANDROID) == ""
    assert differs(empty, full, ANDROID) == ""                # fuller is never a difference
    assert differs(full, look(*home(*MARKERS[:5])), ANDROID) == ""     # drifting a little
    other = look(BG, button(0, "Query"), button(1, "Filters"))
    assert "another screen" in differs(full, other, ANDROID)


def test_a_journey_that_needs_something_saved_first_is_told_to_set_it_up() -> None:
    prompt = prompts.system(ANDROID)
    assert "make it true first" in prompt
    assert "stopped_by precondition" in prompt
    focus = Journey(id="remove", name="Remove a starred stop", goal="unstar it",
                    steps=("open Starred", "remove it"), importance=0.5,
                    origin=Origin.RESEARCH, needs_first="At least one stop is starred")
    _, turn_prompt = prompts.turn_parts(APP, Platform.ANDROID, Observation(
        png=b"", elements=(), foreground=OWN, size=(1080, 2400)), [focus], focus, 0, 30,
        [], [])
    assert "Needed first: At least one stop is starred (after the reset, make it true " \
        "first" in turn_prompt
