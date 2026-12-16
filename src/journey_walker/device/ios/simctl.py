"""xcrun itself: simctl for one simulator, and the xcodebuild that starts the runner.

The only file here that starts programs. Everything else asks `Simctl` (or a fake shaped
like it, `SimRunner`), so tests need no simulator.
"""

import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from journey_core.errors import ConfigError, DeviceError


class SimRunner(Protocol):
    udid: str

    def text(self, *args: str, timeout: float = 60) -> str: ...
    def run(self, *args: str, timeout: float = 60) -> bytes: ...


def find_xcrun() -> str:
    found = shutil.which("xcrun")
    if not found:
        raise ConfigError("xcrun was not found; install Xcode and its command line tools")
    return found


class Simctl:
    """`xcrun simctl` for one simulator (its UDID). Tests replace it with a fake."""

    def __init__(self, udid: str = "", exe: str | None = None) -> None:
        self.exe = exe or find_xcrun()
        self.udid = udid

    def run(self, *args: str, timeout: float = 60) -> bytes:
        """`simctl ARGS`; "{udid}" in an argument is this simulator's UDID."""
        cmd = [self.exe, "simctl", *(a.replace("{udid}", self.udid) for a in args)]
        try:
            done = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False,
                                  start_new_session=True)
        except subprocess.TimeoutExpired:
            raise DeviceError(f"simctl {' '.join(args)[:80]}: no answer in {timeout:g} s") \
                from None
        except OSError as gone:
            raise DeviceError(f"simctl could not be run: {gone}") from None
        if done.returncode:
            err = done.stderr.decode(errors="ignore").strip()[:200]
            raise DeviceError(f"simctl {' '.join(args)[:80]}: {err}")
        return done.stdout

    def text(self, *args: str, timeout: float = 60) -> str:
        return self.run(*args, timeout=timeout).decode(errors="ignore")


def find_udid(sim: SimRunner, name_or_udid: str) -> tuple[str, str]:
    """The UDID and state of the simulator named (by name or UDID). With no name: the one
    booted simulator. Raises ConfigError when it is not found or not one."""
    listed = json.loads(sim.text("list", "devices", "available", "-j"))
    devices = [d for runtime in listed.get("devices", {}).values() for d in runtime]
    if name_or_udid:
        hits = [d for d in devices if name_or_udid in (d.get("udid"), d.get("name"))]
    else:
        hits = [d for d in devices if d.get("state") == "Booted"]
    if len(hits) != 1:
        what = repr(name_or_udid) if name_or_udid else "booted"
        raise ConfigError(f"need exactly one {what} simulator, found {len(hits)}; boot one "
                          "or pass --serial with its name or UDID")
    return hits[0]["udid"], hits[0].get("state", "")


class Runner:
    """The running runner (an xcodebuild process)."""

    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self._process = process

    def alive(self) -> bool:
        return self._process.poll() is None

    def stop(self, wait: float = 20) -> None:
        """Wait for it to end (it was told to stop), else end it."""
        try:
            self._process.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()


def start_runner(xctestrun: Path, udid: str, bridge: str, log: Path) -> Runner:
    """Start the runner (the UI test in ios/) on the simulator, pointed at the bridge.
    The caller ends it (`terminate`). Its output goes to `log`."""
    env = {**os.environ, "TEST_RUNNER_WALKER_BRIDGE": bridge}
    cmd = [find_xcrun(), "xcodebuild", "test-without-building", "-xctestrun", str(xctestrun),
           "-destination", f"id={udid}", "-only-testing:RunnerUITests/RunnerTests/testBridge"]
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("wb") as out:
        try:
            return Runner(subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT,
                                           env=env, start_new_session=True))
        except OSError as gone:
            raise DeviceError(f"xcodebuild could not be run: {gone}") from None


BUILT_FROM = "built-from"        # beside the built runner: the source it was built from


def source_of(project: Path) -> str:
    """A fingerprint of the runner's source: its Swift files and its project."""
    digest = hashlib.sha256()
    files = [*project.parent.rglob("*.swift"), *project.rglob("project.pbxproj")]
    for path in sorted(files):
        digest.update(path.relative_to(project.parent).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def cached_runner(project: Path, derived: Path, pattern: str,
                  build: Callable[[Path, Path, Path], Path]) -> Path:
    """The runner built before into `derived`, or, when there is none or the source has
    changed since (a newer walker speaks to it in newer words), one built now."""
    mark = derived / BUILT_FROM
    found = sorted((derived / "Build" / "Products").glob(pattern))
    source = source_of(project)
    if found and mark.exists() and mark.read_text(encoding="utf-8") == source:
        return found[-1]
    for old in found:                    # never to be taken for the new one
        old.unlink()
    built = build(project, derived, derived / "build.log")
    mark.write_text(source, encoding="utf-8")
    return built


def build_runner(project: Path, derived: Path, log: Path) -> Path:
    """Build the runner for the simulator; returns its .xctestrun file."""
    cmd = [find_xcrun(), "xcodebuild", "build-for-testing", "-project", str(project),
           "-scheme", "Runner", "-destination", "generic/platform=iOS Simulator",
           "-derivedDataPath", str(derived), "CODE_SIGNING_ALLOWED=NO"]
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("wb") as out:
        try:
            done = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, timeout=900,
                                  check=False, start_new_session=True)
        except (OSError, subprocess.TimeoutExpired) as err:
            raise DeviceError(f"the iOS runner could not be built: {err}") from None
    found = sorted((derived / "Build" / "Products").glob("*.xctestrun"))
    if done.returncode or not found:
        raise DeviceError(f"the iOS runner did not build; see {log}")
    return found[-1]
