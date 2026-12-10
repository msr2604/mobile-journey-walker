"""The second look, made at once, while the phone still shows the journey's last screen.

When the agent says a journey is completed, the verifier looks at the walk's last
screenshots (journey_walker.explore.verifier). The walk waits for it: when the check says the
result is not shown, the agent is still on that screen and may make a few more moves to
show it (journey_walker.explore.closing). The check's cost is added to the next step that is
logged.

A plan limit hit by a check stops the run like one hit by a move: it is raised at the next
move.
"""

import logging
from threading import Lock

from journey_core.book import NO_SECOND_LOOK, Journey
from journey_core.errors import LLMError, PlanLimitError

from journey_walker.explore.verifier import Verifier

log = logging.getLogger(__name__)

Shots = list[tuple[str, bytes]]


class SecondLooks:
    def __init__(self, verifier: Verifier) -> None:
        self._verifier = verifier
        self._lock = Lock()
        self._cost = 0.0
        self._error: PlanLimitError | None = None

    @property
    def max_shots(self) -> int:
        return self._verifier.max_shots

    def look(self, journey: Journey, shots: Shots) -> tuple[bool | None, str]:
        """The second look, now: (True, why) confirmed, (False, why) not shown, or
        (None, why) when it could not look at all (the plan's limit, an error)."""
        try:
            verdict = self._verifier.check(journey, shots)
        except PlanLimitError as err:
            with self._lock:
                self._error = err
            return None, f"{NO_SECOND_LOOK}plan limit"
        except (LLMError, OSError) as err:
            log.warning("second look at %s failed: %s", journey.id, err)
            return None, f"{NO_SECOND_LOOK}{str(err)[:120]}"
        with self._lock:
            self._cost += verdict.cost_usd
        return verdict.confirmed, verdict.reason

    def take_cost(self) -> float:
        """What the checks finished since the last call cost (and forget it)."""
        with self._lock:
            cost, self._cost = self._cost, 0.0
        return cost

    def raise_if_failed(self) -> None:
        """A plan limit hit by a check stops the run at the next move."""
        with self._lock:
            error, self._error = self._error, None
        if error is not None:
            raise error
