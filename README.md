# mobile-journey-walker

[![ci](https://github.com/msr2604/mobile-journey-walker/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-journey-walker/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/msr2604/mobile-journey-walker/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://github.com/msr2604/mobile-journey-walker/blob/main/CONTRIBUTING.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25038399.svg)](https://doi.org/10.5281/zenodo.25038399)

Give it an app and a list of things people do in it. It walks each one on an Android
emulator or an iOS simulator. It walks by sight: a model looks at the screenshot and the
list of elements, and taps. It does not use a screen reader to find its way. A guard refuses
risky taps. You get a screenshot of every step and a verdict for every journey.

![How it works: the journey list goes to the explorer, which asks a model for one move at a time; each move goes through the executor to the guard; only allowed moves reach the device; a refused move goes back to the model with the reason; every step leaves a screenshot and a line in runs/run](https://raw.githubusercontent.com/msr2604/mobile-journey-walker/main/docs/images/how-it-works.svg)

## 🚀 Start

You need macOS or Linux, Python 3.12+ and `adb`. You also need one running Android
emulator with the app on it, in English and signed out. The Claude Code CLI must be signed
in with a Claude plan. iOS: a booted iOS simulator on macOS with Xcode works too
(`--platform ios`); see [device/ios](https://github.com/msr2604/mobile-journey-walker/blob/main/src/journey_walker/device/ios/README.md).

```bash
pip install mobile-journey-walker
mobile-journey-walker doctor          # read only: checks the model, adb and the emulator
```

```text
  ok  model (Claude Code): Claude plan (max); claude-opus-5-5
  ok  adb: ~/Library/Android/sdk/platform-tools/adb
FAIL  emulator: need exactly one emulator, found none; start one emulator or pass --serial
```

The guard, with no phone:

```console
$ mobile-journey-walker guard-check "Buy now"
refused: 'buy' is never pressed ('Buy now')
```

Then walk an app. `apps/wikipedia` holds `book.json`; both example files are in
`examples/` in this repo:

```bash
mobile-journey-walker apps/wikipedia --app app.toml
```

It prints one line per journey. `journey-walker` is the same command.

## 📥 Input → 📤 Output

| | What |
|---|---|
| **You give** | `app.toml` (the app: id, name, Android package) and `FOLDER/book.json` (the journey list) |
| **It gives back** | `book.json` updated with each journey's `status`; `events.jsonl`; `runs/<run>/run.json`, `steps.jsonl`, `shots/` |
| **It needs** | Python 3.12+, `adb` and an Android emulator (or Xcode and an iOS simulator), Claude Code signed in (or an API key with `--backend api`) |

## 🛡️ Safety

A guard in code judges every tap, swipe and typed word by the words on screen.

| | |
|---|---|
| 🛑 **Stopped** | paying, signing in, posting, messages and calls, store actions, system grants; and what needs no account: "Submit request", "Book appointment", "Place hold", "Start chat", "Submit" on a form, "Done" beside a total |
| ⚠️ **Not stopped** | "Reschedule", "Notify me", "Connect me", "I'm here", "Join"; "Submit" on a page that does not look like a form when nothing was typed; "Confirm" or "Finish" under a bare summary with nothing typed; "Go" under "Your card will be charged" |

It is a word list, not a guarantee: a button with a name it does not know passes. English is
read best. Emulators and simulators only, signed out only. Do not walk apps where one tap
reaches an office or a clinic. [All known gaps](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/safety-limits.md).

## 🧩 Use it in code

```python
from pathlib import Path
from journey_core.catalog import read_catalog
from journey_walker.walk import walk

app = read_catalog(Path("app.toml"))[0]
result = walk(Path("apps/wikipedia"), app, journey_ids=["search-article"])
for j in result.journeys:
    print(j.id, j.status, j.stopped_by)
```

Pass `device=FakePhone(...)` and `llm=FakeLLM(...)` from `journey_core.testing`, and
nothing real is touched.

## 📚 More

- [How it works](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/how-it-works.md): one move, one walk
- [Contract](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/contract.md): flags, files and fields
- [Listen](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/listen.md): hear one screen with the real TalkBack or VoiceOver
- [Safety](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/safety.md), [limits](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/safety-limits.md), [the phone](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/safety-phone.md)
- [What leaves your machine](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/what-leaves-your-machine.md)
- [Responsible use](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/responsible-use.md)
- [Similar tools](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/SIMILAR.md)
- Shared types: [mobile-journey-core](https://github.com/msr2604/mobile-journey-core)

## 🤝 Help

Bugs: [issues](https://github.com/msr2604/mobile-journey-walker/issues) ·
security: [SECURITY.md](https://github.com/msr2604/mobile-journey-walker/blob/main/SECURITY.md) ·
building it: [CONTRIBUTING.md](https://github.com/msr2604/mobile-journey-walker/blob/main/CONTRIBUTING.md).

Using it? [Tell us](https://github.com/msr2604/mobile-journey-walker/issues/new?template=using-this.yml),
and you can be listed in [ADOPTERS.md](https://github.com/msr2604/mobile-journey-walker/blob/main/ADOPTERS.md).

## 📜 Licence

Apache-2.0: [LICENSE](https://github.com/msr2604/mobile-journey-walker/blob/main/LICENSE),
[NOTICE](https://github.com/msr2604/mobile-journey-walker/blob/main/NOTICE).
To cite it, use GitHub's **Cite this repository** button or
[CITATION.cff](https://github.com/msr2604/mobile-journey-walker/blob/main/CITATION.cff).
DOI: [10.5281/zenodo.25038399](https://doi.org/10.5281/zenodo.25038399).
Author: Mayuresh Raut ([ORCID 0009-0009-4209-4029](https://orcid.org/0009-0009-4209-4029)).

App names are the trademarks of their owners. The walker is not affiliated with or endorsed
by the makers of the apps it walks.
