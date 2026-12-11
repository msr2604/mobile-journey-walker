# 🎧 Listen with the real TalkBack

The walk goes by sight. `listen` is different: it asks the real TalkBack what it says
on the screen in front, one swipe at a time.

```
$ mobile-journey-walker listen --out heard.json
TalkBack 17.0.0: 3 stops
  1  Search Wikipedia, Button. Double-tap to activate
  2  Explore, Tab, 1 of 4
  3  Saved, Tab, 2 of 4
Ended: the focus came back to the first stop: this is the whole screen
```

## How it works

```mermaid
flowchart LR
  A[TalkBack on] --> B[swipe right]
  B --> C[read what it said<br>from the phone's log]
  C --> D{new stop?}
  D -- yes --> B
  D -- back at the first --> E[done: whole screen]
  D -- nothing new twice --> F[done: end or stuck]
  E & F --> G[TalkBack back as it was]
```

- 👉 It only swipes. Nothing is pressed or typed.
- 🔁 TalkBack and your other accessibility services are put back exactly as they were,
  even when something fails.
- 🛑 It stops at 60 stops (`--max-stops`).

## What you need

- An **emulator** (not a real phone: the swipes go through the emulator console).
- TalkBack installed, with its log level set to **Verbose**: TalkBack settings >
  Advanced > Developer settings > Log output level. Without it TalkBack says nothing the
  tool can read, and `listen` tells you so.

## What you get

`--json` prints it, `--out FILE` saves it. The fields are `journey_core.heard`:

| Field | What it is |
|---|---|
| `reader` | "TalkBack" and its version |
| `stops` | each stop: `text`, and `hint` when it had one |
| `ended` | `came back to the start`, `no new stop`, `stop limit` or `nothing heard` |

Give the file to the accessibility lens to judge it:
`a11y-lens shot home.png --screen home.xml --heard heard.json`.

## Limits

- Android emulator only, for now. VoiceOver is next.
- It hears one screen. It does not walk a journey by ear yet.
- A screen that changes while it listens (a carousel, a timer) can confuse "came back".
