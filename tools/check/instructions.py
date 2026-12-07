"""Checks over the instruction files: bridges, the root index, and size.

Claude Code reads CLAUDE.md, Codex and Antigravity read AGENTS.md, and only Claude loads a subfolder's file
by itself. So every AGENTS.md needs a CLAUDE.md beside it that imports it, and a row in the root file's index
that the other two tools are told to follow.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from core import ROOT, Hit, check, files, instruction_files, read

BRIDGE = "@AGENTS.md"
# Antigravity truncates an instruction file past this many bytes.
MAX_BYTES = 24_000


@check(
    "instruction-bridge",
    rule=(
        "A folder with rules of its own has an AGENTS.md, a row under Folder rules in the root AGENTS.md, and a "
        "CLAUDE.md beside it that is exactly @AGENTS.md. Only the root CLAUDE.md may add lines below its import. "
        "There is no GEMINI.md: Antigravity would load it as well."
    ),
)
def bridges() -> Iterable[Hit]:
    listed = files()
    agents = instruction_files()
    root_text = read("AGENTS.md") if "AGENTS.md" in agents else ""
    if not root_text:
        yield Hit("instruction-bridge", "AGENTS.md", 0, "the root AGENTS.md is missing")

    for path in agents:
        folder = Path(path).parent
        bridge = (folder / "CLAUDE.md").as_posix()
        if bridge not in listed:
            yield Hit("instruction-bridge", path, 0, f"no {bridge} beside it; it holds the one line {BRIDGE}")
            continue
        lines = read(bridge).splitlines()
        if not lines or lines[0].strip() != BRIDGE:
            yield Hit("instruction-bridge", bridge, 1, f"its first line is not {BRIDGE}")
        elif path != "AGENTS.md" and [line for line in lines[1:] if line.strip()]:
            message = f"a folder's CLAUDE.md holds only {BRIDGE}; the rule goes in AGENTS.md"
            yield Hit("instruction-bridge", bridge, 2, message)
        if path != "AGENTS.md" and f"`{path}`" not in root_text:
            yield Hit("instruction-bridge", path, 0, "no row in the root AGENTS.md index (Folder rules) names it")

    for path in listed:
        name = Path(path).name
        if name == "CLAUDE.md" and (Path(path).parent / "AGENTS.md").as_posix() not in agents:
            yield Hit("instruction-bridge", path, 0, "a CLAUDE.md with no AGENTS.md beside it")
        if name == "GEMINI.md":
            yield Hit("instruction-bridge", path, 0, "Antigravity reads AGENTS.md; a GEMINI.md would load as well")


@check("instruction-size", rule=f"No instruction file passes {MAX_BYTES:,} bytes; Antigravity truncates a longer one.")
def sizes() -> Iterable[Hit]:
    for path in instruction_files():
        size = (ROOT / path).stat().st_size
        if size > MAX_BYTES:
            yield Hit("instruction-size", path, 0, f"{size} bytes; Antigravity truncates past {MAX_BYTES}")
