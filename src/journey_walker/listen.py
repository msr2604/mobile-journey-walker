"""`journey-walker listen`: hear the screen in front with the real screen reader.

On Android, an emulator's TalkBack (turned on, then put back). On iOS, a real iPhone's
VoiceOver, read from its Caption Panel; the person turns both on first
(journey_walker.device.ios.caption). Xcode 27 can also run VoiceOver on a simulator
(XCUIVoiceOverService); this tool does not use it yet.

Takes in:   an emulator (the only one, or the one named), or an iPhone named; how many
            stops at most
Gives back: `Heard`, and a few lines for a person
Depends on: journey_walker.device.android, journey_walker.device.ios, journey_core.heard
"""

from journey_core.errors import ConfigError
from journey_core.heard import CAME_BACK, NO_NEW_STOP, NOTHING_HEARD, STOP_LIMIT, Heard

from journey_walker.device.android import Adb, pick_serial
from journey_walker.device.android.talkback import listen_on_emulator
from journey_walker.device.ios import IOSDevice
from journey_walker.device.ios.caption import listen_on_iphone
from journey_walker.device.listening import MAX_STOPS

LOG_LEVEL = ("TalkBack said nothing that could be read. Set its log level to Verbose: "
             "TalkBack settings > Advanced > Developer settings > Log output level.")
NO_CAPTION = ("VoiceOver showed nothing new in its Caption Panel: check that VoiceOver "
              "and the Caption Panel are on.")
WHY = {CAME_BACK: "the focus came back round: every stop it could reach was heard",
       NO_NEW_STOP: "nothing new was heard any more: the end of the screen, a focus that is "
                    "stuck, or rows that all say the same. It may not be the whole screen",
       STOP_LIMIT: "stopped at the most stops; the screen may have more",
       NOTHING_HEARD: LOG_LEVEL}
SPRINGBOARD = "com.apple.springboard"


def listen_here(serial: str = "", max_stops: int = MAX_STOPS, platform: str = "android"
                ) -> Heard:
    """Listen to the screen in front of the emulator (or the iPhone named)."""
    if platform == "ios":
        return _listen_on_iphone(serial, max_stops)
    adb = Adb(serial)
    adb.serial = serial or pick_serial(adb)
    return listen_on_emulator(adb, max_stops=max_stops)


def _listen_on_iphone(serial: str, max_stops: int) -> Heard:
    if not serial:
        raise ConfigError("name the iPhone to listen on with --serial (its name or UDID): "
                          "this tool does not listen on a simulator yet")
    phone = IOSDevice(SPRINGBOARD, serial=serial, to_listen=True)
    if phone.iphone is None:
        raise ConfigError(f"{serial} is a simulator, and this tool does not listen on one "
                          "yet: name a real iPhone")
    try:
        phone.claim()
        version = f" (iOS {phone.iphone.ios})" if phone.iphone.ios else ""
        return listen_on_iphone(phone, reader=f"VoiceOver{version}", max_stops=max_stops)
    finally:
        phone.close()


def told(heard: Heard) -> str:
    """The listen, for a person: each stop as it was spoken, then why it ended."""
    lines = [f"{heard.reader}: {len(heard.stops)} stops"]
    lines += [f"{n:>3}  {stop.spoken()}" for n, stop in enumerate(heard.stops, 1)]
    why = NO_CAPTION if heard.platform == "ios" and heard.ended == NOTHING_HEARD \
        else WHY[heard.ended]
    lines.append(f"Ended: {why}")
    return "\n".join(lines)
