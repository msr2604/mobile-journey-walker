# Contributing

Thanks for helping. Small pull requests with a test are easiest to review.

## 🚀 Setup

```bash
git clone https://github.com/msr2604/mobile-journey-walker
cd mobile-journey-walker
make setup        # a .venv with mobile-journey-core and the dev tools
make check        # ruff, mypy (strict) and pytest: what CI runs
```

Changing mobile-journey-core too? Clone it alongside, then
`make setup CORE="-e ../mobile-journey-core"`.

Tests need no phone, model or network: they use `journey_core.testing` fakes.

## 🧭 How the code is laid out

| Folder | Job |
|---|---|
| [`explore/`](src/journey_walker/explore/README.md) | the walk; `executor.py` is the only code that touches the phone |
| [`safety/`](src/journey_walker/safety/README.md) | the guard and its words; stands alone |
| [`device/`](src/journey_walker/device/README.md) | the `Device` interface; [`android/`](src/journey_walker/device/android/README.md), and [`ios/`](src/journey_walker/device/ios/README.md) (not yet) |
| `walk.py`, `cli.py` | puts the parts together; the command |

`tests/test_architecture.py` checks it. Only the executor touches the phone. The explorer
imports no adapter. Every folder README has **Takes in**, **Gives back**, **Depends on**.

## 📱 Adding a device adapter (iOS: not yet)

1. Make `device/<platform>/` with `__init__.py` and `README.md`.
2. Keep `Device` (`device/port.py`) and `journey_walker.walk.Phone`. Refuse real devices.
3. Use the profile in `journey_core.platform`; fix gaps there.
4. Pick it in `walk.py`; add it to `ALLOWED` in `tests/test_architecture.py`.
5. Test it with a fake of its tool, as `tests/test_device.py` fakes adb.

## 🧪 Tests

- Name a test for what it protects: `test_only_the_executor_touches_the_phone`.
- A guard fix comes with the label or screen that showed it.
- Never point a test at a real phone or model.

## 🛡️ Safety changes

Loosening the guard needs a test that the risky case is still refused, and a line in
[docs/safety.md](docs/safety.md). Never add sign-in or passwords.

## 📦 Releasing

1. Set the version in `src/journey_walker/__init__.py` and `CITATION.cff`, and add a
   `CHANGELOG.md` section. A test fails when they disagree.
2. `make check`, commit, push.
3. Publish a GitHub release tagged `v` plus the version (`v0.1.2`). The `release` workflow
   checks the commit is on `main` and the tag is the version. Then it tests, builds and
   publishes to PyPI.

One-time: on PyPI, add a trusted publisher (workflow `release.yml`, environment `pypi`).
No token is stored.
