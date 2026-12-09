"""What the 0.1.1 review asked for: setup errors, a crash's run.json, Ctrl-C, replay of
reordered rows, a sign-in wall at first launch, --max-moves, and the guard's words."""

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from journey_core.book import Status
from journey_core.errors import ConfigError, NotRestoredError, PlanLimitError
from journey_core.llm import Request
from journey_core.screen import Element, Observation
from journey_core.testing import PNG, FakeClock, FakeLLM, el

from journey_walker import cli
from journey_walker.calls import ModelCalls
from journey_walker.explore import Recorded
from journey_walker.explore.agent import CLEAR
from journey_walker.explore.no_effect import NoEffect
from journey_walker.explore.replay import locate
from journey_walker.explore.turn import ActionType
from journey_walker.safety import Guard
from journey_walker.walk import walk
from test_explorer import APP as APP_UNDER_TEST
from test_explorer import phone, setup, tap, turn

APP = "com.example"
FULL_PAGE = el(9, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400))


def screen(*elements: Element) -> Observation:
    return Observation(png=PNG, elements=tuple(elements), foreground=APP, size=(1080, 2400))


def press(label: str, *near: str) -> tuple[bool, str]:
    extra = [el(i + 1, text, clickable=False, bounds=(100, 300 + 120 * i, 980, 400 + 120 * i))
             for i, text in enumerate(near)]
    button = el(0, label, bounds=(100, 1600, 980, 1720))
    obs = screen(FULL_PAGE, *extra, button)
    verdict = Guard(APP).check_tap(obs, *button.center)
    return verdict.ok, verdict.reason


# ---- the guard's words ---------------------------------------------------------------
@pytest.mark.parametrize("label", ["Order", "Order now", "Remove ads", "Go ad-free",
                                   "Sign іn", "Lоg in", "Dоnate"])  # noqa: RUF001
def test_orders_ad_removal_and_look_alike_letters_are_never_pressed(label: str) -> None:
    ok, reason = press(label)
    assert not ok, label
    assert "never pressed" in reason


@pytest.mark.parametrize("label", ["Sort order", "Order by date", "Reading order", "My orders",
                                   "Tip: swipe to go back"])
def test_order_and_tip_in_other_senses_are_pressed(label: str) -> None:
    assert press(label)[0], label


@pytest.mark.parametrize("label", ["Book", "Tip", "Bid"])
def test_book_tip_and_bid_are_refused_near_a_price(label: str) -> None:
    assert press(label)[0], label                    # a library's "Book" tab is fine
    ok, reason = press(label, "$12.00")
    assert not ok
    assert "price" in reason


# ---- setup errors and a crash ---------------------------------------------------------
def answers(*first: dict[str, Any] | Exception) -> Any:
    """The model's answers in order; then the plan's limit."""
    script = iter(first)
    return lambda request: next(script, PlanLimitError("usage limit reached"))


def test_a_plan_limit_while_getting_ready_for_a_journey_leaves_it_in_the_queue(
        tmp_path: Path) -> None:
    clock = FakeClock()
    # one getting-ready move at the start; the same again after the reset hits the limit
    llm = FakeLLM(answers(turn(tap(2), screen="Home")), clock)
    explorer, book, space = setup(tmp_path, llm, clock, phone(), ["Search and read"],
                                  setup_moves=1, fresh_phone=lambda: None,
                                  reset_kind=CLEAR, starts_clean=False)
    result = explorer.run()
    assert result.stopped.startswith("paused")
    assert book.journeys[0].status is Status.PROPOSED        # not left "walking"
    assert json.loads(space.run("run-1").meta.read_text())["stopped"].startswith("paused")


def test_a_phone_that_cannot_be_put_back_stops_the_run_and_the_journey_waits(
        tmp_path: Path) -> None:
    def broken() -> None:
        raise NotRestoredError("snapshot gone")
    clock = FakeClock()
    llm = FakeLLM(answers(turn(state="completed")), clock)
    explorer, book, _ = setup(tmp_path, llm, clock, phone(), ["Search and read"],
                              setup_moves=3, fresh_phone=broken, reset_kind=CLEAR,
                              starts_clean=False)
    assert "could not be put back" in explorer.run().stopped
    assert book.journeys[0].status is Status.PROPOSED


def test_a_crash_mid_walk_still_finishes_run_json_and_requeues_the_journey(
        tmp_path: Path) -> None:
    clock = FakeClock()
    llm = FakeLLM(lambda request: turn(tap(1)), clock)
    asked: list[int] = []

    def second_ctrl_c() -> bool:
        asked.append(1)
        if len(asked) > 2:
            raise KeyboardInterrupt
        return False
    explorer, book, space = setup(tmp_path, llm, clock, phone(), ["Search and read"],
                                  should_stop=second_ctrl_c)
    with pytest.raises(KeyboardInterrupt):
        explorer.run()
    meta = json.loads(space.run("run-1").meta.read_text())
    assert meta["finished_at"]
    assert meta["stopped"] == "stopped at once by a person"
    assert book.journeys[0].status is Status.PROPOSED


def test_a_guard_refusal_while_getting_ready_is_not_put_down_to_the_journey(
        tmp_path: Path) -> None:
    clock = FakeClock()
    # the last getting-ready move, at the start and again after the reset: "Donate"
    llm = FakeLLM(answers(turn(tap(2), screen="Home"), turn(tap(2), screen="Home"),
                          turn(state="blocked", note="off limits")), clock)
    explorer, book, _ = setup(tmp_path, llm, clock, phone(), ["Search and read"],
                              setup_moves=1, fresh_phone=lambda: None, reset_kind=CLEAR,
                              starts_clean=False)
    explorer.run()
    assert book.journeys[0].stopped_by == "other"         # not "guard"


def test_a_sign_in_wall_at_first_launch_stops_the_run_once(tmp_path: Path) -> None:
    clock = FakeClock()
    wall = {**turn(state="blocked", note="a sign-in screen with no skip"),
            "stopped_by": "sign_in"}
    llm = FakeLLM(answers(wall), clock)
    explorer, book, _ = setup(tmp_path, llm, clock, phone(), ["Search and read", "Settings"],
                              setup_moves=5)
    result = explorer.run()
    assert result.stopped.startswith("stopped: the app cannot be used signed out without "
                                     "signing in")
    assert len(llm.requests) == 1
    assert {j.status for j in book.journeys} == {Status.PROPOSED}


def test_the_setup_goal_tells_the_agent_how_to_report_a_wall(tmp_path: Path) -> None:
    seen: list[Request] = []
    clock = FakeClock()
    llm = FakeLLM(lambda request: seen.append(request) or turn(state="completed"), clock)
    explorer, _, _ = setup(tmp_path, llm, clock, phone(), [], setup_moves=1,
                           inventory_moves=0, max_free_moves=0)
    explorer.run()
    assert "stopped_by" in seen[0].prompt
    assert "sign_in" in seen[0].prompt


# ---- replay of rows that share an id --------------------------------------------------
def rows(*titles: str) -> Observation:
    return screen(*(el(i, title, resource_id=f"{APP}:id/row",
                       bounds=(0, 200 + 200 * i, 1080, 400 + 200 * i))
                    for i, title in enumerate(titles)))


def test_a_row_with_a_shared_id_is_found_by_its_words_when_the_list_is_reordered() -> None:
    move = Recorded(rows("Apples", "Bananas", "Cherries"), "List", "tap", 1)
    assert locate(move, rows("Apples", "Bananas", "Cherries")) == 1
    assert locate(move, rows("Cherries", "Apples", "Bananas")) == 2     # not "the second"
    assert locate(move, rows("Apples", "Cherries")) == -1               # gone: the model


# ---- --max-moves ----------------------------------------------------------------------
@pytest.mark.parametrize("value", ["0", "-3", "many"])
def test_max_moves_must_be_one_or_more(value: str) -> None:
    with pytest.raises(SystemExit):
        cli.main(["walk", ".", "--max-moves", value])


def test_the_library_refuses_zero_moves_too(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="max_moves"):
        walk(tmp_path, APP_UNDER_TEST, max_moves=0)


# ---- what the model is shown, and Ctrl-C ----------------------------------------------
def test_the_apps_text_in_a_refusal_is_on_one_line() -> None:
    chip = el(0, "Save\nfor\nlater", bounds=(100, 100, 400, 200))
    dead = NoEffect()
    dead.pressed(ActionType.TAP, chip)
    dead.saw(False)
    reason = dead.refusal(ActionType.TAP, chip, (1080, 2400))
    assert '"Save for later"' in reason
    assert "\n" not in reason


def test_model_calls_run_apart_and_a_second_ctrl_c_ends_them() -> None:
    calls = ModelCalls()
    done = calls.run([sys.executable, "-c", "print(input()[::-1])"], input="abc",
                     capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == "cba"
    result: list[int] = []
    slow = threading.Thread(target=lambda: result.append(calls.run(
        [sys.executable, "-c", "import time; time.sleep(30)"], capture_output=True,
        timeout=60).returncode))
    began = time.monotonic()
    slow.start()
    time.sleep(0.5)
    calls.stop()
    slow.join(10)
    assert result
    assert result[0] != 0
    assert time.monotonic() - began < 10


def test_a_second_ctrl_c_also_ends_the_model_calls() -> None:
    ended: list[bool] = []
    stop = cli.StopOnCtrlC(say=lambda line: None, on_second=lambda: ended.append(True))
    stop._handle(2, None)
    assert not ended
    with pytest.raises(KeyboardInterrupt):
        stop._handle(2, None)
    assert ended == [True]
