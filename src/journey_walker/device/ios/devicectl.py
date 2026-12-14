"""xcrun devicectl for one real iPhone, and what a walk on it needs from the Mac.

A real iPhone is driven like a simulator, by the same runner, with three differences:

1. The runner is built for the phone and signed: with the team in WALKER_IOS_TEAM (a free
   Apple ID's personal team will do), and the phone in Developer Mode, trusting it.
2. The runner cannot reach the Mac over Wi-Fi (iOS keeps a UI test off the local network,
   without asking), but it can over the cable: Xcode's tunnel to the phone gives each end
   an address, and the bridge listens on the Mac's.
3. Screenshots and apps go through devicectl, not simctl.

Takes in:   the phone's name or UDID
Gives back: `DeviceCtl` (devicectl for that phone), the phone found, the Mac's end of the
            tunnel, the runner built for phones
Depends on: journey_walker.device.ios.simctl (xcrun), journey_core.errors
"""

import ipaddress
import json
import os
import plistlib
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from journey_core.errors import ConfigError, DeviceError

from journey_walker.device.ios.simctl import find_xcrun

TEAM_VAR = "WALKER_IOS_TEAM"
APP_VAR = "WALKER_IOS_APP"


class CtlRunner(Protocol):
    udid: str

    def json(self, *args: str, timeout: float = 60) -> Any: ...
    def run(self, *args: str, timeout: float = 60) -> bytes: ...


class DeviceCtl:
    """`xcrun devicectl` for one iPhone (its UDID). Tests replace it with a fake."""

    def __init__(self, udid: str = "", exe: str | None = None) -> None:
        self.exe = exe or find_xcrun()
        self.udid = udid

    def run(self, *args: str, timeout: float = 60) -> bytes:
        """`devicectl ARGS`; "{udid}" in an argument is this phone's UDID."""
        cmd = [self.exe, "devicectl", *(a.replace("{udid}", self.udid) for a in args)]
        try:
            done = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False,
                                  start_new_session=True)
        except subprocess.TimeoutExpired:
            raise DeviceError(f"devicectl {' '.join(args)[:80]}: no answer in {timeout:g} s") \
                from None
        except OSError as gone:
            raise DeviceError(f"devicectl could not be run: {gone}") from None
        if done.returncode:
            err = (done.stderr or done.stdout).decode(errors="ignore").strip()[-300:]
            raise DeviceError(f"devicectl {' '.join(args)[:80]}: {err}")
        return done.stdout

    def json(self, *args: str, timeout: float = 60) -> Any:
        """`devicectl ARGS --json-output`: its "result"."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out.json"
            self.run(*args, "--quiet", "--json-output", str(path), timeout=timeout)
            try:
                return json.loads(path.read_text(encoding="utf-8")).get("result")
            except (OSError, ValueError):
                raise DeviceError(f"devicectl {' '.join(args)[:80]}: no answer") from None


@dataclass(frozen=True)
class Iphone:
    udid: str
    name: str
    tunnel: str          # the phone's end of the cable's tunnel
    ios: str = ""         # its iOS version: "27.2.1"


def find_iphone(ctl: CtlRunner, name_or_udid: str) -> Iphone | None:
    """The real iPhone named (by name or UDID), or None when no such phone is known."""
    if not name_or_udid:
        return None
    try:
        listed = ctl.json("list", "devices", timeout=60) or {}
    except DeviceError:
        return None                  # no devicectl (or no Xcode): no real phone either
    for d in listed.get("devices", []):
        hardware = d.get("hardwareProperties", {})
        props = d.get("deviceProperties", {})
        if hardware.get("reality") != "physical":
            continue
        if name_or_udid in (hardware.get("udid"), props.get("name"), d.get("identifier")):
            link = d.get("connectionProperties", {})
            tunnel = link.get("tunnelIPAddress") or ""
            if link.get("tunnelState") != "connected" or not tunnel:
                raise ConfigError(f"{props.get('name') or name_or_udid} is known but not "
                                  "connected: plug it in with a cable, unlock it, and trust "
                                  "this Mac")
            return Iphone(hardware.get("udid") or name_or_udid, props.get("name") or "",
                          tunnel, str(props.get("osVersionNumber") or ""))
    return None


_INET6 = re.compile(r"inet6 ([0-9a-fA-F:]+)(?:%\S+)? prefixlen (\d+)")


def mac_end(tunnel: str, ifconfig: str | None = None) -> str:
    """The Mac's address on the tunnel whose phone end is `tunnel`: the Mac's own address
    in the same network. Raises DeviceError when there is none."""
    phone = ipaddress.ip_address(tunnel)
    if ifconfig is None:
        ifconfig = subprocess.run(["ifconfig"], capture_output=True, check=False,
                                  timeout=10).stdout.decode(errors="ignore")
    for address, length in _INET6.findall(ifconfig):
        try:
            net = ipaddress.ip_network(f"{address}/{length}", strict=False)
        except ValueError:
            continue
        if address != tunnel and phone in net:
            return str(address)
    raise DeviceError(f"the Mac has no address on the tunnel to the phone ({tunnel}); "
                      "unplug it and plug it in again")


def build_runner(project: Path, derived: Path, log: Path) -> Path:
    """Build the runner for real phones once, signed with WALKER_IOS_TEAM; returns its
    .xctestrun file."""
    team = os.environ.get(TEAM_VAR, "").strip()
    if not team:
        raise ConfigError(f"a real iPhone runs the runner only when it is signed: set "
                          f"{TEAM_VAR} to your Apple team ID (Xcode > Settings > Accounts; "
                          "a personal team will do)")
    cmd = [find_xcrun(), "xcodebuild", "build-for-testing", "-project", str(project),
           "-scheme", "Runner", "-destination", "generic/platform=iOS",
           "-derivedDataPath", str(derived), "-allowProvisioningUpdates",
           f"DEVELOPMENT_TEAM={team}", "CODE_SIGN_STYLE=Automatic"]
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("wb") as out:
        try:
            done = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, timeout=900,
                                  check=False, start_new_session=True)
        except (OSError, subprocess.TimeoutExpired) as err:
            raise DeviceError(f"the iOS runner could not be built: {err}") from None
    found = sorted((derived / "Build" / "Products").glob("*iphoneos*.xctestrun"))
    if done.returncode or not found:
        raise DeviceError(f"the iOS runner did not build for the phone; see {log}")
    return found[-1]


def app_bundle_id(app: Path) -> str:
    """The bundle ID in an .app's Info.plist ("" when it has none)."""
    try:
        return str(plistlib.loads((app / "Info.plist").read_bytes())
                   .get("CFBundleIdentifier") or "")
    except (OSError, plistlib.InvalidFileException):
        return ""
