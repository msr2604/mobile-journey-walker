"""Android's UiAutomator dump turned into a flat list of elements, and sorted into the
window in front and what lies over it.

Reading the dump itself (`parse`) is shared with the other tools and lives in
journey_core.platform.uiautomator; what real apps do that a naive reader gets wrong is
explained there. Here is what only a walk needs: which elements are the app's, and which
belong to another window drawn over it.
"""

from journey_core.platform.uiautomator import parse
from journey_core.screen import Element

__all__ = ["in_front", "over", "parse"]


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
