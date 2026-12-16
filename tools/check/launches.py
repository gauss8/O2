"""Check that every program a tool starts is started through tools/check/launch.py, the one way that opens no
console window on Windows.

A start written straight to `subprocess` gets none of what launch.py gives, and on the dev's Windows PC a console
window flashes up for it whenever its tool runs with no console of its own. So each `.py` file git tracks or would
track under tools/, its tests among them, and each `.pyw` file there, whatever the case of its suffix, is read
as Python, and a hit is:

- `subprocess.run`, `Popen`, `call`, `check_call`, `check_output`, `getoutput` or `getstatusoutput`, named through
  any name an import of `subprocess` bound in any scope (`from launch import subprocess` among them), or through
  the `subprocess` attribute of a module an import names, as `launch.subprocess.run` or
  `tools.check.launch.subprocess.run`, called or not: a launcher kept
  under another name, or the module under a name assigned it (`sp = subprocess`), is still that launcher. A
  stand-in's attribute, as a test's `fake.subprocess.run`, is not;
- the same names, or `*`, taken by `from subprocess import`;
- `os.system`, `os.popen`, `os.startfile`, or an `os.spawn…`, `os.exec…` or `os.posix_spawn…` function, through
  a name or an imported name's attribute as above, or taken by `from os import`.

A type an annotation names, as `process: subprocess.Popen` does, is no start, unless a call in the annotation
holds it. launch.py itself is the one file not read. A file that does not parse is a hit of its own, since what it
starts cannot be read. What a string names is not read: a launcher reached by `getattr` or `importlib` is not seen,
nor a program started by another module, such as `asyncio` or `multiprocessing`, which no tool imports.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from core import Hit, check, files, read

SHARED = "tools/check/launch.py"
LAUNCHERS = {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}
OS_LAUNCHERS = {"system", "popen", "startfile"}
OS_FAMILIES = ("spawn", "exec", "posix_spawn")


def _os_launcher(name: str) -> bool:
    return name in OS_LAUNCHERS or name.startswith(OS_FAMILIES)


@check(
    "one-launch",
    rule=f"A tool under tools/ starts a program only through {SHARED}'s `run()` or `start()`, never by `subprocess` "
    "or `os` directly: on Windows that one way passes CREATE_NO_WINDOW, and any other start opens a console window "
    "on the dev's screen whenever its tool has no console of its own.",
)
def launches() -> Iterable[Hit]:
    for path in files():
        if path.startswith("tools/") and path.lower().endswith((".py", ".pyw")) and path != SHARED:
            yield from hits(path, read(path))


def hits(path: str, text: str) -> list[Hit]:
    """Each start in the Python `text` of `path` that does not go through the shared way."""
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        why = f"does not parse, so what it starts cannot be read: {error.msg}"
        return [Hit("one-launch", path, error.lineno or 0, why)]
    # Every module each name is bound to anywhere in the file: a name one scope binds to `subprocess` and another
    # to something else is read as both.
    modules: dict[str, set[str]] = {}
    # Each module an import names, by the dotted name the file uses for it: `launch`, and for `import
    # tools.check.launch` each of `tools`, `tools.check` and `tools.check.launch`. Its `subprocess` or `os`
    # attribute is the standard library's.
    imported: set[str] = set()
    found: list[Hit] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if isinstance(node, ast.Import) and not alias.asname:
                    parts = alias.name.split(".")
                    imported.update(".".join(parts[:end]) for end in range(1, len(parts) + 1))
                else:
                    imported.add(bound)
                # `import subprocess`, `import os.path`, which binds `os`, and `from launch import subprocess`,
                # which is the same module.
                module = alias.name.split(".")[0] if isinstance(node, ast.Import) and not alias.asname else alias.name
                if module in ("subprocess", "os"):
                    modules.setdefault(bound, set()).add(module)
        if isinstance(node, ast.ImportFrom) and node.module in ("subprocess", "os"):
            for alias in node.names:
                taken = alias.name == "*" or (
                    alias.name in LAUNCHERS if node.module == "subprocess" else _os_launcher(alias.name)
                )
                if taken:
                    found.append(Hit("one-launch", path, node.lineno, f"`from {node.module} import {alias.name}`"))
    # A name assigned one of those modules, as `sp = subprocess`, `sp = launch.subprocess` or `sp: ModuleType =
    # subprocess` assigns it, is that module too, through any chain of such assignments.
    while True:
        added = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets = [node.target]
            else:
                continue
            held = _module(node.value, modules, imported)
            for target in targets:
                if held and isinstance(target, ast.Name) and not held <= modules.get(target.id, set()):
                    modules.setdefault(target.id, set()).update(held)
                    added = True
        if not added:
            break
    typed = _typed(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute) or id(node) in typed:
            continue
        held = _module(node.value, modules, imported)
        if not held:
            continue
        named = ast.unparse(node.value)
        if ("subprocess" in held and node.attr in LAUNCHERS) or ("os" in held and _os_launcher(node.attr)):
            found.append(Hit("one-launch", path, node.lineno, f"`{named}.{node.attr}`"))
    return sorted(found, key=lambda hit: hit.line)


def _module(node: ast.expr, modules: dict[str, set[str]], imported: set[str]) -> set[str]:
    """Which of `subprocess` and `os` the expression `node` is: a name bound to one, or the `subprocess` or `os`
    attribute of a module an import names, as `launch.subprocess` and `tools.check.launch.subprocess` are. A
    stand-in's attribute, as a test's `fake.subprocess` or `fixtures.fake.subprocess`, is neither."""
    if isinstance(node, ast.Name):
        return modules.get(node.id, set())
    if isinstance(node, ast.Attribute) and node.attr in ("subprocess", "os") and ast.unparse(node.value) in imported:
        return {node.attr}
    return set()


def _typed(tree: ast.AST) -> set[int]:
    """The ids of the nodes that name a type in an annotation, as `subprocess.Popen` does in `process:
    subprocess.Popen`: of an argument, of a function's return, of an annotated assignment. A call written inside
    an annotation runs when the annotation is read, so nothing under a call is among them."""
    notes: list[ast.expr | None] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            notes.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            notes.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            notes.append(node.annotation)
    typed: set[int] = set()
    for note in filter(None, notes):
        called = {id(part) for call in ast.walk(note) if isinstance(call, ast.Call) for part in ast.walk(call)}
        typed |= {id(part) for part in ast.walk(note) if id(part) not in called}
    return typed
