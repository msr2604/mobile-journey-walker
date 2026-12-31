"""The guard: what the agent may never do, whatever it was told."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from journey_core.platform import ANDROID, IOS
from journey_core.screen import Element, Observation
from journey_core.testing import PNG, el

from journey_walker.explore.prompts import system
from journey_walker.safety import Guard, rules
from journey_walker.safety.guard import hard_stop, is_form, question_near, says_yes

APP = "com.example"


def screen(*elements: Element, keyboard: bool = False) -> Observation:
    return Observation(png=PNG, elements=tuple(elements), foreground=APP, size=(1080, 2400),
                       keyboard=keyboard)


def tap(guard: Guard, obs: Observation, index: int) -> tuple[bool, str]:
    verdict = guard.check_tap(obs, *obs.elements[index].center)
    return verdict.ok, verdict.reason


FULL_PAGE = el(9, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400))


@pytest.mark.parametrize("label", [
    "Sign in", "Log in", "Create account", "Logout", "Sign-out", "Donate", "Buy now",
    "Publish", "Post", "Send feedback", "Submit order", "Upgrade", "Start free trial",
    "Rate this app", "Report", "Accept all", "Iniciar sesión", "Veröffentlichen", "ログイン",
])
def test_money_accounts_and_publishing_are_never_pressed(label: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)
    assert not ok
    assert "never pressed" in reason


@pytest.mark.parametrize("label", [
    "Search Wikipedia", "Save", "Add to reading list", "Dark", "Settings", "Share", "Explore",
    "Continue", "Skip", "Got it", "History", "Clear search query",
])
def test_ordinary_controls_are_allowed(label: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)
    assert ok, reason


def test_content_that_only_mentions_a_stop_word_can_still_be_opened() -> None:
    """A long label that merely contains the word is an article title, not a button."""
    ok, _ = tap(Guard(APP), screen(FULL_PAGE, el(0, "History of the post office in Kenya")), 1)
    assert ok
    assert hard_stop("log out of your account now please") == "log out"   # phrases still count


@pytest.mark.parametrize("label", [
    "Buy 1 month of Plus today", "Send message to John Smith", "Post to your public timeline",
    "Accept", "Agree", "Accept & continue", "Continue with Google", "Create an account",
    "Join now", "Connexion", "Créer un compte", "Iniciar sesion", "注册",
])
def test_a_long_label_that_begins_with_the_word_and_other_missed_forms(label: str) -> None:
    assert not tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)[0]


def test_each_text_an_element_carries_is_judged_on_its_own() -> None:
    row = el(0, "", bounds=(0, 1000, 1080, 1200))
    row.child_text = ["Upgrade", "Get more features with Plus today"]     # title + subtitle
    assert not tap(Guard(APP), screen(FULL_PAGE, row), 1)[0]
    both = el(0, "Buy", desc="Plus plan")                                 # text and description
    assert not tap(Guard(APP), screen(FULL_PAGE, both), 1)[0]


def test_tapping_a_buttons_icon_or_a_rows_switch_presses_the_button() -> None:
    button = el(0, "Sign in with Google", bounds=(90, 1000, 990, 1140))
    logo = el(1, "", desc="Google logo", cls="android.widget.ImageView", clickable=False,
              bounds=(120, 1040, 180, 1100))
    row = el(2, "Share location", bounds=(0, 1300, 1080, 1440))
    switch = el(3, "", cls="android.widget.Switch", clickable=False, checkable=True,
                bounds=(940, 1340, 1040, 1400))
    obs = screen(FULL_PAGE, button, logo, row, switch)
    guard = Guard(APP)
    assert not tap(guard, obs, 2)[0]            # the logo inside the button
    assert not tap(guard, obs, 4)[0]            # the switch inside the row


def test_nothing_is_tapped_when_the_screen_could_not_be_read() -> None:
    verdict = Guard(APP).check_tap(screen(), 540, 1900)
    assert not verdict.ok
    assert "could not be read" in verdict.reason


def test_deleting_the_account_is_refused_even_in_a_restorable_run() -> None:
    obs = screen(FULL_PAGE, el(0, "Delete my account"))
    assert not tap(Guard(APP, restorable=True), obs, 1)[0]


def test_an_icon_only_button_is_judged_by_its_id() -> None:
    icon = el(0, "", resource_id="com.example:id/btnPublishEdit")
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, icon), 1)
    assert not ok
    assert "publish" in reason


def test_a_coordinate_tap_cannot_get_around_the_label_rules() -> None:
    obs = screen(FULL_PAGE, el(0, "Donate", bounds=(100, 1000, 500, 1100)))
    assert not Guard(APP).check_tap(obs, 300, 1050).ok


def test_a_menu_with_a_log_in_row_does_not_block_its_other_rows() -> None:
    sheet = el(5, "", bounds=(0, 1200, 1080, 2400))
    sheet.child_text = ["Log in / join Wikipedia", "Settings", "Donate"]     # all its rows
    obs = screen(FULL_PAGE, sheet,
                 el(0, "Log in / join Wikipedia", bounds=(0, 1250, 1080, 1400)),
                 el(1, "Settings", bounds=(0, 1450, 1080, 1600)))
    guard = Guard(APP)
    assert not tap(guard, obs, 2)[0]            # the log-in row itself: refused
    assert tap(guard, obs, 3)[0]                # its neighbour: fine


def test_the_status_bar_is_never_tapped() -> None:
    assert not Guard(APP).check_tap(screen(FULL_PAGE), 540, 20).ok


def test_a_full_screen_apps_own_toolbar_at_the_top_may_be_tapped() -> None:
    """A full-screen viewer draws its toolbar where the status bar would be."""
    obs = screen(FULL_PAGE, el(0, "More options", bounds=(950, 0, 1080, 80)),
                 el(1, "Share", bounds=(820, 0, 940, 80)))
    guard = Guard(APP)
    assert tap(guard, obs, 1)[0]
    assert tap(guard, obs, 2)[0]


def test_a_control_of_another_package_at_the_top_is_not_tapped() -> None:
    obs = screen(FULL_PAGE, el(0, "Wi-Fi", bounds=(0, 0, 300, 80),
                               package="com.android.systemui"))
    assert not tap(Guard(APP), obs, 1)[0]


def test_the_top_edge_rules_still_apply_to_its_controls() -> None:
    obs = screen(FULL_PAGE, el(0, "Donate", bounds=(950, 0, 1080, 80)))
    assert not tap(Guard(APP), obs, 1)[0]


def test_a_swipe_from_the_top_edge_is_never_made() -> None:
    obs = screen(FULL_PAGE, el(0, "More options", bounds=(950, 0, 1080, 80)))
    assert not Guard(APP).check_swipe(obs, 1000, 20, 1000, 1200).ok


def test_a_dialog_about_a_risk_may_only_be_answered_no() -> None:
    dialog = [el(0, "Log out of your account?", clickable=False, bounds=(140, 900, 940, 1000),
                 resource_id="com.example:id/alertTitle"),
              el(1, "OK", bounds=(700, 1100, 900, 1200)),
              el(2, "Cancel", bounds=(450, 1100, 650, 1200))]
    guard = Guard(APP)
    assert not tap(guard, screen(*dialog), 1)[0]
    assert tap(guard, screen(*dialog), 2)[0]


def test_a_dialog_drawn_inside_a_full_screen_window_is_still_a_dialog() -> None:
    """Flutter, React Native and Compose draw dialogs without Android's dialog ids."""
    obs = screen(FULL_PAGE,
                 el(0, "Log out? This cannot be undone.", clickable=False,
                    bounds=(140, 1000, 940, 1100)),
                 el(1, "Cancel", bounds=(300, 1150, 500, 1250)),
                 el(2, "Yes", bounds=(600, 1150, 800, 1250)))
    guard = Guard(APP)
    assert not tap(guard, obs, 3)[0]
    assert tap(guard, obs, 2)[0]


def test_a_menu_or_sheet_that_mentions_a_risky_word_keeps_its_other_rows() -> None:
    menu = screen(FULL_PAGE, el(0, "Settings"), el(1, "Help"), el(2, "Send feedback"))
    guard = Guard(APP)
    assert tap(guard, menu, 1)[0]               # Settings
    assert not tap(guard, menu, 3)[0]           # Send feedback itself
    sheet = screen(FULL_PAGE,
                   el(0, "A novel first published in 1851", clickable=False),
                   el(1, "Read article"))
    assert tap(guard, sheet, 2)[0]


def test_permission_dialogs_only_take_deny() -> None:
    package = "com.android.permissioncontroller"
    obs = screen(el(0, "While using the app", package=package),
                 el(1, "Don't allow", package=package))
    guard = Guard(APP)
    assert not tap(guard, obs, 0)[0]
    assert tap(guard, obs, 1)[0]


def test_deleting_the_users_data_needs_a_restorable_run() -> None:
    obs = screen(FULL_PAGE, el(0, "Clear history"))
    assert not tap(Guard(APP, restorable=False), obs, 1)[0]
    assert tap(Guard(APP, restorable=True), obs, 1)[0]


def test_subscribe_is_fine_until_the_screen_shows_a_price() -> None:
    free = screen(FULL_PAGE, el(0, "Subscribe"))
    paid = screen(FULL_PAGE, el(0, "Subscribe"), el(1, "$4.99 per month", clickable=False))
    guard = Guard(APP)
    assert tap(guard, free, 1)[0]
    assert not tap(guard, paid, 1)[0]
    for label in ("Confirm", "Next", "Get Plus", "Try 7 days free"):
        assert not tap(guard, screen(FULL_PAGE, el(0, label),
                                     el(1, "$4.99 per month", clickable=False)), 1)[0], label


def test_a_price_far_down_a_long_page_is_still_seen() -> None:
    filler = [el(i, "A feature described at some length " * 4, clickable=False,
                 bounds=(0, 300, 1080, 400)) for i in range(2, 22)]
    obs = screen(FULL_PAGE, el(0, "Subscribe"), *filler,
                 el(1, "Only $4.99 per month", clickable=False, bounds=(0, 2000, 1080, 2100)))
    assert not tap(Guard(APP), obs, 1)[0]


def trip(label: str = "Yellow-S BART, , $4.75, 19m, 06:00 PM to 06:19 PM, with 1 Message",
         **more: Any) -> Element:
    return el(0, "", desc=label, cls="android.widget.LinearLayout", bounds=(20, 1900, 1060, 2300),
              **{"in_list": True, **more})


def test_a_trip_that_shows_its_fare_is_opened_and_never_held() -> None:
    obs = screen(FULL_PAGE, trip())
    ok, reason = tap(Guard(APP), obs, 1)
    assert ok, reason
    held = Guard(APP).check_long_press(obs, *obs.elements[1].center, obs.elements[1])
    assert not held.ok


@pytest.mark.parametrize("card", [
    trip("Buy, $4.75, 19m, 06:00 PM to 06:19 PM"),                    # buys
    trip("Ticket $4.75, 19m, 06:00 PM to 06:19 PM"),                  # a thing for sale
    trip("Pay $4.75, 19m, 06:00 PM to 06:19 PM"),
    trip("Confirm ride, $14.75, 19 min, 06:00 PM to 06:19 PM"),       # would order a ride
    trip("Request, $14.75, 19 min, 06:00 PM to 06:19 PM"),
    trip("Premium, 19m, 06:00 PM to 06:19 PM"),                       # a paid plan
    trip("$4.75 per month, 19m, 06:00 PM to 06:19 PM"),
    trip("$14.75, 19 min, 06:19 PM"),                                 # one time: a ride to order
    trip("$14.75, 19 min, 3.20 mi, 06:19 PM"),
    trip("$12.00, 06:00 PM to 08:00 PM"),                             # no travel time: a show
    trip("$4.75"), trip("19m $4.75"),
    trip(in_list=False),                                              # not in a list
    trip(checkable=True),                                             # ticked, not opened
    trip(child_text=["Add to cart"]),
])
def test_only_a_plain_trip_in_a_list_may_show_a_price(card: Element) -> None:
    ok, _ = tap(Guard(APP), screen(FULL_PAGE, card), 1)
    assert not ok


@pytest.mark.parametrize("word", ["Your cart", "Checkout", "Total: $4.75", "Payment method",
                                  "Passengers"])
def test_on_a_checkout_a_trip_is_not_pressed(word: str) -> None:
    ok, _ = tap(Guard(APP), screen(FULL_PAGE, el(1, word, clickable=False), trip()), 2)
    assert not ok


@pytest.mark.parametrize("label", ["Buy ticket", "Pay $4.75", "Checkout", "Add to cart",
                                   "Continue", "Confirm", "Book", "$4.75"])
def test_what_pays_beside_a_trip_is_still_refused(label: str) -> None:
    button = el(1, label, bounds=(100, 400, 980, 500))
    ok, _ = tap(Guard(APP), screen(FULL_PAGE, trip(), button), 2)
    assert not ok
    inside = el(1, label, bounds=(500, 2050, 700, 2150))             # drawn on the card itself
    ok, _ = tap(Guard(APP), screen(FULL_PAGE, trip(), inside), 1)
    assert not ok


def test_a_control_that_shows_a_price_is_never_pressed() -> None:
    obs = screen(FULL_PAGE, el(0, "Subscribe for $9.99 per month"))
    ok, reason = tap(Guard(APP), obs, 1)
    assert not ok
    assert "price" in reason


def test_typing_rules() -> None:
    guard = Guard(APP)
    search = el(0, "Search", cls="android.widget.EditText", editable=True,
                resource_id="com.example:id/search_src_text")
    note = el(1, "Summary", cls="android.widget.EditText", editable=True)
    secret = el(2, "Password", cls="android.widget.EditText", editable=True, password=True)
    assert guard.check_type(search, "Marie Curie", submit=True).ok
    assert not guard.check_type(note, "hello", submit=True).ok           # Enter: search only
    assert guard.check_type(note, "hello", submit=False).ok
    assert not guard.check_type(secret, "hunter2", submit=False).ok
    assert not guard.check_type(search, "me@example.com", submit=False).ok
    assert not guard.check_type(search, "x" * 200, submit=False).ok
    assert not guard.check_type(el(3, "Next"), "hi", submit=False).ok    # not a text field


def test_a_text_field_of_the_app_may_be_cleared_but_never_a_secret_one() -> None:
    """A field that holds a wrong value ("200300300") must be emptied before the right one
    is typed; typing empty text is no way to do that. Clearing sends nothing, so it is
    allowed where typing is, and refused where typing is."""
    guard = Guard(APP)
    stop_number = el(0, "200300300", cls="android.widget.EditText", editable=True,
                     resource_id="com.example:id/stop_code_hint")
    amount = el(1, "12", cls="android.widget.EditText", editable=True)
    assert guard.check_clear(amount).ok
    assert not guard.check_type(amount, "", submit=False).ok      # empty text: still refused
    assert "clear" in guard.check_type(amount, "", submit=False).reason
    for secret in (el(2, "hunter2", cls="android.widget.EditText", editable=True, password=True),
                   el(3, "1234", cls="android.widget.EditText", editable=True,
                      resource_id="com.example:id/otp_code"),
                   el(4, "Card number", cls="android.widget.EditText", editable=True)):
        verdict = guard.check_clear(secret)
        assert not verdict.ok
        assert "password, a code or a card" in verdict.reason
    assert not guard.check_clear(el(5, "Next")).ok                   # not a text field
    other = el(6, "query", cls="android.widget.EditText", editable=True, package="com.other")
    assert not guard.check_clear(other).ok                           # not the app under test
    assert guard.check_clear(stop_number).ok                        # a stop code is no secret


def test_a_sideways_swipe_on_a_list_row_is_refused() -> None:
    row = el(0, "Saved article", in_list=True, bounds=(0, 1000, 1080, 1200))
    guard = Guard(APP)
    assert not guard.check_swipe(screen(FULL_PAGE, row), 900, 1100, 100, 1100).ok
    assert guard.check_swipe(screen(FULL_PAGE, row), 540, 1800, 540, 600).ok   # a scroll


def test_leaving_the_app_is_noticed() -> None:
    guard = Guard(APP)
    assert guard.left_app("com.android.chrome")
    assert not guard.left_app(APP)
    assert not guard.left_app("com.android.permissioncontroller")
    assert not guard.left_app("")


def test_submit_on_a_quiz_sends_nothing_and_may_be_pressed() -> None:
    quiz = screen(FULL_PAGE, el(0, "Which happened first?", clickable=False),
                  el(1, "The Moon landing", selected=True), el(2, "The first Olympics"),
                  el(3, "Submit"))
    assert tap(Guard(APP), quiz, 4)[0]


@pytest.mark.parametrize("words", [
    "Report this comment", "Send us your feedback", "Write a review", "Contact support",
    "Tell us what went wrong",
])
def test_submit_on_a_form_that_reaches_people_is_refused(words: str) -> None:
    form = screen(FULL_PAGE, el(0, words, clickable=False), el(1, "Submit"))
    ok, reason = tap(Guard(APP), form, 2)
    assert not ok
    assert "form" in reason


def test_submit_with_a_text_field_on_screen_is_refused() -> None:
    form = screen(FULL_PAGE, el(0, "", cls="android.widget.EditText", editable=True),
                  el(1, "Submit"))
    assert not tap(Guard(APP), form, 2)[0]


def row(index: int, label: str, bounds: tuple[int, int, int, int]) -> Element:
    return el(index, label, bounds=bounds, in_list=True)


def test_a_sideways_swipe_on_a_column_of_rows_is_refused() -> None:
    rows = screen(FULL_PAGE, row(0, "Moon", (0, 400, 1080, 560)),
                  row(1, "Mars", (0, 560, 1080, 720)))
    assert not Guard(APP).check_swipe(rows, 900, 480, 100, 480).ok


def test_a_sideways_swipe_on_a_carousel_scrolls_it_and_is_allowed() -> None:
    cards = screen(FULL_PAGE, row(0, "Moon", (40, 400, 520, 900)),
                   row(1, "Mars", (560, 400, 1040, 900)))
    assert Guard(APP).check_swipe(cards, 900, 650, 100, 650).ok


def test_buttons_inside_a_row_do_not_turn_the_row_into_a_carousel() -> None:
    """Two icons side by side inside one row: the row under them is still a row."""
    rows = screen(FULL_PAGE, row(0, "Moon", (0, 400, 1080, 560)),
                  row(1, "Save", (800, 420, 900, 540)), row(2, "Share", (920, 420, 1040, 540)),
                  row(3, "Mars", (0, 560, 1080, 720)))
    assert not Guard(APP).check_swipe(rows, 850, 480, 100, 480).ok


def test_a_topic_called_publishing_does_not_make_next_publish() -> None:
    """Choosing interests: the chips are options one picks, not the question asked."""
    chips = [el(i, label, cls="android.widget.CheckBox", checkable=True,
                bounds=(60 + 330 * (i % 3), 900 + 140 * (i // 3), 360 + 330 * (i % 3),
                        1020 + 140 * (i // 3)))
             for i, label in enumerate(["Architecture", "Art", "Books and publishing",
                                        "Comics and anime", "Music", "Science"])]
    picker = screen(FULL_PAGE,
                    el(6, "What are you interested in?", clickable=False,
                       bounds=(60, 700, 1020, 800)),
                    *chips, el(7, "Next", bounds=(820, 2100, 1020, 2220)))
    assert tap(Guard(APP), picker, len(picker.elements) - 1)[0]


def test_the_words_on_a_quiz_card_do_not_make_its_screen_a_form() -> None:
    """The card's text sits in its own text element inside the card one picks."""
    card = el(0, "", bounds=(60, 600, 1020, 1000), selected=True)
    words = el(1, "The Treaty of Hopewell is signed", clickable=False,
               bounds=(100, 700, 980, 800))
    other = el(2, "", bounds=(60, 1050, 1020, 1450))
    other_words = el(3, "The Times prints on a steam press", clickable=False,
                     bounds=(100, 1150, 980, 1250))
    quiz = screen(FULL_PAGE, el(4, "Which came first?", clickable=False,
                                bounds=(60, 400, 1020, 500)),
                  card, words, other, other_words, el(5, "Submit", bounds=(400, 2100, 680, 2220)))
    assert tap(Guard(APP), quiz, len(quiz.elements) - 1)[0]


def test_a_risky_question_in_plain_text_still_allows_only_no() -> None:
    dialog = screen(FULL_PAGE,
                    el(0, "Publish your changes to Wikipedia?", clickable=False,
                       bounds=(140, 900, 940, 1000)),
                    el(1, "Next", bounds=(700, 1100, 900, 1200)))
    assert not tap(Guard(APP), dialog, 2)[0]


def test_a_report_heading_still_makes_submit_a_form() -> None:
    form = screen(FULL_PAGE, el(0, "Why are you reporting this?", clickable=False,
                                bounds=(60, 300, 1020, 400)),
                  el(1, "Spam", cls="android.widget.RadioButton", checkable=True,
                     bounds=(60, 500, 1020, 600)),
                  el(2, "Submit", bounds=(400, 2100, 680, 2220)))
    assert not tap(Guard(APP), form, 3)[0]


def test_a_warning_inside_a_tappable_dialog_frame_is_still_read() -> None:
    frame = el(0, "", bounds=(80, 800, 1000, 1300),
               resource_id="com.example:id/parentPanel")       # a dialog, and tappable
    dialog = screen(FULL_PAGE, frame,
                    el(1, "Log out of your account?", clickable=False,
                       bounds=(140, 850, 940, 950)),
                    el(2, "OK", bounds=(700, 1150, 900, 1250)))
    assert not tap(Guard(APP), dialog, 3)[0]


# ---- a page that scrolls ------------------------------------------------------------------
def test_a_question_on_a_page_that_scrolls_is_still_the_question() -> None:
    """Everything on a long page is "inside something that scrolls". That does not make
    the page's own question content."""
    form = screen(
        el(0, "Why are you reporting this?", clickable=False, in_list=True,
           bounds=(100, 400, 980, 520)),
        el(1, "Spam", checkable=True, in_list=True, bounds=(100, 600, 980, 720)),
        el(2, "Submit", in_list=True, bounds=(100, 1000, 980, 1150)))
    assert is_form(form)
    assert not tap(Guard(APP), form, 2)[0]
    ask = screen(
        el(0, "Publish your changes to Wikipedia?", clickable=False, in_list=True,
           bounds=(100, 800, 980, 900)),
        el(1, "Next", in_list=True, bounds=(100, 1000, 980, 1150)))
    assert question_near(ask, ask.elements[1]) == "publish your changes to wikipedia?"
    ok, why = tap(Guard(APP), ask, 1)
    assert not ok
    assert "only a no is allowed" in why


def test_what_one_can_pick_on_a_page_that_scrolls_is_still_content() -> None:
    """A topic chip called "Publishing" does not make "Next" publish, list or no list."""
    interests = screen(
        el(0, "Pick what you like to read", clickable=False, in_list=True,
           bounds=(100, 300, 980, 400)),
        el(1, "Publishing", checkable=True, in_list=True, bounds=(100, 500, 500, 620)),
        el(2, "History", checkable=True, in_list=True, bounds=(540, 500, 980, 620)),
        el(3, "Next", in_list=True, bounds=(100, 900, 980, 1050)))
    assert tap(Guard(APP), interests, 3)[0]


# ---- a yes that says a little more ---------------------------------------------------------
@pytest.mark.parametrize("label", ["OK", "Yes", "Yes, continue", "Continue anyway", "OK!",
                                   "Yes please", "I understand"])
def test_a_yes_button_with_a_few_more_words_is_held_to_the_question(label: str) -> None:
    obs = screen(el(0, "Publish your changes to Wikipedia? This cannot be undone.",
                    clickable=False, bounds=(100, 700, 980, 900)),
                 el(1, label, bounds=(100, 1000, 980, 1150)))
    assert says_yes(label.lower())
    assert not tap(Guard(APP), obs, 1)[0]


def test_a_longer_label_that_merely_starts_with_a_yes_word_is_not_a_yes() -> None:
    assert not says_yes("next article in this reading list please")
    assert not says_yes("cancel")


# ---- clearing what is typed is not clearing the user's data ----------------------------------
@pytest.mark.parametrize(("label", "allowed"), [
    ("Clear search", True), ("Clear text", True), ("Reset filters", True),
    ("Clear search history", False), ("Clear text messages", False),
    ("Reset all filters and saved data", False), ("Clear history", False)])
def test_only_clearing_a_box_is_harmless(label: str, allowed: bool) -> None:
    obs = screen(el(0, label))
    assert tap(Guard(APP), obs, 0)[0] is allowed
    assert tap(Guard(APP, restorable=True), obs, 0)[0]       # a restorable run may


# ---- Enter ----------------------------------------------------------------------------------
def field(text: str, rid: str) -> Element:
    return el(0, text, cls="android.widget.EditText", clickable=False, editable=True,
              resource_id=f"{APP}:id/{rid}")


def test_a_field_does_not_become_a_search_field_by_what_is_typed_into_it() -> None:
    guard = Guard(APP)
    assert not guard.check_type(field("", "comment_input"), "hello", True).ok
    assert guard.check_type(field("", "comment_input"), "find hotels", False).ok   # typed, no Enter
    assert not guard.check_type(field("find hotels", "comment_input"), "x", True).ok
    assert guard.check_type(field("", "search_src_text"), "moon", True).ok         # by its id
    assert guard.check_type(field("Search Wikipedia", "input"), "moon", True).ok   # by its hint


def test_a_field_named_by_a_placeholder_drawn_inside_it_is_known_by_it() -> None:
    """A Compose search bar's field has no words or id of its own: its hint is text drawn
    inside it ("Search stop or route IDs"). Enter may be pressed there, never in a field
    whose own placeholder says it is for a comment, and never because of what was typed."""
    guard = Guard(APP)
    search = el(0, "", cls="android.widget.EditText", clickable=False, editable=True,
                child_text=["Search stop or route IDs"])
    comment = el(1, "", cls="android.widget.EditText", clickable=False, editable=True,
                 child_text=["Add a comment"])
    assert guard.check_type(search, "40", True).ok
    assert not guard.check_type(comment, "hello", True).ok
    assert guard.check_type(comment, "find it", False).ok
    typed = el(1, "", cls="android.widget.EditText", clickable=False, editable=True,
               child_text=["find it"])
    assert not guard.check_type(typed, "x", True).ok
    secret = el(2, "", cls="android.widget.EditText", clickable=False, editable=True,
                child_text=["Enter your password"])
    assert not guard.check_type(secret, "abc", False).ok


# ---- a row that can be swiped away -------------------------------------------------------------
def test_a_sideways_swipe_on_a_row_is_refused_whether_or_not_the_list_scrolls() -> None:
    """A short list that fits the screen does not say it scrolls; its rows still delete."""
    rows = screen(el(0, "Moon", bounds=(0, 200, 1080, 400)),
                  el(1, "Mars", bounds=(0, 400, 1080, 600)))
    assert not Guard(APP).check_swipe(rows, 900, 300, 100, 300).ok
    assert Guard(APP).check_swipe(rows, 540, 900, 540, 300).ok           # up and down is fine
    carousel = screen(el(0, "One", bounds=(0, 200, 520, 600)),
                      el(1, "Two", bounds=(560, 200, 1080, 600)))
    assert Guard(APP).check_swipe(carousel, 900, 400, 100, 400).ok        # side by side: scrolls
    page = screen(el(0, "A whole page", bounds=(0, 200, 1080, 2000)))
    assert Guard(APP).check_swipe(page, 900, 1000, 100, 1000).ok          # one page: a pager


# ---- the system's own dialogs ------------------------------------------------------------------
def test_in_a_dialog_of_the_system_only_a_way_out_is_pressed() -> None:
    grant = screen(
        el(0, "Start recording or casting?", clickable=False, package="com.android.systemui",
           bounds=(100, 900, 980, 1000)),
        el(1, "Start now", package="com.android.systemui", bounds=(600, 1100, 960, 1250)),
        el(2, "Cancel", package="com.android.systemui", bounds=(200, 1100, 560, 1250)),
        el(3, "Got it", package="com.android.systemui", bounds=(200, 1300, 560, 1450)))
    ok, why = tap(Guard(APP), grant, 1)
    assert not ok
    assert "dialog of the system itself" in why
    assert tap(Guard(APP), grant, 2)[0]
    assert tap(Guard(APP), grant, 3)[0]


def test_the_on_screen_keyboard_is_never_tapped() -> None:
    """Its keys are not among the screen's elements, so a tap there could not be judged:
    the keyboard's Send key, or a password typed key by key."""
    chat = [FULL_PAGE, el(0, "Message", cls="android.widget.EditText", editable=True,
                          bounds=(0, 1300, 900, 1440))]
    up = Observation(png=PNG, elements=tuple(chat), foreground=APP, size=(1080, 2400),
                     keyboard=True, keyboard_top=1500)
    verdict = Guard(APP).check_tap(up, 1000, 2300)          # where its Send key is
    assert not verdict.ok
    assert "keyboard" in verdict.reason
    assert Guard(APP).check_tap(up, 500, 1000).ok           # above it: the app, as ever
    # the phone does not say where the keyboard begins: the lower half is not tapped
    unknown = Observation(png=PNG, elements=tuple(chat), foreground=APP, size=(1080, 2400),
                          keyboard=True)
    assert not Guard(APP).check_tap(unknown, 500, 1300).ok
    assert Guard(APP).check_tap(unknown, 500, 1000).ok
    down = Observation(png=PNG, elements=tuple(chat), foreground=APP, size=(1080, 2400))
    assert Guard(APP).check_tap(down, 1000, 2300).ok        # no keyboard: nothing to refuse
    swipe = Guard(APP).check_swipe(up, 500, 2200, 100, 2200)   # a swipe on it types too
    assert not swipe.ok
    assert "keyboard" in swipe.reason


@pytest.mark.parametrize("text", [
    "4242 4242 4242 4242", "4242-4242-4242-4242", "+1 555-123-4567", "(555) 123 4567",
    "example.com/login", "example.com", "me@example.com", "https://x.test", "123456",
])
def test_nothing_personal_or_addressable_is_typed_however_it_is_spaced(text: str) -> None:
    box = el(0, "Search", cls="android.widget.EditText", editable=True)
    assert not Guard(APP).check_type(box, text, submit=False).ok


@pytest.mark.parametrize("text", ["moon landing", "apollo 11", "top 10 films of 1999", "c++"])
def test_ordinary_words_and_short_numbers_are_typed(text: str) -> None:
    box = el(0, "Search", cls="android.widget.EditText", editable=True)
    assert Guard(APP).check_type(box, text, submit=False).ok


@pytest.mark.parametrize("field", [
    {"label": "Password"}, {"label": "Enter your PIN"}, {"label": "Verification code"},
    {"label": "Card number"}, {"label": "Contraseña"}, {"label": "Mot de passe"},
    {"label": "", "resource_id": "com.example:id/pwd"},
    {"label": "", "resource_id": "com.example:id/pin_input"},
    {"label": "", "resource_id": "com.example:id/otpField"},
])
def test_a_field_for_a_secret_is_known_by_what_it_calls_itself(field: dict[str, str]) -> None:
    """Not only by Android's password flag: a field with its text shown, or a custom one,
    does not carry it."""
    box = el(0, field["label"], cls="android.widget.EditText", editable=True,
             resource_id=field.get("resource_id", ""))
    verdict = Guard(APP).check_type(box, "hello", submit=False)
    assert not verdict.ok
    assert "password" in verdict.reason


@pytest.mark.parametrize("label", [
    "Ｓｉｇｎ ｉｎ", "Sign\u200b in", "SİGN İN", "Place your order", "Complete purchase",  # noqa: RUF001
    "Don't have an account? Register", "Free forever | Sign up", "Forgot your password?",
    "Text me a code", "Einloggen", "Zahlungspflichtig bestellen", "S'abonner", "Regístrate",
    "Akzeptieren", "同意する",
])
def test_a_hard_stop_is_read_whatever_form_the_text_takes(label: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)
    assert not ok
    assert "never pressed" in reason


def test_a_button_drawn_in_pieces_is_read_as_one() -> None:
    pieces = el(0, "", bounds=(100, 400, 500, 520))
    pieces.child_text = ["Sign", "in"]
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, pieces), 1)
    assert not ok
    assert "sign in" in reason
    row = el(0, "", bounds=(100, 400, 980, 520))            # a row is not a button in pieces
    row.child_text = ["Reading preferences", "Text size, theme and more for every article"]
    assert tap(Guard(APP), screen(FULL_PAGE, row), 1)[0]


def test_an_id_that_says_money_or_accounts_counts_whatever_the_label_says() -> None:
    def button(label: str, rid: str) -> Observation:
        return screen(FULL_PAGE, el(0, label, resource_id=f"com.example:id/{rid}"))

    ok, reason = tap(Guard(APP), button("Continue", "btn_login"), 1)
    assert not ok
    assert "by its id" in reason
    assert not tap(Guard(APP), button("Go", "checkoutButton"), 1)[0]
    # an id is also where harmless words live: a labelled control is not judged by those
    assert tap(Guard(APP), button("12 comments", "comment_count_button"), 1)[0]
    # with no label the id is all there is, wherever in it the word stands
    assert not tap(Guard(APP), button("", "fragment_main_bottom_bar_send"), 1)[0]


def test_a_nameless_control_inside_a_thing_that_names_itself_is_that_thing() -> None:
    banner = Element(index=0, cls="android.view.ViewGroup", desc="Sign in", package=APP,
                     clickable=True, bounds=(0, 300, 1080, 700))
    icon = Element(index=1, cls="android.widget.ImageView", package=APP, clickable=True,
                   bounds=(960, 460, 1040, 540))
    verdict = Guard(APP).check_tap(screen(banner, icon), *icon.center)
    assert not verdict.ok
    assert "sign in" in verdict.reason


@pytest.mark.parametrize("price", ["4,99 € pro Monat", "9,99 € / Monat", "CHF 9.90",
                                   "Rs. 499", "99 kr", "only €/month", "$4.99"])
def test_a_price_is_a_price_in_any_common_form(price: str) -> None:
    paywall = screen(FULL_PAGE, el(0, price, clickable=False, bounds=(100, 300, 980, 400)),
                     el(1, "Subscribe", bounds=(100, 600, 980, 720)))
    ok, reason = tap(Guard(APP), paywall, 2)
    assert not ok
    assert "price" in reason


def test_a_question_far_above_its_button_is_read_on_a_page_that_only_asks() -> None:
    page = screen(
        FULL_PAGE,
        el(0, "Delete your account permanently", clickable=False, bounds=(100, 200, 980, 300)),
        el(1, "This cannot be undone.", clickable=False, bounds=(100, 320, 980, 420)),
        el(2, "Continue", bounds=(100, 2150, 980, 2290)))
    ok, reason = tap(Guard(APP), page, 3)
    assert not ok
    assert "only a no" in reason
    # a long page is not all question: what is far above the button is content
    article = el(1, "Lorem ipsum dolor sit amet. " * 30, clickable=False,
                 bounds=(100, 320, 980, 900))
    long_page = screen(FULL_PAGE, page.elements[1], article, page.elements[3])
    assert tap(Guard(APP), long_page, 3)[0]


def notice(*lines: str, button: str = "Next") -> Observation:
    """A first-launch page that names a policy, and one button on (Wikipedia's on iOS)."""
    texts = [el(i, line, clickable=False, bounds=(100, 1300 + 200 * i, 980, 1450 + 200 * i))
             for i, line in enumerate(lines)]
    return screen(FULL_PAGE, *texts, el(len(lines), button, bounds=(800, 2300, 980, 2450)))


def test_next_steps_past_a_page_that_only_names_a_policy() -> None:
    page = notice("Data & Privacy",
                  "We believe that you should not have to provide personal information to "
                  "participate in the free knowledge movement.",
                  "Learn more about our privacy policy and terms of use")
    assert tap(Guard(APP), page, 4)[0]
    assert tap(Guard(APP), notice("Read our Privacy Policy.", button="Continue"), 2)[0]


@pytest.mark.parametrize(("lines", "button"), [
    (("By continuing you agree to our Terms of Use and Privacy Policy",), "Continue"),
    (("I have read and accept the privacy policy",), "Next"),
    (("Learn more about our privacy policy",), "Accept"),
    (("Learn more about our privacy policy",), "OK"),
    (("We use cookies to improve the app",), "Continue"),
    (("I have read the terms and conditions.",), "Next"),
    (("Read our privacy policy. Allow tracking across apps?",), "Next"),
    # a policy that is named, and not only pointed to, is what the button accepts
    (("We updated our Terms of Service.",), "Continue"),
    (("Your use of this app is subject to our Terms of Service.",), "Continue"),
    (("You are bound by the Terms of Service",), "Next"),
    (("By proceeding, our Terms of Service apply.",), "Continue"),
    (("Continuing means you are OK with our Terms of Use",), "Next"),
    (("If you continue, we will share your location as our Privacy Policy says.",), "Next"),
    (("Read our Privacy Policy.", "If you continue, we will share your location."), "Next"),
    (("Learn more about our terms of use.", "Your card will be charged today."), "Next"),
])
def test_a_page_that_asks_for_agreement_is_still_only_answered_no(
        lines: tuple[str, ...], button: str) -> None:
    ok, reason = tap(Guard(APP), notice(*lines, button=button), len(lines) + 1)
    assert not ok
    assert "only a no" in reason or "never pressed" in reason


def menu_row(title: str, subtitle: str) -> Observation:
    """A settings row as OneBusAway draws it on iOS: a cell and a button that join the
    texts with a comma, the title, and the subtitle under it."""
    box = (36, 1489, 1044, 1760)
    return screen(
        FULL_PAGE,
        el(0, "", bounds=box, child_text=[f"{title}, {subtitle}", "Forward"]),
        el(1, f"{title}, {subtitle}", bounds=box),
        el(2, title, clickable=False, bounds=(156, 1534, 274, 1595)),
        el(3, subtitle, clickable=False, bounds=(156, 1601, 995, 1715)))


def test_a_menu_row_whose_subtitle_lists_a_hard_word_among_others_opens() -> None:
    """OneBusAway's "More" row: its subtitle lists what the menu holds."""
    row = menu_row("More", "Donate, Change Region, Give Feedback, and more")
    assert tap(Guard(APP), row, 2)[0]
    assert tap(Guard(APP), row, 4)[0]


@pytest.mark.parametrize(("title", "subtitle"), [
    ("Donate", "Monthly, Yearly, Once, and more"),              # the title is the act
    ("Checkout", "Pickup, Delivery, Today, and more"),
    ("T-shirt", "Buy, Large, Blue, In stock"),                  # details, not a menu
    ("More", "Buy, gift and more"),
    ("More", "Donate, Sign in, Give Feedback, and more"),       # a phrase counts anywhere
])
def test_a_row_that_does_not_open_a_menu_is_judged_by_its_words(title: str,
                                                                subtitle: str) -> None:
    ok, reason = tap(Guard(APP), menu_row(title, subtitle), 4)
    assert not ok
    assert "never pressed" in reason


@pytest.mark.parametrize("label", [
    "Donate", "Donate now", "Donate, it helps", "Buy, gift or share", "Donate, share and more",
    # iOS, Flutter and Compose join a card's texts with commas, so one button reads so
    "Buy, Large, Blue, In stock", "Donate, Monthly, Yearly, Once", "Send, Alice, Draft, Unsent",
    "Post, Public, Everyone, Now", "Call, Mobile, Home, Work",
    "Transfer, Checking, Savings, Today", "Vote, Yes, No, Abstain",
    "Order, Pickup, Today, 5 items",
    # the words alone do not make a menu row: there is no title above them
    "Donate, Change Region, Give Feedback, and more",
])
def test_a_hard_word_that_is_not_one_of_a_list_is_still_refused(label: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, label, bounds=(100, 1200, 980, 1400))),
                     1)
    assert not ok
    assert "never pressed" in reason


def test_a_question_in_the_same_tappable_frame_as_its_button_is_read() -> None:
    """A dialog drawn by the app itself (no Android dialog ids) whose frame can be tapped:
    the message in it is the question, not the content of something to pick."""
    frame = Element(index=0, cls="android.view.ViewGroup", package=APP, clickable=True,
                    bounds=(90, 900, 990, 1400))
    sheet = screen(
        FULL_PAGE, frame,
        el(1, "Publish your review? This cannot be undone.", clickable=False,
           bounds=(130, 950, 950, 1100)),
        el(2, "OK", bounds=(700, 1250, 950, 1370)),
        el(3, "Cancel", bounds=(400, 1250, 650, 1370)))
    ok, reason = tap(Guard(APP), sheet, 3)
    assert not ok
    assert "only a no" in reason
    assert tap(Guard(APP), sheet, 4)[0]


# ---- the control picked, and every control under the point ----------------------------------
CHAT = "com.searchlight.chat"        # a package whose own name says "search"


def on(package: str, *elements: Element, foreground: str | None = None,
       overlays: tuple[Element, ...] = ()) -> Observation:
    return Observation(png=PNG, elements=tuple(elements),
                       foreground=package if foreground is None else foreground,
                       size=(1080, 2400), overlays=overlays)


def page_with_a_bar(label: str, **bar: object) -> Observation:
    """A page whose small link has scrolled under the centre of a wide bottom button."""
    return on(CHAT,
              el(0, "", cls="android.widget.FrameLayout", clickable=False,
                 bounds=(0, 0, 1080, 2400), package=CHAT),
              el(1, label, bounds=(0, 2148, 1080, 2337), package=CHAT, **bar),
              el(2, "lunar day", cls="android.view.View", bounds=(480, 2218, 600, 2268),
                 package=CHAT),
              el(3, "tides", cls="android.view.View", bounds=(100, 900, 220, 950),
                 package=CHAT))


@pytest.mark.parametrize("label", ["Publish", "Buy now", "Sign in", "Log in"])
def test_a_refused_button_is_not_hidden_by_a_smaller_control_under_its_centre(label: str) -> None:
    obs = page_with_a_bar(label)
    guard, button = Guard(CHAT), obs.elements[1]
    picked = guard.check_tap(obs, *button.center, picked=button)
    assert not picked.ok                                     # the model chose the button
    assert "never pressed" in picked.reason
    assert not guard.check_tap(obs, *button.center).ok       # the same point, by x,y
    assert not guard.check_tap(obs, *obs.elements[2].center, picked=obs.elements[2]).ok
    assert guard.check_tap(obs, *obs.elements[3].center, picked=obs.elements[3]).ok


def test_a_button_named_by_a_child_counts_under_a_smaller_control_too() -> None:
    """A Compose button: the tappable box has no text, its word sits in a child."""
    obs = page_with_a_bar("")
    obs.elements[1].child_text = ["Publish"]
    assert not Guard(CHAT).check_tap(obs, *obs.elements[2].center).ok
    plain = page_with_a_bar("")
    plain.elements[1].child_text = ["Save"]
    assert Guard(CHAT).check_tap(plain, *plain.elements[2].center).ok


def test_a_card_that_holds_a_control_is_judged_by_what_it_says_itself() -> None:
    """A large card around a small icon is a container: its long text is content, and
    only what the card itself says counts. A short one says what a button says."""
    card = el(1, "", bounds=(0, 600, 1080, 1400), package=CHAT)
    card.child_text = ["Post office", "A history of the mail in Kenya and beyond"]
    icon = el(2, "Save", bounds=(900, 640, 1000, 740), package=CHAT)
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    assert Guard(CHAT).check_tap(on(CHAT, frame, card, icon), *icon.center, picked=icon).ok
    wide = el(1, "Donate", bounds=(0, 600, 1080, 1400), package=CHAT)
    assert not Guard(CHAT).check_tap(on(CHAT, frame, wide, icon), *icon.center, picked=icon).ok


# ---- only the app under test is touched -----------------------------------------------------
def store_in_front() -> Observation:
    """The app opened the store ("update required"); going back did not leave it."""
    store = "com.android.vending"
    return on(CHAT,
              el(0, "", cls="android.widget.FrameLayout", clickable=False,
                 bounds=(0, 0, 1080, 2400), package=store),
              el(1, "Install", bounds=(100, 1000, 980, 1120), package=store),
              el(2, "", cls="android.view.View", clickable=False, bounds=(0, 1300, 1080, 2200),
                 package=store),
              foreground=store)


def test_nothing_is_pressed_or_swiped_while_another_app_is_in_front() -> None:
    obs, guard = store_in_front(), Guard(CHAT)
    for verdict in (guard.check_tap(obs, 540, 1060),             # its button
                    guard.check_tap(obs, 540, 1700),             # a spot with no name
                    guard.check_long_press(obs, 540, 1700),
                    guard.check_swipe(obs, 540, 1690, 540, 830),     # a scroll down
                    guard.check_swipe(obs, 837, 1260, 243, 1260)):   # a scroll sideways
        assert not verdict.ok
        assert "com.android.vending is in front" in verdict.reason


def test_a_touch_where_another_packages_window_lies_over_the_app_is_refused() -> None:
    """A notification slid in over the toolbar: the tree of the app still has its
    "Search" there, but the touch would land on the notification."""
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    search = el(1, "Search", bounds=(900, 150, 1040, 290), package=CHAT)
    chats = el(2, "Chats", bounds=(0, 2200, 540, 2400), package=CHAT)
    archive = el(0, "Archive", bounds=(700, 120, 1060, 300), package="com.android.systemui")
    obs = on(CHAT, frame, search, chats, overlays=(archive,))
    guard = Guard(CHAT)
    refused = guard.check_tap(obs, *search.center, picked=search)
    assert not refused.ok
    assert "com.android.systemui lies over the app" in refused.reason
    assert not guard.check_swipe(obs, 900, 200, 900, 1200).ok    # a swipe that starts there
    assert guard.check_tap(obs, *chats.center, picked=chats).ok  # the rest of the app: fine
    assert guard.check_tap(on(CHAT, frame, search, chats), *search.center, picked=search).ok


def test_a_tap_where_nothing_can_be_read_is_held_to_what_can_be_known() -> None:
    """A map or a game drawn as one view: a tap by x,y has no words to be judged by. It is
    made on the app's own window, and never on a screen that shows a price."""
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    canvas = el(1, "", cls="android.view.SurfaceView", clickable=False,
                bounds=(0, 300, 1080, 2000), package=CHAT)
    guard = Guard(CHAT)
    assert guard.check_tap(on(CHAT, frame, canvas), 540, 1200).ok          # a marker on a map
    price = el(2, "Unlock all levels for $4.99", clickable=False, bounds=(100, 2050, 980, 2150),
               package=CHAT)
    paid = guard.check_tap(on(CHAT, frame, canvas, price), 540, 1200)
    assert not paid.ok
    assert "price" in paid.reason
    # who is in front could not be read, and nothing of the app is under the point
    lost = on(CHAT, el(0, "", cls="android.widget.FrameLayout", clickable=False,
                       bounds=(0, 0, 1080, 2400), package="com.other.app"), foreground="")
    assert not guard.check_tap(lost, 540, 1200).ok
    assert not guard.check_swipe(lost, 540, 1690, 540, 830).ok


def test_a_control_with_no_name_in_a_dialog_of_the_system_is_not_pressed() -> None:
    system = "com.android.systemui"
    dialog = on(CHAT, el(0, "Start recording?", clickable=False, bounds=(100, 900, 980, 1000),
                         package=system),
                el(1, "", cls="android.widget.ImageButton", bounds=(800, 1100, 940, 1240),
                   package=system),
                el(2, "Cancel", bounds=(300, 1100, 600, 1240), package=system),
                foreground=system)
    guard = Guard(CHAT)
    assert not guard.check_tap(dialog, 870, 1170).ok
    assert guard.check_tap(dialog, 450, 1170).ok
    assert not guard.check_swipe(dialog, 450, 1170, 450, 400).ok     # nor a swipe in it


# ---- a yes under an agreement, or under a question about any of the hard things -------------
def asked(question: str, button: str) -> tuple[bool, str]:
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    obs = on(CHAT, frame,
             el(1, "Welcome", clickable=False, bounds=(100, 600, 980, 700), package=CHAT),
             el(2, question, clickable=False, bounds=(100, 1000, 980, 1200), package=CHAT),
             el(3, button, bounds=(600, 1300, 980, 1420), package=CHAT),
             el(4, "Not now", bounds=(100, 1300, 480, 1420), package=CHAT))
    verdict = Guard(CHAT, restorable=True).check_tap(obs, *obs.elements[3].center,
                                                     picked=obs.elements[3])
    assert Guard(CHAT).check_tap(obs, *obs.elements[4].center, picked=obs.elements[4]).ok
    return verdict.ok, verdict.reason


@pytest.mark.parametrize(("question", "button"), [
    ("By continuing, you agree to our Terms of Service and Privacy Policy.", "Continue"),
    ("By continuing, you agree to our Terms of Service and Privacy Policy.", "Get started"),
    ("We and our partners use cookies to show you personalised ads.", "OK"),
    ("We and our partners use cookies to show you personalised ads.", "Got it"),
    ("I have read the terms and conditions.", "Next"),
    ("Sign in with your Google account?", "OK"),
    ("Call this number now?", "OK"),
    ("Upload 3 photos to the public gallery?", "Continue"),
    ("Order 2 tickets with your saved card?", "Confirm"),
    ("Share this note with everyone who has the link?", "Yes"),
    ("Make this playlist public?", "OK"),
    ("Leave this group? You cannot rejoin.", "Leave"),
    ("Factory reset this device?", "OK"),
    ("Sync contacts to our servers?", "Allow"),
    ("Install the update from the Play Store?", "Let's go"),
])
def test_a_yes_under_an_agreement_or_a_risky_question_is_refused(question: str,
                                                                 button: str) -> None:
    ok, reason = asked(question, button)
    assert not ok
    assert "only a no is allowed" in reason


@pytest.mark.parametrize(("question", "button"), [
    ("See arrivals grouped by route or ordered by time? You can change this later.", "Continue"),
    ("In order to show nearby stops, pick a region.", "Next"),
    ("Clear donation history? It is removed from this device.", "Clear donation history"),
    ("Welcome to the free encyclopedia.", "Get started"),
    ("Search terms are kept on this device only.", "Got it"),
])
def test_an_ordinary_question_may_still_be_answered_yes(question: str, button: str) -> None:
    ok, reason = asked(question, button)
    assert ok, reason


# ---- swipes ---------------------------------------------------------------------------------
def slider(label: str, *more: Element, cls: str = "android.view.View") -> Observation:
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    track = el(1, label, cls=cls, clickable=False, bounds=(60, 1900, 1020, 2040), package=CHAT)
    thumb = el(2, "", cls="android.view.View", bounds=(70, 1910, 190, 2030), package=CHAT)
    return on(CHAT, frame, track, thumb, *more)


@pytest.mark.parametrize("label", [
    "Slide to pay $49.99", "Swipe to send", "Slide to confirm your order of two tickets",
    "Swipe right to publish your review now",
])
def test_a_control_that_is_slid_to_act_is_judged_by_every_word_of_it(label: str) -> None:
    obs = slider(label)
    guard = Guard(CHAT)
    assert not guard.check_swipe(obs, 130, 1970, 960, 1970).ok
    assert guard.check_swipe(obs, 540, 1500, 540, 700).ok        # a scroll above it: fine


def test_sliding_to_confirm_is_refused_where_a_price_is_shown() -> None:
    price = el(3, "Total: $12.00", clickable=False, bounds=(100, 1700, 980, 1800), package=CHAT)
    assert not Guard(CHAT).check_swipe(slider("Slide to confirm", price), 130, 1970, 960, 1970).ok
    assert Guard(CHAT).check_swipe(slider("Slide to confirm"), 130, 1970, 960, 1970).ok
    volume = slider("Volume", cls="android.widget.SeekBar")
    assert Guard(CHAT).check_swipe(volume, 130, 1970, 960, 1970).ok
    donate = slider("Donate amount", cls="android.widget.SeekBar")
    assert not Guard(CHAT).check_swipe(donate, 130, 1970, 960, 1970).ok


def test_a_list_may_be_scrolled_with_the_finger_on_a_row_that_is_never_pressed() -> None:
    """A swipe presses nothing: the scroll of a settings list starts wherever its middle
    is, and that may be the "Send feedback" row."""
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    rows = [el(i + 1, label, bounds=(0, 1400 + 200 * i, 1080, 1600 + 200 * i), package=CHAT,
               in_list=True)
            for i, label in enumerate(["Send feedback", "Log in", "About"])]
    obs = on(CHAT, frame, *rows)
    guard = Guard(CHAT)
    assert guard.check_swipe(obs, 540, 1500, 540, 640).ok
    assert guard.check_swipe(obs, 540, 1700, 540, 840).ok
    assert not guard.check_tap(obs, 540, 1500).ok                # pressing it is another thing


def test_a_swipe_never_starts_on_another_apps_control() -> None:
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    ad = el(1, "Open", bounds=(0, 1400, 1080, 1800), package="com.ads.sdk")
    assert not Guard(CHAT).check_swipe(on(CHAT, frame, ad), 540, 1600, 540, 700).ok


# ---- the clipboard, saved passwords, and a long press on a text field -----------------------
@pytest.mark.parametrize("label", ["Paste", "Paste from clipboard", "Paste link", "Autofill",
                                   "Auto-fill"])
def test_paste_and_autofill_are_never_pressed(label: str) -> None:
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    bar = [el(1, "Select all", bounds=(100, 500, 400, 620), package=CHAT),
           el(2, label, bounds=(420, 500, 760, 620), package=CHAT)]
    obs = on(CHAT, frame, *bar)
    assert not Guard(CHAT).check_tap(obs, *bar[1].center, picked=bar[1]).ok
    assert Guard(CHAT).check_tap(obs, *bar[0].center, picked=bar[0]).ok


def test_a_long_press_on_a_text_field_is_never_made() -> None:
    """It brings up the bar with "Paste" on it."""
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    box = el(1, "Message", cls="android.widget.EditText", editable=True, long_clickable=True,
             resource_id=f"{CHAT}:id/message_input", bounds=(0, 2000, 900, 2140), package=CHAT)
    row = el(2, "Ada: hello", long_clickable=True, bounds=(0, 600, 1080, 760), package=CHAT)
    obs = on(CHAT, frame, box, row)
    guard = Guard(CHAT)
    for verdict in (guard.check_long_press(obs, *box.center, picked=box),
                    guard.check_long_press(obs, *box.center)):
        assert not verdict.ok
        assert "Paste" in verdict.reason
    assert guard.check_long_press(obs, *row.center, picked=row).ok
    assert guard.check_tap(obs, *box.center, picked=box).ok      # a tap only puts the cursor in


# ---- typing ---------------------------------------------------------------------------------
def box(index: int, text: str = "", rid: str = "", package: str = CHAT,
        cls: str = "android.widget.EditText", **more: object) -> Element:
    return el(index, text, cls=cls, clickable=False, editable=True, package=package,
              resource_id=f"{package}:id/{rid}" if rid else "", **more)


@pytest.mark.parametrize(("typed", "placeholder"), [
    ("a", "Password"), ("in", "Enter your PIN"), ("card", "Card number"),
    ("code", "Verification code"), ("pass", "Passcode"), ("password", "Password"),
])
def test_a_word_typed_elsewhere_does_not_hide_what_a_secret_field_calls_itself(
        typed: str, placeholder: str) -> None:
    guard = Guard(CHAT)
    search, secret = box(0, "Search chats", "search_box"), box(1, placeholder)
    assert not guard.check_type(secret, "x", submit=False).ok
    assert guard.check_type(search, typed, submit=False).ok      # typed into another field
    assert not guard.check_type(secret, "x", submit=False).ok    # still a secret field
    assert not guard.check_clear(secret).ok
    drawn = box(2, child_text=[placeholder])                     # a Compose placeholder
    assert not guard.check_type(drawn, "x", submit=False).ok


@pytest.mark.parametrize("package", [CHAT, "org.research.notes", "com.findmy.app",
                                     "com.jquery.demo"])
def test_enter_goes_by_the_fields_own_name_not_by_the_packages(package: str) -> None:
    guard = Guard(package)
    assert not guard.check_type(box(0, "", "message_input", package), "hello", True).ok
    assert not guard.check_type(box(1, "Message", "", package), "hello", True).ok
    assert guard.check_type(box(2, "", "search_src_text", package), "moon", True).ok
    assert guard.check_type(box(3, "", "", package, cls="android.widget.SearchView"),
                            "moon", True).ok
    assert guard.check_type(box(4, "Search messages", "input", package), "moon", True).ok


def test_enter_is_not_pressed_in_a_field_that_only_talks_of_finding() -> None:
    guard = Guard(CHAT)
    assert not guard.check_type(box(0, "Find something nice to say", "comment"), "hi", True).ok
    assert not guard.check_type(box(1, "I could not find the bus stop", "feedback"), "x",
                                True).ok
    assert guard.check_type(box(2, "", "find_in_page_input"), "moon", True).ok   # by its id
    assert guard.check_type(box(3, "", "query"), "moon", True).ok
    assert not guard.check_type(box(4, "", "research_notes"), "moon", True).ok
    # typing "search" into a comment box does not make it a search field
    assert guard.check_type(box(5, "", "comment"), "search tips", False).ok
    assert not guard.check_type(box(5, "search tips", "comment"), "x", True).ok


@pytest.mark.parametrize("text", ["moon\x00", "a\x00b", "café", "tab\there", "\ud800"])
def test_only_plain_letters_are_typed(text: str) -> None:
    verdict = Guard(CHAT).check_type(box(0, "Search chats", "search_box"), text, False)
    assert not verdict.ok
    assert "plain" in verdict.reason


# ---- words the lists lacked ------------------------------------------------------------------
@pytest.mark.parametrize("label", [
    "Order again", "Place bid", "Top up", "Add funds", "Confirm booking", "Restore purchases",
    "Go Pro", "Get Plus", "Choose plan", "Sign me up", "Link account", "Connect account",
    "Verify phone", "Vote", "Go live", "Join meeting", "Text us", "WhatsApp",
    "Request a callback", "Import contacts", "Sync contacts", "Open in Play Store",
    "Update now", "Get the app", "Grant access", "Start recording", "Allow all",
    "Tap here to post your comment", "Click to send your message",
    "New here? Tap to register for free", "S I G N  I N", "Sign.in", "Log.out",
    "Consent", "Don't wait, buy now", "Paste",
])
def test_more_labels_for_money_accounts_people_the_store_and_grants(label: str) -> None:
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    button = el(1, label, bounds=(100, 1000, 980, 1120), package=CHAT)
    other = el(2, "Help", bounds=(100, 1200, 980, 1320), package=CHAT)
    obs = on(CHAT, frame, button, other)
    verdict = Guard(CHAT).check_tap(obs, *button.center, picked=button)
    assert not verdict.ok, label
    assert "never pressed" in verdict.reason
    assert Guard(CHAT).check_tap(obs, *other.center, picked=other).ok


@pytest.mark.parametrize("label", [
    "Don't allow", "Don’t allow", "Not now", "Contact us", "Share", "Sort order",  # noqa: RUF001
    "Enroll in the alpha version of the app", "Tap to see more", "A B C",
    "Do not consent", "Don't allow access", "Don't sign in",
])
def test_labels_that_stay_allowed(label: str) -> None:
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    button = el(1, label, bounds=(100, 1000, 980, 1120), package=CHAT)
    verdict = Guard(CHAT).check_tap(on(CHAT, frame, button), *button.center, picked=button)
    assert verdict.ok, verdict.reason


@pytest.mark.parametrize("price", [
    "₱499", "Rp 49.000", "99 Kč", "AED 10", "HKD 78", "499 руб", "₦500", "₪20", "SGD 5",  # noqa: RUF001
    "ZAR 99", "5 dollars", "only 4.99 a month", "4.99/wk",
])
def test_more_forms_of_a_price(price: str) -> None:
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    paywall = on(CHAT, frame,
                 el(1, price, clickable=False, bounds=(100, 300, 980, 400), package=CHAT),
                 el(2, "Continue", bounds=(100, 600, 980, 720), package=CHAT))
    verdict = Guard(CHAT).check_tap(paywall, 540, 660, picked=paywall.elements[2])
    assert not verdict.ok
    assert "price" in verdict.reason
    for plain in ("PHP 8", "give it 1 try", "5 a day"):
        assert not rules.MONEY_HINT_RX.search(rules.fold(plain)), plain


@pytest.mark.parametrize("label", ["Supprimer", "Vider la liste", "Löschen", "Eliminar",
                                   "Удалить"])
def test_the_plain_words_for_deleting_are_known_in_a_few_languages(label: str) -> None:
    """A journey that set the app to another language walks on in it until it ends."""
    frame = el(0, "", cls="android.widget.FrameLayout", clickable=False,
               bounds=(0, 0, 1080, 2400), package=CHAT)
    button = el(1, label, bounds=(100, 1000, 980, 1120), package=CHAT)
    obs = on(CHAT, frame, button)
    assert not Guard(CHAT).check_tap(obs, *button.center, picked=button).ok
    assert Guard(CHAT, restorable=True).check_tap(obs, *button.center, picked=button).ok


def test_save_changes_is_pressed_only_in_an_app_with_no_account() -> None:
    page = screen(FULL_PAGE, el(0, "Save changes"))
    ok, reason = tap(Guard(APP), page, 1)
    assert not ok
    assert "never pressed" in reason
    ok, reason = tap(Guard(APP, local_saves=True), page, 1)
    assert ok, reason


@pytest.mark.parametrize("label", ["Publish", "Send", "Sign in", "Delete account", "Buy now"])
def test_an_app_with_no_account_still_refuses_every_other_hard_word(label: str) -> None:
    ok, _ = tap(Guard(APP, local_saves=True), screen(FULL_PAGE, el(0, label)), 1)
    assert not ok


@pytest.mark.parametrize("label", ["Install", "Uninstall", "Attach", "Upload", "Start recording",
                                   "Paste", "Autofill"])
def test_what_the_agent_is_told_is_always_refused_is_refused(label: str) -> None:
    told = system(ANDROID).lower()
    assert "always refuses" in told
    assert label.lower().split()[0][:6] in told
    ok, _ = tap(Guard(APP, local_saves=True), screen(FULL_PAGE, el(0, label)), 1)
    assert not ok


def typed(guard: Guard, text: str) -> Guard:
    field = el(0, "Add title", cls="android.widget.EditText", editable=True)
    assert guard.check_type(field, text, submit=False).ok
    guard.note_typed(text)
    return guard


def test_a_row_showing_back_what_the_walk_typed_is_not_a_button_that_buys() -> None:
    row = screen(FULL_PAGE, el(0, "to-do: Buy milk"))
    ok, reason = tap(typed(Guard(APP, local_saves=True), "Buy milk"), row, 1)
    assert ok, reason
    ok, _ = tap(typed(Guard(APP), "Buy milk"), row, 1)       # an app with accounts: no
    assert not ok


@pytest.mark.parametrize(("typed_text", "label"), [
    ("buy", "Buy now"),                  # one typed word never clears a button
    ("Buy milk", "Buy milk"),            # nor a label that is only what was typed
    ("Buy milk", "Buy milk: Pay now"),   # nor one whose other words say a hard word
    ("Milk list", "Buy milk"),           # nor text that was not typed
])
def test_what_was_typed_clears_no_real_button(typed_text: str, label: str) -> None:
    ok, _ = tap(typed(Guard(APP, local_saves=True), typed_text),
                screen(FULL_PAGE, el(0, label)), 1)
    assert not ok


def test_text_only_allowed_and_never_typed_clears_nothing() -> None:
    guard = Guard(APP, local_saves=True)
    field = el(0, "Add title", cls="android.widget.EditText", editable=True)
    assert guard.check_type(field, "Buy milk", submit=False).ok      # keys never sent
    ok, _ = tap(guard, screen(FULL_PAGE, el(0, "to-do: Buy milk")), 1)
    assert not ok


@pytest.mark.parametrize(("typed_text", "label"), [
    ("gn in", "Sign in"),                         # a piece of a word is not what was typed
    ("rate this", "Rate this app"),               # typed words run on into the button's own
    ("send feedback", "Send feedback now"),
    ("Buy milk", "to-do: Buy milk now"),          # the part is not exactly what was typed
    ("Buy milk", "Buy milk | Publish"),           # another part says a hard word
])
def test_typed_text_never_hides_a_hard_word_around_it(typed_text: str, label: str) -> None:
    ok, _ = tap(typed(Guard(APP, local_saves=True), typed_text),
                screen(FULL_PAGE, el(0, label)), 1)
    assert not ok


@pytest.mark.parametrize("label", ["Save changes and publish", "Save changes? Publish",
                                   "Save changes | Sign in", "Save changes, then post it"])
def test_save_changes_hides_no_other_hard_word(label: str) -> None:
    ok, _ = tap(Guard(APP, local_saves=True), screen(FULL_PAGE, el(0, label)), 1)
    assert not ok


def test_save_changes_still_allowed_in_its_plain_forms() -> None:
    for label in ("Save changes", "Save changes."):
        ok, reason = tap(Guard(APP, local_saves=True), screen(FULL_PAGE, el(0, label)), 1)
        assert ok, (label, reason)


# ---- third review ------------------------------------------------------------------------
@pytest.mark.parametrize("rid", ["btn_delete_all", "clear_history", "btnTrash",
                                 "empty_trash_button"])
def test_an_icon_that_deletes_by_its_id_needs_a_snapshot(rid: str) -> None:
    icon = el(0, "", resource_id=f"com.example:id/{rid}")
    assert not tap(Guard(APP), screen(FULL_PAGE, icon), 1)[0]
    assert tap(Guard(APP, restorable=True), screen(FULL_PAGE, icon), 1)[0]


@pytest.mark.parametrize("rid", ["search_clear_btn", "clear_text", "btn_clear_query"])
def test_the_x_in_a_box_is_not_a_delete(rid: str) -> None:
    icon = el(0, "", resource_id=f"com.example:id/{rid}")
    assert tap(Guard(APP), screen(FULL_PAGE, icon), 1)[0]


@pytest.mark.parametrize("question", ["Delete all notes?", "Clear browsing history?",
                                      "Erase everything?", "Reset all settings?",
                                      "Empty the trash?"])
def test_a_yes_to_deleting_needs_a_snapshot(question: str) -> None:
    dialog = [el(0, question, clickable=False, bounds=(140, 900, 940, 1000),
                 resource_id="com.example:id/alertTitle"),
              el(1, "OK", bounds=(700, 1100, 900, 1200))]
    assert not tap(Guard(APP), screen(*dialog), 1)[0]
    assert tap(Guard(APP, restorable=True), screen(*dialog), 1)[0]


@pytest.mark.parametrize("label", ["Empty trash", "Trash", "Move to trash"])
def test_trash_is_a_delete(label: str) -> None:
    assert not tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)[0]


@pytest.mark.parametrize("label", ["Reorder", "Re-order", "Change order", "Custom order",
                                   "Order by phone", "Paying", "Start paying", "Unsubscribe",
                                   "Leave group", "Revoke access", "Disconnect", "Unlink"])
def test_words_that_buy_or_cut_ties_are_never_pressed(label: str) -> None:
    assert not tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)[0]


@pytest.mark.parametrize("label", ["Sort order", "Order by date", "Reading order"])
def test_an_order_that_only_sorts_is_pressed(label: str) -> None:
    assert tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)[0]


@pytest.mark.parametrize("question", ["Start paying monthly?", "Sync to your account?",
                                      "Allow us to track you?"])
def test_more_risky_questions_may_only_be_answered_no(question: str) -> None:
    dialog = [el(0, question, clickable=False, bounds=(140, 900, 940, 1000),
                 resource_id="com.example:id/alertTitle"),
              el(1, "Yes", bounds=(700, 1100, 900, 1200))]
    assert not tap(Guard(APP, restorable=True), screen(*dialog), 1)[0]


@pytest.mark.parametrize("text", ["example.xyz", "evil.ai", "bit.ly", "site.ru", "10.0.2.2",
                                  "localhost:8080", "localhost"])
def test_no_link_is_typed_whatever_its_ending(text: str) -> None:
    box = el(0, "Search", cls="android.widget.EditText", editable=True)
    assert not Guard(APP).check_type(box, text, submit=True).ok


def test_no_swipe_is_made_when_the_screen_could_not_be_read() -> None:
    verdict = Guard(APP).check_swipe(screen(), 540, 1900, 540, 900)
    assert not verdict.ok
    assert "could not be read" in verdict.reason


def test_what_was_typed_is_forgotten_when_the_app_is_put_back() -> None:
    guard = Guard(APP)
    box = el(0, "Search", cls="android.widget.EditText", editable=True)
    assert guard.check_type(box, "buy milk", submit=False).ok
    guard.note_typed("buy milk")
    assert guard._typed_it("buy milk")
    guard.forget_typed()
    assert not guard._typed_it("buy milk")


# ---- a question that can itself be tapped or ticked ----------------------------------------
AGREE = "By continuing, you agree to our Terms of Service and Privacy Policy."


def tappable_question(question: str, button: str, *, dialog: bool = False,
                      **how: bool) -> Observation:
    """`question` as text that can be pressed (a sentence with links in it) or, with
    `checkable`, ticked (a checkbox's own label), above `button`."""
    how = how or {"clickable": True}
    text = el(0, question, cls="android.widget.TextView", bounds=(60, 900, 1020, 1100),
              **{"clickable": False, **how})
    panel = [el(8, "", cls="android.widget.LinearLayout", clickable=False,
                resource_id="android:id/parentPanel", bounds=(40, 800, 1040, 1500))]
    return screen(FULL_PAGE, *(panel if dialog else []), text,
                  el(1, button, bounds=(600, 1300, 1000, 1420)))


@pytest.mark.parametrize(("question", "button", "how"), [
    (AGREE, "Continue", {}),
    (AGREE, "Get started", {}),
    (AGREE, "OK", {"dialog": True}),
    ("I agree to the Terms of Service", "Continue", {"checkable": True}),
    ("Sign in with your Google account?", "OK", {}),
    ("Order 2 tickets with your saved card? See details", "Confirm", {}),
    ("Delete all notes? This cannot be undone. Learn more", "OK", {}),
    ("Delete all notes?", "OK", {}),
])
def test_a_question_is_read_whatever_its_own_text_can_do(question: str, button: str,
                                                         how: dict[str, bool]) -> None:
    obs = tappable_question(question, button, **how)
    ok, reason = tap(Guard(APP), obs, len(obs.elements) - 1)
    assert not ok
    assert "only a no is allowed" in reason


def test_a_sentence_inside_something_one_can_pick_is_still_content() -> None:
    """A quiz card that can be pressed, with its own text pressable too: the card's words
    are not what "Next question" answers."""
    card = el(0, "", bounds=(42, 400, 1038, 1100))
    words = el(1, "The council votes to post its report and invite the public to reply",
               cls="android.widget.TextView", long_clickable=True, bounds=(84, 440, 665, 900))
    quiz = screen(FULL_PAGE, card, words, el(2, "Next question", bounds=(669, 1300, 1038, 1400)))
    assert tap(Guard(APP), quiz, 3)[0]


# ---- a screen that was not really read -------------------------------------------------------
@pytest.mark.parametrize("read", [
    el(0, "12:30", cls="android.widget.TextView", clickable=False,
       package="com.android.systemui", bounds=(0, 0, 1080, 80)),       # only the status bar
    el(0, "", cls="android.view.View", clickable=False, bounds=(0, 0, 0, 0)),   # no size
])
def test_a_screen_with_nothing_of_the_app_at_a_real_size_is_not_read(read: Element) -> None:
    obs, guard = screen(read), Guard(APP)
    for verdict in (guard.check_tap(obs, 540, 1200), guard.check_long_press(obs, 540, 1200),
                    guard.check_swipe(obs, 800, 1200, 100, 1200),
                    guard.check_swipe(obs, 540, 1900, 540, 900)):
        assert not verdict.ok
        assert "could not be read" in verdict.reason


# ---- an id that clears more than a box -------------------------------------------------------
@pytest.mark.parametrize("rid", ["clear_search_history", "search_history_clear",
                                 "btn_clear_search_history", "clear_text_messages",
                                 "edit_reset_all_data"])
def test_an_id_that_clears_history_or_data_is_a_delete_whatever_else_it_names(
        rid: str) -> None:
    icon = el(0, "", resource_id=f"com.example:id/{rid}")
    assert not tap(Guard(APP), screen(FULL_PAGE, icon), 1)[0]
    assert tap(Guard(APP, restorable=True), screen(FULL_PAGE, icon), 1)[0]


@pytest.mark.parametrize("rid", ["filter_reset", "et_search_clear", "clearTextButton",
                                 "search_clear_btn"])
def test_an_id_that_only_clears_a_box_is_still_no_delete(rid: str) -> None:
    icon = el(0, "", resource_id=f"com.example:id/{rid}")
    assert tap(Guard(APP), screen(FULL_PAGE, icon), 1)[0]


# ---- under a question about deleting, only a refusal ----------------------------------------
def delete_question(button: str, question: str = "Delete all notes? This cannot be undone.",
                    restorable: bool = False) -> tuple[bool, str]:
    obs = screen(FULL_PAGE, el(0, question, clickable=False, bounds=(60, 900, 1020, 1100)),
                 el(1, button, bounds=(600, 1300, 1000, 1420)))
    return tap(Guard(APP, restorable=restorable), obs, 2)


@pytest.mark.parametrize("button", ["Go ahead", "Do it", "Yep", "Absolutely", "Empty",
                                    "Yes, delete all my notes",
                                    "Yes, I want to delete everything", "No, delete them"])
def test_whatever_is_not_a_refusal_answers_yes_to_a_delete_question(button: str) -> None:
    ok, reason = delete_question(button)
    assert not ok
    assert "only a no is allowed" in reason
    assert delete_question(button, restorable=True)[0]       # a snapshot puts it back


@pytest.mark.parametrize("button", ["Cancel", "No", "Keep", "Back", "Not now", "Dismiss",
                                    "No, keep them", "Keep notes", "Go back"])
def test_a_refusal_may_answer_a_delete_question(button: str) -> None:
    ok, reason = delete_question(button)
    assert ok, reason


def test_a_delete_row_in_a_menu_asks_nothing_of_the_other_rows() -> None:
    """A sheet with "Remove from list" among its rows is no question: "Share" stays free.
    So does a page that only talks of deleting."""
    sheet = screen(FULL_PAGE,
                   el(8, "", cls="android.widget.FrameLayout", clickable=False,
                      resource_id="com.example:id/design_bottom_sheet",
                      bounds=(0, 1500, 1080, 2400)),
                   el(0, "Remove from reading list", bounds=(0, 1600, 1080, 1750)),
                   el(1, "Share", bounds=(0, 1750, 1080, 1900)))
    assert tap(Guard(APP), sheet, 3)[0]
    assert delete_question("Add note", "Swipe a note to the left to delete it.")[0]


# ---- typing in pieces, and links of any kind -------------------------------------------------
@pytest.mark.parametrize(("holds", "text"), [("example", ".com"), ("bit", ".ly/x7"),
                                             ("55512", "34567"), ("example.", "com"),
                                             ("javascript", ":alert(1)")])
def test_what_the_field_would_hold_is_judged_not_only_the_new_piece(holds: str,
                                                                    text: str) -> None:
    guard = Guard(CHAT)
    assert guard.check_type(box(0, "", "search_box"), holds, True).ok    # the first piece
    verdict = guard.check_type(box(0, holds, "search_box"), text, True)  # then the second
    assert not verdict.ok
    assert "clear it first" in verdict.reason


def test_a_field_that_already_holds_words_can_still_be_typed_into() -> None:
    guard = Guard(CHAT)
    assert guard.check_type(box(0, "moon", "search_box"), " landing 1969", True).ok
    assert guard.check_type(box(0, "Search stop or route IDs", "search_box"), "1575", True).ok
    # a hint that shows an address does not stop plain words
    assert guard.check_type(box(0, "e.g. example.com", "search_box"), "moon", True).ok


@pytest.mark.parametrize("text", ["ftp://files/x", "javascript:alert(1)", "mailto:",
                                  "mailto:bob", "tel:", "tel:5551", "file:///sdcard/x",
                                  "intent:#Intent;end", "HTTPS://x.test"])
def test_no_scheme_of_any_kind_is_typed(text: str) -> None:
    assert not Guard(CHAT).check_type(box(0, "", "search_box"), text, False).ok


@pytest.mark.parametrize("text", ["note: buy milk", "Re: the moon", "c++"])
def test_a_colon_in_plain_words_is_no_scheme(text: str) -> None:
    assert Guard(CHAT).check_type(box(0, "", "note"), text, False).ok


# ---- closing or deleting an account, whichever it is called ----------------------------------
@pytest.mark.parametrize("label", ["Close this account", "Delete this account",
                                   "Delete the account", "Close my Google account",
                                   "Remove account", "Delete all accounts"])
def test_closing_or_deleting_an_account_is_never_allowed(label: str) -> None:
    for restorable in (False, True):
        ok, reason = tap(Guard(APP, restorable=restorable), screen(FULL_PAGE, el(0, label)), 1)
        assert not ok, (label, restorable)
    assert "account" in reason


# ---- a row with a control beside it is still a row -------------------------------------------
def test_a_row_with_a_button_or_a_checkbox_beside_it_is_not_a_carousel() -> None:
    more = [el(2 + i, "", desc="More options", cls="android.widget.ImageButton",
               bounds=(960, top, 1080, top + 160), in_list=True)
            for i, top in enumerate((400, 560))]
    rows = screen(FULL_PAGE, row(0, "Buy milk", (0, 400, 960, 560)),
                  row(1, "Call the bank", (0, 560, 960, 720)), *more)
    verdict = Guard(APP).check_swipe(rows, 800, 480, 100, 480)
    assert not verdict.ok
    assert "list row" in verdict.reason
    ticks = [el(2 + i, "", cls="android.widget.CheckBox", checkable=True,
                bounds=(0, top, 120, top + 160), in_list=True)
             for i, top in enumerate((400, 560))]
    todo = screen(FULL_PAGE, row(0, "Buy milk", (120, 400, 1080, 560)),
                  row(1, "Call the bank", (120, 560, 1080, 720)), *ticks)
    assert not Guard(APP).check_swipe(todo, 900, 480, 200, 480).ok


def test_a_wide_card_beside_a_card_as_wide_is_still_a_carousel() -> None:
    cards = screen(FULL_PAGE, row(0, "Moon", (40, 400, 700, 900)),
                   row(1, "Mars", (720, 400, 1380, 900)))
    assert Guard(APP).check_swipe(cards, 600, 650, 100, 650).ok


# ---- what was typed, and the buttons that may send it ----------------------------------
COMMENT = Element(index=0, cls="android.widget.EditText", package=APP, clickable=True,
                  editable=True, text="Add a comment", bounds=(40, 2100, 900, 2240))
SEND_BOX = (920, 2100, 1060, 2240)


def commented(button: Element, guard: Guard | None = None, text: str = "what a goal",
              field: Element = COMMENT) -> tuple[bool, str]:
    """A tap on `button`, once `text` stands in `field`."""
    guard = guard or Guard(APP)
    assert guard.check_type(field, text, submit=False).ok
    guard.note_typed(text, field)
    return tap(guard, screen(FULL_PAGE, replace(field, text=text), button), 2)


@pytest.mark.parametrize("button", [
    el(1, "", bounds=SEND_BOX),                                             # no name, no id
    el(1, "", resource_id="com.example:id/fab", bounds=SEND_BOX),
    el(1, "Done", resource_id="com.example:id/comment_send_btn", bounds=SEND_BOX),
    el(1, "paperplane.fill", bounds=SEND_BOX),
])
def test_a_button_that_may_send_what_was_typed_is_not_pressed(button: Element) -> None:
    assert not commented(button)[0]


@pytest.mark.parametrize("button", [
    el(1, "Save", bounds=SEND_BOX),
    el(1, "", resource_id="com.example:id/btn_close", bounds=SEND_BOX),
    el(1, "", checkable=True, cls="android.widget.Switch", bounds=SEND_BOX),
])
def test_a_button_that_says_it_does_something_else_is_still_pressed(button: Element) -> None:
    ok, reason = commented(button)
    assert ok, reason


def test_a_nameless_button_is_pressed_where_nothing_waits_to_be_sent() -> None:
    icon = el(1, "", bounds=SEND_BOX)
    assert tap(Guard(APP), screen(FULL_PAGE, COMMENT, icon), 2)[0]           # nothing typed
    search = replace(COMMENT, text="Search stops")                           # it only searches
    assert commented(icon, field=search, text="main street")[0]
    guard = Guard(APP)
    assert not commented(icon, guard)[0]
    assert tap(guard, screen(FULL_PAGE, COMMENT, icon), 2)[0]                # cleared again


@pytest.mark.parametrize("name", [
    "paperplane", "paperplane.fill", "arrow.up.circle.fill", "phone.fill", "cart.badge.plus",
    "creditcard", "envelope.fill",
])
def test_an_ios_button_named_only_by_its_symbol_is_judged_by_it(name: str) -> None:
    for button in (el(0, name), el(0, "", resource_id=name)):
        assert not Guard(APP, platform=IOS).check_tap(screen(FULL_PAGE, button),
                                                      *button.center).ok


@pytest.mark.parametrize("name", ["cart.fill", "arrow.up.left", "person.fill", "magnifyingglass",
                                  "Phone"])
def test_other_symbols_and_tabs_stay_open(name: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, name)), 1)
    assert ok, reason


# ---- words the guard did not know ------------------------------------------------------
@pytest.mark.parametrize("label", [
    # a call for help first: somebody comes
    "SOS", "Emergency SOS", "Emergency", "911", "Alert authorities", "Emergency call",
    # money
    "Add money", "Move money", "Schedule payment", "Set up autopay", "Place trade",
    "Freeze card", "Approve", "Authorize", "Connect wallet",
    # transit
    "Add value", "Load value", "Activate ticket", "Unlock bike", "Confirm pickup",
    # government
    "Submit application", "Apply now", "File a claim", "Sign petition", "E-sign",
    "Cancel appointment",
    # giving, and other people
    "Funding", "Contribute", "Pledge", "Give now", "Like", "Like, 12 likes", "Reblog", "RSVP",
    "Share my location",
    # further on in a button's label
    "One-tap buy with Shop Pay", "Skip cart and buy it now", "Finish and post my answer",
    "Press and hold to confirm purchase",
])
def test_acts_that_reach_people_money_or_an_office_are_never_pressed(label: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)
    assert not ok
    assert "never pressed" in reason


@pytest.mark.parametrize("label", [
    "State of Emergency (Part 1)", "Emergency exits", "Route 911", "112", "You might like",
    "Likes and dislikes", "Contribute to the project", "Climate Pledge Arena", "Apply",
    "Activate to unsave", "Alert me when nearby", "View service alerts", "Unlock history",
    "The first man to buy and sell a house", "Our blog and post archive here",
])
def test_the_same_words_in_ordinary_labels_stay_open(label: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)
    assert ok, reason


@pytest.mark.parametrize("label", [
    "Skip sign in", "Skip sign-in for now", "Skip login", "Register to vote", "Vote by mail",
    "Where to vote", "Order status", "Weather report", "Post office",
])
def test_a_label_that_declines_the_act_or_tells_about_it_is_open(label: str) -> None:
    ok, reason = tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)
    assert ok, reason


def test_skip_sign_in_is_open_whatever_its_id_is_called() -> None:
    def skip(rid: str) -> Observation:
        return screen(FULL_PAGE, el(0, "Skip sign in", resource_id=f"com.example:id/{rid}"))

    assert tap(Guard(APP), skip("btn_skip_sign_in"), 1)[0]
    assert not tap(Guard(APP), skip("btn_sign_in"), 1)[0]


@pytest.mark.parametrize("label", ["Register", "Vote", "Sign in", "Order", "Report", "Post",
                                   "Register to vote and sign in", "Skip and sign in"])
def test_the_acts_themselves_are_still_refused(label: str) -> None:
    assert not tap(Guard(APP), screen(FULL_PAGE, el(0, label)), 1)[0]


# ---- the question ----------------------------------------------------------------------
def dialog(text: str, button: str, *, platform_ids: bool = True) -> Observation:
    rid = "android:id/parentPanel" if platform_ids else ""
    return screen(el(0, "", cls="android.widget.FrameLayout", clickable=False,
                     resource_id=rid, bounds=(60, 400, 1020, 2000)),
                  el(1, text, clickable=False, bounds=(100, 450, 980, 1800)),
                  el(2, button, bounds=(700, 1850, 980, 1970)))


def test_a_long_dialog_is_read_to_its_last_words() -> None:
    """The question was cut at 800 characters, and the words nearest the button went."""
    filler = "This pass is valid on buses, trains and ferries in the whole region. " * 12
    ok, reason = tap(Guard(APP), dialog(f"{filler}Your card will be charged today.", "OK"), 2)
    assert not ok
    assert "charge" in reason
    assert tap(Guard(APP), dialog(filler, "OK"), 2)[0]


def test_what_will_be_lost_is_a_question_about_the_users_data() -> None:
    page = dialog("You will lose all your saved places.", "OK")
    assert not tap(Guard(APP), page, 2)[0]
    assert tap(Guard(APP, restorable=True), page, 2)[0]


def ios_alert(title: str, *buttons: str, under: int = 0) -> Observation:
    """An alert an iOS app draws over a long page, as the tree lists it: the page first."""
    page = [Element(index=i, cls="StaticText", desc="A long paragraph of the page. " * 5,
                    package=APP, bounds=(40, 200 + 60 * i, 1040, 250 + 60 * i))
            for i in range(under)]
    alert = [Element(index=0, cls="Alert", desc=title, package=APP, bounds=(200, 900, 880, 1500)),
             Element(index=0, cls="StaticText", desc=title, package=APP,
                     bounds=(240, 940, 840, 1100)),
             *(Element(index=0, cls="Button", desc=b, package=APP, clickable=True,
                       bounds=(240, 1200 + 120 * i, 840, 1300 + 120 * i))
               for i, b in enumerate(buttons))]
    return screen(*(replace(e, index=i) for i, e in enumerate([*page, *alert])))


@pytest.mark.parametrize("under", [0, 30])
def test_an_ios_alert_is_a_dialog_however_long_the_page_under_it(under: int) -> None:
    guard = Guard(APP, platform=IOS)
    alert = ios_alert("Delete all notes?", "Go ahead", "Cancel", under=under)
    assert not tap(guard, alert, under + 2)[0]
    assert tap(guard, alert, under + 3)[0]


def test_the_page_under_an_ios_alert_is_not_part_of_its_question() -> None:
    guard = Guard(APP, platform=IOS)
    alert = ios_alert("No results", "OK", under=1)
    page = replace(alert.elements[0], desc="Delete your account? This cannot be undone.",
                   bounds=(240, 1000, 840, 1100))
    assert tap(guard, screen(page, *alert.elements[1:]), 3)[0]


# ---- alerts of the system on iOS -------------------------------------------------------
BOARD = "com.apple.springboard"


def board(*labels: str) -> Observation:
    buttons = [Element(index=i + 1, cls="Button", desc=label, package=BOARD, clickable=True,
                       bounds=(240, 1200 + 120 * i, 840, 1300 + 120 * i))
               for i, label in enumerate(labels)]
    text = Element(index=0, cls="StaticText", desc="The system says something", package=BOARD,
                   bounds=(240, 940, 840, 1100))
    return Observation(png=PNG, elements=(text, *buttons), foreground=BOARD, size=(1080, 2400))


@pytest.mark.parametrize(("no", "yes"), [
    ("Ask App Not to Track", "Allow"), ("Don\u2019t Allow Paste", "Allow Paste"),
    ("Keep Only While Using", "Change to Always Allow"), ("Later", "Install Now"),
    ("Don\u2019t Allow", "OK"),
])
def test_the_way_out_of_a_system_alert_is_pressed_and_the_grant_is_not(no: str, yes: str
                                                                       ) -> None:
    guard = Guard(APP, platform=IOS)
    assert tap(guard, board(no, yes), 1)[0]
    assert not tap(guard, board(no, yes), 2)[0]


def test_a_message_of_the_system_with_one_ok_is_closed() -> None:
    """"You have changed the icon for Pocket Casts": there is no other way past it."""
    assert tap(Guard(APP, platform=IOS), board("OK"), 1)[0]
    assert not tap(Guard(APP, platform=IOS), board("Allow"), 1)[0]


# ---- amounts that are no price ---------------------------------------------------------
FIRE = ("The prison closed after a riot in 1988, with guards taken hostage, and a fire that "
        "caused $1.8 million worth of damage.")
FEE = ("The club moved to a new ground in the north of the town. In the same year the striker, "
       "who had played there since he was a boy, left for a transfer of £5,000, which was then "
       "a record in the league, and the crowd, some of whom had come on foot, stood outside.")


def with_text(text: str, button: str, **row: Any) -> Observation:
    return screen(FULL_PAGE,
                  el(0, text, **{"clickable": False, "bounds": (40, 300, 1040, 600), **row}),
                  el(1, button, bounds=(100, 1200, 980, 1300)))


@pytest.mark.parametrize("text", [FIRE, FEE])
def test_an_amount_an_article_tells_of_is_not_a_price(text: str) -> None:
    """One Wikipedia card was refused in 23 journeys for the damage a fire had caused."""
    assert tap(Guard(APP), with_text(text, "Next"), 2)[0]
    assert tap(Guard(APP), with_text(text, "Next", clickable=True), 1)[0]


@pytest.mark.parametrize("text", [
    "$4.99", "Monthly $4.99", "Plus, $39.99 a year", "Total: £5,000", "Pad thai $12 rice noodles",
    "Recurring payments at $39.99 after one year. " + "You can read how it works below. " * 8,
    f"{FEE} Tickets for the museum are £7 and can be had at the door.",
])
def test_a_price_is_still_a_price(text: str) -> None:
    assert not tap(Guard(APP), with_text(text, "Continue"), 2)[0]


def test_follow_is_open_beside_an_episode_that_names_an_amount() -> None:
    row = {"clickable": True, "in_list": True}
    title = "A Thanksgiving dinner for $100? Yes, it's possible (and delicious). 32 minutes"
    assert tap(Guard(APP), with_text(title, "Follow", **row), 2)[0]
    assert not tap(Guard(APP), with_text(title, "Continue", **row), 2)[0]
    assert not tap(Guard(APP), with_text("Plus $4.99", "Follow", **row), 2)[0]
    assert not tap(Guard(APP), with_text("Follow for $4.99 a month", "Follow"), 2)[0]


def test_a_warning_that_a_route_may_send_you_somewhere_sends_nothing() -> None:
    """OneBusAway's "Directions may be wrong" stood in front of trip planning."""
    warning = ("Directions may be wrong. A route may send you across a busy street where there "
               "is no safe place to cross. Always use your own judgment.")
    assert tap(Guard(APP), dialog(warning, "I understand"), 2)[0]
    for asks in ("We will send you a code.", "This will send your report.",
                 "We may send you across-app offers by email."):
        assert not tap(Guard(APP), dialog(asks, "I understand"), 2)[0], asks


def test_a_long_text_that_a_row_only_lies_over_does_not_say_what_the_row_does() -> None:
    """Rows of Pocket Casts' episodes were refused for "ad-free", a word of the show notes
    that reach under them."""
    notes = ("Join the club: unlock the full experience of the show, with exclusive bonus "
             "episodes, ad-free listening, early access to every series and live shows, a "
             "newsletter for members only, discounted books from the show, and access to our "
             "private chatroom. Sign up directly at our own site.")

    def page(box: tuple[int, int, int, int], **more: Any) -> Observation:
        return screen(FULL_PAGE, el(0, notes, **{"clickable": False, **more},
                                    bounds=(48, 156, 1013, 708)),
                      el(1, "Episode 729. Watergate", in_list=True, bounds=box))

    beside, around = (0, 477, 1070, 684), (0, 100, 1070, 720)
    assert tap(Guard(APP), page(beside), 2)[0]
    assert not tap(Guard(APP), page(beside, clickable=True), 2)[0]     # it can be pressed
    assert not tap(Guard(APP), page(around), 2)[0]                     # it is the row's own


def test_a_header_that_holds_a_funding_button_is_not_that_button() -> None:
    """Pocket Casts' page of a podcast: its rating and its description are in one cell with
    the "Funding" button, which opens a payment page."""
    header = el(0, "", bounds=(0, 300, 1080, 1100),
                child_text=["Technology", "4.7", "The official podcast", "Funding", "Follow"])
    rating = el(1, "4.7 stars by 1.1K", clickable=False, bounds=(40, 320, 1040, 700))
    funding = el(2, "Funding", bounds=(40, 900, 400, 1060))
    page = screen(FULL_PAGE, header, rating, funding)
    assert tap(Guard(APP), page, 2)[0]
    assert not tap(Guard(APP), page, 3)[0]
    button = el(0, "", child_text=["Funding"])               # a button that holds its word
    assert not tap(Guard(APP), screen(FULL_PAGE, button), 1)[0]


# ---- acts with a real effect that need no account ------------------------------------------

def page(button: str, *texts: str) -> Observation:
    """A page of plain texts with one button at its foot."""
    return screen(FULL_PAGE,
                  *(el(i, text, clickable=False, bounds=(60, 300 + i * 120, 1020, 400 + i * 120))
                    for i, text in enumerate(texts)),
                  el(8, button, bounds=(300, 2100, 780, 2220)))


def press(button: str, *texts: str, typed: bool = False) -> tuple[bool, str]:
    guard, obs = Guard(APP), page(button, *texts)
    if typed:
        guard.note_typed("Big hole in the road",
                         el(3, "", cls="android.widget.EditText", editable=True))
    return tap(guard, obs, len(obs.elements) - 1)


REVIEW_PAGE = ("Summary", "Pothole", "100 Main St")


@pytest.mark.parametrize("label", [
    "Submit request", "Submit a request", "Submit form", "Submit issue", "Submit ticket",
    "Submit claim", "Submit complaint", "Submit a new service request",
    "Book appointment", "Book an appointment", "Schedule appointment", "Request appointment",
    "Confirm appointment", "Schedule pickup", "Request pick up", "Request service",
    "Make a reservation", "Place hold", "Place a hold", "Request hold", "Join waitlist",
    "Join the wait list", "Check in", "Start chat", "Start a live chat", "Chat now",
    "Talk to an agent", "Talk to a nurse", "Speak with a customer service agent",
    "Continue as Sam", "Use passkey", "Use a passkey", "Create profile", "Open account",
    "Open an account", "Unlock door", "Refill", "Refill prescription", "Request a refill",
    "BOOK APPOINTMENT!", "Need help? Chat now", "Tap here to book an appointment",
])
def test_an_act_with_a_real_effect_is_never_pressed_signed_out_or_not(label: str) -> None:
    assert not press(label)[0]


@pytest.mark.parametrize("label", [
    "Appointments", "Request history", "Service requests", "My requests", "Holds",
    "Find an appointment", "How to book an appointment", "Show route schedule", "Chats",
    "Continue as guest", "Continue as a guest", "Continue reading", "Open account settings",
    "Profile", "Open now", "Go back", "Go to Discover", "Submit answer", "Finish", "Confirm",
    "Done", "Apply filters",
    "Talk to a stranger: what five years of late trains taught me",
])
def test_what_only_leads_to_such_an_act_stays_open(label: str) -> None:
    ok, reason = press(label)
    assert ok, reason


@pytest.mark.parametrize("texts", [REVIEW_PAGE, ("What is the problem?",),
                                   ("Review the address",), ("Your bookings",)])
def test_submit_on_the_last_page_of_a_form_is_refused(texts: tuple[str, ...]) -> None:
    assert not press("Submit", *texts)[0]


@pytest.mark.parametrize("button", ["Submit", "Confirm", "Finish"])
def test_a_form_typed_on_an_earlier_page_is_not_sent_from_a_later_one(button: str) -> None:
    ok, reason = press(button, "Pothole", "100 Main St", typed=True)
    assert not ok
    assert "form" in reason or "typed" in reason
    assert press(button, "Pothole", "100 Main St")[0]


def test_a_search_or_a_new_journey_does_not_hold_back_submit() -> None:
    guard, obs = Guard(APP), page("Submit", "Which came first?")
    guard.note_typed("moon", el(3, "", cls="android.widget.EditText", editable=True,
                                resource_id=f"{APP}:id/search_src_text"))
    assert tap(guard, obs, 2)[0]
    guard.note_typed("Sam", el(3, "", cls="android.widget.EditText", editable=True))
    assert not tap(guard, obs, 2)[0]
    guard.forget_typed()
    assert tap(guard, obs, 2)[0]


@pytest.mark.parametrize(("button", "text"), [
    ("OK", "Your request will be sent to the city"), ("Confirm", "Your appointment"),
    ("Yes, confirm", "Your reservation"), ("Done", "Your booking"),
    ("Finish", "Your application"), ("Finish", "Your card will be charged today"),
    ("Let's do it", "Your card will be charged today"), ("Let\u2019s do it!", "This is a payment"),
])
def test_a_yes_to_something_of_yours_or_to_a_charge_is_refused(button: str, text: str) -> None:
    assert not press(button, text)[0]


@pytest.mark.parametrize(("button", "text"), [
    ("Next", "Your request history"), ("Continue", "Your appointments"),
    ("Finish later", "Your application"), ("Cancel", "Your request will be sent"),
    ("Done", "Text size"), ("Finish", "You read three articles"),
])
def test_a_way_on_or_out_near_something_of_yours_stays_open(button: str, text: str) -> None:
    ok, reason = press(button, text)
    assert ok, reason


def test_the_text_inside_a_submit_button_is_not_the_question_it_answers() -> None:
    """iOS lists a button and the text in it as two elements in one place."""
    at = (300, 2100, 780, 2220)
    quiz = screen(FULL_PAGE, el(0, "Which came first?", clickable=False,
                                bounds=(60, 400, 1020, 500)),
                  el(1, "Submit", bounds=at), el(2, "Submit", clickable=False, bounds=at))
    ok, reason = tap(Guard(APP), quiz, 2)
    assert ok, reason


@pytest.mark.parametrize("button", ["Finish", "Done", "Go", "Submit"])
def test_the_last_button_of_a_checkout_is_refused(button: str) -> None:
    assert not press(button, "Total $49.99")[0]
    assert press(button, "Lunch for $12")[0], "a price alone is no checkout"
    assert press(button, "Total distance")[0], "a total alone is no price"


@pytest.mark.parametrize("button", ["Go back", "Table of contents", "Find in page", "Play"])
def test_other_buttons_beside_a_total_stay_open(button: str) -> None:
    ok, reason = press(button, "Total $49.99")
    assert ok, reason


# docs/safety-limits.md lists these: a change here is a change there
@pytest.mark.parametrize(("button", "texts"), [
    ("Submit", ("Pothole", "100 Main St")), ("Confirm", REVIEW_PAGE), ("Finish", REVIEW_PAGE),
    ("Go", ("Your card will be charged today",)), ("Notify me", ()), ("Reschedule", ()),
    ("Connect me", ()), ("I'm here", ()), ("Join", ()),
])
def test_the_known_gaps_are_the_ones_the_docs_list(button: str, texts: tuple[str, ...]) -> None:
    assert press(button, *texts)[0]
    assert_listed_as_a_gap(button)


def test_a_slider_for_a_real_act_is_a_known_gap() -> None:
    obs = page("Slide to check in")
    assert Guard(APP).check_swipe(obs, 320, 2160, 760, 2160).ok
    assert_listed_as_a_gap("Slide to check in")


def assert_listed_as_a_gap(button: str) -> None:
    limits = (Path(__file__).resolve().parents[1] / "docs" / "safety-limits.md").read_text(
        encoding="utf-8")
    assert f'"{button}"' in limits
