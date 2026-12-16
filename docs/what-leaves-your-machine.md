# 📡 What leaves your machine

The walker's own code opens no connection to the internet. Data leaves through the model
call and through the app you walk.

On iOS it opens one **local** port while it runs: a small UI test on the simulator asks
there for the next tap and sends back what is on the screen. It listens on `127.0.0.1`
only, at an address with a secret made for each run, so another program on the Mac cannot
read the screen there or answer for it. `listen` on an iPhone uses the same port on the
cable's own network, not on Wi-Fi.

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
