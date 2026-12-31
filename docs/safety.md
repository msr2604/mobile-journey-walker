# 🛡️ Safety: what the guard refuses

The guard is code. Every tap, swipe and typed word asks it first; prompt and screen cannot
change its answer. (Going back, waiting and restarting the app do not ask.)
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
| Money, when a price shows | Subscribe, Continue, Tip, Book. An amount an article tells of ("$1.8 million worth of damage") is no price |
| Anything with a price in its name | refused, except a trip in a trip planner's list ("$4.75, 19m, 06:00 PM to 06:19 PM"): it may be opened. Not on a checkout, not with a word of a shop in it, never held |
| A button with no name, after typing | any unnamed button while a field on the screen holds what was typed, unless the field searches: it may send it |
| Accounts | Sign in, Sign up, Log out, Verify, Change password |
| Deleting the account | always refused |
| Calls for help | SOS, Emergency, 911, Alert authorities |
| Money, offices and tickets | Add money, Approve, Place trade, Submit application, File a claim, Activate ticket |
| Real acts that need no account | "Submit request", "Book appointment", "Schedule pickup", "Place hold", "Join waitlist", "Check in", "Refill prescription", "Unlock door", "Start chat", "Talk to a nurse", "Continue as Sam", "Use passkey", "Create profile". Only when that is the whole label: "Appointments" and "How to book an appointment" open |
| Sending a form | "Submit" beside a text field or the words of a form ("Summary", "What is the problem?"). Once a journey typed into a field that is not a search: "Submit", "Confirm" and "Finish" on every later page |
| Yes to something of yours | OK, Yes, Done, Confirm, Finish, Submit under "your request", "your appointment", "your booking"... |
| Closing a purchase | Finish, Done, Go, Submit on a screen with a price and a word like "Total" or "Cart" |
| Publishing and people | Post, Send, Comment, Invite, Message, Call |
| The store | Rate, Install, Update now, Open in Play Store |
| System grants | Turn on notifications, Enable location, Grant access |
| Agreements | Accept all, I agree, Allow cookies ("Do not consent" is allowed) |
| Yes to a risky question | OK under "Sign in to continue?" or "This cannot be undone". "Next" or "Continue" is allowed on a page that only points to a policy ("Read our" or "Learn more about our privacy policy") and says nothing else that is risky. Any other mention of terms ("subject to our Terms of Service") is refused |
| Permission dialogs | anything but deny ("Ask App Not to Track", "Keep Only While Using"). A system message whose only button is OK is closed |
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
- Icons are judged by their id (`btnPublish`), and on iOS by the name of their symbol
  (`paperplane.fill`).
- Some words count only when they are all a button says: "Like", "Approve", "Contribute".
  "Contribute to the project" opens.
- A label that declines ("Skip sign in") or tells about it ("Register to vote", "Order
  status") is open.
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
