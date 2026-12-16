"""The listen, the same on every platform: swipe right, hear each stop, stop when done.

A screen reader's focus moves forward one swipe at a time; what it says at each stop is
taken from wherever that platform shows it (TalkBack's log, VoiceOver's Caption Panel).
This is the loop only: the adapters bring the fingers and the speech.

Names repeat on real screens ("Delete, Button" on every row), so hearing one again does not
mean the focus went round. It did when the stops it hears repeat the first `ROUND` of the
listen, in their order. Anything less ends as "no new stop", which says the screen may not
have been heard whole.

Takes in:   `Fingers` (a swipe right, made only while the screen reader is known to be on)
            and `Speech` (what was said since the last look)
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
STUCK_SWIPES = 3               # swipes in a row that moved nowhere before the listen stops
ROUND = 3                      # stops in a row, as the listen began, that show it went round
OLD_STOPS = 12                 # stops in a row that were all heard before: a list of rows
#                                that say the same, or a focus going round a part of it


@dataclass(frozen=True)
class Phrase:
    text: str
    hint: bool = False


class Speech(Protocol):
    def take(self) -> list[Phrase]:
        """Everything spoken since the last take, in the order it was spoken."""
        ...


class Fingers(Protocol):
    def swipe_right(self) -> None:
        """The reader's "next item". Raises, and swipes nothing, when the reader is not
        known to be on: the same swipe would then be an action in the app."""
        ...


def listen(fingers: Fingers, speech: Speech, *, reader: str, max_stops: int = MAX_STOPS,
           wait: float = WAIT_SECONDS, platform: str = "android",
           stop_of: "Callable[[list[Phrase]], Stop | None] | None" = None,
           sleep: Callable[[float], None] = time.sleep) -> Heard:
    """Swipe right until the focus has come round to where it began, stops finding anything
    new, or `max_stops` were heard. The reader must already be on, and its start-up speech
    already taken. A stop that says the same as an earlier one is a stop of its own; one
    that says the same as the one just before it cannot be told from a focus that did not
    move, and is not counted."""
    stops: list[Stop] = []
    stuck = old = 0                           # swipes that moved nowhere; stops heard before
    anything = False
    while stuck < STUCK_SWIPES and old < OLD_STOPS:
        if len(stops) - old >= max_stops:
            return Heard(reader, platform, tuple(stops[:max_stops]), STOP_LIMIT)
        fingers.swipe_right()
        said = _hear(speech, wait, sleep)
        anything = anything or bool(said)
        stop = (stop_of or _stop_of)(said)
        if stop is None or (stops and stop.text == stops[-1].text):
            stuck += 1
            continue
        stuck = 0
        old = old + 1 if any(stop.text == s.text for s in stops) else 0    # by text: a hint
        stops.append(stop)                                          # may come late, or not
        if _went_round(stops):
            return Heard(reader, platform, tuple(stops[:-ROUND]), CAME_BACK)
    if old >= OLD_STOPS:                      # may be a second time round: left out
        stops = stops[:-old]
    return Heard(reader, platform, tuple(stops[:max_stops]),
                 NO_NEW_STOP if anything else NOTHING_HEARD)


def _went_round(stops: list[Stop]) -> bool:
    """The last `ROUND` stops are the first ones again, and each of them says something
    else: rows with the same two buttons repeat too, without the focus going round."""
    first = [s.text for s in stops[:ROUND]]
    return (len(stops) >= 2 * ROUND and len(set(first)) == ROUND
            and [s.text for s in stops[-ROUND:]] == first)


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
