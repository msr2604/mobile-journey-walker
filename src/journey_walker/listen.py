"""`journey-walker listen`: hear the screen in front with the real TalkBack.

Takes in:   an emulator (the only one, or the one named), and how many stops at most
Gives back: `Heard`, and a few lines for a person
Depends on: journey_walker.device.android, journey_core.heard
"""

from journey_core.heard import CAME_BACK, NO_NEW_STOP, NOTHING_HEARD, STOP_LIMIT, Heard

from journey_walker.device.android import Adb, pick_serial
from journey_walker.device.android.talkback import MAX_STOPS, listen_on_emulator

LOG_LEVEL = ("TalkBack said nothing that could be read. Set its log level to Verbose: "
             "TalkBack settings > Advanced > Developer settings > Log output level.")
WHY = {CAME_BACK: "the focus came back to the first stop: this is the whole screen",
       NO_NEW_STOP: "two swipes found nothing new: the end of the screen, or the focus is "
                    "stuck",
       STOP_LIMIT: "stopped at the most stops; the screen may have more",
       NOTHING_HEARD: LOG_LEVEL}


def listen_here(serial: str = "", max_stops: int = MAX_STOPS) -> Heard:
    """Listen to the screen in front of the emulator, then put TalkBack back as it was."""
    adb = Adb(serial)
    adb.serial = serial or pick_serial(adb)
    return listen_on_emulator(adb, max_stops=max_stops)


def told(heard: Heard) -> str:
    """The listen, for a person: each stop as it was spoken, then why it ended."""
    lines = [f"{heard.reader}: {len(heard.stops)} stops"]
    lines += [f"{n:>3}  {stop.spoken()}" for n, stop in enumerate(heard.stops, 1)]
    lines.append(f"Ended: {WHY[heard.ended]}")
    return "\n".join(lines)
