"""The phone: the interface a walk needs (`Device`) and the settings it can be made under.

The adapters live beside it, one folder a platform: `android/` (adb), `ios/` (none yet).
Only the composition root (journey_walker.cli, or your own code) picks one.

Depends on: journey_core.screen and journey_core.errors; the Android adapter also on
journey_core.platform (its profile says which classes scroll).
"""

from journey_core.screen import Element, Observation

from journey_walker.device.port import Device

__all__ = ["Device", "Element", "Observation"]
