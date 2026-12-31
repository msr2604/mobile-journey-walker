# safety

The guard: may this action touch the phone? It is code, not a prompt. It is rules on screen
text, not a guarantee.

| Item | What |
|---|---|
| **Takes in** | the screen, the action (tap, swipe, typed text, emptying a field), the platform profile |
| **Gives back** | a `Verdict`: `ok`, and the `reason` when refused |
| **Uses a model** | no |
| **Depends on** | `journey_core.screen` and `journey_core.platform` only |

## 🧩 Use it in code

```python
from journey_walker.safety import Guard

verdict = Guard("org.wikipedia").check_tap(screen, x, y)   # screen: an Observation
print(verdict.ok, verdict.reason)
```

Also `check_swipe`, `check_long_press`, `check_type`, `check_clear`, `check_reset`.
With no phone:

```console
$ mobile-journey-walker guard-check "Donate"
refused: 'donate' is never pressed ('Donate')
```

## 📂 Inside

| File | Job |
|---|---|
| `guard.py` | the checks. `real_act` is the one place for acts that need no account |
| `rules.py` | the words, prices and patterns |
| `identity.py` | what a control is, without its words (for replay) |

What it refuses and its limits: [safety](../../../docs/safety.md),
[limits](../../../docs/safety-limits.md).
