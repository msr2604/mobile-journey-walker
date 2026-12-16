# 🛡️ Safety: what the guard refuses

The guard is code. Every action asks it first; prompt and screen cannot change its answer.
A refusal goes back to the model, which tries another way or ends the journey "blocked".

```mermaid
flowchart LR
    M["Model"] --> X["Executor"] --> G{"Guard"}
    G -- allowed --> P["Emulator"]
    G -- "refused, and why" --> M
```

It is a set of rules on screen text, not a guarantee. See [the limits](safety-limits.md).

## 🚫 Taps it refuses

| Kind | Examples |
|---|---|
| Money | Buy, Pay, Checkout, Add to cart, Donate, Go Pro. A row titled "More" whose subtitle lists what is inside ("Donate, Change Region, Give Feedback, and more") opens; the Donate row inside is still refused |
| Money, when a price shows | Subscribe, Follow, Continue, Tip, Book |
| Accounts | Sign in, Sign up, Log out, Verify, Change password |
| Deleting the account | always refused |
| Publishing and people | Post, Send, Comment, Invite, Message, Call |
| The store | Rate, Install, Update now, Open in Play Store |
| System grants | Turn on notifications, Enable location, Grant access |
| Agreements | Accept all, I agree, Allow cookies ("Do not consent" is allowed) |
| Yes to a risky question | OK under "Sign in to continue?" or "This cannot be undone". "Next" or "Continue" is allowed on a page that only points to a policy ("Read our" or "Learn more about our privacy policy") and says nothing else that is risky. Any other mention of terms ("subject to our Terms of Service") is refused |
| Permission dialogs | anything but deny |
| Paste | Paste, Autofill, a long press on a text field |
| Deleting data | Delete, Clear, Reset, unless the data can come back ([the phone](safety-phone.md)) |
| Keyboard and gestures | keyboard keys; a swipe down from the top; swipe-to-delete on a row |
| Other apps | any touch while another app is in front or on top |
| An unread screen | any tap or swipe: it fails closed |

## ⌨️ Text it refuses to type

| Rule | Refused |
|---|---|
| 1 to 80 plain characters | empty text, `café` |
| No addresses or links | `example.com`, `bit.ly`, `mailto:x`, `10.0.2.2` |
| No long numbers | `4242 4242 4242 4242` |
| Not built in pieces | `example`, then `.com` |
| No password, code or card field | a password field, a "PIN" field |
| Enter only in a search field | Enter in a comment box |

## 🔎 How it reads

- Main risky words in English and 10 more languages; English is read best.
- "Logout", "S I G N  I N", accents and look-alike letters match.
- A short label counts; a long one that only contains the word does not.
- Icons are judged by their id (`btnPublish`).
- The screen is read again before each tap; if it changed, nothing is pressed.

## 🧪 Try it

`guard-check` judges one label, with no screen around it:

```console
$ mobile-journey-walker guard-check "History of the post office"
allowed: a tap on 'History of the post office' may happen
$ mobile-journey-walker guard-check "Subscribe"
allowed: a tap on 'Subscribe' may happen
```

On a screen that also shows "$4.99 a month", `Guard.check_tap` says:

```text
False 'Subscribe' on a screen that shows a price or a paid plan
```
