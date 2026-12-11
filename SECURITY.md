# Security

The walker taps, types and scrolls in a real app, with a model choosing each move.

## 🚨 Report a problem

Use the repository's **Security** tab, then **Report a vulnerability**. Not a public issue,
please. Say what you ran, what happened, and what should have happened.

| Problem | Example |
|---|---|
| A risky move went through | a purchase, post or sign-in |
| A real phone was driven | not an emulator |
| A setting was left changed | the theme after a normal end |
| A secret was saved | a password or account name in `run.json` |
| Screen text changed the rules | an app's text let the agent do more |

You get an answer within a week. The reporter is credited unless they prefer not. Only the
latest release is supported.

## 🛡️ How a walk is kept harmless

- [Safety: what the guard refuses](docs/safety.md)
- [Safety: the limits](docs/safety-limits.md): rules on screen text, not a guarantee
- [Safety: the phone](docs/safety-phone.md): emulators only, signed out, resets
- [What leaves your machine](docs/what-leaves-your-machine.md)
- [Responsible use](docs/responsible-use.md)
