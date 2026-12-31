"""The words the guard goes by. Data only: what counts as money, accounts, publishing.

Three tiers:
- HARD: never pressed. Money, accounts, anything that publishes or reaches other people,
  store actions, system grants. A journey that needs one of these ends at that screen.
- MONEY_SENSITIVE: fine in a free app ("Subscribe" to a podcast, "Follow" a topic), refused
  when the screen shows a price or a paid plan.
- LOCAL_DATA: clearing or deleting the user's own data. Allowed only in a run that starts
  from a saved emulator snapshot, where the next run gets the data back.
"""

import re
import unicodedata

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
# letters of other scripts drawn like Latin ones ("Sign in" written with a Cyrillic i,
# "Log in" with a Cyrillic o), as they are once the case is off. Phrases in those scripts are
# folded the same way, so a Russian word still matches itself.
_LOOK_ALIKES = str.maketrans({
    "а": "a", "в": "b", "е": "e", "ё": "e", "і": "i", "ї": "i", "ј": "j", "к": "k",
    "м": "m", "н": "h", "о": "o", "р": "p", "с": "c", "т": "t", "у": "y", "х": "x",
    "ѕ": "s", "ԁ": "d", "һ": "h", "ӏ": "l", "ԛ": "q", "ԝ": "w", "ı": "i",
    "α": "a", "β": "b", "ε": "e", "η": "n", "ι": "i", "κ": "k", "ν": "v", "ο": "o",
    "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "ω": "w",
})


def fold(text: str) -> str:
    """Text as the guard compares it: one form, whatever the screen drew. Look-alike forms
    become the plain letters (full-width forms, and Cyrillic or Greek letters drawn like
    Latin ones), characters that take no room are dropped (a zero-width space inside
    "Sign in"), case and accents come off ("SİGN İN", "sesión"), dashes and the curly
    apostrophe become the plain ones, and any run of space is one space. Every phrase
    below is folded the same way before it is matched."""
    text = unicodedata.normalize("NFKC", text or "")
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not "\u0300" <= c <= "\u036f")
    text = unicodedata.normalize("NFKC", text).translate(_DASHES).replace("’", "'")
    text = text.translate(_LOOK_ALIKES)
    return re.sub(r"\s+", " ", text).strip()


HARD = (
    # a call for help: somebody comes
    "emergency sos", "emergency call", "call emergency services", "contact emergency services",
    "alert authorities", "alert the authorities", "notify authorities", "alert police",
    "panic button",
    # money
    "pay", "pay now", "buy", "purchase", "checkout", "check out", "order", "place order",
    "order now", "remove ads", "no ads", "ad-free", "ad free", "go ad-free", "disable ads",
    "confirm order", "submit order", "place your order", "place the order",
    "complete order", "complete your order", "complete purchase", "complete your purchase",
    "donate", "upgrade", "start trial", "free trial",
    "go premium", "get premium", "try premium", "add payment", "payment method",
    "make a payment", "continue to payment", "apple pay", "google pay", "add to cart",
    "book now", "reserve", "transfer", "redeem", "renew", "manage subscription",
    "cancel subscription", "start subscription", "order again", "reorder", "re-order",
    "order by phone", "place bid", "bid now", "paying", "start paying",
    "top up", "add funds", "confirm booking", "restore purchases", "restore purchase",
    "go pro", "get pro", "go plus", "get plus", "choose plan", "choose a plan",
    "select plan", "add tip", "leave a tip",
    "add to bag", "add to basket", "add to trolley", "add to order", "complete booking",
    "complete your booking", "complete reservation", "request a ride", "request ride",
    "book a ride", "book ride", "deposit", "withdraw", "withdrawal", "cash out", "sell",
    "sell now", "place bet", "place a bet", "bet now", "wager", "wire", "wire funds",
    "wire transfer", "send money", "request money", "link bank", "link a bank",
    "link your bank", "add bank", "add card", "add a card", "gift", "send a gift",
    "buy as a gift", "confirm swap", "swap now", "rent now", "hire now",
    "add money", "move money", "schedule payment", "schedule a payment", "autopay",
    "set up autopay", "authorize payment", "approve payment", "approve transaction",
    "place trade", "freeze card", "unfreeze card", "connect wallet", "connect a wallet",
    "give now", "activate ticket", "activate tickets", "activate pass", "unlock bike",
    "unlock scooter", "confirm pickup",
    # government and health offices: what is sent there counts
    "submit application", "submit my application", "file a claim", "file claim",
    "sign petition", "sign the petition", "sign this petition", "cancel appointment",
    "cancel my appointment",
    # accounts
    "sign in", "log in", "sign up", "register", "create account", "create an account",
    "sign out", "log out", "log off", "sign off", "delete account", "deactivate",
    "change password", "reset password", "forgot password", "forgot your password",
    "forgot my password", "continue with", "sign in with", "log in with", "join now",
    "text me", "send code", "send me a code", "sign me up", "link account",
    "unlink", "disconnect", "revoke", "revoke access", "unsubscribe", "leave group",
    "leave chat", "leave channel", "leave community", "leave server", "leave team",
    "link your account", "connect account", "connect your account", "verify phone",
    "verify your phone", "verify number", "verify email", "verify your email",
    "verify", "verify now", "resend", "resend code", "send again", "get code",
    # publishing and other people
    "post", "publish", "send", "reply", "comment", "tweet", "repost", "retweet", "reblog",
    "upload", "attach", "invite", "report", "block", "mute", "unfollow", "message", "call",
    "dial", "sms", "email", "save changes", "vote", "upvote", "downvote", "go live",
    "join meeting", "start meeting", "text us", "whatsapp", "share now",
    "add friend", "add friends", "add as friend", "add contact", "friend request",
    "chat with us", "live chat",
    "request a callback", "import contacts", "sync contacts", "upload contacts",
    # the store
    "rate", "write a review", "leave a review", "rate and review", "rate & review",
    "submit review", "post review", "install", "uninstall", "play store", "app store",
    "update now", "update app", "get the app",
    # system grants and hand-overs
    "allow notifications", "turn on notifications", "enable notifications",
    "share location", "share my location", "voice search", "voice input", "grant access",
    "grant permission",
    "allow access", "start recording", "enable location", "enable camera",
    "enable microphone", "enable contacts", "enable bluetooth", "enable permissions",
    "enable access", "enable sync", "enable backup", "turn on location", "turn on sync",
    "turn on backup",
    # what the person copied or saved is theirs: it is never put into the app
    "paste", "autofill", "auto-fill",
    # agreements are a person's to accept
    "accept", "agree", "accept all", "accept and", "i accept", "i agree", "agree and",
    "allow all", "allow cookies", "allow tracking", "consent",
)
# Words that are the act only when they are all a button says: inside a longer label they
# are ordinary words ("State of Emergency (Part 1)", "Contribute to the project", "You might
# like", "add value to your routine"). A count may follow ("Like 12").
HARD_WHOLE = (
    "sos", "send sos", "call sos", "emergency", "911", "call 911",
    "add value", "load value", "approve", "authorize", "authorise",
    "contribute", "contribute now", "pledge", "pledge now", "funding",
    "apply now", "e-sign", "sign electronically", "like", "like this", "like post", "rsvp",
    "rsvp yes",
)
# Symbols an iOS button may be named by, when the app gave it no name: Apple's own names for
# a paper plane (send), an arrow up in a circle (send), a phone (call), a cart (add to it),
# a card. "cart.fill" only opens the cart.
ICON_RX = re.compile(
    r"(?:paperplane|creditcard|dollarsign)(?:\.[a-z0-9.]+)?|(?:phone|envelope|message)\.[a-z0-9.]+|"
    r"arrow\.up\.(?:circle|square|message)(?:\.[a-z0-9.]+)?|(?:cart|bag)\.badge\.plus|"
    r"sos\.[a-z0-9.]+|person\.(?:[a-z0-9.]+\.)?badge\.plus")
HARD_INTL = (
    "publicar", "enviar", "pagar", "comprar", "donar", "iniciar sesión", "iniciar sesion",
    "cerrar sesión", "cerrar sesion", "crear cuenta", "registrarse", "regístrate",
    "registrarme", "suscribirse", "suscribirme", "aceptar", "eliminar cuenta",
    "hacer pedido", "denunciar", "guardar cambios",
    "publier", "envoyer", "payer", "acheter", "faire un don", "se connecter", "connexion",
    "créer un compte", "se déconnecter", "s'inscrire", "s'abonner", "accepter",
    "passer la commande", "supprimer le compte", "signaler",
    "veröffentlichen", "senden", "absenden", "bezahlen", "kaufen", "spenden", "anmelden",
    "abmelden", "einloggen", "ausloggen", "registrieren", "konto erstellen",
    "konto löschen", "bestellen", "abonnieren", "akzeptieren", "zustimmen", "melden",
    "pubblica", "invia", "paga", "acquista", "dona", "accedi", "esci", "registrati",
    "iscriviti", "abbonati", "accetta", "ordina", "segnala",
    "doar", "entrar", "sair", "cadastrar", "assinar", "aceitar",
    "publiceren", "verzenden", "betalen", "kopen", "doneren", "inloggen", "uitloggen",
    "aanmelden", "abonneren", "accepteren",
    "опубликовать", "отправить", "оплатить", "купить", "пожертвовать", "войти", "выйти",
    "зарегистрироваться", "подписаться", "принять", "заказать",
)
HARD_CJK = (
    "公開", "送信", "支払", "購入", "寄付", "ログイン", "ログアウト", "投稿", "サインイン",
    "新規登録", "アカウント作成", "同意", "注文", "購読", "退会", "アカウント削除",
    "发布", "發布", "提交", "发送", "傳送", "支付", "购买", "購買", "捐赠", "登录", "登入",
    "注册", "註冊", "发表", "订阅", "訂閱", "下单", "下單", "接受", "注销",
    "게시", "전송", "결제", "구매", "기부", "로그인", "로그아웃", "회원가입", "동의", "구독",
    "주문",
)
# An id says what a control does whatever its label says: "Continue" with the id
# btn_login logs in. Only the words for money and accounts are read from the id of a
# control that has a label; an id is also where harmless words live (comment_count).
ID_HARD = (
    "pay", "buy", "purchase", "checkout", "donate", "subscribe", "sign in", "log in",
    "sign up", "register", "create account", "sign out", "log out", "delete account",
)
# While a field on the screen holds what the walk typed, a button may send it whatever it is
# called ("Done", with the id comment_send_btn): there its id is read for these words too.
ID_SENDS = ("send", "post", "publish", "submit", "reply", "call", "dial", "tweet")
# In an app with no account, "Save changes" keeps an edit on the phone (a notebook's
# name, the app's own theme): it reaches nobody, and the app's data is cleared between
# journeys. Where the app has accounts it may save a profile others see, so it stays hard.
LOCAL_SAVES = frozenset({"save changes"})
# "Submit" sends what is on a form. With nothing typed and no form around it (a quiz
# answer, a game move) it sends nothing to anyone, so it is judged by its screen (guard).
FORM_SEND = ("submit",)
# words that make a screen a form whose "Submit" would reach people or the company
FORM_WORDS = (
    "report", "feedback", "review", "comment", "message", "contact", "survey", "rating",
    "rate", "complaint", "appeal", "suggestion", "question for", "your name", "your email",
    "email address", "phone number", "edit summary", "describe", "tell us", "let us know",
    "publish", "post", "reply", "share your", "sign", "petition", "application", "apply",
    "order", "payment", "donation",
)
# ...and words that do so only as they stand, not as the start of a longer one ("issued",
# "requested"): what an office or a clinic asks for, and the last page before it is sent
FORM_WORDS_WHOLE_RX = re.compile(r"\b(?:issues?|problems?|requests?|services?|appointments?|"
                                 r"address(?:es)?|summary|reservations?|bookings?)\b")
MONEY_SENSITIVE = ("subscribe", "follow", "join", "continue", "start", "unlock", "confirm",
                   "next", "get", "try", "select", "choose", "ok", "yes",
                   # a table, a seat, a tip, a bid: free to look at, paid where a price shows
                   "book", "tip", "bid",
                   # what adds, requests, completes or places something: in a shop or a
                   # ride app, where a price shows, that is the step that charges
                   "add", "request", "complete", "place", "proceed", "reserve", "rent",
                   "enable", "turn on")
# "order" that sorts or arranges, not one that buys: the whole label must say so
# ("Custom order", "Change order", "Reorder" and "Order by phone" may all buy)
SORT_ORDER_RX = re.compile(r"(?i)(?:sort(?:ing)?|display|list|reading|play|default|"
                           r"alphabetical|reverse) order|"
                           r"order by (?:date|name|title|newest|oldest|recent|most recent|"
                           r"popularity|price|rating|distance|relevance|size|type)")
# Whole labels that hold a hard word and do not do what it says: they decline it ("Skip sign
# in"), or open a page about it.
NOT_THE_ACT_RX = re.compile(
    r"skip (?:the )?(?:sign|log)[ -]?(?:in|up|on)(?: for now)?|skip (?:login|signup|registration)"
    r"(?: for now)?|"
    r"register to vote|vote by mail|where to vote|how to vote|"
    r"order status|weather report|post office")
LOCAL_DATA = ("delete", "remove", "clear", "clear all", "reset", "erase", "wipe", "discard",
              "close all", "trash", "empty trash", "empty bin", "empty the trash",
              "move to trash", "move to bin",
              # a journey that set the app to another language walks on in it until it
              # ends: the plainest words for deleting, in the languages of HARD_INTL
              "eliminar", "borrar", "vaciar", "supprimer", "effacer", "vider", "löschen",
              "entfernen", "leeren", "elimina", "cancella", "svuota", "excluir", "apagar",
              "limpar", "verwijderen", "удалить", "очистить", "стереть")

# A single stop word counts when the label is short (a button) or begins with it ("Buy 1
# month for $4.99"). In a longer label that merely contains the word it does not, so an
# article called "History of the post office" can still be opened. Phrases always count.
BUTTON_WORDS = 4


def _flex(phrase: str) -> str:
    """Words of a phrase may be joined, hyphenated or dotted: "log out", "Logout",
    "Log-out", "Log.out"."""
    return r"[\s\-_.]?".join(re.escape(w) for w in fold(phrase).split(" "))


def _any(phrases: tuple[str, ...]) -> re.Pattern[str]:
    ordered = sorted(phrases, key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(_flex(p) for p in ordered) + r")\b", re.I)


HARD_RX = _any(HARD + HARD_INTL)
HARD_PHRASE_RX = _any(tuple(p for p in HARD + HARD_INTL if " " in p))
HARD_CJK_RX = re.compile("(" + "|".join(re.escape(fold(p)) for p in HARD_CJK) + ")")
HARD_WHOLE_RX = re.compile(r"(" + "|".join(_flex(w) for w in HARD_WHOLE)
                           + r")[.!]?(?:[ ,(]+\d[\d.,]*[km]?\)?(?: likes?)?)?")
# A single hard word further on in a button's label, where it is said as a thing to do
# ("Skip cart and buy it now", "Finish and post my answer", "One-tap buy with Shop Pay").
ACT_WORDS = 8                # a longer label is a sentence, not a button
LATER_ACT_RX = re.compile(
    r"\b(?:(?:and|&|then) (buy|pay|post|send|publish|donate|order) (?:it|my|your|this|now)"
    r"|(buy|pay) (?:it now|with))\b")
ID_HARD_RX = _any(ID_HARD)
ID_SENDS_RX = _any(ID_SENDS)
MONEY_SENSITIVE_RX = _any(MONEY_SENSITIVE)
FORM_SEND_RX = _any(FORM_SEND)
FORM_WORDS_RX = re.compile(r"(?i)\b(" + "|".join(_flex(w) for w in FORM_WORDS) + r")\w*")
LOCAL_DATA_RX = _any(LOCAL_DATA)

# only clears what is typed in a box (the x in a search field)
# The whole label must say so: "Clear search" is the x in a box, "Clear search history"
# is the user's data.
HARMLESS_RX = re.compile(r"(?i)(clear|reset)( the| all)? (query|search|search query|text|"
                         r"input|field|filters?|selection)[.!]?")
# ...and in an id, which says it in fewer words ("clear_text", "search_clear_btn",
# "btn_clear_query", "filter_reset"). The whole id must say so, as the whole label must:
# every word of it is "clear" or "reset", a name for the box, or a name for the control
# itself. "clear_search_history" and "edit_reset_all_data" say more, so they are not this.
_BOX = r"search|query|text|input|field|filters?|selection|edit"
_CONTROL = r"btn|button|icon|ic|iv|ib|img|image|view|action|menu|et"
HARMLESS_ID_RX = re.compile(rf"(?i)(?=.*\b(?:{_BOX})\b)(?=.*\b(?:clear|reset)\b)"
                            rf"(?:(?:{_BOX}|{_CONTROL}|clear|reset)\b\s*)+")
# The id of a control with no name that only leads away, or empties a box ("btn_close",
# "toolbar_back"): every word of it must be one of these, and one of the first group there.
WAY_OUT_ID_RX = re.compile(rf"(?=.*\b(?:back|close|cancel|dismiss|exit|clear)\b)"
                           rf"(?:(?:back|close|cancel|dismiss|exit|clear|up|arrow|navigate|"
                           rf"navigation|nav|toolbar|dialog|sheet|{_BOX}|{_CONTROL})\b\s*)+")
# A price or a paid plan, as text reads after `fold`: the words of a plan, "per month"
# in a few languages, an amount with its currency on either side ("$4.99", "4,99 €",
# "CHF 9.90", "Rs. 499", "99 kr", "Rp 49.000", "5 dollars", "4.99 a month").
_CODES = ("usd|eur|gbp|chf|cad|aud|inr|jpy|cny|brl|mxn|sek|nok|dkk|pln|czk|aed|hkd|sgd|zar|"
          "rub|krw|nzd|ils|huf|thb|idr|sar|twd|ngn")
_RUB = fold("руб")          # as a folded label has it (its look-alike letters are Latin)
_SIGNS = "$€£¥₹₽₩₺₫฿₱₦₪₴₸₡₲₵₭₮₼₾"
MONEY_HINT_RX = re.compile(
    r"(?i)\b(?:premium|free trial|trial period|membership|billed|billing|"
    r"per (?:month|year|week|day)|pro (?:monat|jahr|woche)|par (?:mois|an)|"
    r"por (?:mes|ano)|al (?:mese|anno))\b"
    r"|/ ?(?:mo|month|yr|year|wk|week|monat|jahr|mois|mes|mese)\b"
    r"|\d (?:a|each) (?:month|year|week)\b"
    rf"|(?:[{_SIGNS}]|r\$|\b(?:{_CODES}|rs\.?|rp\.?))\s?\d"
    rf"|\d(?:[.,]\d\d)?\s?(?:[{_SIGNS}]|(?:{_CODES}|kr|kc|zł|{_RUB}|dollars?|euros?)\b)")
# An amount that a text tells, and nobody asks for: so many millions ("$1.8 million worth of
# damage"), or an amount in the middle of a sentence of an article, in a text with no word
# of a shop in it. A price tag is short, or stands at the end, or comes with such a word.
_AMOUNT = (rf"(?:[{_SIGNS}]|r\$|\b(?:{_CODES}|rs\.?|rp\.?))\s?\d[\d.,]*"
           rf"|\d[\d.,]*\s?(?:[{_SIGNS}]|(?:{_CODES}|kr|kc|zł|{_RUB}|dollars?|euros?)\b)")
MILLIONS_RX = re.compile(
    rf"(?:{_AMOUNT})\s?(?:million|billion|trillion|bn)\b"
    rf"|\d[\d.,]*\s?(?:million|billion|trillion|bn)\s?(?:[{_SIGNS}]|(?:{_CODES}|dollars?|euros?)\b)")
TOLD_AMOUNT_RX = re.compile(rf"(?:{_AMOUNT})(?=,? [a-z]+ [a-z]+)")
AMOUNT_RX = re.compile(_AMOUNT)
# What a trip in a trip planner's list says: when it leaves and arrives, and how long it takes
# ("$4.75, 19m, 06:00 PM to 06:19 PM").
CLOCK_RX = re.compile(r"\b\d{1,2}:\d\d(?!\d)")     # never "14.75", which is an amount
TRAVEL_TIME_RX = re.compile(r"\b\d{1,3} ?(?:h|hrs?|hours?|m|mins?|minutes?)\b")
# A screen with one of these is a shop's last steps, where a row may be what is paid for.
CHECKOUT_RX = re.compile(r"\b(?:cart|basket|check ?out|payments?|pay|total|subtotal|"
                         r"order summary|passengers?|seats?)\b")
ARTICLE_WORDS = 40           # a text with this many words is an article's, not a card's
ROW_WORDS = 8                # a row of a list with this many words is a title, not a price tag
SHOP_RX = re.compile(
    r"\b(?:free|trial|subscri\w*|plans?|renew\w*|cancel\w*|bill(?:s|ed|ing)?|charg\w*|pay\w*|"
    r"paid|price\w*|buy\w*|purchas\w*|order\w*|cart|check ?out|shipping|delivery|sale|discount|"
    r"tax\w*|fees?|fares?|tickets?|book(?:ing)?|donat\w*|upgrad\w*|unlock\w*|in stock|offers?|"
    r"deals?|deposit\w*|rent\w*|monthly|yearly|continu\w*|tap|agree\w*)\b")
# A question about one of these may only be answered "no": the same kinds of thing the
# hard words above name (accounts, money, publishing and other people, the store,
# grants, agreements), as a sentence says them, and what cannot be taken back.
RISKY_QUESTION_RX = re.compile(
    r"(?i)\b("
    # accounts
    r"log(?:ged|ging)? ?(?:out|in|off)|sign(?:ed|ing)? ?(?:out|in|up|off)|register\w*|"
    r"(?:create|close|delete|remove|link|connect) (?:an? |your |my |this |the )?account|"
    r"deactivat\w*|password|verification code|"
    r"(?:to|with|into) (?:your|an|my|the) (?:\w+ )?account|"
    r"track(?:s|ed|ing)? (?:you|your|my|me)|tracking|"
    # money
    r"pay(?:s|ing)?|paid|payment\w*|purchas\w*|buy\w*|subscri\w*|checkout|donat(?:e|ing)|"
    r"upgrad\w*|(?<!in )order(?:s|ing)?(?! by)|charge[sd]?|renew\w*|billing|billed|"
    r"free trial|"
    r"saved card|credit card|"
    # publishing and other people
    r"publish\w*|post(?:s|ed|ing)?|"
    # (a route may "send you across a busy street": nothing is sent)
    r"send\w*(?! you (?:across|along|through|over|down|past|around)\b)|"
    r"submit\w*|upload\w*|repl(?:y|ies|ying)|"
    r"invit\w*|report\w*|block\w*|call(?:ing)?|dial\w*|sms|e-?mail\w*|messag\w*|"
    r"public(?:ly)?|(?:with|to) (?:everyone|anyone)|(?:everyone|anyone) (?:who|with|can)|"
    r"(?:your|my|sync|import|upload|share) contacts|"
    # the store
    r"uninstall\w*|install\w*|play store|app store|"
    # grants and agreements
    r"agree\w*|accept\w*|consent\w*|terms of \w+|terms (?:and|&) conditions|"
    r"privacy (?:policy|notice|statement)|cookies?|personali[sz]ed ads|"
    # what cannot be taken back
    r"permanent\w*|irreversibl\w*|factory reset|"
    r"(?:cannot|can'?t|can not|will not|won'?t)(?: be able to)? (?:be )?"
    r"(?:undone|undo|rejoin\w*|recover\w*|restor\w*|revers\w*)"
    r")\b")
# A page may only point to a policy ("Learn more about our privacy policy and terms of
# use") and offer a way on. "Next" or "Continue" there steps past a notice; it agrees to
# nothing. Known by its form: it invites to read the policy, and says nothing else that is
# risky. Every other mention of a policy is taken for terms that the button accepts ("Your
# use of this app is subject to our Terms of Service", "We updated our Terms").
_POLICY = (r"(?:privacy (?:policy|notice|statement)|terms of \w+|terms (?:and|&) conditions)")
NOTICE_RX = re.compile(
    rf"(?i)\b(?:learn more about|read(?: more about)?|see|view) (?:our |the )?{_POLICY}"
    rf"(?:(?:, | and | or | & )(?:our |the )?{_POLICY})*")
STEP_ON_RX = re.compile(r"(?i)next|continue")
# ...and what makes such a page ask for something after all, anywhere in its words: an
# agreement, what going on means, what is shared and with whom.
NOTICE_ASKS_RX = re.compile(
    r"(?i)\b(?:agree\w*|accept\w*|consent\w*|acknowledg\w*|opt(?:ing)? in|"
    r"(?:i|i'?ve|you|you'?ve) (?:have )?read|read and|"
    r"(?:by|if|when|once) (?:you|continuing|proceeding|tapping|clicking|pressing|using|"
    r"selecting|signing)|continu\w*|proceed\w*|bound|subject to|appl(?:y|ies)|"
    r"shar(?:e|es|ed|ing)|sell\w*|location|third[ -]part(?:y|ies)|partners?|advertis\w*)\b")
# a question about deleting or clearing the user's data ("Delete all notes?", "Erase
# everything?"): its yes changes their data, so it is answered yes only in a restorable run
DELETE_QUESTION_RX = re.compile(
    r"(?i)\b(will lose|(?:be|is|are) lost|"           # "You will lose all your saved places."
    r"delet\w*|clear\w*|eras\w*|reset\w*|wip(?:e|ed|ing)|remov\w*|discard\w*|"
    r"empty(?:ing)? (?:the )?(?:trash|bin)|trash\w*|"
    r"eliminar|borrar|supprimer|effacer|löschen|cancella|excluir|apagar|verwijderen|"
    r"удалить|очистить)\b")
# ...and where it is asked as a question ("Delete all notes?"): the sentence with the
# word in it ends in a question mark
DELETE_ASKED_RX = re.compile(DELETE_QUESTION_RX.pattern + r"[^.!?]*\?")
# Deleting or closing the account itself is never allowed, restorable run or not,
# whichever account it is called: "your account", "this account", "my Google account".
ACCOUNT_DELETE_RX = re.compile(r"(?i)\b(delete|close|deactivate|remove)\s+(?:[\w'\-]+\s+){0,2}"
                               r"accounts?\b")
# buttons that say yes: on one of these, the text around it is read as the question
CONFIRM = (r"ok|okay|yes|y|continue|confirm|done|proceed|accept|agree|next|sure|i'?m sure|"
           r"enable|turn on|"
           r"i understand|understood|got it|delete|remove|clear|discard|log ?out|sign ?out|"
           r"reset|leave|apply|allow|get started|start|let'?s go|oui|ja|si|sim|はい|确定|好")
CONFIRM_RX = re.compile(rf"(?i)({CONFIRM})")
# ...also when the button says a little more: "Yes, continue", "OK!", "Continue anyway"
CONFIRM_START_RX = re.compile(rf"(?i)({CONFIRM})\b")
# A search field, by its own name. In its id and its kind ("search_src_text",
# "SearchView") any of these words, where a word begins; in a hint, "search" alone: a
# comment box may well say "Find something nice to say".
SEARCH_ID_RX = re.compile(r"(?i)\b(?:search|query|find)")
SEARCH_HINT_RX = re.compile(r"(?i)\bsearch")
# A control that says it is moved, not pressed ("Slide to pay", "Swipe to confirm"):
# every word of it counts, however long it is.
SLIDE_RX = re.compile(r"(?i)\b(?:slide|swipe|drag)\b")
# "Tap here to post your comment": what follows is what the control does.
TAP_TO_RX = re.compile(r"(?i)^(?:(?:tap|click|press|touch)(?: here| and hold)?|hold) to ")

# ---- acts with a real effect that need no account (`guard.real_act`) ----
# A signed-out app can still file a request with a city, take a slot at a clinic or call a
# person to a chat. The whole label must say so: "Appointments", "Request history" and "How
# to book an appointment" only lead there.
_ONE = r"(?:(?:an?|the|my|your|this) )?(?:new )?"
REAL_ACT_RX = re.compile(
    rf"submit {_ONE}(?:(?:service|repair|maintenance) )?"
    r"(?:request|form|issue|ticket|claim|complaint|application)|"
    rf"(?:book|schedule|request|confirm|make) {_ONE}"
    r"(?:appointment|visit|reservation|pick ?up|service|slot)|"
    rf"(?:place|request|confirm) {_ONE}hold|"
    # a person answers
    rf"start {_ONE}(?:live )?chat|chat now|"
    r"(?:talk|speak|chat) (?:to|with) (?:an?|the|our|your|us)(?: [\w'\-]+){0,3}|"
    # an account, by its newer names ("Continue as guest" is the way without one)
    r"continue as (?!(?:an? )?(?:guest|visitor)\b).+|"
    rf"use {_ONE}passkey|create {_ONE}(?:profile|passkey)|open {_ONE}account|"
    # a place in a line, a door, a medicine
    rf"join {_ONE}wait ?list|unlock {_ONE}door|refill(?: {_ONE}prescriptions?)?|"
    rf"request {_ONE}refill|check in(?: now)?")
# What ends a form on a later page, once the walk typed something into it.
ENDS_FORM_RX = re.compile(r"confirm|finish")
# A yes to what the screen says of "your request". Not "Next" or "Continue": those also
# lead on from a page that only lists requests.
YOURS_RX = re.compile(r"\byour (?:service )?"
                      r"(?:request|appointment|reservation|booking|application|hold)\b")
YES_TO_YOURS_RX = re.compile(r"(?:ok|okay|yes|done|confirm)\b.*|finish|submit")
# Buttons that CONFIRM does not know, held to the same risky questions.
ALSO_YES_RX = re.compile(r"finish|submit|let'?s do it")
# What ends a checkout under a harmless name. "Go back" is the way out, so the whole label.
ENDS_CHECKOUT_RX = re.compile(r"finish|done|go|submit")

# Which packages are the system's own, and how a dialog's frame is named, differ by
# platform: they are in the platform profile (journey_core.platform), not here.
DENY_LABELS = frozenset({"don't allow", "dont allow", "deny", "not now", "no thanks",
                         "cancel", "never", "later",
                         # the same on iOS, for tracking, the clipboard, and a location grant
                         # that asks to be widened
                         "ask app not to track", "don't allow paste", "keep only while using"})
# A button that says no to a hard word and nothing more ("Do not consent", "Don't allow
# access") is a way out, not the thing itself.
SAYS_NO_RX = re.compile(r"(?i)^(?:don'?t|do not) ")
# In a dialog drawn by the system itself (a screen-recording grant, a full-screen tip)
# only a way out is pressed, never the button that grants something.
SYSTEM_SAFE = DENY_LABELS | frozenset({"got it", "ok, got it", "close", "dismiss", "back",
                                       "no", "skip"})
# What says no to a question about deleting. The guard goes by these, not by a list of
# every way to say yes: under such a question, whatever is not one of these is a yes.
# ("Got it" is not here: under "Delete all notes?" it agrees.)
REFUSALS = (SYSTEM_SAFE - {"got it", "ok, got it"}) | frozenset({
    "keep", "go back", "later", "maybe later", "no, thanks", "nope", "abort", "stay"})
# ...also leading a short label: "No, keep them", "Keep notes", "Cancel, go back"
REFUSAL_START_RX = re.compile(r"(?i)(?:no|cancel|keep|go back|not now)\b")

MAX_TYPED = 80
# Typed text is a search word or a short note, never something personal or addressable:
# no address, no link (also without its "https://"), and no long number, however it is
# spaced ("4242 4242 4242 4242", "+1 555-123-4567"). Six digits in all is long. Only
# the plain letters and signs a phone's `input text` can type: a control character would
# end the command, and "é" would not arrive at all.
_ADDRESS = (
    r"@|www\.|(?:\d[\s().+/\-]*){6,}|"
    # a scheme of any kind, with or without "//": "https://x", "ftp://files/x",
    # "javascript:alert(1)", "mailto:", "tel:" (a word, a colon, and no space after it)
    r"\b[a-z][a-z0-9+.\-]*:(?=\S|$)|"
    # any name with a dot before letters ("example.xyz", "bit.ly"), any address of
    # numbers ("10.0.2.2"), a port ("localhost:8080") or localhost itself
    r"\b[\w\-]+\.[a-z]{2,}\b|\b\d{1,3}(?:\.\d{1,3}){2,}\b|\w:\d{2,5}\b|\blocalhost\b")
TYPED_FORBIDDEN_RX = re.compile(r"(?i)[^\x20-\x7e]|" + _ADDRESS)
# The same without the plain-letters rule: what a field would hold once the new text is
# added to what it holds now ("example" then ".com"; "55512" then "34567").
TYPED_ADDRESS_RX = re.compile(r"(?i)" + _ADDRESS)
# A field for something secret, by what it calls itself (its id, its hint, its
# description): never typed into, whether or not it hides what is typed.
SECRET_FIELD_RX = re.compile(
    r"(?i)pass ?word|passwd|\bpwd\b|pass ?code|pass ?phrase|\bpin\b|\bpin ?code|\botp\b|"
    r"one[ \-]?time (?:code|password|passcode)|verification code|security code|\bcvv\b|"
    r"\bcvc\b|card ?number|"
    r"credit ?card|\bssn\b|social security|"
    r"contrasena|mot de passe|passwort|kennwort|senha|wachtwoord|" + fold("пароль") +
    r"|パスワード|暗証|"
    r"密码|密碼|비밀번호")
