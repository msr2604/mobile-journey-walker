# Similar tools

Other projects that walk mobile apps, with a model or without one, and how the walker
relates to them. Short on purpose: each row links to where you can read more.

| Tool | What it does | What we learned / how we differ |
|---|---|---|
| [DroidBot-GPT](https://arxiv.org/abs/2304.07061) | An early LLM driver for Android: the screen as text, the model picks the next action for a task. | The same basic loop. The walker adds a code guard in front of every action, a verdict per journey and a second look before "completed". |
| [AutoDroid](https://arxiv.org/abs/2308.15272) | Task automation that mixes the model's common sense with app knowledge from a random exploration first (a UI transition graph), with an HTML-like view of the screen. | Knowing the app first helps. The walker gets a lighter version: a look in Settings and menus before the walks, and recipes for first-launch screens. A screen graph from source ([mobile-screen-graph](https://github.com/msr2604/mobile-screen-graph)) could be handed to the model one day. |
| [AppAgent](https://arxiv.org/abs/2312.13771) | A multimodal agent that uses apps through taps and swipes on screenshots; learns an app by exploring it or watching a person, and writes notes for later. | Notes from earlier runs are useful; the walker keeps replayable recipes rather than free-text notes, so a replayed move is still checked by the guard. |
| [Mobile-Agent](https://github.com/X-PLUG/MobileAgent) | Vision-first phone agents (screenshots, OCR and icon detection rather than the accessibility tree); later versions split planning, deciding and reflecting across agents. | The walker reads the accessibility tree and the screenshot together: what a screen reader would get is also what the guard can judge. Apps that draw everything themselves (games, maps) are where a vision-first agent sees more. |
| [GPTDroid](https://arxiv.org/abs/2310.15780) | LLM-driven GUI testing as question and answer, with a memory of what was explored and a functionality-level sense of progress, aimed at coverage and bugs. | A sense of "how far along is this feature" matters; the walker asks for it each turn (`journey_state`) and keeps it per journey, but aims at journeys people really do, not coverage. |
| [DroidAgent](https://arxiv.org/abs/2311.08649) | An autonomous Android testing agent that sets its own tasks, with long- and short-term memory. | It invents its tasks; the walker is given them (and adds the ones it sees in the app). |
| [Guardian](https://2024.issta.org/details/issta-2024-papers/77/Guardian-A-Runtime-Framework-for-LLM-Based-UI-Exploration) | A runtime framework that makes LLM UI exploration more reliable by narrowing the actions on offer and checking when a plan no longer fits. | Close in spirit: take decisions away from the model where code can make them. The walker's guard, its "no press twice for nothing" rule and its replay after the model stepped in are the same idea. |
| APE, Stoat | Classic model-based Android GUI testing without an LLM: they build a model of the app's states as they explore (APE refines its abstraction on the fly; Stoat uses a stochastic model). | Fast and cheap, aimed at coverage and crashes. They do not know what a user wants to get done, so they cannot say whether a journey works. |

## How the walker differs, in short

- **Journeys in, verdicts out.** A list of things people do; for each, completed (checked
  twice), blocked, not found, stuck... with the reason and a screenshot trail.
- **Brakes in code.** A guard that refuses paying, posting, signing in and the like,
  whatever the prompt or the screen says; emulators only; signed out.
- **One port per platform.** The explorer knows the phone only by its interface, so an
  iOS adapter is one folder away.

## Ideas worth borrowing (not done yet)

- Hand the model a map of the app's screens (from source or an earlier walk), as
  AutoDroid does with its exploration graph, so it finds deep features in fewer moves.
- A vision fallback for screens the accessibility tree cannot read (Mobile-Agent): with
  the guard kept strict there, since it judges words.
- Narrow the actions offered on a screen to the ones the guard would allow (Guardian), so
  the model does not spend a move on a refusal.
