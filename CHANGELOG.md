# Changelog

## Unreleased

- Guard, refused now: acts with a real effect that need no account, when they are the whole
  label ("Submit request", "Book appointment", "Place hold", "Start chat", "Continue as
  Sam"...). "Submit", "Confirm" and "Finish" once the journey typed into a field that is not
  a search. A yes to "your request" or "your appointment". "Done", "Go", "Finish" and
  "Submit" beside a price and a total. A walk in an app with bookings or city services may
  end "blocked" sooner.
- The docs list the labels that still pass.
- `Phone`, what a walk needs from a device, lives in `device/port.py` beside `Device`.
  `journey_walker.walk.Phone` still works.
- The picture and the README say that iOS simulators work too.

## 0.4.1 (2026-12-29)

- iOS: a page that XCUITest leaves out because a closed side menu is marked modal is read
  whole. Before, such a screen listed next to nothing, and the model took it for a splash
  screen. What an open modal view covers stays out of the list. This uses a private XCTest
  setting; where it is missing the screen is read as before.
- What lies past the edge of the screen (iOS lists it too) is marked "below the screen" for
  the model and is never touched; a scroll starts on the part of a list that shows. Such
  touches landed on the edge, where iOS opens the app switcher.

## 0.4.0 (2026-12-28)

- The model is told when a control is covered by another (the end of a bottom sheet under a
  tab bar), where a tap would press the other one.
- Guard: a trip in a trip planner's list may be opened although it shows its fare. What
  buys, pays or adds to a cart is refused as before.
- Scrolling a bottom sheet's thin handle drags it half a screen, so a sheet can be opened.

## 0.3.0 (2026-12-22)

### New

- Android: elements the app keeps from screen readers (a closed side menu) are marked
  `hidden` in the saved screens, from a second, compressed dump. The guard still judges
  them. Needs the next mobile-journey-core (`Element.hidden`).

### Changed

- The README says how the walk finds its way: by sight, not with a screen reader.
- **Walking on a real iPhone is switched off.** 0.2.1 announced it, but a walk there could
  not start, and resetting the app between journeys would have deleted its data. It is
  now refused at once, before the model is asked and before anything is pressed or
  removed. `WALKER_IOS_APP` is gone. `listen` on an iPhone stays.

### Fixed

- Guard, refused now: calls for help ("SOS", "911", "Alert authorities"); more words for
  money, offices, tickets and posting ("Approve", "File a claim", "Activate ticket",
  "Reblog"); an act later in a label ("Skip cart and buy it now"); iOS buttons named only by
  their symbol (`paperplane.fill`); an unnamed button, or one whose id says "send", while a
  field on the screen holds what was typed; OK under "You will lose all your saved places".
- Guard: the question in a long dialog is read to its end. It was cut at 800 characters, so
  the words nearest the button were lost. An alert drawn by an iOS app is known as a dialog,
  however long the page under it.
- Guard, allowed now: "Skip sign in", "Register to vote", "Vote by mail", "Order status" and
  a few like them; buttons beside an article that tells of millions, and "Follow" beside an
  episode title with an amount in it; a row that lies over a page's long text that says
  "ad-free"; OneBusAway's warning that a route "may send you across
  a busy street"; on iOS the way out of the tracking, paste and "always allow" alerts, and
  the OK of a system message that has no other button.
- iOS: a text view that holds text is judged by its words until it is being typed in. A tap
  on "Sign in to continue" was never judged, and a text to read made "Submit" refused.
- Of several fields without an id, the one that was tapped is judged, typed in and cleared.
  It used to be the first.
- A plain `kill` or a closed terminal puts light mode and the screen reader back, as Ctrl-C
  does.
- iOS: the screen size follows the phone when it is turned.
- iOS: a web view is always listed, before its content, so a check can leave a web page
  out.
- `listen` never swipes unless the phone says the screen reader is running, asked before
  every swipe. On an iPhone with VoiceOver off it used to swipe the app itself, up to 60
  times; on Android nothing checked that TalkBack had started.
- `listen` no longer stops at the second control with the same name, and no longer calls
  that the whole screen. "Came back to the start" now needs the first three stops to be
  heard again in order. Check older listens that ended this way: they may be short.
- iOS: on a real iPhone `accounts()` no longer says "none"; it says it cannot tell.
- iOS simulator: while an app is reset, its bundle is kept until the new install is seen.
  It used to be lost when the install failed.
- Guard: two rules of 0.2.0 were too wide and are narrow now. A button whose details are
  joined with commas ("Buy, Large, Blue, In stock") is refused again: only the subtitle of
  a menu row, under a harmless title, may list a risky word. "Next" and "Continue" under
  terms ("Your use of this app is subject to our Terms of Service") are refused again: only
  a page that points to a policy to read may be stepped past.
- iOS: the walk knows when another app is in front. Before, Safari or the home screen
  looked like a system alert, so a journey that ended on a payment page in Safari was
  marked completed. The way back is now to bring the app to the front, never a swipe
  inside the other app.
- A journey whose last move opened another app is not "completed" any more, on both
  platforms. It ends "partial", stopped by `left_app`.
- A claim is saved as "unverified" until the second look has confirmed it. A crash between
  the two no longer leaves a "completed" that nothing confirmed.
- iOS: the local port the runner talks to now needs a secret made for each run. Any
  program on the Mac could answer for the phone before. A command that timed out is
  dropped; it used to be carried out later, on another screen.
- iOS: the runner is built again when its source has changed. An upgrade used to keep the
  old one.

## 0.2.1 (2026-12-13)

- iOS text size: the simulator's preferred content size stands for Android's font scale,
  so the second pass captures larger text on iOS (200% is accessibility-large).
- iOS: what can be pressed can take focus (Full Keyboard Access), so keyboard checks no
  longer call every button unreachable.
- **A real iPhone.** `--serial` can name a connected iPhone: the runner is signed with
  `WALKER_IOS_TEAM` and talks to the Mac over the cable; `WALKER_IOS_APP` reinstalls the
  app between journeys. The phone's own settings are never changed.
- **`listen --platform ios`** hears a screen with the real VoiceOver on an iPhone, read from
  its Caption Panel. The listen loop is now shared by both platforms
  (`device/listening.py`).

## 0.2.0 (2026-12-13)

- **New: iOS.** `--platform ios` walks an app on a booted iOS simulator. A small XCUITest
  runner, shipped in the package and built once with Xcode, does the taps, swipes and
  typing and reads the screen. Back is a swipe from the left edge; clearing data
  reinstalls the app; there are no snapshots on iOS. See
  [device/ios](src/journey_walker/device/ios/README.md).
- Guard: "Next" or "Continue" on a page that only names a policy, and asks for no
  agreement, steps past it. A menu row whose label only lists what is inside ("Donate,
  Change Region, Give Feedback, and more") opens; each item is still judged on its own.
- The model is told that location is always denied, and how to give a map or "nearby"
  app a place to start.

## 0.1.3 (2026-12-11)

- **New: `listen`.** Hears the screen in front of the emulator with the real TalkBack:
  it swipes forward one stop at a time and reads what TalkBack said from the phone's
  log. It never presses anything, and TalkBack is put back as it was. See
  [docs/listen.md](docs/listen.md). Needs mobile-journey-core 0.1.3.

## 0.1.2 (2026-12-10)

- Needs mobile-journey-core 0.1.2: reading Android's screen dump now lives there, shared
  with the other tools, and is no longer kept here as a second copy.

The journey list

- The caps on journey-list changes now count an add by what it does: an add that names a
  listed journey is a change, whatever id it carries. Removing has its own cap (2 a move),
  a run may add at most 80 journeys and change at most 40, and the agent is told when a
  change was left out.
- The 0.1.1 line that a screen 'can no longer' flood or empty the list was wrong: two ways
  past the caps were found and closed here.

Deleting

- When the phone's accounts cannot be read, deleting is refused. Before, an empty or
  failed answer from the phone was taken for "no account", and deleting was allowed.
- Where a dialog, or a screen with little text, asks about deleting ("Delete all
  notes?"), only a refusal is pressed (Cancel, No, Keep, Back, Not now, Dismiss...). Any
  other answer is a yes, however it is worded ("Go ahead", "Yep", "Yes, delete all my
  notes"). A run from a snapshot may still answer yes.
- "Close this account" and "Delete this account" are never pressed, like "Delete your
  account", also in a run from a snapshot.
- An icon whose id clears more than a box (`clear_search_history`,
  `edit_reset_all_data`) is a delete. Only an id that says nothing else is harmless
  (`clear_text`, `search_clear_btn`).

Questions and screens

- A question is read also when its own text can be tapped or ticked: a line with links
  in it ("By continuing, you agree to our Terms"), a checkbox's label. "Continue" under
  it is refused, as it was for plain text. A sentence inside a card one picks is still
  that card's content.
- A screen where all that was read is the status bar's, or has no size, counts as not
  read: no tap by x,y, long press or swipe is made on it.
- A sideways swipe on a wide row with a "More options" button or a checkbox beside it is
  refused, like one on any row.

Typing

- Typed text is judged alone and added to what the field holds, so an address or a long
  number cannot be typed in pieces ("example" then ".com"). To replace a field's text,
  the agent clears it first.
- No scheme of any kind is typed: "ftp://", "javascript:", "mailto:", "tel:".

The model

- With `--backend api`, a missing Anthropic library or key ends the walk before the
  emulator is claimed, not after the app was opened.
- run.json says which backend made the walk (`extra.backend`).
- Removed `late_cost_usd` from run.json: it could never be written, since a second look's
  cost goes into the step it was made in.

Docs

- The README's links work on PyPI, and it names the command's second name,
  `mobile-journey-walker`. SECURITY.md says what does not hold on the API backend, and
  no longer reads as if deleting were allowed when the accounts could not be read.

## 0.1.1 (2026-12-09)

- New: `--backend api` on `walk` and `doctor` (or `JOURNEY_BACKEND=api`) calls the model
  through the Anthropic API with your key, for teams and CI. The default is unchanged:
  the `claude` command on your Claude plan. Needs mobile-journey-core 0.1.1.
- One move may add at most 5 journeys to the list and change or remove at most 3, and a
  whole run may remove at most 10. Text on a screen reaches the list through the model,
  so a screen written to flood or empty the list can no longer do so.
- Removed, because nothing used it: the second look "in the background" and the
  `background_checks` option. The walk has always waited for the second look.

Fixes from a review.

- The guard never presses "Order" or "Remove ads" ("Go ad-free"). "Sort order",
  "Order by" and "My orders" are still pressed. "Book", like "tip" and "bid", is refused
  when the screen shows a price. Cyrillic and Greek letters drawn like Latin ones are
  read as Latin ("Sign in" with a Cyrillic i).
- A plan limit or a phone that cannot be put back while getting the app ready for a
  journey leaves that journey in the queue, not stuck at "walking".
- A crash or a second Ctrl-C still writes run.json's end time and reason, and puts the
  journey that was being walked back in the queue.
- Ctrl-C no longer reaches `adb` and `claude`: the first one lets the move finish; a
  second one ends the model calls still running.
- A sign-in or payment wall at first launch stops the run once, with that reason.
- A guard refusal while getting the app ready is no longer put down to the journey.
- Replay finds a row that shares its id with other rows by its words, so a list in
  another order is not tapped on the wrong row.
- `--max-moves` must be 1 or more.
- The app's text in a "changed nothing" refusal is shown to the model on one line.
- Docs: the quick start fetches the example files (they are not in the pip package);
  SECURITY.md says what "tip", "bid" and "order" do.

From a second review:

- The guard never presses more money, account and people words: add to bag or basket,
  complete a booking, request a ride, deposit, withdraw, cash out, sell, place a bet,
  wire or send money, link a bank, add a card, gift, verify, resend a code, add a
  friend, live chat, and enabling location, camera, microphone, contacts, sync or
  backup. "Share" and "Contact us" stay allowed: they only open something, and what
  sends is refused there.
- Where a price or a paid plan shows, "Add", "Request", "Complete", "Place", "Proceed",
  "Reserve", "Rent" and "Enable" are refused too. "Enable" and "Turn on" are read as
  yes-buttons, so the question around them is read.
- Deleting and clearing are allowed only from a snapshot on a phone with no account (or
  whose accounts could not be read, it counts as signed in): a snapshot puts the phone
  back, not what an app synced to a server. run.json says so under `deletes`.
- `--reset snapshot` with no snapshot is an error, not a quiet fall back to clearing.
- A timed-out model call, or one ended by a second Ctrl-C, ends with its whole process
  group, so a program it started cannot hold the pipe and keep the walk waiting. `check=`
  is taken as `subprocess.run` takes it.
- The screen helper's files are removed only if this walk put them there; the last
  screen dump (`/sdcard/journey_window.xml`) is removed at the end of a walk.
- The core pin is `>=0.1,<0.2`. ruff and mypy are capped below their next release, and
  Dependabot keeps actions and dev tools current. macOS and Linux only (POSIX classifiers).
- SECURITY.md: the guard is a safety net, not a guarantee. README: what `--snapshot`
  alone and `--reset snapshot` each do between journeys.

Fixes from a third review.

- Deleting without a snapshot: an icon whose id says delete, clear or trash
  (`btn_delete_all`, `clear_history`, `btnTrash`) is refused, and so is OK or Yes on a
  question about deleting ("Delete all notes?", "Erase everything?"). "Trash", "Empty
  trash" and "Move to trash" are deletes. The x in a box (`search_clear_btn`) is not.
- "Reorder", "Change order", "Custom order" and "Order by phone" are money words; only an
  order that sorts ("Sort order", "Order by date") is pressed.
- No link is typed whatever its ending ("bit.ly", "evil.ai"), nor a numeric address
  ("10.0.2.2"), a port ("localhost:8080") or "localhost".
- A swipe on a screen that could not be read is refused, as a tap is.
- `doctor --serial X` says an emulator that is not connected is not connected.
- The screen size follows an override size and the rotation (landscape).
- More words that are never pressed: "Paying", "Unsubscribe", "Leave group", "Revoke",
  "Disconnect", "Unlink"; and questions about paying, an account to sync to, or
  tracking you are answered only no.
- A second Ctrl-C no longer risks a deadlock (the calls' lock is re-entrant) and ends
  without a traceback (exit 130).
- Typed "%s" arrives as it is written, not as a space.
- `walk()` does not close a phone the caller passed in, and what was typed in one
  journey no longer excuses anything in the next.

## 0.1.0 (2026-12-08)

First public version, created by Mayuresh Raut. It began as the walking part of
[mobile-journeys](https://github.com/msr2604/mobile-journeys) and walks the same way.

- `journey-walker FOLDER --app APP.toml`: walks the journeys in `FOLDER/book.json` on the
  one Android emulator, writes `runs/<run>/` (run.json, steps.jsonl, shots/) and keeps
  the list up to date. `--journey`, `--only-listed`, `--snapshot`, `--reset`, `--json`.
  Ctrl-C ends a walk cleanly after the current move.
- `journey-walker doctor`: adb, the emulator, Claude Code, and whether the emulator has an
  account on it. Read only.
- `journey-walker guard-check LABEL`: what the guard would do with a button, no phone
  needed.
- The guard refuses paying, signing in, publishing, contacting people, store actions,
  system grants, risky "yes" answers and unsafe typing; emulators only; signed out.
- Android through adb; iOS is a stub behind the same `Device` interface.
- `journey_walker.walk.walk()` for use from Python, with your own phone or model.
- Needs only the standard library and
  [mobile-journey-core](https://github.com/msr2604/mobile-journey-core);
  `uiautomator2` optional (`[fast]`).
