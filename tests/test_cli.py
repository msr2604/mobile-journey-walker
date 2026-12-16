"""The `journey-walker` command, end to end, on a fake phone with a scripted model: what it
takes in (a folder with book.json, an app TOML), what it gives back (runs/<run>/ and an
updated list), and what it refuses before anything is pressed."""

import io
import json
import shutil
import signal
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from journey_core.book import Status
from journey_core.errors import ConfigError
from journey_core.llm import Request
from journey_core.testing import FakeLLM, FakePhone, FakeScreen, el

from journey_walker import cli, doctor
from journey_walker import walk as walking
from journey_walker.calls import ModelCalls
from journey_walker.explore import prompts
from journey_walker.walk import Phone

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
OWN = "org.wikipedia"
WALKING = "== The journey you are walking ==\n"


def button(index: int, label: str) -> Any:
    return el(index, label, package=OWN)


def wikipedia() -> FakePhone:
    """A tiny Wikipedia: search finds an article; there is no text-size menu."""
    bg = el(9, "", cls="android.widget.FrameLayout", clickable=False,
            bounds=(0, 0, 1080, 2400), package=OWN)
    return FakePhone([
        FakeScreen("explore", [bg, button(0, "Search Wikipedia"), button(1, "Donate")],
                   taps={"Search Wikipedia": "search"}, foreground=OWN),
        FakeScreen("search", [bg, button(0, "Octopus")], taps={"Octopus": "article"},
                   foreground=OWN),
        FakeScreen("article", [bg, button(0, "Save")], foreground=OWN),
    ], start="explore", package=OWN)


def turn(state: str = "working", tap: int = -1, stopped_by: str = "",
         screen: str = "a screen") -> dict[str, Any]:
    action = {"type": "tap" if tap >= 0 else "wait", "element": tap, "x": -1, "y": -1,
              "text": "", "submit": False, "direction": ""}
    return {"screen": screen, "last_result": "first", "last_result_note": "",
            "thinking": "because", "journey_state": state, "journey_note": "seen",
            "stopped_by": stopped_by, "stop_note": "no such menu" if stopped_by else "",
            "journey_ops": [], "action": action}


def model(phone: FakePhone) -> FakeLLM:
    """Answers from what the phone shows: the way to an article, and no text-size menu."""

    def answer(request: Request) -> dict[str, Any]:
        if request.schema is prompts.VERIFY_SCHEMA:
            return {"verdict": "confirmed", "reason": "the article is open"}
        if WALKING not in request.prompt:
            return turn("completed", screen="Explore")           # the app is ready
        if "Make an article's text larger" in request.prompt.split(WALKING)[1][:200]:
            return turn("not_available", stopped_by="not_offered")
        labels = [e.label for e in phone.observe(screenshot=False).elements]
        if phone.current == "explore":
            return turn(tap=labels.index("Search Wikipedia"), screen="Explore")
        if phone.current == "search":
            return turn(tap=labels.index("Octopus"), screen="Search results")
        return turn("completed", screen="Article")

    return FakeLLM(answer)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    shutil.copy(EXAMPLES / "book.json", tmp_path / "book.json")
    return tmp_path


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake phone's screens never move: no need to wait for them to settle."""
    monkeypatch.setattr(cli, "walk", partial(walking.walk, settle_seconds=0, run_id="run-1"))


def run(*args: str, device: Phone | None = None, phone: FakePhone | None = None
        ) -> tuple[int, str]:
    out = io.StringIO()
    phone = phone or wikipedia()
    code = cli.main(list(args), device=device or phone, llm=model(phone), out=out)
    return code, out.getvalue()


def test_the_examples_are_a_valid_app_and_journey_list() -> None:
    app = cli._app_for(EXAMPLES / "app.toml", EXAMPLES)
    assert (app.id, app.android_package) == ("wikipedia", OWN)
    listed = json.loads((EXAMPLES / "book.json").read_text(encoding="utf-8"))
    assert listed["app"] == app.id
    assert [j["id"] for j in listed["journeys"]] == ["search-article", "change-text-size"]


def test_a_walk_writes_the_run_and_updates_the_list(folder: Path) -> None:
    code, said = run(str(folder), "--app", str(EXAMPLES / "app.toml"), "--only-listed")
    assert code == 0, said
    assert "search-article" in said
    assert "change-text-size" in said
    book = json.loads((folder / "book.json").read_text(encoding="utf-8"))
    status = {j["id"]: (j["status"], j["stopped_by"]) for j in book["journeys"]}
    assert status == {"search-article": (Status.COMPLETED, ""),
                      "change-text-size": (Status.NOT_FOUND, "not_offered")}
    run_dir = folder / "runs" / "run-1"
    assert (run_dir / "run.json").is_file()
    assert (run_dir / "steps.jsonl").is_file()
    assert sorted((run_dir / "shots").glob("*.png"))
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert meta["extra"]["tool"] == "journey-walker"
    assert meta["device"] == "emulator-test"
    assert (folder / "events.jsonl").is_file()


def test_the_result_can_be_read_as_json(folder: Path) -> None:
    code, said = run(str(folder), "--app", str(EXAMPLES / "app.toml"), "--only-listed",
                     "--journey", "search-article", "--json")
    assert code == 0
    result = json.loads(said)
    assert result["run_id"] == "run-1"
    assert [(j["id"], j["status"]) for j in result["journeys"]] == [
        ("search-article", "completed")]


def test_a_named_journey_is_walked_alone(folder: Path) -> None:
    code, _ = run(str(folder), "--app", str(EXAMPLES / "app.toml"),
                  "--journey", "change-text-size")
    assert code == 0
    book = json.loads((folder / "book.json").read_text(encoding="utf-8"))
    status = {j["id"]: j["status"] for j in book["journeys"]}
    assert status == {"search-article": "proposed", "change-text-size": "not_found"}


@pytest.mark.parametrize(("extra", "says"), [
    (["--journey", "fly-to-mars"], "unknown journeys: fly-to-mars"),
    (["--platform", "ios"], "book.json is for wikipedia on android"),
])
def test_a_walk_that_cannot_start_is_refused_before_anything_is_pressed(
        folder: Path, capsys: pytest.CaptureFixture[str], extra: list[str], says: str) -> None:
    phone = wikipedia()
    code, _ = run(str(folder), "--app", str(EXAMPLES / "app.toml"), *extra, phone=phone)
    assert code == 2
    assert says in capsys.readouterr().err
    assert phone.inputs == []


def test_a_list_for_another_app_is_refused(folder: Path, capsys: pytest.CaptureFixture[str]
                                           ) -> None:
    book = json.loads((folder / "book.json").read_text(encoding="utf-8"))
    (folder / "book.json").write_text(json.dumps({**book, "app": "other"}), encoding="utf-8")
    code, _ = run(str(folder), "--app", str(EXAMPLES / "app.toml"))
    assert code == 2
    assert "book.json is for other on android" in capsys.readouterr().err


def test_an_app_that_is_not_installed_is_not_walked(folder: Path,
                                                    capsys: pytest.CaptureFixture[str]) -> None:
    phone = wikipedia()
    phone.package = "org.other"
    code, _ = run(str(folder), "--app", str(EXAMPLES / "app.toml"), phone=phone)
    assert code == 2
    assert "org.wikipedia is not installed" in capsys.readouterr().err


def test_a_folder_without_a_list_says_how_to_make_one(tmp_path: Path,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    code, _ = run(str(tmp_path), "--app", str(EXAMPLES / "app.toml"))
    assert code == 2
    assert "examples/book.json" in capsys.readouterr().err


def test_ctrl_c_ends_the_walk_after_the_current_move(folder: Path) -> None:
    stop = cli.StopOnCtrlC(say=lambda line: None)
    stop._handle(2, None)
    assert stop()
    with pytest.raises(KeyboardInterrupt):           # a second Ctrl-C quits at once
        stop._handle(2, None)
    phone = wikipedia()
    result = walking.walk(folder, cli._app_for(EXAMPLES / "app.toml", folder),
                          device=phone, llm=model(phone), should_stop=lambda: True,
                          settle_seconds=0)
    assert result.stopped == "stopped by a person"
    assert not [i for i in phone.inputs if i.startswith("tap")]      # opened, never pressed


def test_the_guard_can_be_asked_about_a_label_without_a_phone() -> None:
    out = io.StringIO()
    assert cli.main(["guard-check", "Buy now"], out=out) == 1
    assert out.getvalue().startswith("refused: 'buy' is never pressed")
    out = io.StringIO()
    assert cli.main(["guard-check", "Search"], out=out) == 0
    assert out.getvalue().startswith("allowed")


class FakeAdb:
    def __init__(self, devices: str, accounts: str = "") -> None:
        self.exe, self.serial = "/sdk/adb", ""
        self._devices, self._accounts = devices, accounts

    def text(self, *args: str, timeout: float = 30) -> str:
        return self._devices if args == ("devices",) else self._accounts


def checks(adb: FakeAdb | None) -> dict[str, tuple[bool, bool]]:
    def make() -> Any:
        if adb is None:
            raise ConfigError("adb was not found")
        return adb
    found = doctor.run_checks("m", make_adb=make, model_status=lambda m: (True, "plan"))
    return {c.name: (c.ok, c.note) for c in found}


def test_the_doctor_reads_and_changes_nothing() -> None:
    assert checks(None) == {"model (Claude Code)": (True, False), "adb": (False, False)}
    two = FakeAdb("List\nemulator-5554\tdevice\nemulator-5556\tdevice\n")
    assert checks(two)["emulator"] == (False, False)
    phone_only = FakeAdb("List\nR58M12345\tdevice\n")
    assert checks(phone_only)["emulator"] == (False, False)      # a real phone is never one
    one = FakeAdb("List\nemulator-5554\tdevice\n",
                  "Account {name=someone, type=com.google}")
    assert checks(one) == {"model (Claude Code)": (True, False), "adb": (True, False),
                           "emulator": (True, False), "signed out": (True, True)}


def test_the_command_says_its_version() -> None:
    with pytest.raises(SystemExit) as done:
        cli.main(["--version"])
    assert done.value.code == 0


def test_the_doctor_does_not_call_a_missing_emulator_connected() -> None:
    adb = FakeAdb("List of devices attached\nemulator-5554\tdevice\n")

    def make() -> Any:
        return adb
    found = doctor.run_checks("m", serial="emulator-5556", make_adb=make,
                              model_status=lambda m: (True, "plan"))
    emulator = next(c for c in found if c.name == "emulator")
    assert not emulator.ok
    assert "not connected" in emulator.detail
    assert "signed out" not in {c.name for c in found}


def test_a_second_stop_from_a_signal_handler_does_not_wait_on_the_lock() -> None:
    calls = ModelCalls()
    with calls._lock:                        # as if `run` held it when the signal came
        calls.stop()                         # would hang with a plain lock
    assert calls._stopped


def test_the_backend_is_a_flag_on_walk_and_doctor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JOURNEY_BACKEND", raising=False)
    args = cli._walk_parser().parse_args(["folder", "--app", "app.toml", "--backend", "api"])
    assert args.backend == "api"
    assert cli._walk_parser().parse_args(["folder", "--app", "app.toml"]).backend is None
    seen: list[str] = []

    def status(model: str) -> tuple[bool, str]:
        seen.append(model)
        return False, "no key"

    monkeypatch.setattr(doctor, "api_status", status)
    monkeypatch.setattr(doctor, "claude_status", lambda model: (_ for _ in ()).throw(
        AssertionError("the plan is not asked about when the api backend is chosen")))
    checks = doctor.run_checks("m", make_adb=lambda: (_ for _ in ()).throw(
        doctor.JourneyError("no adb")), backend="api")
    assert checks[0].name == "model (Anthropic API)"
    assert not checks[0].ok
    assert seen == ["m"]


class NoKey:
    """Anthropic's library with no key set: it builds a client and fails at the first call."""

    class Anthropic:
        api_key = auth_token = None


def missing_sdk() -> Any:
    raise ConfigError("the API backend needs the Anthropic SDK")


@pytest.mark.parametrize(("sdk", "says"), [(missing_sdk, "needs the Anthropic SDK"),
                                           (lambda: NoKey, "set ANTHROPIC_API_KEY")])
def test_the_api_backend_is_checked_before_the_phone_is_touched(
        folder: Path, monkeypatch: pytest.MonkeyPatch, sdk: Any, says: str) -> None:
    def touched(*args: Any) -> Any:
        raise AssertionError("the emulator was claimed before the model was checked")

    monkeypatch.setattr("journey_core.llm.api.load_sdk", sdk)
    monkeypatch.setattr(walking, "_claimed", touched)
    with pytest.raises(ConfigError, match=says):
        walking.walk(folder, cli._app_for(EXAMPLES / "app.toml", folder), backend="api")


def test_run_json_says_which_backend_made_the_walk(folder: Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    phone = wikipedia()
    asked: list[str] = []

    def make(backend: str, *args: Any, **more: Any) -> FakeLLM:
        asked.append(backend)
        return model(phone)

    monkeypatch.setattr(walking, "make_llm", make)
    result = walking.walk(folder, cli._app_for(EXAMPLES / "app.toml", folder), device=phone,
                          backend="api", should_stop=lambda: True, settle_seconds=0)
    assert asked == ["api", "api"]                   # the move model and the check model
    assert json.loads((result.run_dir / "run.json").read_text())["extra"]["backend"] == "api"


# ---- a plain `kill` --------------------------------------------------------------------
@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP"])
def test_a_plain_kill_puts_the_phone_back(folder: Path, name: str) -> None:
    """Python ends at once on either: light mode was left switched."""
    phone = wikipedia()
    phone.night = "yes"
    seen: list[str] = []

    def killed(request: Request) -> dict[str, Any]:
        seen.append(phone.night)
        signal.raise_signal(getattr(signal, name))
        return turn()

    before = signal.getsignal(signal.SIGTERM)
    code = cli.main([str(folder), "--app", str(EXAMPLES / "app.toml"), "--only-listed"],
                    device=phone, llm=FakeLLM(killed), out=io.StringIO())
    assert code == 130
    assert seen == ["no"]                                  # the walk was in light mode
    assert phone.night == "yes"
    assert signal.getsignal(signal.SIGTERM) is before


def test_a_plain_kill_ends_a_listen_the_same_way(monkeypatch: pytest.MonkeyPatch) -> None:
    put_back: list[bool] = []

    def listening(*_: Any) -> Any:
        try:
            signal.raise_signal(signal.SIGTERM)
        finally:
            put_back.append(True)

    monkeypatch.setattr(cli, "listen_here", listening)
    assert cli.main(["listen"], out=io.StringIO()) == 130
    assert put_back == [True]
