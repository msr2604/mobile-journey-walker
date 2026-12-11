# 📡 What leaves your machine

The walker's own code opens no network connection. Data leaves through the model call and
through the app you walk.

```mermaid
flowchart LR
    W["walker"] -- "adb, local" --> E["emulator"]
    E -- "the app's own traffic" --> S["the app's servers"]
    W -- "prompt + screenshot" --> A["Anthropic"]
    W --> D["your disk"]
```

## 📤 Sent

| To | What |
|---|---|
| Anthropic, via the `claude` command (default) | each move: app name, journey, recent moves, screen elements, a screenshot (1200 px max) |
| Anthropic, the same way | the last screenshots of a journey called done |
| Anthropic API (`--backend api`) | the same, with your `ANTHROPIC_API_KEY` |
| The app's servers | what the app sends on its own: content, analytics, a new install each journey |

A tapped link may load a web page before the walker goes back. Screenshots show whatever
is on screen: keep personal data off the emulator.

## 🔒 The model call

On the default `plan` backend each call has no tools. It loads none of your Claude Code
settings, hooks, MCP servers or CLAUDE.md. Its environment holds no keys or tokens.
A Claude Code sign-in made with an API key is refused, so you are not billed per call.

On `--backend api`, Anthropic's library reads its own variables (`ANTHROPIC_BASE_URL`,
proxies). The walker never writes the key to a file.

## 💾 Written

| Where | What |
|---|---|
| the app's folder | `book.json`, `events.jsonl`, `runs/` with screenshots |
| `~/.journey/devices/` | a lock file per emulator during a walk |
| the emulator | the app's data, cleared between journeys |

`doctor` asks `claude` and adb about their state. It sends no prompt.
