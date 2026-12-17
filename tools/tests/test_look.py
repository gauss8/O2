"""The tests of the `about` verb of tools/look.py: what each owner of the harness says about a word.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test makes a scratch repository in a temporary folder, with one owner of each kind, and points the lookup at
it, with git held to that folder: no variable git reads from a hook's environment reaches it.
"""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
