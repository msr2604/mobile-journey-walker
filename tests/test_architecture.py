"""The package's parts and the one-way rules between them, checked from the imports.

- `device`: the phone's interface (`port.py`) and the settings a walk can be made under;
  `device.android` and `device.ios` are the adapters. Platform code lives only there.
- `safety`: the guard. It stands alone with the screen types and the platform profiles.
- `explore`: the walk. It knows the phone by its interface only, never an adapter.
- the composition root: `walk` (puts a walk together), `calls` (runs the model's
  `claude` calls apart from Ctrl-C), `doctor`, `cli`, `__main__`.

What the parts share with the rest of the family comes from `journey_core`
(written `core.<part>` below).
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "journey_walker"
PACKAGE, CORE = "journey_walker", "journey_core"
ROOTS = {"walk", "calls", "doctor", "listen", "cli", "__main__"}   # the composition root

ALLOWED: dict[str, set[str]] = {
    "__init__": set(),
    "device": {"core.screen", "core.errors", "core.heard"},
    "device.android": {"device", "core.screen", "core.errors", "core.heard",
                       "core.platform"},
    "device.ios": {"device", "core.screen", "core.errors", "core.heard"},
    "safety": {"core.screen", "core.platform"},
    "explore": {"device", "safety", "core.book", "core.catalog", "core.errors",
                "core.imaging", "core.llm", "core.platform", "core.record", "core.screen",
                "core.stopping"},
    "calls": set(),
    "walk": {"__init__", "calls", "device", "device.android", "device.ios", "explore", "safety",
             "core.book", "core.catalog", "core.errors", "core.llm", "core.platform", "core.record",
             "core.stopping", "core.workspace"},
    "doctor": {"device.android", "core.errors", "core.llm"},
    "listen": {"device", "device.android", "device.ios", "core.errors", "core.heard"},
    "cli": {"__init__", "calls", "doctor", "explore", "listen", "safety", "walk", "core.book",
            "core.catalog",
            "core.errors", "core.llm", "core.platform", "core.screen", "core.workspace"},
    "__main__": {"cli"},
}
HIDDEN: list[str] = []          # imports these rules could not read: relative, or computed
IMPORTERS = ("import_module", "__import__")


def module_of(path: Path) -> str:
    return ".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")


def part_of(module: str) -> str:
    """"device.android.adb" -> "device.android"; "explore.agent" -> "explore"."""
    bits = module.split(".")
    if bits[0] == "device" and len(bits) > 1 and bits[1] in ("android", "ios"):
        return ".".join(bits[:2])
    return bits[0]


def called(node: ast.Call) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def read_imports() -> dict[str, set[str]]:
    """module ("explore.agent") -> everything it imports ("journey_core.book", "subprocess",
    "journey_walker.safety.Guard"), by an import statement or by name through importlib."""
    found: dict[str, set[str]] = {}
    for path in sorted(ROOT.rglob("*.py")):
        name = module_of(path)
        wanted: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                wanted |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.level or not node.module:
                    HIDDEN.append(f"{name}: a relative import")
                    continue
                wanted.add(node.module)
                wanted |= {f"{node.module}.{alias.name}" for alias in node.names}
            elif isinstance(node, ast.Call) and called(node) in IMPORTERS:
                first = node.args[0] if node.args else None
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    wanted.add(first.value)
                else:
                    HIDDEN.append(f"{name}: an import by a computed name")
        found[name] = wanted
    return found


IMPORTS = read_imports()


def is_module(dotted: str) -> bool:
    """Is `journey_walker.x.y` a module or package of ours (not a name inside one)?"""
    rel = ROOT.joinpath(*dotted.split(".")[1:])
    return rel.is_dir() or rel.with_suffix(".py").exists()


def parts_used(module: str) -> set[str]:
    """The parts `module` uses: ours by their part, the core's as "core.<part>"."""
    used = set()
    for name in IMPORTS[module]:
        bits = name.split(".")
        if bits[0] == CORE and len(bits) > 1:
            used.add(f"core.{bits[1]}")
        elif bits[0] == PACKAGE:
            if len(bits) == 1:
                used.add("__init__")
            elif is_module(name):
                used.add(part_of(".".join(bits[1:])))
    return used


def test_every_import_is_written_out_so_these_rules_can_read_it() -> None:
    """A relative import (`from . import x`) or `import_module(name)` would walk straight
    past every rule below. (uiautomator2 is imported by name, written out.)"""
    assert HIDDEN == []


def test_every_part_has_a_rule() -> None:
    parts = {part_of(m) for m in IMPORTS}
    assert parts == set(ALLOWED), sorted(parts ^ set(ALLOWED))


def test_every_part_imports_only_what_it_is_allowed() -> None:
    wrong = []
    for module in sorted(IMPORTS):
        part = part_of(module)
        extra = parts_used(module) - ALLOWED[part] - {part}
        if extra:
            wrong.append(f"{module} uses {sorted(extra)}")
    assert not wrong, "\n".join(wrong)


def test_the_explorer_knows_the_phone_by_its_interface_only() -> None:
    """It is handed a `Device` and gets plain data back; no platform's adapter, nor the
    parsers of a platform's own output, is ever imported by it."""
    for module in IMPORTS:
        if part_of(module) == "explore":
            assert not parts_used(module) & {"device.android", "device.ios"}, module


def test_android_and_ios_adapters_do_not_know_each_other() -> None:
    for module in IMPORTS:
        if part_of(module) == "device.android":
            assert "device.ios" not in parts_used(module), module
        if part_of(module) == "device.ios":
            assert "device.android" not in parts_used(module), module


def test_only_the_composition_root_picks_an_adapter() -> None:
    """Only `walk`, `doctor` and `listen` reach a platform's adapter; everything else is
    handed one."""
    users = {m for m in IMPORTS if parts_used(m) & {"device.android", "device.ios"}
             and not part_of(m).startswith("device.")}
    assert users == {"walk", "doctor", "listen"}, users


def test_the_guard_stands_alone_with_the_screen_types() -> None:
    """The safety guard is the part most likely to be used on its own: with the screen
    types and the platform profiles, and nothing more."""
    for module in IMPORTS:
        if part_of(module) == "safety":
            assert parts_used(module) <= {"safety", "core.screen", "core.platform"}, module


STARTS_PROGRAMS = ("subprocess", "pty", "multiprocessing", "asyncio.subprocess")
OS_STARTERS = ("system", "popen", "startfile", "fork", "forkpty")
OS_STARTER_FAMILIES = ("exec", "spawn", "posix_spawn")


def starts_a_program(name: str) -> bool:
    return name in OS_STARTERS or name.startswith(OS_STARTER_FAMILIES)


def program_starters() -> set[str]:
    """The modules that can start another program: by subprocess and its kin, or by one of
    os's own ways (os.system, os.popen, os.exec*, os.spawn*)."""
    found = {m for m, wanted in IMPORTS.items()
             if any(w == s or w.startswith(f"{s}.") for w in wanted for s in STARTS_PROGRAMS)
             or any(w.startswith("os.") and starts_a_program(w[3:]) for w in wanted)}
    for path in ROOT.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == "os" and starts_a_program(node.attr)):
                found.add(module_of(path))
    return found


def test_only_adapters_start_other_programs() -> None:
    """adb (and the optional screen helper, which talks to the device) are the only
    programs this package starts; the model is started by journey_core. `calls` only runs
    the command core hands it, in a process group of its own."""
    starters = program_starters()
    assert starters <= {"device.android.adb", "device.android.reader", "device.ios.simctl",
                        "device.ios.devicectl", "device.ios.caption", "calls"}, starters
    assert "device.android.adb" in starters        # the rule sees the ones that are there


def test_the_rule_about_starting_programs_knows_every_way() -> None:
    for name in ("system", "popen", "execv", "execvpe", "spawnl", "posix_spawnp", "fork"):
        assert starts_a_program(name), name
    for name in ("path", "environ", "replace", "getpid", "fspath"):
        assert not starts_a_program(name), name


INPUT_METHODS = ("tap", "long_press", "swipe", "type_text", "clear_text", "press_back",
                 "press_enter", "hide_keyboard")


def test_only_the_executor_touches_the_phone() -> None:
    """Explorer -> Executor -> Guard -> Device, and nothing else calls the device's input.
    Any call to an input method outside the executor (and the device adapters that
    implement them) fails here."""
    callers = set()
    for path in ROOT.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in INPUT_METHODS):
                callers.add(module_of(path))
    assert {m for m in callers if not m.startswith("device")} == {"explore.executor"}


def is_private(name: str) -> bool:
    return name.startswith("_") and not name.startswith("__")


def modules_named_in(tree: ast.Module) -> set[str]:
    """The local names a file gives to our own and the core's modules (`from
    journey_walker.explore import prompts`, `import journey_core.screen as screen`)."""
    named = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(PACKAGE):
            named |= {alias.asname or alias.name for alias in node.names
                      if is_module(f"{node.module}.{alias.name}")}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith(CORE):
            named |= {alias.asname or alias.name for alias in node.names
                      if alias.name.islower() and "_" not in alias.name[:1]}
        elif isinstance(node, ast.Import):
            named |= {alias.asname for alias in node.names
                      if alias.name.startswith((PACKAGE, CORE)) and alias.asname}
    return named


def test_no_file_reaches_into_another_files_private_names() -> None:
    """A name that starts with an underscore belongs to the file that defines it. Taking it
    from another file (`from journey_walker.x import _helper`, or `x._helper`) ties the two
    together where nothing says so: what is shared is made public, or moved."""
    reached = []
    for path in ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules = modules_named_in(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(
                    (PACKAGE, CORE)):
                reached += [f"{path.name}: {node.module}.{a.name}" for a in node.names
                            if is_private(a.name)]
            elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id in modules and is_private(node.attr)):
                reached.append(f"{path.name}: {node.value.id}.{node.attr}")
    assert reached == []


def test_the_rule_about_private_names_sees_a_module_by_its_local_name() -> None:
    tree = ast.parse("from journey_walker.explore import prompts\n"
                     "import journey_core.screen as screen\n"
                     "from journey_walker.safety.guard import Guard\n")
    assert modules_named_in(tree) == {"prompts", "screen"}


def test_the_package_needs_only_the_standard_library_and_journey_core() -> None:
    """uiautomator2 (the optional `fast` extra) is imported by name, only when present."""
    outside = set()
    for path in ROOT.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom)
                     and node.module and node.level == 0 else [])
            for name in names:
                top = name.split(".")[0]
                if top not in (PACKAGE, CORE) and top not in sys.stdlib_module_names:
                    outside.add(top)
    assert not outside, sorted(outside)


def test_every_folder_says_what_it_takes_gives_and_depends_on() -> None:
    for init in sorted(ROOT.rglob("__init__.py")):
        folder = init.parent
        if folder == ROOT:
            continue
        text = (folder / "README.md").read_text(encoding="utf-8")
        for row in ("**Takes in**", "**Gives back**", "**Depends on**"):
            assert row in text, f"{folder.relative_to(ROOT)}/README.md lacks {row}"
