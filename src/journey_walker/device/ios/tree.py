"""The runner's element tree (XCUITest snapshots, in points) turned into `Element`s (in
pixels, as the screenshot is), the same flat list the Android reader gives.

What the tree does not say, a walk still needs, and is worked out here:
- what can be pressed: XCUITest has no "clickable"; buttons, cells, links, switches, tabs
  and text fields are taken as pressable
- what can take focus: XCUITest has no "focusable" either; Full Keyboard Access moves to
  whatever can be pressed, so what is pressable is focusable
- what is a row of a list: anything inside a table or a collection view
- what can be typed in: a text view is a field and a read-only text alike, and XCUITest
  does not say which (`_typed_in`)
- the text a control reads out as its own name: a text inside a button whose words the
  button already says is "owned" by it, so it is not listed twice
"""

import re
from typing import Any

from journey_core.screen import Element

# XCUIElement.ElementType, by its number (the runner sends the number)
TYPES = {
    1: "Other", 2: "Application", 3: "Group", 4: "Window", 5: "Sheet", 7: "Alert",
    8: "Dialog", 9: "Button", 10: "RadioButton", 12: "CheckBox", 14: "PopUpButton",
    16: "MenuButton", 17: "ToolbarButton", 18: "Popover", 19: "Keyboard", 20: "Key",
    21: "NavigationBar", 22: "TabBar", 23: "TabGroup", 24: "Toolbar", 25: "StatusBar",
    26: "Table", 27: "TableRow", 31: "Browser", 32: "CollectionView", 33: "Slider",
    34: "PageIndicator", 35: "ProgressIndicator", 36: "ActivityIndicator",
    37: "SegmentedControl", 38: "Picker", 39: "PickerWheel", 40: "Switch", 41: "Toggle",
    42: "Link", 43: "Image", 44: "Icon", 45: "SearchField", 46: "ScrollView", 47: "ScrollBar",
    48: "StaticText", 49: "TextField", 50: "SecureTextField", 51: "DatePicker",
    52: "TextView", 53: "Menu", 54: "MenuItem", 57: "Map", 58: "WebView", 75: "Cell",
    79: "Stepper", 80: "Tab",
}
PRESSABLE = {"Button", "RadioButton", "CheckBox", "PopUpButton", "MenuButton",
             "ToolbarButton", "Cell", "Link", "Switch", "Toggle", "Tab", "MenuItem",
             "Stepper", "Slider", "PickerWheel", "SearchField", "TextField",
             "SecureTextField", "TextView", "Icon"}
EDITABLE = {"SearchField", "TextField", "SecureTextField", "TextView"}
CHECKABLE = {"Switch", "Toggle", "CheckBox", "RadioButton"}
NAME_WORDS = 4               # a field's name ("Markdown editor") is no longer than this
SCROLLING = {"ScrollView", "Table", "CollectionView"}
LISTS = {"Table", "CollectionView"}
SKIP = {"Keyboard", "StatusBar"}             # never the app's own controls
DIALOGS = {"Alert", "Sheet", "Dialog"}       # listed also without a name: what lies in one
#                                              is a question of its own, not the page's
WEB = {"WebView"}                            # listed always, before what is in it: whoever
#                                              judges the app can leave a web page's own out
LAYOUT = {"Other", "Group", "Window", "Application"}
ON = {"1", "true", "on"}
SCROLL_BAR = re.compile(r"^(vertical|horizontal) scroll bar", re.IGNORECASE)


def kind_of(raw: dict[str, Any]) -> str:
    return TYPES.get(int(raw.get("type", 0)), f"Type{raw.get('type', 0)}")


def pixels(frame: list[float], scale: float) -> tuple[int, int, int, int]:
    x, y, w, h = (float(v) for v in ([*list(frame), 0, 0, 0, 0])[:4])
    return (round(x * scale), round(y * scale), round((x + w) * scale),
            round((y + h) * scale))


def parse(tree: dict[str, Any] | None, package: str, scale: float,
          keyboard: bool = False) -> list[Element]:
    """Every element worth listing, numbered from 0 in reading order. `keyboard`: the
    on-screen keyboard is up, so some field is being typed in."""
    out: list[Element] = []
    if tree:
        _walk(tree, package, scale, out, in_list=False, owners=[], keyboard=keyboard)
    return out


def shows_nothing(tree: dict[str, Any] | None) -> bool:
    """A list with nothing of the app's on the screen. XCUITest leaves out what lies behind a
    view marked modal, also behind one that is closed and past the edge (BART's side menu):
    then the page the user sees is missing. The keyboard's own window does not count."""
    if not tree or kind_of(tree) != "Application":
        return False                       # no list, or an alert's: another matter
    _, _, width, height = pixels(tree.get("frame") or [], 1)
    left = list(tree.get("children") or [])
    while left:
        raw = left.pop()
        kind = kind_of(raw)
        if kind in SKIP or (kind == "Window" and _holds_keyboard(raw)):
            continue
        x1, y1, x2, y2 = pixels(raw.get("frame") or [], 1)
        if max(x1, 0) < min(x2, width) and max(y1, 0) < min(y2, height) \
                and _worth(raw, kind, str(raw.get("label") or "").strip()):
            return False
        left.extend(raw.get("children") or [])
    return True


def _holds_keyboard(raw: dict[str, Any]) -> bool:
    return kind_of(raw) == "Keyboard" or any(_holds_keyboard(c)
                                             for c in raw.get("children") or [])


def _typed_in(raw: dict[str, Any], kind: str, label: str, value: str, keyboard: bool) -> bool:
    """Text can be typed into this. Every kind of field, and a text view (UITextView) that is
    empty or shows a placeholder. One that holds text may as well be a page to read, with a
    link in it ("Sign in to continue"): while the keyboard is down it is listed as a text
    that can be pressed, so a tap on it is judged by its words. If it is a field after all,
    that tap brings up the keyboard, and it is listed as one from then on."""
    if kind != "TextView":
        return kind in EDITABLE
    if not value and (raw.get("placeholder") or not label):
        return True
    return keyboard and (bool(value) or len(label.split()) <= NAME_WORDS)


def _walk(raw: dict[str, Any], package: str, scale: float, out: list[Element],
          in_list: bool, owners: list[Element], keyboard: bool) -> None:
    kind = kind_of(raw)
    if kind in SKIP:
        return
    label = str(raw.get("label") or "").strip()
    value = str(raw.get("value") or "").strip()
    element: Element | None = None
    if _worth(raw, kind, label):
        editable = _typed_in(raw, kind, label, value, keyboard)
        element = Element(
            index=len(out), cls=kind,
            text=(value or str(raw.get("placeholder") or "")) if kind in EDITABLE else "",
            desc=label, resource_id=str(raw.get("id") or ""), package=package,
            bounds=pixels(raw.get("frame") or [], scale),
            clickable=kind in PRESSABLE, scrollable=kind in SCROLLING,
            checkable=kind in CHECKABLE,
            checked=kind in CHECKABLE and value.lower() in ON,
            enabled=raw.get("enabled", True) is not False,
            focused=bool(raw.get("focus")), focusable=kind in PRESSABLE or editable,
            password=kind == "SecureTextField",
            selected=bool(raw.get("selected")), editable=editable,
            in_list=in_list and kind not in LISTS)
        owner = next((o for o in reversed(owners) if label and _says(o, label)), None)
        if owner is not None and not element.clickable:
            element.owner = owner.index
        if owner is not None and not owner.desc and not owner.text:
            owner.child_text.append(label)
        out.append(element)
    held = [*owners, element] if element is not None and element.clickable else owners
    for child in raw.get("children") or []:
        _walk(child, package, scale, out, in_list or kind in LISTS, held, keyboard)


def _worth(raw: dict[str, Any], kind: str, label: str) -> bool:
    """A bare layout frame is not listed: only what has a name, an id that is not a
    layout's, or can be pressed, scrolled or typed in."""
    if kind in PRESSABLE | SCROLLING | DIALOGS | WEB:
        return True
    if kind == "Application" or SCROLL_BAR.match(label):
        return False                       # the app itself; a scroll bar's position
    if kind in LAYOUT:
        return bool(label)
    return bool(label or raw.get("value") or (kind == "Image" and raw.get("id")))


def _says(owner: Element, label: str) -> bool:
    """The owner's name already holds these words (or it has no name of its own yet)."""
    own = owner.desc or owner.text
    return not own or label.lower() in own.lower()
