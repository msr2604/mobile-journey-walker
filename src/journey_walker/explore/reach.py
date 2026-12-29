"""Where on the screen an element can be touched, if anywhere.

Android lists what is drawn, cut to the screen. iOS also lists what lies past its edges: the
rows further down a list, a page of a carousel. A touch aimed there lands on the edge of the
glass, and iOS takes it for a gesture of its own (it opened the app switcher). So only the
part that is on the screen is touched, and the model is told what has none.
"""

from journey_core.screen import Element, Observation


def shown(e: Element, obs: Observation) -> tuple[int, int, int, int] | None:
    """The part of the element that is on the screen; None when it lies past an edge."""
    width, height = obs.size
    left, top, right, bottom = e.bounds
    left, top = max(left, 0), max(top, 0)
    right, bottom = min(right, width), min(bottom, height)
    return (left, top, right, bottom) if left < right and top < bottom else None


def touch_point(e: Element, obs: Observation) -> tuple[int, int]:
    """Its middle, or, where that is past the edge, the middle of the part that shows."""
    x, y = e.center
    part = shown(e, obs)
    if part is None or (0 <= x < obs.size[0] and 0 <= y < obs.size[1]):
        return x, y
    left, top, right, bottom = part
    return (left + right) // 2, (top + bottom) // 2


def past_the_edge(e: Element, obs: Observation) -> str:
    """Which way an element off the screen lies ("" for one that shows, or has no size)."""
    if e.area <= 0 or min(obs.size) <= 0 or shown(e, obs) is not None:
        return ""
    left, top, _, bottom = e.bounds
    if top >= obs.size[1]:
        return "below the screen"
    if bottom <= 0:
        return "above the screen"
    return "past the right of the screen" if left >= obs.size[0] else "past the left of the screen"
