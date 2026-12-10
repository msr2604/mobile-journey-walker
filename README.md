# mobile-journey-walker

[![ci](https://github.com/msr2604/mobile-journey-walker/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-journey-walker/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/msr2604/mobile-journey-walker/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://github.com/msr2604/mobile-journey-walker/blob/main/CONTRIBUTING.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25038399.svg)](https://doi.org/10.5281/zenodo.25038399)

**🚶 Give it a list of things people do in an app. It walks each one on an emulator, with
an AI model choosing the moves and a safety guard holding the brakes, and keeps a
screenshot of every step.**

The command is `journey-walker` (also installed as `mobile-journey-walker`). You write
(or generate) a short list like "search for an article and read it"; it opens the app,
finds its own way through, and tells you which
journeys worked, which got stuck, and why. It is free and open source, made by Mayuresh
Raut.

![How it works: the journey list goes to the explorer, which asks a model for one move at a time; each move goes through the executor to the guard; only allowed moves reach the device; a refused move goes back to the model with the reason; every step leaves a screenshot and a line in runs/run](https://raw.githubusercontent.com/msr2604/mobile-journey-walker/main/docs/images/how-it-works.svg)

## Why

Scripted UI tests break when a button moves, and nobody writes them for every journey.
A person walking the app by hand finds out a lot, but slowly. The walker sits in between:
it reads the screen the way a screen reader does, decides like a person would, and leaves
a trail (screens, moves, the reason it stopped) you can check afterwards.

## 🛡️ Safety first

An AI tapping around a real app needs brakes. They are code, not a polite request in the
prompt:

- **The guard refuses risky moves**, whatever the model was told or a screen says:
  paying, buying, donating, signing in or up, posting, sending, inviting, rating in the
  store, accepting terms, granting permissions, deleting an account, typing passwords,
  card numbers, addresses or links. A refusal goes back to the model with the reason, and
  it picks another way or stops the journey as "blocked". Try it with no phone at all:

  ```console
  $ journey-walker guard-check "Buy now"
  refused: 'buy' is never pressed ('Buy now')
  ```

- **Emulators only.** A physical phone is refused. One walk drives an emulator at a time.
- **Signed out, always.** The walker never signs in. If the emulator itself has an
  account on it, every walk warns you once and notes it in `run.json`.
- **Only the executor touches the phone**, and it asks the guard first. A test fails if any
  other code calls the phone's input.
- **Each journey starts afresh**: the app's own data is cleared (only that app's), or an
  emulator snapshot is loaded again. With `--snapshot NAME` alone, the snapshot is loaded
  once, at the start, and each journey after that clears the app's data, so data the
  snapshot had seeded into the app is gone from the second journey on. Add
  `--reset snapshot` to load the snapshot before every journey (slower).
  `--reset snapshot` with no snapshot is an error.
- **Deleting and clearing** the app's own data is allowed only in a walk from a snapshot
  on a phone with no account on it: a snapshot puts the phone back, not a server.

The full list, with its honest limits, is in
[SECURITY.md](https://github.com/msr2604/mobile-journey-walker/blob/main/SECURITY.md).

## 🚀 Quick start

You need macOS or Linux (Windows is not supported: the walker uses POSIX file locks and
process groups), Python 3.12+, the Android platform tools (`adb`), one running Android emulator
with the app installed (in English, signed out), and the
[Claude Code](https://docs.claude.com/en/docs/claude-code) CLI signed in with your Claude
plan.

Teams and CI can use an Anthropic API key instead: `pip install "mobile-journey-core[api]"`,
put the key in `ANTHROPIC_API_KEY`, and add `--backend api` (or set `JOURNEY_BACKEND=api`).
This backend is new: it is tested against a stand-in for the API, and not yet in daily use.

```bash
pip install mobile-journey-walker

journey-walker doctor                       # checks adb, the emulator and the model; changes nothing

# the example files are in this repo, not in the pip package
EX=https://raw.githubusercontent.com/msr2604/mobile-journey-walker/main/examples
mkdir -p apps/wikipedia && curl -fsSL "$EX/book.json" -o apps/wikipedia/book.json
curl -fsSL "$EX/app.toml" -o app.toml
journey-walker apps/wikipedia --app app.toml
```

```text
Walked Wikipedia: 2 journeys, 11 moves (run 20261208T101500Z)
  ok  completed    search-article
  -   not_found    change-text-size (not_offered)
Stopped: no new journey or screen for 120 s (rule: 120 s)
Files: apps/wikipedia/runs/20261208T101500Z/ (run.json, steps.jsonl, shots/)
```

(Illustrative: what a walk finds depends on the app and the model.)

Useful flags: `--journey ID` (walk only that one, again; repeat for more),
`--only-listed` (add no journeys of its own), `--serial emulator-5556`,
`--snapshot NAME` / `--reset snapshot`, `--max-moves N` (per journey, 1 or more),
`--json`, `-v`. **Ctrl-C** ends the walk cleanly after the current move (the move's
model call and phone action are not cut short); a second Ctrl-C quits at once, ends the
model calls still running, and still writes the run's end time and reason to run.json. `pip install
"mobile-journey-walker[fast]"` reads the screen several times faster.

## 📥 What it takes in

Two small files, in the formats the rest of the journey tools share
([mobile-journey-core](https://github.com/msr2604/mobile-journey-core)).

**`app.toml`**: the app, one `[[app]]` table ([example](https://github.com/msr2604/mobile-journey-walker/blob/main/examples/app.toml)).

```toml
[[app]]
id = "wikipedia"
name = "Wikipedia"
account = "optional"          # none, optional or required: how much works signed out
android_package = "org.wikipedia"
# snapshot = "wikipedia-clean"  # an emulator snapshot each walk starts from
```

**`FOLDER/book.json`**: the journey list, written by a person or by a journey finder
([example](https://github.com/msr2604/mobile-journey-walker/blob/main/examples/book.json)).

```json
{
 "app": "wikipedia",
 "platform": "android",
 "journeys": [
  {
   "id": "search-article",
   "name": "Search for an article and read it",
   "goal": "Find out about a topic without knowing the article's exact title",
   "steps": ["Tap the search bar", "Type a topic, like octopus", "Open the first result"],
   "importance": 0.9,
   "done_when": "The article is open and its text can be read"
  }
 ]
}
```

The steps are hints: the model matches them by meaning, not exact words. Journeys are
walked most important first. A journey marked `"needs_account": true` is never walked.

## 📤 What it gives back

Everything lands in the app's folder:

| Where | What |
|---|---|
| `book.json` | updated as each journey ends: `status` (completed, unverified, partial, blocked, not_found), `stopped_by` (sign_in, payment, guard, stuck, out_of_moves...), `outcome`, and its screenshots |
| `events.jsonl` | every change to the list, in order |
| `runs/<run>/run.json` | the run: model, emulator, app version, snapshot, why it stopped, moves |
| `runs/<run>/steps.jsonl` | one line per move: the screen, what the model thought, the action and its outcome (done, or refused by the guard and why), timings |
| `runs/<run>/shots/` | a screenshot (`0001.png`) and the screen's elements (`0001.json`) for every step |

"Completed" is a claim checked twice: when the agent says a journey is done, a separate
model call looks only at the last screenshots and confirms it, or the journey stays
"unverified".

## 🔍 One step, up close

```mermaid
sequenceDiagram
    autonumber
    participant X as Explorer
    participant P as Phone
    participant M as Model
    participant E as Executor
    participant G as Guard
    X->>P: read the screen, once it stops changing
    X->>M: the journey, recent moves, the screen
    M-->>X: one action (tap, type, scroll, back) and how the journey stands
    X->>E: do this
    E->>P: read the screen again
    E->>G: may this action happen here?
    alt allowed
        G-->>E: yes
        E->>P: tap / type / scroll / back
    else refused
        G-->>E: no, and why
        E-->>X: refused (the model hears why next turn)
    end
    X->>X: save the screenshot, the elements and the move
```

## 📱 Platforms

| Platform | Status |
|---|---|
| Android | ✅ works: an emulator through `adb` (`device/android`) |
| iOS | 🚧 stub: the interface is ready, the simulator adapter is not ([how to add one](https://github.com/msr2604/mobile-journey-walker/blob/main/CONTRIBUTING.md)) |
| Flutter | ✅ walked as an Android app (and as an iOS app once that adapter exists) |
| React Native | ✅ walked as an Android app (and as an iOS app once that adapter exists) |

The walker reads what the accessibility layer exposes, so it does not care how the app was
built. Everything platform-specific lives in `device/<platform>/` and in the platform
profiles of `journey_core.platform`; the explorer and the guard never name a platform.

## 🐍 Use it from Python

```python
from pathlib import Path

from journey_core.catalog import read_catalog
from journey_walker.walk import walk

app = read_catalog(Path("examples/app.toml"))[0]
result = walk(Path("apps/wikipedia"), app, journey_ids=["search-article"])
for j in result.journeys:
    print(j.id, j.status, j.stopped_by)
```

`walk()` also takes `device=` and `llm=`: hand it `journey_core.testing.FakePhone` and
`FakeLLM` and nothing real is touched (that is how the tests run). The guard works on its
own too:

```python
from journey_walker.safety import Guard

verdict = Guard("org.wikipedia").check_tap(screen, x, y)    # screen: an Observation
print(verdict.ok, verdict.reason)
```

## 🧭 Similar tools

DroidBot-GPT, AutoDroid, AppAgent, Mobile-Agent, GPTDroid, DroidAgent and Guardian walk
mobile apps with language models; APE and Stoat explore them without one. The walker
differs mostly in what it is for (a list of real journeys, each with a verdict and a
trail) and in its brakes (a code guard, emulators only, signed out). A short comparison is
in [docs/SIMILAR.md](https://github.com/msr2604/mobile-journey-walker/blob/main/docs/SIMILAR.md).

## 🧩 Part of a family

- [mobile-journey-core](https://github.com/msr2604/mobile-journey-core): the shared
  types: the journey list, the folder layout, the app format, the model adapters.
- [mobile-screen-graph](https://github.com/msr2604/mobile-screen-graph): every screen
  of an app, read from its source; handy to see how much of the app a walk reached.
- [mobile-journeys](https://github.com/msr2604/mobile-journeys): finds journeys,
  walks them with this walker, and checks what it saw.

## 👋 Using it? Tell us

If mobile-journey-walker helped you, even once, please
[say so with this short form](https://github.com/msr2604/mobile-journey-walker/issues/new?template=using-this.yml).
It takes a minute. Knowing who uses it, and what for, decides what gets built next. Tick
the box and you are added to [ADOPTERS.md](https://github.com/msr2604/mobile-journey-walker/blob/main/ADOPTERS.md).

## 📚 How to cite

If it helps your work, please cite it. GitHub's **Cite this repository** button (on the
right of the repository page) gives the entry from
[CITATION.cff](https://github.com/msr2604/mobile-journey-walker/blob/main/CITATION.cff).

DOI (all versions): [10.5281/zenodo.25038399](https://doi.org/10.5281/zenodo.25038399).

Author: Mayuresh Raut ([ORCID 0009-0009-4209-4029](https://orcid.org/0009-0009-4209-4029)).

## License

Apache-2.0. See [LICENSE](https://github.com/msr2604/mobile-journey-walker/blob/main/LICENSE) and [NOTICE](https://github.com/msr2604/mobile-journey-walker/blob/main/NOTICE). App names are the trademarks of
their owners; the walker is not affiliated with or endorsed by the makers of the apps it
walks. Please read "Using it on someone else's app" in [SECURITY.md](https://github.com/msr2604/mobile-journey-walker/blob/main/SECURITY.md) before
walking an app that is not yours.
