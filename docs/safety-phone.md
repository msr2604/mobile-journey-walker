# 📱 Safety: the phone

These rules live in the Android adapter and the walk.

| Rule | How it holds |
|---|---|
| Emulators only | the serial must start with `emulator-`; `doctor` says so too. iOS: a simulator; a real iPhone is refused before anything is pressed |
| One walk per emulator and per app | lock files in `~/.journey/devices` and next to `book.json` |
| Signed out | never signs in, signs up or types into a password field |
| English only | if phone or app is not in English, the walk does not start |
| Light mode | read first, set, put back at the end (not after `kill -9`) |
| Nothing installed | `uiautomator dump` and `screencap`; `fast` pushes one helper and removes it |
| Pace | at least one second between inputs |
| Only this app | only the app under test is ever cleared |

## 🔄 Each journey starts afresh

```mermaid
flowchart TD
    J["journey ends"] --> R{"--reset"}
    R -- "clear (default)" --> C["clear the app's data, grant its permissions again"]
    R -- snapshot --> S["load the snapshot again"]
    C --> O["past the first screens, signed out"]
    S --> O
```

- `--snapshot NAME` alone loads it once; later journeys clear the app's data.
- `--reset snapshot` loads it before every journey (slower).
- The walker never saves or deletes a snapshot.

## 🗑️ When deleting is allowed

Only in a run from a snapshot, on an emulator with no account. Then the next run gets the
app's local data back. Data on a server does not come back. Deleting the account: never.

## 👤 An emulator with an account

The walk warns once and keeps the number and kinds of accounts in `run.json`, never names.
Remove the account before you save a snapshot.
