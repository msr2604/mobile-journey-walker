# 🎧 Listen with the real TalkBack

The walk goes by sight. `listen` is different: it asks the real TalkBack what it says
on the screen in front, one swipe at a time.

```
$ mobile-journey-walker listen --out heard.json      # Android Settings, on an emulator
TalkBack 17.0.0.889642762: 12 stops
  1  Languages, gestures, time. In list. 28 items. Double-tap to activate
  2  About emulated device. sdk_gphone64_arm64. Double-tap to activate
  3  Security & privacy. App security, device lock, permissions. Double-tap to activate
 ...
 12  Search Settings. Out of list. Double-tap to activate
Ended: the focus came back round: every stop it could reach was heard
```

## How it works

```mermaid
flowchart LR
  A[TalkBack on] --> B[swipe right]
  B --> C[read what it said<br>from the phone's log]
  C --> D{new stop?}
  D -- yes --> B
  D -- an earlier stop again --> E[done: went round]
  D -- nothing new 3 times --> F[done: end or stuck]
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
- It starts where TalkBack's focus starts. A list already scrolled down is heard from
  there on: the items above are not reached.
- A screen that changes while it listens (a carousel, a timer) can confuse "came back".
- A heavy screen can stall TalkBack itself (seen on a map screen): then it hears nothing.
