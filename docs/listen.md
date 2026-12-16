# 🎧 Listen with the real TalkBack or VoiceOver

The walk goes by sight. `listen` is different: it asks the real screen reader what it
says on the screen in front, one swipe at a time: TalkBack on an Android emulator,
VoiceOver on a real iPhone.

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
  C --> D{the first 3 stops again?}
  D -- no --> B
  D -- yes --> E[done: went round]
  D -- nothing new any more --> F[done: end or stuck]
  E & F --> G[TalkBack back as it was]
```

- 👉 It only swipes. Nothing is pressed or typed.
- 🔒 Before every swipe it asks the phone whether the screen reader runs. If the phone does
  not say yes, nothing is swiped: without a screen reader the swipe would act on the app.
- 🔁 TalkBack and your other accessibility services are put back exactly as they were,
  even when something fails.
- 🛑 It stops at 60 stops (`--max-stops`).

## What you need

- An **emulator** (not a real phone: the swipes go through the emulator console).
- TalkBack installed, with its log level set to **Verbose**: TalkBack settings >
  Advanced > Developer settings > Log output level. Without it TalkBack says nothing the
  tool can read, and `listen` tells you so.

## On an iPhone

```
$ mobile-journey-walker listen --platform ios --serial "My iPhone"
```

This needs a real iPhone: Xcode 27 can run VoiceOver on a simulator (`XCUIVoiceOverService`),
but this tool does not use it yet. Set the phone up as in
[device/ios](../src/journey_walker/device/ios/README.md#a-real-iphone). Before you run it:

- Turn on **VoiceOver** and its **Caption Panel** (Settings > Accessibility > VoiceOver).
  The tool does not turn VoiceOver on, and leaves it as it is.
- Open the screen to hear. Triple-click the side button afterwards if you set the
  Accessibility Shortcut to VoiceOver.

Each quick swipe right is VoiceOver's "next item". What it said is read from the Caption
Panel in a screenshot, with the Mac's own text recognition (nothing is installed).

## What you get

`--json` prints it, `--out FILE` saves it. The fields are `journey_core.heard`:

| Field | What it is |
|---|---|
| `reader` | "TalkBack" and its version, or "VoiceOver" and the iOS version |
| `stops` | each stop: `text`, and `hint` when it had one |
| `ended` | `came back to the start`, `no new stop`, `stop limit` or `nothing heard` |

Give the file to the accessibility lens to judge it:
`a11y-lens shot home.png --screen home.xml --heard heard.json`.

## Limits

- Android: an emulator only. iOS: a real iPhone only.
- On iOS the Caption Panel is one line: a long phrase is cut short, and the item and its
  hint come as one phrase. Two stops that say the same words in a row are heard as one.
- On iOS a stop of one character ("3", "0") is sometimes not read from the panel and
  is missed: on Calculator, about one digit in three.
- "Came back to the start" means the first three stops were heard again, in order. A
  screen that begins with rows of the same three buttons can look like that too. A screen
  with fewer than three stops always ends as "no new stop".
- "No new stop" may not be the whole screen. Two neighbours that say the same words are
  heard as one.
- It hears one screen. It does not walk a journey by ear yet.
- It starts where the reader's focus starts. A list already scrolled down is heard from
  there on: the items above are not reached.
- A screen that changes while it listens (a carousel, a timer) can confuse "came back".
- A heavy screen can stall TalkBack itself (seen on a map screen): then it hears nothing.
