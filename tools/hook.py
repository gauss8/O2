"""hook: what each tool's hooks call. It turns that tool's event into one shape and records it, and in Claude
Code it is the guard on what a worker a lead starts may change, and on how any agent waits.

Usage, by a tool's hook wiring and never by hand, with the event's JSON on stdin:
    python tools/hook.py TOOL EVENT     TOOL is claude, chatgpt or gemini; EVENT is that tool's own name for it

The wiring is each tool's own file and holds nothing but this call: .claude/settings.json,
.codex/hooks.json and .agents/hooks.json. What an event means is decided here, once for all three.
Claude Code's and Codex's wiring run it in the background (`async`) for every event but a session's end, so a
call there waits for nothing; but Claude Code's `PreToolUse`, wired for the tools the guard holds alone, whose
answer the call waits for, up to 10 seconds. That entry ends `|| exit 1`, so that no way the adapter fails to
start exits 2, on which Claude Code blocks the call. Antigravity has no background hook and sends two events a
call, so a call there waits for both. A session's end is not run in the background: Claude Code kills a
background hook that is still running when a `claude -p` run is torn down, and gives the hooks of `SessionEnd`
1.5 seconds between them, so its entry runs in the foreground; Codex always runs `SessionEnd` to its end, with
1 second by default and 3 at most, so .codex/hooks.json sets 3, and so does the flag tools/dispatch.py gives a
worker.

A record goes to the session log, which tools/gatelog.py owns and tallies: `python tools/gatelog.py
--sessions`. One event makes these records:

    session    a session started or ended, with its model when the tool gives one. Claude Code and Codex
               report an end; Antigravity has no hook for one
    tool       a tool call started or ended: its name, its target, how it ended, its seconds when the tool
               gives them, and the subagent that made it, if one did; and under `gate` what the guard said
               of a call it refused or could not place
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
               its reason. A tool call's end alone, failed or not, with its seconds, and the start of a call
               the guard refused or could not place. A skill by the `Skill` call or the command typed. A
               native subagent's start and its end. A message that reaches the session, by `UserPromptSubmit`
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

The guard (Tyler, 2026-12-19). In Claude Code a worker that a lead starts as a native subagent is held to what
its kind may change, and a call outside that is refused before it runs. The kind is the agent's type, which every
event of a subagent carries as `agent_type`: the `name` of its definition under .claude/agents/. The `work-issue`
skill's `build.md` says which type a lead starts each worker as. No event names the agent that started another,
so a type is held whoever starts it. So that every worker a lead starts is held, a `lead`'s own `Agent` call is
held to these three types: one for any other type, a fork and `general-purpose` among them, is refused, and so is
one that names no type, which the Agent tool starts as `general-purpose`. The lead's other calls, the main
agent's and those of every other type are held by the next rule alone.

A wait (Tyler, 2026-12-20, issue #301). Every agent, the main agent among them and whatever its type, is refused a
foreground `Bash` or `PowerShell` call that waits by sleeping: a sleep inside a loop, of any length, or sleeps
outside one that sum to over 10 seconds, so that it waits by its work's end instead. This rule is judged first;
when it refuses nothing, the agent-type rules run. A call with `run_in_background` and a `Monitor` call are not
held, since their end reaches the agent as a notice. A sleep is bash's `sleep`, PowerShell's `Start-Sleep`, its
`sleep`, `timeout` and `[...]::Sleep`, and a `python -c` whose code calls `sleep(`; a loop is bash's `while`,
`until`, `for` and `select` to their `done`, PowerShell's block of a `while`, `do`, `for`, `foreach` and
`ForEach-Object`, and a `while` or `until` condition's substitutions. Not held: a sleep the line does not show,
in a script, a `bash -c`, a `powershell -Command` or a here-document fed to `python -`; a length the line does not
show, as `sleep $N`, which counts as none; and a line the splitter cannot read, which goes on with no record.

    lead         starts an agent only as a `reader`, a `doc-keeper` or a `builder`; in all else not held
    reader      writes and edits no file (`Write`, `Edit`, `NotebookEdit`), starts no agent (`Agent`), and
                 runs only shell commands that read (`Bash`, `PowerShell`, `Monitor`)
    doc-keeper   writes and edits files only under `docs/` of a worktree; in all else as a `reader`
    either       writes no gate file that `LEADS` names, a manifest, a lock, a lint file or an instruction
                 file, and none under a `.cargo` folder: those are the lead's, wherever they are
    builder      writes and edits files only under `crates/` of a worktree, and starts no agent. Of its shell
                 commands only `git` and `gh` are held, to their forms on the read list: a read is no change,
                 so the brief's narrower list of them stays the brief's. A shell command names no path, so
                 `cat > file`, a script and `rm` pass: the lead's reading of `git status` is what finds those

A path's worktree is the nearest folder above it that holds a `.git`, of whatever repository: the guard does not
know which worktree is the issue's, and what a `doc-keeper` changes in a file under `docs/` is another gate's to
hold, as `decisions-append` holds a ruling at a push. A shell command only reads when it splits into simple
commands whose programs are each on the read list, `READS` and the tables beside it, and no redirect writes a
file. `_split` says what the splitter knows, and a line it cannot read is not shown to read: a `reader` and a
`doc-keeper` are refused it, and a `builder` is not, since nothing is shown. A shell function is refused, since no
line shows when it runs; under `xargs` only a program that no flag makes write passes; and of `python` only a
harness tool of `PY_READS` passes, named by a path that ends at the `tools/` of a root of this repository, which a
line shows when it gives the full path or opens with one plain `cd`. A program is named with no folder. The list
holds a program by its name, its flags and, for `sed` and `awk`, a look at its script, each as the line is
written: what a program does beyond those, and what the shell fills in for a `$name` among its arguments, is not
held. A tool the wiring does not name, an MCP tool among them, is not held either.

A refusal is Claude Code's `deny` on stdout: the rule, from `RULES` or the wait's `SLEPT`, then what was
refused. It leaves a `tool` record of the call's start with `gate: refused`, the rule's id as `rule` and the
reason as `why`; Claude Code sends no end for a call that did not run. The guard refuses only a call it has
placed. A held worker's call that holds too little to place, no path or no command, and one on which the guard
itself fails, goes on and leaves the same record with `gate: not placed`. An event the guard does not know, an
agent or a tool it cannot name, a wait it cannot judge, and an event that cannot be decoded get no answer and no
record. `python tools/gatelog.py --sessions`
tallies what was refused, by rule, and what was not placed.

In Codex and Antigravity nothing holds the rule yet. A lead there starts no builder, no doc-keeper and no reader
(`build.md`, the `keep-docs` skill), so it has no such worker to hold. Codex's `PreToolUse` is wired in the
background, where no answer stops a call, and Antigravity's event gives a subagent no type.

But for a refusal, this script never stops a call. If an event cannot be read or recorded it prints why on
stderr, gives the tool the answer that lets the call go on, and exits 0. It never exits 2, on which Claude Code
blocks the call.
"""

from __future__ import annotations

import ast
import itertools
import json
import math
import os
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


# The agent types the guard holds, each with the folder of a worktree its file writes stay under: "" is nowhere.
HELD = {"reader": "", "doc-keeper": "docs/", "builder": "crates/"}
# The type the main agent starts a lead as, whose own `Agent` call may start only a type that `HELD` names.
LEAD = "lead"
# Each held type's rule, the lead's among them: its id in the logs, and the sentence a refusal opens with.
RULES = {
    LEAD: (
        "lead-held",
        "A `lead` starts each worker as a `reader`, a `doc-keeper` or a `builder` (Tyler, 2026-12-19), the types "
        "tools/hook.py holds, so that no worker it starts changes what its kind may not. Start it as one of the "
        "three: \"A worker's type\" in the work-issue skill's build.md says which.",
    ),
    "reader": (
        "reader-held",
        "A `reader` changes nothing (Tyler, 2026-12-19): it writes and edits no file, runs only shell commands "
        "that read, by the read list of tools/hook.py, and starts no agent. Put what must change in your report: "
        "the lead makes it.",
    ),
    "doc-keeper": (
        "doc-keeper-held",
        "A `doc-keeper` writes files only under `docs/` of its worktree (Tyler, 2026-12-19), runs only shell "
        "commands that read, by the read list of tools/hook.py, and starts no agent. A line another file needs "
        "goes under `Could not place`.",
    ),
    "builder": (
        "builder-held",
        "A `builder` writes files only under `crates/` of its worktree (Tyler, 2026-12-19), runs of `git` and "
        "`gh` only what reads, by the read list of tools/hook.py, and starts no agent. A change elsewhere goes "
        "under `Left to the lead`.",
    ),
}
# The rule that holds every agent, whatever its type: its id in the logs, and the sentence a refusal opens with.
SLEPT = (
    "foreground-sleep",
    "An agent waits by its work's end, never by sleeping in the foreground, in a loop or for over 10 s (Tyler, "
    "2026-12-20). End your turn: Claude Code's notice of a worker's or a background command's end wakes you. Run "
    "a long command with `run_in_background`; wait on a condition by an `until` loop run in the background, or "
    "by Monitor for a stream of events. \"Waiting\" in the work-issue skill's build.md says how.",
)
# The most a line's sleeps outside a loop may wait, in seconds, and the shells' calls the rule holds.
SLEEP_MOST = 10
WAITS = {"Bash": "sh", "PowerShell": "ps"}
# The programs that sleep, each with how its length is read, and the loops of each shell: bash's keywords that
# open one, the two whose condition runs again each time, and PowerShell's commands whose block is one.
SLEEPS = {"sh": frozenset({"sleep"}), "ps": frozenset({"start-sleep", "sleep", "timeout"})}
PYTHONS = frozenset({"python", "python3", "py"})
SH_LOOPS = frozenset({"while", "until", "for", "select"})
CONDITIONS = {"sh": frozenset({"while", "until"}), "ps": frozenset({"while", "until", "for"})}
PS_LOOPS = frozenset({"while", "do", "for", "foreach", "foreach-object", "%"})
UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}
# PowerShell's assignments, as `$x = ...` and `$n += ...`.
ASSIGNS = re.compile(r"[-+*/%]?=")
PS_ASSIGNED = re.compile(r"\$[\w:]+[-+*/%]?=(.+)")
# The gate files by name, which are the lead's wherever they are: tools/idleq.py's `GUARDED`, whose `gate_file()`
# adds every file under a `.cargo` folder. A test holds this copy to it: the hook does not load that module.
LEADS = frozenset(
    "Cargo.toml Cargo.lock clippy.toml deny.toml ruff.toml rustfmt.toml rust-toolchain.toml sgconfig.yml AGENTS.md "
    "CLAUDE.md package.json package-lock.json .npmrc".split()
)
# What a record's `gate` says: the call was refused, or the guard could not place it and let it go on.
REFUSED, UNPLACED = "refused", "not placed"
# Claude Code's tools that write a file, each with the key of its path; its shells, each with its grammar; and
# the tool that starts an agent.
WRITES = {"Write": "file_path", "Edit": "file_path", "NotebookEdit": "notebook_path"}
SHELLS = {"Bash": "sh", "Monitor": "sh", "PowerShell": "ps"}
STARTS = ("Agent",)

# The read list. A program here changes nothing by its name alone; `_flagged` holds the flags that make one write.
READS = frozenset(
    "cat head tail wc cut sort uniq tr nl tac rev grep egrep fgrep rg ls dir pwd echo printf true false test [ [[ "
    "date basename dirname realpath readlink stat du df diff cmp comm column fold expand od hexdump strings "
    "sha256sum md5sum cksum seq sleep which type whoami uname printenv id jq "
    "sed awk gawk find cd pushd popd export unset set shopt local declare read wait tasklist".split()
)
# PowerShell's cmdlets and aliases that read, lower-cased as a name is compared.
CMDLETS = frozenset(
    "get-content gc get-childitem gci select-string sls get-item gi get-itemproperty get-location gl set-location "
    "sl test-path resolve-path measure-object select-object select where-object where sort-object group-object "
    "format-table ft format-list fl out-string write-output write-host get-date get-command gcm get-filehash "
    "split-path join-path compare-object convertfrom-json convertto-json get-member out-null".split()
)
# The shell's own words before a command, and those whose own words are no command: `for NAME in WORDS`.
KEYWORDS = frozenset("if then else elif fi do done while until { } ! time esac".split())
HEADERS = frozenset({"for", "select", "case"})
ASSIGNED = re.compile(r"[A-Za-z_]\w*\+?=")
# A program asked only what it is.
ASKED = frozenset({"--version", "--help", "-V"})
# A program named with no folder: one the shell finds, and no file of the tree. `[` is the shell's test.
BARE = re.compile(r"[\w.+-]+|\[\[?")
GIT_READS = frozenset(
    "status diff log show ls-files ls-tree ls-remote grep blame annotate rev-parse rev-list merge-base describe "
    "cat-file shortlog name-rev for-each-ref check-ignore check-attr diff-tree diff-files diff-index show-ref "
    "show-branch whatchanged var version count-objects range-diff cherry verify-commit verify-tag "
    # It writes an object and changes no ref, index or file: how the harness names a tree.
    "write-tree".split()
)
# A git subcommand that reads in some forms: its first word that is no flag ("" is no such word), or for
# `branch`, `tag` and `config` the flags `_git` holds.
GIT_FORMS = {
    "stash": ("list", "show"),
    "worktree": ("list",),
    "remote": ("", "show", "get-url"),
    "reflog": ("", "show", "exists"),
}
# The flags those forms may carry: any other flag is not shown to read.
GIT_FORM_FLAGS = frozenset("-v --verbose -p --patch --stat --porcelain -n --all --push".split())
# git's own options before a subcommand that take the next word, and those no read form has: a config or a
# folder of programs can name a command that git then runs.
GIT_VALUED = frozenset({"-C", "--git-dir", "--work-tree", "--namespace"})
GIT_SETS = frozenset({"-c", "--config-env", "--exec-path"})
BRANCH_WRITES = frozenset(
    "-d -D -m -M -c -C -f -u -t --delete --move --copy --force --set-upstream-to --unset-upstream "
    "--edit-description --track --no-track --create-reflog".split()
)
BRANCH_LISTS = frozenset("-l --list --contains --no-contains --merged --no-merged --points-at --show-current".split())
TAG_WRITES = frozenset("-d -a -s -m -F -f -u -e --delete --annotate --sign --message --file --force --edit".split())
TAG_LISTS = frozenset("-l --list --contains --no-contains --merged --no-merged --points-at".split())
CONFIG_READS = frozenset("--get --get-all --get-regexp --get-urlmatch --list -l get list".split())
CONFIG_WHERE = frozenset(
    "--global --local --system --worktree -f --file --blob --show-origin --show-scope -z --null --name-only "
    "--includes --no-includes --type --bool --int --path".split()
)
CONFIG_WRITES = frozenset(
    "--add --unset --unset-all --replace-all --rename-section --remove-section --edit -e set unset "
    "rename-section remove-section edit".split()
)
# gh's commands that read: the subcommands of each, or None where every form reads.
GH_READS = {
    "issue": ("view", "list", "status"),
    "pr": ("view", "list", "diff", "checks", "status"),
    "repo": ("view", "list"),
    "run": ("view", "list"),
    "workflow": ("view", "list"),
    "release": ("view", "list"),
    "label": ("list",),
    "auth": ("status",),
    "search": None,
    "status": None,
    "version": None,
    "help": None,
}
GH_FIELDS = ("-f", "-F", "--field", "--raw-field", "--input")
# The harness's own tools a worker may run to read: each one's first arguments that read, or None where every
# form reads. Not tools/names.py and tools/dispatch.py, whose views keep a cache or an index: the lookup's `name`
# verb gives a name's rows and keeps nothing.
PY_READS = {
    "tools/look.py": None,
    "tools/gatelog.py": None,
    "tools/check": None,
    "tools/doctor.py": ("--no-fetch",),
    "tools/issue.py": ("--ready", "--open"),
    "tools/land.py": ("--last",),
}
CARGO_READS = frozenset({"tree", "metadata", "pkgid", "locate-project"})
FIND_WRITES = frozenset("-delete -exec -execdir -ok -okdir -fprint -fprint0 -fprintf -fls".split())
# The programs that run the command their words name, and the flags of `env` that take the next word.
WRAPPERS = ("env", "command", "builtin")
ENV_VALUED = frozenset({"-u", "--unset", "-C", "--chdir"})
# The commands that move the shell to another folder, PowerShell's among them.
MOVES = frozenset("cd pushd popd chdir set-location sl push-location pop-location".split())
# The programs of `READS` that a flag or a second file makes write: `_flagged` holds each.
FLAGGED = frozenset({"sed", "sort", "find", "awk", "gawk", "uniq", "rg"})
# The flags of `uniq` that take the next word, each as the one-word list a word's neighbour is compared with.
UNIQ_VALUED = (["-f"], ["-s"], ["-w"])
XARGS_VALUED = frozenset("-I -i -n -L -l -P -s -d -E -a --max-args --max-procs --delimiter --arg-file".split())
# A sed script's `w` command or flag, which writes a file, and its `e`, which runs a command: the letter after
# anything but a letter, as an address, a `;`, a brace or a closing delimiter is, and before a space or the end.
SED_WRITES = re.compile(r"(?:^|[^A-Za-z])[we](?:\s|$)")
# What an awk program writes or runs with: `print > file`, `print | "cmd"`, `"cmd" | getline`, `system()`.
AWK_WRITES = re.compile(r"\bprintf?\b[^;}\n]*>|\|\s*\"|\|\s*getline|\bsystem\s*\(")


MSYS = re.compile(r"^/([A-Za-z])/")
# What the shell fills in when a line runs, so that a word of the line is not the word the program is given.
EXPANDS = re.compile(r"[$`]")
# A here-document's opening: `<<` or `<<-`, then its end word, in which a quote or a backslash may stand anywhere.
HERE = re.compile(r"""<<(-?)[ \t]*((?:'[^'\n]*'|"[^"\n]*"|\\.|[^\s;|&()<>'"\\])*)""")


class _Unread(Exception):
    """A shell line the splitter could not read to its end."""


class _Unplaced(Exception):
    """A held worker's call that holds too little to be placed."""


def _split(text: str, shell: str, body: bool = False) -> tuple[list[tuple[list[str], str, bool]], list[str]]:
    """The simple commands of a shell line, in the order they are written, and the target of each redirect that
    could write. A command is its words, what ended it (`;`, `&&`, `||`, `|`, `&`, a new line, `)` or "" at the
    line's end), and whether it stands inside a bracket, where what it does to the shell does not last.

    `shell` is `sh` for bash, or `ps` for PowerShell, whose escape is the backtick and whose braces hold
    commands: there a brace that ends no words is a command of no words, ended by it. A function's definition,
    `name() { ... }`, is the command `function name`, and its body's commands follow as any others. A
    here-document's body is data, and is passed over when its end word is quoted; the shell runs the `$( )` and
    the backticks of any other body, and of an arithmetic `$(( ))`, so those are read as commands. `body` says
    `text` is such a body: nothing in it is a command but what a substitution holds. Raises `_Unread` when a
    quote or a bracket is left open.
    """
    commands: list[tuple[list[str], str, bool]] = []
    targets: list[str] = []
    escape = "`" if shell == "ps" else "\\"
    # The command being read: its words, the word being read, whether that word is one, and what the next
    # word is: "" a word, ">" a redirect's target, "<" an input's source.
    words: list[str] = []
    word: list[str] = []
    is_word = False
    role = ""
    literal = False  # whether the word holds a single-quoted part, where `$null` is a file's name
    # What each open bracket goes back to: the outer command, and the quote it was opened in.
    outer: list[tuple[list[str], list[str], bool, str, str, str, bool]] = []
    # Each here-document that waits for its body: its end word, whether tabs before it are dropped, and whether
    # the word was quoted, so that the shell runs nothing in the body.
    waiting: list[tuple[str, bool, bool]] = []
    # The quote being read: `'`, `"`, bash's `$'`, `<<` for a here-document's body, which no character closes, or
    # `((` and a count for an arithmetic expansion, which ends when as many brackets have closed as opened.
    quote = "<<" if body else ""
    at, end = 0, len(text)

    def close_word() -> None:
        nonlocal word, is_word, role, literal
        if not is_word:
            return  # between words: a redirect still waits for its target
        said = "".join(word)
        if role == ">":
            nowhere = said == "/dev/null" or (shell == "ps" and said.lower() == "$null" and not literal)
            if not nowhere:
                targets.append(said)
        elif role == "":
            words.append(said)
        word, is_word, role, literal = [], False, "", False

    def close_command(ended: str = "") -> None:
        nonlocal words, role
        close_word()
        if role == ">":
            targets.append("")  # a redirect with no target named: not shown to write nowhere
        if words:
            commands.append((words, ended, bool(outer)))
        words, role = [], ""

    def open_bracket(mark: str) -> None:
        nonlocal words, word, is_word, role, quote, literal
        outer.append((words, word, is_word, role, quote, mark, literal))
        words, word, is_word, role, quote, literal = [], [], False, "", "", False

    def close_bracket() -> None:
        nonlocal words, word, is_word, role, quote, literal
        close_command(")")
        words, word, is_word, role, quote, mark, literal = outer.pop()
        if mark != "(":
            word.append("$")  # what a substitution prints is part of the word it stands in, and is not known
            is_word = True

    def fd() -> None:
        """Drop the file descriptor a redirect opens with, `2` in `2>`, which is no word of the command."""
        nonlocal word, is_word
        if is_word and ("".join(word).isdigit() or word == ["*"]):
            word, is_word = [], False

    while at < end:
        char = text[at]
        after = text[at + 1] if at + 1 < end else ""
        if quote == "'":
            if char == "'" and shell == "ps" and after == "'":
                word.append("'")
                at += 2
                continue
            if char == "'":
                quote = ""
            else:
                word.append(char)
            at += 1
            continue
        if quote == "$'":
            if char == "\\" and after:
                word.append(after)
                at += 2
                continue
            if char == "'":
                quote = ""
            else:
                word.append(char)
            at += 1
            continue
        if char == escape and after and (shell == "ps" or quote[:2] in ("", '"', "<<", "((")):
            if after != "\n" or shell == "ps":
                word.append(after)
                is_word = literal = True
            at += 2
            continue
        if char == "$" and after == "(":
            if text[at + 2 : at + 3] == "(" and shell == "sh":
                outer.append((words, word, is_word, role, quote, "((", literal))  # what the arithmetic goes back to
                quote, is_word = "((2", True
                at += 3
                continue
            open_bracket("$(")
            at += 2
            continue
        if char == "`" and shell == "sh":
            if outer and outer[-1][5] == "`" and not quote:
                close_bracket()
            else:
                open_bracket("`")
            at += 1
            continue
        if quote.startswith("(("):
            # Arithmetic: numbers and names, and no command but what a substitution holds, read above.
            open_now = int(quote[2:]) + (char == "(") - (char == ")")
            if open_now == 1 and char == ")" and after != ")":
                # It does not end `))`, so bash reads `$( (` there: a substitution that opens with a subshell.
                raise _Unread("a `$((` that is no arithmetic")
            quote = f"(({open_now}"
            if not open_now:
                *_, quote, _, _ = outer.pop()
            at += 1
            continue
        if quote in ('"', "<<"):
            if char == quote:
                quote = ""
            else:
                word.append(char)
            at += 1
            continue
        # Outside every quote.
        if char in " \t\r":
            close_word()
        elif char == "\n" or char == ";":
            close_command(char)
            if char == "\n" and waiting:
                for stop, tabs, quoted in waiting:
                    lines: list[str] = []
                    while at < end:
                        line_end = text.find("\n", at + 1)
                        line = text[at + 1 : line_end if line_end >= 0 else end]
                        at = line_end if line_end >= 0 else end
                        if (line.lstrip("\t") if tabs else line).rstrip("\r") == stop:
                            break
                        lines.append(line)
                    if not quoted:
                        ran, written = _split("\n".join(lines), shell, body=True)
                        commands += [(inner, ")", True) for inner, _, _ in ran]
                        targets += written
                waiting = []
                continue
        elif char == "&":
            if after == ">":  # `&>`: both streams to a file
                close_word()
                role = ">"
                at += 3 if text[at + 2 : at + 3] == ">" else 2
                continue
            close_command("&&" if after == "&" else "&")
            at += 2 if after == "&" else 1
            continue
        elif char == "|":
            close_command("||" if after == "|" else "|")
            at += 2 if after in ("|", "&") else 1
            continue
        elif char == "(":
            close_word()
            rest = text[at + 1 :].lstrip(" \t")
            if shell == "sh" and len(words) == 1 and rest.startswith(")"):
                words.insert(0, "function")  # `name() { ... }`: the body's commands follow as any others
                close_command(";")
                at = end - len(rest) + 1
                continue
            if role == ">":  # `>(command)`: a write to a command
                targets.append(">(")
                role = ""
            open_bracket("(")
        elif char == ")":
            if outer and outer[-1][5] in ("(", "$("):
                close_bracket()
            else:
                close_command(")")  # a `case` pattern's bracket, or one too many
        elif char in "{}" and shell == "ps":
            held = len(commands)
            close_command(char)
            if len(commands) == held:
                commands.append(([], char, bool(outer)))  # a brace that ends no words still opens or closes a block
        elif char == "#" and not is_word:
            line_end = text.find("\n", at)
            at = line_end if line_end >= 0 else end
            continue
        elif char == "'":
            if shell == "sh" and word and word[-1] == "$":
                word.pop()
                quote = "$'"
            else:
                quote = "'"
                literal = True
            is_word = True
        elif char == '"':
            quote = '"'
            is_word = True
        elif char == "<":
            fd()
            if after == "<" and text[at + 2 : at + 3] != "<":  # a here-document: `<<WORD`, `<<-WORD`, `<<'WORD'`
                close_word()
                found = HERE.match(text, at)
                if found is None or not found[2]:
                    raise _Unread("a here-document names no end")
                # The end word is the name with its quotes and backslashes taken off; any of them makes the body
                # plain text, in which the shell runs nothing.
                stop = re.sub(r"\\(.)|['\"]", r"\1", found[2])
                waiting.append((stop, bool(found[1]), stop != found[2]))
                at = found.end()
                continue
            close_word()
            if after == "(":  # `<(command)`: its commands are read as any others
                at += 1
                continue
            role = "<"
            at += 3 if after == "<" else 2 if after == "&" else 1
            continue
        elif char == ">":
            fd()
            close_word()
            at += 1
            if text[at : at + 1] in (">", "|"):
                at += 1
            if text[at : at + 1] == "&":  # `>&2` and `>&-` write no file; `>&file` does
                copied = re.compile(r"&(\d+|-)(?![^\s;|&()<>])").match(text, at)
                if copied is not None:
                    at = copied.end()
                    continue
                at += 1
            role = ">"
            continue
        else:
            word.append(char)
            is_word = True
        at += 1
    if outer:
        raise _Unread("a bracket is left open")
    if body:
        return commands, targets  # what is left is the body's own text, and no command
    if quote:
        raise _Unread("a quote is left open")
    close_command()
    return commands, targets


def _program(word: str) -> str:
    """A command's first word as a program's name: no folder, no `.exe`, lower-cased."""
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name[: -len(".exe")] if name.endswith(".exe") else name


def _git(args: list[str]) -> str:
    """Why a `git` command is not on the read list, or "" when it is."""
    at = 0
    while at < len(args) and args[at].startswith("-"):
        if args[at].split("=", 1)[0] in GIT_SETS:
            return f"`git {args[at].split('=', 1)[0]}` sets what git runs: a config can name a command"
        at += 2 if args[at] in GIT_VALUED else 1
    if at >= len(args):
        return ""
    sub, rest = args[at], args[at + 1 :]
    flags = {arg.split("=", 1)[0] for arg in rest if arg.startswith("-")}
    named = [arg for arg in rest if not arg.startswith("-")]
    if "--output" in flags:
        return f"`git {sub} --output` writes a file"
    if "--help" in flags:
        return f"`git {sub} --help` opens a manual page: ask with `-h`"
    if sub == "grep" and any(arg.startswith(("-O", "--open-files-in-pager")) for arg in rest):
        return "`git grep -O` runs a pager"
    if sub in GIT_READS:
        return ""
    if sub in GIT_FORMS and (named[0] if named else "") in GIT_FORMS[sub] and flags <= GIT_FORM_FLAGS:
        return ""
    letters = {letter for arg in rest if arg.startswith("-") and not arg.startswith("--") for letter in arg[1:]}
    writes, lists = (BRANCH_WRITES, BRANCH_LISTS) if sub == "branch" else (TAG_WRITES, TAG_LISTS)
    # A write flag counts alone, in a cluster and with its value attached: `-d`, `-vd` and `-uorigin/main`.
    held = flags & writes or letters & {flag[1:] for flag in writes if len(flag) == 2}
    if sub in ("branch", "tag") and not held and (not named or flags & lists):
        return ""
    if sub == "config":
        # What the command does is its first word after where it reads: a later word is a name or a value.
        at = 0
        while at < len(rest) and rest[at].split("=", 1)[0] in CONFIG_WHERE:
            at += 2 if rest[at] in ("-f", "--file", "--blob") else 1
        if rest[at : at + 1] and rest[at] in CONFIG_READS and not set(rest) & CONFIG_WRITES:
            return ""
    return f"`git {sub}` is not on the read list in this form"


def _gh(args: list[str]) -> str:
    """Why a `gh` command is not on the read list, or "" when it is."""
    if not args or (len(args) == 1 and args[0] in ASKED):
        return ""
    sub, rest = args[0], args[1:]
    if "--web" in rest or "-w" in rest:
        return f"`gh {sub} --web` opens a browser"
    if "--show-token" in rest or (sub == "auth" and "-t" in rest):
        return "`gh auth status --show-token` prints a token"
    if sub == "api":
        method, fields = "", False
        for index, arg in enumerate(rest):
            if arg in ("-X", "--method"):
                method = rest[index + 1] if index + 1 < len(rest) else "?"
            elif arg.startswith("--method="):
                method = arg.split("=", 1)[1]
            elif arg.startswith("-X") and len(arg) > 2:
                method = arg[2:]
            elif arg.split("=", 1)[0] in GH_FIELDS or (arg[:2] in ("-f", "-F") and not arg.startswith("--")):
                fields = True
        if method.upper() == "GET" and "--input" not in {arg.split("=", 1)[0] for arg in rest}:
            return ""
        return "" if not method and not fields else "`gh api` with a method, a field or an input may write"
    if sub in GH_READS:
        forms = GH_READS[sub]
        first = next((arg for arg in rest if not arg.startswith("-")), "")
        if forms is None or first in forms:
            return ""
    return f"`gh {' '.join(args[:2])}` is not on the read list"


def _ours(root: Path) -> bool:
    """Whether a folder is the root of a worktree of this repository: its git directory is this checkout's."""
    shared = gatelog.common_dir(root)
    return shared is not None and shared == gatelog.common_dir(ROOT)


def _python(args: list[str], where: Path | None) -> str:
    """Why a `python` command is not on the read list, or "" when it runs a harness tool in a form that reads.

    The tool is one of `PY_READS` by where its file is: `tools/NAME` at the root of a worktree of this
    repository. A file of that name anywhere else is another script. `where` is the folder a relative path
    is taken from, or None when the line does not show it.
    """
    script = args[0] if args else ""
    if os.name == "nt":
        script = MSYS.sub(r"\1:/", script)
    named = "/".join(script.replace("\\", "/").rsplit("/", 2)[-2:])
    if named not in PY_READS:
        return f"`python {_tail(script, 40) or '(no script)'}` is not on the read list: a script or `-c` may write"
    if not Path(script).is_absolute() and where is None:
        return f"`python {named}` by a path the guard cannot place: give the tool's full path, or `cd` once, first"
    place = (where / script if where is not None else Path(script)).resolve()
    if place.parent.name != "tools" or not _ours(place.parent.parent):
        return f"`python {_tail(script, 40)}` is not the harness's `{named}`: it is at no root of this repository's"
    first, forms = args[1] if len(args) > 1 else "", PY_READS[named]
    if forms is None:
        return ""
    if any(EXPANDS.search(arg) for arg in args[1:]):
        return f"`python {named}` with an argument the shell fills in, which is not shown to read: write it out"
    return "" if first in forms else f"`python {named} {first}` is not on the read list"


def _flagged(program: str, args: list[str]) -> str:
    """Why a program of `READS` writes as it is called here, or "" when it only reads."""
    short = "".join(arg[1:] for arg in args if arg.startswith("-") and not arg.startswith("--"))
    ends = args.index("--") if "--" in args else len(args)  # after `--` every word is a file, whatever it opens with
    named = [
        arg
        for at, arg in enumerate(args)
        if at > ends or (at < ends and (arg == "-" or not arg.startswith("-")) and args[at - 1 : at] not in UNIQ_VALUED)
    ]
    if program == "uniq" and len(named) > 1:
        return "`uniq` given two files writes the second"
    if program == "rg" and any(arg.startswith("--pre") for arg in args):
        return "`rg --pre` runs a command"
    if program == "sed" and ("i" in short or any(arg.startswith("--in-place") for arg in args)):
        return "`sed -i` edits a file"
    if program == "sed" and any(SED_WRITES.search(arg) for arg in args if not arg.startswith("-")):
        return "this `sed` script may write a file or run a command: its `w` and `e`"
    if program in ("sed", "awk", "gawk") and ("f" in short or any(arg.startswith("--file") for arg in args)):
        return f"`{program} -f` runs a script the guard cannot read"
    if program == "sort" and ("o" in short or any(arg.startswith("--output") for arg in args)):
        return "`sort -o` writes a file"
    if program == "find" and (found := FIND_WRITES.intersection(args)):
        return f"`find {sorted(found)[0]}` may change a file"
    if program in ("awk", "gawk") and any(AWK_WRITES.search(arg) or arg == "inplace" for arg in args):
        return "this `awk` program writes a file or runs a command"
    return ""


def _one(words: list[str], shell: str, only: tuple[str, ...], where: Path | None, fed: bool = False) -> str:
    """Why one simple command is not on the read list, or "" when it is.

    With `only`, a command of another program is passed over. `where` is the folder the command runs in, when
    the line shows it. `fed` says `xargs` gives the command more arguments than the line holds.
    """
    while words and (words[0] in KEYWORDS or ASSIGNED.match(words[0])):
        words = words[1:]
    if not words:
        return "`xargs` with no program on the line runs what its input names" if fed else ""
    if words[0] in HEADERS:
        return ""
    program, args = _program(words[0]), words[1:]
    if program == "function":
        # A function runs when it is called, which no line shows: one defined after its call, or not at all, would
        # stand for the program of its name.
        if not only:
            return "a shell function is not on the read list: write its commands out"
        return _one(args[1:], shell, only, where, fed)  # `function name { ... }`: its body follows the name
    if program in WRAPPERS:  # what it runs is the command
        while args and (ASSIGNED.match(args[0]) or args[0].startswith("-")):
            if args[0].startswith(("-C", "--chdir")):
                where = None  # `env -C FOLDER`: the command runs in a folder `_moved` did not see
            args = args[2:] if args[0] in ENV_VALUED else args[1:]
        return _one(args, shell, only, where, fed)
    if program == "xargs":
        while args and args[0].startswith("-"):
            args = args[2:] if args[0] in XARGS_VALUED else args[1:]
        return _one(args, shell, only, where, True)
    if only and program not in only:
        return ""
    if not only and not BARE.fullmatch(words[0]):
        # A program named with its folder is a file of that name, and not the program the shell would find.
        return f"`{_tail(words[0], 40)}` is not on the read list: a program is named with no folder"
    if fed and (program not in READS or program in FLAGGED):
        # What `xargs` adds is read from its input: a flag or a second file among it cannot be held.
        return f"`xargs {program}` is not on the read list: its arguments are not all on the line"
    if program == "git":
        return _git(args)
    if program == "gh":
        return _gh(args)
    if args and all(arg in ASKED for arg in args):
        return ""
    if program in ("python", "python3", "py"):
        return _python(args, where)
    if program == "cargo":
        sub = next((arg for arg in args if not arg.startswith(("-", "+"))), "")
        if sub in CARGO_READS and ("--locked" in args or "--frozen" in args):
            return ""
        return f"`cargo {sub}` is not on the read list: only {', '.join(sorted(CARGO_READS))}, with `--locked`"
    if program in READS or (shell == "ps" and program in CMDLETS):
        return _flagged(program, args)
    return f"`{words[0][:40]}` is not on the read list"


def _moved(commands: list[tuple[list[str], str, bool]], base: str) -> Path | None:
    """The folder a line's commands run in, or None when the line does not show it.

    It is `base`, the event's working folder, or the folder a first `cd FOLDER &&` names in plain words. Any
    other `cd`, `pushd` or `popd` of the line, in a bracket or a pipe among them, makes it unknown: a folder
    worked out wrongly would name another file than the one the shell runs.
    """
    where = Path(base) if base else None
    # A brace's command of no words is no command that runs, and moves no `cd` off the first place.
    for index, (words, ended, deep) in enumerate(one for one in commands if one[0]):
        # A `cd` behind a keyword, an assignment or a wrapper moves the shell too, and is not the plain first one.
        bare = [word for word in words if word not in KEYWORDS and not ASSIGNED.match(word) and word not in WRAPPERS]
        if not bare or _program(bare[0]) not in MOVES:
            continue
        plain = len(words) == 2 and not re.search(r"[$*?\[{`]", words[1]) and words[1] != "-"
        if index or deep or ended not in ("&&", ";", "\n") or not plain:
            return None
        folder = Path(os.path.expanduser(MSYS.sub(r"\1:/", words[1]) if os.name == "nt" else words[1]))
        if where is None and not folder.is_absolute():
            return None
        where = folder if where is None else where / folder
    return where


def _writes(command: str, shell: str, only: tuple[str, ...] = (), base: str = "") -> str:
    """Why a shell line is not shown to only read, or "" when each of its commands is on the read list and no
    redirect writes a file. `base` is the folder the line starts in.

    With `only`, the line is held for those programs alone: any other command passes, a redirect passes, and so
    does a line the splitter cannot read, since nothing is shown.
    """
    try:
        commands, targets = _split(command, shell)
    except _Unread as error:
        return "" if only else f"the command cannot be read as shell commands ({error})"
    if targets and not only:
        return f"a redirect writes to `{_tail(targets[0])}`"
    where = _moved(commands, base)
    for words, _, _ in commands:
        if why := _one(words, shell, only, where):
            return why
    return ""


def _slept(name: object, given: object) -> str:
    """Why a foreground shell call waits by sleeping, in a loop or for over `SLEEP_MOST` seconds, or "" when it
    does not or the guard cannot tell. A call run in the background is not held. Never raises."""
    try:
        shell = WAITS.get(name) if isinstance(name, str) else None
        if shell is None or not isinstance(given, dict) or given.get("run_in_background") is True:
            return ""
        command = given.get("command")
        return _waits(_split(command, shell)[0], shell) if isinstance(command, str) else ""
    except Exception:  # noqa: BLE001 - a line the guard cannot judge is no wait it can show: the call goes on
        return ""


def _waits(commands: list[tuple[list[str], str, bool]], shell: str) -> str:
    """Why a line's simple commands wait by sleeping, or "" when they do not.

    A sleep inside a loop is one, whatever its length: in bash, between a `while`, `until`, `for` or `select`
    and its `done`, where a `case` pattern is no keyword; in PowerShell, in a block a loop's command opens, or
    opens on the next line, or a later block of the same command opens, as `ForEach-Object`'s `-Process`. The
    commands a `while` or `until` runs again each time, its condition's substitutions, which the splitter lists
    just before it, count as inside. The sleeps outside any loop are summed, and over `SLEEP_MOST` seconds they
    are one: a length the line does not show counts as none.
    """
    again: set[int] = set()
    for index, (words, _, _) in enumerate(commands):
        if _opened(words, shell) & CONDITIONS[shell]:
            back = index - 1
            while back >= 0 and commands[back][2]:
                again.add(back)
                back -= 1
    patterns = _patterns(commands) if shell == "sh" else set()
    depth, blocks, total, closed = 0, [], 0.0, False
    last: tuple[list[str], str] | None = None  # the last command that holds words, and what ended it
    for index, (words, ended, _) in enumerate(commands):
        if index in patterns:
            continue  # a `case` pattern, as `done)`: no command and no keyword
        if shell == "sh":
            depth += len(_opened(words, shell) & SH_LOOPS)
        sleeps, seconds = _sleep(words, shell, commands[index - 1] if index else None)
        if sleeps and (depth > 0 or any(blocks) or index in again):
            return "it sleeps in a loop"
        if sleeps and seconds is not None:
            total += seconds
        if shell == "sh":
            depth = max(0, depth - _leading(words).count("done"))
        elif ended == "{":
            # Allman style: a loop's command ends its line, and its block opens on the next. A block opened by a
            # parameter, as `-Process {`, or right after another closed, is a later block of the same command,
            # and loops as that one did, but for the `-Begin` and `-End` blocks, which run once.
            after = index > 0 and commands[index - 1][1] == "}"
            alone = last[0] if last is not None and last[1] == "\n" and not after else []
            header = _bare(words or alone, shell, False)
            if header and header[0].startswith("-"):
                blocks.append(closed and header[0].lower() not in ("-begin", "-end"))
            elif not header and after:
                blocks.append(closed)
            else:
                blocks.append(bool(header) and _program(header[0]) in PS_LOOPS)
        elif ended == "}" and blocks:
            closed = blocks.pop()  # a stray brace closes nothing
        if words:
            last = (words, ended)
    if total > SLEEP_MOST:
        return "it sleeps without end" if math.isinf(total) else f"it sleeps {total:g} s, over {SLEEP_MOST}"
    return ""


def _patterns(commands: list[tuple[list[str], str, bool]]) -> set[int]:
    """The places of a bash line's `case` patterns, as `done)` and `done|failed)`: a command inside a `case`, at
    its own bracket, that a `)` ends, or a `|` before another pattern."""
    inside: list[bool | None] = []
    cases: list[bool] = []
    for words, _, deep in commands:
        inside.append(cases[-1] if cases else None)
        leading = _leading(words)
        cases += [deep] * leading.count("case")
        del cases[max(0, len(cases) - leading.count("esac")) :]
    found: set[int] = set()
    for index in range(len(commands) - 1, -1, -1):
        _, ended, deep = commands[index]
        if inside[index] is not None and deep == inside[index]:
            if ended == ")" or (ended == "|" and index + 1 in found):
                found.add(index)
    return found


def _leading(words: list[str]) -> list[str]:
    """A bash command's leading keywords: `do`, `while` and `for` in `do while sleep 5`."""
    at = 0
    while at < len(words) and (words[at] in KEYWORDS or words[at] in HEADERS):
        at += 1
    return words[:at]


def _opened(words: list[str], shell: str) -> set[str]:
    """The loop words a command opens with: bash's leading keywords, or PowerShell's first word."""
    if shell == "sh":
        return set(_leading(words))
    words = _bare(words, shell, False)
    return {_program(words[0])} if words else set()


def _bare(words: list[str], shell: str, keywords: bool = True) -> list[str]:
    """A command's words from its program on: past the shell's keywords, when `keywords` says so, and past an
    assignment, bash's `N=1` or PowerShell's `$x =`."""
    while words:
        if (keywords and words[0] in KEYWORDS) or ASSIGNED.match(words[0]):
            words = words[1:]
        elif shell == "ps" and words[0].startswith("$") and len(words) > 1 and ASSIGNS.fullmatch(words[1]):
            words = words[2:]
        elif shell == "ps" and (joined := PS_ASSIGNED.fullmatch(words[0])):
            words = [joined[1], *words[1:]]  # `$null=Start-Sleep 2`
        else:
            break
    return words


def _sleep(
    words: list[str], shell: str, before: tuple[list[str], str, bool] | None = None
) -> tuple[bool, float | None]:
    """Whether a simple command sleeps, and its seconds, None when the line does not show them. `before` is the
    command the splitter lists before it, where PowerShell's `[...]::Sleep(N)` has its `N`."""
    words = _bare(words, shell)
    while words and _program(words[0]) in WRAPPERS:
        args = words[1:]
        flags = "".join(arg[1:] for arg in itertools.takewhile(lambda arg: arg.startswith("-"), args))
        if _program(words[0]) == "command" and set(flags) & {"v", "V"}:
            return False, None  # `command -v sleep` names the program and runs nothing
        while args and (ASSIGNED.match(args[0]) or args[0].startswith("-")):
            args = args[2:] if args[0] in ENV_VALUED else args[1:]
        words = args
    if not words:
        return False, None
    program, args = _program(words[0]), words[1:]
    if program in PYTHONS:
        return _python_sleep(args)
    if shell == "ps" and program.endswith("]::sleep"):
        # `[System.Threading.Thread]::Sleep(30000)`: its milliseconds are the bracket's one word, listed before it.
        said = before[0] if before is not None and before[2] and before[1] == ")" else []
        if len(said) == 1 and said[0] == "-1" and not args:
            return True, math.inf  # `Timeout.Infinite`
        return True, (_number(said[0], 0.001) if len(said) == 1 and not args else None)
    if program not in SLEEPS[shell]:
        return False, None
    return True, _length(args, shell)


def _python_sleep(args: list[str]) -> tuple[bool, float | None]:
    """Whether a `python -c` calls `sleep(`, read as Python, and the seconds of its calls that give a number."""
    at, code = 0, None
    while at < len(args):
        if re.fullmatch(r"-[A-Za-z]*c", args[at]):  # `-c`, or `-uc` with the flags before it
            code = args[at + 1] if at + 1 < len(args) else None
            break
        if not args[at].startswith("-") or args[at] in ("-", "-m"):
            break  # a script, a module or stdin: what follows is its own
        at += 2 if args[at] in ("-X", "-W", "-Q") else 1
    if code is None or "sleep" not in code:
        return False, None
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        # Python runs none of it as written; but the shell may fill it in first, as `time.sleep($i)`.
        return bool(re.search(r"\bsleep\s*\(", code)), None
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "sleep"
    ]
    given = [
        _float(call.args[0].value)
        for call in calls
        if call.args and isinstance(call.args[0], ast.Constant) and type(call.args[0].value) in (int, float)
    ]
    seen = [seconds for seconds in given if seconds >= 0]
    return bool(calls), (sum(seen) if seen else None)


def _float(number: float) -> float:
    """A Python number as a float: one too large for a float is no end."""
    try:
        return float(number)
    except OverflowError:
        return math.inf


def _number(word: str, scale: float = 1.0) -> float | None:
    """A word as a length of no less than nothing, scaled, or None when it is none."""
    try:
        said = float(word) * scale
    except ValueError:
        return None
    return said if said >= 0 else None


def _length(args: list[str], shell: str) -> float | None:
    """A sleep's seconds as its arguments give them, or None when they give none the guard can read: bash's
    `sleep 1m 30s`, PowerShell's `Start-Sleep -Seconds 20`, `-Seconds:20`, `-Milliseconds 500`, `timeout /t 30`.
    An argument of bash's that gives no number, as `$N`, adds nothing."""
    if shell == "sh":
        given = []
        for arg in args:
            if arg in ("inf", "infinity"):
                return math.inf
            if found := re.fullmatch(r"(\d+(?:\.\d*)?|\.\d+)([smhd]?)", arg):
                given.append(float(found[1]) * UNITS[found[2]])
        return sum(given) if given else None
    scale, value, parts = 1.0, None, []
    for arg in (arg.lower() for arg in args):
        parts += arg.split(":", 1) if arg.startswith("-") else [arg]  # `-Seconds:20` is `-Seconds 20`
    other = False  # whether the word before is another parameter, as `-ErrorAction`, whose value it may be
    for arg in parts:
        if arg in ("-seconds", "-s", "/t", "-t"):
            scale, other = 1.0, False
        elif arg in ("-milliseconds", "-m"):
            scale, other = 0.001, False
        elif arg.startswith(("-", "/")):
            other = True
        elif other:
            other = False
        else:
            said = _number(arg, scale)
            if said is None or value is not None:
                return None
            value = said
    return value


def _tail(text: str, most: int = 60) -> str:
    """A path short enough for a refusal's line: whole, or its end after `...`, since a path is told by its end."""
    return text if len(text) <= most else "..." + text[-most:]


def _inside(path: str, base: str) -> str | None:
    """A path as its worktree names it, or None when no folder above it holds a `.git`.

    A relative path is taken from the folder `base`. The worktree is the nearest folder above the path that
    holds a `.git`, of whatever repository.
    """
    if os.name == "nt":
        path = MSYS.sub(r"\1:/", path)  # Git Bash's `/c/folder` is `c:/folder`
    full = (Path(base) / path).resolve()
    for folder in full.parents:
        if (folder / ".git").exists():
            return full.relative_to(folder).as_posix()
    return None


def _refusal(kind: str, name: str, given: object, cwd: object) -> str:
    """Why a held worker's call is refused, or "" when it goes on. Raises `_Unplaced` when the call holds too
    little to say."""
    if kind == LEAD:
        return _started(given) if name in STARTS else ""
    if name in STARTS:
        return "it starts no agent"
    if name in WRITES:
        under = HELD[kind]
        if not under:
            return f"`{name}` writes a file"
        path = given.get(WRITES[name]) if isinstance(given, dict) else None
        if not isinstance(path, str) or not path:
            raise _Unplaced("the call names no path")
        inside = _inside(path, cwd if isinstance(cwd, str) and cwd else str(ROOT))
        if inside is None or not os.path.normcase(inside).startswith(os.path.normcase(under)):
            return f"`{_tail(inside or path)}` is not under `{under}` of a worktree"
        if inside.rsplit("/", 1)[-1] in LEADS or ".cargo" in inside.split("/")[:-1]:
            return f"`{_tail(inside)}` is a gate file, the lead's to change wherever it is"
        return ""
    if name in SHELLS:
        command = given.get("command") if isinstance(given, dict) else None
        if not isinstance(command, str):
            raise _Unplaced("the call holds no command")
        base = cwd if isinstance(cwd, str) else ""
        return _writes(command, SHELLS[name], ("git", "gh") if kind == "builder" else (), base)
    return ""


def _started(given: object) -> str:
    """Why a lead's `Agent` call is refused, or "" when it starts a type the guard holds. Raises `_Unplaced` when
    the call holds no input, or names its type by something that is no text."""
    if not isinstance(given, dict):
        raise _Unplaced("the call holds no input")
    started = given.get("subagent_type")
    if started is None or started == "":
        started = "general-purpose"  # what the Agent tool starts when it is named no type
    if not isinstance(started, str):
        raise _Unplaced("the call names no agent type")
    return "" if started in HELD else f"it starts `{_tail(started)}`, a type the guard does not hold"


def _guard(data: dict) -> dict:
    """The guard's answer to one Claude Code `PreToolUse` event, as what its record adds: {} when the call goes
    on and nothing is to be said; `gate: REFUSED` with the rule's id and why; or `gate: UNPLACED` with why, when
    a held agent's call could not be placed and goes on. Never raises.

    A foreground wait by sleeping is refused first, whichever agent makes it; the agent-type rules then run."""
    if why := _slept(data.get("tool_name"), data.get("tool_input")):
        return {"gate": REFUSED, "rule": SLEPT[0], "why": why[:CUT]}
    kind, name = data.get("agent_type"), data.get("tool_name")
    if not isinstance(kind, str) or kind not in RULES or not isinstance(name, str):
        return {}
    try:
        why = _refusal(kind, name, data.get("tool_input"), data.get("cwd"))
    except Exception as error:  # noqa: BLE001 - a guard that cannot decide must not stop the call
        said = str(error) if isinstance(error, _Unplaced) else f"{type(error).__name__}: {error}"
        return {"gate": UNPLACED, "why": said[:CUT]}
    return {"gate": REFUSED, "rule": RULES[kind][0], "why": why[:CUT]} if why else {}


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
    if event == "PreToolUse":
        # The one event of Claude Code's that is answered. A call that goes on with nothing to say leaves no
        # record here: its end is recorded as before.
        held = _guard(data)
        if not held:
            return who, []
        name = data.get("tool_name")
        try:
            (started,) = _call("start", name, data.get("tool_input"), data.get("tool_use_id", ""), cwd=data.get("cwd"))
        except Exception:  # noqa: BLE001 - the answer must not wait on what the record can say of the call
            started = {"kind": "tool", "phase": "start", "call": "", "name": name, "target": "", "target_cut": False}
        return who, [started | held]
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


def _answer(tool: str, event: str, made: list[dict]) -> str:
    """What the tool is told. Antigravity reads a decision for the call to go on, and is always given it; Codex
    needs none. Claude Code needs none either, and is told to deny the call the guard refused, by the one record
    that says so: the rule's sentence, then why."""
    if tool == "gemini":
        return '{"decision": "allow"}' if event == "PreToolUse" else "{}"
    refused = [one for one in made if one.get("gate") == REFUSED] if tool == "claude" and event == "PreToolUse" else []
    if not refused:
        return ""
    sentence = next(said for rule, said in (*RULES.values(), SLEPT) if rule == refused[0]["rule"])
    reason = f"{sentence} Refused: {refused[0]['why']}."
    said = {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}
    return json.dumps({"hookSpecificOutput": said})


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in READERS:
        print(__doc__, file=sys.stderr)
        return 1  # never 2: Claude Code blocks the call whose `PreToolUse` hook exits 2
    tool, event = argv
    made: list[dict] = []
    try:
        # Each CLI sends UTF-8. Read as text, a piped stdin is decoded by Windows' code page, which has no
        # character for some of UTF-8's bytes: the event could not be read, and a call would go on unanswered.
        raw = getattr(sys.stdin, "buffer", None)
        data = json.loads((raw.read() if raw is not None else sys.stdin.read()) or "{}")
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
    try:
        answer = _answer(tool, event, made)
    except Exception as error:  # noqa: BLE001 - an answer that cannot be made is no answer: the call goes on
        print(f"hook: not answered: {tool} {event} ({type(error).__name__}: {error})", file=sys.stderr)
        answer = _answer(tool, event, [])
    print(answer, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
