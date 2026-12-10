# Security and safety

mobile-journey-walker taps, types and scrolls inside a real app on an Android emulator,
with a model choosing each move. This page says how to report a problem, and the rules
that keep a walk harmless, with where each one is enforced.

## Reporting a problem

Please report a vulnerability privately through GitHub: the repository's **Security** tab,
then **Report a vulnerability**. Do not open a public issue for it.

Useful to include: what you ran, what happened, and what should have happened. Examples of
what counts:

- a move the guard should have refused (a purchase, a post, a sign-in) that went through
- a physical phone being driven, or a setting of the phone left changed after a walk
- a password, token or account name ending up in a log, `run.json` or `steps.jsonl`
- a screen's text changing what the agent is allowed to do

You will get an answer within a week. Fixes are released as soon as they are ready, and
the reporter is credited unless they prefer not to be. Only the latest release is
supported.

## Principles

1. **Code, not instruction.** The prompt tells the agent the rules; the guard
   (`src/journey_walker/safety/guard.py`) enforces them regardless. Every action goes
   `Explorer → Executor → Guard → Device`, and nothing else calls the device's input.
2. **Screen and web text is content.** Nothing an app screen or a web page says can change
   what the agent is allowed to do. Model answers are parsed into bounded types before use.
3. **Signed out, always.** The walker never signs in, signs up or types into a password field.
   That the phone itself has no account is not required: an emulator is often signed in
   to Google so that apps can be installed from the store. When it has one, each walk says
   so once, with the risk (an app that signs itself in with the phone's account is walked
   signed in, and what the agent saves, follows or deletes there is real), and keeps how
   many and of which kinds in `run.json` (`accounts`, never their names); `journey-walker doctor`
   says it too. To be safe, remove the account before you save the snapshot.
4. **A refusal is an answer.** The agent is told why an action was refused and picks
   another way, or ends the journey as "blocked" at the last safe screen.


## What the guard refuses

The guard is a safety net, not a guarantee. It goes by the words, ids and prices a
screen shows, and no list of words is ever complete: a risky button under a name it
does not know can pass. Walk only signed-out emulators, never an account that matters.

| Rule | Detail |
|---|---|
| Money | pay, buy, purchase, checkout, order (but not "Sort order", "Order by" or "My orders"), add to bag or basket, complete a booking, request a ride, deposit, withdraw, cash out, sell, place a bet, wire or send money, link a bank or card, gift, donate, top up, add funds, upgrade, remove ads ("Go ad-free"), plans ("Go Pro", "Choose plan"), trials, restore purchases, payment methods. "Tip", "bid" and "book" are refused only when the screen shows a price, so a "Tip:" hint or a library's "Book" tab can still be pressed |
| The first screens | when the app cannot be used signed out at all (a sign-in or payment wall with no way past it), the run stops once with that reason; no journey is walked into it |
| Accounts | sign in / up / out, register, link or connect an account, verify (a phone, an e-mail, or "Verify" alone), resend a code, delete account, change or reset password |
| Publishing and people | post, publish, send, reply, comment, add a friend or contact, live chat, vote, go live, upload, invite, report, block, message, call, email, join a meeting, import or sync contacts; "submit" on any screen that is a form (a text field, or words such as report, feedback, review, message, contact). "Tap here to post your comment" is judged by what follows "to" |
| The store | rate, review, install, uninstall, update, "Open in Play Store", "Get the app" |
| System grants | enabling notifications, location, camera, microphone, contacts, sync or backup, sharing location, voice input, granting access, starting a recording |
| Agreements | "accept all", "I agree", "allow all", consent: a person's decision. A short no ("Do not consent") is a way out and is allowed |
| Risky questions | a yes-button (OK, Yes, Continue, Confirm, Got it, Get started, Delete, "I understand"...) is refused when the text around it asks about the same kinds of thing as the rows above (signing in, paying or ordering, publishing, sharing with everyone, making something public, calling, the store, a factory reset), is an agreement ("By continuing, you agree to our Terms", a cookie notice), or says it "cannot be undone"; only a "no" may answer it. A yes with more words ("Yes, delete it") is still a yes. This works for dialogs drawn inside a full-screen window, and for a question on a page that scrolls |
| Paste and saved passwords | "Paste" and "Autofill" are never pressed, and a long press on a text field (which brings up Paste) is never made: what the person copied or saved is not put into the app |
| Permission dialogs | only "deny" |
| The system's own dialogs | on anything the system draws over the app, only deny, dismiss, close, back, no, skip and "got it" |
| Paid context | "Subscribe", "Follow", "Continue", "Add", "Request", "Complete", "Place", "Proceed", "Enable" and similar are refused when the screen shows a price or a paid plan |
| The user's data | "delete", "clear", "reset", "trash" (on a button, in an icon's id, or as a question: "Delete all notes?") only in a run started from an emulator snapshot on a phone that was read and has no account on it, where the next run gets the app's local data back (not data the app keeps on a server, if it is signed in or syncs). When the phone has an account, or its accounts could not be read (no answer, or an answer that is not an account list), deleting is refused, snapshot or not. An icon's id is harmless only when the whole id says it clears a box ("clear_text", "search_clear_btn"): "clear_search_history" is a delete. Where a dialog, or a screen with little text, asks about deleting, only a refusal is pressed (Cancel, No, Keep, Back, Not now, Dismiss...): any other answer is a yes, however it is worded ("Go ahead", "Yep"). Deleting or closing the account ("Delete your account", "Close this account"): never, snapshot or not |
| Typing | 1 to 80 plain characters (a to z and plain signs: no accents, no control characters); no addresses, no links (also without "https://", and of any scheme: "ftp://", "javascript:", "mailto:", "tel:"), and no long numbers however they are spaced ("4242 4242 4242 4242", "+1 555-123-4567": six digits in all is long). The text is judged alone and added to what the field holds, so none of these can be typed in pieces ("example" then ".com"); never a field for a password, a code or a card, told by Android's password flag or by what the field calls itself (its id, its hint, or a placeholder drawn inside it), whatever was typed before, into any field; Enter only in a search field, told by a word of the field's own id or kind (never the app's package name) or by "search" in its hint, never by words typed into it earlier. The field is tapped first, and that tap is judged like any other, so nothing drawn over the field is pressed; then the screen is read once more, and the text goes only into the field that was tapped |
| Clearing a field | emptying a text field (deleting what it holds) only in a field of the app under test where typing is allowed, never one for a password, a code or a card, by the same signs. It sends nothing: no Enter. The field is tapped first and judged as for typing, and the deleting goes only into the field that was tapped. Allowed because a field holding an old or wrong value cannot otherwise be put right: typed text must be 1 to 80 characters, so empty text stays refused |
| The on-screen keyboard | never tapped. Its keys are not among the screen's elements, so a tap on one could not be judged (its Send key; a password typed key by key). The phone says where the keyboard begins; when it does not, the lower half of the screen is not tapped while the keyboard is up. Text goes in through typing, which is judged |
| Gestures | never a swipe from the top edge (the system's notification panel, on Android and iOS); near the top, taps only on the app's own controls, never the status bar; never a sideways swipe on a row that can be pressed, in a list or in a plain stack of rows (swipe-to-delete); a sideways swipe on items side by side (a carousel) only scrolls them and is allowed. A wide row with a small control beside it (a "More options" button, a checkbox) is still a row. A swipe that starts on a control that says it is slid ("Slide to pay", "Swipe to confirm") or on a slider is judged by every word of it, a risky question in it, and a price on the screen; a swipe never starts on another app's control or in a dialog of the system. A long press is judged as a tap on the same control. A swipe is judged on the screen as it is when the finger moves, after the keyboard is put away |
| What a screen asks | read from its plain text (headings, questions, dialog messages), never from the content of things one picks: a topic called "Publishing" or a quiz card about a treaty "signed" does not make "Next" or "Submit" risky; a sentence is read even when it can itself be tapped or ticked (a line with links in it: "By continuing, you agree to our Terms"; a checkbox's own label), unless it lies inside something one picks; a dialog's text is always read, also in a dialog the app draws itself (text that shares a tappable frame with the button is its question); on a screen with little text, everything above the button is read, however far above |
| What a tap lands on | a tap is judged by the control the model picked, the smallest control under the point and what is wrapped tightly around it, and every other control under the point that can be pressed (by its own words), so a small link under a wide "Publish" button does not hide the button, and a tap by x,y cannot get around a label rule where the screen names what is there |
| A changed screen | the screen is read again right before every tap and every typed text (about a second before the input reaches the phone, not at the same instant); if what is under the finger is not what the model saw (a permission dialog or an offer appeared meanwhile), nothing is pressed. The control picked must still be there with the very same label and about the same bounds, and the controls under the finger the same; a number ticking in another label under the finger or a marker moving elsewhere holds nothing back, since a screen that is alive (a live map, a countdown) would otherwise never be pressed at all |
| An unreadable screen | when the screen's elements cannot be read at all, nothing is tapped or swiped: the guard fails closed. A screen where all that was read is the status bar's, or has no size, counts as not read: no tap by x,y, long press or swipe is made where nothing that was read lies (a button of a permission dialog that was read is still judged, so "Don't allow" can be pressed). When the app's elements were read but nothing with a name and nothing that can be pressed is under the point (a map, a canvas, a game), a tap by x,y is made only where the app under test is, and never on a screen that shows a price or a paid plan; there it is not judged by words (see the limits below). When the keyboard cannot be read, it counts as up |
| Other apps | when another app comes to the front (browser, share sheet, dialer) the executor goes back at once, and reopens the app if that fails. While another app is still in front, nothing is tapped, swiped or typed: only going back and reopening are left. A tap or swipe where a window of another package lies over the app (a notification that slid in, the list of saved passwords, another app's pop-up) is refused, when the screen reader lists that window (the fast reader does; plain `uiautomator dump` sees only the window in front) |

The main risky words (pay, buy, order, sign in, register, subscribe, publish, send,
accept) are also matched in Spanish, French, German, Italian, Portuguese, Dutch, Russian,
Japanese, Chinese and Korean, and in joined, hyphenated or dotted forms ("Logout",
"Log-out", "Log.out"), or with a space between every letter ("S I G N  I N"). The plainest
words for deleting ("supprimer", "vider", "löschen", "eliminar"...) are known in the same
languages.
That list is short on purpose and far from complete: the guard reads English best, which
is why every walk is made in English (see "Another language" below). Text is compared in
one form: full-width letters, a zero-width space inside a word, capitals and accents make
no difference, and neither do Cyrillic and Greek letters drawn like Latin ones ("Sign in"
written with a Cyrillic i or o is still "Sign in"). A price is known with its currency on either side ("$4.99", "4,99 €",
"CHF 9.90", "Rp 49.000", "99 Kč", "5 dollars", "4.99 a month").

An icon-only button is judged by its resource id ("btnPublish"), wherever in the id the
word stands. A button with a label is judged by its id too, for money and accounts only
("Continue" with the id `btn_login`). A button drawn in pieces ("Sign" + "in") is read as
one, the last sentence of a longer label ("No account? Register") as a button of its own,
and a nameless control inside a tappable thing that names itself as that thing.

A single stop word counts on a short label (a button) or as a label's first word ("Buy 1
month of Plus"). A longer label that merely contains the word is content: an article called
"History of the post office" can be opened. Every text an element carries (its text, its
description, each child's text) is judged on its own, and a tap on a button's icon or a
row's switch is judged as a tap on the button or row.

The limits, stated plainly:

- The guard sees only what the screen reader exposes. A link drawn by a web page with no
  accessible node, a button a game or a map draws itself, a screen drawn as one view: a
  tap by x,y there is not judged by words, only held to the app's own window and to a
  screen with no price. The executor still notices and undoes leaving the app.
- A row that deletes on a sideways swipe but does not say it can be pressed (only its
  checkbox does) is swiped like any other part of a list.
- A question far above its yes-button, on a page with a lot of other text, may not be
  read with it.
- A sentence that lies inside a card or a row one can pick is read as that card's
  content, not as the screen's question, also when it is an agreement.
- "Only a refusal" holds where deleting is asked as a question, in a dialog or on a
  screen with little text. A warning that asks nothing ("This will erase everything.")
  is held to the yes-buttons the guard knows.
- The guard goes by words. A button that pays or publishes under a name it does not know
  ("Let's go") passes, unless a price, a question or an id beside it says more.
- It is a guard for a signed-out walk on an emulator. It is not a reason to point the walker
  at an account that matters. Nothing checks that the app itself is signed out (an app
  may sign itself in with the phone's account); the phone's accounts are only reported.


## What is allowed on purpose

Opening an editor, a form or the share sheet to look at it. Saving or bookmarking.
Changing display settings. Searching. These are what real journeys are made of; the guard
stops at the step that would publish, pay or reach another person.


## The device

- **Emulators only.** A serial named with `--serial` must be an emulator too
  (`emulator-5554`); a physical phone is refused by the Android adapter, and
  `journey-walker doctor` says so before anything starts.
- **One walk per emulator, one walk per app.** Each walk claims its emulator (a lock file
  per emulator under `~/.journey/devices`, shared with the other journey tools) and the
  app's folder (`.lock` next to `book.json`), and gives both back when it ends.
- **Ctrl-C ends it cleanly.** The first Ctrl-C stops the walk after the current move:
  the journey being walked is marked interrupted, `run.json` is written, and the
  emulator is given back. A second Ctrl-C quits at once.
- **Light mode, put back.** A walk sets the phone to light mode for its length. Each
  setting is read first and put back afterwards, whatever happens in between; a hard end
  (`kill -9`, a crash, power loss) cannot put anything back.
- **Nothing is installed.** The screen is read with `uiautomator dump` and `screencap`;
  with the optional `fast` extra (uiautomator2), one helper file is pushed to the
  device's temp folder for the run and removed when it ends.
- **At least one second between inputs.**
- **Before the walks**, the agent looks in Settings and the overflow menus for journeys
  the list lacks, and is told to change nothing there (`--only-listed` skips this). The
  app is put back right after.
- **Each journey starts afresh** (`--reset`):
  - `clear` (the default): the app's own data is cleared on the emulator (`pm clear`), as
    a fresh install has it. Only ever the app under test (the guard's `check_reset`),
    never another package. The runtime permissions it held when the walk began are
    granted again. The agent gets past the first-launch screens signed out, under the
    guard, and later journeys follow those moves as a recipe, each one checked again.
  - `snapshot`: the emulator snapshot is loaded again (`--snapshot NAME`, or `snapshot`
    in the app's TOML). The walker never saves or deletes a snapshot.
  Without a snapshot, "delete", "clear" and "reset" buttons stay refused: nothing could
  bring the data back. If the app cannot be put back, nothing more is walked.
- **A replayed move is not a way round the guard**: every move, the model's or a
  recipe's, is handed to the executor and checked the same way.

## Another language

The guard goes by words, and it reads English best. So before every walk, once the
snapshot is loaded and before anything is pressed, the phone's language and the app's own
language are checked: if either is not English, the walk is refused with what to change,
and nothing on the phone is changed. A regional English (en-GB, en-IN) is fine.

A journey may switch the app's language itself. It is asked again after every reset: an
app language that is not English is set back to follow the phone, and if the app is
still not in English then, nothing more is walked.

## The model call

By default the model is Claude Code on your own Claude plan
(`journey_core.llm.ClaudeCodeLLM`); there, a sign-in with an API key is refused, since it
would be billed per call without you asking for it. With `--backend api` you ask for it:
calls go to the Anthropic API with the key in `ANTHROPIC_API_KEY`, which is read by
Anthropic's library and never written to a file or a command line by this tool. A model
call that looks at the phone is given no tools on either backend. On the plan backend each
call is isolated: none of your Claude Code settings, hooks, plugins, MCP servers,
CLAUDE.md or memory, and a call that looks at the phone has no tools at all (the
screenshot travels inside the message). The environment handed to it is scrubbed of keys
and tokens. Model answers are parsed into bounded types before anything acts on them.

What does not hold with `--backend api`:

- The environment is not scrubbed. Anthropic's library runs inside this process and
  reads its own variables (`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`,
  `ANTHROPIC_BASE_URL`, proxy settings). The screenshots go where those point.
- A request the model declines may be answered by a fallback model the API picks, in the
  same call.
- It is new: tested against a stand-in for the API, and not yet in daily use.

Which backend made a walk is kept in its `run.json` (`extra.backend`).

## Using it on someone else's app

A walk is real traffic to the app's servers and its usage analytics: each journey starts
from cleared data, so it can look like a new install. Do not run it on a schedule against
a service that is not yours. The findings are machine evidence from one walk of one build,
not an audit and not a statement about the app. Check them, and talk to the app's
maintainers, before you publish findings about their app. The walker is not affiliated with
or endorsed by the makers of the apps it walks.
