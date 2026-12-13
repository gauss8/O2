"""hook: what each tool's hooks call. It turns that tool's event into one shape and records it.

Usage, by a tool's hook wiring and never by hand, with the event's JSON on stdin:
    python tools/hook.py TOOL EVENT     TOOL is claude, chatgpt or gemini; EVENT is that tool's own name for it

The wiring is each tool's own file and holds nothing but this call: .claude/settings.json,
.codex/hooks.json and .agents/hooks.json. What an event means is decided here, once for all three.

A record goes to the session log, which tools/gatelog.py owns and tallies: `python tools/gatelog.py
--sessions`. One event makes these records:

    session    a session started, with its model when the tool gives one
    tool       a tool call started or ended: its name, its target, how it ended, its seconds when the tool
               gives them, and the subagent that made it, if one did
    skill      a skill was loaded: by the tool's own skill call, typed as a command, or by reading its
               SKILL.md
    subagent   a native subagent started or ended, with its type

A target is a path, the start of a command, or a name. A file's content and a command's output are never
kept. What each tool cannot report is listed in docs/design/harness.md, "What is recorded".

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
SPAWNED = re.compile(r'"conversationId":\s*"([^"]+)"')
PATHS = ("file_path", "path", "Path", "notebook_path")
NAMES = ("command", "CommandLine", "skill", "subagent_type", "TypeName", "task_name", "url", "Url", "pattern", "query")


def _path(given: str) -> str:
    """A path as the repo names it, when it is inside the repo."""
    try:
        return Path(given).resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return given[:CUT]


def _target(name: str, given: object) -> tuple[str, str]:
    """What a call was aimed at, and the text a skill's path would be found in."""
    if not isinstance(given, dict):
        return "", ""
    if name == "apply_patch":
        files = PATCHED.findall(str(given.get("command", "")))
        return (_path(files[0].strip()) if files else ""), ""
    for key in PATHS:
        if isinstance(given.get(key), str):
            return _path(given[key]), given[key]
    for key in NAMES:
        if isinstance(given.get(key), str):
            return given[key][:CUT], given[key]
    return "", ""


def _call(phase: str, name: str, given: object, call: str, result: str = "", seconds: float | None = None) -> list:
    """A tool call's record, and beside its end a skill's record when the call loaded one."""
    target, text = _target(name, given)
    made = [{"kind": "tool", "phase": phase, "call": call, "name": name, "target": target}]
    if phase == "end":
        made[0]["result"] = result
        if seconds is not None:
            made[0]["seconds"] = seconds
        read = SKILL.search(text)
        if name == "Skill" and target:
            made.append({"kind": "skill", "name": target, "how": "tool"})
        elif read and result != "failed":
            made.append({"kind": "skill", "name": read[1], "how": "read"})
    return made


def _claude(event: str, data: dict) -> tuple[dict, list]:
    who = {"session": data.get("session_id", ""), "model": data.get("model", "")}
    who |= {"agent": data.get("agent_id", ""), "agent_type": data.get("agent_type", "")}
    if event == "SessionStart":
        return who | {"agent_type": ""}, [{"kind": "session", "phase": "start", "why": data.get("source", "")}]
    if event == "PostModelSwitch":
        return who | {"model": data.get("to_model", "")}, [{"kind": "session", "phase": "model", "why": "switch"}]
    if event in ("PostToolUse", "PostToolUseFailure"):
        seconds = data["duration_ms"] / 1000 if isinstance(data.get("duration_ms"), (int, float)) else None
        result = "ok" if event == "PostToolUse" else "failed"
        call = data.get("tool_use_id", "")
        return who, _call("end", data.get("tool_name", ""), data.get("tool_input"), call, result, seconds)
    if event in ("SubagentStart", "SubagentStop"):
        return who, [{"kind": "subagent", "phase": "start" if event == "SubagentStart" else "end"}]
    if event == "UserPromptExpansion" and data.get("expansion_type") == "slash_command":
        return who, [{"kind": "skill", "name": data.get("command_name", ""), "how": "typed"}]
    return who, []


def _chatgpt(event: str, data: dict) -> tuple[dict, list]:
    who = {"session": data.get("session_id", ""), "model": data.get("model", "")}
    who |= {"agent": data.get("agent_id", ""), "agent_type": data.get("agent_type", "")}
    if event == "SessionStart":
        return who, [{"kind": "session", "phase": "start", "why": data.get("source", "")}]
    if event in ("PreToolUse", "PostToolUse"):
        # Codex gives an end no exit status, and no end at all to a call that errors.
        phase, result = ("start", "") if event == "PreToolUse" else ("end", "ended")
        return who, _call(phase, data.get("tool_name", ""), data.get("tool_input"), data.get("tool_use_id", ""), result)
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
        return who, _call("start", name, given, call.get("id", ""))
    if event == "PostToolUse":
        said = str(data.get("result", ""))
        exited = EXITED.match(said)
        failed = bool(data.get("error")) or bool(exited and exited[1] != "0")
        made = _call("end", name, given, call.get("id", ""), "failed" if failed else "ok")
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
        who, made = READERS[tool](event, data if isinstance(data, dict) else {})
        gatelog.session_records(tool, who, made)
    except Exception as error:  # noqa: BLE001 - a hook that cannot record must not stop the call
        print(f"hook: not recorded: {tool} {event} ({type(error).__name__}: {error})", file=sys.stderr)
    print(_answer(tool, event), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
