"""hook: what each tool's hooks call. It turns that tool's event into one shape and records it.

Usage, by a tool's hook wiring and never by hand, with the event's JSON on stdin:
    python tools/hook.py TOOL EVENT     TOOL is claude, chatgpt or gemini; EVENT is that tool's own name for it

The wiring is each tool's own file and holds nothing but this call: .claude/settings.json,
.codex/hooks.json and .agents/hooks.json. What an event means is decided here, once for all three.
Claude Code's and Codex's wiring run it in the background (`async`) for every event but a session's end, so a
call there waits for nothing. Antigravity has no background hook and sends two events a call, so a call there
waits for both. A session's end is not run in the background: Claude Code kills a background hook that is still
running when a `claude -p` run is torn down, and gives the hooks of `SessionEnd` 1.5 seconds between them, so
its entry runs in the foreground; Codex always runs `SessionEnd` to its end, with 1 second by default and 3 at
most, so .codex/hooks.json sets 3, and so does the flag tools/dispatch.py gives a worker.

A record goes to the session log, which tools/gatelog.py owns and tallies: `python tools/gatelog.py
--sessions`. One event makes these records:

    session    a session started or ended, with its model when the tool gives one. Claude Code and Codex
               report an end; Antigravity has no hook for one
    tool       a tool call started or ended: its name, its target, how it ended, its seconds when the tool
               gives them, and the subagent that made it, if one did
    skill      a skill was loaded: by the tool's own skill call, typed as a command, or by reading its
               SKILL.md
    subagent   a native subagent started or ended, with its type
    prompt     a message reached a Claude Code session: its time and session alone, never its text or its
               length. Claude Code sends the same event when a background task it ran ends, as a prompt made of
               `<task-notification>` blocks; a prompt made of those alone is no message and makes no record,
               so the end of `tools/idleq.py --wait` does not end the quiet it waited for

A session's start and its end keep why, as `why`: Claude Code's and Codex's own word for it, its `source` at a start
and its `reason` at an end, and the constant `startup` at Antigravity's start, whose event gives none. Claude Code's
end gives `clear`, `resume`, `logout`, `prompt_input_exit` or `other`; Codex's gives `other` today. A background
task is a background shell command, or a native subagent run in the background as it reports back. A prompt that
holds a message beside a notice is a message, and makes a record. A skill that Claude Code loads through a native
subagent's `skills:` field makes no skill record, since none of the three happens: the `lead` agent's load of
`work-issue` is not counted, and its records give its type instead.

A target is a path, the start of a command, or a name. A relative path is taken from the working folder the
event names, or from the root of this checkout when the event names none, and is kept as the repo names it
when it lies inside the repo, or else as the full path it was taken to be. A search given a path as well as
a pattern, as Claude Code's Grep and Glob are, is aimed at the path, and its `pattern` is kept beside it,
shortened as a target is and marked by `pattern_cut`. A file's content and a command's output are never
kept. `target_cut` marks a target shortened here. `requested` holds numeric read or search bounds;
`returned` holds counts and truncation flags from the response, using the CLI's field names. A text
response contributes its length in characters (`chars`). These measure what reached the hook, not tokens
or what the model saw. Missing measurements are unknown. No hook reports tokens: the end of a Claude Code
`Agent` call keeps no count of them among its sizes.

What each tool's hooks give, and what each cannot:

    claude     The model at a session's start, when given; a headless start gave none. A session's end, with
               its reason. A tool call's end alone, failed or not, with its seconds. A skill by the `Skill`
               call or the command typed. A native subagent's start and its end. A message that reaches the
               session, by `UserPromptSubmit`
    chatgpt    A worker gets the same six calls as .codex/hooks.json makes, as flags from tools/dispatch.py.
               The model in every event. A session's end for the main thread alone, its reason always `other`
               today. A tool call's start and its end: no exit status, and no end for a call that errors. A
               skill by a command that reads its SKILL.md. A native subagent's start and its end. No message:
               not wired
    gemini     The model in every event. No session's end: its `Stop` fires when a turn's loop ends. A tool
               call's start and its end, with an error or an exit code. A skill by a read of its SKILL.md. A
               native subagent by the call that starts it, and by its own stop. No message: not wired

Where no hook reports a thing, nothing stands in for it: no vendor's transcript is read, since each has its own
format and its vendor calls it unstable (Tyler, 2026-12-09). So a skill that Codex or Antigravity uses with no
read of its SKILL.md and no command that names that file is not recorded, nor is a skill typed as a command in
Codex. A Codex command is taken for a load by its text alone: one whose text holds `skills/NAME/SKILL.md` makes
a skill record whether or not it read the file, and one that reads the file by another path makes none.

Every record carries `worktree`: the root of the worktree of this repository that the session runs in,
which is the one that holds its working folder as the tool's event gives it. It is "" when that folder
lies in no worktree of this repository. A tool call aimed at a path also carries `target_worktree`, the
worktree that holds the path, when one of this repository does: a lead works in its issue's worktree by
path while its session's working folder stays where the session started. A shell command names no path,
so nothing records which worktree it changed.

This script decides nothing yet: it allows every call and records. It never stops a call. If an event
cannot be read or recorded it prints why on stderr, gives the tool the answer that lets the call go on,
and exits 0.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gatelog  # noqa: E402

ROOT = gatelog.ROOT
# The most of a command, a pattern or a path outside the repo that a record keeps.
CUT = 120
SKILL = re.compile(r"skills[\\/]+([\w.-]+)[\\/]+SKILL\.md")
PATCHED = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.MULTILINE)
EXITED = re.compile(r"Command exited with code (\d+)")
# What Claude Code sends as a prompt when a background task ends. A block holds no tag of another, so it never
# spans the text between two blocks, and a long run of them is read once over.
NOTICE = re.compile(r"<task-notification>(?:(?!</?task-notification>).)*</task-notification>", re.DOTALL)
SPAWNED = re.compile(r'"conversationId":\s*"([^"]+)"')
PATHS = ("file_path", "path", "Path", "notebook_path")
NAMES = ("command", "CommandLine", "skill", "subagent_type", "TypeName", "task_name", "url", "Url", "pattern", "query")
# The numbers a read or a search may be bounded by: Claude Code's first three, Antigravity's last three.
BOUNDS = ("offset", "limit", "head_limit", "StartLine", "EndLine", "ByteOffset")


def _path(given: str, base: str) -> tuple[str, bool]:
    """A path as the repo names it, when it is inside the repo. A relative one is taken from the folder `base`.

    A path outside the repo is kept as it was given, but a relative one as the full path it was taken to be,
    since the folder it was taken from is not kept.
    """
    kept = given
    try:
        full = (Path(base) / given).resolve()
        kept = given if Path(given).is_absolute() else str(full)
        return full.relative_to(ROOT).as_posix(), False
    except (ValueError, OSError, RuntimeError):
        return kept[:CUT], len(kept) > CUT


def _worktree(place: str, base: str = "") -> str:
    """The root of the worktree of this repository that holds a place, or "" when none does.

    A place is a path, taken from the folder `base` when it is relative. Its worktree is the nearest folder
    at or above it that has a `.git`.
    """
    if not place:
        return ""
    try:
        here = (Path(base) / place).resolve()
        for folder in (here, *here.parents):
            if (folder / ".git").exists():
                return folder.as_posix() if gatelog.common_dir(folder) == gatelog.log_dir() else ""
    except Exception:  # noqa: BLE001 - a record is kept whether or not its worktree can be found
        pass
    return ""


def _target(name: str, given: object, base: str) -> tuple[str, str, bool, str]:
    """What a call was aimed at, the text a skill's path would be found in, and the path it names, as given.

    A relative path is taken from the folder `base`.
    """
    if not isinstance(given, dict):
        return "", "", False, ""
    if name == "apply_patch":
        files = PATCHED.findall(str(given.get("command", "")))
        target, cut = _path(files[0].strip(), base) if files else ("", False)
        return target, "", cut, files[0].strip() if files else ""
    for key in PATHS:
        if isinstance(given.get(key), str):
            target, cut = _path(given[key], base)
            return target, given[key], cut, given[key]
    for key in NAMES:
        if isinstance(given.get(key), str):
            return given[key][:CUT], given[key], len(given[key]) > CUT, ""
    return "", "", False, ""


def _counts(data: dict, keys: tuple[str, ...]) -> dict:
    return {k: data[k] for k in keys if type(data.get(k)) is int and data[k] >= 0}


def _returned(response: object) -> dict:
    """Only measurements. A structured result can include a path, source text or command output."""
    if isinstance(response, str):
        return {"chars": len(response)}
    if not isinstance(response, dict):
        return {}
    file = response.get("file")
    data = file if isinstance(file, dict) else response
    counts = _counts(data, ("startLine", "numLines", "totalLines", "numFiles", "numMatches"))
    for key in ("content", "output", "stdout", "stderr"):
        if isinstance(data.get(key), str):
            counts[f"{key}_chars"] = len(data[key])
    if isinstance(response.get("truncated"), bool):
        counts["truncated"] = response["truncated"]
    return counts


def _call(
    phase: str, name: str, given: object, call: str, result: str = "", seconds: float | None = None,
    *, response: object = None, cwd: object = "",
) -> list:
    """A tool call's record, and beside its end a skill's record when the call loaded one.

    `cwd` is the session's working folder, which a relative path is taken from. When the event gives none, the
    root of this checkout stands in, since the adapter may run in a folder below it, as Antigravity's does.
    """
    base = cwd if isinstance(cwd, str) and cwd else str(ROOT)
    target, text, cut, path = _target(name, given, base)
    event = {"kind": "tool", "phase": phase, "call": call, "name": name, "target": target, "target_cut": cut}
    made = [event]
    named = isinstance(given, dict) and any(isinstance(given.get(key), str) for key in PATHS)
    if named and isinstance(given.get("pattern"), str):
        # A search given a folder is aimed at the folder, and what it sought would be lost without this.
        event |= {"pattern": given["pattern"][:CUT], "pattern_cut": len(given["pattern"]) > CUT}
    if isinstance(given, dict) and name in ("Read", "read_file", "Grep"):
        if requested := _counts(given, BOUNDS):
            event["requested"] = requested
    if phase == "end":
        event["result"] = result
        if returned := _returned(response):
            event["returned"] = returned
        if seconds is not None:
            event["seconds"] = seconds
        read = SKILL.search(text)
        if name == "Skill" and target:
            made.append({"kind": "skill", "name": target, "how": "tool"})
        elif read and result != "failed":
            made.append({"kind": "skill", "name": read[1], "how": "read"})
    if aimed := _worktree(path, base):
        event["target_worktree"] = aimed
    return made


def _claude(event: str, data: dict) -> tuple[dict, list]:
    who = {"session": data.get("session_id", ""), "model": data.get("model", "")}
    who |= {"agent": data.get("agent_id", ""), "agent_type": data.get("agent_type", "")}
    if event == "SessionStart":
        return who | {"agent_type": ""}, [{"kind": "session", "phase": "start", "why": data.get("source", "")}]
    if event == "SessionEnd":
        return who | {"agent_type": ""}, [{"kind": "session", "phase": "end", "why": data.get("reason", "")}]
    if event == "PostModelSwitch":
        return who | {"model": data.get("to_model", "")}, [{"kind": "session", "phase": "model", "why": "switch"}]
    if event in ("PostToolUse", "PostToolUseFailure"):
        seconds = data["duration_ms"] / 1000 if isinstance(data.get("duration_ms"), (int, float)) else None
        result = "ok" if event == "PostToolUse" else "failed"
        call = data.get("tool_use_id", "")
        return who, _call(
            "end", data.get("tool_name", ""), data.get("tool_input"), call, result, seconds,
            response=data.get("tool_response"), cwd=data.get("cwd"),
        )
    if event in ("SubagentStart", "SubagentStop"):
        return who, [{"kind": "subagent", "phase": "start" if event == "SubagentStart" else "end"}]
    if event == "UserPromptExpansion" and data.get("expansion_type") == "slash_command":
        return who, [{"kind": "skill", "name": data.get("command_name", ""), "how": "typed"}]
    if event == "UserPromptSubmit":
        # The text is read for this test alone and kept nowhere.
        said = data.get("prompt")
        if isinstance(said, str) and NOTICE.search(said) and not NOTICE.sub("", said).strip():
            return who, []
        return who, [{"kind": "prompt"}]
    return who, []


def _chatgpt(event: str, data: dict) -> tuple[dict, list]:
    who = {"session": data.get("session_id", ""), "model": data.get("model", "")}
    who |= {"agent": data.get("agent_id", ""), "agent_type": data.get("agent_type", "")}
    if event == "SessionStart":
        return who, [{"kind": "session", "phase": "start", "why": data.get("source", "")}]
    if event == "SessionEnd":
        # Codex sends an end for the main thread alone, never for a subagent.
        return who, [{"kind": "session", "phase": "end", "why": data.get("reason", "")}]
    if event in ("PreToolUse", "PostToolUse"):
        # Codex gives an end no exit status, and no end at all to a call that errors.
        phase, result = ("start", "") if event == "PreToolUse" else ("end", "ended")
        return who, _call(
            phase, data.get("tool_name", ""), data.get("tool_input"), data.get("tool_use_id", ""), result,
            response=data.get("tool_response"), cwd=data.get("cwd"),
        )
    if event in ("SubagentStart", "SubagentStop"):
        return who, [{"kind": "subagent", "phase": "start" if event == "SubagentStart" else "end"}]
    return who, []


def _gemini(event: str, data: dict) -> tuple[dict, list]:
    own = data.get("conversationId", "")
    root = data.get("rootConversationId") or own
    # A subagent is a conversation of its own under the root one, and nothing names its type inside it.
    who = {"session": root, "model": data.get("modelName", ""), "agent": own if own != root else "", "agent_type": ""}
    call = data.get("toolCall") if isinstance(data.get("toolCall"), dict) else {}
    name, given = call.get("name", ""), call.get("args")
    if event == "SessionStart" and not who["agent"]:
        return who, [{"kind": "session", "phase": "start", "why": "startup"}]
    if event == "Stop" and who["agent"]:
        return who, [{"kind": "subagent", "phase": "end"}]
    if event == "PreToolUse":
        return who, _call("start", name, given, call.get("id", ""), cwd=data.get("cwd"))
    if event == "PostToolUse":
        said = str(data.get("result", ""))
        exited = EXITED.match(said)
        failed = bool(data.get("error")) or bool(exited and exited[1] != "0")
        made = _call(
            "end", name, given, call.get("id", ""), "failed" if failed else "ok",
            response=data.get("result"), cwd=data.get("cwd"),
        )
        if name == "invoke_subagent" and not failed and isinstance(given, dict):
            started = SPAWNED.findall(said)
            asked = given.get("Subagents") if isinstance(given.get("Subagents"), list) else [given]
            for index, one in enumerate(asked):
                kind = one.get("TypeName", "") if isinstance(one, dict) else ""
                agent = started[index] if index < len(started) else ""
                made.append({"kind": "subagent", "phase": "start", "agent": agent, "agent_type": kind})
        return who, made
    return who, []


READERS = {"claude": _claude, "chatgpt": _chatgpt, "gemini": _gemini}


def _answer(tool: str, event: str) -> str:
    """What the tool must be told for the call to go on. Antigravity reads a decision; the others need none."""
    if tool != "gemini":
        return ""
    return '{"decision": "allow"}' if event == "PreToolUse" else "{}"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in READERS:
        print(__doc__, file=sys.stderr)
        return 2
    tool, event = argv
    try:
        data = json.loads(sys.stdin.read() or "{}")
        data = data if isinstance(data, dict) else {}
        who, made = READERS[tool](event, data)
        if made:
            # Each tool's event names the session's working folder `cwd`. Antigravity's is empty in a
            # session with no workspace, and the folder this adapter was started in stands in for it.
            cwd = data.get("cwd")
            held = _worktree(cwd if isinstance(cwd, str) and cwd else ".")
            for one in made:
                one["worktree"] = held
        gatelog.session_records(tool, who, made)
    except Exception as error:  # noqa: BLE001 - a hook that cannot record must not stop the call
        print(f"hook: not recorded: {tool} {event} ({type(error).__name__}: {error})", file=sys.stderr)
    print(_answer(tool, event), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
