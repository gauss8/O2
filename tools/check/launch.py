"""launch: the one way a harness tool starts a program, so that on Windows none opens a console window.

Usage, from a tool's code (tools/check on sys.path):
    launch.run(args, **given)     subprocess.run(args, **given), and its CompletedProcess
    launch.start(args, **given)   subprocess.Popen(args, **given), and its Popen
    launch.stop(process)          kill a started program and, on Windows, each program it started
    with launch.on_ctrl_c(event):  a Ctrl+C in this process's console sets the threading.Event `event`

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
    A Ctrl+C in the caller's terminal reaches the caller alone, never the program: a caller that stops on one
        stops its program itself, and the programs that program started, by `stop()`. A caller that waits for
        its programs on other threads learns of the Ctrl+C by `on_ctrl_c()`: its main thread may be held in a
        wait that a Ctrl+C does not break until a program ends, and no program would.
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
from collections.abc import Iterator, Sequence
from typing import Any

WINDOWS = sys.platform == "win32"
# Windows' own values, which `subprocess` has on Windows alone; named here so that a test can stand in for
# Windows anywhere.
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_CONSOLE = 0x00000010
CREATE_NEW_PROCESS_GROUP = 0x00000200
CTRL_C_EVENT, CTRL_BREAK_EVENT = 0, 1


def run(args: Sequence[Any] | str, **given: Any) -> subprocess.CompletedProcess:
    """`subprocess.run(args, **given)`, with no window on Windows. Raises ValueError for a start refused above."""
    return subprocess.run(args, **_windowless(given, captures=True))


def start(args: Sequence[Any] | str, **given: Any) -> subprocess.Popen:
    """`subprocess.Popen(args, **given)`, with no window on Windows. Raises ValueError for a start refused above."""
    return subprocess.Popen(args, **_windowless(given, captures=False))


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


@contextlib.contextmanager
def on_ctrl_c(event: threading.Event) -> Iterator[None]:
    """While the block runs, a Ctrl+C or a Ctrl+Break in this process's console sets `event` as it comes, on the
    thread Windows starts for it, so a thread that waits on a program started here can stop it even while the main
    thread is held in a wait the Ctrl+C does not break, as `concurrent.futures.as_completed` is. Python's own
    handling, a KeyboardInterrupt, goes on after it. Off Windows nothing is set up: there the program shares the
    caller's terminal and is sent the Ctrl+C itself."""
    if not WINDOWS:
        yield
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    def handler(kind: int) -> bool:
        if kind in (CTRL_C_EVENT, CTRL_BREAK_EVENT):
            event.set()
        # Not handled here: the next handler, Python's own, raises the KeyboardInterrupt.
        return False

    added = kernel32.SetConsoleCtrlHandler(handler, True)
    try:
        yield
    finally:
        if added:
            kernel32.SetConsoleCtrlHandler(handler, False)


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
