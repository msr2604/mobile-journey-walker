# Changelog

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
