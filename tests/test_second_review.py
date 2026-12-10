"""Fixes from a second review: more words the guard never presses, a price on screen
stops what adds, requests or completes, a signed-in phone makes deletes real, --reset
snapshot needs a snapshot, and a call that is ended ends with what it started."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from journey_core.catalog import Platform
from journey_core.errors import ConfigError, DeviceError
from journey_core.record import RunRecord
from journey_core.screen import Observation
from journey_core.testing import PNG, el

from journey_walker import cli
from journey_walker import walk as walking
from journey_walker.calls import ModelCalls
from journey_walker.device.android.reader import DUMP_PATH, HELPER_FILES, DumpReader
from journey_walker.safety.guard import Guard
from test_cli import EXAMPLES, folder, model, wikipedia  # noqa: F401  (folder: a fixture)
from test_device import XML as TREE
from test_device import FakeAdb, FakeHelper, helper_reader

APP = "com.example"
PRICE = el(1, "Total $12.99", clickable=False, bounds=(100, 1000, 980, 1100))


def tap(label: str, *more: object) -> bool:
    button = el(0, label, clickable=True, bounds=(100, 1800, 980, 1950))
    obs = Observation(png=PNG, elements=(button, *more), foreground=APP,  # type: ignore[arg-type]
                      size=(1080, 2400))
    return Guard(APP).check_tap(obs, *button.center).ok


# ---- the guard's words -----------------------------------------------------------------------
@pytest.mark.parametrize("label", [
    "Place bet", "Deposit", "Withdraw", "Sell", "Cash out", "Wire funds", "Link bank",
    "Add to bag", "Add to basket", "Complete your booking", "Request a ride", "Add friend",
    "Verify", "Resend code", "Gift", "Add card", "Send money", "Enable location",
])
def test_more_money_account_and_people_words_are_never_pressed(label: str) -> None:
    assert not tap(label)


@pytest.mark.parametrize("label", ["Add", "Request", "Complete", "Place", "Proceed", "Enable"])
def test_what_adds_requests_or_completes_is_refused_where_a_price_shows(label: str) -> None:
    assert tap(label)
    assert not tap(label, PRICE)


@pytest.mark.parametrize("label", [
    "Share", "Contact us", "Swap languages", "Enable dark mode", "Sort order",
    "Selling points of the old town", "Add to reading list",
])
def test_harmless_labels_near_the_new_words_stay_allowed(label: str) -> None:
    assert tap(label)


# ---- deleting from a snapshot on a signed-in phone -------------------------------------------
def record() -> RunRecord:
    return RunRecord(run_id="r", app="wikipedia", platform="android", model="m", effort="low",
                     prompt_version="1", device="emulator-5554")


def deletes(snapshot: str, accounts: tuple[str, ...]) -> bool:
    phone = wikipedia()
    phone.signed_in = accounts
    app = cli._app_for(EXAMPLES / "app.toml", EXAMPLES)
    guard = walking._guard(phone, record(), app, "org.wikipedia", Platform.ANDROID, snapshot)
    return guard.restorable


def test_deleting_is_allowed_only_from_a_snapshot_on_a_signed_out_phone() -> None:
    assert deletes("clean", ())
    assert not deletes("clean", ("com.google",))       # an app may sync the delete
    assert not deletes("", ())                         # no snapshot: nothing to restore


def test_a_phone_whose_accounts_cannot_be_read_counts_as_signed_in() -> None:
    phone = wikipedia()

    def unreadable() -> tuple[str, ...]:
        raise DeviceError("no answer")

    phone.accounts = unreadable  # type: ignore[method-assign]
    app = cli._app_for(EXAMPLES / "app.toml", EXAMPLES)
    note = record()
    guard = walking._guard(phone, note, app, "org.wikipedia", Platform.ANDROID, "clean")
    assert not guard.restorable
    assert note.extra["deletes"] == walking.NOT_RESTORABLE


def test_reset_snapshot_with_no_snapshot_is_an_error(folder: Path) -> None:  # noqa: F811
    phone = wikipedia()
    app = cli._app_for(EXAMPLES / "app.toml", folder)
    with pytest.raises(ConfigError, match="--reset snapshot needs a snapshot"):
        walking.walk(folder, app, device=phone, llm=model(phone), reset="snapshot",
                     settle_seconds=0)


# ---- model calls -----------------------------------------------------------------------------
@pytest.mark.skipif(not hasattr(os, "killpg"), reason="process groups are POSIX")
def test_a_timed_out_call_ends_the_processes_it_started(tmp_path: Path) -> None:
    pid_file = tmp_path / "child.pid"
    script = ("import subprocess, sys, time\n"
              "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
              f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
              "time.sleep(60)\n")
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        ModelCalls().run([sys.executable, "-c", script], capture_output=True, timeout=3)
    assert time.monotonic() - started < 20               # the held pipe did not hang it
    child = int(pid_file.read_text())
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        os.kill(child, 9)
        pytest.fail("the process the call started outlived it")


def test_check_is_taken_as_subprocess_run_takes_it() -> None:
    calls = ModelCalls()
    with pytest.raises(subprocess.CalledProcessError):
        calls.run([sys.executable, "-c", "raise SystemExit(3)"], capture_output=True,
                  check=True)
    assert calls.run([sys.executable, "-c", "raise SystemExit(3)"]).returncode == 3


# ---- what a walk leaves on the emulator ------------------------------------------------------
class HadHelper(FakeAdb):
    """An emulator where someone installed the helper's jar before the walk."""

    def run(self, *args: str, timeout: float = 30) -> bytes:
        if args[0] == "shell" and len(args) == 2 and "[ -e" in args[1]:
            self.calls.append(args)
            return f"{HELPER_FILES[0]}\n".encode()
        return super().run(*args, timeout=timeout)


def test_closing_leaves_a_helper_someone_installed_before() -> None:
    adb = HadHelper()
    reader, _ = helper_reader(adb, FakeHelper([TREE]))
    reader.tree()
    reader.close()
    removed = [c for c in adb.calls if c[:3] == ("shell", "rm", "-rf")]
    assert removed == [("shell", "rm", "-rf", HELPER_FILES[1])]


def test_closing_removes_the_last_screen_dump() -> None:
    adb = FakeAdb()
    DumpReader(adb, lambda s: None).close()
    assert ("shell", "rm", "-f", DUMP_PATH) in adb.calls
