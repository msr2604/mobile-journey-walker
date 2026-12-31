# ⚠️ Safety: the limits

The guard reads words, ids and prices. No word list is complete. Walk only signed-out
emulators, never an account that matters. Do not walk apps where one tap reaches an office
or a clinic, such as a city's report-a-problem app.

## 🙈 What it misses

| Case | What happens |
|---|---|
| A risky button with an unknown name ("Let's go") | passes, unless a price, question or id nearby says more |
| "Submit" when nothing was typed and the page has no word of a form ("Pothole", "100 Main St") | passes |
| "Confirm" or "Finish" under a bare summary, nothing typed | passes |
| "Go" under "Your card will be charged today", with no price shown | passes |
| "Notify me", "Reschedule", "Connect me", "I'm here", "Join" | pass ("Join" is refused where a price shows) |
| Real acts in another language ("Reservar cita") | pass: these labels are known in English only |
| A slider for such an act ("Slide to check in") | passes where no price shows |
| A button with no accessible name (games, maps) | not judged by words; kept to the app, never where a price shows, never after typing into a field on that screen |
| Something drawn with no element at all, after typing | a tap there is not held back by what was typed |
| A question far above its yes-button | may not be read with it |
| An agreement inside a card you can pick | read as content, not as a question |
| A warning that asks nothing ("This will erase everything.") | only known yes-buttons are held back |
| A row that deletes on swipe but does not say it can be pressed | swiped like the rest of the list |
| iOS: a web page opened inside the app | counts as the app, so the walk may go on in it (read from the code, not tried) |
| Another app's window, with plain `uiautomator dump` | not seen; the `fast` reader sees it |

## 🔗 Links out of the app

The guard does not refuse a link that leaves the app:

```console
$ mobile-journey-walker guard-check "Open in browser"
allowed: a tap on 'Open in browser' may happen
```

When another app comes to the front, the executor goes back or reopens the app. It touches
nothing in the other app. A web page may still load for a moment.

## 👤 Accounts

Nothing checks that the app is signed out. An app may sign itself in with the emulator's
Google account. Then what the agent saves or follows is real. The walk warns once, and
refuses deleting.

## ⏱️ Timing

The screen is read about a second before each input. A dialog that appears in that second
can still be under the finger.

Found a gap? See [SECURITY.md](../SECURITY.md).
