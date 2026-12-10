"""One move of the explorer: look, decide, act, record.

The loop over journeys lives in `agent.py`; this is what happens inside it, once per move:

1. look at a screen that has come to rest (`settle`)
2. note which code screens are showing, for coverage (never shown to the model)
3. ask the model for one `Turn`: its verdict on the last action, what this screen is, how
   the journey stands, changes to the list, one action
4. apply the list changes to the book
5. hand the action to the `Executor` (which asks the guard), or end the walk
6. save the screenshot and log the step

It also remembers the little that the next move needs: whether the last action changed
anything (and so which presses on this screen did nothing, `no_effect`), how many moves in
a row missed, whether the guard just refused.

Two parts of a move live apart: keeping pictures of a new screen under other settings
(`capture.py`) and ending a walk, with the second look (`closing.py`). Presses that changed
nothing are remembered in `no_effect.py`.
"""

import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from journey_core.book import Book, Origin, Status, name_key
from journey_core.book.book import Clock
from journey_core.catalog import App, Platform
from journey_core.errors import DeviceError, LLMError, NotRestoredError, PlanLimitError
from journey_core.llm import LLM, Request, ask_with_retry
from journey_core.platform import PlatformProfile
from journey_core.record import Recorder, RunRecord, Step
from journey_core.screen import Observation, signature, structure
from journey_core.stopping import QuietWindow

from journey_walker.device.port import Device
from journey_walker.explore import prompts
from journey_walker.explore.alike import alike
from journey_walker.explore.capture import Capturer, LastMove
from journey_walker.explore.closing import Closer
from journey_walker.explore.executor import Executor, Outcome, target_of
from journey_walker.explore.no_effect import NoEffect
from journey_walker.explore.onboarding import BACK_TO_START, ONBOARDING, Recipe
from journey_walker.explore.replay import Recorded, Replayer
from journey_walker.explore.settle import settled_look
from journey_walker.explore.turn import TURN_SCHEMA, ActionType, JourneyState, Turn, Worked
from journey_walker.explore.verifier import Verifier
from journey_walker.explore.view import Probe, ScreenView, Sighted, Variant
from journey_walker.safety import Guard

log = logging.getLogger(__name__)

ACTOR = "explorer"
HISTORY = 8                      # recent moves the model is reminded of
MAX_ADDS_A_MOVE = 5              # journeys one move may add to the list
MAX_CHANGES_A_MOVE = 3           # journeys one move may change
MAX_REMOVES_A_MOVE = 2           # journeys one move may remove
MAX_REMOVES_A_RUN = 10           # journeys a whole run may remove
MAX_ADDS_A_RUN = 80              # journeys a whole run may add (real walks added about 40)
MAX_CHANGES_A_RUN = 40           # journeys a whole run may change
MISSES_BEFORE_NUDGE = 2          # moves in a row that did not work before the agent is told
SETTLE_SECONDS = 3.0             # the longest it waits for a screen to stop changing
VISITED_SHOWN = 30               # screen names listed while looking around


@dataclass(frozen=True, slots=True)
class Spent:
    """What one move's model calls took."""

    seconds: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0


# A replayed move comes as fast as the phone answers, and an app that has just opened a
# panel may show it before it is ready to be used (a tap two seconds after a contents
# list opened did nothing; the same tap at the model's pace worked). So a replayed move
# is not made sooner than this after the move before it.
REPLAY_PACE_S = 4.0


@dataclass(frozen=True, slots=True)
class Moved:
    """What one move came to."""

    state: JourneyState = JourneyState.WORKING
    added: int = 0               # journeys the model added to the list this move
    stopped_by: str = ""         # why it ended, when the model said (a getting-ready step)
    stop_note: str = ""


class Mover:
    def __init__(self, *, llm: LLM, device: Device, guard: Guard, book: Book,
                 recorder: Recorder, quiet: QuietWindow, app: App, platform: Platform,
                 record: RunRecord, clock: Clock, sleep: Callable[[float], None],
                 verifier: Verifier | None = None,
                 settle_seconds: float = SETTLE_SECONDS,
                 view: ScreenView | None = None,
                 probes: tuple[Probe, ...] = (), fixed_list: bool = False,
                 replayer: Replayer | None = None,
                 variants: tuple[Variant, ...] = ()) -> None:
        self._llm = llm
        self._device = device
        self._guard = guard
        self._book = book
        self._recorder = recorder
        self._quiet = quiet
        self._app = app
        self._platform = platform
        self._record = record
        self._clock = clock
        self._sleep = sleep
        self._closer = Closer(book=book, recorder=recorder, record=record, actor=ACTOR,
                              verifier=verifier, replayer=replayer)
        self._settle_seconds = settle_seconds
        self._view: ScreenView = view or Sighted()
        self._probes = probes
        self._fixed_list = fixed_list               # walk only what is listed: add nothing
        self._replayer = replayer                   # moves an earlier walk already made
        self._replaying = False                     # this move came from the replayer
        # the first-launch screens, as the model first got past them, and the moves that
        # put the app back as the walk began (`onboarding.py`)
        self._recipes = {key: Recipe(key, guard.platform) for key in (ONBOARDING,
                                                                       BACK_TO_START)}
        self._recipe: Recipe | None = None          # the one being followed now
        self._acted_at = 0.0                        # when the last move was made
        self._probed: dict[str, Any] = {}           # what the probes found on this screen
        # pictures of each new screen under other settings (dark mode, larger text...)
        self._capturer = Capturer(variants, guard.platform, self._look, self._observe,
                                  lambda: record.extra.setdefault("captures", {}))
        self._watched: set[str] = set()             # kinds of screen the probes have seen
        self._last_move: LastMove | None = None     # the move that led to this screen
        self._settled = True
        self._restless = False                      # the last look saw it alive (`settle`)
        self._no_effect = NoEffect()                # presses that changed nothing here
        # the screen the last move was made on, and whether it was alive
        self._last_seen: tuple[Observation | None, bool] = (None, False)
        self._visited: Counter[str] = Counter()     # the agent's names for screens seen
        self._structures: set[str] = set()          # kinds of screen seen (no model)
        self._executor = Executor(device, guard, sleep)
        self._seq = 0
        self._failures = 0
        self._relooks = 0                # times the last look had to be taken again
        self._reads: list[float] = []    # seconds each full read of the screen took, this run
        self._step_reads: list[float] = []   # ...since the last step was logged
        self._last_signature = ""
        self._last_png = b""
        self._last_acted = False
        self._reopened = True            # the next step follows an app (re)start
        self._fresh_start = False        # ...one from the walk's snapshot, nothing carried over
        self._added = self._changed = self._removed = 0   # list changes made by this run
        self._misses = 0                 # moves in a row the agent itself said did not work
        self._last_refused = False       # the guard refused the previous action
        self._went_out = False           # the last move ended up in another app

    @property
    def moves(self) -> int:
        """Moves made so far in this run."""
        return self._seq

    @property
    def reads(self) -> tuple[float, ...]:
        """Seconds each full read of the screen (elements + screenshot) took in this run."""
        return tuple(self._reads)

    @property
    def failures(self) -> int:
        """Model or phone failures in a row."""
        return self._failures

    def finish(self) -> None:
        """The run's end. A plan limit the last second look hit is raised here, so the
        run is recorded as paused, not as finished."""
        self._closer.finish()

    def start_walk(self, journey_id: str) -> None:
        """A walk of one journey begins: what the last walk, or the getting-ready moves
        before this one, left behind does not carry over (a refusal at its end, a run of
        misses, where its recipe stood). Called once the app is ready for the journey."""
        self._last_refused = self._went_out = False
        self._misses = 0
        self._no_effect.forget()
        self._closer.forget(journey_id)
        if self._replayer is not None:
            self._replayer.begin(journey_id)

    def begin_recipe(self, key: str = ONBOARDING) -> None:
        """The getting-ready moves that follow are kept as the recipe `key` (ONBOARDING:
        past the first-launch screens; BACK_TO_START: the app put back as the walk began),
        and follow the recipe of the last time, where the screens match it."""
        self._recipe = self._recipes[key]
        self._recipe.begin()

    def end_recipe(self, worked: bool = True) -> bool:
        """The moves of the recipe begun last are over; `worked`: they did what they were
        for. Returns whether the model made any of them."""
        recipe, self._recipe = self._recipe, None
        if recipe is None:
            return False
        recipe.settle(worked)
        return recipe.model

    @property
    def onboarding(self) -> dict[str, Any]:
        """For run.json: the onboarding recipe and how often it was followed (and the
        recipe that put the app back as the walk began, when there was one)."""
        back = self._recipes[BACK_TO_START].note()
        return {**self._recipes[ONBOARDING].note(),
                **({"back_to_start": back} if back["by_model"] else {})}

    def late_cost(self) -> float:
        """What the second look made while this step was being logged cost: the step
        takes it."""
        return self._closer.late_cost()

    def restart_app(self, notices: list[str], fresh: bool = False) -> None:
        """Reopen the app at its start (each walk begins from there). `fresh`: the phone
        was just put back to the walk's snapshot, so nothing an earlier journey changed is
        left; only then does the next step say `fresh_start`."""
        try:
            self._executor.restart_app()
        except DeviceError as err:
            self._failures += 1
            notices.append(f"the app could not be reopened: {err}")
        self.start_here(fresh)

    def start_here(self, fresh: bool = False) -> None:
        """What comes next starts from the app as it is now, as after reopening it."""
        self._last_acted = False
        self._reopened, self._fresh_start = True, fresh
        self._last_move = None
        self._no_effect.forget()

    @property
    def last_look(self) -> Observation | None:
        """The screen the last move was made on (None before any)."""
        return self._last_seen[0]

    def look_now(self) -> Observation | None:
        """The screen as it is now, once it has come to rest (None if it cannot be read)."""
        try:
            return self._look()
        except DeviceError:
            return None

    @property
    def last_screen(self) -> bytes:
        """The screenshot of the move just made (b"" before any)."""
        return self._last_png

    def screenshot(self) -> bytes:
        """The screen as it is now, once it has come to rest (b"" if it cannot be read)."""
        try:
            return self._look().png
        except DeviceError:
            return b""

    def move(self, focus_id: str, move: int, moves_max: int, history: list[str],
             notices: list[str], setup: bool = False, goal: str = "") -> Moved:
        """One move. `focus_id` is the journey being walked ("" when looking around
        or, with `setup`, when getting the app ready; `goal` then says what for, when it
        is not first-launch screens)."""
        self._closer.raise_if_failed()
        if self._closer.out_of_showing(focus_id):
            return Moved(JourneyState.COMPLETED)
        self._quiet.attempt_started()
        started = time.monotonic()
        recipe = self._recipe if setup else None     # moves kept as a recipe
        try:
            obs = self._observe(notices)
            kind = structure(obs.elements)
            new_screen = int(bool(obs.elements) and kind not in self._structures)
            obs, kind = self._look_closer(obs, kind, bool(focus_id) and not setup, notices)
            showing = self._showing()        # read with the screenshot, before any action
            looked = time.monotonic()
            fresh_start, self._fresh_start = self._fresh_start, False
            reopened, self._reopened = self._reopened, False
            turn, spent = self._choose(obs, focus_id, move, moves_max, history, notices,
                                       setup, goal)
        except (LLMError, DeviceError, ValueError) as err:
            if isinstance(err, PlanLimitError | NotRestoredError):
                raise                        # no more moves: the run ends
            self._failures += 1
            log.warning("turn failed (%d in a row): %s", self._failures, err)
            notices.append(f"the last turn failed ({str(err)[:120]}); try again")
            self._quiet.attempt_failed()     # no answer is not "nothing new"
            return Moved()
        self._failures = 0
        self._structures.add(kind)               # seen, now that a move on it happened
        notices.clear()
        self._look_back(turn, history, notices)
        added = self._apply_ops(turn, notices)
        focus = self._book.get(focus_id) if focus_id else None
        if focus is not None and focus.status in (Status.REMOVED, Status.OUT_OF_SCOPE):
            # the agent just removed the journey it was walking, or learned that it needs
            # an account: nothing left to walk
            self._quiet.attempt_finished(added, new_screen)
            return Moved(JourneyState.NOT_AVAILABLE, added)
        ending = turn.state is not JourneyState.WORKING and (focus is not None or setup)
        decided = time.monotonic()
        if ending:
            outcome = Outcome(False, turn.note or turn.state.value)
            action = "app is ready" if setup else f"journey {turn.state.value}"
        else:
            outcome, action = self._act(turn, obs, notices)
            if self._replaying and not outcome.done:
                self._missed(focus_id, recipe)       # the model decides the next move
        if recipe is not None:
            self._keep(recipe, turn, obs, outcome, ending)
        timing = (round(looked - started, 1), round(time.monotonic() - decided, 1),
                  round(time.monotonic() - started, 1))
        self._record_step(focus_id, turn, obs, action, outcome, showing,
                          (reopened, fresh_start), timing, spent, ending)
        notices += self._closer.told
        history.append(f"{turn.screen}: {action} -> {outcome.detail}")
        del history[:-HISTORY]
        self._quiet.attempt_finished(added, new_screen)
        counts = focus is not None or setup    # looking around has no state to end
        # `ended`: the check did not see the result, so the walk is not over yet
        if setup and ending:                 # why the app could not be got ready
            return Moved(turn.state, added, turn.stopped_by, turn.stop_note or turn.note)
        return Moved(self._closer.ended or (turn.state if counts else JourneyState.WORKING), added)

    def _act(self, turn: Turn, obs: Observation, notices: list[str]) -> tuple[Outcome, str]:
        """Hand the chosen action to the executor; what did not happen becomes a notice."""
        wait = REPLAY_PACE_S - (time.monotonic() - self._acted_at) if self._replaying else 0
        if wait > 0:
            self._sleep(wait)                    # see REPLAY_PACE_S
        pointed = (turn.action.type in (ActionType.TAP, ActionType.LONG_PRESS)
                   and not 0 <= turn.action.element < len(obs.elements))
        pressed = target_of(turn.action, obs)
        again = self._no_effect.refusal(turn.action.type, pressed, obs.size)
        read_on = (self._view.read_on(turn.action.text)
                   if turn.action.type is ActionType.WAIT and turn.action.text else "")
        if read_on:                              # more of the same screen: no phone action
            outcome = Outcome(True, read_on)
        elif pointed and not self._view.points:
            outcome = Outcome(False, "refused: in this walk only the listed items can be "
                                     "used, not a point on the screen")
        elif again:
            outcome = Outcome(False, again, pressed.label if pressed else "",
                              pressed.index if pressed else -1)
        else:
            outcome = self._executor.run(turn.action, obs)
        self._no_effect.pressed(turn.action.type, pressed if outcome.done else None)
        self._acted_at = time.monotonic()
        if not outcome.done:
            notices.append(outcome.detail)
        self._after_action(notices)
        said = turn.action.describe(outcome.label)
        self._last_move = (LastMove(structure(obs.elements), said, bool(outcome.label),
                                    obs.elements) if outcome.done else None)
        return outcome, said

    def _observe(self, notices: list[str], limit: float = 0.0) -> Observation:
        obs = self._look(limit)
        if self._guard.left_app(obs.foreground):
            notices.append(self._executor.return_to_app())
            self._went_out = True
            obs = self._look()
        if self._last_acted:
            unchanged = self._unchanged(obs)
            self._no_effect.saw(not unchanged)
            if unchanged:
                notices.append("your last action changed nothing on the screen; do something "
                               "else")
        return obs

    def _unchanged(self, obs: Observation) -> bool:
        """The screen is as the last move found it. The element list alone can miss a
        change (web content, a canvas), so on a screen that held still the screenshot must
        be identical too. A screen that is alive (a live map) never gives the same picture
        twice: there it is the same when it is `alike`, ticking and small moves apart."""
        if obs.png == self._last_png and signature(obs.elements) == self._last_signature:
            return True
        last, alive = self._last_seen
        return alive and last is not None and alike(last, obs)

    @property
    def profile(self) -> PlatformProfile:
        """The phone's platform, as the guard knows it: one profile for the whole walk."""
        return self._guard.platform

    def _look(self, limit: float = 0.0) -> Observation:
        """A look at a screen that has come to rest (see `settle`), waiting for that at
        most the walk's own setting, or `limit` seconds when that is longer. A walk that
        does not wait (0) does not wait here either."""
        wait = max(limit, self._settle_seconds) if self._settle_seconds > 0 else 0
        look = settled_look(self._device, self._sleep, wait)
        self._relooks, self._settled, self._restless = look.relooks, look.settled, look.restless
        self._reads += look.reads
        self._step_reads += look.reads
        return look.obs

    def _probe(self, obs: Observation, notices: list[str]) -> Observation:
        """Run the walk's probes on a kind of screen seen for the first time, then look
        again: a probe takes time, and the screen may have moved on."""
        found: dict[str, Any] = {}

        def look() -> Observation:               # all a probe gets: a glance, no input
            return self._device.observe(screenshot=False)

        for probe in self._probes:
            try:
                found.update(probe(look, obs) or {})
            except DeviceError as err:
                log.warning("a probe failed: %s", err)
        self._probed = found
        return self._observe(notices) if found else obs

    def _look_closer(self, obs: Observation, kind: str, in_journey: bool,
                     notices: list[str]) -> tuple[Observation, str]:
        """What each kind of screen gets the first time a journey reaches it, before the
        move is decided: the walk's probes, and a capture under each variant. Not while the
        app is being got ready, nor while looking around: those screens are in no journey.
        Returns the screen as it is afterwards, and its kind."""
        if not in_journey or not obs.elements:
            return obs, kind
        if self._probes and not self._probed and kind not in self._watched:
            self._watched.add(kind)
            obs = self._probe(obs, notices)
        if self._capturer.wanted(self.profile.frame_of(obs.elements)):
            obs = self._capturer.capture(obs, self._last_move, notices)
            kind = structure(obs.elements)
        return obs, kind

    def _choose(self, obs: Observation, focus_id: str, move: int, moves_max: int,
                history: list[str], notices: list[str], setup: bool,
                goal: str) -> tuple[Turn, Spent]:
        """This move: the recipe's, where one is followed and the screen matches it, else
        the model's."""
        recipe = self._recipe if setup else None
        turn = self._replay(focus_id, obs, setup, recipe)
        self._replaying = turn is not None
        if turn is not None:
            return turn, Spent()
        if recipe is not None:
            recipe.decided()
        return self._decide(obs, focus_id, move, moves_max, history, notices, setup, goal)

    def _missed(self, focus_id: str, recipe: Recipe | None) -> None:
        """A replayed move did not reach the phone (see Replayer.missed)."""
        if recipe is not None:
            recipe.missed()
        elif self._replayer is not None:
            self._replayer.missed(focus_id)

    def _replay(self, focus_id: str, obs: Observation, setup: bool,
                recipe: Recipe | None) -> Turn | None:
        """The next move of an earlier walk of this journey (or of a getting-ready
        recipe), when the screen matches it (see journey_walker.explore.replay). None: the model
        decides."""
        if not obs.elements:
            return None
        if recipe is not None:
            return recipe.next(obs)
        if self._replayer is None or not focus_id or setup:
            return None
        return self._replayer.next(focus_id, obs)

    @staticmethod
    def _keep(recipe: Recipe, turn: Turn, obs: Observation, outcome: Outcome,
              ending: bool) -> None:
        """Keep a getting-ready move for its recipe; at their end, the recipe may be made
        of them (`onboarding.py`)."""
        if ending:
            recipe.end(obs, turn.screen, turn.state, turn.note)
        elif outcome.done:
            act = turn.action
            recipe.made(Recorded(screen=obs, name=turn.screen, kind=act.type.value,
                                           target=outcome.target, text=act.text,
                                           submit=act.submit, direction=act.direction))

    def _decide(self, obs: Observation, focus_id: str, move: int, moves_max: int,
                history: list[str], notices: list[str],
                setup: bool, goal: str = "") -> tuple[Turn, Spent]:
        focus = self._book.get(focus_id) if focus_id else None
        visited = [name for name, _ in self._visited.most_common(VISITED_SHOWN)]
        described, pictures = self._view.describe(obs)
        stable, prompt = prompts.turn_parts(self._app, self._platform, obs,
                                            self._book.journeys, focus, move, moves_max,
                                            history, notices, self._book.removed,
                                            setup=setup, visited=visited, screen=described,
                                            goal=goal)
        system = prompts.system(self.profile) + (
            f"\n{self._view.rules}" if self._view.rules else "")
        reply = ask_with_retry(self._llm, Request(
            system=system, prefix=stable, prompt=prompt, schema=TURN_SCHEMA,
            images=pictures))
        return Turn.parse(reply.data), Spent(reply.seconds, reply.tokens_in,
                                             reply.tokens_out, reply.cost_usd)

    def _apply_ops(self, turn: Turn, notices: list[str]) -> int:
        """Apply the list changes one move asked for, within caps: what a screen says goes
        through the model into these, so a screen written to flood or empty the list can
        add, change or remove only a few journeys a move, and remove only a few in a whole
        run. Returns how many journeys were added.

        An "add" is counted by what it will do: one that names a journey already listed
        changes that journey, so it uses the cap on changes, not the one on adds (the id it
        carries is not looked at: the list goes by the name). Removing has a cap of its
        own, so a move that also changes things can still remove the journey it is on.
        What is over a cap is left out, logged, and told to the agent, which may ask again
        in a later move."""
        listed = {name_key(j.name) for j in self._book.journeys}
        added = changed = removed = 0
        left_out: list[str] = []
        for op in turn.ops:
            if self._fixed_list and op.op == "add":
                continue                 # this walk is of the journeys it was given, no more
            creates = op.op == "add" and name_key(op.name) not in listed
            if creates:
                over = added >= MAX_ADDS_A_MOVE or self._added >= MAX_ADDS_A_RUN
            elif op.op == "remove":
                over = removed >= MAX_REMOVES_A_MOVE or self._removed >= MAX_REMOVES_A_RUN
            else:
                over = changed >= MAX_CHANGES_A_MOVE or self._changed >= MAX_CHANGES_A_RUN
            if over:
                what = f"{op.op} {(op.name or op.id)[:60]!r}"
                log.warning("too many changes to the journey list: %s is left out", what)
                left_out.append(what)
                continue
            event = self._book.apply(op, ACTOR, Origin.EXPLORER)
            if event is None:
                continue
            if creates:
                added += 1
                self._added += 1
                listed.add(name_key(op.name))
            elif op.op == "remove":
                removed += 1
                self._removed += 1
            else:
                changed += 1
                self._changed += 1
        if left_out:
            named = ", ".join(left_out[:4]) + ("..." if len(left_out) > 4 else "")
            notices.append(f"{len(left_out)} of your changes to the journey list were left "
                           f"out, because a move and a run may make only so many ({named}); "
                           "ask again in a later move if they still matter")
        return added

    def _look_back(self, turn: Turn, history: list[str], notices: list[str]) -> None:
        """The model's own verdict on its previous action becomes what it remembers, and
        two misses in a row earn it a nudge to change course."""
        if turn.worked is Worked.FIRST or not history:
            self._misses = 0
            return
        history[-1] += f" | result: {turn.worked.value}" + (
            f" ({turn.result_note})" if turn.result_note else "")
        self._misses = self._misses + 1 if turn.worked is Worked.NO else 0
        if self._misses >= MISSES_BEFORE_NUDGE:
            notices.append(f"{self._misses} actions in a row did not do what you intended. "
                           "Stop repeating the approach: take a different route, or end "
                           "the journey with the state that fits.")

    def _after_action(self, notices: list[str]) -> None:
        self._went_out = False
        try:
            if self._guard.left_app(self._device.foreground()):
                notices.append(self._executor.return_to_app())
                self._went_out = True
        except DeviceError as err:
            notices.append(f"the phone did not respond: {err}")

    def _record_step(self, focus_id: str, turn: Turn, obs: Observation, action: str,
                     outcome: Outcome, showing: tuple[str, ...], start: tuple[bool, bool],
                     timing: tuple[float, float, float], spent: Spent,
                     ending: bool) -> None:
        """Save the screenshot, attach it to the journey, log the step, and remember what
        the next turn needs to know about this one."""
        self._closer.step(focus_id, ending)
        self._seq += 1
        shot_file, thumb = self._recorder.save_shot(self._seq, obs.png)
        tree_file = self._recorder.save_tree(self._seq, obs)
        probed, self._probed = self._probed, {}
        probe_file = self._recorder.save_probe(self._seq, probed) if probed else ""
        frame, shown = self._capturer.take()
        variants = {name: self._recorder.save_variant(self._seq, name, seen, same, frame)
                    for name, (seen, same) in shown.items()}
        if focus_id:
            self._book.add_shot(focus_id, shot_file, turn.screen, action, turn.note, ACTOR,
                                thumb)
            if ending:
                self._closer.end_walk(focus_id, turn, refused=self._last_refused,
                                      went_out=self._went_out,
                                      stuck=self._misses >= MISSES_BEFORE_NUDGE)
        if turn.screen.strip():
            self._visited[turn.screen.strip()] += 1
        fingerprint = signature(obs.elements)
        self._recorder.log_step(Step(
            seq=self._seq, at=self._stamp(), journey_id=focus_id, screen=turn.screen,
            showing=showing, thinking=turn.thinking, action=action,
            outcome=outcome.detail, done=outcome.done, shot=shot_file, signature=fingerprint,
            thumb=thumb, prev_worked=turn.worked.value, prev_note=turn.result_note,
            reopened=start[0], fresh_start=start[1], look_s=timing[0], act_s=timing[1],
            total_s=timing[2],
            relooks=self._relooks, settled=self._settled, reads=tuple(self._step_reads),
            probe=probe_file, tree=tree_file,
            kind="" if ending else turn.action.type.value, target=outcome.target,
            text="" if ending else turn.action.text,
            submit=not ending and turn.action.submit,
            direction="" if ending else turn.action.direction,
            replayed=self._replaying,
            seconds=spent.seconds, tokens_in=spent.tokens_in, tokens_out=spent.tokens_out,
            cost_usd=round(spent.cost_usd + self.late_cost(), 4), variants=variants,
            screen_kind=self.profile.frame_of(obs.elements)))
        self._step_reads = []
        self._last_signature = fingerprint
        self._last_png = obs.png
        self._last_seen = (obs, self._restless)
        self._last_refused = "refused by the guard" in outcome.detail
        self._last_acted = outcome.done and turn.action.type not in (
            ActionType.WAIT, ActionType.RESTART)
        if outcome.done and turn.action.type is ActionType.RESTART:
            self._reopened = True            # reopened, not put back: not a fresh start

    def end_showing(self, journey_id: str) -> bool:
        """The walk of `journey_id` is over before its moves to show the result were used
        up (it ran out of moves): it ends unverified, with the check's reason. True when
        it was in that window."""
        return self._closer.end_showing(journey_id)

    def _showing(self) -> tuple[str, ...]:
        """The code screens in front, for coverage. Never given to the model."""
        package = self._guard.app_package
        try:
            return self._device.showing(package)
        except DeviceError:
            return ()

    def _stamp(self) -> str:
        return self._clock().strftime("%Y-%m-%dT%H:%M:%SZ")

