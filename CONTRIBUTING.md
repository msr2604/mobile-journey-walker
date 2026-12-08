# Contributing

Thanks for helping! Small, focused pull requests with a test are the easiest to review.

## Setup

```bash
git clone https://github.com/msr2604/mobile-journey-walker
cd mobile-journey-walker
make setup        # a .venv with mobile-journey-core (from GitHub) and the dev tools
make check        # ruff, mypy (strict) and pytest: what CI runs
```

Working on [mobile-journey-core](https://github.com/msr2604/mobile-journey-core) at the
same time? Clone it next to this folder and `make setup CORE="-e ../mobile-journey-core"`.

No test needs a phone, adb, a model or the network: they use the stand-ins in
`journey_core.testing` (`FakePhone`, `FakeLLM`, `FakeClock`).

## How the code is organised

```
src/journey_walker/
  explore/        the walk: agent (the loop), mover (one move), executor (the only code
                  that touches the phone), verifier (the second look), replay, settle...
  safety/         the guard and the words it goes by; stands alone
  device/         port.py (the Device interface) and conditions.py (settings by meaning)
    android/      the adb adapter: everything Android-specific lives here
    ios/          a stub, waiting for a simulator adapter
  walk.py         the composition root: picks the adapter, the model, the guard
  cli.py          the `journey-walker` command; doctor.py its read-only checks
```

`tests/test_architecture.py` keeps these lines honest: the explorer never imports an
adapter, only the executor calls the phone's input, only adapters start programs, the
guard needs nothing but the screen types and the platform profiles, no relative imports,
no reaching into another file's `_private` names, and every folder README says what it
**Takes in**, **Gives back** and **Depends on**.

## Adding a device adapter

An iOS simulator (or anything else that can show an app) is one new folder behind the same
interface. Nothing in `explore/` or `safety/` changes.

1. **Make a folder** `src/journey_walker/device/<platform>/` with an `__init__.py` and a
   `README.md` (copy the rows of `device/android/README.md`).
2. **Keep the `Device` interface** in `device/port.py`: `observe()` returns a
   `journey_core.screen.Observation` (a screenshot and the elements as a screen reader
   gets them), plus `tap`, `long_press`, `swipe`, `type_text`, `clear_text`,
   `press_back`, `press_enter`, `hide_keyboard`, `launch`, `stop`, `foreground`,
   `showing`, `units_per_pixel`. Read the platform's own output inside your folder; give
   back plain data.
3. **Keep the extra methods a walk needs** (`journey_walker.walk.Phone`): `installed`,
   `app_version`, `load_snapshot`, `granted_permissions`, `clear_app_data`, `accounts`,
   the settings (`night_mode`, `app_language`...) and `close`. Refuse real devices, as
   the Android adapter does.
4. **Use the platform's profile** from `journey_core.platform` (`IOS` exists): it tells
   the guard and the explorer what ids, dialogs, system packages and "back" mean there.
   If the profile lacks something, change it in mobile-journey-core, not here.
5. **Pick it** in `walk.py` for its `Platform`, and add it to `ALLOWED` in
   `tests/test_architecture.py` (it may use `device` and the core's `screen`, `errors`,
   `platform`; never the other adapter). If it starts a program (like `xcrun simctl`),
   add its file to the program-starter rule.
6. **Test it with a fake** of the tool it drives, as `tests/test_device.py` does with a
   fake adb: no simulator in CI.

Flutter and React Native need no adapter: they are walked through the platform they run
on.

## Tests

- Name a test for the behaviour it protects: `test_only_the_executor_touches_the_phone`.
- A guard rule fixed or added comes with the label or screen that showed it
  (`tests/test_guard.py`).
- Never point a test at a real phone, emulator or model.

## Safety changes

A change that loosens the guard (lets a word, a gesture or a field through) needs a test
that shows the risky case is still refused, and a line in `SECURITY.md`. Never add sign-in
or password handling: the walker is signed out by design.

## Releasing

One-time setup, by a maintainer:

1. On <https://pypi.org>, under *Publishing*, add a pending publisher for GitHub:
   project `mobile-journey-walker`, owner `msr2604`, repository `mobile-journey-walker`,
   workflow `release.yml`, environment `pypi`. No password or token is stored anywhere.
2. In the repository's *Settings → Environments*, create `pypi` with yourself as a
   required reviewer, so nothing is published without your approval.
3. mobile-journey-core must be on PyPI first: a package on PyPI cannot depend on one
   that is only on GitHub.

Each release:

1. Set the version in `src/journey_walker/__init__.py` and `CITATION.cff` (`version`,
   `date-released`), and give `CHANGELOG.md` a section for it. A test fails when they
   disagree.
2. `make check`, commit, push.
3. On GitHub, publish a release with the tag `v` plus the version (`v0.1.0`). The
   `release` workflow checks the tag, tests, builds and, once approved, publishes to PyPI.
