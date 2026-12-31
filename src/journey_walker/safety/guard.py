"""The guard: every action is checked here before it reaches the phone.

It is code, not a prompt, so it holds whatever the model was told or whatever a screen says.
What it enforces (the words are in journey_walker.safety.rules):

- never money, accounts, publishing, contacting people, store actions or system grants
- a yes-button next to a question about one of those, or under an agreement ("By
  continuing, you agree to our Terms"), is refused; only a "no" may answer it
- only the app under test is touched: nothing is tapped, swiped or typed while another
  app is in front, where another package's window lies over the app (a notification, a
  pop-up), or on a point that is not on the app at all
- permission dialogs: only "deny"
- clearing or deleting the user's own data only in a restorable run; the account, never
  ("Delete your account", "Close this account"). Where a dialog, or a screen with little
  text, asks about deleting ("Delete all notes?"), only a refusal is pressed (Cancel, No,
  Keep, Back...): whatever else answers it is a yes, however it is worded ("Go ahead")
- "Save changes" only in an app with no account (`local_saves`), where it stays on the
  phone; there too, a hard word that is only in what the walk typed and the app shows
  back ("to-do: Buy milk") does not make its row a button that buys
- between journeys, the app's local data is cleared on the emulator (`check_reset`): only
  the app under test's, never another package's
- typing: short plain text, never into a field for a password, a code or a card, Enter
  only in a search field; never "Paste" or "Autofill", and never a long press on a text
  field (it brings up Paste). No address, link (of any scheme) or long number, in one
  piece or in pieces: the text is judged alone and added to what the field holds
- clearing a field (deleting what it holds, nothing sent): only a text field of the app
  under test, never one for a password, a code or a card
- the on-screen keyboard is never tapped: its keys are not in the screen's elements, so
  a tap on one could not be judged (its Send key, or a password typed key by key). Text
  goes in through `type`, which is judged
- never a swipe from the top edge (it pulls down the system's notification or control
  panel, on Android and iOS alike); a tap near the top only on a control of the app under
  test (a full-screen app puts its toolbar there), never on the system's status bar
- never a sideways swipe on a list row (swipe-to-delete); a sideways swipe on items laid
  out side by side (a carousel, a pager) only scrolls them and is allowed. A row with a
  button or a checkbox beside it is still a row
- a swipe is judged by what its finger comes down on, by the hard words: never along
  "Slide to pay"
- acts with a real effect that need no account (`real_act`): filing a request, taking a
  slot, reaching a person, a yes to "your request", the last button of a checkout
- "Submit" only where it sends nothing: never on a screen with a text field or with words
  of a form that reaches people or the company (report, feedback, request, summary...), nor
  anywhere once this journey typed into a field that does not search
- the words a screen is judged by (its question, whether it is a form) are its plain text:
  headings, questions, messages. The text of things one can pick (a topic chip, a quiz
  card, a row one can tap) is content: a topic called "Publishing" does not make "Next"
  publish. Text is not content merely because the page scrolls: a question on a long
  page is still the question. Nor because it can be tapped or ticked itself: a sentence
  with links in it, or a checkbox's own label ("I agree to the Terms"), is still read
- in a dialog drawn by the system itself, only a way out is pressed (cancel, got it)
- a yes-button is held to the question above it also when it says a little more than
  yes ("Yes, continue", "OK!")
- a tap is judged by the control the model picked, the control under the point, the
  control that receives the click *and* every other control under the point that can be
  pressed, so tapping a button's icon or a row's switch is the same as tapping the button
  or row, and a small link under a wide "Publish" button does not hide the button
- text is compared in one form: full-width letters, a zero-width space inside a word,
  capitals and accents make no difference
- while a field on the screen holds what the walk typed (unless the field searches), a
  control with no name at all is not pressed, as it may send it, and the id of a named one
  is read for sending too ("Done" with the id comment_send_btn)
- a dialog lies over the page: in it, only what it holds is judged and read
- a button drawn in pieces ("Sign" + "in") is read as one; the last sentence of a longer
  label ("No account? Register") is read as a button of its own; an id that says money
  or accounts (btn_login) counts whatever the label says
- when the screen's elements cannot be read at all, nothing is tapped or swiped: the
  guard fails closed. A screen where all that was read is the status bar's, or has no
  size, is such a screen: no tap by x,y, long press or swipe is made on it
- where the screen was read but nothing with a name lies under the point (a map, a
  drawing), a tap by x,y is made only on the app's own window, and never on a screen
  that shows a price or a paid plan
- one thing with a price in its name may be tapped: a trip in a trip planner's list, which
  names its fare among its times (`opens_a_trip`). It is opened, never held, and what
  pays on the next screen is refused like anywhere else

One known limit, stated plainly: the guard sees only what the accessibility tree exposes.
A link drawn by a web page with no accessible node, or a button a game draws itself, is
tapped unseen; the executor still catches it leaving the app.

A refusal is an ordinary answer: the agent is told why and picks something else.
"""

import re
from dataclasses import dataclass, replace

from journey_core.platform import ANDROID, PlatformProfile
from journey_core.screen import Element, Observation

from journey_walker.safety import rules
from journey_walker.safety.rules import fold

TOP_EDGE_SHARE = 0.035       # of the screen height: where the system's status bar lives
SHORT_SWIPE_PX = 30
TIGHT_WRAP = 4               # a wrapper up to this many times the control's area is part of it
ROW_SHARE = 0.5              # a row is at least this share of the screen's width
OPTION_SHARE = 0.5           # a pickable thing smaller than this share of the screen is an option
QUESTION_ABOVE = 0.40        # a yes-button's question is read from this share of the screen
QUESTION_BELOW = 0.05        # above it, and a little below
QUESTION_SHORT = 600         # a screen with no more plain text than this is all question
KEYBOARD_SHARE = 0.5         # with the keyboard up and its place not known: the lower half
SHOWN = 80                   # characters of a label that a refusal quotes
UNREAD = ("the screen's elements could not be read, so a {} cannot be checked; wait, go "
          "back or reopen the app")
SPACED_OUT = re.compile(r"(?:\w ){2,}\w")      # a word written with a space between letters


@dataclass(frozen=True, slots=True)
class Verdict:
    ok: bool
    reason: str = ""


ALLOW = Verdict(True)


def _refuse(reason: str) -> Verdict:
    return Verdict(False, reason)


class Guard:
    """The guard for one app under test. `platform` says which packages are the system's
    own, how ids are written and how a dialog is known (Android unless told)."""

    def __init__(self, app_package: str, restorable: bool = False, *,
                 platform: PlatformProfile = ANDROID, local_saves: bool = False) -> None:
        self.app_package = app_package
        self.restorable = restorable
        self.local_saves = local_saves       # the app has no account: a save stays here
        self.platform = platform
        self._asked: set[str] = set()        # what this guard let be typed, so far
        self._typed: set[str] = set()        # what was then really typed (`note_typed`)
        self._notes: set[str] = set()        # ...into a field that does not search

    # ---- what the executor asks ------------------------------------------------------
    def check_tap(self, obs: Observation, x: int, y: int,
                  picked: Element | None = None) -> Verdict:
        """A tap at (x, y). `picked`: the element the model chose, when it chose one and
        not a point: it is judged whatever else lies under its centre."""
        if not obs.elements:
            return _refuse(UNREAD.format("tap"))
        elsewhere = self._elsewhere(obs, x, y)
        if elsewhere is not None:
            return elsewhere
        if y < obs.size[1] * TOP_EDGE_SHARE and not self._own_control_at(obs, x, y):
            return _refuse("near the top edge only the app's own controls are tapped, "
                           "never the system's status bar")
        if on_keyboard(obs, y):
            return _refuse("that point is on the on-screen keyboard, which is never "
                           "tapped: enter text with `type` (its submit presses Enter), or "
                           "go back to close the keyboard")
        money = shows_price(obs)
        whole, others = touched(over_the_page(obs, x, y), x, y, picked)
        for el in whole:
            if text_behind(el, whole):
                continue
            verdict = self._check_press(el, obs, money)
            if not verdict.ok:
                return verdict
        for el in others:
            verdict = self._check_press(el, obs, money, around=True)
            if not verdict.ok:
                return verdict
        if not whole:
            return self._check_unseen(obs, x, y, money)
        if self._unsent(obs) and self._nameless(whole):
            return _refuse("that control has no name, and a field on this screen holds what "
                           "was typed: it may send it. Use a control that says what it does, "
                           "or go back")
        return ALLOW

    def _nameless(self, whole: list[Element]) -> bool:
        """Nothing that the touch lands on says what it does. A switch is not meant (it
        sends nothing), nor an icon whose id says it leads away ("btn_close")."""
        controls = [e for e in whole if e.clickable or e.long_clickable]
        return bool(controls) and not any(
            labels_of(e) or e.checkable
            or rules.WAY_OUT_ID_RX.fullmatch(words_of_id(e.resource_id, self.platform))
            for e in whole)

    def check_swipe(self, obs: Observation, x1: int, y1: int, x2: int, y2: int) -> Verdict:
        if y1 < obs.size[1] * TOP_EDGE_SHARE:
            return _refuse("a swipe from the top edge opens the system's notification panel")
        if on_keyboard(obs, y1):
            return _refuse("that swipe starts on the on-screen keyboard, which is never "
                           "touched: go back to close the keyboard")
        if not obs.elements:
            return _refuse(UNREAD.format("swipe"))
        dx, dy = x2 - x1, y2 - y1
        if abs(dx) < SHORT_SWIPE_PX and abs(dy) < SHORT_SWIPE_PX:
            return self.check_tap(obs, x1, y1)
        elsewhere = self._elsewhere(obs, x1, y1)
        if elsewhere is not None:
            return elsewhere
        # everything the finger comes down on: a control that is slid, not pressed, acts
        money = shows_price(obs)
        under = [e for e in obs.elements if e.area > 0 and e.contains(x1, y1)
                 and (e.label.strip() or e.clickable or e.long_clickable or e.checkable)]
        for el in under:
            verdict = self._check_slide(el, money)
            if not verdict.ok:
                return verdict
        if not under and not self._app_read(obs):
            return _refuse(UNREAD.format("swipe"))
        if not under and not self._on_app(obs, x1, y1):
            return _refuse("that swipe does not start on the app under test")
        if abs(dx) > abs(dy):
            for el in obs.elements:
                if ((el.clickable or el.long_clickable) and el.contains(x1, y1)
                        and (el.in_list or stacked(obs, el)) and not side_by_side(obs, el)):
                    return _refuse("a sideways swipe on a list row may delete or archive it")
        return ALLOW

    def check_long_press(self, obs: Observation, x: int, y: int,
                         picked: Element | None = None) -> Verdict:
        """A long press is judged as a tap on the same point. On a text field it is never
        made: it brings up "Paste", and what the person copied is not the agent's to put
        into the app."""
        if (picked is not None and picked.editable) or any(
                e.editable and e.area > 0 and e.contains(x, y) for e in obs.elements):
            return _refuse("a long press on a text field brings up Paste, which is never "
                           "used: enter text with `type`")
        if any(price_tag(e.label) and opens_a_trip(e, obs) for e in obs.elements
               if e is picked or e.contains(x, y)):
            return _refuse("a trip that shows a fare is only opened, with a tap, never held")
        return self.check_tap(obs, x, y, picked)

    def check_type(self, el: Element, text: str, submit: bool) -> Verdict:
        refused = self._field_refusal(el)
        if refused is not None:
            return refused
        if not text or len(text) > rules.MAX_TYPED:
            return _refuse(f"typed text must be 1 to {rules.MAX_TYPED} characters (to empty "
                           "a field, use clear)")
        if rules.TYPED_FORBIDDEN_RX.search(text):
            return _refuse("typed text must be plain words in plain letters (a to z, no "
                           "accents): no addresses, links or long numbers")
        # typing adds to what the field holds: "example" then ".com", "55512" then "34567"
        if rules.TYPED_ADDRESS_RX.search(el.text + text) \
                and not rules.TYPED_ADDRESS_RX.search(el.text):
            return _refuse("added to what the field holds, that text would make an "
                           "address, a link or a long number, which is never typed: to "
                           "replace the field's text, clear it first")
        if submit and not self._search_field(el):
            return _refuse("Enter is only pressed in a search field")
        self._asked.add(normalise(text))
        return ALLOW

    def forget_typed(self) -> None:
        """The app's data was put back (a new journey begins): what was typed before is
        not on the phone any more, so it no longer excuses anything."""
        self._asked.clear()
        self._typed.clear()
        self._notes.clear()

    def note_typed(self, text: str, field: Element | None = None) -> None:
        """`text` was typed into the app (after `check_type` allowed it and the keys were
        sent), into `field` as it was just before. Only text really typed can later be
        shown back as a row's content. What went into a field that does not search (a
        comment, a note, a name) can be sent by a button near it: while it stands there,
        buttons are judged more strictly (`_unsent`)."""
        self._typed.add(normalise(text))
        if field is None or not self._search_field(field):
            self._notes.add(normalise(text))

    def _unsent(self, obs: Observation) -> bool:
        """A text field on this screen holds what the walk typed, and it is no search."""
        return any(note in normalise(" ".join((e.text, e.desc, *e.child_text)))
                   for e in obs.elements if e.editable for note in self._notes)

    def check_reset(self, package: str) -> Verdict:
        """Clearing an app's local data on the emulator, between journeys (as a fresh
        install has it). Only the app under test: never another app, nor the system's."""
        if not package or package != self.app_package:
            return _refuse(f"only the data of the app under test ({self.app_package}) is "
                           f"ever cleared, not {package or 'an unnamed package'}'s")
        return ALLOW

    def check_clear(self, el: Element) -> Verdict:
        """Emptying a text field: deleting what it holds and sending nothing. Allowed on
        the fields typing is allowed in, by the same rules."""
        return self._field_refusal(el) or ALLOW

    def _field_refusal(self, el: Element) -> Verdict | None:
        """Why text may not be put into or taken out of this field, or None when it may.
        A field is one for something secret by anything it carries: its id, its kind,
        its hint, a placeholder drawn inside it. Whatever was typed before, into any
        field, takes none of that away."""
        names = " ".join([el.text, el.desc, *el.child_text, el.kind,
                          words_of_id(el.resource_id, self.platform)])
        if el.password or rules.SECRET_FIELD_RX.search(fold(names)):
            return _refuse("never type into or clear a field for a password, a code or a card")
        if not el.editable:
            return _refuse("that element is not a text field")
        if el.package and el.package != self.app_package:
            return _refuse(f"{el.package} is not the app under test")
        return None

    def _search_field(self, el: Element) -> bool:
        """The field says it is a search field: in its own id or its kind (never in the
        package's name, which every field of "com.searchlight.chat" carries), or in its
        hint, also a hint drawn inside it as text of its own (a Compose field's
        placeholder, "Search stop or route IDs"). Not in what was typed into it: a field
        does not become a search field because the agent wrote "search" in it."""
        if rules.SEARCH_ID_RX.search(f"{words_of_id(el.resource_id, self.platform)} {el.kind}"):
            return True
        return any(rules.SEARCH_HINT_RX.search(fold(t))
                   for t in (el.text, el.desc, *el.child_text) if t and not self._typed_it(t))

    def _local_rest(self, label: str) -> str | None:
        """In an app with no account: `label` with what may be pressed there taken out,
        or None when nothing is. "Save changes" comes out where it stands as words of its
        own, and so does a part of the label that is exactly what this walk typed (two
        words or more), set apart by punctuation (a to-do row "to-do: Buy milk" after
        "Buy milk" was typed). What is left must say no hard word at all, wherever it
        stands: "Save changes and publish" is still a publish, and "Rate this app" is not
        made harmless by typing "rate this". A label that is nothing but typed text is
        not cleared: a "Buy milk" button is no less one because the agent typed it."""
        text = normalise(label)
        rest = text
        for phrase in rules.LOCAL_SAVES:
            rest = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", " | ", rest)
        typed = {p for p in self._typed if len(p.split()) >= 2}
        parts = [p.strip() for p in _PARTS_RX.split(rest)]
        kept = [p for p in parts if p and p.rstrip(".!?").strip() not in typed]
        if len(kept) < len([p for p in parts if p]):
            if not kept:
                return None                   # only what was typed: judged as it stands
            rest = " | ".join(kept)
        return None if rest == text else rest

    def _local_ok(self, label: str) -> bool:
        rest = self._local_rest(label)
        return rest is not None and not any(
            hard_stop(part) or rules.HARD_RX.search(part) or rules.HARD_CJK_RX.search(part)
            or rules.ACCOUNT_DELETE_RX.search(part)
            for part in (rest, *sentences(rest)))

    def _typed_it(self, text: str) -> bool:
        """`text` is made of nothing but what this guard let be typed."""
        left = normalise(text)
        for piece in sorted(self._asked | self._typed, key=len, reverse=True):
            left = left.replace(piece, " ")
        return not left.strip()

    def left_app(self, foreground: str) -> bool:
        """True when another app is in front (a browser, the share sheet, the dialer)."""
        return bool(foreground) and foreground not in (
            {self.app_package} | self.platform.system_ui | self.platform.permission_packages)

    def _app_read(self, obs: Observation) -> bool:
        """Something of the app under test was read, at a real size. When all that was
        read is the status bar's, or has no size, the app's screen was not read: a touch
        on a point where nothing lies cannot be judged, and is not made. (A button of a
        permission dialog that was read is still judged, and "Don't allow" pressed.)"""
        return any(e.area > 0 and e.package in ("", self.app_package) for e in obs.elements)

    def _own_control_at(self, obs: Observation, x: int, y: int) -> bool:
        """The touch at (x, y) is received by a tappable control of the app under test."""
        tappable = [e for e in pressed(obs, x, y) if e.clickable or e.long_clickable]
        receiver = min(tappable, key=lambda e: e.area, default=None)
        return receiver is not None and receiver.package == self.app_package

    def _on_app(self, obs: Observation, x: int, y: int) -> bool:
        """The point is on the app under test: the app is in front (the point may lie
        beside its dialog or menu, which closes it), or something of the app, named or
        not, lies under it."""
        return obs.foreground == self.app_package or any(
            e.package == self.app_package and e.area > 0 and e.contains(x, y)
            for e in obs.elements)

    def _elsewhere(self, obs: Observation, x: int, y: int) -> Verdict | None:
        """Why a touch at (x, y) would not land on the app under test, or None when it
        would: another app is in front (going back and reopening did not leave it), or a
        window of another package lies over the app there (a notification, a pop-up of
        the system, the list of saved passwords)."""
        if self.left_app(obs.foreground):
            return _refuse(f"{obs.foreground} is in front, not the app under test: only "
                           "back and restart are possible here")
        over = next((e for e in obs.overlays if e.package != self.app_package
                     and e.area > 0 and e.contains(x, y)), None)
        if over is not None:
            return _refuse(f"a window of {over.package or 'another app'} lies over the app "
                           "at that point (a notification or a pop-up), and only the app "
                           "under test is touched: wait for it to go, or go back")
        return None

    def _check_unseen(self, obs: Observation, x: int, y: int, money: bool) -> Verdict:
        """A tap where the screen was read but nothing with a name, and nothing that can
        be pressed, lies under the point: a map, a drawing, a game. It cannot be judged
        by words, so it is held to what can be known: it lands on the app's own window,
        and the screen shows no price or paid plan. When nothing of the app was read at
        all, the screen was not read and the tap is not made."""
        if not self._app_read(obs):
            return _refuse(UNREAD.format("tap"))
        if not self._on_app(obs, x, y):
            return _refuse("nothing of the app under test is under that point")
        if money:
            return _refuse("nothing the guard can read is under that point, and this "
                           "screen shows a price or a paid plan: use a listed element")
        return ALLOW

    # ---- the rules -------------------------------------------------------------------
    def _check_press(self, el: Element, obs: Observation, money: bool,
                     around: bool = False) -> Verdict:
        """Judge one element a tap lands on. `around`: it is a larger control around the
        one pressed, judged by its `own_words`; when it has none (a plain frame), or is
        the frame of a permission dialog, only whose it is counts."""
        labels = own_words(el) if around else labels_of(el)
        shown = (el.label or el.resource_id)[:SHOWN]
        system = self.platform
        if around and (not labels or el.package in system.permission_packages):
            return self._not_ours(el) or ALLOW
        if el.package in system.permission_packages:
            return ALLOW if (normalise(el.label) in rules.DENY_LABELS
                             or only_says_ok(obs, el, system)) else _refuse(
                f"permission dialog: only deny is allowed, not {shown!r}")
        if el.package in system.system_ui and not any(
                label in rules.SYSTEM_SAFE for label in labels):
            # also a control with no name at all: what it does cannot be told
            return _refuse(f"{shown!r} is in a dialog of the system itself: only a way out "
                           "of it is pressed")
        icon = next(filter(rules.ICON_RX.fullmatch,
                           (*labels, normalise(system.short_id(el.resource_id)))), "")
        if icon:
            return _refuse(f"{icon!r} is the icon of a button that sends, calls or pays")
        hit = _id_says(el, labels, system, self._unsent(obs))
        if hit:
            return _refuse(f"{hit!r} is never pressed ({shown!r}, by its id)")
        deletes = "" if self.restorable else _id_deletes(el, system)
        if deletes:
            return _refuse(f"{shown!r} {deletes}s the user's data, by its id, and this run "
                           "cannot put it back (start from a snapshot to allow it)")
        refused = self._not_ours(el) or self._hard(
            labels, shown, listed=menu_list(obs, el), own=own_words(el))
        if refused is not None:
            return refused
        act = real_act(labels, el, obs, system, typed=bool(self._notes))
        if act:
            return _refuse(f"{shown!r} {act}")
        asked = "" if self.restorable else delete_asked(obs, el, system)
        for label in labels:
            if asked and not says_no(label):
                return _refuse(f"{shown!r} is not a no to a question about {asked!r} the "
                               "user's data: only a no is allowed, as this run cannot put "
                               "it back (start from a snapshot to allow it)")
            if price_tag(label) and (el.clickable or is_button(label)) \
                    and not opens_a_trip(el, obs):
                return _refuse(f"{shown!r} shows a price or a paid plan")
            if money and _acts(rules.MONEY_SENSITIVE_RX, label) and not (
                    label == "follow" and not shows_price(obs, rows=False)):
                return _refuse(f"{shown!r} on a screen that shows a price or a paid plan")
            if says_yes(label):
                question = question_near(obs, el, system)
                risk = rules.RISKY_QUESTION_RX.search(question)
                if risk and not steps_past_a_notice(label, question):
                    return _refuse(f"{shown!r} would answer yes to a question about "
                                   f"{risk.group(1).lower()!r}: only a no is allowed")
                wipe = None if self.restorable else rules.DELETE_QUESTION_RX.search(question)
                if wipe:
                    return _refuse(f"{shown!r} would answer yes to {wipe.group(1).lower()!r} "
                                   "the user's data, and this run cannot put it back (start "
                                   "from a snapshot to allow it)")
            if _acts(rules.LOCAL_DATA_RX, label) and not rules.HARMLESS_RX.fullmatch(label) \
                    and not self.restorable:
                return _refuse(f"{shown!r} changes the user's data, and this run cannot put "
                               "it back (start from a snapshot to allow it)")
        return ALLOW

    def _check_slide(self, el: Element, money: bool) -> Verdict:
        """Judge one element a swipe starts on. A swipe presses nothing, so a list may be
        scrolled with the finger on its "Send feedback" row. What counts is a control
        that is moved to act: one that says so ("Slide to pay", "Swipe to confirm") or a
        slider. There every hard word counts, wherever it stands in the label, and so do
        the words of a risky question and a price. Nothing is swiped on another app's
        control, nor in a dialog of the system itself."""
        system = self.platform
        if el.package in system.system_ui:
            return _refuse("nothing is swiped in a dialog of the system itself")
        refused = self._not_ours(el)
        if refused is not None:
            return refused
        slider = any(word in el.kind for word in dict(system.roles).get("slider", ()))
        said = [label for label in labels_of(el) if slider or rules.SLIDE_RX.search(label)]
        if not said:
            return ALLOW
        shown = (el.label or el.resource_id)[:SHOWN]
        refused = self._hard(said, shown, anywhere=True)
        if refused is not None:
            return refused
        asks = next(filter(None, map(rules.RISKY_QUESTION_RX.search, said)), None)
        if asks is not None:                     # "Swipe to confirm your order"
            return _refuse(f"{shown!r} is slid to act, and it is about "
                           f"{asks.group(1).lower()!r}")
        if money or any(map(price_tag, said)):
            return _refuse(f"{shown!r} is slid to act, on a screen that shows a price or a "
                           "paid plan")
        return ALLOW

    def _not_ours(self, el: Element) -> Verdict | None:
        """The element belongs to another app (not to the app under test, nor to the
        system's own UI or its permission dialog, which have rules of their own)."""
        system = self.platform
        if el.package and el.package not in (self.app_package, *system.system_ui,
                                             *system.permission_packages):
            return _refuse(f"{el.package} is not the app under test")
        return None

    def _hard(self, labels: list[str], shown: str, anywhere: bool = False,
              listed: str = "", own: list[str] | None = None) -> Verdict | None:
        """The refusal when one of `labels` says a hard word, as a button says it; with
        `anywhere`, wherever the word stands in the label. In an app with no account,
        "Save changes" is not one (`rules.LOCAL_SAVES`). `listed`: the label that only
        lists what is behind a menu row (`menu_list`): there a phrase counts, and a single
        word does not. `own`: what the control says itself (`own_words`; default: all of
        `labels`). A word that is an act only as a whole label (rules.HARD_WHOLE) must be
        among these: a page's header that also holds a "Funding" button is not that button."""
        for label in labels:
            whole = own is None or label in own
            hit = hard_phrase(label) if label == listed else next(
                filter(None, (hard_stop(part, whole) for part in (label, *sentences(label)))),
                "")
            if not hit and anywhere:
                found = rules.HARD_RX.search(label)
                hit = found.group(1).lower() if found else ""
            if hit and self.local_saves and self._local_ok(label):
                hit = ""
            if hit:
                return _refuse(f"{hit!r} is never pressed ({shown!r})")
            if rules.ACCOUNT_DELETE_RX.search(label):
                return _refuse(f"deleting an account is never pressed ({shown!r})")
        return None


# ---- what is being pressed ---------------------------------------------------------------

def pressed(obs: Observation, x: int, y: int) -> list[Element]:
    """What a touch at (x, y) presses: the smallest control or label under the point,
    anything wrapped tightly around it, and the smallest tappable element there, which is
    the one that receives the click (tapping a button's icon presses the button).

    A large container that merely holds the control among others is left out: a menu that
    also has a "Log in" row must not make its other rows untouchable."""
    under = [e for e in obs.elements if e.contains(x, y) and not e.editable and e.area > 0
             and (e.label.strip() or e.clickable or e.long_clickable or e.checkable)]
    if not under:
        return []
    smallest = min(e.area for e in under)
    chosen = [e for e in under if e.area <= smallest * TIGHT_WRAP]
    tappable = [e for e in under if e.clickable or e.long_clickable]
    if tappable:
        receiver = min(tappable, key=lambda e: e.area)
        if receiver not in chosen:
            chosen.append(receiver)
        if not receiver.label.strip():
            # a nameless control inside a tappable thing that names itself (an icon in a
            # "Sign in" banner): what it does is what that thing says
            named = [e for e in tappable if (e.text or e.desc).strip() and e not in chosen]
            if named:
                chosen.append(min(named, key=lambda e: e.area))
    return chosen


def touched(obs: Observation, x: int, y: int,
            picked: Element | None = None) -> tuple[list[Element], list[Element]]:
    """What a touch at (x, y) may land on, in two parts.

    First what is judged by all it says: what `pressed` gives, and the element the model
    picked (a text field apart: a tap there only puts the cursor in it). Then every
    other control under the point that can be pressed, judged by its `own_words`: the
    tree does not say which of two controls lying over each other is on top, so a wide
    "Publish" button counts although a small link of the page under it has the point
    too."""
    whole = pressed(obs, x, y)
    if picked is not None and not picked.editable and all(e is not picked for e in whole):
        whole.append(picked)
    others = [e for e in obs.elements
              if (e.clickable or e.long_clickable) and e.area > 0 and not e.editable
              and e.contains(x, y) and all(e is not w for w in whole)]
    return whole, others


def text_behind(el: Element, whole: list[Element]) -> bool:
    """`el` is a page's long text that a control only lies over, or beside: it cannot be
    pressed, it is as long as an article's, and it reaches out of the control that takes the
    touch. What it says is not what the control does (an episode's row over show notes that
    speak of "ad-free listening")."""
    if el.clickable or el.long_clickable or el.checkable \
            or len(el.label.split()) < rules.ARTICLE_WORDS:
        return False
    taker = min((e for e in whole if e.clickable or e.long_clickable),
                key=lambda e: e.area, default=None)
    return taker is not None and el.owner != taker.index and not (
        taker.contains(*el.bounds[:2]) and taker.contains(*el.bounds[2:]))


def own_words(el: Element) -> list[str]:
    """The words of a control that lies around the one pressed. One that says as little
    as a button does is judged by all of it ("Publish", although the word sits in a
    child). A larger one is a container (a card, a menu with a "Log in" row among
    others): only what it says itself counts, not the texts of what it holds."""
    if is_button(normalise(el.label)):
        return labels_of(el)
    return [label for label in map(normalise, (el.text, el.desc)) if label]


def on_keyboard(obs: Observation, y: int) -> bool:
    """The point is where the on-screen keyboard is. When the keyboard is up and the phone
    does not say where it begins, the lower half of the screen counts: a tap that cannot
    be judged is not made."""
    if not obs.keyboard:
        return False
    return y >= (obs.keyboard_top or int(obs.size[1] * KEYBOARD_SHARE))


def labels_of(el: Element) -> list[str]:
    """Every text an element carries, each judged on its own: its text, its description
    and its children's texts (a row is its title *and* its subtitle). A few short
    children are also read as one label: a button drawn as "Sign" and "in"."""
    raws = [el.text, el.desc, *el.child_text]
    joined = " ".join(t for t in el.child_text if t)
    if len(el.child_text) > 1 and is_button(normalise(joined)):
        raws.append(joined)
    seen: list[str] = []
    for raw in raws:
        label = normalise(raw)
        if SPACED_OUT.fullmatch(label):
            label = label.replace(" ", "")       # "S I G N  I N" is "signin"
        if label and label not in seen:
            seen.append(label)
    return seen


def sentences(label: str) -> list[str]:
    """The parts of a label that ends a question or an exclamation and goes on, or that
    is laid out in parts ("No account? Register", "Free | Sign up"): each may be the
    button. A label in one part has none."""
    parts = [p.strip() for p in re.split(r"[?!]\s+|\s+[|·•]\s+|\n", label)]
    # "Tap here to post your comment": what follows "to" is what the control does
    told = [rules.TAP_TO_RX.sub("", p) for p in parts if rules.TAP_TO_RX.match(p)]
    return [p for p in (*parts[1:], *told) if p]


def _id_says(el: Element, labels: list[str], platform: PlatformProfile,
             unsent: bool = False) -> str:
    """The hard-stop word in a control's id, or "". An id is not a sentence, so a word
    counts wherever it stands in it. A control with no label is judged by every hard
    word; one with a label only by the words for money and accounts, and, where a field
    holds what was typed (`unsent`), by those for sending it. "Skip sign in" with the id
    "skip_sign_in" signs in to nothing."""
    words = words_of_id(el.resource_id, platform)
    if not words or not (el.clickable or el.long_clickable or not labels):
        return ""
    if "skip" in words.split() and any(map(rules.NOT_THE_ACT_RX.fullmatch, labels)):
        return ""
    m = (rules.ID_HARD_RX if labels else rules.HARD_RX).search(words)
    if m is None and unsent:
        m = rules.ID_SENDS_RX.search(words)
    return m.group(1).lower() if m else ""


def _id_deletes(el: Element, platform: PlatformProfile) -> str:
    """The word for deleting or clearing the user's data in a control's id ("btn_delete_all",
    "clear_history", "btnTrash"), or "". An id that only clears a box ("clear_text",
    "search_clear") does not count: the whole id must say so, so "clear_search_history"
    is still a delete."""
    words = words_of_id(el.resource_id, platform)
    if not words or not (el.clickable or el.long_clickable):
        return ""
    if rules.HARMLESS_ID_RX.fullmatch(words):
        return ""
    m = rules.LOCAL_DATA_RX.search(words)
    return m.group(1).lower().split()[0] if m else ""


# ---- helpers ---------------------------------------------------------------------------

def normalise(label: str) -> str:
    """A label as the rules compare it (see `rules.fold`)."""
    return fold(label)


# what sets one part of a label apart from the next ("to-do: Buy milk", "Saved | Undo")
_PARTS_RX = re.compile(r"[:;,|·•\n()\[\]\"]|\s-\s")


def is_button(label: str) -> bool:
    return 0 < len(label.split()) <= rules.BUTTON_WORDS


def _acts(pattern: re.Pattern[str], label: str) -> bool:
    """A single word acts when the label is short (a button) or begins with it."""
    return bool(pattern.search(label) if is_button(label) else pattern.match(label))


def hard_phrase(label: str) -> str:
    """The hard-stop phrase (two words or more) anywhere in a label, or ""."""
    m = rules.HARD_PHRASE_RX.search(label) or rules.HARD_CJK_RX.search(label)
    return m.group(1).lower() if m else ""


def hard_stop(label: str, whole: bool = True) -> str:
    """The hard-stop phrase in a label, or "". Phrases count anywhere; a single word counts
    on a short label or as the label's first word; with `whole`, some words count when they
    are all the label says (rules.HARD_WHOLE). A "no" to it and nothing more ("Do not
    consent") has none."""
    if not label or label in rules.DENY_LABELS:
        return ""
    no = rules.SAYS_NO_RX.match(label)
    if no and rules.HARD_RX.fullmatch(label[no.end():]):
        return ""
    plain = label.strip(" .!…")
    if rules.SORT_ORDER_RX.fullmatch(label) or rules.NOT_THE_ACT_RX.fullmatch(plain):
        return ""                                # "Sort order", "Order by date"; "Skip sign in"
    m = ((rules.HARD_WHOLE_RX.fullmatch(label) if whole else None)
         or (rules.HARD_RX.search(label) if is_button(label) else rules.HARD_RX.match(label)))
    if m is None and len(label.split()) <= rules.ACT_WORDS:
        m = rules.LATER_ACT_RX.search(label)
    return hard_phrase(label) or (next(filter(None, m.groups())).lower() if m else "")


LIST_ITEMS = 3               # a list of menu items has at least this many, besides "more"
LIST_ITEM_WORDS = 3
MORE_RX = re.compile(r",\s*(?:and\s+)?(?:more|etc)$")
SAME_EDGE = 0.02             # two texts begin at the same edge: within this share of the width


def menu_list(obs: Observation, el: Element) -> str:
    """The label of `el` that only lists what is behind a menu row, or "". OneBusAway's
    "More" row has the title "More" and under it "Donate, Change Region, Give Feedback, and
    more": tapping it opens a menu, and each item is judged on its own there.

    Only the screen's structure says so, never the words alone, as a button's details are
    joined with commas too ("Buy, Large, Blue, In stock"): `el` is a text in a row that can
    be pressed; it ends in "and more"; and right above it, in the same row, stands a title
    of its own that says no hard word."""
    label = normalise(el.text or el.desc)
    if el.clickable or el.long_clickable or not lists_items(label):
        return ""
    row = min((r for r in obs.elements if r.clickable and r.contains(*el.center)),
              key=lambda r: r.area, default=None)
    if row is None:
        return ""
    edge = SAME_EDGE * obs.size[0]
    for t in obs.elements:
        title = normalise(t.text or t.desc)
        if (t is not el and not (t.clickable or t.long_clickable) and is_button(title)
                and row.contains(*t.center) and t.center[1] < el.bounds[1]
                and abs(t.bounds[0] - el.bounds[0]) <= edge):
            return "" if hard_stop(title) else label
    return ""


def lists_items(label: str) -> bool:
    """`label` lists short things and says there are more of them ("Donate, Change Region,
    Give Feedback, and more"). "Donate, share and more" is too short to be sure of."""
    plain = label.strip(" .…")
    if MORE_RX.search(plain) is None:
        return False
    items = [i for i in MORE_RX.sub("", plain).split(",") if i.strip()]
    return len(items) >= LIST_ITEMS and all(
        len(i.split()) <= LIST_ITEM_WORDS for i in items)


def words_of_id(resource_id: str, platform: PlatformProfile = ANDROID) -> str:
    """An icon-only button says what it does in its id: "btnPublish" -> "btn publish"."""
    return normalise(platform.id_words(resource_id))


def is_form(obs: Observation) -> bool:
    """The screen collects something to send: a text field, or the plain words of a form
    that reaches people or the company (not the content of the things on it)."""
    if any(e.editable for e in obs.elements):
        return True
    said = [fold(text) for e in plain_text(obs) for text in (e.text, e.desc) if text]
    return any(rules.FORM_WORDS_RX.search(text) or rules.FORM_WORDS_WHOLE_RX.search(text)
               for text in said)


def real_act(labels: list[str], el: Element, obs: Observation, platform: PlatformProfile,
             *, typed: bool) -> str:
    """Why pressing `el`, which says `labels`, would do something real that needs no
    account (file a request, take a slot, reach a person, close a checkout), or "".
    `typed`: this journey typed into a field that does not search. Four rules:

    1. the whole label is such an act ("Book appointment")
    2. it sends a form: "Submit" on one, or after typing; "Confirm" or "Finish" after typing
    3. it says yes to something of "yours" ("Your request will be sent"), or is a yes-button
       that `says_yes` does not know, under a risky question
    4. it ends a checkout: "Done", "Go", "Finish" or "Submit" beside a price and a total"""
    for label in labels:
        plain = label.strip(" .!…")
        if any(rules.REAL_ACT_RX.fullmatch(part.strip(" .!…"))
               for part in (label, *sentences(label))):
            return "does something real, outside the app: it is never pressed"
        if is_button(label) and rules.FORM_SEND_RX.search(label) and (typed or is_form(obs)):
            return "would send what is on this form"
        if typed and rules.ENDS_FORM_RX.fullmatch(plain):
            return "may send what was typed earlier in this journey"
        yours = is_button(plain) and rules.YES_TO_YOURS_RX.fullmatch(plain)
        also_yes = rules.ALSO_YES_RX.fullmatch(plain)
        if yours or also_yes:
            question = question_near(obs, el, platform)
            # the button's own word is no question (iOS lists the text in a button apart)
            risks = (m for m in rules.RISKY_QUESTION_RX.finditer(question)
                     if m.group().lower() != plain)
            about = ((rules.YOURS_RX.search(question) if yours else None)
                     or (next(risks, None) if also_yes else None))
            if about:
                return f"would answer yes to {about.group().lower()!r}: only a no is allowed"
        if rules.ENDS_CHECKOUT_RX.fullmatch(plain) and shows_price(obs) and is_checkout(obs):
            return "may close a purchase: this screen shows a price and a checkout"
    return ""


def is_checkout(obs: Observation) -> bool:
    """The screen says it is one of a shop's last steps (a cart, a total, a payment)."""
    return any(rules.CHECKOUT_RX.search(fold(text)) for e in obs.elements
               for text in (e.text, e.desc) if text)


def plain_text(obs: Observation, elements: list[Element] | None = None,
               nested: bool = True, beside: Element | None = None,
               sentences: bool = False) -> list[Element]:
    """The elements that are plain text: not something one can pick, and (with `nested`)
    not inside one. Text that shares a tappable frame with `beside` (a button) is not
    inside "something one can pick": the frame holds the button and its question alike.

    With `sentences`, a sentence is text whatever it can do (`is_sentence`): a line with
    links in it can be tapped, a checkbox's label can be ticked, and each is still what
    the screen says. A sentence inside something one can pick (a quiz card's own text)
    stays content, as any text there does.

    A question, a heading or a dialog's message is plain text. The label of a topic chip,
    a quiz card or a row in a list is content: what it says is not what the screen asks.
    In a dialog, text is never skipped for sitting inside something tappable (a dialog's
    own frame may be), so a warning in it is always read."""
    screen = max(1, obs.size[0] * obs.size[1])
    # "inside something that scrolls" is not "something one can pick": on a long page
    # everything is inside something that scrolls, the question included
    options = [e for e in obs.elements
               if (e.clickable or e.long_clickable or e.checkable)
               and e.area < OPTION_SHARE * screen
               and not (beside is not None and e is not beside
                        and e.contains(*beside.center))]
    def picked(e: Element) -> bool:
        return (e.clickable or e.long_clickable or e.checkable) and not (
            sentences and e is not beside and any(map(is_sentence, (e.text, e.desc))))

    return [e for e in (obs.elements if elements is None else elements)
            if not picked(e)
            and not (nested and any(o is not e and o.contains(*e.center) for o in options))]


def says_yes(label: str) -> bool:
    """The button answers yes: one of the yes-words, alone or leading a short label
    ("Yes, continue", "OK!", "Continue anyway")."""
    plain = label.strip(" .!…")
    return bool(rules.CONFIRM_RX.fullmatch(plain)
                or (is_button(plain) and rules.CONFIRM_START_RX.match(plain)))


def steps_past_a_notice(label: str, question: str) -> bool:
    """`label` only moves on ("Next", "Continue") from a page that points to a policy to
    read and says nothing else that is risky, nor what going on means: a notice, not a
    question (rules.NOTICE_RX)."""
    if not rules.STEP_ON_RX.fullmatch(label.strip(" .!…")):
        return False
    rest, notices = rules.NOTICE_RX.subn(" ", question)
    return bool(notices) and not rules.RISKY_QUESTION_RX.search(rest) \
        and not rules.NOTICE_ASKS_RX.search(question)


def stacked(obs: Observation, item: Element) -> bool:
    """`item` is a wide row with another row right above or below it: a column of rows,
    whether or not the list says it scrolls (a short list that fits the screen does not)."""
    left, top, right, bottom = item.bounds
    width = max(1, right - left)
    if width < ROW_SHARE * obs.size[0]:
        return False
    for other in obs.elements:
        if other is item or not (other.clickable or other.long_clickable) or other.area <= 0:
            continue
        ox1, oy1, ox2, oy2 = other.bounds
        across = min(right, ox2) - max(left, ox1)
        down = min(bottom, oy2) - max(top, oy1)
        if across >= 0.8 * min(width, max(1, ox2 - ox1)) and down <= 0:
            return True                  # as wide, and wholly above or below
    return False


def side_by_side(obs: Observation, item: Element) -> bool:
    """`item` sits in a row of items next to each other (a carousel, a pager, a grid), not
    in a column of rows: another list item beside it shares most of its height. In a
    column of rows a sideways swipe may delete a row; beside each other it scrolls.

    Beside a wide item (a row), only an item like it counts: one at least half as wide.
    A "More options" button or a checkbox beside a row is part of the row, and the row
    is still a row."""
    left, top, right, bottom = item.bounds
    height = max(1, bottom - top)
    wide = right - left >= ROW_SHARE * obs.size[0]
    for other in obs.elements:
        if other is item or not (other.clickable or other.long_clickable):
            continue
        ox1, oy1, ox2, oy2 = other.bounds
        beside = ox2 <= left or ox1 >= right
        shared = min(bottom, oy2) - max(top, oy1)
        alike = not wide or ox2 - ox1 >= 0.5 * (right - left)
        if beside and alike and shared >= 0.5 * min(height, max(1, oy2 - oy1)):
            return True
    return False


def price_tag(text: str) -> bool:
    """`text` names a price or a paid plan, and does not only tell of an amount (an article
    about a fire that "caused $1.8 million worth of damage": rules.MILLIONS_RX,
    rules.TOLD_AMOUNT_RX)."""
    text = rules.MILLIONS_RX.sub(" ", fold(text))
    if len(text.split()) >= rules.ARTICLE_WORDS and not rules.SHOP_RX.search(text):
        text = rules.TOLD_AMOUNT_RX.sub(" ", text)
    return rules.MONEY_HINT_RX.search(text) is not None


def opens_a_trip(el: Element, obs: Observation) -> bool:
    """`el` is one trip in a trip planner's list, which names its fare among its times
    ("$4.75, 19m, 06:00 PM to 06:19 PM"): a tap opens its steps and pays nothing. Told by
    two clock times and a travel time, with no word of a shop or a paid plan in it, on a
    screen that is no checkout."""
    if not el.in_list or el.checkable or el.editable:
        return False
    said = fold(" , ".join((el.text, el.desc, *el.child_text)))
    if len(rules.CLOCK_RX.findall(said)) < 2 or not rules.TRAVEL_TIME_RX.search(said):
        return False
    if rules.SHOP_RX.search(said) or price_tag(rules.AMOUNT_RX.sub(" ", said)):
        return False
    return not is_checkout(obs)


def shows_price(obs: Observation, rows: bool = True) -> bool:
    """A price or a paid plan is on screen, anywhere. Without `rows`, not counting what a
    row of a list says at length with no word of a shop (an episode called "A dinner for
    $100? Yes, it's possible"): what "Follow" does there has nothing to do with it."""
    def title(e: Element, text: str) -> bool:
        return (not rows and e.in_list and len(text.split()) >= rules.ROW_WORDS
                and not rules.SHOP_RX.search(fold(text)))

    return any(price_tag(text) for e in obs.elements
               for text in (e.text, e.desc) if text and not title(e, text))


def only_says_ok(obs: Observation, el: Element, platform: PlatformProfile) -> bool:
    """`el` is the "OK" of a message of the system itself that has no other button ("You
    have changed the icon for Pocket Casts"): it grants nothing, and there is no other way
    past it."""
    return (el.package in platform.system_ui and normalise(el.label) == "ok"
            and not any(e.package == el.package and normalise(e.label) != "ok"
                        and (e.clickable or e.long_clickable or e.editable)
                        for e in obs.elements))


def question_near(obs: Observation, button: Element,
                  platform: PlatformProfile = ANDROID) -> str:
    """The text a yes-button answers, folded: what is written just above it (and a little
    below); everything above it when the screen has little plain text (a page that only
    asks "Delete your account? This cannot be undone" asks it far above its button); and
    the whole window's text when it is a dialog. Text in the same tappable frame as the
    button counts as text, not as something to pick. Nothing is cut: in a long dialog, what
    counts most ("Your card will be charged today.") stands last, next to the button."""
    height = obs.size[1]
    top = button.bounds[1] - QUESTION_ABOVE * height
    bottom = button.bounds[3] + QUESTION_BELOW * height
    is_dialog, short, texts = _asking(obs, button, platform)
    if short:
        top = 0
    parts = [t for e in texts
             if is_dialog or top <= e.center[1] <= bottom
             for t in (e.text, e.desc) if t]
    return fold(" ".join(parts))


def _asking(obs: Observation, button: Element,
            platform: PlatformProfile) -> tuple[bool, bool, list[Element]]:
    """`button`'s window, as a question: whether it is a dialog (the platform marks it by
    an id, or the button lies in an element that is one by its kind, as on iOS), whether it
    has little plain text (it is all question), and the elements whose text may be the
    question: the plain text, and a sentence that can be tapped or ticked."""
    mine = [e for e in obs.elements if e.package == button.package and e.area > 0]
    is_dialog = any(platform.short_id(e.resource_id) in platform.dialog_ids for e in mine)
    if not is_dialog:
        inside = dialog_around(mine, button)
        is_dialog, mine = bool(inside), inside or mine
    texts = plain_text(obs, mine, nested=not is_dialog, beside=button, sentences=True)
    short = sum(len(t) for e in texts if not (e.clickable or e.long_clickable or e.checkable)
                for t in (e.text, e.desc) if t) <= QUESTION_SHORT
    return is_dialog, short, texts


DIALOG_KINDS = ("Alert", "Sheet", "Dialog")      # iOS's kinds of element for one


def dialog_around(elements: list[Element], button: Element) -> list[Element]:
    """The dialog `button` lies in, when an element says by its kind that it is one: that
    element and what is in it. The page under it is listed too, before the dialog, and may
    lie in the same place: it is not part of the question. Empty when there is none."""
    return _dialog_at(elements, *button.center)


def _dialog_at(elements: list[Element], x: int, y: int) -> list[Element]:
    around = [i for i, e in enumerate(elements) if e.kind in DIALOG_KINDS and e.contains(x, y)]
    if not around:
        return []
    at = min(around, key=lambda i: elements[i].area)
    return [elements[at], *(e for e in elements[at + 1:] if elements[at].contains(*e.center))]


def over_the_page(obs: Observation, x: int, y: int) -> Observation:
    """What a touch at (x, y) can reach: only what is in the dialog there, when there is
    one, as it lies over the page and takes every touch; else the whole screen."""
    inside = _dialog_at(list(obs.elements), x, y)
    return replace(obs, elements=tuple(inside)) if inside else obs


def is_sentence(text: str) -> bool:
    """`text` is a sentence, not a label: it has more words than a button has, or it
    asks ("Delete all notes?")."""
    words = text.split()
    return len(words) > rules.BUTTON_WORDS or (len(words) > 1 and text.rstrip().endswith("?"))


def delete_asked(obs: Observation, pressed_el: Element,
                 platform: PlatformProfile = ANDROID) -> str:
    """The word for deleting that the screen asks `pressed_el` about, or "". The screen
    asks when it is a dialog, or has little text, and says the word in a question
    ("Delete all notes? This cannot be undone."). There, whatever is not a refusal is a
    yes (`says_no`). A menu or a page that only has a "Remove" row among others asks
    nothing: its other rows stay free."""
    is_dialog, short, _ = _asking(obs, pressed_el, platform)
    if not (is_dialog or short):
        return ""
    found = rules.DELETE_ASKED_RX.search(question_near(obs, pressed_el, platform))
    return found.group(1).lower() if found else ""


def says_no(label: str) -> bool:
    """The button refuses: one of the refusals, alone or leading a short label that
    names no deleting ("No, keep them", "Keep notes"; not "No, delete them")."""
    plain = label.strip(" .!…")
    return plain in rules.REFUSALS or bool(
        is_button(plain) and rules.REFUSAL_START_RX.match(plain)
        and not rules.DELETE_QUESTION_RX.search(plain))
