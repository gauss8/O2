"""Check that every harness tool says what it is for and is listed where a model will look.

A tool nobody knows to run is dead weight, and a tool with no usage text gets run wrong. Each script under
tools/ opens with a docstring (its manual) and is named in tools/AGENTS.md (when to run it).
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from core import Hit, check, files, read

LISTING = "tools/AGENTS.md"


@check(
    "tool-listed",
    rule=f"A tool opens with a docstring that gives its usage, and {LISTING} names it and says when to run it.",
)
def listed() -> Iterable[Hit]:
    present = files()
    listing = read(LISTING) if LISTING in present else ""
    if not listing:
        yield Hit("tool-listed", LISTING, 0, "missing: it says when to run each tool")
    for path in present:
        if not path.startswith("tools/"):
            continue
        parts = path.split("/")
        if path.endswith(".py"):
            try:
                documented = ast.get_docstring(ast.parse(read(path))) is not None
            except SyntaxError as error:
                yield Hit("tool-listed", path, error.lineno or 0, f"does not parse: {error.msg}")
                continue
            if not documented:
                yield Hit("tool-listed", path, 1, "no docstring at the top: it is the tool's manual")
        elif parts[1] == "hooks" and "#" not in "".join(read(path).splitlines()[1:3]):
            yield Hit("tool-listed", path, 2, "no comment under the first line saying what the hook does")
        # A package is listed once, by its folder; a top-level script or a hook by its own name.
        name = f"{parts[1]}/" if len(parts) > 2 and parts[1] != "hooks" else parts[-1]
        if listing and f"`{name}`" not in listing and (path.endswith(".py") or parts[1] == "hooks"):
            yield Hit("tool-listed", path, 0, f"`{name}` is not named in {LISTING}")
