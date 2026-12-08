# Changelog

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
