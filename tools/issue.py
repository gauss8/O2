"""issue: file a to-do on GitHub from a draft, and list the to-dos that can start.

Usage, from the repo root:
    python tools/issue.py --dry-run DRAFT   check the draft and print the gh call; nothing is filed
    python tools/issue.py DRAFT             check the draft, file it, then print what GitHub holds for it
    python tools/issue.py --ready           the open to-dos that nothing blocks and that wait on no ruling

A draft is a text file: four header lines, then every slot of .github/ISSUE_TEMPLATE/to-do.md under its
`## ` heading, in the template's order. The template owns the slots; this script reads them from it.

    Title: Shaders: compile every Slang module in verify
    Labels: harness
    Blocked by: #12, #14
    Parent: none

    ## What and why
    ...

`Blocked by` and `Parent` read `none` when there is nothing to name. An HTML comment in a slot is guidance
and is not sent. A draft is working output: keep it in local/ or outside the repo, never in a tracked file.

What is refused, each with its rule printed and the hit appended to the gate log (tools/gatelog.py):
    a header line that is missing, empty, given twice or not one of the four
    a label this repository does not have, or labels without exactly one of `harness` and `engine`
    a `Blocked by` or `Parent` number that is not an open issue here: a pull request, a closed issue, none
    a slot that is missing, out of order, empty, or still only the template's own text
    a line of the draft that the `secret` check (tools/check/leaks.py) would hit

The draft is checked whole before anything is sent, so a refused draft files nothing. Checking labels and
numbers reads from GitHub, and so does --dry-run. After filing, the issue is read back; a label or a
relation GitHub does not show is reported and sets the exit code.

Why not `gh issue create --template`: gh 2.106.0 takes that flag only at a prompt. Without a terminal it
refuses a call that has no body, and it refuses the flag beside a body.

Exit codes: 0 done; 1 the draft was refused, or GitHub does not show what was asked for; 2 usage, or gh
itself failed.
"""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import gatelog  # noqa: E402
import leaks  # noqa: E402
import pins  # noqa: E402
from core import Hit  # noqa: E402

ROOT = TOOLS.parent
TEMPLATE = ".github/ISSUE_TEMPLATE/to-do.md"
HEADER = ("Title", "Labels", "Blocked by", "Parent")
# Which of the repository's two halves a to-do belongs to: every to-do carries exactly one.
HALVES = ("harness", "engine")
READY = ["issue", "list", "--author", "@me", "--search", "-is:blocked -label:needs-dev"]
RULES = {
    "issue-draft": (
        f"A to-do is filed from a draft that gives a title, labels this repository has with exactly one of "
        f"{' and '.join(HALVES)} among them, what blocks it and its parent as open issues or `none`, and every "
        f"slot of {TEMPLATE} filled, in the template's order."
    ),
    "issue-secret": "No token or private key goes into an issue: an issue is public, and a posted secret "
    "can only be revoked, never taken back.",
}

COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
HEADING = re.compile(r"^## +(.+?)\s*$")
FENCE = re.compile(r"^\s*(?:```|~~~)")
BOX = re.compile(r"^\s*[-*] \[ \] \S", re.MULTILINE)
FILED = re.compile(r"/issues/(\d+)\s*$", re.MULTILINE)


class GhError(Exception):
    """gh could not be run, or failed at something that is not the draft's fault."""


@dataclass
class Draft:
    """A draft as read: what goes to GitHub, and every fault found in it."""

    path: str
    title: str = ""
    labels: list[str] = field(default_factory=list)
    blocked_by: list[int] = field(default_factory=list)
    parent: int | None = None
    body: str = ""
    hits: list[Hit] = field(default_factory=list)

    def fault(self, line: int, message: str, rule: str = "issue-draft") -> None:
        self.hits.append(Hit(rule, self.path, line, message))


def split(text: str) -> tuple[list[tuple[int, str]], list[tuple[str, int, str]]]:
    """The numbered lines above the first `## ` heading, then each heading with its line and the text under it.

    A heading inside a code fence is text.
    """
    above: list[tuple[int, str]] = []
    found: list[tuple[str, int, list[str]]] = []
    fenced = False
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
        heading = None if fenced else HEADING.match(line)
        if heading:
            found.append((heading[1], number, []))
        elif found:
            found[-1][2].append(line)
        else:
            above.append((number, line))
    return above, [(name, number, "\n".join(lines)) for name, number, lines in found]


def filled(text: str) -> str:
    """What a slot holds once its guidance comments are taken out."""
    return COMMENT.sub("", text).strip()


def template_slots() -> dict[str, str]:
    """Each slot of the template, in order, with the text the template itself puts there."""
    _, found = split((ROOT / TEMPLATE).read_text(encoding="utf-8"))
    return {name: filled(text) for name, _, text in found}


def numbers(value: str) -> list[int] | None:
    """The issue numbers in `#2, #5`; none for `none`; None if the value is neither."""
    if value.lower() == "none":
        return []
    parts = [part.strip() for part in value.split(",")]
    if not all(re.fullmatch(r"#?\d+", part) for part in parts):
        return None
    return [int(part.lstrip("#")) for part in parts]


def read_draft(path: str, text: str, slots: dict[str, str]) -> Draft:
    """Read a draft and find every fault that needs no network."""
    draft = Draft(path)
    above, found = split(text)

    values: dict[str, tuple[int, str]] = {}
    keys = {key.lower(): key for key in HEADER}
    for number, line in above:
        if not line.strip():
            continue
        name, colon, value = line.partition(":")
        key = keys.get(name.strip().lower())
        if not colon or key is None:
            draft.fault(number, f"not a header line: the header is `{'`, `'.join(HEADER)}`, each as `Name: value`")
        elif key in values:
            draft.fault(number, f"`{key}:` is given twice")
        else:
            values[key] = (number, value.strip())
    for key in HEADER:
        if key not in values:
            draft.fault(0, f"no `{key}:` line above the first slot")
        elif not values[key][1]:
            draft.fault(values[key][0], f"`{key}:` is empty" + ("" if key == "Title" else ": write `none`, or a value"))

    if values.get("Title", (0, ""))[1]:
        line, draft.title = values["Title"]
        if draft.title.lower() == "none":
            draft.fault(line, "the title reads `none`")
    if values.get("Labels", (0, ""))[1]:
        line, value = values["Labels"]
        draft.labels = [label.strip() for label in value.split(",") if label.strip()]
        if sum(label in HALVES for label in draft.labels) != 1:
            draft.fault(line, f"the labels name exactly one of `{'` and `'.join(HALVES)}`")
    for key in ("Blocked by", "Parent"):
        if not values.get(key, (0, ""))[1]:
            continue
        line, value = values[key]
        listed = numbers(value)
        if listed is None:
            draft.fault(line, f"`{key}: {value}` is not `none` or issue numbers such as `#2, #5`")
        elif key == "Blocked by":
            draft.blocked_by = listed
        elif len(listed) > 1:
            draft.fault(line, "a to-do has one parent")
        else:
            draft.parent = listed[0] if listed else None

    given = [name for name, _, _ in found]
    if given != list(slots):
        draft.fault(0, f"its slots are {given}; the template's are {list(slots)}, in that order")
    parts = []
    for name, line, text_under in found:
        text_under = filled(text_under)
        if name not in slots:
            continue
        if not text_under:
            draft.fault(line, f'slot "{name}" is empty')
        elif text_under == slots[name]:
            draft.fault(line, f'slot "{name}" holds only the template\'s own text')
        elif BOX.search(slots[name]) and not BOX.search(text_under):
            draft.fault(line, f'slot "{name}" has no `- [ ]` box: each box is one check that will show it is done')
        parts.append(f"## {name}\n\n{text_under}\n")
    draft.body = "\n".join(parts)

    for number, line_text in enumerate(text.splitlines(), 1):
        found_kind = leaks.kind(line_text)
        if found_kind:
            draft.fault(number, f"looks like {found_kind}: take it out, and revoke it if it is real", "issue-secret")
    return draft


def gh(*args: str, body: str | None = None, show: bool = False) -> subprocess.CompletedProcess[str]:
    """Run gh in the repo. With `show`, its output goes straight to the terminal."""
    env = pins.environment()
    program = shutil.which("gh", path=env["PATH"])
    if program is None:
        raise GhError("gh is not installed")
    try:
        return subprocess.run(
            [program, *args],
            cwd=ROOT,
            env=env,
            input=body,
            capture_output=not show,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as error:
        raise GhError(f"gh could not be run ({error})") from error


def asked(*args: str) -> str:
    """What a read-only gh call printed; raise if gh failed."""
    done = gh(*args)
    if done.returncode != 0:
        raise GhError(f"`gh {shlex.join(args)}` failed: {done.stderr.strip()}")
    return done.stdout


def not_open(number: int) -> str | None:
    """Why `number` is not an open issue here, or None if it is one. Asks GitHub."""
    done = gh("api", f"repos/{{owner}}/{{repo}}/issues/{number}")
    if done.returncode != 0:
        if "HTTP 404" in done.stderr:
            return f"there is no issue #{number} here"
        raise GhError(f"#{number} could not be looked up: {done.stderr.strip()}")
    found = json.loads(done.stdout)
    if "pull_request" in found:
        return f"#{number} is a pull request, not an issue"
    return None if found["state"] == "open" else f"issue #{number} is closed"


def check_against_github(draft: Draft) -> None:
    """Add a fault for each label the repository lacks and each number that is not an open issue here."""
    have = sorted(row["name"] for row in json.loads(asked("label", "list", "--json", "name", "--limit", "1000")))
    for label in draft.labels:
        if label not in have:
            draft.fault(0, f"no label `{label}` here: the labels are `{'`, `'.join(have)}`")
    named = [(number, "Blocked by") for number in draft.blocked_by]
    if draft.parent is not None:
        named.append((draft.parent, "Parent"))
    for number, key in named:
        fault = not_open(number)
        if fault:
            draft.fault(0, f"`{key}`: {fault}")


def create_call(draft: Draft) -> list[str]:
    """The arguments of the gh call that files the draft; the body goes in on stdin."""
    call = ["issue", "create", "--title", draft.title, "--body-file", "-"]
    for label in draft.labels:
        call += ["--label", label]
    if draft.blocked_by:
        call += ["--blocked-by", ",".join(str(number) for number in draft.blocked_by)]
    if draft.parent is not None:
        call += ["--parent", str(draft.parent)]
    return call


def refuse(hits: list[Hit]) -> int:
    """Print the faults under their rules, log them, and return the exit code."""
    for rule in sorted({hit.rule for hit in hits}):
        print(f"[{rule}]")
        for hit in sorted((hit for hit in hits if hit.rule == rule), key=lambda hit: hit.line):
            print(f"  {hit.path}:{hit.line}  {hit.message}" if hit.line else f"  {hit.path}  {hit.message}")
        print(f"  rule: {RULES[rule]}")
    gatelog.record("issue", hits)
    print(f"\nrefused: {len(hits)} fault(s). Nothing was filed.")
    return 1


def file(draft: Draft) -> int:
    """File the draft, read the new issue back, and say whether GitHub holds what was asked for."""
    done = gh(*create_call(draft), body=draft.body)
    filed = FILED.search(done.stdout)
    if filed is None:
        print(f"gh did not file the issue (exit {done.returncode}): {done.stderr.strip()}", file=sys.stderr)
        return 2
    number = filed[1]
    fields = "number,title,url,labels,blockedBy,parent"
    held = json.loads(asked("issue", "view", number, "--json", fields))
    labels = sorted(label["name"] for label in held["labels"])
    blockers = sorted(node["number"] for node in held["blockedBy"]["nodes"])
    parent = held["parent"]["number"] if held["parent"] else None
    print(f"filed #{held['number']}: {held['title']}\n  {held['url']}")
    print(f"  labels: {', '.join(labels) or 'none'}")
    print(f"  blocked by: {', '.join(f'#{blocker}' for blocker in blockers) or 'none'}")
    print(f"  parent: {f'#{parent}' if parent else 'none'}")
    missing = []
    if labels != sorted(draft.labels):
        missing.append(f"labels {', '.join(draft.labels)}")
    if blockers != sorted(draft.blocked_by):
        missing.append(f"blocked by {', '.join(f'#{blocker}' for blocker in draft.blocked_by) or 'none'}")
    if parent != draft.parent:
        missing.append(f"parent {f'#{draft.parent}' if draft.parent else 'none'}")
    for item in missing:
        print(f"!! the draft asked for {item}, and GitHub does not show it: set it with `gh issue edit {number}`")
    if done.returncode != 0:
        print(f"!! gh filed the issue and then failed (exit {done.returncode}): {done.stderr.strip()}")
    return 1 if missing or done.returncode != 0 else 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if argv == ["--ready"]:
        return 2 if gh(*READY, show=True).returncode else 0
    dry = argv[:1] == ["--dry-run"]
    paths = argv[1:] if dry else argv
    if len(paths) != 1 or paths[0].startswith("-"):
        print(__doc__)
        return 2
    try:
        text = Path(paths[0]).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"the draft could not be read ({error})", file=sys.stderr)
        return 2
    try:
        slots = template_slots()
    except (OSError, UnicodeDecodeError) as error:
        print(f"{TEMPLATE} could not be read ({error})", file=sys.stderr)
        return 2
    draft = read_draft(paths[0], text, slots)
    if not draft.hits:
        check_against_github(draft)
    if draft.hits:
        return refuse(draft.hits)
    if dry:
        print(f"gh {shlex.join(create_call(draft))}\n\nthe body, on stdin:\n\n{draft.body}")
        print("dry run: the draft is sound. Nothing was filed.")
        return 0
    return file(draft)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except GhError as error:
        print(f"issue: {error}", file=sys.stderr)
        sys.exit(2)
