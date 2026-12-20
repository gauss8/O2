"""The harness checks: every rule a script can hold, behind one registry.

Usage, from the repo root:
    python tools/check                  run every check over the whole tree; exit 1 on any hit
    python tools/check --push           run the checks that run at a push alone (the pre-push hook)
    python tools/check --subject FILE   check one commit message file (the commit-msg hook)
    python tools/check --handover FILE  check one lead's hand-over against its template, before a fresh lead starts
    python tools/check --list           print every rule id, what enforces it, and the rule

The first form never touches the network, so verify never does. A check that has to ask origin or GitHub is
marked `at_push` and runs under --push alone, and so is the one that reads the review stamp, which is issued
after focused checks. Each reads, and changes nothing.

A hit prints as `path:line  message`, grouped under its rule id, followed by `rule:` and the sentence that
states the rule, which the check itself carries. Fix the code, or, if the code is right, fix the check and
say so in the report; a gate has no exceptions and no allow list.

Every run that checks, with a hit or with none, leaves a record in the gate log (tools/gatelog.py) that
names the rules it ran, and every hit is appended there with that run's id. A failure to log never changes
the verdict.
Exit codes: 0 clean, 1 hits, 2 the checker itself failed.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

import briefs  # noqa: E402, F401
import comments  # noqa: E402, F401
import commits  # noqa: E402
import core  # noqa: E402
import cratedeps  # noqa: E402, F401
import cratelist  # noqa: E402, F401
import gatelog  # noqa: E402
import glossary  # noqa: E402, F401
import handover  # noqa: E402
import instructions  # noqa: E402, F401
import launches  # noqa: E402, F401
import layout  # noqa: E402, F401
import leaks  # noqa: E402, F401
import lintrows  # noqa: E402, F401
import prose  # noqa: E402, F401
import report as build_report  # noqa: E402, F401 - `report` is this module's printer
import reviewed  # noqa: E402, F401
import skills  # noqa: E402, F401
import toolsdoc  # noqa: E402, F401

import docs  # noqa: E402, F401


def report(hits: list[core.Hit], run: gatelog.Run) -> int:
    """Print hits grouped by rule, each group ending with its rule; log them, and return the exit code."""
    for rule in sorted({hit.rule for hit in hits}):
        print(f"[{rule}]")
        for hit in sorted((hit for hit in hits if hit.rule == rule), key=lambda hit: (hit.path, hit.line)):
            where = f"{hit.path}:{hit.line}" if hit.line else hit.path
            print(f"  {where}  {hit.message}" if where else f"  {hit.message}")
        print(f"  rule: {core.RULES[rule]}")
    run.hits(hits)
    if hits:
        print(f"\n{len(hits)} hit(s). Fix the line; if the line is right, the check is wrong: fix it and say so.")
    return 1 if hits else 0


def checked(source: str, rules: list[str], find: Callable[[], list[core.Hit]]) -> int:
    """Run `find` as one run of `rules`: report its hits, leave the run's record, and return the exit code."""
    run = gatelog.Run("check", source)
    try:
        hits = find()
    except BaseException:
        run.end(gatelog.UNFINISHED, rules=rules)
        raise
    code = report(hits, run)
    run.end("fail" if hits else "pass", rules=rules, hits=len(hits))
    return code


def main(argv: list[str]) -> int:
    if argv[:1] == ["--list"]:
        for rule in sorted(core.OWNERS):
            when = ", at a push" if rule in core.AT_PUSH else ""
            print(f"{rule:20} {core.OWNERS[rule].__module__}.py{when}\n    {core.RULES[rule]}")
        for rule, home in sorted(core.EXTERNAL.items()):
            print(f"{rule:20} verify\n    {home}")
        return 0
    if argv[:1] == ["--subject"] and len(argv) == 2:
        lines = Path(argv[1]).read_text(encoding="utf-8").splitlines()
        # What commits.message_hits holds a subject to: the second only on an issue's branch.
        rules = ["commit-subject"] + (["commit-issue"] if commits.current_issue() is not None else [])
        return checked("commit-msg", rules, lambda: commits.message_hits(lines[0] if lines else ""))
    if argv[:1] == ["--handover"] and len(argv) == 2:
        code = checked("", [handover.RULE], lambda: handover.hits(argv[1]))
        if code == 0:
            print(f"hand-over: every slot of {handover.TEMPLATE} is there and filled")
        return code
    at_push = argv == ["--push"]
    if argv and not at_push:
        print(__doc__)
        return 2
    owners = {rule: function for rule, function in core.OWNERS.items() if (rule in core.AT_PUSH) == at_push}

    def find() -> list[core.Hit]:
        return [hit for function in dict.fromkeys(owners.values()) for hit in function()]

    code = checked("pre-push" if at_push else "", sorted(owners), find)
    if code == 0:
        print(f"{'push' if at_push else 'harness'} checks: {len(owners)} rules, no hits")
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as error:  # noqa: BLE001 - a crash must exit 2, never look like a pass or a hit
        print(f"tools/check failed: {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(2)
