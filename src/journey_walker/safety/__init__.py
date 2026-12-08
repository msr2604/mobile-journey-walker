"""Safety: the guard every action passes through, and the rules it goes by.

Depends on: journey_core.screen and journey_core.platform only. The part most likely to
be used on its own.
"""

from journey_walker.safety.guard import Guard, Verdict

__all__ = ["Guard", "Verdict"]
