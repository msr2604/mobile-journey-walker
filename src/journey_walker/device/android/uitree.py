"""Android's UiAutomator dump turned into a flat list of elements, and sorted into the
window in front and what lies over it.

Reading the dump itself (`parse`) is shared with the other tools and lives in
journey_core.platform.uiautomator; what real apps do that a naive reader gets wrong is
explained there. Here is what only a walk needs: which elements are the app's, and which
belong to another window drawn over it.
"""

from journey_core.platform.uiautomator import mark_hidden, parse
from journey_core.screen import Element

__all__ = ["in_front", "mark_unheard", "over", "parse"]


def in_front(elements: list[Element], package: str) -> list[Element]:
    """Only the elements of the window in front, re-numbered from 0.

    A reader may return every window on screen (the keyboard, the status bar). Those are
    not the app: listing them would bury the app's own controls and invite taps on them.
    When nothing belongs to `package` (it is unknown, or the tree is of another window),
    the elements are returned as they are."""
    mine = [e for e in elements if e.package == package]
    if not package or not mine:
        return elements
    renumber = {element.index: index for index, element in enumerate(mine)}
    for element in mine:
        element.index = renumber[element.index]
        element.owner = renumber.get(element.owner, -1)
    return mine


def over(elements: list[Element], package: str) -> list[Element]:
    """What the windows of other packages show, when the reader returns them: a
    notification that slid in, the list of saved passwords, the keyboard's keys, the
    status bar's icons. Only what has a name or can be pressed, not a bare frame.

    These are not the app and are never listed. But a touch at such a place lands on
    them, not on the app's control underneath, so they are kept for the guard, which
    refuses it. Ask before `in_front` re-numbers. Empty when nothing belongs to `package`
    (then `in_front` returns every element, these among them)."""
    if not package or not any(e.package == package for e in elements):
        return []
    return [e for e in elements if e.package != package and e.area > 0
            and (e.label.strip() or e.clickable or e.long_clickable or e.checkable)]


def mark_unheard(elements: list[Element], heard_xml: str) -> int:
    """Mark what a screen reader never reaches (`Element.hidden`), from a compressed dump of
    the same screen taken a moment later; gives back how many. The elements stay listed: a
    tap can land on them, so the guard judges them as ever.

    The screen may have moved between the two dumps, and then everything that moved would
    seem hidden. So the second dump must show nothing new: where it has an element of the
    app at a place where the first had none of its kind, nothing is marked. One whose
    words alone changed (a clock, a countdown) is heard."""
    if not heard_xml or not elements:
        return 0
    app = elements[0].package
    heard = [e for e in parse(heard_xml) if e.package == app]
    places = {_place(e) for e in elements}
    if not heard or any(_place(e) not in places for e in heard):
        return 0
    mark_hidden(elements, heard_xml)
    there = {_place(e) for e in heard}
    for e in elements:
        e.hidden = e.hidden and _place(e) not in there
    return sum(e.hidden for e in elements)


def _place(e: Element) -> tuple[object, ...]:
    return e.cls, e.resource_id, e.bounds
