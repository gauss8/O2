"""dispatch: run one vendor's CLI headless on a prompt, read-only, and record the run.

Usage, from the repo root:
    python tools/dispatch.py            tally: runs per vendor, model and kind, how many failed, mean seconds
    python tools/dispatch.py --path     print where the run log is kept

Every run of a vendor's model by a harness tool goes through `run()`, so one log shows what each vendor and
model did. tools/council.py is its first caller.

The three CLIs, each unmodified and signed in with its own plan:
    claude    claude -p     the prompt on stdin; only the Read, Glob and Grep tools; no MCP servers
    chatgpt   codex exec    the prompt on stdin; the read-only sandbox; the user's config.toml ignored,
                            so on Windows the sandbox is named here, or codex refuses every read
    gemini    agy -p        the prompt as an argument, which is what caps a prompt's length; plan mode,
                            because agy's docs say a run with no mode named picks auto, which
                            approves edits
A worker may read the repo and changes nothing. It is signed out of gh as well: GH_CONFIG_DIR names an empty
folder for it, and no token variable of gh's reaches it, so a worker that has a shell still cannot write to
GitHub as the dev. READS says what each CLI reads with under those flags, for a
prompt to tell its worker. harness/models.toml names the models and each vendor's
default effort; a caller may ask for another of EFFORTS. It also says which model a brief's tier means for a
vendor: `tier()`.

The log is JSON lines beside the gate log, in the git common directory (shared by every worktree, never
committed), a new file each month, `o2-runs-YYYY-MM.jsonl`; nothing deletes one. It holds one object per run
with the time, kind, vendor, model, effort, CLI version, status, seconds, the caller's tags, the token counts
the CLI reported, the prompt, the output and the error. A status is `ok`, `failed`, `timeout`, `missing` (the
CLI is not installed), `refused` or `stopped` (the caller's `stop` said to end the run, and its CLI was killed).

A dispatched worker cannot dispatch: `run()` refuses inside one, so a council seat cannot convene a council.
"""

from __future__ import annotations

import functools
import json
import os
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
from dataclasses import dataclass
from pathlib import Path

import gatelog

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "harness" / "models.toml"
NAME = "o2-runs-{month}.jsonl"
# The one file the log was before it had a file each month. It is still read, first.
FIRST = "o2-runs.jsonl"
CLI = {"claude": "claude", "chatgpt": "codex", "gemini": "agy"}
# Windows caps a command line at 32,767 characters and agy takes its prompt as an argument. The cap holds
# for every vendor, so the same prompt can always go to all three.
MAX_PROMPT = 30_000
# What a worker reads with under the flags `_command()` gives its CLI: a prompt tells its worker, so that it
# makes no other call. The three differ, and agy's was read off its runs: plan mode declines `run_command`,
# its one way to list or to search, and a run with a declined call returns no answer. A flag that moves in
# `_command()` moves its line here.
READS = {
    "claude": (
        "the Read, Glob and Grep tools: open a file, find files by a pattern, search what files hold. "
        "No shell command."
    ),
    "chatgpt": (
        "shell commands that only read, in a sandbox that refuses a write: print a file, list a folder, "
        "search the repository."
    ),
    "gemini": (
        "`read_file` alone: open a file by its path. `run_command` is declined here, and nothing lists a "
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


@dataclass(frozen=True)
class Run:
    """One finished run. `output` is empty unless `status` is ok."""

    vendor: str
    model: str
    effort: str
    status: str
    output: str
    error: str
    seconds: float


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
    """Every recorded run, oldest first."""
    folder = gatelog.log_dir()
    found = []
    for path in [folder / FIRST, *sorted(folder.glob(NAME.format(month="*")))]:
        if path.exists():
            found += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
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
) -> Run:
    """Run `vendor`'s model `name`, a row of harness/models.toml, on the prompt; record the run and return it.

    `effort` is one of EFFORTS, or empty for the vendor's default. `kind` names the caller's task and `tags`
    are the caller's own labels; both go into the record unread. `stop` is asked before the CLI is started
    and every POLL seconds while it runs, and the run ends `stopped` once it answers true.
    Never raises for a run that went wrong: the status says how it ended. What does pass through is an
    interrupt from the keyboard, and the CLI is killed before it does.
    """
    table = models()
    model = table[vendor][name]
    effort = effort or table["effort"][vendor]
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="o2-dispatch-", ignore_cleanup_errors=True) as folder:
        status, output, error, usage = _attempt(vendor, model, effort, prompt, Path(folder), timeout, stop)
    done = Run(vendor, model, effort, status, output.strip() if status == "ok" else "", error, _since(started))
    _record(done, kind, tags or {}, prompt, usage)
    return done


def _since(started: float) -> float:
    return round(time.monotonic() - started, 1)


def _attempt(
    vendor: str, model: str, effort: str, prompt: str, folder: Path, timeout: int, stop: Callable[[], bool] | None
) -> tuple[str, str, str, dict]:
    """Start the CLI and wait for it. Returns the status, the output, the error and the token counts."""
    if os.environ.get(INSIDE):
        return "refused", "", "a dispatched worker cannot dispatch", {}
    program = shutil.which(CLI[vendor])
    if program is None:
        return "missing", "", f"{CLI[vendor]} is not on PATH", {}
    if len(prompt) > MAX_PROMPT:
        return "failed", "", f"the prompt is {len(prompt):,} characters; the cap is {MAX_PROMPT:,}", {}
    if stop is not None and stop():
        return "stopped", "", "its caller ended the run before its CLI was started", {}
    answer = folder / "answer.txt"
    arguments, piped = _command(vendor, model, effort, prompt, answer)
    env = {key: value for key, value in os.environ.items() if key not in (*LEAD_SESSION, *GH_TOKENS)}
    # An empty folder, and not the variable dropped: with none set, gh reads the user's own folder, and whatever
    # account is signed in there.
    signed_out = folder / "gh"
    signed_out.mkdir()
    env |= {INSIDE: "1", "O2_AGENT": vendor, "GH_CONFIG_DIR": str(signed_out)}
    # Files, not pipes: a killed CLI's children can hold a pipe open and hang the read.
    (folder / "in.txt").write_text(piped, encoding="utf-8")
    with (
        (folder / "in.txt").open("rb") as source,
        (folder / "out.txt").open("wb") as out,
        (folder / "err.txt").open("wb") as err,
    ):
        process = subprocess.Popen([program, *arguments], cwd=ROOT, env=env, stdin=source, stdout=out, stderr=err)
        try:
            code = _wait(process, timeout, stop)
        except BaseException:
            _stop(process)
            raise
    if code is None:
        return "timeout", "", f"no answer in {timeout} s", {}
    if code == STOPPED:
        return "stopped", "", "its caller ended the run", {}
    stdout = (folder / "out.txt").read_text(encoding="utf-8", errors="replace")
    stderr = (folder / "err.txt").read_text(encoding="utf-8", errors="replace")
    try:
        output, usage, fault = READERS[vendor](stdout, stderr, answer)
    except (ValueError, OSError) as error:
        output, usage, fault = "", {}, f"its output could not be read ({type(error).__name__})"
    counts = {key: value for key, value in usage.items() if isinstance(value, int)}
    if code != 0 or fault or not output.strip():
        return "failed", "", f"exit {code}; {fault or 'no answer'}; {stderr.strip()[-600:]}", counts
    return "ok", output, "", counts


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


def _command(vendor: str, model: str, effort: str, prompt: str, answer: Path) -> tuple[list[str], str]:
    """The CLI's arguments for a read-only headless run, and the text for its stdin."""
    if vendor == "claude":
        tools = ["--tools", "Read,Glob,Grep", "--disable-slash-commands", "--strict-mcp-config"]
        ask = ["-p", "--model", model, "--effort", effort, "--output-format", "json", "--no-session-persistence"]
        return [*ask, *tools], prompt
    if vendor == "chatgpt":
        quiet = ["--ephemeral", "--ignore-user-config", "-c", "approval_policy=never"]
        if sys.platform == "win32":
            # Ignoring the user's config drops its Windows sandbox, and with no sandbox named codex
            # refuses every command, file reads included.
            quiet += ["-c", 'windows.sandbox="elevated"']
        ask = ["exec", "-s", "read-only", "-m", model, "-c", f"model_reasoning_effort={effort}"]
        return [*ask, *quiet, "-o", str(answer), "-"], prompt
    # agy has no effort setting of its own for a model: the effort is the end of the model's name.
    return ["--model", f"{model}-{effort}", "--output-format", "json", "--mode", "plan", f"-p={prompt}"], ""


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


def _record(done: Run, kind: str, tags: dict[str, str], prompt: str, usage: dict) -> None:
    """Append the run to the log. Never raises: a run's result must not depend on whether it was logged."""
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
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
    }
    try:
        with _WRITING, log_path().open("a", encoding="utf-8") as log:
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


if __name__ == "__main__":
    if sys.argv[1:] == ["--path"]:
        print(log_path())
        sys.exit(0)
    sys.exit(tally())
