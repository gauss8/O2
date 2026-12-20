"""Shared parts of the gate package: the Hit record, the file listing, the registry and rule homes.

A check is a function registered under the rule id it enforces. It returns Hits and prints nothing;
`__main__.py` prints, logs and sets the exit code.

A rule is stated once, where it is enforced: `@check(id, rule=...)` takes the sentence that states the rule,
and Python refuses a check written without one. A hit prints that sentence, so no prose file repeats it.

A check that verify cannot run is registered with `at_push=True`: one that needs the network, which verify
never does, or one that reads the review stamp, which is written after focused checks. The pre-push hook
runs them, through `python tools/check --push`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import launch

ROOT = Path(__file__).resolve().parents[2]

# Rule ids that verify holds outside this package: its other steps, and its own refusal of an agent's full run.
# Each is stated by the rows of the file named here, a reason beside each row, and the step's own output is what a
# hit prints. `--list` shows them beside this package's.
EXTERNAL = {
    "unsafe-code": "Cargo.toml [workspace.lints.rust], through cargo clippy",
    "lints": "Cargo.toml [workspace.lints] and clippy.toml, through cargo clippy -D warnings",
    "doc-lints": "Cargo.toml [workspace.lints.rustdoc], through cargo doc",
    "fmt": "rustfmt's defaults, through cargo fmt --check",
    "deps": "deny.toml, through cargo deny check",
    "full-at-push": "tools/verify.py, its refuse() and the guard in main(): an agent's full run is pre-push's",
    "unused-deps": "tools/verify.py, its shear step's row, through cargo shear --deny-warnings",
    "tool-lint": "ruff.toml, through ruff check tools",
    "tool-pins": "tools/pins.toml and rust-toolchain.toml, through tools/pins.py",
}


@dataclass(frozen=True)
class Hit:
    """One place a rule is broken. `path` is repo-relative; `line` is 0 when the hit is about a whole file."""

    rule: str
    path: str
    line: int
    message: str


Check = Callable[[], Iterable[Hit]]
OWNERS: dict[str, Check] = {}
# Each rule id's one statement: the sentence a hit prints.
RULES: dict[str, str] = {}
# The rule ids checked at a push and nowhere else.
AT_PUSH: set[str] = set()


def check(rule_id: str, *, rule: str, at_push: bool = False) -> Callable[[Check], Check]:
    """Register a function as the enforcer of a rule id. `rule` is the sentence that states the rule.

    `at_push` marks a check that verify cannot run, as the module's docstring has it: it runs at a push alone.
    """
    if rule_id in OWNERS or rule_id in EXTERNAL:
        raise ValueError(f"rule id {rule_id!r} already has an enforcer")
    if not rule.strip():
        raise ValueError(f"rule id {rule_id!r} has an empty rule: state it in one sentence")

    def register(function: Check) -> Check:
        OWNERS[rule_id] = function
        RULES[rule_id] = rule
        if at_push:
            AT_PUSH.add(rule_id)
        return function

    return register


def git(*args: str) -> str:
    """Run a read-only git command in the repo and return its stdout; raise if git fails."""
    done = launch.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
    return done.stdout


def files() -> list[str]:
    """Every file git tracks or would track: tracked plus untracked-and-not-ignored, as posix paths."""
    listed = git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")
    return sorted({path for path in listed if path and (ROOT / path).is_file()})


def read(path: str) -> str:
    """The text of a repo file."""
    return (ROOT / path).read_text(encoding="utf-8")


def instruction_files() -> list[str]:
    """Every AGENTS.md, root first."""
    found = [path for path in files() if Path(path).name == "AGENTS.md"]
    return sorted(found, key=lambda path: (path.count("/"), path))


def prose_files() -> list[str]:
    """The prose a session loads: instruction files, skills and Claude Code's agent definitions."""
    skills = [path for path in files() if path.startswith(".agents/skills/") and path.endswith("/SKILL.md")]
    agents = [path for path in files() if path.startswith(".claude/agents/") and path.endswith(".md")]
    return instruction_files() + skills + agents
