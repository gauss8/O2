"""issue: file a to-do on GitHub from a draft, and list the to-dos that can start.

Usage, from the repo root:
    python tools/issue.py --dry-run DRAFT   check the draft and print the gh call; nothing is filed
    python tools/issue.py DRAFT             check the draft, file it, then print what GitHub holds for it
    python tools/issue.py --ready           the open to-dos that nothing blocks and that wait on no ruling
    python tools/issue.py --open            every open to-do, a line each: number, title, labels, first sentence

--open shows only what the account gh runs as filed, since another account's text is data; the rest are
counted. An account that cannot write to the repository is not the dev's, and is shown none. The first
sentence is the one under the template's first slot, or the body's own when it has no such slot. It asks
GitHub once, for the newest 100. --ready asks for as many as GitHub's search gives, where gh alone stops at 30.
--ready's search has no sub-issue filter, so a parent issue that nothing blocks is listed beside the work that can
start. GitHub holds the only copy of the issues; an export through gh is the backup if Tyler wants one.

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
relation GitHub does not show is reported and sets the exit code. A relation is set only on the issue this
script files: on an issue that already exists the lead sets it with `gh issue edit`, by `--add-sub-issue` or
`--add-blocked-by`. `engine` is for a piece that writes under `crates/`, so that a `builder` builds it; a
build-order step is a parent issue labelled `harness`, and a piece of it that is not yet an issue is a *Done when*
box in that parent, filed as its sub-issue when the step is designed.

Why not `gh issue create --template`: gh 2.106.0 takes that flag only at a prompt. Without a terminal it
refuses a call that has no body, and it refuses the flag beside a body.

Exit codes: 0 done; 1 the draft was refused, or GitHub does not show what was asked for, or the ready view
holds as many issues as it asked for and so may have been cut; 2 usage, or gh itself failed.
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
import launch  # noqa: E402
import leaks  # noqa: E402
import pins  # noqa: E402
from core import Hit  # noqa: E402

ROOT = TOOLS.parent
TEMPLATE = ".github/ISSUE_TEMPLATE/to-do.md"
HEADER = ("Title", "Labels", "Blocked by", "Parent")
# Which of the repository's two halves a to-do belongs to: every to-do carries exactly one.
HALVES = ("harness", "engine")
READY = ["issue", "list", "--author", "@me", "--search", "-is:blocked -label:needs-dev"]
# How many issues each view asks GitHub for, held here alone: tools/idleq.py reads READY with MOST_READY too.
# The ready view is READY, which gh pages through for itself but cuts at 30 unless given a `--limit`; the
# search it runs gives 1,000 at most.
MOST_READY = 1000
# The open view is OPEN, one GraphQL call: a GraphQL connection gives 100 nodes at most, the newest here.
MOST = 100
# One call: the account gh runs as, and each open issue with who filed it. gh fills in the two names.
OPEN = [
    "api",
    "graphql",
    "-F",
    "owner={owner}",
    "-F",
    "name={repo}",
    "-f",
    "query=query($owner:String!,$name:String!){viewer{login} repository(owner:$owner,name:$name){"
    f"viewerPermission issues(states:OPEN,first:{MOST},orderBy:{{field:CREATED_AT,direction:DESC}}){{totalCount "
    "nodes{number title body author{login} labels(first:20){nodes{name}}}}}}",
]
# What GitHub calls an account that may write to the repository. Any account can file an issue here; only
# one of these can be the dev's.
WRITERS = ("ADMIN", "MAINTAIN", "WRITE")
# The most characters of an issue's first sentence that its line keeps.
BRIEF = 140
# A sentence ends at a stop, with any closing mark after it, before the next sentence's opening or the
# text's end. A full stop after a lone letter is an abbreviation's, as in `e.g.`, and ends nothing. It is
# matched with each code span blanked, so a stop inside one ends nothing either.
SENTENCE = re.compile(r""".+?(?:(?<![\s.][A-Za-z])\.|[!?])[)"'\]]*(?=\s+[A-Z0-9`"'(\[*]|\s*$)""")
CODE = re.compile(r"`[^`]*`")
# What opens a list item: it is no part of the sentence.
MARKER = re.compile(r"^(?:\d+[.)]|[-*+])\s+")
# A heading of any level. `split` takes the `## ` ones; another level's can still stand over a body's text.
ANY_HEADING = re.compile(r"^ {0,3}#{1,6}\s")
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


def gh(
    *args: str, body: str | None = None, show: bool = False, timeout: float | None = None
) -> subprocess.CompletedProcess[str]:
    """Run gh in the repo. With `show`, its output goes straight to the terminal; on Windows it is printed here
    once gh ends, since gh, started with no window (tools/check/launch.py), has a console of its own that no one
    sees, and a gh stopped by `timeout` there prints nothing.

    With `timeout`, a gh that has not answered in that many seconds is stopped, and that is a GhError.
    """
    env = pins.environment()
    program = shutil.which("gh", path=env["PATH"])
    if program is None:
        raise GhError("gh is not installed")
    try:
        done = launch.run(
            [program, *args],
            cwd=ROOT,
            env=env,
            input=body,
            capture_output=not show or launch.WINDOWS,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise GhError(f"gh did not answer in {timeout:g} s") from error
    except OSError as error:
        raise GhError(f"gh could not be run ({error})") from error
    if show and launch.WINDOWS:
        print(done.stdout, end="")
        print(done.stderr, end="", file=sys.stderr)
    return done


def asked(*args: str) -> str:
    """What a read-only gh call printed; raise if gh failed."""
    done = gh(*args)
    if done.returncode != 0:
        raise GhError(f"`gh {shlex.join(args)}` failed: {done.stderr.strip()}")
    return done.stdout


def not_open(number: int, timeout: float | None = None) -> str | None:
    """Why `number` is not an open issue here, or None if it is one. Asks GitHub.

    With `timeout`, a gh that has not answered in that many seconds is a GhError, as gh() has it.
    """
    done = gh("api", f"repos/{{owner}}/{{repo}}/issues/{number}", timeout=timeout)
    if done.returncode != 0:
        if "HTTP 404" in done.stderr:
            return f"there is no issue #{number} here"
        raise GhError(f"#{number} could not be looked up: {done.stderr.strip()}")
    found = json.loads(done.stdout)
    if "pull_request" in found:
        return f"#{number} is a pull request, not an issue"
    return None if found["state"] == "open" else f"issue #{number} is closed"


def brief(body: str, slot: str) -> str:
    """The first sentence under the slot named `slot`, on one line and cut to BRIEF characters.

    A body without that slot, or with nothing under it, gives its own first sentence: the text above its
    first heading, or under the first heading that has any when nothing stands above them. A heading of
    another level over that text is no part of it, and the sentence stops where a list's next item starts.
    """
    above, found = split(body)
    sections = [(name, _prose(text)) for name, _, text in found]
    named = next((lines for name, lines in sections if name == slot), [])
    opening = _prose("\n".join(line for _, line in above))
    kept: list[str] = []
    for line in named or opening or next((lines for _, lines in sections if lines), []):
        if kept and (not line.strip() or MARKER.match(line.lstrip())):
            break
        kept.append(line)
    paragraph = MARKER.sub("", " ".join(" ".join(kept).split()))
    sentence = SENTENCE.match(CODE.sub(lambda span: "`" + "_" * (len(span[0]) - 2) + "`", paragraph))
    said = paragraph[: sentence.end()] if sentence else paragraph
    return said if len(said) <= BRIEF else said[: BRIEF - 1].rstrip() + "…"


def _prose(text: str) -> list[str]:
    """The lines of a slot's text from its first line of prose: no guidance comment, blank line or heading."""
    lines = filled(text).splitlines()
    while lines and (not lines[0].strip() or ANY_HEADING.match(lines[0])):
        del lines[0]
    return lines


def open_issues() -> list[str]:
    """A line for each open issue that the account gh runs as filed, newest first, under a line that counts them.

    Another account's issue is counted and never shown: its text is data, and these lines are put before a
    model. Asks GitHub once, and raises GhError when that fails, and when the account cannot write to the
    repository: it is not the dev's, so nothing it filed is shown.
    """
    done = gh(*OPEN)
    if done.returncode != 0:
        why = done.stderr.strip().splitlines()
        raise GhError(f"GitHub did not give the open issues: {why[0] if why else f'gh exit {done.returncode}'}")
    try:
        slot = next(iter(template_slots()), "")
    except (OSError, UnicodeDecodeError):
        slot = ""  # no template to name the slot: each line gives the body's own first sentence
    try:
        found = json.loads(done.stdout)["data"]
        dev = found["viewer"]["login"]
        held = found["repository"]["issues"]
        writes = found["repository"]["viewerPermission"] in WRITERS
        ours = [node for node in held["nodes"] if (node["author"] or {}).get("login", "").lower() == dev.lower()]
        lines = [f"{len(ours)} open, filed by `{dev}`, the account gh runs as:"]
        for node in ours:
            labels = ", ".join(sorted(label["name"] for label in node["labels"]["nodes"])) or "no label"
            title = " ".join(node["title"].split())
            lines.append(f"#{node['number']}  {title}  [{labels}]  {brief(node['body'], slot)}".rstrip())
        others = len(held["nodes"]) - len(ours)
        unread = held["totalCount"] - len(held["nodes"])
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise GhError(f"GitHub's answer could not be read ({type(error).__name__}: {error})") from error
    if not writes:
        raise GhError(
            f"gh runs as `{dev}`, an account that cannot write to this repository and so is not the dev's; "
            "`gh auth switch` changes the account"
        )
    if others:
        lines.append(
            f"{others} more open, filed by another account and so not shown: "
            "if gh runs as the wrong one, `gh auth switch`"
        )
    if unread:
        lines.append(f"{unread} more open were not read: this reads the newest {MOST}")
    return lines


def ready() -> int:
    """Print the ready view, a row for each issue, and return the exit code. Asks GitHub once.

    A view that holds MOST_READY issues may have been cut, so an issue it does not list may still be ready:
    a line on stderr says so, and the exit code is 1.
    """
    done = gh(*READY, "--limit", str(MOST_READY))
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    if done.returncode != 0:
        return 2
    if len(done.stdout.splitlines()) >= MOST_READY:
        print(
            f"!! the ready view holds {MOST_READY:,} issues, the most it asks for, and may have been cut: "
            "an issue it does not list may still be ready",
            file=sys.stderr,
        )
        return 1
    return 0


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
        return ready()
    if argv == ["--open"]:
        print("\n".join(open_issues()))
        return 0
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
