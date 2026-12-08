"""The Android adapter: an emulator driven through adb, behind journey_walker.device.Device.

Depends on: journey_walker.device (the port and the conditions), journey_core.screen,
journey_core.errors and journey_core.platform.
"""

from journey_walker.device.android.adb import Adb, find_adb, pick_serial
from journey_walker.device.android.device import AndroidDevice

__all__ = ["Adb", "AndroidDevice", "find_adb", "pick_serial"]
