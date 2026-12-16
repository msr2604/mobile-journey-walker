"""The `journey-walker` command.

    journey-walker FOLDER --app APP.toml [--journey ID ...] [--serial emulator-5554] [--json]
    journey-walker doctor [--serial emulator-5554]
    journey-walker guard-check "Buy now" [--package org.wikipedia]
    journey-walker listen [--serial emulator-5554] [--platform ios] [--max-stops 60] [--json]
                          [--out FILE]

FOLDER holds book.json (the journey list); the walk writes FOLDER/runs/<run>/ and keeps
book.json up to date. Ctrl-C ends the walk cleanly after the current move; a second
Ctrl-C, a closed terminal or a plain `kill` quits at once. Each time the phone's settings
are put back.
"""

import argparse
import json
import logging
import signal
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from types import FrameType
from typing import Any, TextIO

from journey_core.book import read_book
from journey_core.catalog import App, Platform, read_catalog
from journey_core.errors import ConfigError, JourneyError
from journey_core.llm import BACKENDS, LLM, backend_from
from journey_core.platform import profile_for
from journey_core.screen import Element, Observation
from journey_core.workspace import AppSpace

from journey_walker import __version__
from journey_walker.calls import ModelCalls
from journey_walker.doctor import run_checks
from journey_walker.explore.agent import CLEAR, SNAPSHOT
from journey_walker.listen import listen_here, told
from journey_walker.safety import Guard
from journey_walker.walk import MAX_MOVES, MODEL, Phone, WalkResult, walk

COMMANDS = ("doctor", "guard-check", "listen")
MARKS = {"completed": "ok ", "unverified": "?  ", "partial": "~  ", "blocked": "x  ",
         "not_found": "-  ", "proposed": "   ", "walking": "...", "out_of_scope": "-  "}


def main(argv: Sequence[str] | None = None, *, device: Phone | None = None,
         llm: LLM | None = None, out: TextIO | None = None) -> int:
    """Run the command in `argv` (default: the command line). `device` and `llm` replace
    the emulator and the model, for tests and for your own code. Returns the exit code."""
    args = list(sys.argv[1:] if argv is None else argv)
    out = out or sys.stdout
    try:
        if args and args[0] == "doctor":
            return _doctor(_doctor_parser().parse_args(args[1:]), out)
        if args and args[0] == "guard-check":
            return _guard_check(_guard_parser().parse_args(args[1:]), out)
        if args and args[0] == "listen":
            with kill_quits():
                return _listen(_listen_parser().parse_args(args[1:]), out)
        return _walk(_walk_parser().parse_args(args), out, device, llm)
    except JourneyError as err:
        print(f"journey-walker: {err}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:                # a second Ctrl-C, a kill: no traceback
        print("journey-walker: stopped at once", file=sys.stderr)
        return 130


# ---- walk -------------------------------------------------------------------------
def _walk_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="journey-walker",
        description="Walk an app's user journeys on an Android emulator, with a model, "
                    "behind a safety guard. Other commands: `doctor`, `guard-check`, `listen`.",
        epilog="Ctrl-C ends the walk cleanly after the current move.")
    p.add_argument("folder", type=Path, help="the app's folder, holding book.json")
    p.add_argument("--app", type=Path, required=True, metavar="APP.toml",
                   help="the app, in the [[app]] TOML format (see examples/app.toml)")
    p.add_argument("--journey", action="append", default=[], metavar="ID",
                   help="walk only this journey (again, even if walked); repeat for more")
    p.add_argument("--platform", choices=[x.value for x in Platform],
                   default=Platform.ANDROID.value)
    p.add_argument("--serial", default="", help="the emulator to drive (default: the only one)")
    p.add_argument("--snapshot", default="",
                   help="emulator snapshot to start from (default: the app's own, if any)")
    p.add_argument("--reset", choices=(CLEAR, SNAPSHOT), default=CLEAR,
                   help="how the app is put back between journeys (default: clear its data)")
    p.add_argument("--only-listed", action="store_true",
                   help="add nothing to the list: no look in Settings, no looking around")
    p.add_argument("--model", default=MODEL, help=f"Claude model (default: {MODEL})")
    _backend_flag(p)
    p.add_argument("--max-moves", type=_at_least_one, default=MAX_MOVES,
                   help=f"moves a journey may take (default: {MAX_MOVES})")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    p.add_argument("-v", "--verbose", action="store_true", help="say what happens as it does")
    p.add_argument("--version", action="version", version=f"journey-walker {__version__}")
    return p


def _at_least_one(text: str) -> int:
    """--max-moves: a whole number, 1 or more."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, not {value}")
    return value


def _walk(args: argparse.Namespace, out: TextIO, device: Phone | None,
          llm: LLM | None) -> int:
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")
    folder: Path = args.folder
    app = _app_for(args.app, folder)
    calls = ModelCalls()
    stop = StopOnCtrlC(on_second=calls.stop)
    with stop, kill_quits(calls.stop):
        result = walk(folder, app, journey_ids=args.journey,
                      platform=Platform(args.platform), serial=args.serial,
                      snapshot=args.snapshot, reset=args.reset,
                      only_listed=args.only_listed, model=args.model,
                      backend=backend_from(args.backend), llm=llm,
                      device=device, should_stop=stop, max_moves=args.max_moves,
                      calls=calls)
    if args.json:
        print(json.dumps(result.to_dict(), indent=1, ensure_ascii=False), file=out)
    else:
        print(summary(result, app), file=out)
    return 0


def _app_for(toml: Path, folder: Path) -> App:
    """The app in `toml`: the only one there, or the one book.json is for."""
    apps = read_catalog(toml)
    if not toml.exists() or not apps:
        raise ConfigError(f"{toml}: no [[app]] found (see examples/app.toml)")
    if len(apps) == 1:
        return apps[0]
    listed = read_book(AppSpace(folder)) or {}
    for app in apps:
        if app.id == listed.get("app"):
            return app
    raise ConfigError(f"{toml} has {len(apps)} apps and none is {listed.get('app')!r}, "
                      "the app book.json is for")


def summary(result: WalkResult, app: App) -> str:
    """A few lines for a person: how each journey ended, and where the files are."""
    lines = [f"Walked {app.name}: {len(result.journeys)} journeys, {result.moves} moves "
             f"(run {result.run_id})"]
    for j in result.journeys:
        why = f" ({j.stopped_by})" if j.stopped_by else ""
        lines.append(f"  {MARKS.get(j.status, '   ')} {j.status:<12} {j.id}{why}")
    lines.append(f"Stopped: {result.stopped or 'done'}")
    lines.append(f"Files: {result.run_dir}/ (run.json, steps.jsonl, shots/)")
    return "\n".join(lines)


class StopOnCtrlC:
    """While active, the first Ctrl-C asks the walk to stop after the current move (the
    walk asks `stop()` between moves); a second one quits at once."""

    def __init__(self, say: Callable[[str], Any] = lambda line: print(line, file=sys.stderr),
                 on_second: Callable[[], Any] = lambda: None) -> None:
        self.asked = False
        self._say = say
        self._on_second = on_second
        self._before: Any = None

    def __call__(self) -> bool:
        return self.asked

    def __enter__(self) -> "StopOnCtrlC":
        self._before = signal.signal(signal.SIGINT, self._handle)
        return self

    def __exit__(self, *exc: object) -> None:
        signal.signal(signal.SIGINT, self._before)

    def _handle(self, signum: int, frame: FrameType | None) -> None:
        if self.asked:
            self._on_second()                # the model calls still running end too
            raise KeyboardInterrupt
        self.asked = True
        self._say("stopping after this move (Ctrl-C again to quit now)")


@contextmanager
def kill_quits(first: Callable[[], Any] = lambda: None) -> Iterator[None]:
    """While active, a plain `kill` or a closed terminal ends the command the way a second
    Ctrl-C does: `first` is called, and KeyboardInterrupt unwinds it, so light mode and the
    screen reader are put back on the way out. Python's own answer to either is to end at
    once, with the phone left switched."""
    def interrupt(signum: int, frame: FrameType | None) -> None:
        first()
        raise KeyboardInterrupt

    before: dict[int, Any] = {}
    for name in ("SIGTERM", "SIGHUP"):
        number = getattr(signal, name, None)             # SIGHUP is not on every system
        if number is not None:
            before[number] = signal.signal(number, interrupt)
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def _backend_flag(p: argparse.ArgumentParser) -> None:
    p.add_argument("--backend", choices=BACKENDS, default=None,
                   help="how the model is called: plan (the claude command, signed in with "
                        "your Claude subscription) or api (your key in ANTHROPIC_API_KEY). "
                        "Default: JOURNEY_BACKEND, else plan")


# ---- listen -----------------------------------------------------------------------
def _listen_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="journey-walker listen",
        description="Hear the screen in front with the real screen reader, one swipe at a "
                    "time. Android: the emulator's TalkBack is turned on, what it says is "
                    "read from the phone's log, and it is put back as it was. iOS: a real "
                    "iPhone, with VoiceOver and its Caption Panel already on; what it says "
                    "is read from the Caption Panel. It only swipes: nothing is pressed.")
    p.add_argument("--serial", default="",
                   help="the emulator (default: the only one), or the iPhone's name or UDID")
    p.add_argument("--platform", choices=("android", "ios"), default="android",
                   help="android (default) or ios")
    p.add_argument("--max-stops", type=_at_least_one, default=60,
                   help="stop after this many stops (default: 60)")
    p.add_argument("--json", action="store_true", help="print the listen as JSON")
    p.add_argument("--out", type=Path, metavar="FILE", help="also write the JSON to FILE")
    return p


def _listen(args: argparse.Namespace, out: TextIO) -> int:
    heard = listen_here(args.serial, args.max_stops, args.platform)
    data = json.dumps(heard.to_dict(), indent=1, ensure_ascii=False)
    if args.out:
        args.out.write_text(data + "\n", encoding="utf-8")
    print(data if args.json else told(heard), file=out)
    return 0 if heard.stops else 1


# ---- doctor -----------------------------------------------------------------------
def _doctor_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="journey-walker doctor",
                                description="Check this machine is ready to walk. Read "
                                            "only: nothing is changed.")
    p.add_argument("--serial", default="", help="the emulator to check")
    p.add_argument("--model", default=MODEL)
    _backend_flag(p)
    return p


def _doctor(args: argparse.Namespace, out: TextIO) -> int:
    checks = run_checks(args.model, args.serial, backend=backend_from(args.backend))
    for c in checks:
        mark = "note" if c.note else "ok" if c.ok else "FAIL"
        print(f"{mark:>4}  {c.name}: {c.detail}", file=out)
    return 0 if all(c.ok for c in checks) else 1


# ---- guard-check ------------------------------------------------------------------
def _guard_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="journey-walker guard-check",
                                description="What the guard would do with a button of "
                                            "this label. No phone needed.")
    p.add_argument("label", help='the button\'s label, like "Buy now"')
    p.add_argument("--package", default="com.example.app", help="the app under test")
    p.add_argument("--platform", choices=[x.value for x in Platform],
                   default=Platform.ANDROID.value)
    return p


def _guard_check(args: argparse.Namespace, out: TextIO) -> int:
    """A one-button screen of the app, and the guard asked about a tap on the button."""
    verdict = Guard(args.package, platform=profile_for(args.platform)).check_tap(
        button_screen(args.label, args.package), 540, 1250)
    print(f"allowed: a tap on {args.label!r} may happen" if verdict.ok
          else f"refused: {verdict.reason}", file=out)
    return 0 if verdict.ok else 1


def button_screen(label: str, package: str) -> Observation:
    button = Element(index=0, cls="Button", text=label, package=package, clickable=True,
                     focusable=True, bounds=(140, 1200, 940, 1300))
    return Observation(png=b"", elements=(button,), foreground=package, size=(1080, 2400))
