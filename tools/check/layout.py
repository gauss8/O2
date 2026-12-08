"""Check that the repository keeps its shape: what sits at the top level, and where a doc goes.

A file with no agreed place is how a tree drifts: a second notes folder, a report beside the code, a design
with a date that nobody keeps current. The top level is a closed list, and `docs/` holds three kinds of
file, each in its own folder under its own shape of name. Working output and private notes go in `local/`,
which git ignores, so nothing there is ever listed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from core import Hit, check, files

# The top level, each entry with what it is for. A row is added on Tyler's word.
TOP = {
    ".agents": "the skills' source, and Codex's and Antigravity's own assets",
    ".cargo": "cargo's own config",
    ".claude": "Claude Code's own assets",
    ".codex": "Codex's own assets",
    ".gitattributes": "line endings",
    ".github": "the issue template",
    ".gitignore": "what is never tracked",
    "AGENTS.md": "the root instruction file",
    "CLAUDE.md": "its bridge for Claude Code",
    "Cargo.lock": "the locked dependency tree",
    "Cargo.toml": "the workspace and its lints",
    "LICENSE": "the licence",
    "README.md": "what the repository is",
    "clippy.toml": "clippy's ban tables",
    "crates": "the engine",
    "deny.toml": "cargo-deny's rows",
    "docs": "design, decisions and research",
    "harness": "the neutral sources each tool's files are generated from",
    "ruff.toml": "the lint rows for tools/",
    "rust-toolchain.toml": "the Rust pin",
    "sgconfig.yml": "ast-grep's config",
    "tools": "the harness's Python",
}

DATE = r"\d{4}-\d{2}-\d{2}"
TOPIC = r"[a-z0-9]+(?:-[a-z0-9]+)*"
# Each folder under docs/, the shape of a file name there, and that shape in words.
DOCS = {
    "docs/design": (rf"(?!{DATE}){TOPIC}\.md", "a topic and no date, as in harness.md: a design is kept current"),
    "docs/decisions": (rf"{DATE}\.md", "the day and nothing else, as in 2026-12-07.md"),
    "docs/research": (rf"{DATE}-{TOPIC}\.md", "the date and then the topic: a study is a snapshot"),
    "docs/research/archive": (rf"{DATE}-{TOPIC}\.md", "the name the study had in docs/research/"),
}


@check(
    "repo-layout",
    rule=(
        "The top level holds only the entries tools/check/layout.py lists, and a doc is one of three kinds: "
        "docs/design/ for how things are, named by topic; docs/decisions/ for Tyler's rulings, one file a day; "
        "docs/research/ for a dated study, a superseded one in its archive/. Working output goes in local/."
    ),
)
def placed() -> Iterable[Hit]:
    strays: set[str] = set()
    for path in files():
        top = path.split("/", 1)[0]
        if top not in TOP:
            if top not in strays:
                strays.add(top)
                yield Hit("repo-layout", top, 0, "not part of the top level: move it, or put it in local/")
        elif top == "docs":
            folder, _, name = path.rpartition("/")
            if folder not in DOCS:
                yield Hit("repo-layout", path, 0, f"docs/ has no such folder: a doc goes in {', '.join(DOCS)}")
            elif not re.fullmatch(DOCS[folder][0], name):
                yield Hit("repo-layout", path, 0, f"a file in {folder}/ is named for {DOCS[folder][1]}")
