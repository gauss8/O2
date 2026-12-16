"""Tool pins: is every tool verify needs installed, and at the version this repo is pinned to?

Usage, from the repo root:
    python tools/pins.py        print one line per tool; exit 1 if any is missing or off its pin

tools/pins.toml holds the pins and each tool's install line; rust-toolchain.toml holds the Rust version.
verify.py runs this first, so a wrong tool fails as "wrong tool", not as a confusing failure three steps on.

`environment()` is also the environment every harness script runs its subprocesses in: the user's own, with
the folders rustup and the Vulkan SDK install into added, because a shell opened before they were installed
does not have them on PATH yet.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent / "check")]

import launch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def environment() -> dict[str, str]:
    """The process environment, with cargo's and the Vulkan SDK's bin folders on PATH."""
    env = dict(os.environ)
    extra = [Path.home() / ".cargo" / "bin"]
    sdk = env.get("VULKAN_SDK") or _machine_variable("VULKAN_SDK")
    if sdk:
        env["VULKAN_SDK"] = sdk
        extra.append(Path(sdk) / "Bin")
    present = [str(folder) for folder in extra if folder.is_dir()]
    env["PATH"] = os.pathsep.join([*present, env.get("PATH", "")])
    return env


def _machine_variable(name: str) -> str | None:
    """A machine-wide environment variable set after this shell started (Windows only)."""
    if sys.platform != "win32":
        return None
    import winreg

    key = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
            return str(winreg.QueryValueEx(handle, name)[0])
    except OSError:
        return None


def resolved(command: list[str], env: dict[str, str]) -> list[str]:
    """The command with its program as a full path, found on env's PATH.

    Windows looks a program up on the calling process's PATH, not the PATH handed to the child, so a tool
    that `environment()` added would not be found by name.
    """
    if command[0] == "python":
        return [sys.executable, *command[1:]]
    return [shutil.which(command[0], path=env["PATH"]) or command[0], *command[1:]]


def version_output(command: list[str], env: dict[str, str]) -> str | None:
    """What a version command prints, or None if the tool cannot be run."""
    try:
        done = launch.run(resolved(command, env), cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (done.stdout + done.stderr).strip() if done.returncode == 0 else None


def at_pin(version: str, output: str) -> bool:
    """Whether `output` names `version` whole: no digit or dot before it, and after it no digit, no dot and digit,
    and no hyphen and letter, so that a pin of 1.14.1 is not met by 1.14.10, 11.14.1 or the prerelease 1.14.1-rc.1,
    nor 2026.17 by 2026.170. slangc's `2026.17-25-g…`, the commits since its release tag, still meets its pin."""
    return re.search(rf"(?<![\d.]){re.escape(version)}(?!\.?\d|-[A-Za-z])", output) is not None


def faults() -> list[str]:
    """One line per tool that is missing or off its pin; prints a line per tool that is right."""
    env = environment()
    found: list[str] = []
    rust = tomllib.loads((ROOT / "rust-toolchain.toml").read_text(encoding="utf-8"))["toolchain"]["channel"]
    install = "winget install --id Rustlang.Rustup -e   (cargo then installs the version in rust-toolchain.toml)"
    rows = {"rustc": {"command": ["rustc", "--version"], "version": rust, "install": install}}
    rows.update(tomllib.loads((ROOT / "tools" / "pins.toml").read_text(encoding="utf-8")))
    for name, row in rows.items():
        output = version_output(row["command"], env)
        if output is None:
            found.append(f"{name}: not found. Install: {row['install']}")
        elif not at_pin(row["version"], output):
            first = output.splitlines()[0] if output else "(no output)"
            found.append(f"{name}: pinned to {row['version']}, found '{first}'. Install: {row['install']}")
        else:
            print(f"  {name} {row['version']}")
    return found


if __name__ == "__main__":
    problems = faults()
    for problem in problems:
        print(f"!! {problem}")
    sys.exit(1 if problems else 0)
