# 🧭 How it works

## 🔁 One move

```mermaid
sequenceDiagram
    autonumber
    participant X as Explorer
    participant M as Model
    participant E as Executor
    participant G as Guard
    participant P as Phone
    X->>P: read the screen, once it stops changing
    X->>M: the journey, recent moves, the screen
    M-->>X: one action, and how the journey stands
    X->>E: do this
    E->>P: read the screen again
    E->>G: may this happen here?
    alt allowed
        E->>P: tap / type / scroll / back
    else refused
        E-->>X: refused, and why (the model hears it next turn)
    end
    X->>X: save the screenshot, the elements and the move
```

The model sees a screenshot and the elements a screen reader gets.

## 🗺️ One walk

1. **Check** the emulator, the app, and that both speak English.
2. **Look around** Settings and menus, changing nothing, for journeys the list lacks.
3. **Walk each journey**, most important first, up to 30 moves each.
4. **Reset** between journeys: clear the app's data, or load the snapshot again.
5. **Stop** after two minutes with nothing new, or on Ctrl-C after the current move.

## ✏️ The list changes as it walks

The model may add, change or remove journeys. A screen could try to flood or empty the
list, so each change has a cap:

| Change | Per move | Per run |
|---|---|---|
| Add | 5 | 80 |
| Change | 3 | 40 |
| Remove | 2 | 10 |

Changes over a cap are left out, and the model is told. Every change lands in
`events.jsonl`.

## ✅ When is a journey done?

- The model says "completed". A second call sees only the last screenshots.
- If the last move opened another app, the journey is not completed: the walk goes back to
  the app, and the journey ends as `partial`, stopped by `left_app`.
- If it disagrees, the model gets 3 more moves to show the result, once. Then the journey
  is "unverified".
- A journey that needs a region or a paid tier gets 12 moves to find the feature. Then it
  stops as `precondition`: "not in this setup".

First-launch screens are learned once, then replayed. Replayed moves still meet the guard.
