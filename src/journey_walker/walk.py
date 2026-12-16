"""One walk of an app's journey list, put together: the composition root.

Everything below it is handed its collaborators; this is the one place that picks real
ones: the platform's device adapter (Android or iOS), the model (Claude Code on your Claude
plan, or the Anthropic API with `backend="api"`), the guard for this app, and the
explorer. Bring your own phone or model (a test's FakePhone and FakeLLM, say) and nothing
real is touched.

    folder/book.json            the journey list, read and kept up to date as journeys end
    folder/events.jsonl         every change to the list, in order
    folder/runs/<run>/          run.json, steps.jsonl and shots/ for this walk

A walk:

1. reads the list and checks the journeys asked for are on it
2. takes the one emulator or simulator (never a person's own phone) and claims it for this
   walk
3. loads the app's emulator snapshot, when one is named, and checks the app is installed
   and in English (the guard reads English)
4. warns, and notes in run.json, when the phone has an account on it: walks are made
   signed out
5. walks, in light mode, each journey starting afresh: the app's data cleared, or the
   snapshot loaded again
6. gives the emulator back, whatever happened
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from journey_core.book import Book, BookStore, Status
from journey_core.catalog import App, Platform
from journey_core.errors import ConfigError, DeviceError, NotRestoredError
from journey_core.llm import LLM, make_llm
from journey_core.llm.backend import PLAN
from journey_core.platform import profile_for
from journey_core.record import Recorder, RunRecord
from journey_core.stopping import QuietWindow
from journey_core.workspace import AppSpace

from journey_walker.calls import ModelCalls
from journey_walker.device.android import AndroidDevice
from journey_walker.device.android.settings import applied, for_android, not_english
from journey_walker.device.conditions import LIGHT_MODE
from journey_walker.device.ios import IOSDevice
from journey_walker.device.port import Device
from journey_walker.explore import Explorer, Verifier
from journey_walker.explore import prompts as explore_prompts
from journey_walker.explore.agent import CLEAR, NO_SNAPSHOT, SNAPSHOT
from journey_walker.safety import Guard

log = logging.getLogger(__name__)

MODEL = "claude-opus-5-5"
MOVE_EFFORT = "medium"           # one call a move: many calls, each a small decision
CHECK_EFFORT = "high"            # the second look at "completed": one judgement a journey
IMAGE_SIDE = 1200                # the model's copy of a screenshot, longest side (pixels)
QUIET_SECONDS = 120.0            # looking around ends after this long with nothing new
MAX_MOVES = 30                   # moves a journey may take
MAX_FREE_MOVES = 40              # moves for looking around once the list is walked
SETTLE_SECONDS = 3.0             # how long a screen may take to stop changing
LIGHT = "light"                  # the theme every walk is made in

# What a walk says, once, when the phone has an account on it. It still walks: an
# emulator is often signed in to Google so that apps can be installed from the store.
SIGNED_IN = ("{serial} has {count} on it ({kinds}). Walks are meant for a signed-out "
             "phone: an app that signs itself in with the phone's account is walked "
             "signed in, and what the agent saves, follows or deletes there is real. The "
             "guard still refuses to pay, publish or send. To be safe, remove the account "
             "(Settings > Passwords & accounts) before you save the snapshot")


# What a walk from a snapshot says when the phone has an account, or its accounts could
# not be read: deleting and clearing are refused, as in a walk with no snapshot.
NOT_RESTORABLE = ("the phone may be signed in, so deleting and clearing are refused: a "
                  "snapshot puts the phone back, but not what an app synced to a server")


class Phone(Device, Protocol):
    """What a walk needs from a phone beyond `Device`: the app on it, its data, the
    snapshot, the settings a walk is made under. AndroidDevice keeps it; so does
    journey_core.testing.FakePhone."""

    def installed(self, package: str) -> bool: ...
    def app_version(self, package: str) -> str: ...
    def load_snapshot(self, name: str) -> None: ...
    def granted_permissions(self, package: str) -> tuple[str, ...]: ...
    def clear_app_data(self, package: str, grant: tuple[str, ...] = ()) -> None: ...
    def accounts(self) -> tuple[str, ...]: ...
    def get_setting(self, namespace: str, key: str) -> str: ...
    def put_setting(self, namespace: str, key: str, value: str) -> None: ...
    def night_mode(self) -> str: ...
    def set_night_mode(self, value: str) -> None: ...
    def phone_language(self) -> str: ...
    def app_language(self, package: str) -> str | None: ...
    def set_app_language(self, package: str, tags: str) -> None: ...
    def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class Walked:
    """How one journey stands after the walk."""

    id: str
    name: str
    status: str
    stopped_by: str = ""
    outcome: str = ""


@dataclass(frozen=True, slots=True)
class WalkResult:
    run_id: str
    run_dir: Path
    moves: int
    stopped: str
    journeys: tuple[Walked, ...]

    def to_dict(self) -> dict[str, object]:
        return {"run_id": self.run_id, "run_dir": str(self.run_dir), "moves": self.moves,
                "stopped": self.stopped,
                "journeys": [{"id": j.id, "name": j.name, "status": j.status,
                              "stopped_by": j.stopped_by, "outcome": j.outcome}
                             for j in self.journeys]}


def walk(folder: Path, app: App, *, journey_ids: Sequence[str] = (),
         platform: Platform = Platform.ANDROID, serial: str = "", snapshot: str = "",
         reset: str = CLEAR, only_listed: bool = False, model: str = MODEL,
         backend: str = PLAN,
         llm: LLM | None = None, verifier_llm: LLM | None = None,
         device: Phone | None = None,
         should_stop: Callable[[], bool] = lambda: False,
         max_moves: int = MAX_MOVES, max_free_moves: int = MAX_FREE_MOVES,
         quiet_seconds: float = QUIET_SECONDS, settle_seconds: float = SETTLE_SECONDS,
         run_id: str = "", calls: ModelCalls | None = None) -> WalkResult:
    """Walk the journeys listed in `folder`/book.json on the one emulator.

    `journey_ids`: walk only these (again, even when they were walked). `only_listed`:
    add nothing to the list (no look in Settings, no looking around). `snapshot`: the
    emulator snapshot to start from (default: the app's own, from its TOML). `reset`: how
    the app is put back between journeys, "clear" (its data) or "snapshot" (loaded again).
    `device`, `llm`, `verifier_llm`: bring your own; by default the one emulator and
    the model behind `backend`: "plan" (Claude Code, signed in with your Claude plan) or
    "api" (the Anthropic API, with a key). The backend is kept in run.json.
    `should_stop`: asked between moves; True ends the walk cleanly.
    `calls`: runs Claude Code's calls in a process group of their own, so a Ctrl-C does not
    end them; `calls.stop()` does (a second Ctrl-C). Not used on the "api" backend.
    `max_moves`: at least 1.

    Raises ConfigError before anything is pressed when the walk cannot start. On the
    "api" backend that includes a missing Anthropic library or key: it is found before
    the emulator is claimed."""
    if max_moves < 1:
        raise ConfigError(f"max_moves must be 1 or more, not {max_moves}")
    if reset not in (CLEAR, SNAPSHOT):
        raise ConfigError(f"reset is {CLEAR!r} or {SNAPSHOT!r}, not {reset!r}")
    package = app.package(platform)
    if not package:
        raise ConfigError(f"{app.id} has no {platform.value}_package in its TOML")
    space = AppSpace(folder)
    if not space.book.exists():
        raise ConfigError(f"{space.book} not found: write a journey list first "
                          "(see examples/book.json)")
    with BookStore(space) as store:
        book = store.open(app.id, platform.value)
        _check_list(book, app, platform, journey_ids)
        only = frozenset(journey_ids)
        # the model first: on the API backend a missing library or key is found here
        # (ConfigError), before the emulator is claimed or the app is touched
        calls = calls or ModelCalls()
        moves_llm = llm or make_llm(backend, model, MOVE_EFFORT,
                                    image_max_side=IMAGE_SIDE, runner=calls.run)
        check_llm = verifier_llm or llm or make_llm(backend, model, CHECK_EFFORT,
                                                    image_max_side=IMAGE_SIDE,
                                                    runner=calls.run)
        phone = device if device is not None else _claimed(serial, platform, package)
        try:
            snapshot = snapshot or app.snapshot
            if reset == SNAPSHOT and not snapshot:
                raise ConfigError("--reset snapshot needs a snapshot: give --snapshot NAME, "
                                  "or set snapshot in the app's TOML")
            if snapshot:
                log.info("loading emulator snapshot %s", snapshot)
                phone.load_snapshot(snapshot)
            if not phone.installed(package):
                raise ConfigError(f"{package} is not installed on {phone.serial}")
            problem = not_english(phone, package)
            if problem:
                raise ConfigError(problem)
            run_id = run_id or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            reader = getattr(getattr(phone, "reader", None), "name", "")
            record = RunRecord(run_id=run_id, app=app.id, platform=platform.value,
                               model=getattr(llm, "model", model), effort=MOVE_EFFORT,
                               prompt_version=explore_prompts.VERSION, device=phone.serial,
                               app_version=phone.app_version(package), snapshot=snapshot,
                               extra={"screen_reader": reader, "tool": "journey-walker",
                                      # which way the model was called (not said
                                      # of a model the caller brought)
                                      **({"backend": backend} if llm is None else {}),
                                      **({"only": sorted(only)} if only else {})})
            guard = _guard(phone, record, app, package, platform, snapshot)
            kind = SNAPSHOT if reset == SNAPSHOT else CLEAR
            granted = phone.granted_permissions(package) if kind == CLEAR else ()
            if not snapshot:
                record.extra["no_snapshot"] = NO_SNAPSHOT
            explorer = Explorer(
                llm=moves_llm, device=phone, verifier=Verifier(check_llm), guard=guard,
                book=book, recorder=Recorder(space.run(run_id)),
                quiet=QuietWindow(quiet_seconds), app=app, platform=platform,
                record=record, max_moves_per_journey=max_moves,
                max_free_moves=0 if only_listed else max_free_moves,
                fixed_list=only_listed, should_stop=should_stop,
                settle_seconds=settle_seconds, theme=LIGHT, only=only,
                fresh_phone=restorer(phone, snapshot, package, kind, guard, granted),
                reset_kind=kind, starts_clean=bool(snapshot))
            with applied(phone, LIGHT_MODE):         # every walk is a light walk
                done = explorer.run()
        finally:
            if device is None:           # a phone the caller passed in stays theirs to close
                phone.close()            # stops the screen helper, gives the emulator back
        journeys = tuple(Walked(j.id, j.name, j.status.value, j.stopped_by, j.outcome)
                         for j in book.journeys if not only or j.id in only)
    return WalkResult(run_id, space.run(run_id).root, done.moves, done.stopped, journeys)


def _check_list(book: Book, app: App, platform: Platform, journey_ids: Sequence[str]) -> None:
    """The list is this app's, on this platform, and has the journeys asked for, each of
    which can be walked (listed, not removed, not one that needs an account)."""
    if book.app_id != app.id or book.platform != platform.value:
        raise ConfigError(f"book.json is for {book.app_id} on {book.platform}, not "
                          f"{app.id} on {platform.value}")
    if not book.journeys:
        raise ConfigError("book.json lists no journeys")
    listed = {j.id: j for j in [*book.journeys, *book.removed]}
    unknown = sorted(set(journey_ids) - set(listed))
    if unknown:
        raise ConfigError(f"unknown journeys: {', '.join(unknown)}; book.json lists "
                          f"{', '.join(sorted(listed))}")
    for journey_id in journey_ids:
        journey = listed[journey_id]
        if journey.needs_account or journey.status is Status.REMOVED:
            why = "needs a signed-in account" if journey.needs_account else "was removed"
            raise ConfigError(f"{journey_id} is not walked: it {why}")


def _claimed(serial: str, platform: Platform = Platform.ANDROID,
             package: str = "") -> AndroidDevice | IOSDevice:
    """The one emulator or simulator (or the one named), claimed for this walk so no
    other walk drives it at the same time. Both adapters refuse a person's own phone as
    soon as it is found, before anything on it is touched."""
    phone: AndroidDevice | IOSDevice = (IOSDevice(package, serial=serial)
                                        if platform is Platform.IOS
                                        else AndroidDevice(serial=serial))
    try:
        phone.claim()
    except BaseException:
        phone.close()
        raise
    return phone


def _guard(phone: Phone, record: RunRecord, app: App, package: str, platform: Platform,
           snapshot: str) -> Guard:
    """The walk's guard. Deleting and clearing are allowed only from a snapshot on a phone
    known to have no account: a snapshot puts the phone back, not a server, and an app
    signed in with the phone's account may sync a delete."""
    signed_out = warn_if_signed_in(phone, record)
    if snapshot and not signed_out:
        record.extra["deletes"] = NOT_RESTORABLE
        log.warning("%s", NOT_RESTORABLE)
    return Guard(package, restorable=bool(snapshot) and signed_out,
                 platform=profile_for(platform.value), local_saves=app.account == "none")


def warn_if_signed_in(phone: Phone, record: RunRecord) -> bool:
    """Warn, once per walk, when the phone lists an account, and keep it with the run
    (`accounts` in run.json): how many and of which kinds, never their names. The walk is
    not refused; the guard refuses the buttons that sign in. True only when the phone was
    read and lists no account."""
    try:
        kinds = phone.accounts()
    except DeviceError as err:
        log.warning("could not ask %s for its accounts (%s): check that it is signed out",
                    phone.serial, str(err)[:80])
        record.extra["accounts"] = {"read": False}
        return False
    if not kinds:
        return True
    count = "an account" if len(kinds) == 1 else f"{len(kinds)} accounts"
    warning = SIGNED_IN.format(serial=phone.serial, count=count,
                               kinds=", ".join(sorted(set(kinds))))
    record.extra["accounts"] = {"read": True, "count": len(kinds),
                                "kinds": sorted(set(kinds)), "warning": warning}
    log.warning("%s", warning)
    return False


def restorer(phone: Phone, snapshot: str, package: str, kind: str, guard: Guard,
             granted: tuple[str, ...] = ()) -> Callable[[], None]:
    """How the app is put back before each journey, then light mode set again.

    - "clear": the app's own data cleared (only the app under test, and only once the
      guard said so), and the runtime permissions it held at the start granted again
    - "snapshot": the snapshot loaded again, and the app seen to be there

    Either way the app's language is checked again: a journey can switch it, and no later
    journey is walked in another language. Raises NotRestoredError; the walk then ends."""

    def put_back() -> None:
        if kind == SNAPSHOT:
            log.info("loading emulator snapshot %s again", snapshot)
            phone.load_snapshot(snapshot)
            if not phone.installed(package):
                raise NotRestoredError(f"{package} is not on {phone.serial} after the "
                                       f"snapshot {snapshot!r} was loaded again")
        else:
            verdict = guard.check_reset(package)
            if not verdict.ok:
                raise NotRestoredError(verdict.reason)
            log.info("clearing the data of %s", package)
            phone.clear_app_data(package, granted)
        if not_english(phone, package):
            log.info("setting %s back to the phone's language", package)
            phone.set_app_language(package, "")
            problem = not_english(phone, package)
            if problem:
                raise NotRestoredError(problem)
        phone.set_night_mode(for_android(LIGHT_MODE).night)
        guard.forget_typed()
    return put_back
