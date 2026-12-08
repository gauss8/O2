"""The gate log: every hit any gate reports, appended to one file, so rules can be shown to earn their keep.

Usage, from the repo root:
    python tools/gatelog.py            tally: each rule id, how often it fired, from where, and when last
    python tools/gatelog.py --path     print where the log is kept

The log is JSON lines in the git common directory (shared by every worktree, never committed): one object
per hit with the time, the source (check, commit-msg, a hook), the rule id, the path and line, and the agent
tool that was running if the O2_AGENT environment variable names one.

Gates call `record()`. It never raises: a gate's verdict must not depend on whether its hit was logged.
A rule that has never fired is not proven useless; models may simply be following it. The tally is a lead
for Tyler's ruling on a rule, never a verdict.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "o2-gate-hits.jsonl"


def log_path() -> Path:
    """Where the log lives: the git common directory, so worktrees share it."""
    done = subprocess.run(
        ["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return (ROOT / done.stdout.strip() / NAME).resolve()


def record(source: str, hits: list) -> None:
    """Append one line per hit. `hits` are objects with rule, path, line and message. Never raises."""
    if not hits:
        return
    try:
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        agent = os.environ.get("O2_AGENT", "")
        shared = {"at": stamp, "source": source, "agent": agent}
        lines = [json.dumps({**shared, "rule": hit.rule, "path": hit.path, "line": hit.line}) for hit in hits]
        with log_path().open("a", encoding="utf-8") as log:
            log.write("\n".join(lines) + "\n")
    except Exception as error:  # noqa: BLE001 - logging must never change a gate's verdict
        print(f"gatelog: the hits were not recorded ({type(error).__name__}: {error})", file=sys.stderr)


def tally() -> int:
    path = log_path()
    if not path.exists():
        print("no gate has fired yet")
        return 0
    fires: Counter[str] = Counter()
    sources: dict[str, Counter[str]] = {}
    last: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        rule = entry["rule"]
        fires[rule] += 1
        sources.setdefault(rule, Counter())[entry["source"]] += 1
        last[rule] = entry["at"]
    for rule, count in fires.most_common():
        where = ", ".join(f"{source} {number}" for source, number in sources[rule].most_common())
        print(f"{rule:22} {count:5}  last {last[rule][:10]}  ({where})")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--path"]:
        print(log_path())
        sys.exit(0)
    sys.exit(tally())
