"""Check that no token or private key is in the tree, or in a commit that no remote holds yet.

The repository is public, and a pushed secret cannot be taken back: it has to be revoked. So the scan runs
before the push, over two things:

- every file git tracks or would track, as it stands;
- every line added by a commit reachable from HEAD that no remote-tracking branch holds. A secret added in
  one commit and removed in the next is still pushed, so the lines are read commit by commit.

verify runs this with the other checks and the pre-push hook runs verify, and that hook only lets HEAD be
pushed, so every commit a push can send has been read. A git-ignored file is never opened.

What it knows is the fixed shape of the tokens below. It does not guess at a password or a random string,
and a hit never prints the text it matched.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable

from core import ROOT, Hit, check, files

# What a hit calls the match, and the shape that gives it away.
SHAPES: list[tuple[str, re.Pattern[str]]] = [
    ("a private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY")),
    ("a GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    ("an Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{24,}")),
    ("an OpenAI key", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{40,}")),
    ("a Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("a crates.io token", re.compile(r"\bcio[A-Za-z0-9]{32}\b")),
    ("an AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a Slack token", re.compile(r"\bxox[abeprs]-[A-Za-z0-9-]{10,}")),
]
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
# A file with a NUL in its first bytes is binary, as git itself decides it.
BINARY_PROBE = 8000


def kind(line: str) -> str | None:
    """What secret a line of text looks like it holds, or None."""
    return next((name for name, shape in SHAPES if shape.search(line)), None)


def unpushed_log() -> str:
    """The patch of every commit reachable from HEAD that no remote holds, one NUL-led short hash each."""
    done = subprocess.run(
        [
            "git", "log", "-p", "-U0", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames",
            "--diff-merges=remerge", "--format=%x00%h", "HEAD", "--not", "--remotes",
        ],  # fmt: skip
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    # No commit yet: there is no history to read.
    return done.stdout if done.returncode == 0 else ""


def added_lines(log: str) -> Iterable[tuple[str, str, int, str]]:
    """Each line a commit in the log adds, as (short hash, path, line number in that commit, text).

    The hunk header says how many lines it removes and adds, and they are counted off, so an added line that
    happens to read like a diff header is still taken as text.
    """
    sha = path = ""
    number = removed = added = 0
    for text in log.split("\n"):
        if text.startswith("\\"):
            continue  # "\ No newline at end of file"
        if removed and text.startswith("-"):
            removed -= 1
        elif added and text.startswith("+"):
            yield sha, path, number, text[1:]
            number += 1
            added -= 1
        elif text.startswith("\0"):
            sha, removed, added = text[1:], 0, 0
        elif text.startswith("+++ "):
            path = text[4:].strip('"').removeprefix("b/")
        elif hunk := HUNK.match(text):
            removed = int(hunk[1]) if hunk[1] is not None else 1
            number = int(hunk[2])
            added = int(hunk[3]) if hunk[3] is not None else 1


@check(
    "secret",
    rule=(
        "No token or private key is in a file git would track, or in a commit no remote holds yet: the "
        "repository is public, and a pushed secret can only be revoked, never taken back."
    ),
)
def secrets() -> Iterable[Hit]:
    for path in files():
        data = (ROOT / path).read_bytes()
        if b"\0" in data[:BINARY_PROBE]:
            continue
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            found = kind(line)
            if found:
                yield Hit("secret", path, number, f"looks like {found}: take it out, and revoke it if it is real")
    for sha, path, number, line in added_lines(unpushed_log()):
        found = kind(line)
        if found:
            message = (
                f"commit {sha} adds what looks like {found}: a later commit does not take it out of what is "
                "pushed. Revoke it if it is real; rewriting the commit is Tyler's call"
            )
            yield Hit("secret", path, number, message)
