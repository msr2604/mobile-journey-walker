# 📋 Contract: what goes in, what comes out

```mermaid
flowchart LR
    A["app.toml"] --> W["mobile-journey-walker"]
    B["FOLDER/book.json"] --> W
    W --> C["book.json, updated"]
    W --> D["events.jsonl"]
    W --> E["runs/RUN/"]
```

## 📥 Input

**`app.toml`** ([example](../examples/app.toml)):

```toml
[[app]]
id = "wikipedia"
name = "Wikipedia"
account = "optional"            # none, optional or required
android_package = "org.wikipedia"
# snapshot = "wikipedia-clean"  # an emulator snapshot to start from
```

**`FOLDER/book.json`** ([example](../examples/book.json)): journeys with `id`, `name`,
`goal`, `steps` (hints, matched by meaning), `importance` and `done_when`. A journey with
`"needs_account": true` is never walked.

## 🔧 Flags

| Flag | What it does |
|---|---|
| `--app APP.toml` | the app (required) |
| `--journey ID` | walk only this journey, again; repeat for more |
| `--platform android\|ios` | an Android emulator (default) or an iOS simulator |
| `--serial SERIAL` | the emulator or simulator (default: the only one). A person's own phone is refused |
| `--snapshot NAME` | snapshot to start from (default: the app's own) |
| `--reset clear\|snapshot` | how the app is put back between journeys |
| `--only-listed` | add no journeys; no looking around |
| `--model`, `--backend plan\|api` | Claude model; Claude Code plan or `ANTHROPIC_API_KEY` |
| `--max-moves N` | moves per journey (default 30) |
| `--json`, `-v` | JSON output; verbose |

Other commands: `doctor` (Android only), `guard-check LABEL`, [`listen`](listen.md).

## 📤 Output

| File | What is in it |
|---|---|
| `book.json` | per journey: `status`, `stopped_by`, `outcome`, `stop_note`, `shots`, `run_id` |
| `events.jsonl` | every change to the list, in order |
| `runs/<run>/run.json` | app version, model, device, snapshot, times, moves, why it stopped |
| `runs/<run>/steps.jsonl` | per step: screen, model's thinking, action, outcome, timings, tokens |
| `runs/<run>/shots/` | `0001.png` and `0001.json` (the elements) per step |

`status`: completed, unverified, partial, blocked or not_found.
`stopped_by`: sign_in, payment, publishing, guard, left_app, missing_data, precondition,
not_offered, stuck, out_of_moves, app_error, interrupted or other.

## 🖥️ What it prints

With the test stand-ins (fake phone, fake model):

```text
Walked Wikipedia: 2 journeys, 7 moves (run 20261210T120000Z)
  ok  completed    search-article
  -   not_found    change-text-size (not_offered)
Stopped: looked around for 0 moves and found nothing new to walk
Files: apps/wikipedia/runs/20261210T120000Z/ (run.json, steps.jsonl, shots/)
```

## 🚦 Exit codes

| Code | Meaning |
|---|---|
| 0 | the walk ran (journeys may still be blocked) |
| 1 | `doctor` found a problem; `guard-check` refused |
| 2 | could not start: bad file, no emulator, not installed, not English |
| 130 | a second Ctrl-C, or a plain `kill`: the phone's settings are put back |
