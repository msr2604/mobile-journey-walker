"""Walks that follow an earlier walk's moves (a recipe), found again on screens that
changed a little."""

import pytest
from journey_core.errors import ConfigError
from journey_core.screen import Element, Observation
from journey_core.testing import PNG, el

from journey_walker.device.android.device import _check_snapshot_name
from journey_walker.explore import Recorded, Replayer, Script
from journey_walker.explore.replay import locate
from journey_walker.explore.turn import ActionType, JourneyState

A = "com.example"


def screen(*elements: Element) -> Observation:
    return Observation(png=PNG, elements=elements, foreground=A, size=(1080, 2400))


def home(search: str = "Search", extra: str = "") -> Observation:
    items = [el(0, search, resource_id=f"{A}:id/search", bounds=(0, 200, 1080, 400)),
             el(1, "Settings", resource_id=f"{A}:id/settings", bounds=(0, 400, 1080, 600))]
    if extra:
        items.append(el(2, extra, resource_id=f"{A}:id/banner", bounds=(0, 600, 1080, 800)))
    return screen(*items)


def results(*titles: str) -> Observation:
    rows = [el(0, "", cls="android.view.ViewGroup", clickable=False,
               resource_id=f"{A}:id/results", bounds=(0, 200, 1080, 2000)),
            el(1, "", cls="android.widget.EditText", clickable=False, editable=True,
               resource_id=f"{A}:id/field", bounds=(0, 0, 1080, 180))]
    rows += [el(2 + i, title, cls="android.view.View", in_list=True,
                bounds=(0, 200 + 200 * i, 1080, 400 + 200 * i)) for i, title in enumerate(titles)]
    return screen(*rows)


def article(title: str = "Jupiter") -> Observation:
    return screen(el(0, title, clickable=False, resource_id=f"{A}:id/title"),
                  el(1, "Contents", resource_id=f"{A}:id/contents"))


RECIPE = Script(moves=(
    Recorded(home(), "Home", "tap", 0),
    Recorded(results("Jupiter", "Jupiter (god)"), "Search", "type", 1, text="Jupiter"),
    Recorded(results("Jupiter", "Jupiter (god)"), "Results", "tap", 3),
), end=article(), end_name="Article", outcome="the article is open")


def test_the_words_on_the_screen_do_not_matter_only_what_the_controls_are() -> None:
    replayer = Replayer({"a": RECIPE})
    first = replayer.next("a", home(search="Rechercher"))    # the app in French
    assert first is not None
    assert first.action.element == 0
    replayer.next("a", results("Saturne", "Saturne (dieu)", "Saturne (fusée)"))
    row = replayer.next("a", results("Saturne", "Saturne (dieu)", "Saturne (fusée)"))
    assert row is not None
    assert row.action.element == 3                           # still the second row of the list
    short = Recorded(results("Jupiter", "Jupiter (god)"), "Results", "tap", 3)
    assert locate(short, results("Only one")) == -1          # there is no second row now


def test_where_the_screen_differs_the_model_decides_and_the_replay_picks_up_after() -> None:
    replayer = Replayer({"a": RECIPE})
    assert replayer.next("a", home(extra="What's new")) is None      # another kind of screen
    assert replayer.replayed == 0
    # the model dismissed the banner: the recipe's first move fits again
    assert replayer.next("a", home()) is not None
    # now the app shows something the recipe does not know, and the model types itself,
    # which is what the recipe's next move does: the replay goes on with the move after it
    assert replayer.next("a", article("An advert")) is None
    after = replayer.next("a", results("Jupiter", "Jupiter (god)"))
    assert after is not None
    assert after.action.type is ActionType.TYPE              # the recipe's own next move
    # the end must look like the earlier walk's end, or the model is asked
    replayer.next("a", results("Jupiter", "Jupiter (god)"))
    assert replayer.next("a", home()) is None


def tip() -> Observation:
    return screen(el(0, "Got it", resource_id=f"{A}:id/tip_ok"),
                  el(1, "Swipe to see more", clickable=False, resource_id=f"{A}:id/tip_text"))


def switches(first: bool = False, second: bool = False) -> Observation:
    return screen(el(0, "Match system", resource_id=f"{A}:id/match", checkable=True,
                     checked=first, bounds=(0, 200, 1080, 400)),
                  el(1, "Dark", resource_id=f"{A}:id/dark", checkable=True, checked=second,
                     bounds=(0, 400, 1080, 600)),
                  el(2, "Help", resource_id=f"{A}:id/help", bounds=(0, 600, 1080, 800)))


def test_a_move_that_is_not_needed_this_time_is_skipped_not_left_to_the_model() -> None:
    """The earlier walk dismissed a tip that is shown once. This time the app opens on the
    screen after it: the recipe goes on from there, and the model is asked only how the
    journey ended (not every move was made)."""
    recipe = Script((Recorded(tip(), "Tip", "tap", 0), *RECIPE.moves), end=article(),
                    end_name="Article", outcome="the article is open")
    replayer = Replayer({"a": recipe})
    first = replayer.next("a", home())                       # no tip: straight to Home
    assert first is not None
    assert (first.action.type, first.action.element) == (ActionType.TAP, 0)
    for obs in (results("Jupiter", "Jupiter (god)"), results("Jupiter", "Jupiter (god)")):
        assert replayer.next("a", obs) is not None           # and on along the recipe
    assert replayer.replayed == 3
    assert replayer.next("a", article()) is None             # the end is the model's to say


def test_a_row_is_found_again_on_a_screen_that_differs_by_one_control() -> None:
    """A row with no id is named by its list and its screen's frame. On the same screen
    with one control more (so: another frame, to the id), it is still that list's row."""
    def found(*extra: Element) -> Observation:
        ids = ("back", "voice", "langs", "title", "bar", "tabs", "hint")
        base = [el(10 + i, "", clickable=False, resource_id=f"{A}:id/{name}",
                   bounds=(0, 0, 10, 10)) for i, name in enumerate(ids)]
        return screen(*results("Jupiter", "Jupiter (god)").elements, *base, *extra)

    move = Recorded(found(), "Results", "tap", 3)
    clear = el(30, "Clear", resource_id=f"{A}:id/search_close_btn", bounds=(900, 0, 1080, 180))
    assert locate(move, found(clear)) == 3


def test_a_move_that_did_not_hold_is_not_skipped_past() -> None:
    """A menu closed again and the app is back where the last move was made. The moves
    inside the menu are not jumped over to a later move on this screen: the model decides."""
    menu = screen(el(0, "Refresh", resource_id=f"{A}:id/refresh"),
                  el(1, "About", resource_id=f"{A}:id/about"))
    recipe = Script((Recorded(home(), "Home", "tap", 1), Recorded(menu, "Menu", "tap", 0),
                     Recorded(home(), "Home", "tap", 0)), end=article())
    replayer = Replayer({"a": recipe})
    assert replayer.next("a", home()) is not None            # open the menu
    assert replayer.next("a", home()) is None                # it closed: the model's move
    reopened = replayer.next("a", menu)                      # the model opened it again
    assert reopened is not None
    assert reopened.action.element == 0                      # the recipe's move in the menu


def test_a_replayed_move_that_missed_has_not_been_made() -> None:
    """The guard refused it, or the screen changed under it. It stays the move in hand:
    the next recorded move is not made in its place."""
    recipe = Script((Recorded(switches(), "Theme", "tap", 0),
                     Recorded(switches(first=True), "Theme", "tap", 1)),
                    end=switches(first=True, second=True))
    replayer = Replayer({"a": recipe})
    assert replayer.next("a", switches()) is not None
    replayer.missed("a")
    assert replayer.replayed == 0                            # it never reached the phone
    assert replayer.next("a", switches()) is None            # the model's move
    # the model closed a tip that had come up; the switch is still off: the move is made
    replayer._handed["a"] = tip().elements
    again = replayer.next("a", switches())
    assert again is not None
    assert again.action.element == 0                         # "Match system", not "Dark"


def test_a_move_the_model_has_just_made_itself_is_not_made_twice() -> None:
    """After a miss the model often makes the same move itself. On a screen that stays
    the same, the control says whether it did: a switch that is now on is not pressed
    again (that would switch it off). Where the control does not show it, the model goes
    on deciding."""
    recipe = Script((Recorded(switches(), "Theme", "tap", 0),
                     Recorded(switches(first=True), "Theme", "tap", 1)),
                    end=switches(first=True, second=True))
    replayer = Replayer({"a": recipe})
    replayer.next("a", switches())
    replayer.missed("a")
    assert replayer.next("a", switches()) is None            # the model switches it on itself
    after = replayer.next("a", switches(first=True))
    assert after is not None
    assert after.action.element == 1                         # on to "Dark": not "Match" again
    plain = Script((Recorded(switches(), "Theme", "tap", 2),
                    Recorded(switches(), "Theme", "tap", 1)), end=switches(second=True))
    unsure = Replayer({"a": plain})
    unsure.next("a", switches())
    unsure.missed("a")
    assert unsure.next("a", switches()) is None              # the model's move
    assert unsure.next("a", switches()) is None              # "Help" shows nothing: not twice


def test_a_row_of_a_list_is_the_same_row_only_where_it_sat() -> None:
    """A row with no id is "the second row" and nothing more. When the list came to rest
    half a screen further on, the second row there is another row: the model decides."""
    move = Recorded(results("Jupiter", "Jupiter (god)"), "Results", "tap", 3)
    assert locate(move, results("Jupiter", "Jupiter (god)")) == 3
    shifted = results("Jupiter", "Jupiter (god)")
    for row in shifted.elements[2:]:
        row.bounds = (0, row.bounds[1] + 150, 1080, row.bounds[3] + 150)
    assert locate(move, shifted) == -1


def test_a_replayed_move_that_missed_hands_the_next_one_to_the_model() -> None:
    replayer = Replayer({"a": RECIPE})
    assert replayer.next("a", home()) is not None
    replayer.missed("a")                                     # the guard refused it, say
    assert replayer.next("a", results("Jupiter", "Jupiter (god)")) is None
    assert replayer.next("a", results("Jupiter", "Jupiter (god)")) is not None


def test_once_the_model_stepped_in_the_replayer_never_says_the_journey_is_done() -> None:
    """A screen of the right kind is not proof: only a recipe that ran clean ends a walk."""
    save = Script((Recorded(article(), "Article", "tap", 1),), end=article(),
                  end_name="Article", outcome="the article is saved")
    missed = Replayer({"a": save})
    assert missed.next("a", article()) is not None           # the tap is handed out
    missed.missed("a")                                       # ...and refused
    assert missed.next("a", article()) is None               # the model's move
    assert missed.next("a", article()) is None               # the end is the model's to say
    stepped = Replayer({"a": RECIPE})
    assert stepped.next("a", home(extra="What's new")) is None       # the model steps in once
    for obs in (home(), results("Jupiter", "Jupiter (god)"), results("Jupiter", "Jupiter (god)")):
        assert stepped.next("a", obs) is not None            # the recipe goes on
    assert stepped.next("a", article()) is None              # but it does not call it done
    clean = Replayer({"a": save})
    clean.next("a", article())
    done = clean.next("a", article())
    assert done is not None
    assert done.state is JourneyState.COMPLETED


def test_a_journey_walked_again_starts_its_recipe_from_the_top() -> None:
    replayer = Replayer({"a": RECIPE})
    replayer.next("a", home())
    replayer.missed("a")
    replayer.begin("a")                                      # the same journey, a new walk
    first = replayer.next("a", home())
    assert first is not None
    assert first.action.element == 0


def test_a_move_that_cannot_be_made_again_as_it_was_is_left_to_the_model() -> None:
    no_text = Script((Recorded(results("x"), "Search", "type", 1),), end=article())
    assert Replayer({"a": no_text}).next("a", results("x")) is None
    odd = Script((Recorded(home(), "Home", "swim"),), end=article())    # no such move
    assert Replayer({"a": odd}).next("a", home()) is None
    waited = Script((Recorded(home(), "Home", "wait"), Recorded(home(), "Home", "restart")),
                    end=article())
    again = Replayer({"a": waited})
    first, second = again.next("a", home()), again.next("a", home())
    assert first is not None
    assert second is not None                                # made again as they were
    assert (first.action.type, second.action.type) == (ActionType.WAIT, ActionType.RESTART)
    scroll = Script((Recorded(home(), "Home", "scroll", direction="up"),
                     Recorded(home(), "Home", "back")), end=article())
    replayer = Replayer({"a": scroll})
    up, back = replayer.next("a", home()), replayer.next("a", home())
    assert up is not None
    assert back is not None
    assert (up.action.type, up.action.direction, back.action.type) == (
        ActionType.SCROLL, "up", ActionType.BACK)


def test_a_snapshot_name_is_plain_before_it_reaches_the_emulator() -> None:
    _check_snapshot_name("journey-clean_1.0")
    for bad in ("", "two words", "a;b", "-leading"):
        with pytest.raises(ConfigError, match="not a snapshot name"):
            _check_snapshot_name(bad)
