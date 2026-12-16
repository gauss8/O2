"""launch: the one way a harness tool starts a program, so that on Windows none opens a console window.

Usage, from a tool's code (tools/check on sys.path):
    launch.run(args, **given)     subprocess.run(args, **given), and its CompletedProcess
    launch.start(args, **given)   subprocess.Popen(args, **given), and its Popen
    launch.stop(process)          kill a started program and, on Windows, each program it started

Why it exists: on Windows a console program, git, gh, python or a vendor's CLI, started by a process that has no
console of its own gets a new console, and that console's window opens on the dev's screen, as the after-push run
of tools/land.py once did for each program it started. So each start here passes CREATE_NO_WINDOW: the program gets
a console of its own that has no window. Nothing else about the start changes: each argument the caller gives is
passed on as it was, a creation flag of the caller's among them, such as CREATE_NEW_PROCESS_GROUP.

What that costs the caller, on Windows alone:
    The program's console is not the caller's. What it writes to a stream the caller leaves to it goes to that
        console, which no one sees (tried on the dev's PC, 2026-12-15: a console's own handle does not reach a
        program in another console). So the caller gives stdout and stderr each, or capture_output to `run()`: a
        start that leaves either to the caller is refused with a ValueError, and prints nothing nobody reads.
    A Ctrl+C or a Ctrl+Break in the caller's console reaches the caller alone, never the program, whose console
        is its own. So this module stands in for it: the first program `start()` starts sets up a handler for the
        caller's console, and on either key it kills each program `start()` started that is still running, with
        the programs each started, before the caller's own handling, a KeyboardInterrupt, goes on. The caller
        then finds its program ended, on whatever thread it waits, as it did when the key reached the program
        itself. Two are left alone: a program started in a process group of its own, which Windows too keeps
        apart from the console's keys, as the after-push run of tools/land.py is; and a program `run()` runs,
        which is short and ends by itself, or at its `timeout`.
    Each start makes a console host of its own, about 15 ms more a start, measured once on the dev's PC.
    DETACHED_PROCESS and CREATE_NEW_CONSOLE are refused with a ValueError: Windows ignores CREATE_NO_WINDOW beside
        either, and the window would come back.

On any other system both pass every argument on unchanged. `WINDOWS` says which, and the tests set it.

The check `one-launch` (tools/check/launches.py) holds every tool under tools/ to this module. Each start looks
`subprocess.run` and `subprocess.Popen` up as it is made, so a test that stands in for one of them, on this
module or on a tool's `subprocess`, stands in for it here too.
"""

from __future__ import annotations

import contextlib
import subprocess
import sys
import threading
import weakref
from collections.abc import Sequence
from typing import Any

WINDOWS = sys.platform == "win32"
# Windows' own values, which `subprocess` has on Windows alone; named here so that a test can stand in for
# Windows anywhere.
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_CONSOLE = 0x00000010
CREATE_NEW_PROCESS_GROUP = 0x00000200
CTRL_C_EVENT, CTRL_BREAK_EVENT = 0, 1
# Each program start() started that a Ctrl+C ends, while it runs; the console handler, once it is set up.
_LIVE: weakref.WeakSet[subprocess.Popen] = weakref.WeakSet()
_HELD = threading.Lock()
_HANDLER: list[object] = []


def run(args: Sequence[Any] | str, **given: Any) -> subprocess.CompletedProcess:
    """`subprocess.run(args, **given)`, with no window on Windows. Raises ValueError for a start refused above."""
    return subprocess.run(args, **_windowless(given, captures=True))


def start(args: Sequence[Any] | str, **given: Any) -> subprocess.Popen:
    """`subprocess.Popen(args, **given)`, with no window on Windows; a Ctrl+C in the caller's console ends it, unless
    it is started in a process group of its own. Raises ValueError for a start refused above."""
    kept = _windowless(given, captures=False)
    if not WINDOWS or given.get("creationflags", 0) & CREATE_NEW_PROCESS_GROUP:
        return subprocess.Popen(args, **kept)
    # The handler is set up before the program starts, and the program is held before a key's kill can look for
    # it: a key that comes while it starts waits for the lock, and then finds it.
    with _HELD:
        if not _HANDLER:
            handler = _handled()
            if handler is not None:
                _HANDLER.append(handler)
        process = subprocess.Popen(args, **kept)
        _LIVE.add(process)
    return process


def stop(process: subprocess.Popen) -> None:
    """Kill a program `start()` started and wait for it to end; on Windows by its tree, so that each program it
    started goes too. Never raises for a program that has already ended. A taskkill that cannot be started, or
    fails any other way, leaves the children, and the program itself is still killed."""
    try:
        if WINDOWS:
            with contextlib.suppress(OSError):
                run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False)
    finally:
        process.kill()
        process.wait()


def ended(kind: int) -> bool:
    """What the console handler does on `kind`: on a Ctrl+C or a Ctrl+Break, kill each program start() started that
    still runs, with the programs it started. False, always, so that the caller's own handling goes on after it.

    On a Ctrl+C the kill is made on a thread of its own once this returns, so the caller's KeyboardInterrupt is
    already waiting when a program's end frees the caller: it is raised where the caller waited, as when the key
    reached the program. A Ctrl+Break ends the caller at once, Python's own way, so its kill is made first."""
    if kind == CTRL_C_EVENT:
        threading.Thread(target=_end_all, daemon=True).start()
    elif kind == CTRL_BREAK_EVENT:
        _end_all()
    return False


def _end_all() -> None:
    """Kill each program start() started that still runs, with the programs it started."""
    with _HELD:
        running = [process for process in _LIVE if process.poll() is None]
    for process in running:
        with contextlib.suppress(Exception):
            stop(process)


def _handled() -> object | None:
    """Set up `ended()` as a handler for this process's console, ahead of Python's own, and return it: it must be
    kept for as long as it is set up, which is for the rest of the process. None when Windows refuses it, or on
    another system, which a test stands in for Windows on: the next start tries again."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    handler = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)(ended)
    return handler if ctypes.WinDLL("kernel32").SetConsoleCtrlHandler(handler, True) else None


def _windowless(given: dict[str, Any], captures: bool) -> dict[str, Any]:
    """The caller's arguments, with CREATE_NO_WINDOW among the creation flags on Windows. `captures` says whether
    the start is `run()`'s, as `subprocess.run` alone takes capture_output."""
    if not WINDOWS:
        return given
    flags = given.get("creationflags", 0)
    if flags & (DETACHED_PROCESS | CREATE_NEW_CONSOLE):
        raise ValueError("DETACHED_PROCESS and CREATE_NEW_CONSOLE bring a console window back: tools/check/launch.py")
    captured = captures and given.get("capture_output", False)
    for stream in ("stdout", "stderr"):
        if not captured and given.get(stream) is None:
            raise ValueError(
                f"{stream} is left to the caller, and on Windows the program writes it where no one reads: give it, "
                "or capture_output to run() (tools/check/launch.py)"
            )
    return {**given, "creationflags": flags | CREATE_NO_WINDOW}
