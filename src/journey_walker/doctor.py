"""`journey-walker doctor`: is this machine ready to walk? Read-only: nothing on the phone or
the machine is changed. Each check says what is wrong and how to fix it."""

from collections.abc import Callable
from dataclasses import dataclass

from journey_core.errors import JourneyError
from journey_core.llm import AnthropicAPILLM, ClaudeCodeLLM
from journey_core.llm.backend import API, PLAN
from journey_core.llm.claude_code import find_claude

from journey_walker.device.android import Adb, find_adb, pick_serial
from journey_walker.device.android.device import parse_accounts


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    ok: bool
    detail: str
    note: bool = False           # nothing is wrong, but something is worth knowing


def claude_status(model: str) -> tuple[bool, str]:
    """Is the Claude Code CLI there and signed in with a Claude plan (`claude auth
    status`, read only)? An API-key sign-in is refused: it would be billed per call."""
    try:
        return ClaudeCodeLLM(model, "medium", exe=find_claude()).plan_status()
    except JourneyError as err:
        return False, str(err)


def api_status(model: str) -> tuple[bool, str]:
    """Is Anthropic's library installed and a key set? Nothing is sent."""
    return AnthropicAPILLM(model, "medium").status()


def run_checks(model: str, serial: str = "",
               make_adb: Callable[[], Adb] = lambda: Adb(exe=find_adb()),
               model_status: Callable[[str], tuple[bool, str]] | None = None,
               backend: str = PLAN) -> list[Check]:
    status = model_status or (api_status if backend == API else claude_status)
    ok, why = status(model)
    name = "model (Anthropic API)" if backend == API else "model (Claude Code)"
    checks = [Check(name, ok, f"{why}; {model}" if ok else why)]
    try:
        adb = make_adb()
    except JourneyError as err:
        return [*checks, Check("adb", False, str(err))]
    checks.append(Check("adb", True, adb.exe))
    try:
        adb.serial = serial or pick_serial(adb)
        ready = [line.split()[0] for line in adb.text("devices").splitlines()[1:]
                 if line.strip().endswith("device")]
    except JourneyError as err:
        return [*checks, Check("emulator", False, str(err))]
    if adb.serial not in ready:
        return [*checks, Check("emulator", False, f"{adb.serial} is not connected (adb "
                               f"devices lists {', '.join(ready) or 'none'})")]
    if not adb.serial.startswith("emulator-"):
        return [*checks, Check("emulator", False, f"{adb.serial} is not an emulator; only "
                               "emulators are walked")]
    checks.append(Check("emulator", True, f"{adb.serial} is connected"))
    return [*checks, _signed_out(adb)]


def _signed_out(adb: Adb) -> Check:
    """A walk is meant for a phone with no account on it. One with an account is not
    refused (an emulator is often signed in to install apps from the store), so this is a
    note, with the risk named."""
    try:
        kinds = parse_accounts(adb.text("shell", "dumpsys", "account", timeout=20))
    except JourneyError as err:
        return Check("signed out", True, "could not ask the emulator for its accounts "
                     f"({str(err)[:80]})", note=True)
    if not kinds:
        return Check("signed out", True, f"{adb.serial} has no account on it")
    count = "an account" if len(kinds) == 1 else f"{len(kinds)} accounts"
    return Check("signed out", True, f"{adb.serial} has {count} on it "
                 f"({', '.join(sorted(set(kinds)))}): an app that signs itself in with it "
                 "is walked signed in. Remove it (Settings > Passwords & accounts) to be "
                 "safe; walks still run, and say so each time", note=True)
