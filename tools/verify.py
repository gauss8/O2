"""verify: the one check. If it passes, the tree is fit to push; nothing else decides that.

Usage, from the repo root:
    python tools/verify.py      run every step in order; stop at the first that fails

The steps, each a gate with no exceptions:
    pins      every tool is installed and at its pinned version (tools/pins.py)
    tools     the harness's own Python is lint-clean (ruff)
    fmt       cargo fmt --check
    clippy    cargo clippy, every target, warnings as errors
    test      cargo nextest, then the doc tests nextest does not run
    deps      cargo deny check
    harness   every harness rule over the whole tree (tools/check)

Nothing is piped and nothing is filtered: a step's own output is what you read. The pre-push hook runs this
script, so a push carries only a tree that passed. Exit code: 0 passed, otherwise the failing step's code.

Not here yet, and added with the code they check: the shader build, the host-and-shader layout step, the GPU
tests under the validation layer, and each kernel against its CPU reference.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pins  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable

STEPS: list[tuple[str, list[list[str]]]] = [
    ("tools", [[PYTHON, "-m", "ruff", "check", "tools"]]),
    ("fmt", [["cargo", "fmt", "--all", "--check"]]),
    ("clippy", [["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"]]),
    (
        "test",
        [
            ["cargo", "nextest", "run", "--workspace", "--locked"],
            ["cargo", "test", "--doc", "--workspace", "--locked"],
        ],
    ),
    ("deps", [["cargo", "deny", "check"]]),
    ("harness", [[PYTHON, "tools/check"]]),
]


def main() -> int:
    print("== pins", flush=True)
    problems = pins.faults()
    if problems:
        for problem in problems:
            print(f"!! {problem}")
        print("FAILED: pins")
        return 1
    env = pins.environment()
    for name, commands in STEPS:
        print(f"== {name}", flush=True)
        for command in commands:
            code = subprocess.run(pins.resolved(command, env), cwd=ROOT, env=env).returncode
            if code != 0:
                print(f"FAILED: {name} (exit {code}): {' '.join(command)}")
                return code
    print("== verify passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
