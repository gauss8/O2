"""The tests of two verbs of tools/look.py: `about`, what each owner of the harness says about a word, and `crate`,
the source of a crate that Cargo.lock pins.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test makes a scratch repository in a temporary folder, with one owner of each kind, and points the lookup at
it, with git held to that folder: no variable git reads from a hook's environment reaches it. A test of `crate`
makes a lock and a cargo home of its own, and reads no crate of this machine's.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import tempfile
import unittest
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
import sys  # noqa: E402

sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import launch  # noqa: E402
import look  # noqa: E402

# One owner of each kind, and files that are none: each holds the word `quorn` where a passage should be found.
OWNERS = {
    "tools/tool.py": '''"""tool: a scratch tool.

Usage:
    python tools/tool.py      it holds a quorn
                              and says so

A passage with no word.
"""

QUORN = 1
''',
    "tools/plain.py": '"""plain: a tool whose docstring holds no word."""\n',
    "tools/broken.py": '"""broken: a quorn."""\ndef asked(:\n',
    "tools/tests/test_tool.py": '"""The tests: a quorn the lookup does not read."""\n',
    "tools/check/__main__.py": '"""The checks."""\n\nimport rules  # noqa: F401\n',
    "tools/check/core.py": '''"""The registry."""

OWNERS = {}
RULES = {}
EXTERNAL = {
    "beyond": "a tool of its own, through its own run",
    "beyond-quorn": "a quorn, through its own run",
}


def check(rule_id, *, rule):
    def register(function):
        OWNERS[rule_id] = function
        RULES[rule_id] = rule
        return function

    return register
''',
    "tools/check/rules.py": '''"""The scratch rules."""

from core import check

WHAT = "quorn"


@check("planted", rule=f"Each {WHAT} is held. " + "This sentence runs on past the width of a line, " * 5)
def planted():
    return []


@check("other", rule="A rule that holds no word.")
def other():
    return []
''',
    ".agents/skills/s/SKILL.md": "# A skill\n\n## 1. Start\n\nRun the quorn.\n\nDone when it ends.\n",
    ".claude/skills/s/SKILL.md": "# A skill\n\n## 1. Start\n\nRun the quorn.\n\nDone when it ends.\n",
    "harness/agents/brief.md": "# brief\n\n- You read.\n- You hold the quorn\n  to the light.\n- You stop.\n",
    "AGENTS.md": "# Notes\n\n- **A rule.** The quorn is one.\n",
    "sub/AGENTS.md": "# A folder\n\n- Nothing here.\n",
    "docs/design/glossary.md": (
        "# Glossary\n\n- **quorn** — a planted thing.\n  Not: corn.\n- **other** — not it.\n\n"
        "```text\nan example\n\nquorn inside a fence\n```\n"
    ),
    "docs/decisions/2026-01-01.md": (
        "# Rulings\n\n**2026-01-01 — the quorn (Tyler).** He was asked.\n\n- **It is kept.** Why: it is.\n"
        "- **The quorn is fed.** It beat starving it.\n"
    ),
    "docs/design/harness.md": "The quorn, in prose that is no owner.\n",
    "README.md": "A quorn in no owner.\n",
    "local/notes.md": "A quorn under local/, which git ignores.\n",
    ".gitignore": "/local/\n",
}
EXPECTED = """\
== tool docstrings
tools/tool.py:3:
    Usage:
        python tools/tool.py      it holds a quorn
                                  and says so
== check rules
tools/check/core.py:7:
    beyond-quorn
    a quorn, through its own run
tools/check/rules.py:8:
    planted
    Each quorn is held. This sentence runs on past the width of a line, This sentence runs on past the width of \
a line, This sentence runs on past the width of a line, This sentence runs on past the
    width of a line, This sentence runs on past the width of a line,
== skills
.agents/skills/s/SKILL.md:5:
    Run the quorn.
== briefs
harness/agents/brief.md:4:
    - You hold the quorn
      to the light.
== AGENTS.md files
AGENTS.md:3:
    - **A rule.** The quorn is one.
== glossary
docs/design/glossary.md:3:
    - **quorn** — a planted thing.
      Not: corn.
docs/design/glossary.md:7:
    ```text
    an example

    quorn inside a fence
    ```
== decisions
docs/decisions/2026-01-01.md:3:
    **2026-01-01 — the quorn (Tyler).** He was asked.
docs/decisions/2026-01-01.md:6:
    - **The quorn is fed.** It beat starving it.
10 passages hold quorn: tool docstrings 1, check rules 2, skills 1, briefs 1, AGENTS.md files 1, glossary 2, \
decisions 2; not searched, since it does not parse as Python: tools/broken.py
"""


class About(unittest.TestCase):
    """`python tools/look.py about WORD`, on a scratch repository with one owner of each kind."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        self.addCleanup(os.environ.update, held)
        for key, value in (("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_NOSYSTEM", "1")):
            os.environ[key] = value
            self.addCleanup(os.environ.pop, key, None)
        folder = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        self.root = Path(folder).resolve() / "repo"
        self.root.mkdir()
        launch.run(["git", "init", "-q"], cwd=self.root, capture_output=True, check=True)
        for path, text in OWNERS.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(text.encode())
        self.enterContext(mock.patch.object(look, "ROOT", self.root))

    def about(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = look.main(["about", *argv])
        return code, out.getvalue()

    def test_each_owner_s_passage_is_found_kind_by_kind_and_no_other(self) -> None:
        code, said = self.about("quorn")
        self.assertEqual(code, 0)
        self.assertEqual(said, EXPECTED)
        # The same files give the same output, and the registry left no compiled copy behind.
        self.assertEqual(self.about("quorn"), (0, EXPECTED))
        self.assertFalse(list(self.root.rglob("__pycache__")))

    def test_an_owner_with_no_hit_is_left_out(self) -> None:
        _, said = self.about("Nothing")
        found = "== AGENTS.md files\nsub/AGENTS.md:3:\n    - Nothing here.\n"
        last = "1 passages hold Nothing: AGENTS.md files 1; not searched, since it does not parse as Python: "
        last += "tools/broken.py"
        self.assertEqual(said, found + last + "\n")

    def test_a_word_found_nowhere_gives_0_passages_and_exit_0(self) -> None:
        code, said = self.about("absentword")
        self.assertEqual(code, 0)
        self.assertEqual(
            said.splitlines()[0],
            "0 passages hold absentword; not searched, since it does not parse as Python: tools/broken.py",
        )
        (self.root / "tools" / "broken.py").unlink()
        self.assertEqual(self.about("absentword"), (0, "0 passages hold absentword\n"))

    def test_a_word_that_looks_like_a_path_is_a_word(self) -> None:
        code, said = self.about("Not:")
        self.assertEqual(code, 0)
        self.assertIn("docs/design/glossary.md:3:", said)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(look.main(["about"]), 2)
            self.assertEqual(look.main(["about", "quorn", "tools"]), 2)

    def test_a_registry_that_cannot_load_is_named_and_the_rest_still_prints(self) -> None:
        (self.root / "tools" / "check" / "rules.py").write_text("import missing_module\n", encoding="utf-8")
        code, said = self.about("quorn")
        self.assertEqual(code, 0)
        self.assertIn(".agents/skills/s/SKILL.md:5:", said)
        self.assertNotIn("== check rules", said)
        self.assertIn("the check registry, which could not be loaded", said.splitlines()[-1])

    def test_a_pipe_gets_utf_8(self) -> None:
        # The script itself, run from the scratch tree as a worker runs it, its output read as bytes from a pipe.
        for path in ("tools/look.py", "tools/check/launch.py"):
            (self.root / path).write_bytes((TOOLS.parent / path).read_bytes())
        done = launch.run(
            [sys.executable, "-B", "tools/look.py", "about", "quorn"], cwd=self.root, capture_output=True, check=True
        )
        self.assertEqual(done.stdout.decode("utf-8").replace("\r\n", "\n"), EXPECTED)

    def test_a_line_longer_than_width_is_broken_at_spaces_and_shows_the_word(self) -> None:
        bullet = "- **A long ruling.** " + "It runs on and on, " * 15 + "and names the gryphon at its end."
        (self.root / "docs" / "decisions" / "2026-01-02.md").write_text(f"# Rulings\n\n{bullet}\n", encoding="utf-8")
        _, said = self.about("gryphon")
        lines = said.splitlines()
        self.assertEqual(lines[:2], ["== decisions", "docs/decisions/2026-01-02.md:3:"])
        printed = lines[2:-1]
        self.assertEqual(len(printed), 2)
        self.assertTrue(all(len(line) <= look.WIDTH for line in printed))
        self.assertTrue(printed[1].startswith("    ") and not printed[1].startswith("     "))
        self.assertIn("gryphon", printed[1])
        self.assertEqual(" ".join(line.strip() for line in printed), bullet)

    def test_an_external_rule_is_found_at_its_key_however_it_is_quoted(self) -> None:
        core = self.root / "tools" / "check" / "core.py"
        text = core.read_text(encoding="utf-8").replace(
            '"beyond-quorn":', "# \"beyond-quorn\": a comment\n    'beyond-quorn':"
        )
        core.write_text(text, encoding="utf-8")
        _, said = self.about("quorn")
        self.assertIn("tools/check/core.py:8:\n    beyond-quorn\n", said)

    def test_a_link_in_tools_check_holds_the_registry_back(self) -> None:
        rules = self.root / "tools" / "check" / "rules.py"
        moved = self.root.parent / "rules.py"
        rules.rename(moved)
        try:
            rules.symlink_to(moved)
        except OSError:
            self.skipTest("this account cannot make a link")
        _, said = self.about("quorn")
        self.assertNotIn("== check rules", said)
        last = said.splitlines()[-1]
        self.assertIn("the check registry, since a file of tools/ is reached through a link", last)
        self.assertIn("not opened, being reached through a link: tools/check/rules.py", last)

    def test_a_file_at_the_root_does_not_stand_in_for_the_standard_library(self) -> None:
        (self.root / "json.py").write_text('"""Not the standard library."""\n', encoding="utf-8")
        _, said = self.about("quorn")
        self.assertEqual(said, EXPECTED)

    def test_rules_on_one_function_are_each_at_their_own_decorator(self) -> None:
        rules = self.root / "tools" / "check" / "rules.py"
        text = rules.read_text(encoding="utf-8").replace(
            '@check("other", rule="A rule that holds no word.")\n',
            '@check("other", rule="A rule that holds no word.")\n@check("stacked", rule="A second quorn.")\n',
        )
        rules.write_text(text, encoding="utf-8")
        _, said = self.about("quorn")
        self.assertIn("tools/check/rules.py:14:\n    stacked\n    A second quorn.\n", said)
        # One whose id is on the line under its `@check(`, after a line Python does not end at U+2028.
        rules.write_text(
            text.replace('@check("stacked", ', '@check(\n    "stacked", ').replace("rules.", "rules.\u2028", 1),
            encoding="utf-8",
        )
        _, said = self.about("quorn")
        self.assertIn("tools/check/rules.py:14:\n    stacked\n    A second quorn.\n", said)

    def test_a_module_that_starts_with_a_byte_order_mark_is_read(self) -> None:
        (self.root / "tools" / "marked.py").write_bytes(b"\xef\xbb\xbf" + '"""A gryphon."""\n'.encode())
        _, said = self.about("gryphon")
        self.assertTrue(said.startswith("== tool docstrings\ntools/marked.py:1:\n    A gryphon.\n"), said)
        self.assertNotIn("tools/marked.py", said.splitlines()[-1])

    def test_a_linked_folder_of_tools_holds_the_registry_back(self) -> None:
        # A linked folder, which no owner reads, and a linked file that .gitignore names, which git does not list:
        # each holds the registry back all the same. The link is stood in for, so that an account that cannot make
        # one runs this.
        (self.root / ".gitignore").write_text("/local/\n/tools/check/rules.py\n", encoding="utf-8")
        for tied in ("tools/check", "tools/check/rules.py"):
            with self.subTest(tied=tied), mock.patch.object(look, "linked", lambda path, tied=tied: path == tied):
                _, said = self.about("quorn")
                self.assertNotIn("== check rules", said)
                last = said.splitlines()[-1]
                self.assertIn("the check registry, since a file of tools/ is reached through a link", last)
                self.assertTrue(last.endswith(f"not opened, being reached through a link: {tied}"), last)

    def test_whole_passages_stop_before_the_limit(self) -> None:
        with mock.patch.object(look, "LIMIT", 6):
            _, said = self.about("quorn")
        lines = said.splitlines()
        self.assertEqual(lines[:-1], EXPECTED.splitlines()[:5])
        self.assertIn("; the first 1 are shown, at most 6 lines", lines[-1])


class Passages(unittest.TestCase):
    """How a file is cut into passages, apart from any tree."""

    def test_a_line_that_starts_with_a_number_goes_on_its_passage(self) -> None:
        lines = ["- **A ruling.** The budget goes from 375 to", "400. They are kept.", "1. A list.", "2. Its next."]
        self.assertEqual(look.passages(lines, markdown=True), [(0, lines[:2]), (2, lines[2:3]), (3, lines[3:])])

    def test_a_numbered_list_ends_at_a_bullet_or_a_heading(self) -> None:
        lines = ["1. Earlier item", "", "## Ruling", "- Raise the limit to", "2. Keep it there."]
        self.assertEqual(look.passages(lines, markdown=True), [(0, lines[:1]), (2, lines[2:3]), (3, lines[3:])])
        many = ["- A line", "9" * 5000 + ". digits"]
        self.assertEqual(look.passages(many, markdown=True), [(0, many)])

    def test_a_nested_list_leaves_its_numbered_list_be(self) -> None:
        lines = ["1. Start", "   - Detail", "2. Finish", "   1. Inner", "   2. Its next", "3. Last"]
        self.assertEqual(look.passages(lines, markdown=True), [(index, [line]) for index, line in enumerate(lines)])

    def test_code_on_one_line_in_backticks_is_no_fence(self) -> None:
        lines = ["```preview```", "", "- A rule"]
        self.assertEqual(look.passages(lines, markdown=True), [(0, lines[:1]), (2, lines[2:])])

    def test_a_fence_closes_only_on_its_own_kind(self) -> None:
        lines = ["````text", "```", "", "- not an item", "```", "````", "", "after"]
        self.assertEqual(look.passages(lines, markdown=True), [(0, lines[:6]), (7, lines[7:])])

    def test_a_fence_at_the_margin_is_a_passage_of_its_own(self) -> None:
        lines = ["Introduction", "```text", "preview", "```", "Afterwards"]
        self.assertEqual(look.passages(lines, markdown=True), [(0, lines[:1]), (1, lines[1:4]), (4, lines[4:])])
        # One indented under an item stays in the item, and so does what follows it.
        item = ["- Run it:", "  ```text", "  preview", "  ```", "  and read it.", "- Next."]
        self.assertEqual(look.passages(item, markdown=True), [(0, item[:5]), (5, item[5:])])
        # Nor is a docstring's fence one.
        self.assertEqual(look.passages(lines, markdown=False), [(0, lines)])

    def test_a_docstring_is_its_string_alone(self) -> None:
        self.assertEqual(look.docstring('"""Usage."""  # quorn\n'), [(1, ["Usage."])])
        self.assertEqual(
            look.docstring('r"""One.\n\nTwo, a — dash."""; x = 1\n'), [(1, ["One."]), (3, ["Two, a — dash."])]
        )
        self.assertEqual(look.docstring("x = 1\n"), [])
        # A comment between literals Python joins into one string is no part of it.
        joined = look.docstring('("First "  # quorn\n "part.")\n')
        self.assertFalse(any("quorn" in line for _, block in joined for line in block), joined)
        # Nor does a comment alone on its line split the passage.
        alone = look.docstring('("preview "\n # an aside\n "preview")\n')
        self.assertEqual([line for line, _ in alone], [1], alone)
        self.assertEqual(len(alone[0][1]), 2, alone)
        self.assertIsNone(look.docstring("def asked(:\n"))


def archive(crate: str) -> bytes:
    """What stands in for the archive cargo unpacked `crate`, a `NAME-VERSION`, from: bytes no other crate has."""
    return f"the archive of {crate}".encode()


def row(name: str, version: str, source: str = "registry+https://github.com/rust-lang/crates.io-index") -> str:
    """A package of the lock from a registry, with the checksum of its archive as cargo's cache holds it."""
    checksum = hashlib.sha256(archive(f"{name}-{version}")).hexdigest()
    return f'[[package]]\nname = "{name}"\nversion = "{version}"\nsource = "{source}"\nchecksum = "{checksum}"\n'


# A lock with one crate of each kind `crate` tells apart, and the folders a cargo home holds for them, an unpinned
# version of one among them.
LOCK = "\n".join(
    (
        'version = 4\n\n[[package]]\nname = "ours"\nversion = "0.1.0"\ndependencies = ["wimit"]\n',
        row("wimit", "0.30.13"),
        row("tracy-client", "0.18.0"),
        row("twice", "0.52.0"),
        row("twice", "0.59.0+build.1"),
        row("forked", "1.0.0", "git+https://example.invalid/forked#0123"),
        row("unfetched", "2.0.0"),
        row("../../outside", "1.0.0"),
        row("outside", "../1.0.0"),
        '[[package]]\nname = "bare"\nversion = "3.0.0"\nsource = "sparse+https://example.invalid/index/"\n',
    )
)
UNPACKED = {
    "wimit-0.30.13/Cargo.toml": '[package]\nname = "wimit"\n',
    "wimit-0.30.13/src/lib.rs": "//! The pinned wimit.\npub mod window;\n// a quorn here\n",
    "wimit-0.30.13/src/window.rs": "pub fn size() -> u32 {\n    30 // the pinned quorn\n}\n",
    "wimit-0.29.0/src/lib.rs": "//! An older wimit, which the lock does not pin: its quorn is never read.\n",
    "tracy-client-0.18.0/src/lib.rs": "pub fn plot() {}\n",
    "twice-0.52.0/src/lib.rs": "pub const OLD: u32 = 52;\n",
    "twice-0.59.0+build.1/src/lib.rs": "pub const NEW: u32 = 59;\n",
    "outside-1.0.0/src/lib.rs": "pub const OUT: u32 = 1;\n",
}


class Crate(unittest.TestCase):
    """`python tools/look.py crate NAME ...`, on a scratch lock and a scratch cargo home."""

    def setUp(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.root, self.home = folder / "repo", folder / "cargo"
        self.registry = self.home / "registry" / "src" / "index.example-0123"
        self.root.mkdir()
        (self.root / "Cargo.lock").write_text(LOCK, encoding="utf-8")
        for path, text in UNPACKED.items():
            (self.registry / path).parent.mkdir(parents=True, exist_ok=True)
            (self.registry / path).write_text(text, encoding="utf-8")
            self.cache(path.split("/")[0])
        self.enterContext(mock.patch.object(look, "ROOT", self.root))
        self.enterContext(mock.patch.dict(os.environ, {"CARGO_HOME": str(self.home)}))

    def cache(self, crate: str, registry: str = "", held: bytes | None = None) -> None:
        """Put the archive of `crate`, a `NAME-VERSION`, in cargo's cache for a registry: the one a lock's row()
        gives the checksum of, or `held`."""
        folder = self.home / "registry" / "cache" / (registry or self.registry.name)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{crate}.crate").write_bytes(archive(crate) if held is None else held)

    def crate(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = look.main(["crate", *argv])
        # Nothing printed names where cargo's home is: on a real machine that path names the user.
        self.assertNotIn(str(self.home), out.getvalue() + err.getvalue())
        self.assertNotIn(self.home.as_posix(), out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def test_list_names_the_pinned_version_s_files_from_the_crate_s_root(self) -> None:
        self.assertEqual(
            self.crate("wimit", "list"),
            (0, "Cargo.toml\nsrc/lib.rs\nsrc/window.rs\n3 paths of wimit 0.30.13\n", ""),
        )
        self.assertEqual(
            self.crate("wimit", "list", "src"),
            (0, "src/lib.rs\nsrc/window.rs\n2 paths of wimit 0.30.13 under src\n", ""),
        )
        self.assertEqual(self.crate("wimit", "list", "tests"), (0, "0 paths of wimit 0.30.13 under tests\n", ""))
        with mock.patch.object(look, "LIMIT", 2):
            said = self.crate("wimit", "list")[1].splitlines()
        self.assertEqual(said[:2], ["Cargo.toml", "src/lib.rs"])
        self.assertEqual(said[2], "3 paths of wimit 0.30.13; the first 2 are shown, so name a folder to see fewer")

    def test_find_searches_the_pinned_version_alone(self) -> None:
        code, said, _ = self.crate("wimit", "find", "quorn")
        self.assertEqual(code, 0)
        self.assertEqual(
            said,
            "src/lib.rs:3: // a quorn here\nsrc/window.rs:2: 30 // the pinned quorn\n"
            "2 lines of wimit 0.30.13 hold quorn\n",
        )
        self.assertEqual(
            self.crate("wimit", "find", "quorn", "src/window.rs")[1],
            "src/window.rs:2: 30 // the pinned quorn\n1 lines of wimit 0.30.13 hold quorn under src/window.rs\n",
        )
        self.assertEqual(self.crate("wimit", "find", "gryphon"), (0, "0 lines of wimit 0.30.13 hold gryphon\n", ""))

    def test_read_prints_numbered_lines_and_says_where_to_read_on(self) -> None:
        self.assertEqual(
            self.crate("wimit", "read", "src/window.rs"),
            (
                0,
                "1: pub fn size() -> u32 {\n2:     30 // the pinned quorn\n3: }\n"
                "lines 1 to 3 of 3 of wimit 0.30.13 src/window.rs\n",
                "",
            ),
        )
        self.assertEqual(
            self.crate("wimit", "read", "src/window.rs", "3")[1],
            "3: }\nlines 3 to 3 of 3 of wimit 0.30.13 src/window.rs\n",
        )
        with mock.patch.object(look, "LIMIT", 2):
            said = self.crate("wimit", "read", "src/window.rs")[1]
        self.assertTrue(said.endswith("lines 1 to 2 of 3 of wimit 0.30.13 src/window.rs; read on from line 3\n"), said)
        # About MOST characters a call, and one line at the least, so that the next call starts further on.
        with mock.patch.object(look, "MOST", 30):
            said = self.crate("wimit", "read", "src/window.rs")[1]
        self.assertEqual(
            said, "1: pub fn size() -> u32 {\nlines 1 to 1 of 3 of wimit 0.30.13 src/window.rs; read on from line 2\n"
        )
        with mock.patch.object(look, "WIDTH", 10):
            said = self.crate("wimit", "read", "src/window.rs", "2")[1]
        self.assertEqual(
            said,
            "2:     30 // \n3: }\nlines 2 to 3 of 3 of wimit 0.30.13 src/window.rs; 1 of them longer than 10 "
            "characters, cut there\n",
        )

    def test_read_of_what_is_not_there_is_0_lines_and_exit_0(self) -> None:
        (self.registry / "wimit-0.30.13" / "icon.bin").write_bytes(b"\0\1\2")
        for argv, last in (
            (("src/window.rs", "4"), "0 lines: src/window.rs of wimit 0.30.13 has 3 lines"),
            (("src/absent.rs",), "0 lines: wimit 0.30.13 has no file src/absent.rs"),
            (("src",), "0 lines: wimit 0.30.13 has no file src"),
            ((".",), "0 lines: wimit 0.30.13 has no file ."),
            (("icon.bin",), "0 lines: icon.bin of wimit 0.30.13 is empty, or is not text"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.crate("wimit", "read", *argv), (0, last + "\n", ""))

    def test_a_name_is_the_lock_s_with_a_dash_or_an_underscore_and_a_version_when_two_are_pinned(self) -> None:
        self.assertEqual(self.crate("tracy_client", "list")[1], "src/lib.rs\n1 paths of tracy-client 0.18.0\n")
        last = self.crate("twice:0.52.0", "find", "OLD")[1].splitlines()[-1]
        self.assertEqual(last, "1 lines of twice 0.52.0 hold OLD")
        # A version's build part holds a `+`, which no worker's rule lets through: the version is named without it.
        for asked in ("twice:0.59.0", "twice:0.59.0+build.1"):
            self.assertEqual(
                self.crate(asked, "find", "NEW")[1].splitlines()[-1], "1 lines of twice 0.59.0+build.1 hold NEW"
            )
        code, said, error = self.crate("twice", "list")
        self.assertEqual((code, said), (2, ""))
        self.assertEqual(
            error, "look: Cargo.lock pins twice 2 times, at 0.52.0, 0.59.0: name one, as twice:VERSION\n"
        )

    def test_what_the_lock_does_not_pin_from_a_registry_is_refused(self) -> None:
        for argv, why in (
            (("serde", "list"), "Cargo.lock pins no crate serde"),
            # In cargo's registry, and no version the lock pins.
            (("wimit:0.29.0", "list"), "Cargo.lock pins no wimit at 0.29.0: it pins 0.30.13"),
            (("ours", "list"), "ours 0.1.0 is a crate of this repository: Cargo.lock names no source for it"),
            (("forked", "list"), "forked 1.0.0 is not pinned from a registry, so cargo unpacked no source of it there"),
            (("bare", "list"), "Cargo.lock gives no checksum for bare 3.0.0, so no folder of cargo's is held to it"),
            # A name or a version of the lock that is a path names no crate: the folder it gives could be any.
            (("../../outside", "list"), "Cargo.lock pins no crate ../../outside"),
            (("outside", "list"), "Cargo.lock pins no crate outside"),
            (("wimit", "read", "../wimit-0.29.0/lib.rs"), "../wimit-0.29.0/lib.rs is not a path inside the crate"),
            (("wimit", "find", "quorn", ".."), ".. is not a path inside the crate"),
            (("wimit", "list", "/src"), "/src is not a path inside the crate"),
            (("wimit", "list", "C:/src"), "C:/src is not a path inside the crate"),
            (("wimit", "read", "src/lib.rs", "0"), "0 is not a line's number"),
            (("wimit", "read", "src/lib.rs", "two"), "two is not a line's number"),
            # More digits than Python reads as a number.
            (("wimit", "read", "src/lib.rs", "9" * 5000), "999999999... is not a line's number"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.crate(*argv), (2, "", f"look: {why}\n"))

    def test_a_form_it_has_not_or_a_word_too_many_is_usage(self) -> None:
        for argv in (("wimit",), ("wimit", "open", "src/lib.rs"), ("wimit", "list", "src", "more"), ("wimit", "find"),
                     ("wimit", "read"), ("wimit", "read", "src/lib.rs", "1", "2")):  # fmt: skip
            with self.subTest(argv=argv):
                code, said, error = self.crate(*argv)
                self.assertEqual((code, said), (2, ""))
                self.assertIn("python tools/look.py crate NAME", error)

    def test_a_lock_that_is_not_there_or_does_not_parse_pins_nothing(self) -> None:
        for text in (None, "[[package]\n", "package = 3\n"):
            with self.subTest(text=text):
                (self.root / "Cargo.lock").unlink(missing_ok=True)
                if text is not None:
                    (self.root / "Cargo.lock").write_text(text, encoding="utf-8")
                code, said, error = self.crate("wimit", "list")
                self.assertEqual((code, said), (2, ""))
                self.assertIn("Cargo.lock", error)

    def test_a_crate_cargo_has_not_unpacked_is_not_read(self) -> None:
        self.assertEqual(
            self.crate("unfetched", "list"),
            (0, "0 paths: the source of unfetched 2.0.0 is not in cargo's registry on this machine\n", ""),
        )
        self.assertEqual(
            self.crate("unfetched", "read", "src/lib.rs")[1],
            "0 lines: the source of unfetched 2.0.0 is not in cargo's registry on this machine\n",
        )
        with mock.patch.dict(os.environ, {"CARGO_HOME": str(self.home / "none")}):
            self.assertEqual(
                self.crate("wimit", "list")[1],
                "0 paths: the source of wimit 0.30.13 is not in cargo's registry on this machine\n",
            )

    def test_a_folder_is_the_pinned_crate_s_only_when_its_archive_has_the_lock_s_checksum(self) -> None:
        unsure = "cargo's cache holds no archive of wimit 0.30.13 with the lock's checksum, so its source is not read"
        # Another registry's crate of the same name and version, in a folder that sorts first: another archive.
        other = self.registry.with_name("index.another-0000") / "wimit-0.30.13" / "src"
        other.mkdir(parents=True)
        (other / "lib.rs").write_text("// another registry's quorn\n", encoding="utf-8")
        self.cache("wimit-0.30.13", "index.another-0000", b"another registry's archive")
        code, said, _ = self.crate("wimit", "find", "quorn")
        self.assertEqual((code, said.splitlines()[-1]), (0, "2 lines of wimit 0.30.13 hold quorn"))
        self.assertNotIn("another registry", said)
        # The same archive under two registries' folders: the first by name is read, and it is the same crate.
        self.cache("wimit-0.30.13", "index.another-0000")
        self.assertEqual(self.crate("wimit", "find", "quorn")[1], "src/lib.rs:1: // another registry's quorn\n"
                         "1 lines of wimit 0.30.13 hold quorn\n")  # fmt: skip
        # With the pinned registry's copy gone, the other registry's is not taken for it; nor is a folder whose
        # archive cargo's cache no longer holds.
        self.cache("wimit-0.30.13", "index.another-0000", b"another registry's archive")
        (self.home / "registry" / "cache" / self.registry.name / "wimit-0.30.13.crate").unlink()
        self.assertEqual(self.crate("wimit", "find", "quorn"), (0, f"0 lines: {unsure}\n", ""))
        self.assertEqual(self.crate("wimit", "list"), (0, f"0 paths: {unsure}\n", ""))

    def test_a_crate_whose_folder_or_archive_is_a_link_is_not_read(self) -> None:
        # The link is stood in for, so that an account that cannot make one runs this.
        why = "wimit 0.30.13 is reached through a link in cargo's registry, its folder or its archive, and is not read"
        cache = self.home / "registry" / "cache" / self.registry.name
        for tied in (self.registry / "wimit-0.30.13", cache / "wimit-0.30.13.crate"):
            with self.subTest(tied=tied), mock.patch.object(look, "linked", lambda path, tied=tied: Path(path) == tied):
                self.assertEqual(self.crate("wimit", "read", "src/lib.rs"), (0, f"0 lines: {why}\n", ""))
                self.assertEqual(self.crate("wimit", "list"), (0, f"0 paths: {why}\n", ""))

    @unittest.skipUnless(os.name == "nt", "a junction is Windows' own")
    def test_a_junction_below_cargo_s_home_is_not_read_through_and_one_above_it_is(self) -> None:
        import _winapi

        why = "wimit 0.30.13 is reached through a link in cargo's registry, its folder or its archive, and is not read"
        pinned, aside = self.registry / "wimit-0.30.13", self.registry / "aside"
        # The pinned version's folder leads to the older version's, and its archive is still the pinned one's.
        pinned.rename(aside)
        _winapi.CreateJunction(str(self.registry / "wimit-0.29.0"), str(pinned))
        self.assertEqual(self.crate("wimit", "find", "quorn"), (0, f"0 lines: {why}\n", ""))
        pinned.rmdir()
        # A registry's folder that leads to another registry's, whose crate of that name is another: the archive
        # beside the first is the pinned one's, and the source behind it is not.
        other = self.registry.with_name("index.other-4567")
        (other / "wimit-0.30.13" / "src").mkdir(parents=True)
        (other / "wimit-0.30.13" / "src" / "lib.rs").write_text("// another registry's quorn\n", encoding="utf-8")
        self.cache("wimit-0.30.13", "index.other-4567", b"another registry's archive")
        self.cache("wimit-0.30.13", "index.alias-0000")
        _winapi.CreateJunction(str(other), str(self.registry.with_name("index.alias-0000")))
        code, said, _ = self.crate("wimit", "find", "quorn")
        self.assertEqual((code, said), (0, f"0 lines: {why}\n"))
        # The other way about: the archives' folder leads to the pinned registry's, and the source beside it is not.
        self.registry.with_name("index.alias-0000").rmdir()
        (self.home / "registry" / "cache" / "index.other-4567" / "wimit-0.30.13.crate").unlink()
        (self.home / "registry" / "cache" / "index.other-4567").rmdir()
        _winapi.CreateJunction(
            str(self.home / "registry" / "cache" / self.registry.name),
            str(self.home / "registry" / "cache" / "index.other-4567"),
        )
        code, said, _ = self.crate("wimit", "find", "quorn")
        self.assertEqual((code, said), (0, f"0 lines: {why}\n"))
        self.assertNotIn("another registry", said)
        # With the pinned folder back the crate is read from it, whatever link lies beside it; and a cargo home
        # that is itself reached through a junction is read, since the link is above it.
        aside.rename(pinned)
        code, said, _ = self.crate("wimit", "find", "quorn")
        self.assertEqual((code, said.splitlines()[-1]), (0, "2 lines of wimit 0.30.13 hold quorn"))
        _winapi.CreateJunction(str(self.home), str(self.home.with_name("linked-home")))
        with mock.patch.dict(os.environ, {"CARGO_HOME": str(self.home.with_name("linked-home"))}):
            code, said, _ = self.crate("wimit", "find", "quorn")
        self.assertEqual((code, said.splitlines()[-1]), (0, "2 lines of wimit 0.30.13 hold quorn"))

    def test_a_folder_of_the_registry_that_cannot_be_read_stops_no_lookup_and_is_said(self) -> None:
        # Stood in for: a folder whose metadata the account may not read, as kind_of() reports one.
        real = look.kind_of
        first = self.registry.with_name("index.another-0000")
        first.mkdir()
        with mock.patch.object(look, "kind_of", lambda path: "unread" if first in path.parents else real(path)):
            code, said, _ = self.crate("wimit", "find", "quorn")
            self.assertEqual((code, said.splitlines()[-1]), (0, "2 lines of wimit 0.30.13 hold quorn"))
            self.assertEqual(
                self.crate("unfetched", "list")[1],
                "0 paths: a folder of cargo's registry could not be read, so the source of unfetched 2.0.0 was not "
                "found\n",
            )
        src = self.registry / "wimit-0.30.13" / "src"
        with mock.patch.object(look, "kind_of", lambda path: "unread" if path == src else real(path)):
            self.assertEqual(
                self.crate("wimit", "find", "quorn", "src")[1],
                "0 lines of wimit 0.30.13 hold quorn under src; not listed, since the folder could not be read: src\n",
            )
        file = src / "lib.rs"
        with mock.patch.object(look, "kind_of", lambda path: "unread" if path == file else real(path)):
            self.assertEqual(
                self.crate("wimit", "read", "src/lib.rs")[1], "0 lines: src/lib.rs of wimit 0.30.13 could not be read\n"
            )

    def test_kind_of_tells_what_cannot_be_told_from_what_is_not_there(self) -> None:
        self.assertEqual(look.kind_of(self.registry), "folder")
        self.assertEqual(look.kind_of(self.registry / "wimit-0.30.13" / "Cargo.toml"), "file")
        self.assertEqual(look.kind_of(self.registry / "absent"), "none")
        self.assertEqual(look.kind_of(self.registry / "wimit-0.30.13" / "Cargo.toml" / "under-a-file"), "none")
        with mock.patch.object(Path, "stat", side_effect=PermissionError(13, "Permission denied")):
            self.assertEqual(look.kind_of(self.registry), "unread")

    def test_a_folder_that_cannot_be_listed_is_named(self) -> None:
        walk = os.walk

        def refused(top: Path, onerror: Callable[[OSError], None]) -> Iterator[tuple]:
            # As os.walk does for a folder it may not list: the error goes to `onerror`, and the folder is passed over.
            for found in walk(top, onerror=onerror):
                if Path(found[0]).name == "src":
                    onerror(PermissionError(13, "Permission denied", found[0]))
                    found[1][:] = []
                    continue
                yield found

        with mock.patch.object(look.os, "walk", refused):
            self.assertEqual(
                self.crate("wimit", "find", "quorn"),
                (0, "0 lines of wimit 0.30.13 hold quorn; not listed, since the folder could not be read: src\n", ""),
            )
            self.assertEqual(
                self.crate("wimit", "list")[1],
                "Cargo.toml\n1 paths of wimit 0.30.13; not listed, since the folder could not be read: src\n",
            )

    def test_read_counts_its_budget_in_bytes(self) -> None:
        wide = self.registry / "wimit-0.30.13" / "src" / "wide.rs"
        wide.write_text("é" * 20 + "\n" + "é" * 20 + "\n", encoding="utf-8")
        # Each line is 23 characters and 43 bytes as printed: two fit 50 characters, and one fits 50 bytes.
        with mock.patch.object(look, "MOST", 50):
            said = self.crate("wimit", "read", "src/wide.rs")[1]
        self.assertEqual(
            said, "1: " + "é" * 20 + "\nlines 1 to 1 of 2 of wimit 0.30.13 src/wide.rs; read on from line 2\n"
        )

    def test_a_link_out_of_the_crate_is_named_and_never_opened(self) -> None:
        # The link is stood in for, so that an account that cannot make one runs this.
        crate = self.registry / "wimit-0.30.13"
        for tied in ("src", "src/window.rs"):
            real, stood_in = look.linked, lambda path, tied=crate / tied: Path(path) == tied
            with self.subTest(tied=tied), mock.patch.object(look, "linked", stood_in):
                last = f"; not opened, being reached through a link: {tied}"
                self.assertEqual(
                    self.crate("wimit", "find", "size")[1].splitlines()[-1], f"0 lines of wimit 0.30.13 hold size{last}"
                )
                self.assertNotIn("src/window.rs", self.crate("wimit", "list")[1].splitlines()[:-1])
                self.assertTrue(self.crate("wimit", "list")[1].endswith(last + "\n"))
                self.assertEqual(
                    self.crate("wimit", "read", tied)[1],
                    f"0 lines: {tied} of wimit 0.30.13 is reached through a link, and is not opened\n",
                )
            self.assertIs(look.linked, real)

    @unittest.skipUnless(os.name == "nt", "a junction is Windows' own")
    def test_a_junction_out_of_the_crate_is_not_gone_into(self) -> None:
        import _winapi

        _winapi.CreateJunction(str(self.registry / "wimit-0.29.0"), str(self.registry / "wimit-0.30.13" / "older"))
        code, said, _ = self.crate("wimit", "find", "quorn")
        self.assertEqual(code, 0)
        self.assertNotIn("older wimit", said)
        self.assertEqual(
            said.splitlines()[-1],
            "2 lines of wimit 0.30.13 hold quorn; not opened, being reached through a link: older",
        )
        self.assertEqual(
            self.crate("wimit", "read", "older/src/lib.rs")[1],
            "0 lines: older/src/lib.rs of wimit 0.30.13 is reached through a link, and is not opened\n",
        )
        self.assertEqual(
            self.crate("wimit", "list", "older")[1],
            "0 paths of wimit 0.30.13 under older; not opened, being reached through a link: older\n",
        )


if __name__ == "__main__":
    unittest.main()
