"""notify: raise a Windows pop-up that tells Tyler an issue is built, has landed, has failed or waits on him.

Usage, from the repo root:
    python tools/notify.py MOMENT NN [WORDS ...]

MOMENT is what has happened to issue NN:
    built      its build report is posted, and the change waits for Tyler's word to commit
    landed     its push has landed: the pull request is merged
    failed     its push was refused, or its landing ended without a merge
    question   its lead has stopped on a question only Tyler can answer

NN is the issue's number, or the name of its branch, `NN-short-name`, which is what a git hook has to hand.
WORDS are one more line for the pop-up, on one line and cut at 200 characters: why a push failed, or the
question in a clause. A pop-up is seen on Tyler's PC alone, so it may say what a public page may not.

Who runs it: tools/land.py calls `popup` when a landing ends, for `landed` and `failed`, and
tools/hooks/pre-push runs it for `failed` when it refuses a push. The lead runs it by hand at the steps of
the `work-issue` skill that name it. It is for no other moment: a pop-up for routine progress teaches him
to ignore the four that want him.

How the pop-up is raised: Windows PowerShell 5.1, which Windows ships, is run once with a fixed script that
calls Windows' own notification API. Nothing is installed. The pop-up's text reaches the script through the
environment, so no word of it is ever run. PowerShell 7 cannot raise it. A pop-up takes about 1.3 seconds.

What this script writes, and it writes nothing else: one value in the registry of the user who runs it,
    HKEY_CURRENT_USER\\Software\\Classes\\AppUserModelId\\O2.Harness    DisplayName = O2
Windows shows a pop-up only for an app it knows, and that value is what names this one: the pop-ups are
headed "O2", and Windows lists "O2" among the apps in its notification settings, where he can turn them
off. It is written on the first run and whenever it is found missing or changed, by this script alone and
with no elevation (Tyler, 2026-12-13). To remove it:
    reg delete "HKCU\\Software\\Classes\\AppUserModelId\\O2.Harness" /f
The next run writes it again. When it cannot be written, no pop-up is raised and the line says why: the
pop-up is never raised under another app's name.

What follows from the route:
    Windows decides whether a pop-up is seen. With Do Not Disturb on, which Windows can turn on by itself,
        no banner shows and the pop-up waits in the notification centre.
    It is raised in the desktop session of whoever runs this script. A session on another machine, or one
        that runs as another user, raises none on his screen.
    That Windows took the pop-up is all this script can tell. Whether he saw it, no script can.

It never stops what called it. When no pop-up can be raised it prints one line that says why and exits 0: on
a system that is not Windows, where Windows PowerShell is missing, where the registry value cannot be
written, where pop-ups are turned off for O2, when the script fails or does not answer inside 30 seconds,
or when the branch named is no issue's.

Exit codes: 0 the pop-up was raised, or the line says why not; 2 usage.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS / "check")]

import launch  # noqa: E402

# Each moment's two lines: what has happened to the issue, then what is wanted of Tyler.
MOMENTS = {
    "built": ("O2 #{n} is built", "Its build report is on the issue. Nothing is committed: it waits for your word."),
    "landed": ("O2 #{n} has landed", "Its pull request is merged."),
    "failed": ("O2 #{n} did not land", "Its push was refused, or its pull request was not merged."),
    "question": ("O2 #{n} waits on you", "Its lead has stopped on a question only you can answer."),
}
WORDS_MAX = 200
TIMEOUT = 30
# The app Windows shows the pop-up under, and the one registry value that names it: the docstring has both.
APP = "O2.Harness"
KEY = rf"Software\Classes\AppUserModelId\{APP}"
VALUE, NAME = "DisplayName", "O2"
# What the script exits with when Windows will not show a pop-up for APP; its one line of output says how.
OFF = 3
# The script holds no double quote, so it reaches PowerShell as one argument, as written. Each line of the
# pop-up is read from the environment and set as text, never parsed.
SCRIPT = """
$ErrorActionPreference = 'Stop'
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:O2_NOTIFY_APP)
if ($notifier.Setting -ne 'Enabled') { [Console]::Out.WriteLine($notifier.Setting); exit 3 }
$xml = [Windows.Data.Xml.Dom.XmlDocument]::new()
$xml.LoadXml('<toast><visual><binding template=''ToastGeneric''/></visual></toast>')
$binding = $xml.GetElementsByTagName('binding').Item(0)
foreach ($line in $env:O2_NOTIFY_HEAD, $env:O2_NOTIFY_WANTED, $env:O2_NOTIFY_WORDS) {
    if ($line) {
        $text = $xml.CreateElement('text')
        $null = $text.AppendChild($xml.CreateTextNode($line))
        $null = $binding.AppendChild($text)
    }
}
$notifier.Show([Windows.UI.Notifications.ToastNotification]::new($xml))
"""


def lines(moment: str, number: int, words: str = "") -> tuple[str, str, str]:
    """The pop-up's three lines for a moment of MOMENTS: its head, what is wanted, and the caller's words."""
    head, wanted = MOMENTS[moment]
    return head.format(n=number), wanted, " ".join(words.split())[:WORDS_MAX]


def named() -> str:
    """Name APP to Windows: write KEY's one value unless it is there already. Empty, or why it is not written."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            if winreg.QueryValueEx(key, VALUE) == (NAME, winreg.REG_SZ):
                return ""
    except OSError:
        pass  # the key or the value is not there yet
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, NAME)
    except OSError as error:
        return f"the registry value that names {NAME} to Windows could not be written ({error})"
    return ""


def popup(moment: str, number: int, words: str = "") -> str:
    """Raise the pop-up for a moment of MOMENTS. Empty if Windows took it, else why none was raised.

    No exception leaves this function, whatever it is given: its caller goes on either way.
    """
    try:
        head, wanted, said = lines(moment, number, words)
        if sys.platform != "win32":
            return f"this system is {sys.platform}, and a pop-up is raised on Windows alone"
        program = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0")
        program = program / "powershell.exe"
        if not program.is_file():
            return "Windows PowerShell 5.1, which raises it, is not on this system"
        unnamed = named()
        if unnamed:
            return unnamed
        env = {**os.environ, "O2_NOTIFY_APP": APP, "O2_NOTIFY_HEAD": head, "O2_NOTIFY_WANTED": wanted}
        env["O2_NOTIFY_WORDS"] = said
        done = launch.run(
            [str(program), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return f"Windows PowerShell did not answer in {TIMEOUT} seconds"
    except Exception as error:  # noqa: BLE001 - see the docstring
        return f"{type(error).__name__}: {error}"
    if done.returncode == OFF:
        how = done.stdout.strip() or "Windows does not know the app"
        return f"Windows will not show a pop-up for {NAME} ({how}): see its notification settings"
    if done.returncode != 0:
        said = " ".join((done.stderr.strip() or done.stdout.strip() or "it said nothing").split())
        return f"Windows PowerShell failed (exit {done.returncode}): {said[:300]}"
    return ""


def issue_of(named_as: str) -> int | None:
    """The issue a command line names, by its number or by its branch; None for a branch that is no issue's."""
    if named_as.isascii() and named_as.isdigit():
        return int(named_as)
    import commits  # the one home of a branch's shape

    return commits.issue_of(named_as)


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) < 2 or argv[0] not in MOMENTS:
        print(__doc__)
        return 2
    moment, words = argv[0], " ".join(argv[2:])
    try:
        number = issue_of(argv[1])
        why = popup(moment, number, words) if number is not None else f"`{argv[1]}` names no issue"
    except Exception as error:  # noqa: BLE001 - whatever it is, the caller goes on: see the docstring
        number, why = None, f"{type(error).__name__}: {error}"
    if why:
        print(f"notify: no pop-up was raised for {moment}: {why}")
    else:
        print(f"notify: raised for the dev: {' | '.join(line for line in lines(moment, number, words) if line)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
