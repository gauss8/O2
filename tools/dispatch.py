"""dispatch: run one vendor's CLI headless on a prompt, read-only, and record the run.

Usage, from the repo root:
    python tools/dispatch.py            tally: runs per vendor, model and kind, how many failed, mean seconds
    python tools/dispatch.py --path     print where the run log is kept
    python tools/dispatch.py --reads    a row per run: what its worker was given beside the reads its hooks
                                        reported. Counts alone
    python tools/dispatch.py --reads ID [--expect FILE]
                                        one run in full, ID being the start of its `dispatch_id`: the files
                                        its prompt names, each tool call and how it ended, and the files its
                                        answer names. FILE is a person's list to hold them against

Every run of a vendor's model by a harness tool goes through `run()`, so one log shows what each vendor and
model did. tools/council.py is its first caller.

Every worker may do one set of things, whatever its CLI: read a file, list a folder, search what files hold,
and run tools/look.py's three verbs (`list`, `find`, `name`), which do the same for a CLI that has no tool of
its own for one. Each CLI, unmodified and signed in with its own plan, holds that set with its own rules:
    claude    claude -p     the prompt on stdin. Its Read, Glob and Grep tools, and the Bash tool, are the
                            only tools it has (`--tools`); allow rules (`--allowedTools`) let through
                            the lookup's three verbs and no other command; with `--permission-prompts
                            none` a call no rule allows is refused, the worker is told not to retry, and
                            the run goes on. Claude Code runs its own short list of commands that only
                            read, inside the working folder, without a rule; no flag takes that away.
                            No Read rule is given, since a bare one reads outside the working folder too.
                            No MCP server
    chatgpt   codex exec    the prompt on stdin; a permission profile that reads, writes nothing and has
                            no network, and refuses the folders the CLIs keep their own files in and the
                            temporary folder (`_unread()`), where the run's copy is not; the user's config.toml
                            ignored, so on Windows the sandbox is named here, or codex refuses every
                            read; and its hooks given here as flags, with the flag that runs a hook
                            nobody has reviewed in codex: CODEX_HOOKS has why, and what that flag reaches.
                            Any command that only reads runs, the lookup among them
    gemini    agy -p        the prompt as an argument, which is what caps a prompt's length; default
                            mode, which asks before an edit or a command, and in a headless run a call
                            that asks is refused and the run goes on (not plan mode, which is for
                            planning, and whose refused call ended a run with no answer; and not no mode,
                            which a headless run takes as auto, which approves edits). For this run alone,
                            a deny rule on every file write, and on Windows one allow rule, which lets
                            through the one command LOOKUP matches: the lookup of the run's copy, by its
                            whole path
A worker changes nothing it is not given. Each run starts in a throwaway copy of this checkout's working tree,
as it stands when the run starts (`_copy()`), and the copy is deleted when the run ends: a write that a CLI's
rules let through lands in the copy, and `Run.changed`, with the record's `changed`, names each file the run
added, changed or removed there. That holds a write to a path inside the tree; a write that names a path outside
it by its whole path is held by the CLI's rules alone. The copy shares this repository's objects and holds
each file under `local/` that the prompt names, the files a caller writes for its worker. In the prompt as sent,
this checkout's whole path is the copy's, so the lookup READS names is the copy's; in the answer and the
error, the copy's whole path is this checkout's again. The record keeps the prompt as its caller gave it. The
worker's hooks run the copy's tools/hook.py and write to this checkout's logs (gatelog.LOGS), so `--reads` and
tools/review.py's tally read them as before; a worker's records name no worktree, since the copy is none.
A worker is signed out of gh as well: GH_CONFIG_DIR names an empty folder for it, and no token variable of gh's
reaches it, so a worker that has a shell still cannot write to GitHub as the dev; nor do git's variables that
name a repository, so its git reads the copy. `worker_env()` makes that environment. READS says what each CLI
reads with under those flags, for a prompt to tell its worker, and tools/readtrial.py tries each line of it on
the CLIs themselves. harness/models.toml names the models and each vendor's default effort; a caller may ask
for another of EFFORTS. It also says which model a brief's tier means for a vendor: `tier()`.

The log is JSON lines beside the gate log, in the git common directory (shared by every worktree, never
committed), a new file each month, `o2-runs-YYYY-MM.jsonl`; nothing deletes one. It holds one object per run
with the time, kind, vendor, model, effort, CLI version, status, seconds, the caller's tags, the token counts
the CLI reported, the prompt, the output and the error. A status is `ok`, `failed`, `timeout`, `missing` (the
CLI is not installed), `refused` or `stopped` (the caller's `stop` said to end the run, and its CLI was killed).
Each run also has a `dispatch_id` of its own, put in its worker's environment, and tools/gatelog.py writes
it on that worker's hook and gate records.

A run is logged as it ends, unless its caller holds it (`held`): a run whose answer another worker, still
running, must not reach, as one reviewer's is from another's while they read side by side. A held run's record
is made as it ends, with the end's time, and written only when its caller calls `release()`; the record is the
same, and an agy run's has `forgotten` besides, which says whether the conversation agy saved for it was
deleted. As the run ends, a stub of it (its time, id, kind, vendor, model, status, seconds and tags, and
never its prompt or its answer) goes to a file of its own beside the log, `o2-held-YYYY-MM.jsonl`, which a
worker may read. `ended()` is the log and each stub whose record is not in it yet, so a count of the runs
spent is never short while one is held, as the idle period's run limit counts them. A held record a killed
caller never released is lost, its stub left alone in the count; and a record released late sits in the file
after the records of runs that ended later.

`--reads` lays a run's record beside the hook records that carry its id, and judges nothing. It starts no
model, reads no vendor's transcript, and never prints a prompt or an answer. One run's view does print
paths, search patterns and the starts of commands, so it is for the terminal and not for a tracked file or
an issue. What it measures:

    given      the prompt's size, and each file it names by its path, as the checkout this runs from
               holds that file now
    observed   each tool call, a start and an end with one session, agent and call id making one call:
               its name, its target, a search's pattern when the hook kept one beside a folder, and how
               it ended. A file read is a call of FILE_READS; its attempts are counted by file, with the
               bounds each asked for and the size its end reported
    cited      each file the answer names by its path, with the line numbers given after it
    time       the run's seconds, and the tokens as its CLI reported them

What it leaves unknown, and says so in place of a count: the reads of a run whose record has no id,
since two workers of one vendor can run at once and the time alone does not say whose a read was; the
reads of a run none of whose hooks reported; what a shell command read, which is every read of a Codex
worker; the end of a call whose hook sent none; and whether a session lost context to compaction, which no hook
reports. `--expect FILE` adds a person's judgement in a part of its own. FILE is TOML with two lists of
paths, `required` and `unrelated`, and each path is shown with the calls aimed at it. Whether a file
mattered is the reader's to say: a read is no proof it was used, and no read observed is no proof it was
not known.

A dispatched worker cannot dispatch: `run()` refuses inside one, so a council seat cannot convene a council.
"""

from __future__ import annotations

import functools
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import gatelog

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "harness" / "models.toml"
NAME = "o2-runs-{month}.jsonl"
# The one file the log was before it had a file each month. It is still read, first.
FIRST = "o2-runs.jsonl"
# Beside the run log: a stub for each held run, written as it ends, with no prompt and no answer. A stub whose
# run is not yet in the run log is a run that ended and is still held: `ended()` counts it.
STUBS = "o2-held-{month}.jsonl"
# What a stub keeps of its run's record.
STUB_KEYS = ("at", "dispatch_id", "kind", "vendor", "model", "status", "seconds", "tags")
# The permission profile a Codex worker runs under, and the folders it refuses: `_unread()` has why.
PROFILE = "o2-worker"
# A conversation id as agy gives one. `agy conversations clean` is never run with anything else: with no id it
# could match every saved conversation.
CONVERSATION = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# How long `agy conversations clean` may take, as `_version()` allows its own call.
CLEAN_TIMEOUT = 60
# The folder, in the system's temporary folder, that holds each run's own folder while it runs: its prompt, and
# the CLI's output and answer as it ends.
RUNS = "o2-dispatch"
# Where agy keeps its own files: a conversation's working folder is `brain/<id>` there, which its clean leaves.
AGY_HOME = (".gemini", "antigravity-cli")
CLI = {"claude": "claude", "chatgpt": "codex", "gemini": "agy"}
# Windows caps a command line at 32,767 characters and agy takes its prompt as an argument. The cap holds
# for every vendor, so the same prompt can always go to all three.
MAX_PROMPT = 30_000
# One argument of the lookup, as a regular expression: a path or a word with nothing in it that a shell reads
# as more than text. No space, no quote, no `$`, `;`, `|`, `&`, `<`, `>`, backtick or bracket.
PLAIN = r"[A-Za-z0-9_./:-]+"
# The folder, in the user's home, that holds each run's copy of the tree while it runs. Not in the system's
# temporary folder, which a Codex worker is refused (`_unread()`): codex reads the AGENTS.md of the folder it runs in
# before it grants its sandbox a read of that folder, and its sandbox is refused what the temporary folder holds
# (tried 2026-12-14). Apart from RUNS too, whose run folders hold answers a held run's worker must not reach.
COPIES = ".o2-copies"
# A copy older than this many seconds was left by a run that never ended its own (a killed caller, or a folder
# Windows held open): the next run deletes it.
STALE = 86_400
# How long a copy is left after its CLI exits before what changed in it is read and it is deleted, for a hook or
# another child still running; and how long its deletion is tried again while something holds a file of it.
SETTLE, LET_GO = 2.0, 10.0
# The most bytes a file, or the whole of a folder, the prompt names under `local/` may hold to be carried.
CARRY_MOST = 64 * 1024 * 1024
# A path under `local/` as a prompt names one, from the repo root: a file or a folder a caller wrote for its
# worker, which the copy is given.
CARRIED = re.compile(r"(?<![\w./\\-])local/[\w./-]*[\w-]")
# The lookup, by its whole path: a rule then names the run's own script and no other, whatever folder the worker
# runs the command in. READS names this checkout's; in the prompt as sent it is the copy's.
LOOK = (ROOT / "tools" / "look.py").as_posix()


def lookup(look: str) -> str:
    """The one shell command a worker's rule allows, as a regular expression: the lookup at `look` with one of its
    three verbs, each of which only reads, and arguments that are plain words."""
    return rf"python {re.escape(look)} (list( {PLAIN})?|(find|name) {PLAIN}( {PLAIN})?)"


# agy's allow rule, for this checkout's lookup. On a Windows shell agy holds a rule against the whole command
# line, so nothing can be chained to a line this matches or put in place of an argument.
LOOKUP = lookup(LOOK)
# Whether a rule that allows the lookup is given. A copy's path that is not plain, one with a space or a short
# name's `~` in it, would have to be quoted, which the rule refuses. This checkout's path need not be plain: the
# prompt as sent names the copy's. agy's rule is given on Windows alone: on another shell agy's docs say it
# matches a rule by its leading words, and what may follow them was not tried. Without it, the worker reads as
# READS then says.
PLAIN_PATHS = re.fullmatch(PLAIN, (Path.home().resolve() / COPIES / "x" / "tools" / "look.py").as_posix()) is not None
WHOLE_LINE = sys.platform == "win32" and PLAIN_PATHS
# The hook events a Codex worker reports, each to tools/hook.py by the call .codex/hooks.json makes for a
# session. They are given to codex as flags because it loads that file for no worker: with the user's
# config ignored, codex holds the project untrusted and reads none of its .codex/ folder, and the review of
# each hook that codex asks for is kept in the user's config too. So the hooks are named here, and
# `--dangerously-bypass-hook-trust` runs them unreviewed. What that flag reaches in a worker's run is these
# calls and no other hook: the user's config is not loaded, and the project's stays unread.
CODEX_HOOKS = ("SessionStart", "PreToolUse", "PostToolUse", "SubagentStart", "SubagentStop", "SessionEnd")
# The lookup's three verbs, as READS gives them to a worker that runs them by a rule.
LOOK_VERBS = (
    f"`python {LOOK} list FOLDER` prints the files under a folder of this repository, `python {LOOK} find WORD "
    f"FOLDER` prints `path:line: text` for each line that holds WORD, and `python {LOOK} name NAME FOLDER` prints "
    "where a Python file defines NAME, with its signature, and each place one uses it. FOLDER is a path from the "
    "repository root and optional in all three, and it, WORD and NAME are letters, digits and `_ . / : -` alone."
)
# What a worker reads with under the flags `_command()` gives its CLI: a prompt tells its worker, so that it
# makes no other call. One set for all three, each line saying how its CLI does it. A flag that moves in
# `_command()` moves its line here.
READS = {
    "claude": (
        "the Read, Glob and Grep tools: open a file, find files by a pattern, search what files hold. And the "
        "Bash tool for one command alone, typed exactly as here, with no quotes, no pipe and nothing before or "
        f"after it: {LOOK_VERBS} Run no other command. A write, and any command that needs a permission, is "
        "refused."
        if PLAIN_PATHS
        else "the Read, Glob and Grep tools: open a file, find files by a pattern, search what files hold. "
        "No shell command."
    ),
    "chatgpt": (
        "shell commands that only read, in a sandbox that refuses a write: print a file, list a folder, "
        f"search the repository. Among them the lookup: {LOOK_VERBS} The folders the three CLIs keep their own "
        "files in, and the system's temporary folder, are refused to a read as well."
    ),
    "gemini": (
        "`read_file`: open a file by its path. And `run_command` for one command alone, typed exactly as "
        f"here, with no quotes, no pipe and nothing before or after it: {LOOK_VERBS} Every other command, and "
        "every write, is refused."
        if WHOLE_LINE
        else "`read_file` alone: open a file by its path. `run_command` is refused here, and nothing lists a "
        "folder or searches, so take each path from the file list."
    ),
}
TIMEOUT = 900
# How often, in seconds, a run asks its caller's `stop` whether to end.
POLL = 1.0
# The reasoning efforts all three CLIs take.
EFFORTS = ("low", "medium", "high")
# Set in a worker's environment; `run()` refuses when it finds it.
INSIDE = "O2_DISPATCHED"
# What `_wait()` answers for a run its caller ended, where an exit code would stand.
STOPPED = "stopped"
# What a Claude Code session (2.1.337) exports into its shell. A worker started from one must not inherit
# the lead's session, effort or messaging channel. Tyler's own CLAUDE_* settings are not listed and stay.
LEAD_SESSION = (
    "CLAUDECODE",
    "CLAUDE_CODE_BRIDGE_SESSION_ID",
    "CLAUDE_CODE_CHILD_NOTES_DIR",
    "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_EXECPATH",
    "CLAUDE_CODE_MESSAGING_SOCKET",
    "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS",
    "CLAUDE_EFFORT",
    "CLAUDE_PID",
)
# Where gh takes a token from before it reads its config folder. None reaches a worker.
GH_TOKENS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
_WRITING = threading.Lock()
# The tool calls that open one file by its path, in any of the three CLIs. `--reads` counts these by file.
# Every other call is listed under its own name: a search, a listing or a shell command is aimed at a
# pattern, a folder or a command's start, which names no one file. A read whose target the hook shortened,
# or was given none for, is counted as an attempt and under no file.
FILE_READS = ("Read", "read_file")
# How `--reads` words a call that has a start record and no end record.
NO_END = "no end"
# A run of path characters, with a drive before it and a line number after it when they are given.
REFERENCE = re.compile(r"((?:[A-Za-z]:)?[\\/]?[\w.\-]+(?:[\\/][\w.\-]+)*)(?::(\d+))?")
# What the last lines of one run's view always say.
NEVER_KNOWN = (
    "whether the session lost context to compaction: no hook reports one",
    "what the worker read through a shell command, and what it took in from a file it did read",
    "a call its CLI refused before running it, where the CLI sends no start: nothing is recorded",
)


@dataclass(frozen=True)
class Run:
    """One finished run. `output` is empty unless `status` is ok. `dispatch_id` is the id its record carries.

    `record` is the record of a held run, which `release()` writes; a run not held was logged as it ended.
    `changed` names, from the repo root, each file the worker added, changed or removed in its copy of the tree.
    """

    vendor: str
    model: str
    effort: str
    status: str
    output: str
    error: str
    seconds: float
    dispatch_id: str = ""
    record: dict | None = field(default=None, compare=False, repr=False)
    changed: tuple[str, ...] = ()


@functools.cache
def models() -> dict:
    """harness/models.toml: each vendor's default effort, and its table of short name to model name."""
    return tomllib.loads(MODELS.read_text(encoding="utf-8"))


def tier(name: str, vendor: str) -> str:
    """The row of `vendor`'s table that harness/models.toml gives the tier `name`, for `run()`."""
    return models()["tier"][name][vendor]


def log_path() -> Path:
    """This month's run log: beside the gate log."""
    return gatelog.log_dir() / NAME.format(month=time.strftime("%Y-%m"))


def entries() -> list[dict]:
    """Every recorded run, oldest first. It only reads: a line that is no JSON object is passed over, said on stderr."""
    folder = gatelog.log_dir()
    return records([folder / FIRST, *sorted(folder.glob(NAME.format(month="*")))])


def ended() -> list[dict]:
    """Every run that has ended: each recorded run, then the stub of each held run whose record is not written yet.

    A stub has no prompt and no answer. This is the count of runs spent, which a held run must not leave short.
    """
    logged = entries()
    written = {entry.get("dispatch_id") for entry in logged}
    stubs = records(sorted(gatelog.log_dir().glob(STUBS.format(month="*"))))
    return logged + [stub for stub in stubs if stub.get("dispatch_id") not in written]


def records(paths: list[Path]) -> list[dict]:
    """The JSON objects of the files at `paths` that exist, a line each, in order.

    A line that is no JSON object, a record cut short for one, is passed over, and how many in which file is
    said on stderr: one such line must not stop every reader of a log. tools/review.py reads its log so too.
    """
    found = []
    for path in paths:
        if not path.exists():
            continue
        bad = 0
        # Line by line from the bytes: one line that is not UTF-8 costs that line alone.
        for line in path.read_bytes().splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line.decode("utf-8"))
            except ValueError:
                record = None
            if isinstance(record, dict):
                found.append(record)
            else:
                bad += 1
        if bad:
            print(f"dispatch: passed over {bad} line(s) of {path.name} that are no record", file=sys.stderr)
    return found


def run(
    vendor: str,
    name: str,
    prompt: str,
    *,
    kind: str,
    effort: str = "",
    tags: dict[str, str] | None = None,
    timeout: int = TIMEOUT,
    stop: Callable[[], bool] | None = None,
    held: bool = False,
) -> Run:
    """Run `vendor`'s model `name`, a row of harness/models.toml, on the prompt; record the run and return it.

    `effort` is one of EFFORTS, or empty for the vendor's default. `kind` names the caller's task and `tags`
    are the caller's own labels; both go into the record unread. `stop` is asked before the CLI is started
    and every POLL seconds while it runs, and the run ends `stopped` once it answers true.
    A `held` run is one whose answer another worker still running must not reach. Its record is made as it
    ends, its time the end's, and is not written: it rides on the Run, and the caller writes it with
    `release()` once the workers it is held from have ended. A stub of it, with no prompt and no answer, is
    written at once, so that `ended()` counts it. An agy run's saved conversation is deleted as it ends, and
    its record's `forgotten` says whether it was.
    Never raises for a run that went wrong: the status says how it ended. What does pass through is an
    interrupt from the keyboard, and the CLI is killed before it does.
    """
    table = models()
    model = table[vendor][name]
    effort = effort or table["effort"][vendor]
    dispatch_id = os.urandom(16).hex()
    started = time.monotonic()
    # What the run's copy showed, which `_attempt` fills in: the files the worker changed there.
    seen: dict[str, tuple[str, ...]] = {}
    with tempfile.TemporaryDirectory(prefix="o2-dispatch-", dir=_runs_home(), ignore_cleanup_errors=True) as folder:
        status, output, error, usage, saved = _attempt(
            vendor, model, effort, prompt, Path(folder), timeout, stop, dispatch_id, seen
        )
    output = output.strip() if status == "ok" else ""
    changed = seen.get("changed", ())
    done = Run(vendor, model, effort, status, output, error, _since(started), dispatch_id, changed=changed)
    entry = _entry(done, kind, tags or {}, prompt, usage)
    if not held:
        _append(NAME, entry)
        return done
    # The stub first: the run has ended, and a count of the runs spent must not wait on agy's clean.
    _append(STUBS, {key: entry[key] for key in STUB_KEYS})
    if vendor == "gemini":
        entry["forgotten"] = _forget(saved)
    return Run(vendor, model, effort, status, output, error, done.seconds, dispatch_id, entry, changed)


def release(runs: list[Run]) -> None:
    """Write the record of each held run, in the order given. Never raises, as a run's own record never does."""
    for done in runs:
        if done.record is not None:
            _append(NAME, done.record)


def _runs_home() -> Path | None:
    """The folder each run's own folder is made in: RUNS in the system's temporary folder, or that folder itself
    when RUNS cannot be made. `_unread()` refuses RUNS to a Codex worker even where it leaves the rest readable."""
    home = Path(tempfile.gettempdir()) / RUNS
    try:
        home.mkdir(exist_ok=True)
    except OSError:
        return None
    # One made by another user, or a file of that name, would refuse the run's folder: the run is never lost to it.
    return home if home.is_dir() and os.access(home, os.W_OK | os.X_OK) else None


def _since(started: float) -> float:
    return round(time.monotonic() - started, 1)


def _attempt(
    vendor: str,
    model: str,
    effort: str,
    prompt: str,
    folder: Path,
    timeout: int,
    stop: Callable[[], bool] | None,
    dispatch_id: str,
    seen: dict | None = None,
) -> tuple[str, str, str, dict, str]:
    """Start the CLI in a copy of the tree and wait for it. Returns the status, the output, the error, the token
    counts, and the id of the conversation agy saved for the run, or nothing when there is none or its output gave
    none. `seen` is given `changed`: each file the worker changed in its copy, from the repo root."""
    if os.environ.get(INSIDE):
        return "refused", "", "a dispatched worker cannot dispatch", {}, ""
    program = shutil.which(CLI[vendor])
    if program is None:
        return "missing", "", f"{CLI[vendor]} is not on PATH", {}, ""
    # The prompt its caller sized, and not the one sent: the copy's longer path fits in what the cap leaves of
    # Windows' 32,767 characters.
    if len(prompt) > MAX_PROMPT:
        return "failed", "", f"the prompt is {len(prompt):,} characters; the cap is {MAX_PROMPT:,}", {}, ""
    if stop is not None and stop():
        return "stopped", "", "its caller ended the run before its CLI was started", {}, ""
    try:
        copy = _copy(prompt)
    except (OSError, subprocess.CalledProcessError) as error:
        return "failed", "", f"the copy of the tree could not be made ({type(error).__name__}: {error})", {}, ""
    try:
        before = _snapshot(copy)
        answer = folder / "answer.txt"
        arguments, piped = _command(vendor, model, effort, _rebased(prompt, ROOT, copy), answer, copy)
        env = worker_env(vendor, folder, dispatch_id)
        # Files, not pipes: a killed CLI's children can hold a pipe open and hang the read.
        (folder / "in.txt").write_text(piped, encoding="utf-8")
        with (
            (folder / "in.txt").open("rb") as source,
            (folder / "out.txt").open("wb") as out,
            (folder / "err.txt").open("wb") as err,
        ):
            try:
                process = subprocess.Popen(
                    [program, *arguments], cwd=copy, env=env, stdin=source, stdout=out, stderr=err
                )
            except OSError as error:
                # Windows refuses a command line past 32,767 characters, and the copy's path is longer than this
                # checkout's in what was sent.
                return "failed", "", f"its CLI could not be started ({type(error).__name__}: {error})", {}, ""
            try:
                code = _wait(process, timeout, stop)
            except BaseException:
                _stop(process)
                raise
        # A hook the CLI started may still be writing: what it leaves is seen, and moved into the logs, after it.
        time.sleep(SETTLE)
        if seen is not None:
            seen["changed"] = _changed(before, _snapshot(copy))
    finally:
        _discard(copy)
    if code is None:
        return "timeout", "", f"no answer in {timeout} s", {}, ""
    if code == STOPPED:
        return "stopped", "", "its caller ended the run", {}, ""
    stdout = (folder / "out.txt").read_text(encoding="utf-8", errors="replace")
    stderr = (folder / "err.txt").read_text(encoding="utf-8", errors="replace")
    saved = _conversation(stdout) if vendor == "gemini" else ""
    try:
        output, usage, fault = READERS[vendor](stdout, stderr, answer)
    except (ValueError, OSError) as error:
        output, usage, fault = "", {}, f"its output could not be read ({type(error).__name__})"
    output, stderr = _rebased(output, copy, ROOT), _rebased(stderr, copy, ROOT)
    counts = {key: value for key, value in usage.items() if isinstance(value, int)}
    if code != 0 or fault or not output.strip():
        return "failed", "", f"exit {code}; {fault or 'no answer'}; {stderr.strip()[-600:]}", counts, saved
    return "ok", output, "", counts, saved


def _copies_home() -> Path:
    """The folder each run's copy is made in, COPIES in the user's home, by its whole path."""
    home = Path.home().resolve() / COPIES
    home.mkdir(exist_ok=True)
    return home


def clone_tree(source: Path, tree: str, folder: Path) -> None:
    """Make `folder`, empty or not there, a clone of the repository at `source` that shares its objects, with the
    tree `tree` checked out over the commit `source` is on and staged. Raises CalledProcessError when git does.

    Its git commands are run without the caller's variables that name a repository's parts, so an index one
    names is never `source`'s. tools/review.py's `--scratch` makes its clone here too.
    """
    env = {name: value for name, value in os.environ.items() if name not in _git_locals()}
    for args, where in (
        (("clone", "-q", "--shared", "--no-checkout", str(source), str(folder)), source),
        (("read-tree", "-u", "--reset", tree), folder),
    ):
        subprocess.run(["git", *args], cwd=where, env=env, capture_output=True, check=True)


@functools.cache
def _git_locals() -> frozenset[str]:
    """The environment variables git reads as naming a repository's parts: GIT_DIR, GIT_INDEX_FILE and the rest."""
    done = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True)
    return frozenset(done.stdout.split())


def _copy(prompt: str) -> Path:
    """A throwaway copy of this checkout's working tree as it stands, with each path under `local/` the prompt
    names; made in a folder of its own under COPIES, after copies left behind there are deleted.

    The working tree is what git tracks and would track, so nothing git ignores is in it but what is carried."""
    import verify  # here: dispatch is loaded by tools/look.py's `name` verb, which needs none of verify

    home = _copies_home()
    for left in home.iterdir():
        try:
            old = time.time() - left.stat().st_mtime > STALE
        except OSError:
            continue
        if old:
            # Deleted with what its spool holds: the copy may have been another checkout's, whose logs these are not.
            shutil.rmtree(left, onexc=_writable)
    # Made by mkdir and not by tempfile.mkdtemp, which on Windows gives a folder an access list of its own that
    # inherits nothing: Codex's sandbox could then read nothing in it. A name taken is drawn again.
    while True:
        copy = (home / os.urandom(8).hex()).resolve()
        try:
            copy.mkdir()
            break
        except FileExistsError:
            continue
    try:
        clone_tree(ROOT, verify.working_tree(), copy)
        _carry(prompt, copy)
    except BaseException:
        _discard(copy)
        raise
    return copy


def _carry(prompt: str, copy: Path) -> None:
    """Copy into `copy` each file or folder under this checkout's `local/` that the prompt names, by a path from the
    repo root or by its whole path, as `_carried()` allows it. One that is not there is left out: the worker finds
    it missing, and says so under its fault.

    The prompt holds the issue's text as well as what its caller wrote, and either may name a path under `local/`.
    A worker in the checkout could read all of `local/`; its copy holds what the prompt names, within those bounds.
    """
    local = (ROOT / "local").resolve()
    text = re.sub(_root_pattern(ROOT) + r"[\\/]+", " ", prompt, flags=_CASE)
    for named in sorted(set(CARRIED.findall(text))):
        source = ROOT / named
        try:
            if not _carried(source, local):
                continue
            target = copy / named
            if source.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            else:
                shutil.copytree(source, target, dirs_exist_ok=True)
        except OSError:
            continue


def _carried(source: Path, local: Path) -> bool:
    """Whether a path the prompt names under `local` goes into the copy. A file does, up to CARRY_MOST bytes. A
    folder does when it is two levels or more below `local`, as a caller's folder for one worker is (`local/names/
    <tree>`, never all of `local/review`); when it holds no checkout, as a worktree or a clone is; and when the whole
    of it is no more than CARRY_MOST bytes. Neither does when a link or a junction takes it, or anything in it,
    outside where it is named: what that points at may lie outside the repository."""
    if not source.exists() or source.resolve() != source.absolute() or not source.resolve().is_relative_to(local):
        return False
    if source.is_file():
        return source.stat().st_size <= CARRY_MOST
    if len(source.resolve().relative_to(local).parts) < 2:
        return False
    total = 0
    for path in source.rglob("*"):
        if path.name == ".git" or path.resolve() != path.absolute():
            return False
        total += path.stat().st_size if path.is_file() else 0
        if total > CARRY_MOST:
            return False
    return True


# Whether a path is matched by case: Windows' file system is not.
_CASE = re.IGNORECASE if os.name == "nt" else 0


def _root_pattern(root: Path) -> str:
    """A regular expression for the whole path of `root`, with either slash between its parts."""
    return r"[\\/]+".join(re.escape(part) for part in root.as_posix().split("/"))


def _rebased(text: str, source: Path, to: Path) -> str:
    """`text` with each whole path that starts at the folder `source` made to start at `to`."""
    return re.sub(_root_pattern(source) + r"(?![\w.-])", lambda _: to.as_posix(), text, flags=_CASE)


def _snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Each file under `root`, its git directory aside, by its path from there: its size and its time of change."""
    found: dict[str, tuple[int, int]] = {}
    for folder, folders, files in os.walk(root):
        if Path(folder) == root:
            folders[:] = [name for name in folders if name != ".git"]
        for name in files:
            path = Path(folder, name)
            try:
                stat = path.lstat()
            except OSError:
                continue
            found[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return found


def _changed(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> tuple[str, ...]:
    """Each path added, removed or changed between two snapshots. A folder made empty is no file, and is not seen."""
    moved = {path for path in before.keys() & after.keys() if before[path] != after[path]}
    return tuple(sorted(set(before) ^ set(after) | moved))


def _discard(copy: Path) -> None:
    """Delete a run's copy: first move any spool its hooks left there into the logs, and again before each try. A
    copy whose spool could not be moved is left, its records in it.

    It tries again for LET_GO seconds while something holds a file of it, as a running process holds its working
    folder on Windows. A copy still there after that is left, and a later run deletes it once it is STALE, with what
    its spool holds: as gatelog's docstring says of a worktree removed before its spool was moved, that is lost.
    """
    ends = time.monotonic() + LET_GO
    while True:
        if not _unspool(copy):
            return
        shutil.rmtree(copy, onexc=_writable)
        if not copy.exists() or time.monotonic() >= ends:
            return
        time.sleep(0.5)


def _unspool(copy: Path) -> bool:
    """Move the spool a copy's hooks left into this checkout's logs. Whether nothing is left to move; never raises.

    A spool the logs refuse, or that is no spool gatelog can read, stays where it is, whole, as gatelog's sweep
    leaves one."""
    try:
        gatelog._sweep([copy])
    except Exception as error:  # noqa: BLE001 - whatever refused it, the spool is left as it was
        print(f"dispatch: a worker's spooled hook records were not moved, so its copy {copy} is left with them "
              f"({type(error).__name__})", file=sys.stderr)  # fmt: skip
        return False
    return True


def _writable(_function: object, path: str, _error: BaseException) -> None:
    """For a deletion that failed: a file git made read-only is made writable and deleted; any other is passed over."""
    try:
        os.chmod(path, 0o700)
        if os.path.isdir(path):
            os.rmdir(path)
        else:
            os.unlink(path)
    except OSError:
        pass


def _conversation(stdout: str) -> str:
    """The id of the conversation agy's JSON output names, or nothing when it names none or is not JSON."""
    try:
        data = json.loads(stdout)
    except ValueError:
        return ""
    found = data.get("conversation_id") if isinstance(data, dict) else None
    return found if isinstance(found, str) else ""


def _forget(conversation: str) -> str:
    """Delete the conversation agy saved for a run, by its id alone. `yes`, or why it was not deleted.

    agy saves every run, a headless one too, with no flag to keep it from doing so, and the saved conversation
    holds the answer. A run that gave no id (it ran out of time, was stopped, or its output was not JSON) leaves
    its conversation where agy put it.
    """
    if not CONVERSATION.fullmatch(conversation):
        return "no: its output gave no conversation id"
    program = shutil.which(CLI["gemini"])
    if program is None:
        return f"no: {CLI['gemini']} is not on PATH"
    try:
        done = subprocess.run(
            [program, "conversations", "clean", "--yes", conversation],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CLEAN_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"no: `agy conversations clean` did not finish ({type(error).__name__})"
    if done.returncode != 0:
        return f"no: `agy conversations clean` exited {done.returncode}: {(done.stderr or done.stdout).strip()[-200:]}"
    # The clean deletes the conversation and leaves its working folder, whose logs hold the whole transcript, the
    # answer included (seen 2026-12-14, agy 1.5.30). That folder goes too, by the same id.
    left = Path.home().joinpath(*AGY_HOME, "brain", conversation)
    shutil.rmtree(left, ignore_errors=True)
    if left.exists():
        return f"no: the conversation was deleted and its folder brain/{conversation} was not"
    return "yes"


def worker_env(vendor: str, folder: Path, dispatch_id: str) -> dict[str, str]:
    """The environment a worker's CLI is started in: this one's, less the lead's session, every gh token and git's
    variables that name a repository's parts, so that its git reads the copy it runs in and no other.

    `folder` is the run's own, and gh's config folder for the worker is made empty inside it. The worker's hooks
    write to this checkout's logs, and no Python it starts leaves a compiled file in its copy.
    """
    dropped = {*LEAD_SESSION, *GH_TOKENS, *_git_locals()}
    env = {key: value for key, value in os.environ.items() if key not in dropped}
    # An empty folder, and not the variable dropped: with none set, gh reads the user's own folder, and whatever
    # account is signed in there.
    signed_out = folder / "gh"
    signed_out.mkdir(exist_ok=True)
    env |= {INSIDE: "1", "O2_AGENT": vendor, "GH_CONFIG_DIR": str(signed_out), "PYTHONDONTWRITEBYTECODE": "1"}
    env |= {gatelog.DISPATCH_ID: dispatch_id, gatelog.LOGS: str(gatelog.log_dir())}
    return env


def _wait(process: subprocess.Popen, timeout: int, stop: Callable[[], bool] | None) -> int | str | None:
    """The CLI's exit code. None once it ran out of time and STOPPED once `stop` ended it, the CLI killed in both."""
    ends = time.monotonic() + timeout
    while True:
        left = ends - time.monotonic()
        if left <= 0:
            _stop(process)
            return None
        if stop is not None and stop():
            _stop(process)
            return STOPPED
        try:
            return process.wait(timeout=left if stop is None else min(left, POLL))
        except subprocess.TimeoutExpired:
            continue


def _command(
    vendor: str, model: str, effort: str, prompt: str, answer: Path, root: Path = ROOT
) -> tuple[list[str], str]:
    """The CLI's arguments for a headless run that only reads, in the folder `root`, and the text for its stdin.

    `root` is the run's copy of the tree: a rule that allows the lookup names its tools/look.py.
    """
    look = (root / "tools" / "look.py").as_posix()
    if vendor == "claude":
        tools = ["--tools", "Read,Glob,Grep", "--disable-slash-commands", "--strict-mcp-config"]
        if PLAIN_PATHS and re.fullmatch(PLAIN, look):
            # A trailing ` *` matches the bare verb too. Claude Code holds a rule to each command of a chain, and a
            # redirect to where it may write: a write outside the working folder asks, and here nobody can answer.
            verbs = [f"Bash(python {look} {verb} *)" for verb in ("list", "find", "name")]
            tools = ["--tools", "Read,Glob,Grep,Bash", "--allowedTools", *verbs, *tools[2:]]
        ask = ["-p", "--model", model, "--effort", effort, "--output-format", "json", "--no-session-persistence"]
        return [*ask, *tools, "--permission-prompts", "none"], prompt
    if vendor == "chatgpt":
        quiet = ["--ephemeral", "--ignore-user-config", "-c", "approval_policy=never"]
        if sys.platform == "win32":
            # Ignoring the user's config drops its Windows sandbox, and with no sandbox named codex
            # refuses every command, file reads included.
            quiet += ["-c", 'windows.sandbox="elevated"']
        for event in CODEX_HOOKS:
            # In the background, so that a call waits for nothing; but a session's end, which codex runs to
            # its end before it exits and gives three seconds at most.
            wait = '"timeout" = 3' if event == "SessionEnd" else '"async" = true'
            call = f'{{type = "command", command = "python tools/hook.py chatgpt {event}", {wait}}}'
            quiet += ["-c", f"hooks.{event}=[{{hooks = [{call}]}}]"]
        quiet += ["--dangerously-bypass-hook-trust"]
        ask = ["exec", *_profile(), "-m", model, "-c", f"model_reasoning_effort={effort}"]
        return [*ask, *quiet, "-o", str(answer), "-"], prompt
    # agy has no effort setting of its own for a model: the effort is the end of the model's name. Default mode
    # asks before an edit or a command; in a headless run what asks is refused, and the run goes on.
    ask = ["--model", f"{model}-{effort}", "--output-format", "json", "--mode", "default"]
    # agy's docs: a deny rule holds in every mode, and an edit is a `write_file`.
    rules: dict[str, list[str]] = {"deny": ["write_file(*)"]}
    if WHOLE_LINE and re.fullmatch(PLAIN, look):
        rules["allow"] = [f"command(regex:{lookup(look)})"]
    # agy's help says of `--settings`: for this session only, never saved.
    ask += ["--settings", json.dumps({"permissions": rules})]
    return [*ask, f"-p={prompt}"], ""


def _unread() -> list[Path]:
    """The folders a Codex worker's reads are refused: where the three CLIs keep their own files, and the system's
    temporary folder.

    Codex's read-only sandbox reads the whole disk (its core README: on Windows, legacy read-only means full read;
    tried with `codex sandbox -P :read-only`, 2026-12-14). Agy keeps each run's conversation, answer and all, under
    ~/.gemini; Claude Code keeps a session's transcript, what a lead's commands printed included, under its config
    folder; Codex keeps its sessions under its home; and the temporary folder holds each run's own folder while it
    runs, Claude Code's saved outputs and review.py's scratch clones. The whole user folder is not refused: under
    that, the sandboxed command never ended. The worker's copy of the tree is in neither (COPIES). A folder that
    holds this checkout is left readable, so a clone made under the temporary folder still reads itself; the runs'
    own folder, RUNS, and Claude Code's are refused all the same. What another CLI keeps in the temporary folder is
    then readable to that clone's worker.
    """
    home = Path.home()
    temporary = Path(tempfile.gettempdir())
    folders = [
        home / AGY_HOME[0],
        Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude"),
        Path(os.environ.get("CODEX_HOME") or home / ".codex"),
        temporary,
        temporary / RUNS,
        # Claude Code's own temporary folder, where it keeps a command's saved output: a lead's previews among it.
        temporary / "claude",
    ]
    kept: list[Path] = []
    for folder in folders:
        folder = folder.resolve()
        if not ROOT.is_relative_to(folder) and not any(folder.is_relative_to(above) for above in kept):
            kept.append(folder)
    return kept


def _profile() -> list[str]:
    """Codex's flags for PROFILE: read anything but the folders `_unread()` names, write nothing, no network.

    Given in place of `-s read-only`, whose reads reach every folder. A folder mapped to `none` was refused on the
    elevated Windows sandbox when tried; a profile of exact readable roots without `:root` is refused there.
    """
    refused = "".join(f', {json.dumps(folder.as_posix())} = "none"' for folder in _unread())
    return [
        "-c",
        f'default_permissions="{PROFILE}"',
        "-c",
        f'permissions.{PROFILE}.filesystem={{":root" = "read"{refused}}}',
        "-c",
        f"permissions.{PROFILE}.network.enabled=false",
    ]


def _read_claude(stdout: str, _stderr: str, _answer: Path) -> tuple[str, dict, str]:
    data = json.loads(stdout)
    return str(data.get("result", "")), data.get("usage", {}), "claude reported an error" if data["is_error"] else ""


def _read_codex(_stdout: str, stderr: str, answer: Path) -> tuple[str, dict, str]:
    used = re.search(r"tokens used\s+([\d,]+)", stderr)
    usage = {"total_tokens": int(used[1].replace(",", ""))} if used else {}
    return answer.read_text(encoding="utf-8") if answer.exists() else "", usage, ""


def _read_agy(stdout: str, _stderr: str, _answer: Path) -> tuple[str, dict, str]:
    # agy exits 0 on a soft-denied tool call: its `status` is the verdict, not the exit code.
    data = json.loads(stdout)
    status = data.get("status")
    return str(data.get("response", "")), data.get("usage", {}), "" if status == "SUCCESS" else f"agy status {status}"


READERS = {"claude": _read_claude, "chatgpt": _read_codex, "gemini": _read_agy}


def _stop(process: subprocess.Popen) -> None:
    """Kill a CLI that ran out of time or was told to end, and on Windows the children it started."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False)
    process.kill()
    process.wait()


@functools.cache
def _version(vendor: str) -> str:
    """The first line of the CLI's `--version`, or nothing if it cannot be asked."""
    program = shutil.which(CLI[vendor])
    if program is None:
        return ""
    try:
        done = subprocess.run(
            [program, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (done.stdout.strip().splitlines() or [""])[0]


def _entry(done: Run, kind: str, tags: dict[str, str], prompt: str, usage: dict) -> dict:
    """The run's record, made as it ends: its time is the end's, whenever the record is written."""
    return {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "dispatch_id": done.dispatch_id,
        "kind": kind,
        "vendor": done.vendor,
        "model": done.model,
        "effort": done.effort,
        "cli": _version(done.vendor),
        "status": done.status,
        "seconds": done.seconds,
        "tags": tags,
        "usage": usage,
        "prompt": prompt,
        "output": done.output,
        "error": done.error,
        "changed": list(done.changed),
    }


def _append(name: str, entry: dict) -> None:
    """Append one record to the file `name` gives for the month the record's run ended in, NAME or STUBS.

    Never raises: a run's result must not depend on whether it was logged, nor on where the log is.
    """
    try:
        path = gatelog.log_dir() / name.format(month=entry["at"][:7])
        with _WRITING, path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
    except Exception as error:  # noqa: BLE001 - see the docstring
        print(f"dispatch: the run was not recorded ({type(error).__name__}: {error})", file=sys.stderr)


def tally() -> int:
    runs: Counter[tuple[str, ...]] = Counter()
    failed: Counter[tuple[str, ...]] = Counter()
    seconds: Counter[tuple[str, ...]] = Counter()
    for entry in entries():
        key = (entry["vendor"], entry["model"], entry["effort"], entry["kind"])
        runs[key] += 1
        seconds[key] += entry["seconds"]
        failed[key] += entry["status"] != "ok"
    if not runs:
        print("no run has been dispatched yet")
    for key in sorted(runs):
        vendor, model, effort, kind = key
        mean = seconds[key] / runs[key]
        counts = f"runs {runs[key]:4}  failed {failed[key]:3}  mean {mean:6.1f} s"
        print(f"{vendor:8} {model:18} {effort:7} {kind:10} {counts}")
    return 0


@functools.cache
def _tracked() -> frozenset[str]:
    """Every path git tracks here."""
    done = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False)
    return frozenset(done.stdout.splitlines())


@functools.cache
def _is_file(path: str) -> bool:
    """Whether a path from the repo root is a file of this repository now, tracked or not."""
    if path in _tracked():
        return True
    try:
        return "/" in path and (ROOT / path).is_file()
    except OSError:
        return False


def _named(text: str, seen: set[str]) -> dict[str, list[int]]:
    """Each file of this repository that the text names by its path, with the line numbers given after it.

    A path counts when it is a file in the checkout this runs from, as that checkout stands now, or one of
    `seen`, the files a read opened. So a file since removed, or one that only another worktree holds, is
    found only if it was read. A file named by its bare name, a folder, a symbol and a path with a space in
    it are not found.
    """
    root = ROOT.as_posix().lower() + "/"
    found: dict[str, set[int]] = {}
    text = re.sub(r"file://(?=/)", "", re.sub(r"file:///?(?=[A-Za-z]:)", "", text))
    for token, line in REFERENCE.findall(text):
        path = token.replace("\\", "/").rstrip(".")
        if path.lower().startswith(root):
            path = path[len(root) :]
        path = path.removeprefix("./")
        if not path or path.startswith("/") or ":" in path or ".." in path.split("/"):
            continue
        if path in seen or _is_file(path):
            found.setdefault(path, set()).update([int(line)] if line else [])
    return {path: sorted(lines) for path, lines in sorted(found.items())}


def _calls(records: list[dict]) -> list[dict]:
    """The tool calls among one run's hook records, one for each call.

    A CLI that reports a call's start and its end sends two records with one call id, and the two make one
    call here: the session, the agent in it and the call id are its key. Records with no call id are paired
    in order: an end closes the oldest open start of the same agent, name and target, and is a call of its
    own when there is none.
    """
    calls: list[dict] = []
    known: dict[tuple, dict] = {}
    waiting: dict[tuple, list[dict]] = {}
    for record in records:
        if record.get("kind") != "tool":
            continue
        ended = record.get("phase") == "end"
        who = (record.get("session", ""), record.get("agent", ""))
        if record.get("call"):
            call = known.setdefault((*who, record["call"]), {})
        else:
            queue = waiting.setdefault((*who, record.get("name", ""), record.get("target", "")), [])
            call = queue.pop(0) if ended and queue else {}
            if not ended:
                queue.append(call)
        if not call:
            call |= {"name": "", "agent": "", "target": "", "cut": False, "requested": {}, "returned": {}}
            call |= {"pattern": None, "pattern_cut": False, "outcome": NO_END}
            calls.append(call)
        call |= {key: record[key] for key in ("name", "agent", "requested") if record.get(key)}
        if record.get("target"):
            call |= {"target": record["target"], "cut": bool(record.get("target_cut"))}
        if isinstance(record.get("pattern"), str):
            call |= {"pattern": record["pattern"], "pattern_cut": bool(record.get("pattern_cut"))}
        if ended:
            call |= {"outcome": record.get("result") or "ended", "returned": record.get("returned") or {}}
            call["seconds"] = record.get("seconds")
    return calls


def _unseen(run: dict, records: list[dict]) -> str:
    """Why a run's reads cannot be counted, or nothing when a hook of its worker reported."""
    if records:
        return ""
    if "dispatch_id" not in run:
        return "unknown: its record has no id"
    if run["status"] in ("missing", "refused"):
        return "none: its CLI never started"
    return "unknown: no hook record has its id"


def _by_file(call: dict) -> bool:
    """Whether a call is a file read that can be counted by its file: it has a target, and one not shortened."""
    return call["name"] in FILE_READS and bool(call["target"]) and not call["cut"]


def _study(run: dict, records: list[dict]) -> dict:
    """One run beside the hook records that carry its id: what was given, observed and cited. Nothing is judged."""
    calls = _calls(records)
    reads: dict[str, list[dict]] = {}
    for call in calls:
        if _by_file(call):
            reads.setdefault(call["target"], []).append(call)
    # A bare word that no read opened may be a folder or a slip, and prose would match it by chance.
    seen = {path for path, made in reads.items() if "/" in path or any(call["outcome"] == "ok" for call in made)}
    return {
        "unseen": _unseen(run, records),
        "calls": calls,
        "reads": reads,
        "unfiled": [call for call in calls if call["name"] in FILE_READS and not _by_file(call)],
        "named": _named(run.get("prompt", ""), seen),
        "cited": _named(run.get("output", ""), seen),
    }


def _tokens(usage: dict, full: bool) -> str:
    """The token counts as the CLI reported them: every one, or the total alone when it gave one."""
    if full:
        return ", ".join(f"{key} {value:,}" for key, value in usage.items()) or "none reported, so unknown"
    return f"{usage['total_tokens']:,}" if "total_tokens" in usage else "-"


def _summary(runs: list[dict], by_id: dict[str, list[dict]], loose_sessions: int) -> int:
    """Print a row of counts for each run, then what the rows could not hold."""
    if not runs:
        print("no run has been dispatched yet")
        return 0
    head = ("run", "ended", "vendor", "kind", "status", "seconds", "tokens", "given", "named", "cited")
    print("{:8} {:16} {:8} {:14} {:8} {:>7} {:>9} {:>6} {:>5} {:>5}  reads  files  again  other".format(*head))
    unknown = 0
    for run in runs:
        study = _study(run, by_id.get(run.get("dispatch_id", ""), []))
        filed = sum(len(made) for made in study["reads"].values())
        attempts = filed + len(study["unfiled"])
        files = len(study["reads"])
        other = len(study["calls"]) - attempts
        unknown += study["unseen"].startswith("unknown")
        observed = study["unseen"] or f"{attempts:5}  {files:5}  {filed - files:5}  {other:5}"
        print(
            f"{run.get('dispatch_id', '-')[:8]:8} {run['at'][:16].replace('T', ' ')} {run['vendor']:8} "
            f"{run['kind'][:14]:14} {run['status']:8} {run['seconds']:7.1f} {_tokens(run['usage'], False):>9} "
            f"{len(run['prompt']):6} {len(study['named']):5} {len(study['cited']):5}  {observed}"
        )
    print(
        "\ngiven: the prompt's characters. named, cited: the files of this repository that the prompt and the "
        "answer name by path.\nreads: the attempts to open a file that a hook reported; files: how many files "
        "they were aimed at; again: attempts after a file's first. An attempt whose target was shortened or "
        "missing is in reads alone.\nother: every other tool call a hook reported, a search or a shell command "
        "among them. What those read is not counted.\ntokens: the total where the CLI gave one; a run's own "
        "view has every count."
    )
    print(f"{unknown} of {len(runs)} runs have reads that are unknown, which is not none.")
    if loose_sessions:
        print(f"{loose_sessions} worker session(s) left hook records with no run's id: they are counted under no run.")
    return 0


def _attempt_said(call: dict) -> str:
    """One attempt at a file: how it ended, the bounds it asked for and the size its end reported."""
    asked = ", ".join(f"{key} {value}" for key, value in call["requested"].items()) or "no bounds"
    got = call["returned"]
    if "numLines" in got and "totalLines" in got:
        size = f"{got['numLines']} of {got['totalLines']} lines"
    elif "chars" in got:
        size = f"{got['chars']:,} characters"
    else:
        size = ", ".join(f"{key} {value}" for key, value in got.items() if key != "truncated") or "size not reported"
    return f"{call['outcome']} ({asked}; {size}{', truncated' if got.get('truncated') else ''})"


def _shown(call: dict) -> str:
    """A call's target on one line, and a search's pattern after it, each marked when the hook shortened it."""
    shown = (" ".join(call["target"].split()) or "(no target)") + (" [cut]" if call["cut"] else "")
    if call["pattern"] is not None:
        # Quoted as JSON, so that two patterns that sought different text are never shown alike.
        sought = json.dumps(call["pattern"])  # in ASCII, so that no character in it can break the line
        shown += f", pattern {sought}" + (" [cut]" if call["pattern_cut"] else "")
    return shown


def _read_said(study: dict, path: str) -> str:
    """What was observed of one file: its read attempts, or why none can be counted."""
    if study["unseen"]:
        return "reads " + study["unseen"].split(":")[0]
    made = study["reads"].get(path, [])
    ok = sum(1 for call in made if call["outcome"] == "ok")
    return f"read attempts x{len(made)}, ok x{ok}" if made else "no read observed"


def _one(run: dict, records: list[dict]) -> dict:
    """Print one run in full, and return its study."""
    study = _study(run, records)
    calls, reads = study["calls"], study["reads"]
    print(f"run {run['dispatch_id']}")
    print(f"  {run['vendor']} {run['model']} {run['effort']}, {run['kind']}, {run['status']}, CLI {run['cli'] or '?'}")
    print(f"  ended {run['at']} after {run['seconds']} s")
    print(f"  tags: {', '.join(f'{key}={value}' for key, value in run['tags'].items()) or 'none'}")
    print(f"  tokens, as the CLI reported them: {_tokens(run['usage'], True)}")

    print(f"\ngiven: a prompt of {len(run['prompt']):,} characters, {len(run['prompt'].split()):,} words")
    print(f"  files it names by path: {len(study['named'])}")
    for path in study["named"]:
        print(f"    {_read_said(study, path):28} {path}")

    if study["unseen"]:
        print(f"\nobserved: {study['unseen']}")
    else:
        sessions = len({record.get("session", "") for record in records})
        print(f"\nobserved: {len(records)} hook record(s) carry this run's id, from {sessions} session(s)")
        ended = Counter(call["outcome"] for call in calls)
        print(f"  tool calls: {len(calls)}" + "".join(f", {count} {how}" for how, count in sorted(ended.items())))
        nested = sum(1 for call in calls if call["agent"])
        if nested:
            print(f"  {nested} of them were made by a native subagent of the worker")
        filed = sum(len(made) for made in reads.values())
        print(f"  file reads: {filed + len(study['unfiled'])} attempt(s)")
        print(f"    {filed} on {len(reads)} file(s), {filed - len(reads)} of them after a file's first")
        for path, made in sorted(reads.items(), key=lambda item: (-len(item[1]), item[0])):
            ranges = len({tuple(sorted(call["requested"].items())) for call in made})
            where = ("named" if path in study["named"] else "not named") + ", "
            where += "cited" if path in study["cited"] else "not cited"
            print(f"    {_shown(made[0])}: {len(made)} attempt(s), {ranges} range(s); {where}")
            for call in made:
                print(f"      {_attempt_said(call)}")
        if study["unfiled"]:
            print(f"    {len(study['unfiled'])} at a target that was shortened or missing, so at no file that is known")
        for call in study["unfiled"]:
            print(f"    {_shown(call)}: {_attempt_said(call)}")
        # Whether a pattern was kept is part of the key, as a search given no folder can seek text that reads
        # like a folder and its pattern.
        others = Counter(
            (call["name"], _shown(call), call["pattern"] is not None, call["outcome"])
            for call in calls
            if call["name"] not in FILE_READS
        )
        print(f"  other calls: {sum(others.values())}" + (", and what each read is not known" if others else ""))
        for (name, target, _, how), count in sorted(others.items()):
            print(f"    {name} x{count}, {how}: {target}")
        loaded = [record for record in records if record.get("kind") == "skill"]
        skills = sorted({f"{record.get('name', '')} ({record.get('how', '')})" for record in loaded})
        if skills:
            print(f"  skills loaded: {', '.join(skills)}")
        times = [record["t"] for record in records if "t" in record]
        given = [call["seconds"] for call in calls if isinstance(call.get("seconds"), (int, float))]
        if times:
            print(f"  first record to last: {max(times) - min(times):.1f} s")
        if given:
            print(f"  seconds its CLI gave for {len(given)} of {len(calls)} call(s): {sum(given):.1f}")
        else:
            print("  its CLI gave no seconds for a call")

    print(f"\ncited: an answer of {len(run['output']):,} characters")
    print(f"  files it names by path: {len(study['cited'])}")
    for path, lines in study["cited"].items():
        at = f" at line {', '.join(map(str, lines))}" if lines else ""
        print(f"    {_read_said(study, path):28} {path}{at}")

    print("\nnot known")
    cut = sum(1 for call in calls if call["cut"])
    sought = sum(1 for call in calls if call["pattern_cut"])
    for line in (
        f"the rest of {cut} target(s) that the hook shortened, and which file a read of one opened" if cut else "",
        f"the rest of {sought} search pattern(s) that the hook shortened" if sought else "",
        *NEVER_KNOWN,
    ):
        if line:
            print(f"  - {line}")
    return study


def _expected(source: str) -> dict[str, list[str]] | str:
    """The two lists of paths an `--expect` file holds, or why it could not be read as them."""
    lists: dict[str, list[str]] = {}
    try:
        table = tomllib.loads(Path(source).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return f"{type(error).__name__}: {error}"
    stray = sorted(set(table) - {"required", "unrelated"})
    if stray:
        return f"it holds {', '.join(stray)}, and only `required` and `unrelated` are read"
    for key in ("required", "unrelated"):
        paths = table.get(key, [])
        if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
            return f"`{key}` is not a list of paths"
        lists[key] = [posixpath.normpath(path.replace("\\", "/")) for path in paths]
    return lists


def _against(study: dict, lists: dict[str, list[str]], source: str) -> None:
    """Print what was observed of each path on a person's lists: the one part of the report that holds a judgement."""
    print(f"\nagainst {source}: a person's judgement of what the task needed. Nothing below measures relevance.")
    unseen = study["unseen"].split(":")[0]
    targeted: dict[str, Counter[str]] = {}
    for call in study["calls"]:
        if not _by_file(call) and not call["cut"]:
            targeted.setdefault(call["target"], Counter())[f"{call['name']} {call['outcome']}"] += 1
    other = sum(1 for call in study["calls"] if not _by_file(call))
    none = "no read observed" + (f", and what {other} other call(s) read is not known" if other else "")
    for key, lead in (
        ("required", "a file with no read observed may be a missed dependency, or one the worker knew another way"),
        ("unrelated", "a file with a read observed may be wasted range, or a check worth making"),
    ):
        print(f"  {key}: {lead}")
        for path in lists[key]:
            ends = Counter(call["outcome"] for call in study["reads"].get(path, []))
            said = ", ".join(f"{how} x{count}" for how, count in sorted(ends.items()))
            seen = [f"read attempts: {said}"] if ends else []
            if path in targeted:
                calls = ", ".join(f"{what} x{count}" for what, count in sorted(targeted[path].items()))
                seen.append(f"the target of {calls}, which for a search may be the text it sought")
            observed = f"reads {unseen}" if unseen else "; ".join(seen) or none
            named = "named in the prompt" if path in study["named"] else "not named in the prompt"
            cited = "cited in the answer" if path in study["cited"] else "not cited in the answer"
            print(f"    {path}: {observed}; {named}; {cited}")
    if unseen:
        print(f"  on neither list: reads {unseen}")
        return
    neither = sorted(set(study["reads"]) - {path for paths in lists.values() for path in paths})
    print(f"  on neither list, and so not judged: {len(neither)} file(s) with a read attempt")
    for path in neither:
        print(f"    {path}")


def reads(argv: list[str]) -> int:
    """The `--reads` report: every run in a row of counts, or the one run `argv` names in full."""
    expect = None
    if len(argv) == 3 and argv[1] == "--expect":
        argv, expect = argv[:1], argv[2]
    if len(argv) > 1 or expect == "" or any(not word or word.startswith("-") for word in argv):
        print(__doc__, file=sys.stderr)
        return 2
    lists = _expected(expect) if expect is not None else {}
    if isinstance(lists, str):
        print(f"dispatch: {expect} could not be read as two lists of paths ({lists})")
        return 2
    runs = entries()
    by_id: dict[str, list[dict]] = {}
    loose: set[tuple[str, str]] = set()
    for record in gatelog.entries(gatelog.SESSIONS):
        if record.get("dispatch_id"):
            by_id.setdefault(record["dispatch_id"], []).append(record)
        elif record.get("worker"):
            loose.add((record.get("tool", ""), record.get("session", "")))
    if not argv:
        return _summary(runs, by_id, len(loose))
    found = [run for run in runs if run.get("dispatch_id", "").startswith(argv[0])]
    if len(found) != 1:
        print(f"dispatch: {len(found)} runs have an id that starts {argv[0]}; `--reads` alone lists the ids")
        return 1
    study = _one(found[0], by_id.get(found[0]["dispatch_id"], []))
    if expect is not None:
        _against(study, lists, expect)
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--path"]:
        print(log_path())
        sys.exit(0)
    if sys.argv[1:2] == ["--reads"]:
        sys.stdout.reconfigure(errors="backslashreplace")  # a target can hold a character the console cannot print
        sys.exit(reads(sys.argv[2:]))
    sys.exit(tally())
