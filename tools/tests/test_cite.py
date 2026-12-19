"""The tests of the `cite` verb of tools/look.py, and of the passages index tools/dispatch.py keeps for it.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test makes a scratch repository in a temporary folder, with sources of each kind, points the lookup at it and
the index at a folder beside it, with git held to that folder: no variable git reads from a hook's environment
reaches it. The check registry is a fixed list but where a test loads the scratch one.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
import sys  # noqa: E402

sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import dispatch  # noqa: E402
import gatelog  # noqa: E402
import launch  # noqa: E402
import look  # noqa: E402

# A study of two sources, one measured and one not, in the shape of docs/research/2026-12-09-target-card.md.
CARD = """\
# What the card reports, and a brief on tuning it

> **Provenance.** Two sources, kept apart below.
>
> 1. **The card, read directly.** These values are primary.
> 2. **A brief.** It cites no source. **Unverified.**

## What the card reports

| | |
|---|---|
| Subgroup size | 64 by default |

## The brief, held against the readout

- **"Lock the subgroup size to 32."** The brief gives no measurement.
"""
SURVEY = """\
# A survey

> **Provenance.** A model's report, copied here.

> **Status: unverified.** None of its claims were checked.

The quorn is said to sleep standing.

It is also said that a quorn dreams.
"""
OLD = """\
# An old study

**Superseded.** The survey replaced it.

> **Provenance.** One pass over two pages.

The quorn was thought to be corn.
"""
# The passage a test moves out of the design file, into the tool's docstring, which owns it.
MOVED = "The pen holds every quorn at night, and its gate is shut by the keeper."
FILES = {
    "tools/tool.py": '"""tool: a scratch tool.\n\nIt counts each quorn in the pen.\n"""\n\nQUORN = 1\n',
    "tools/broken.py": '"""broken: a quorn."""\ndef asked(:\n',
    "tools/tests/test_tool.py": '"""The tests: a quorn the lookup does not read."""\n',
    ".agents/skills/s/SKILL.md": "# A skill\n\n## 1. Start\n\nRun the quorn.\n",
    "AGENTS.md": "# Notes\n\n- **A rule.** The quorn is one.\n",
    "docs/design/glossary.md": "# Glossary\n\n- **quorn** — a planted thing.\n",
    "docs/decisions/2026-01-01.md": (
        "# Rulings\n\n**2026-01-01 — the quorn (Tyler).** He was asked.\n\n"
        "- **The quorn is fed.** It beat starving it.\n"
    ),
    "docs/design/harness.md": f"# The harness\n\n## The pen\n\n{MOVED}\n\n## Layout\n\nNothing of it here.\n",
    "docs/research/2026-01-02-card.md": CARD,
    "docs/research/2026-01-03-survey.md": SURVEY,
    "docs/research/archive/2026-01-01-old.md": OLD,
    "docs/notes.txt": "A quorn in a file under docs/ that is no Markdown.\n",
    "README.md": "A quorn in no source.\n",
    "local/notes.md": "A quorn under local/, which git ignores.\n",
    ".gitignore": "/local/\n",
}
# The lookup's own loading of the registry, and its rules as that gives them where a test does not load one.
LOADED = look.rules
RULES = [("tools/check/rules.py", 8, ["planted", "Each quorn is held."])]
REGISTRY = {
    "tools/check/__main__.py": '"""The checks."""\n\nimport rules  # noqa: F401\n',
    "tools/check/core.py": (
        '"""The registry."""\n\nOWNERS = {}\nRULES = {}\nEXTERNAL = {}\n\n\n'
        "def check(rule_id, *, rule):\n    def register(function):\n        OWNERS[rule_id] = function\n"
        "        RULES[rule_id] = rule\n        return function\n\n    return register\n"
    ),
    "tools/check/rules.py": (
        '"""The scratch rules."""\n\nfrom core import check\n\n\n'
        '@check("planted", rule="Each quorn is held.")\ndef planted():\n    return []\n'
    ),
}
FILES |= REGISTRY


class Scratch(unittest.TestCase):
    """A scratch repository the lookup is pointed at, and a folder of its own for the index."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        self.addCleanup(os.environ.update, held)
        for key, value in (("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_NOSYSTEM", "1")):
            os.environ[key] = value
            self.addCleanup(os.environ.pop, key, None)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.logs = self.folder / "logs"
        self.logs.mkdir()
        self.index = self.logs / look.INDEX
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        self.enterContext(mock.patch.object(look, "rules", return_value=RULES))
        self.root = self.made("repo", FILES)
        self.at(self.root)

    def made(self, name: str, held: dict[str, str]) -> Path:
        """A repository under the scratch folder that holds these files, none committed."""
        root = self.folder / name
        root.mkdir()
        launch.run(["git", "init", "-q"], cwd=root, capture_output=True, check=True)
        for path, text in held.items():
            self.write(path, text, root)
        return root

    def write(self, path: str, text: str, root: Path | None = None) -> None:
        file = (root or self.root) / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())

    def at(self, root: Path) -> None:
        """Point the lookup at the checkout `root`, until the test ends or it is pointed at another."""
        self.enterContext(mock.patch.object(look, "ROOT", root))

    def cite(self, *words: str) -> str:
        """What `cite` prints for the words."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(look.main(["cite", *words]), 0)
        return out.getvalue()

    def how(self, *words: str) -> str:
        """How the words' passages are found: `index`, `memory` or `scan`."""
        return look.found_for(look.Read(), list(words))[-1]

    def places(self, *words: str) -> list[str]:
        """Where each passage the words find is, best first, as `path:line`."""
        return [f"{path}:{line}" for _, path, line, _, _ in look.found_for(look.Read(), list(words))[0]]

    def build(self, *argv: str) -> tuple[int, str]:
        """Run `python tools/dispatch.py --passages` for the checkout the lookup is pointed at."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = dispatch.passages(list(argv))
        return code, out.getvalue()

    def snapshots(self) -> list[tuple[int, int]]:
        """Each snapshot the index holds: its number, and how many passages it has."""
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            held = [snapshot for (snapshot,) in db.execute("SELECT id FROM snapshots ORDER BY id")]
            return [(each, db.execute(f"SELECT count(*) FROM passages_{each}").fetchone()[0]) for each in held]


EXPECTED = """\
1. .agents/skills/s/SKILL.md:5: skills, under "1. Start"
    Run the quorn.
2. docs/design/glossary.md:3: glossary, under "Glossary"
    - **quorn** — a planted thing.
3. tools/check/rules.py:8: check rules
    planted
    Each quorn is held.
4. AGENTS.md:3: AGENTS.md files, under "Notes"
    - **A rule.** The quorn is one.
5. tools/tool.py:3: tool docstrings
    It counts each quorn in the pen.
6. docs/decisions/2026-01-01.md:5: decisions, under "Rulings"
    - **The quorn is fed.** It beat starving it.
7. docs/research/2026-01-03-survey.md:7: research, under "A survey"
    The quorn is said to sleep standing.
  caveat, docs/research/2026-01-03-survey.md:3:
    > **Provenance.** A model's report, copied here.
  caveat, docs/research/2026-01-03-survey.md:5:
    > **Status: unverified.** None of its claims were checked.
8. docs/decisions/2026-01-01.md:3: decisions, under "Rulings"
    **2026-01-01 — the quorn (Tyler).** He was asked.
9. docs/research/2026-01-03-survey.md:9: research, under "A survey"
    It is also said that a quorn dreams.
  caveat above, at docs/research/2026-01-03-survey.md:3
  caveat above, at docs/research/2026-01-03-survey.md:5
10. docs/research/archive/2026-01-01-old.md:7: archived research, under "An old study"
    The quorn was thought to be corn.
  caveat, docs/research/archive/2026-01-01-old.md:3:
    **Superseded.** The survey replaced it.
  caveat, docs/research/archive/2026-01-01-old.md:5:
    > **Provenance.** One pass over two pages.
11. docs/design/harness.md:5: design, under "The pen"
    The pen holds every quorn at night, and its gate is shut by the keeper.
11 passages hold quorn: tool docstrings 1, check rules 1, skills 1, AGENTS.md files 1, glossary 1, decisions 2, \
design 1, archived research 1, research 2; not searched, since it does not parse as Python: tools/broken.py
"""
BROKEN = "; not searched, since it does not parse as Python: tools/broken.py\n"
MIXED = """\
1. docs/research/2026-01-02-card.md:10: research, under "What the card reports"
    | | |
    |---|---|
    | Subgroup size | 64 by default |
  caveat, docs/research/2026-01-02-card.md:3:
    > **Provenance.** Two sources, kept apart below.
    >
    > 1. **The card, read directly.** These values are primary.
    > 2. **A brief.** It cites no source. **Unverified.**
2. docs/research/2026-01-02-card.md:16: research, under "The brief, held against the readout"
    - **"Lock the subgroup size to 32."** The brief gives no measurement.
  caveat above, at docs/research/2026-01-02-card.md:3
2 passages hold each of subgroup, size: research 2"""


class Cite(Scratch):
    """`python tools/look.py cite WORD ...`: what it prints."""

    def test_each_source_s_passage_is_cited_with_its_kind_its_heading_and_its_file_s_caveats(self) -> None:
        said = self.cite("quorn")
        self.assertEqual(said, EXPECTED)
        # Each citation is the passage's first line in the file it names; a rule's is its registration.
        cited = [line for line in said.splitlines() if line[:1].isdigit() and "check rules" not in line]
        self.assertEqual(len(cited), 10)
        for line in cited:
            path, number = line.split(": ")[0].split(". ", 1)[1].rsplit(":", 1)
            first = (self.root / path).read_text(encoding="utf-8").splitlines()[int(number) - 1]
            self.assertIn(f"{line}\n    {first}\n", said)
        for unread in ("README.md", "docs/notes.txt", "local/notes.md", "tools/tests/test_tool.py"):
            self.assertNotIn(unread, said)

    def test_two_sources_in_one_study_are_told_apart_by_heading_under_the_study_s_own_provenance(self) -> None:
        self.assertEqual(self.cite("subgroup", "size"), MIXED + BROKEN)

    def test_the_marks_a_study_gives_its_lines_are_explained_with_its_provenance(self) -> None:
        marked = (
            "# Marked\n\n> **Provenance.** Sixteen sources were read. Each line below is marked:\n\n"
            "- **(verified)** — checked three ways.\n- **(lead)** — seen in a search result.\n\n"
            "Check a line at its source.\n\n- The okapi hides. (lead)\n"
        )
        self.write("docs/research/2026-01-05-marked.md", marked)
        wanted = (
            '1. docs/research/2026-01-05-marked.md:10: research, under "Marked"\n'
            "    - The okapi hides. (lead)\n"
            "  caveat, docs/research/2026-01-05-marked.md:3:\n"
            "    > **Provenance.** Sixteen sources were read. Each line below is marked:\n"
            "    - **(verified)** — checked three ways.\n"
            "    - **(lead)** — seen in a search result.\n"
            "1 passages hold okapi: research 1"
        )
        self.assertEqual(self.cite("okapi"), wanted + BROKEN)

    def test_the_order_is_the_same_from_the_index_from_memory_and_in_a_second_checkout(self) -> None:
        def all_three() -> tuple[str, str, str]:
            return self.cite("quorn"), self.cite("quorn", "pen"), self.cite("quorn", "zzz")

        first = all_three()
        self.assertEqual(self.how("quorn"), "memory")
        self.assertEqual(self.build()[0], 0)
        # A rule and a docstring's passage are among them, and the index answers all the same.
        self.assertEqual(self.how("quorn"), "index")
        self.assertEqual(all_three(), first)
        self.assertEqual(self.build("--rebuild")[0], 0)
        self.assertEqual(all_three(), first)
        self.at(self.made("second", FILES))
        self.assertEqual(all_three(), first)

    def test_passages_that_rank_alike_are_ordered_by_path_and_then_by_line_as_a_number(self) -> None:
        alike = "# Stripes\n\n" + "A zebra grazes.\n\n" * 6
        self.write("docs/design/b.md", alike)
        self.write("docs/design/a.md", alike)
        wanted = [f"docs/design/{name}.md:{line}" for name in "ab" for line in (3, 5, 7, 9, 11, 13)]
        self.assertEqual(self.places("zebra"), wanted)
        self.build()
        self.assertEqual((self.how("zebra"), self.places("zebra")), ("index", wanted))

    def test_every_word_is_asked_for_first_and_any_of_them_only_when_no_passage_holds_all(self) -> None:
        self.assertEqual(self.places("quorn", "pen"), ["tools/tool.py:3", "docs/design/harness.md:5"])
        some = self.cite("quorn", "zzz")
        self.assertIn("11 passages hold one or more of quorn, zzz, and none holds each: tool docstrings 1", some)
        # A word in the heading counts for the passage under it, and a word with a mark in it is a phrase.
        self.assertEqual(self.places("pen", "keeper"), ["docs/design/harness.md:5"])
        self.assertEqual(self.places("layout", "nothing"), ["docs/design/harness.md:9"])
        self.assertEqual(self.places("every-quorn"), ["docs/design/harness.md:5"])
        self.assertEqual(self.places("quorn-every"), [])
        # A word is found in its other forms, and whatever its case.
        self.assertEqual(self.places("QUORNS", "dreaming"), ["docs/research/2026-01-03-survey.md:9"])

    def test_no_match_says_0_passages_and_exits_0(self) -> None:
        self.assertEqual(self.cite("zzz"), "0 passages hold zzz" + BROKEN)
        self.assertEqual(self.cite("zzz", "yyy"), "0 passages hold any of zzz, yyy" + BROKEN)

    def test_a_long_passage_is_cut_to_its_first_lines_and_those_from_the_first_that_holds_a_word(self) -> None:
        stripes = "".join(f"  stripe {number}\n" for number in range(1, 20))
        self.write("docs/design/long.md", "# Stripes\n\n- The zebra's stripes:\n" + stripes)
        said = self.cite("zebra").splitlines()
        head = ["    - The zebra's stripes:", *(f"      stripe {number}" for number in range(1, 12))]
        self.assertEqual(said[0], '1. docs/design/long.md:3: design, under "Stripes"')
        self.assertEqual(said[1:14], [*head, "    ... 8 lines not shown"])
        last = "1 passages hold zebra: design 1; of those shown, 1 cut to 12 lines"
        self.assertEqual(said[14], last + BROKEN.strip())
        # The word is on the passage's seventeenth line: its first eight are shown, then that line and three more.
        tail = [f"      stripe {number}" for number in range(16, 20)]
        said = self.cite("16").splitlines()
        self.assertEqual(said[1:14], [*head[:8], "    ... 8 lines not shown", *tail])
        self.assertEqual(len(said), 15)
        # More lines follow those: they are counted too.
        self.write("docs/design/long.md", "# Stripes\n\n- The zebra's stripes:\n" + stripes + "  a\n  b\n  c\n  d\n")
        said = self.cite("16").splitlines()
        self.assertEqual(said[9:15], ["    ... 8 lines not shown", *tail, "    ... 4 lines not shown"])

    def test_a_long_caveat_is_cut_and_keeps_the_line_that_says_nobody_checked(self) -> None:
        sources = "".join(f"> source {number}\n" for number in range(1, 15))
        block = f"> **Provenance.** A long one.\n{sources}>\n> **Status: unverified.** Nobody checked.\n"
        self.write("docs/research/2026-01-04-long.md", f"# Long\n\n{block}\nThe okapi hides.\n")
        wanted = [
            '1. docs/research/2026-01-04-long.md:21: research, under "Long"',
            "    The okapi hides.",
            "  caveat, docs/research/2026-01-04-long.md:3:",
            "    > **Provenance.** A long one.",
            *(f"    > source {number}" for number in range(1, 11)),
            "    ... 5 lines not shown",
            "    > **Status: unverified.** Nobody checked.",
            "1 passages hold okapi: research 1" + BROKEN.strip(),
        ]
        self.assertEqual(self.cite("okapi").splitlines(), wanted)

    def test_whole_entries_alone_are_printed_until_the_next_would_pass_the_budget(self) -> None:
        gnus = "".join(f"The gnu {number} runs.\n\n" for number in range(60))
        self.write("docs/design/many.md", "# Many\n\n" + gnus)
        said = self.cite("gnu").splitlines()
        self.assertEqual(len(said), look.CITE_LINES + 1)
        self.assertEqual(said[-3:-1], ['40. docs/design/many.md:81: design, under "Many"', "    The gnu 39 runs."])
        last = "60 passages hold gnu: design 60; the first 40 are shown, at most 80 lines"
        self.assertEqual(said[-1], last + BROKEN.strip())
        # An entry that would pass the budget is not begun: five of fourteen lines each fit, and a sixth does not.
        herd = "- The gnu's herd:\n" + "".join(f"  beast {number}\n" for number in range(30))
        self.write("docs/design/many.md", "# Many\n\n" + (herd + "\n") * 7)
        said = self.cite("gnu").splitlines()
        self.assertEqual(len(said), 5 * 14 + 1)
        last = "7 passages hold gnu: design 7; the first 5 are shown, at most 80 lines; of those shown, 5 cut to 12"
        self.assertEqual(said[-1], last + " lines" + BROKEN.strip())

    def test_the_longest_entry_there_can_be_fits_the_budget(self) -> None:
        def block(first: str, mark: str = "", word: str = "") -> str:
            rest = [f"{mark}line {number}{word if number == 30 else ''}" for number in range(1, 41)]
            return "\n".join([first, *rest]) + "\n\n"

        study = (
            "# Old\n\n" + block("**Superseded.** By another.") + block("> **Provenance.** Long.", "> ")
            + block("> **Status: unverified.** Long.", "> ") + block("The okapi, at length.", word=" zebra")
        )
        self.write("docs/research/archive/2026-01-07-long.md", study)
        said = self.cite("zebra").splitlines()
        self.assertEqual(said[0], '1. docs/research/archive/2026-01-07-long.md:129: archived research, under "Old"')
        self.assertEqual(said[9:15], ["    ... 22 lines not shown", "    line 30 zebra", "    line 31", "    line 32",
                                      "    line 33", "    ... 7 lines not shown"])
        self.assertEqual([line[-3:] for line in said if line.startswith("  caveat, ")], [":3:", "45:", "87:"])
        self.assertEqual(said.count("    ... 29 lines not shown"), 3)
        self.assertEqual(len(said), 1 + 14 + 3 * 14 + 1)
        self.assertLessEqual(1 + (look.PASSAGE_LINES + 2) + 3 * (1 + look.CAVEAT_LINES + 2), look.CITE_LINES)

    def test_a_caveat_that_is_itself_found_still_gives_its_marks_and_the_line_that_says_nobody_checked(self) -> None:
        marked = (
            "# Marked\n\n> **Provenance.** Sixteen wombats were read. Each line below is marked:\n\n"
            "- **(verified)** — checked three ways.\n\nThe wombat digs. (verified)\n"
        )
        self.write("docs/research/2026-01-05-marked.md", marked)
        # The block alone is the passage, and the block with the list under it its file's caveat: both are given.
        caveat = [
            "  caveat, docs/research/2026-01-05-marked.md:3:",
            "    > **Provenance.** Sixteen wombats were read. Each line below is marked:",
            "    - **(verified)** — checked three ways.",
        ]
        said = self.cite("sixteen").splitlines()
        self.assertEqual(said[0], '1. docs/research/2026-01-05-marked.md:3: research, under "Marked"')
        self.assertEqual(said[1:5], [caveat[1], *caveat])
        self.assertEqual(len(said), 6)
        # Found after another passage of its study, it is under the caveat that passage brought.
        said = self.cite("wombat").splitlines()
        self.assertEqual(said[0], '1. docs/research/2026-01-05-marked.md:7: research, under "Marked"')
        self.assertEqual(said[2:5], caveat)
        self.assertEqual(said[5:8], [
            '2. docs/research/2026-01-05-marked.md:3: research, under "Marked"',
            caveat[1],
            "  caveat above, at docs/research/2026-01-05-marked.md:3",
        ])
        # The list ends at the next heading: an item of the section after it is no part of the caveat.
        last = "1 passages hold digs: research 1" + BROKEN.strip()
        self.write("docs/research/2026-01-05-marked.md", marked + "\n## What to do\n\n- Feed the wombat.\n")
        self.assertEqual(self.cite("digs").splitlines()[2:6], [*caveat, last])
        self.write("docs/research/2026-01-05-marked.md", marked.replace("\n\nThe wombat", "\n## Do\n\n- The wombat"))
        self.assertEqual(self.cite("digs").splitlines()[2:6], [*caveat, last])
        # A block that is found and cut as a passage is given again as a caveat, which keeps its status line.
        sources = "".join(f"> source {number}\n" for number in range(1, 15))
        block = f"> **Provenance.** The wombat's long one.\n{sources}>\n> **Status: unverified.** Nobody checked.\n"
        self.write("docs/research/2026-01-05-marked.md", f"# Long\n\n{block}")
        said = self.cite("wombat").splitlines()
        self.assertEqual(said[13:15], ["    ... 5 lines not shown", "  caveat, docs/research/2026-01-05-marked.md:3:"])
        self.assertEqual(said[-3:-1], ["    ... 5 lines not shown", "    > **Status: unverified.** Nobody checked."])
        # An archived study whose first passage is its provenance block: one caveat, with the list under it.
        self.write("docs/research/archive/2026-01-05-old.md", marked.replace("wombat", "numbat"))
        said = self.cite("digs", "numbat").splitlines()
        self.assertEqual(said[2:5], [
            "  caveat, docs/research/archive/2026-01-05-old.md:3:",
            "    > **Provenance.** Sixteen numbats were read. Each line below is marked:",
            "    - **(verified)** — checked three ways.",
        ])
        self.assertEqual(len(said), 6)

    def test_a_heading_s_line_is_no_part_of_the_passage_it_opens(self) -> None:
        self.write("docs/design/close.md", "# Close\n\n## The wombat\nIt digs at night.\nAnd sleeps by day.\n")
        wanted = (
            '1. docs/design/close.md:4: design, under "The wombat"\n'
            "    It digs at night.\n    And sleeps by day.\n1 passages hold each of wombat, digs: design 1"
        )
        self.assertEqual(self.cite("wombat", "digs"), wanted + BROKEN)

    def test_find_and_list_print_what_they_did(self) -> None:
        def said(*argv: str) -> str:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(look.main(list(argv)), 0)
            return out.getvalue()

        found = (
            "docs/design/glossary.md:3: - **quorn** — a planted thing.\n"
            "docs/design/harness.md:5: The pen holds every quorn at night, and its gate is shut by the keeper.\n"
            "2 lines hold quorn under docs/design\n"
        )
        self.assertEqual(said("find", "quorn", "docs/design"), found)
        self.assertEqual(said("find", "QUORN", "docs"), "0 lines hold QUORN under docs\n")
        self.assertEqual(said("find", "quorn").splitlines()[-1], "15 lines hold quorn")
        listed = "docs/design/glossary.md\ndocs/design/harness.md\n2 paths under docs/design\n"
        self.assertEqual(said("list", "docs/design"), listed)
        self.assertEqual(said("list").splitlines()[-1], "17 paths")

    def test_a_passage_that_is_its_file_s_caveat_is_not_printed_twice(self) -> None:
        said = self.cite("copied")
        self.assertEqual(said.count("> **Provenance.** A model's report, copied here."), 1)
        self.assertIn("  caveat, docs/research/2026-01-03-survey.md:5:\n", said)

    def test_usage_is_refused_and_no_verb_keeps_the_index(self) -> None:
        for argv in (["cite"], ["cite", *"abcdefghi"], ["cite", "quorn", "--"], ["cite", "..."]):
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(look.main(argv), 2, argv)
        for verb in ("index", "refresh", "build", "rebuild", "kept", "--passages", "--index", "--rebuild"):
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(look.main([verb]), 2, verb)
                self.assertEqual(look.main([verb, "quorn"]), 2, verb)
        eight = [f"zz{letter}" for letter in "abcdefgh"]
        self.assertEqual(self.cite(*eight), f"0 passages hold any of {', '.join(eight)}" + BROKEN)
        # What would be a flag of the command that keeps the index is a word here, and is looked for.
        self.assertEqual(self.cite("--rebuild", "--passages"), "0 passages hold any of --rebuild, --passages" + BROKEN)
        self.assertEqual(list(self.logs.iterdir()), [])
        # A quote a lead types is text, as every mark is, and no part of a query.
        self.assertEqual(self.places('"quorn', "pen)"), ["tools/tool.py:3", "docs/design/harness.md:5"])
        self.assertEqual(self.how('qu"orn', 'OR"'), "memory")

    def test_the_registry_s_rule_is_cited_where_it_is_registered_and_one_that_cannot_load_is_named(self) -> None:
        for path, text in REGISTRY.items():
            self.write(path, text)
        with mock.patch.object(look, "rules", LOADED):
            said = self.cite("each", "held")
            wanted = ["1. tools/check/rules.py:6: check rules", "    planted", "    Each quorn is held."]
            self.assertEqual(said.splitlines()[:3], wanted)
            self.write("tools/check/rules.py", "import nothing_there\n")
            said = self.cite("each", "held")
        unloaded = "; not searched, since it could not be read: the check registry, which could not be loaded"
        self.assertNotIn("check rules", said)
        self.assertTrue(said.endswith(unloaded + BROKEN), said)

    def test_a_source_that_cannot_be_read_is_named_and_a_file_that_is_no_text_holds_no_passage(self) -> None:
        self.write("docs/design/picture.md", "quorn\0quorn\n")
        read = Path.read_bytes

        def refused(path: Path) -> bytes:
            if path.name == "glossary.md":
                raise PermissionError(path)
            return read(path)

        with mock.patch.object(Path, "read_bytes", refused):
            said = self.cite("quorn")
        self.assertNotIn("glossary.md:", said)
        self.assertNotIn("picture.md", said)
        self.assertIn("10 passages hold quorn", said)
        self.assertIn("; not searched, since it could not be read: docs/design/glossary.md; not searched, since", said)


class Checkout(Scratch):
    """What `cite` finds is the checkout as it stands, whatever the index holds: the index answers for the files it
    was built from, and the files answer for themselves when they are not those."""

    def held(self) -> dict[str, bytes]:
        """Every file of the folder the index is kept in."""
        return {file.name: file.read_bytes() for file in self.logs.iterdir()}

    def found(self, *words: str) -> tuple[str, list[str]]:
        return self.how(*words), self.places(*words)

    def commit(self) -> None:
        launch.run(["git", "add", "-A"], cwd=self.root, capture_output=True, check=True)
        commit = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "first"]
        launch.run(commit, cwd=self.root, capture_output=True, check=True)

    def test_a_passage_moved_from_the_design_file_to_its_owner_is_cited_where_it_now_is(self) -> None:
        self.build()
        self.assertEqual(self.places("gate", "keeper"), ["docs/design/harness.md:5"])
        self.write("docs/design/harness.md", "# The harness\n\n## Layout\n\nNothing of it here.\n")
        self.write("tools/tool.py", f'"""tool: a scratch tool.\n\nIt counts each quorn in the pen.\n\n{MOVED}\n"""\n')
        # Before a refresh the files answer, and after it the index does: the new place either way, never the old.
        self.assertEqual(self.found("gate", "keeper"), ("memory", ["tools/tool.py:5"]))
        self.assertEqual(self.build()[0], 0)
        self.assertEqual(self.found("gate", "keeper"), ("index", ["tools/tool.py:5"]))
        wanted = f"1. tools/tool.py:5: tool docstrings\n    {MOVED}\n1 passages hold each of gate, keeper"
        self.assertEqual(self.cite("gate", "keeper"), wanted + ": tool docstrings 1" + BROKEN)

    def test_an_edit_a_new_file_a_rename_and_a_deletion_nobody_committed_are_seen_at_once(self) -> None:
        self.commit()
        self.build()
        before = self.held()
        self.assertEqual(self.how("quorn"), "index")
        # An edit: the passage is cited as the file holds it now.
        edited = "# Glossary\n\n- **okapi** — a shy thing.\n\n- **quorn** — a planted thing.\n"
        self.write("docs/design/glossary.md", edited)
        self.assertEqual(self.found("okapi"), ("memory", ["docs/design/glossary.md:3"]))
        self.assertIn("docs/design/glossary.md:5", self.places("quorn"))
        self.assertNotIn("docs/design/glossary.md:3", self.places("quorn"))
        # A file git does not track yet.
        self.write("docs/research/2026-01-06-new.md", "# New\n\n> **Provenance.** Today.\n\nThe okapi is seen.\n")
        self.assertEqual(self.places("okapi", "seen"), ["docs/research/2026-01-06-new.md:5"])
        # A rename, by git and by hand: the new path alone.
        moved = ["git", "mv", "docs/design/harness.md", "docs/design/pens.md"]
        launch.run(moved, cwd=self.root, capture_output=True, check=True)
        (self.root / "docs/research/2026-01-03-survey.md").rename(self.root / "docs/research/2026-01-03-poll.md")
        self.assertEqual(self.places("gate", "keeper"), ["docs/design/pens.md:5"])
        self.assertEqual(self.places("dreams"), ["docs/research/2026-01-03-poll.md:9"])
        # A deletion.
        (self.root / "docs/decisions/2026-01-01.md").unlink()
        self.assertEqual(self.places("fed"), [])
        self.assertNotIn("decisions", self.cite("quorn"))
        # None of it wrote the index, which still holds the files as they were; a refresh brings it up to them.
        self.assertEqual(self.held(), before)
        self.assertEqual(self.build()[0], 0)
        self.assertEqual(self.found("okapi", "seen"), ("index", ["docs/research/2026-01-06-new.md:5"]))
        self.assertEqual(self.places("gate", "keeper"), ["docs/design/pens.md:5"])
        self.assertEqual(self.places("fed"), [])

    def test_what_git_ignores_and_what_a_link_reaches_are_never_cited(self) -> None:
        self.write(".gitignore", "/local/\n/docs/design/private.md\n")
        self.write("docs/design/private.md", "# Private\n\nThe okapi's den.\n")
        self.write("local/wt/9/docs/design/other.md", "# Another worktree\n\nThe okapi's den.\n")
        outside = self.folder / "outside.md"
        outside.write_text("# Outside\n\nThe okapi's den, outside the repository.\n", encoding="utf-8")
        try:
            (self.root / "docs/design/linked.md").symlink_to(outside)
        except OSError:
            # This account may not make a link: a file stands at the path, and the lookup is told it is one.
            self.write("docs/design/linked.md", outside.read_text(encoding="utf-8"))
            real = look.linked
            self.enterContext(mock.patch.object(look, "linked", lambda path: path.endswith("linked.md") or real(path)))
        linked = "; not opened, being reached through a link: docs/design/linked.md\n"
        for _ in range(2):
            self.assertEqual(self.cite("okapi"), "0 passages hold okapi" + BROKEN.strip() + linked)
            self.build()
        self.assertEqual(self.how("okapi"), "index")

    def test_two_worktrees_on_one_index_each_find_their_own_files_alone(self) -> None:
        self.commit()
        second, third = self.folder / "second", self.folder / "third"
        for worktree in (second, third):
            added = ["git", "worktree", "add", "-q", "--detach", str(worktree)]
            launch.run(added, cwd=self.root, capture_output=True, check=True)
        self.write("docs/design/first.md", "# First\n\nThe okapi of the first worktree.\n")
        self.write("docs/design/second.md", "# Second\n\nThe okapi of the second worktree.\n", second)
        self.assertEqual(self.build()[0], 0)
        self.assertEqual(self.found("okapi"), ("index", ["docs/design/first.md:3"]))
        # The second finds no snapshot of its files in the index the first built, and answers from its own.
        self.at(second)
        self.assertEqual(self.found("okapi"), ("memory", ["docs/design/second.md:3"]))
        self.assertIn("  in all               2 checkout(s) held", self.build()[1])
        self.assertEqual(self.found("okapi"), ("index", ["docs/design/second.md:3"]))
        # The third holds the files the second goes back to, as two issues' worktrees cut from one commit do: one
        # snapshot serves both, and the one that then moves on does not take it from the other.
        (second / "docs/design/second.md").unlink()
        self.build()
        self.at(third)
        self.assertEqual(self.how("quorn"), "index")
        self.assertIn("as it was\n  in all               3 checkout(s) held", self.build()[1])
        self.assertEqual(len(self.snapshots()), 2)
        self.write("docs/design/third.md", "# Third\n\nThe okapi of the third worktree.\n", third)
        self.assertIn("built\n", self.build()[1])
        self.at(second)
        self.assertEqual(self.found("okapi"), ("index", []))
        self.at(self.root)
        self.assertEqual(self.found("okapi"), ("index", ["docs/design/first.md:3"]))
        self.assertEqual(len(self.snapshots()), 3)
        # A worktree that is gone names no snapshot at the next refresh, and one no checkout names is dropped.
        shutil.rmtree(third, ignore_errors=True)
        self.assertFalse(third.exists())
        self.assertIn("  in all               2 checkout(s) held", self.build()[1])
        self.assertEqual(len(self.snapshots()), 2)

    def test_a_worker_s_throwaway_copy_is_answered_by_the_snapshot_of_the_tree_it_copies(self) -> None:
        self.write(".gitattributes", "* text=auto eol=lf\n")
        # A file an editor saved with CRLF, which the copy holds with LF: the same lines, and the same snapshot.
        self.write("docs/design/saved.md", "# Saved\r\n\r\nThe okapi's file,\r\nsaved by an editor.\r\n")
        self.assertEqual(self.build()[0], 0)
        launch.run(["git", "add", "-A"], cwd=self.root, capture_output=True, check=True)
        wrote = launch.run(["git", "write-tree"], cwd=self.root, capture_output=True, text=True, check=True)
        launch.run(["git", "rm", "-q", "--cached", "-r", "."], cwd=self.root, capture_output=True, check=True)
        copy = self.folder / "copy"
        dispatch.clone_tree(self.root, wrote.stdout.strip(), copy)
        self.assertNotIn(b"\r", (copy / "docs/design/saved.md").read_bytes())
        self.write("local/given.txt", "The okapi a prompt names, carried into the copy.\n", copy)
        mine = self.cite("quorn"), self.cite("okapi")
        before = self.held()
        self.at(copy)
        self.assertEqual((self.how("quorn"), self.how("okapi")), ("index", "index"))
        self.assertEqual((self.cite("quorn"), self.cite("okapi")), mine)
        self.assertEqual(self.places("okapi"), ["docs/design/saved.md:3"])
        # What the lead writes after the copy is made is not in it, and the copy answers for its own files.
        self.write("docs/design/later.md", "# Later\n\nThe okapi the lead wrote after the run began.\n")
        self.assertEqual(self.places("okapi"), ["docs/design/saved.md:3"])
        # A write a CLI's rules let through lands in the copy, and is found there by the files alone.
        self.write("docs/design/written.md", "# Written\n\nThe okapi a worker wrote.\n", copy)
        self.assertEqual((self.how("okapi"), len(self.places("okapi"))), ("memory", 2))
        self.assertEqual(self.held(), before)

    def test_an_index_that_is_missing_stale_damaged_or_held_leaves_the_files_to_answer_and_is_not_written(self) -> None:
        wanted = self.places("quorn"), self.cite("quorn", "pen")
        self.assertEqual(self.how("quorn"), "memory")
        self.assertEqual(list(self.logs.iterdir()), [], "a query made the index")
        # A file that is no database, one cut short, and an empty one.
        self.build()
        whole = self.index.read_bytes()
        for damaged in (b"this is no database " * 400, whole[: len(whole) // 2], b""):
            self.index.write_bytes(damaged)
            self.assertEqual((*self.found("quorn"), self.cite("quorn", "pen")), ("memory", *wanted))
            self.assertEqual(self.held(), {look.INDEX: damaged})
        # A snapshot that says another passage is at a place than the file holds there.
        self.index.write_bytes(whole)
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            (snapshot,) = db.execute("SELECT id FROM snapshots").fetchone()
            db.execute(f"UPDATE passages_{snapshot} SET body = 'The quorn is sold.' WHERE path = 'AGENTS.md'")
            db.commit()
        tampered = self.held()
        self.assertEqual(self.found("quorn"), ("memory", wanted[0]))
        self.assertEqual((self.places("sold"), "is sold" in self.cite("quorn")), ([], False))
        self.assertEqual(self.held(), tampered)
        # A row that is no passage's shape.
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute(f"UPDATE passages_{snapshot} SET body = 'The quorn.', line = 'three' WHERE path = 'AGENTS.md'")
            db.commit()
        self.assertEqual(self.found("quorn"), ("memory", wanted[0]))
        # Another process is writing the index: the files answer after a short wait.
        self.index.write_bytes(whole)
        with contextlib.closing(sqlite3.connect(self.index, isolation_level=None)) as writer:
            writer.execute("BEGIN EXCLUSIVE")
            self.assertEqual(self.found("quorn"), ("memory", wanted[0]))
            writer.execute("ROLLBACK")
        self.assertEqual(self.found("quorn"), ("index", wanted[0]))
        # An index with no table of snapshots, as another version of the lookup might make one.
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute("DROP TABLE snapshots")
            db.commit()
        self.assertEqual(self.found("quorn"), ("memory", wanted[0]))

    def test_the_lookup_opens_the_index_to_read_alone_and_once(self) -> None:
        self.build()
        opened, connect = [], sqlite3.connect

        def seen(address: str, *args: object, **named: object) -> sqlite3.Connection:
            opened.append((address, named.get("uri")))
            return connect(address, *args, **named)

        with mock.patch.object(sqlite3, "connect", seen):
            self.assertEqual(self.how("quorn"), "index")
        self.assertEqual(opened, [(f"{self.index.as_uri()}?mode=ro", True)])

    def test_an_index_that_gives_what_its_snapshot_does_not_hold_is_not_believed(self) -> None:
        self.build()
        whole = self.index.read_bytes()
        wanted = self.places("quorn")

        def changed(sql: str) -> None:
            self.index.write_bytes(whole)
            with contextlib.closing(sqlite3.connect(self.index)) as db:
                db.execute(sql)
                db.commit()

        self.assertEqual(self.found("quorn"), ("index", wanted))
        # A passage gone from the snapshot, which then holds fewer than it was built with.
        changed("DELETE FROM passages_1 WHERE path = 'docs/design/harness.md'")
        self.assertEqual(self.found("keeper"), ("memory", ["docs/design/harness.md:5"]))
        # A passage under another heading than its file gives it, at a line counted from the file's end, or
        # under another kind.
        changed("UPDATE passages_1 SET heading = 'What the card reports' WHERE path LIKE '%card.md' AND line = 16")
        self.assertEqual(self.how("subgroup", "size"), "memory")
        self.assertEqual(self.cite("subgroup", "size"), MIXED + BROKEN)
        changed("UPDATE passages_1 SET line = -1, body = '- **A rule.** The quorn is one.' WHERE path = 'AGENTS.md'")
        self.assertEqual(self.found("quorn"), ("memory", wanted))
        changed("UPDATE passages_1 SET kind = 'design' WHERE path = 'AGENTS.md'")
        self.assertEqual(self.found("quorn"), ("memory", wanted))
        # A database that keeps a write-ahead log is not opened: a reader of one makes files beside it.
        self.index.write_bytes(whole)
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute("PRAGMA journal_mode = WAL")
        logged = self.held()
        self.assertEqual(self.found("quorn"), ("memory", wanted))
        self.assertEqual(self.held(), logged)
        self.assertEqual(list(logged), [look.INDEX])

    def test_a_refresh_from_another_checkout_cannot_come_between_finding_a_snapshot_and_searching_it(self) -> None:
        self.build()
        wanted = self.places("quorn")
        search, tried = look.matched, []

        def meanwhile(db: sqlite3.Connection, table: str, words: list[str]) -> tuple:
            # Another process rebuilds the index now, the snapshot found and not yet searched: it is refused.
            tried.append(self.build("--rebuild"))
            return search(db, table, words)

        with mock.patch.object(look, "matched", meanwhile):
            self.assertEqual(self.found("quorn"), ("index", wanted))
        self.assertEqual([code for code, _ in tried[:1]], [1])
        self.assertIn("was not written (OperationalError", tried[0][1])
        self.assertEqual(self.found("quorn"), ("index", wanted))

    def test_a_file_of_tools_git_does_not_list_is_in_the_manifest_and_a_missing_module_leaves_the_files(self) -> None:
        # The registry is loaded by Python, which imports what .gitignore names too: such a file is no source,
        # and the snapshot is still held to it.
        self.write(".gitignore", "/local/\n/tools/check/private.py\n")
        self.write("tools/check/private.py", "RULE = 'a quorn nobody lists'\n")
        self.build()
        self.assertEqual(self.how("quorn"), "index")
        self.assertNotIn("private.py", self.cite("quorn"))
        (self.root / "tools/check/private.py").unlink()
        self.assertEqual(self.how("quorn"), "memory")
        self.build()
        # The tests of tools/ and a compiled copy are not what the registry is loaded from.
        self.write("tools/tests/test_more.py", "MORE = 1\n")
        self.write("tools/check/__pycache__/rules.cpython-314.pyc", "compiled\n")
        self.assertEqual(self.how("quorn"), "index")
        # With no module to say where the logs are, or one that does not parse, the files answer.
        for failure in (ModuleNotFoundError("No module named 'gatelog'"), SyntaxError("invalid syntax")):
            with mock.patch.object(look, "index_path", side_effect=failure):
                self.assertEqual(self.found("quorn"), ("memory", self.places("quorn")))
        # A rule registered in a file .gitignore names is loaded with the registry, and is not cited.
        private = '"""More."""\n\nfrom core import check\n\n\n@check("hidden", rule="A quorn nobody lists.")\n'
        self.write("tools/check/private.py", private + "def hidden():\n    return []\n")
        both = '"""The checks."""\n\nimport private  # noqa: F401\nimport rules  # noqa: F401\n'
        self.write("tools/check/__main__.py", both)
        with mock.patch.object(look, "rules", LOADED):
            self.assertIn(("tools/check/private.py", 6, ["hidden", "A quorn nobody lists."]), look.rules())
            said = self.cite("quorn")
            self.build()
            self.assertEqual((self.how("quorn"), self.cite("quorn")), ("index", said))
        self.assertIn("tools/check/rules.py:6: check rules\n    planted\n", said)
        self.assertNotIn("nobody lists", said)
        # With a file of tools/ reached through a link, the index is not asked for at all.
        real = look.linked
        with (
            mock.patch.object(look, "linked", lambda path: path == "tools/tool.py" or real(path)),
            mock.patch.object(look, "from_index", side_effect=AssertionError("the index was asked")),
        ):
            said = self.cite("quorn")
        self.assertIn("not searched, since it could not be read: the check registry, since a file of tools/ is", said)
        self.assertIn("not opened, being reached through a link: tools/tool.py", said)
        self.assertNotIn("check rules", said)

    def test_with_no_full_text_search_the_files_are_scanned_and_the_last_line_says_how_they_are_ordered(self) -> None:
        self.build()
        with mock.patch.object(look, "matched", side_effect=sqlite3.OperationalError("no such module: fts5")):
            self.assertEqual(self.how("quorn"), "scan")
            said = self.cite("quorn", "pen")
            # Every word first, then how often, then path and line; and any of them when none holds all.
            self.assertEqual(self.places("quorn", "pen"), ["docs/design/harness.md:5", "tools/tool.py:3"])
            self.assertEqual(self.places("quorn", "sleep"), ["docs/research/2026-01-03-survey.md:7"])
            self.assertEqual(len(self.places("quorn", "zzz")), 11)
            self.assertEqual(self.places("zzz"), [])
        self.assertTrue(said.endswith("; ordered by count, since SQLite's full-text search could not be used\n"))
        self.assertIn("2 passages hold each of quorn, pen: tool docstrings 1, design 1", said)
        with mock.patch.dict(sys.modules, {"sqlite3": None}):
            self.assertEqual((self.how("quorn"), len(self.places("quorn"))), ("scan", 11))


class Kept(Scratch):
    """`python tools/dispatch.py --passages`: the one command that writes the passages index."""

    def test_the_command_builds_leaves_alone_what_is_current_rebuilds_and_says_what_the_index_holds(self) -> None:
        code, out = self.build()
        self.assertEqual(code, 0)
        self.assertIn(f"the passages index: {self.index}, ", out)
        self.assertIn("  this checkout       23 passage(s) of   13 source(s), built\n", out)
        self.assertIn("  in all               1 checkout(s) held\n", out)
        self.assertEqual(self.snapshots(), [(1, 23)])
        first = self.index.read_bytes()
        code, out = self.build()
        self.assertEqual((code, "23 passage(s) of   13 source(s), as it was" in out), (0, True))
        self.assertEqual(self.index.read_bytes(), first, "a refresh with nothing new changed the index")
        # A rebuild empties the index where it is: no file is deleted under a process that has it open.
        with mock.patch.object(dispatch, "_drop_index", side_effect=AssertionError("deleted")):
            code, out = self.build("--rebuild")
        self.assertEqual((code, "source(s), built" in out, self.snapshots()), (0, True, [(1, 23)]))
        self.assertEqual(self.build("--again")[0], 2)
        self.assertEqual(self.build("--rebuild", "--rebuild")[0], 2)

    def test_a_file_that_is_no_database_is_deleted_and_built_and_a_failure_keeps_what_the_index_held(self) -> None:
        self.index.write_bytes(b"this is no database " * 400)
        self.index.with_name(look.INDEX + "-journal").write_bytes(b"left by a killed process")
        self.assertEqual(self.build()[0], 0)
        self.assertEqual((self.how("quorn"), self.snapshots()), ("index", [(1, 23)]))
        first = self.index.read_bytes()
        # The registry cannot be loaded: a snapshot with no rule in it is not kept.
        self.write("docs/design/more.md", "# More\n\nThe okapi.\n")
        with mock.patch.object(look, "rules", return_value=None):
            code, out = self.build()
        self.assertEqual(code, 1)
        self.assertIn("dispatch: the passages index was not written (Unbuilt: the check registry, which could not", out)
        self.assertEqual(self.index.read_bytes(), first)
        # No full-text search in this Python's SQLite: said, and nothing kept.
        with mock.patch.object(look, "fill", side_effect=sqlite3.OperationalError("no such module: fts5")):
            code, out = self.build()
        self.assertEqual((code, "was not written (OperationalError: no such module: fts5)" in out), (1, True))
        self.assertEqual(self.index.read_bytes(), first)
        # Another process holds the index: said, and left to it.
        with contextlib.closing(sqlite3.connect(self.index, isolation_level=None)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            code, out = self.build()
            writer.execute("ROLLBACK")
        self.assertEqual((code, "was not written (OperationalError" in out), (1, True))
        self.assertEqual(self.build()[0], 0)
        self.assertEqual((self.how("okapi"), self.snapshots()), ("index", [(2, 24)]))

    def test_an_index_that_lost_its_table_of_snapshots_is_made_again_by_either_command(self) -> None:
        for argv in ((), ("--rebuild",)):
            self.build()
            with contextlib.closing(sqlite3.connect(self.index)) as db:
                db.execute("DROP TABLE snapshots")
                db.commit()
            code, out = self.build(*argv)
            self.assertEqual((code, "source(s), built" in out, self.snapshots()), (0, True, [(1, 23)]), argv)
            self.assertEqual(self.how("quorn"), "index")
        # A snapshot whose table is gone, or lost a passage, is built again, and its checkout names the new one.
        for damage in ("DROP TABLE passages_1", "DELETE FROM passages_1 WHERE path = 'AGENTS.md'"):
            self.build("--rebuild")
            with contextlib.closing(sqlite3.connect(self.index)) as db:
                db.execute(damage)
                db.commit()
            self.assertEqual(self.how("quorn"), "memory")
            code, out = self.build()
            self.assertEqual((code, "source(s), built" in out, self.snapshots()), (0, True, [(1, 23)]), damage)
            self.assertEqual(self.how("quorn"), "index")
        # A file that keeps a write-ahead log, which the lookup does not open, is put back to a rollback journal.
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute("PRAGMA journal_mode = WAL")
        self.assertEqual(self.how("quorn"), "memory")
        self.assertEqual((self.build()[0], self.how("quorn")), (0, "index"))
        self.assertEqual([file.name for file in self.logs.iterdir()], [look.INDEX])
        # A table of another kind whose name is like a snapshot's is not this index's to drop.
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute("CREATE TABLE passages_7 (kept TEXT)")
            db.commit()
        self.assertEqual(self.build("--rebuild")[0], 0)
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM passages_7").fetchone(), (0,))

    def test_an_index_made_as_another_version_makes_one_is_emptied_and_made_again(self) -> None:
        self.build()
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute("UPDATE made SET stamp = 'passages 0'")
            db.commit()
        code, out = self.build()
        self.assertEqual((code, "source(s), built" in out, self.snapshots()), (0, True, [(1, 23)]))


if __name__ == "__main__":
    unittest.main()
