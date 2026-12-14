"""The listen, the same on every platform: swipe right, hear each stop, stop when done.

A screen reader's focus moves forward one swipe at a time; what it says at each stop is
taken from wherever that platform shows it (TalkBack's log, VoiceOver's Caption Panel).
This is the loop only: the adapters bring the fingers and the speech.

Takes in:   `Fingers` (a swipe right) and `Speech` (what was said since the last look)
Gives back: `Heard`
Depends on: journey_core.heard
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from journey_core.heard import CAME_BACK, NO_NEW_STOP, NOTHING_HEARD, STOP_LIMIT, Heard, Stop

WAIT_SECONDS = 5.0             # the longest the reader gets to speak after a swipe (TalkBack
#                                took 2.3 s on an emulator with a map on screen)
TICK_SECONDS = 0.25            # how often the speech is looked at meanwhile
MAX_STOPS = 60
STUCK_SWIPES = 3               # swipes in a row with nothing new before the listen stops


@dataclass(frozen=True)
class Phrase:
    text: str
    hint: bool = False


class Speech(Protocol):
    def take(self) -> list[Phrase]:
        """Everything spoken since the last take, in the order it was spoken."""
        ...


class Fingers(Protocol):
    def swipe_right(self) -> None: ...


def listen(fingers: Fingers, speech: Speech, *, reader: str, max_stops: int = MAX_STOPS,
           wait: float = WAIT_SECONDS, platform: str = "android",
           stop_of: "Callable[[list[Phrase]], Stop | None] | None" = None,
           sleep: Callable[[float], None] = time.sleep) -> Heard:
    """Swipe right until the focus comes back to the first stop, stops finding anything
    new, or `max_stops` were heard. The reader must already be on, and its start-up speech
    already taken."""
    stops: list[Stop] = []
    seen: set[str] = set()                    # by text: a hint may come late, or not
    stuck = 0
    anything = False
    for _ in range(max_stops + STUCK_SWIPES):
        fingers.swipe_right()
        said = _hear(speech, wait, sleep)
        anything = anything or bool(said)
        stop = (stop_of or _stop_of)(said)
        if stop is None or stop.text in seen:
            # an earlier stop again: the focus went round (a scrolled list can bring it
            # back part way down, not to the first). The last stop again: it is stuck.
            if stop is not None and stop.text != stops[-1].text:
                return Heard(reader, platform, tuple(stops), CAME_BACK)
            stuck += 1
            if stuck >= STUCK_SWIPES:
                break
            continue
        stuck = 0
        stops.append(stop)
        seen.add(stop.text)
        if len(stops) >= max_stops:
            return Heard(reader, platform, tuple(stops), STOP_LIMIT)
    return Heard(reader, platform, tuple(stops), NO_NEW_STOP if anything else NOTHING_HEARD)


def _hear(speech: Speech, wait: float, sleep: Callable[[float], None]) -> list[Phrase]:
    """What one swipe made the reader say: wait until it speaks, then until it is quiet for
    a tick, and never longer than `wait`."""
    said: list[Phrase] = []
    waited = 0.0
    while waited < wait:
        sleep(TICK_SECONDS)
        waited += TICK_SECONDS
        more = speech.take()
        if more:
            said += more
        elif said:
            break
    return said


def quiet(speech: Speech, sleep: Callable[[float], None], *, quiet: float = 1.5,
           most: float = 10.0) -> None:
    """Throw away what the reader says until it has been quiet for `quiet` seconds."""
    still = waited = 0.0
    while still < quiet and waited < most:
        sleep(TICK_SECONDS)
        waited += TICK_SECONDS
        still = 0.0 if speech.take() else still + TICK_SECONDS


def _stop_of(said: list[Phrase]) -> Stop | None:
    """One stop from what one swipe made the reader say: its texts joined, then its hint."""
    texts = [p.text for p in said if not p.hint]
    hints = [p.text for p in said if p.hint]
    if not texts:
        return None
    return Stop(". ".join(texts), hints[-1] if hints else "")
