# explore

The walk: an agent walks each journey in the app and records what it saw.

| Item | What |
|---|---|
| **Takes in** | the journey list, a phone, a model, the guard, the platform profile |
| **Gives back** | per move: screenshot, elements, action; per journey: how it ended |
| **Uses a model** | yes: one call per move, and a second look per "completed" |
| **Depends on** | `journey_walker.device` (the port only), `journey_walker.safety`; from `journey_core`: `book`, `catalog`, `llm`, `platform`, `record`, `screen`, `stopping` |

## 🧩 Use it in code

`journey_walker.walk` builds it. By hand:

```python
explorer = Explorer(llm=llm, device=phone, guard=Guard("org.wikipedia"), book=book,
                    recorder=Recorder(space.run(run_id)), quiet=QuietWindow(120),
                    app=app, platform=Platform.ANDROID, record=record)
result = explorer.run()          # moves made, and why it stopped
```

## 🔁 One move

```mermaid
flowchart LR
    S["read screen"] --> R{"recipe?"}
    R -- yes --> G{"guard"}
    R -- no --> M["model"] --> G
    G -- allowed --> P["act, save"]
    G -- refused --> M
```

## 📂 Inside

| File | Job |
|---|---|
| `agent.py` | the loop over journeys |
| `mover.py` | one move; the caps on list changes |
| `executor.py` | the only code that touches the phone |
| `verifier.py`, `second_look.py` | the second look at "completed" |
| `replay.py`, `onboarding.py`, `start_state.py` | recipes and replay |
| `settle.py`, `alike.py`, `no_effect.py` | waiting; same screen; presses that did nothing |
| `capture.py`, `closing.py` | screens under other settings; how a walk ends |
| `prompts.py`, `turn.py`, `view.py` | what the model is told and may answer; hooks |

More: [how it works](../../../docs/how-it-works.md).
