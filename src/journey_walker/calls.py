"""The `claude` processes a walk's model calls start, kept apart from Ctrl-C.

Ctrl-C in a terminal goes to every program of the foreground process group: this one and
each program it started. The first Ctrl-C is meant to stop the walk after the move it is
in, so the model call of that move must not die with it (it would be paid for again, and
the move lost). Each call therefore runs in a process group of its own. A second Ctrl-C
quits at once, and then `stop()` ends the calls still running.
"""

import os
import signal
import subprocess
import threading
from collections.abc import Sequence
from typing import Any


class ModelCalls:
    """A runner for journey_core's ClaudeCodeLLM (`runner=calls.run`): it takes what
    `subprocess.run` takes and starts core's own command, each in a process group of its
    own. It names no program itself."""

    def __init__(self) -> None:
        # re-entrant: `stop` runs from a signal handler, which may interrupt this thread
        # while it holds the lock in `run`
        self._lock = threading.RLock()
        self._running: set[subprocess.Popen[Any]] = set()
        self._stopped = False

    def run(self, args: Sequence[str], *, input: str | None = None,
            capture_output: bool = False, timeout: float | None = None,
            check: bool = False, **more: Any) -> "subprocess.CompletedProcess[Any]":
        pipe = subprocess.PIPE if capture_output else None
        # core's own command (`claude ...`), started as subprocess.run would start it
        process = subprocess.Popen(args, stdin=subprocess.PIPE if input is not None else None,
                                   stdout=pipe, stderr=pipe, start_new_session=True, **more)
        with self._lock:
            self._running.add(process)
            if self._stopped:
                _end(process)
        try:
            out, err = process.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            _end(process)
            process.communicate()
            raise
        finally:
            with self._lock:
                self._running.discard(process)
        if check and process.returncode:
            raise subprocess.CalledProcessError(process.returncode, args, out, err)
        return subprocess.CompletedProcess(args, process.returncode, out, err)

    def stop(self) -> None:
        """End every call still running; one started after this ends at once."""
        with self._lock:
            self._stopped = True
            for process in list(self._running):
                _end(process)


def _end(process: "subprocess.Popen[Any]") -> None:
    """End a call and everything it started: it leads a process group of its own (its pid
    is the group's id), so the whole group is killed. A program it started that still
    holds the output pipe would otherwise keep `communicate()` waiting."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass                                 # already gone
    except AttributeError:                   # no process groups here (not POSIX)
        process.kill()
