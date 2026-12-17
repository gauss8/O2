"""The tests of tools/names.py, of the `name` verb of tools/look.py, and of what is built on them.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test that needs files makes a scratch repository in a temporary folder and points the tools at it,
with git held to that folder: no variable git reads from a hook's environment reaches it.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import dispatch  # noqa: E402
import launch  # noqa: E402
import look  # noqa: E402
import names  # noqa: E402
import review  # noqa: E402

ISSUE = """\
def asked(*args: str, stdin: str | None = None) -> str:
    return "".join(args)


def other() -> str:
    return asked("a")
"""
IDLE = """\
import subprocess


def asked(number: int) -> int:
    subprocess.run(["true"])
    return number


class Means:
    asked: int = 0

    def twice(self) -> int:
        return self.again() + self.again()

    def again(self) -> int:
        return 1
"""
CALLERS = """\
import issue
import issue as desk
from issue import asked as ask
from idle import Means


def by_module() -> str:
    return issue.asked("a")


def by_other_module_name() -> str:
    return desk.asked("b")


def by_other_name() -> str:
    return ask("c")


def by_value(thing) -> str:
    return thing.asked("d")


def own(asked: str) -> str:
    run = asked
    return run


def given() -> Means:
    return Means(asked=3)
"""
SOURCES = {"tools/issue.py": ISSUE, "tools/idle.py": IDLE, "tools/callers.py": CALLERS}


def said(asked: str, sources: dict[str, str] = SOURCES, **more: object) -> str:
    given = {"unread": [], "others": [], "folder": "", **more}
    tree = names.Tree({path: names.facts_of(text.encode()) for path, text in sources.items()}, given["unread"])
    return names.answer(asked, tree, "a tree", given["others"], given["folder"])


class Rows(unittest.TestCase):
    """What a lookup says of sources held in memory."""

    def test_a_definition_has_its_module_its_class_and_its_signature(self) -> None:
        out = said("asked")
        self.assertIn(
            "asked tools/issue.py:1 defined in module issue: def asked(*args: str, stdin: str | None=None) -> str", out
        )
        self.assertIn("asked tools/idle.py:4 defined in module idle: def asked(number: int) -> int", out)
        self.assertIn("asked tools/idle.py:10 defined in class Means of module idle: asked: int = 0", out)

    def test_a_use_through_an_import_is_traced_to_its_definition(self) -> None:
        out = said("asked")
        self.assertIn("asked tools/callers.py:8 call in by_module: issue.asked -> tools/issue.py:1", out)
        self.assertIn("asked tools/issue.py:6 call in other: asked -> tools/issue.py:1", out)

    def test_an_import_under_another_name_is_followed(self) -> None:
        out = said("asked")
        self.assertIn("asked tools/callers.py:12 call in by_other_module_name: desk.asked -> tools/issue.py:1", out)
        self.assertIn("asked tools/callers.py:16 call in by_other_name: ask, as `ask` -> tools/issue.py:1", out)
        self.assertIn("asked tools/callers.py:3 import: from issue import asked as ask -> tools/issue.py:1", out)

    def test_a_name_defined_twice_is_flagged_and_an_untraced_use_says_so(self) -> None:
        out = said("asked")
        self.assertIn("3 definitions share the name", out)
        self.assertIn("asked tools/callers.py:20 call in by_value: thing.asked, by name alone", out)
        self.assertIn("asked tools/callers.py:29 keyword in given: asked=, by name alone", out)
        self.assertTrue(out.endswith("10 rows for asked: 3 defined, 5 traced to one, 2 by name alone\n"), out)

    def test_an_owner_keeps_to_one_definition_and_counts_the_rest(self) -> None:
        out = said("idle.asked")
        self.assertIn("asked tools/idle.py:4 defined in module idle", out)
        self.assertNotIn("tools/idle.py:10", out)
        self.assertNotIn("tools/issue.py:1", out)
        self.assertIn("traced to another definition of the name, so not a row: 5 uses", out)
        self.assertIn("asked tools/callers.py:20 call in by_value: thing.asked, by name alone", out)
        fields = said("Means.asked")
        self.assertIn("asked tools/callers.py:29 keyword in given: asked=, by name alone", fields)

    def test_a_function_s_own_name_is_no_row_and_is_counted(self) -> None:
        out = said("asked")
        self.assertNotIn("tools/callers.py:24", out)
        self.assertNotIn("tools/callers.py:23", out)
        self.assertIn("a function's own variable or argument, or a builtin, so not a row: 1 uses", out)

    def test_a_use_of_a_module_the_tree_does_not_hold_is_counted_by_module(self) -> None:
        out = said("run")
        self.assertIn("traced to a module this tree does not hold, so not a row: subprocess 1", out)
        self.assertIn("no Python file here defines `run`", out)
        self.assertTrue(out.endswith("0 rows for run: 0 defined, 0 traced to one, 0 by name alone\n"), out)

    def test_self_is_traced_to_the_class_it_is_in(self) -> None:
        out = said("again")
        self.assertIn("again tools/idle.py:13 call in Means.twice: self.again -> tools/idle.py:15", out)
        self.assertTrue(out.endswith("2 rows for again: 1 defined, 1 traced to it, 0 by name alone\n"), out)

    def test_a_file_that_does_not_parse_is_named_and_is_not_no_caller(self) -> None:
        out = said("asked", {**SOURCES, "tools/broken.py": "def asked(:\n"})
        self.assertIn("Python that does not parse, so no use inside it has a row: tools/broken.py", out)
        self.assertTrue(out.endswith(", and a file above was not read: that is not no caller\n"), out)

    def test_a_file_that_could_not_be_read_is_named_and_is_not_no_caller(self) -> None:
        out = said("asked", unread=["tools/locked.py"])
        self.assertIn("Python that could not be read, so no use inside it has a row: tools/locked.py", out)
        self.assertTrue(out.endswith(", and a file above was not read: that is not no caller\n"), out)

    def test_other_languages_are_counted_by_their_endings(self) -> None:
        others = ["crates/a/src/lib.rs", "crates/a/shaders/a.slang", "docs/design/a.md", "tools/hooks/pre-push"]
        out = said("asked", others=others)
        self.assertIn(
            "not Python, so a use in one has no row: 4 files (.md 1, .rs 1, .slang 1, no ending 1)", out
        )

    def test_the_rows_are_in_one_order_whatever_order_the_files_came_in(self) -> None:
        self.assertEqual(said("asked"), said("asked", dict(reversed(SOURCES.items()))))

    def test_a_folder_keeps_the_uses_to_it_and_says_what_it_left_out(self) -> None:
        out = said("asked", {**SOURCES, "crates/x.py": "import issue\nissue.asked()\n"}, folder="crates")
        self.assertIn("asked crates/x.py:2 call: issue.asked -> tools/issue.py:1", out)
        self.assertIn("asked tools/issue.py:1 defined in module issue", out)
        self.assertNotIn("tools/callers.py", out)
        self.assertIn("not under crates, so not shown: 7 rows", out)

    def test_a_name_a_module_has_from_another_is_followed_under_either_name(self) -> None:
        sources = {
            "tools/briefs.py": "SLOT = 'Fault'\n",
            "tools/review.py": "from briefs import SLOT as FAULT\n\n\ndef shown() -> str:\n    return FAULT\n",
            "tools/land.py": "import review\n\n\ndef posted() -> str:\n    return review.FAULT\n",
            "tools/push.py": "from review import FAULT\nprint(FAULT)\n",
            "tools/far.py": "FAULT = 1\n\n\ndef mine() -> int:\n    return FAULT\n",
        }
        out = said("SLOT", sources)
        self.assertIn("SLOT tools/review.py:5 use in shown: FAULT, as `FAULT` -> tools/briefs.py:1", out)
        self.assertIn("SLOT tools/land.py:5 use in posted: review.FAULT, as `FAULT` -> tools/briefs.py:1", out)
        self.assertIn("SLOT tools/push.py:2 use: FAULT, as `FAULT` -> tools/briefs.py:1", out)
        self.assertNotIn("tools/far.py", out)

    def test_an_attribute_of_no_plain_name_is_by_name_alone(self) -> None:
        source = "def close():\n    pass\n\n\ndef f(path):\n    path.open('x').close()\n    close()\n"
        out = said("close", {"tools/a.py": source})
        self.assertIn("close tools/a.py:6 call in f: (...).close, by name alone", out)
        self.assertIn("close tools/a.py:7 call in f: close -> tools/a.py:1", out)

    def test_an_import_inside_a_function_binds_its_name_for_that_function_alone(self) -> None:
        sources = {
            "tools/a.py": "def run():\n    pass\n",
            "tools/b.py": "def run():\n    pass\n",
            "tools/c.py": (
                "def first():\n    from a import run as go\n    go()\n\n\n"
                "def second():\n    from b import run as go\n    go()\n"
            ),
        }
        out = said("a.run", sources)
        self.assertIn("run tools/c.py:3 call in first: go, as `go` -> tools/a.py:1", out)
        self.assertNotIn("tools/c.py:8", out)
        out = said("b.run", sources)
        self.assertIn("run tools/c.py:8 call in second: go, as `go` -> tools/b.py:1", out)
        self.assertNotIn("tools/c.py:3", out)
        # An argument of the name that an import in the function then binds is what the import names.
        again = "def f(go):\n    from a import run as go\n    go()\n"
        out = said("run", {**sources, "tools/d.py": again})
        self.assertIn("run tools/d.py:3 call in f: go, as `go` -> tools/a.py:1", out)
        # And an import in one function is not what the name is in another, or in the module.
        local = "def helper():\n    from subprocess import run\n    run([])\n\n\ndef run():\n    pass\n\n\nrun()\n"
        out = said("run", {"tools/e.py": local})
        self.assertIn("run tools/e.py:10 call: run -> tools/e.py:6", out)
        # The import in the helper, and the helper's call.
        self.assertIn("traced to a module this tree does not hold, so not a row: subprocess 2", out)

    def test_an_argument_of_an_import_s_other_name_is_the_function_s_own(self) -> None:
        source = "from issue import asked as ask\n\n\ndef f(ask: str) -> str:\n    return ask\n"
        out = said("asked", {"tools/issue.py": ISSUE, "tools/b.py": source})
        self.assertNotIn("tools/b.py:5", out)
        # And a function inside one that has the other name is no other definition of this one.
        inner = "from issue import asked as ask\n\n\ndef outer():\n    def ask():\n        pass\n\n    ask()\n"
        out = said("asked", {"tools/issue.py": ISSUE, "tools/b.py": inner})
        self.assertNotIn("tools/b.py:8", out)
        self.assertNotIn("traced to another definition", out)

    def test_an_import_from_where_the_file_is_names_the_file_there(self) -> None:
        sources = {
            "p/helpers.py": "def run():\n    pass\n",
            "q/helpers.py": "def run():\n    pass\n",
            "p/job.py": "from .helpers import run\nrun()\n",
            "p/deep/job.py": "from ..helpers import run\nrun()\n",
        }
        out = said("run", sources)
        self.assertIn("run p/job.py:2 call: run -> p/helpers.py:1\n", out)
        self.assertIn("run p/deep/job.py:2 call: run -> p/helpers.py:1\n", out)
        # With the file at that place not read, the use is of no other package's module.
        rest = {path: text for path, text in sources.items() if path != "p/helpers.py"}
        out = said("run", rest, unread=["p/helpers.py"])
        self.assertIn("run p/job.py:2 call: run, by name alone", out)
        top = said("run", {"job.py": "from . import run\nrun()\n", "q/helpers.py": sources["q/helpers.py"]})
        self.assertIn("run job.py:2 call: run, by name alone", top)

    def test_a_class_s_body_reads_the_names_the_class_has_bound_by_then(self) -> None:
        source = (
            "def run():\n    return 1\n\n\nclass C:\n    first = run()\n\n"
            "    def run(self):\n        return 2\n\n    second = run\n"
        )
        out = said("run", {"tools/a.py": source})
        self.assertIn("run tools/a.py:6 call in C: run -> tools/a.py:1", out)
        self.assertIn("run tools/a.py:11 use in C: run -> tools/a.py:8", out)
        late = "def run():\n    return 1\n\n\nclass C:\n    run = (\n        run()\n    )\n"
        self.assertIn("run tools/a.py:7 call in C: run -> tools/a.py:1", said("run", {"tools/a.py": late}))

    def test_each_lambda_and_comprehension_has_its_own_names(self) -> None:
        source = (
            "def run():\n    return []\n\n\na = lambda run: run\nb = lambda: run()\n"
            "items = [run for run in run()]\nmore = [x for x in run()]\n"
        )
        out = said("run", {"tools/a.py": source})
        for line in (6, 7, 8):
            self.assertIn(f"run tools/a.py:{line} call: run -> tools/a.py:1", out)
        self.assertTrue(out.endswith("4 rows for run: 1 defined, 3 traced to it, 0 by name alone\n"), out)

    def test_self_is_its_class_in_a_method_and_in_no_function_inside_one(self) -> None:
        source = (
            "class C:\n    def run(self):\n        pass\n\n    def m(self):\n"
            "        def invoke(self):\n            return self.run()\n\n"
            "        self.run()\n        return invoke\n"
        )
        out = said("run", {"tools/a.py": source})
        self.assertIn("run tools/a.py:7 call in C.m.invoke: self.run, by name alone", out)
        self.assertIn("run tools/a.py:9 call in C.m: self.run -> tools/a.py:2", out)
        second = "class C:\n    def run(self):\n        pass\n\n    def m(self, cls):\n        cls.run()\n"
        out = said("run", {"tools/a.py": second + "        self.run()\n"})
        self.assertIn("run tools/a.py:6 call in C.m: cls.run, by name alone", out)
        self.assertIn("run tools/a.py:7 call in C.m: self.run -> tools/a.py:2", out)

    def test_a_signature_keeps_its_type_parameters(self) -> None:
        out = said("first", {"tools/a.py": "def first[T: int](x: T) -> T:\n    return x\n"})
        self.assertIn("first tools/a.py:1 defined in module a: def first[T: int](x: T) -> T", out)

    def test_a_use_of_a_module_that_does_not_parse_is_by_name_alone_and_never_left_out(self) -> None:
        out = said("asked", {**SOURCES, "tools/issue.py": "def asked(:\n"})
        self.assertIn("asked tools/callers.py:8 call in by_module: issue.asked, by name alone", out)
        self.assertIn("asked tools/callers.py:16 call in by_other_name: ask, as `ask`, by name alone", out)
        self.assertNotIn("traced to a module this tree does not hold", out)
        rest = {path: text for path, text in SOURCES.items() if "issue" not in path}
        dark = said("asked", rest, unread=["tools/issue.py"])
        self.assertIn("asked tools/callers.py:8 call in by_module: issue.asked, by name alone", dark)
        package = "from tools import issue\n\n\ndef f():\n    issue.asked()\n"
        dark = said("asked", {"tools/idle.py": IDLE, "tools/b.py": package}, unread=["tools/issue.py"])
        self.assertIn("asked tools/b.py:5 call in f: issue.asked, by name alone", dark)
        self.assertNotIn("traced to a module this tree does not hold", dark)

    def test_a_module_s_or_a_class_s_own_binding_is_no_use_of_another_definition(self) -> None:
        field = "from issue import asked\n\n\nclass Form:\n    asked: int = 0\n"
        out = said("issue.asked", {"tools/issue.py": ISSUE, "tools/b.py": field})
        self.assertNotIn("tools/b.py:5", out)
        out = said("A", {"tools/a.py": "(\n    A,\n    B,\n) = 1, 2\n"})
        self.assertTrue(out.endswith("1 rows for A: 1 defined, 0 traced to it, 0 by name alone\n"), out)

    def test_a_name_is_followed_under_each_name_it_goes_by_through_any_number_of_modules(self) -> None:
        sources = {"tools/a.py": "def run():\n    pass\n", "tools/b.py": "from a import run as go\n"}
        for number in range(8):
            before = "b" if number == 0 else f"m{number - 1}"
            sources[f"tools/m{number}.py"] = f"from {before} import go\n"
        sources["tools/c.py"] = "from b import go as start\nstart()\n"
        sources["tools/z.py"] = "import m7\nfrom m7 import go\nm7.go()\ngo()\ndel go\n"
        sources["tools/loop.py"] = "from loop import run as again\nagain()\n"
        out = said("run", sources)
        self.assertIn("run tools/c.py:1 import: from b import go as start -> tools/a.py:1", out)
        self.assertIn("run tools/c.py:2 call: start, as `start` -> tools/a.py:1", out)
        self.assertIn("run tools/z.py:2 import: from m7 import go -> tools/a.py:1", out)
        self.assertIn("run tools/z.py:3 call: m7.go, as `go` -> tools/a.py:1", out)
        self.assertIn("run tools/z.py:4 call: go, as `go` -> tools/a.py:1", out)
        self.assertIn("run tools/z.py:5 del: go, as `go` -> tools/a.py:1", out)
        self.assertIn("run tools/loop.py:2 call: again, as `again`, by name alone", out)

    def test_an_attribute_of_a_run_of_names_is_followed_through_the_module_they_name(self) -> None:
        sources = {
            "pkg/facade.py": "from pkg.core import run as go\n\n\nclass Box:\n    def run(self):\n        pass\n",
            "pkg/core.py": "def run():\n    pass\n",
            "tools/a.py": (
                "import os.path\nimport pkg.facade\n\n\ndef f():\n    pkg.facade.go()\n"
                "    pkg.facade.Box.run\n    os.path.run()\n"
            ),
        }
        out = said("run", sources)
        self.assertIn("run tools/a.py:6 call in f: pkg.facade.go, as `go` -> pkg/core.py:1", out)
        self.assertIn("run tools/a.py:7 use in f: pkg.facade.Box.run -> pkg/facade.py:5", out)
        self.assertIn("traced to a module this tree does not hold, so not a row: os 1", out)

    def test_a_module_that_both_defines_a_name_and_has_it_from_another_leads_to_both(self) -> None:
        facade = "try:\n    from a import run\nexcept ImportError:\n    def run():\n        pass\n"
        sources = {
            "tools/a.py": "def run():\n    pass\n",
            "tools/facade.py": facade,
            "tools/c.py": "import facade\nfacade.run()\n",
        }
        self.assertIn("run tools/c.py:2 call: facade.run -> tools/a.py:1, tools/facade.py:4", said("run", sources))
        self.assertIn("run tools/c.py:2 call: facade.run -> tools/a.py:1", said("a.run", sources))

    def test_a_use_that_may_be_of_a_module_not_read_is_never_counted_as_another_definition_s(self) -> None:
        both = "try:\n    from a import run\nexcept ImportError:\n    from b import run\nrun()\n"
        sources = {"tools/a.py": "def run():\n    pass\n", "tools/d.py": "def run():\n    pass\n", "tools/c.py": both}
        out = said("d.run", sources, unread=["tools/b.py"])
        self.assertIn("run tools/c.py:5 call: run, by name alone", out)
        # The one use that is another definition's for sure is the import that names it, on line 2.
        self.assertIn("traced to another definition of the name, so not a row: 1 uses", out)
        # A name a module has from one that was not read is still that name, by name alone.
        chain = {"tools/review.py": "from briefs import SLOT as FAULT\n"}
        chain["tools/land.py"] = "import review\nreview.FAULT\n"
        out = said("SLOT", chain, unread=["tools/check/briefs.py"])
        self.assertIn("SLOT tools/land.py:2 use: review.FAULT, as `FAULT`, by name alone", out)

    def test_an_owner_is_a_class_a_module_s_top_or_the_function_around(self) -> None:
        source = "def outer():\n    def typed():\n        pass\n\n    typed()\n\n\ndef typed():\n    pass\n"
        out = said("a.typed", {"tools/a.py": source})
        self.assertIn("typed tools/a.py:8 defined in module a", out)
        self.assertNotIn("tools/a.py:2 defined", out)
        out = said("outer.typed", {"tools/a.py": source})
        self.assertIn("typed tools/a.py:2 defined in a function of module a", out)
        self.assertIn("typed tools/a.py:5 call in outer: typed -> tools/a.py:2", out)
        self.assertNotIn("tools/a.py:8", out)

    def test_touched_names_what_a_span_changes_and_no_function_inside_a_function(self) -> None:
        source = b"A, B = 1, 2\n\n\ndef outer():\n    def inner():\n        pass\n\n\nclass C:\n    f = 1\n"
        facts = names.facts_of(source)
        self.assertEqual(names.touched(facts, [range(1, 2)]), {"A", "B"})
        self.assertEqual(names.touched(facts, [range(5, 7)]), {"outer"})
        self.assertEqual(names.touched(facts, [range(10, 11)]), {"C", "f"})
        self.assertEqual(names.touched(facts, [range(3, 3), range(8, 9)]), set())


class Scratch(unittest.TestCase):
    """A scratch repository that the tools read in place of this one."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        held[dispatch.INSIDE] = os.environ.pop(dispatch.INSIDE, None)
        self.addCleanup(lambda: os.environ.update({key: value for key, value in held.items() if value is not None}))
        for key, value in (("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_NOSYSTEM", "1")):
            os.environ[key] = value
            self.addCleanup(os.environ.pop, key, None)
        folder = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        self.root = Path(folder).resolve() / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        self.put(".gitignore", "/local/\n")
        for path, text in SOURCES.items():
            self.put(path, text)
        self.use(self.root)

    def use(self, root: Path) -> None:
        """Point the tools at the checkout `root`."""
        for module in (names, look, review):
            self.enterContext(mock.patch.object(module, "ROOT", root))

    def git(self, *args: str, cwd: Path | None = None) -> str:
        who = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
        done = launch.run(["git", *who, *args], cwd=cwd or self.root, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def put(self, path: str, text: str, root: Path | None = None) -> None:
        file = (root or self.root) / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())

    def fresh(self, asked: str) -> str:
        """What a build that keeps nothing and was kept nothing says."""
        with mock.patch.object(names, "KEPT", f"{names.FOLDER}/none.json"):
            return names.lookup(asked, keep=False)


class WorkingTree(Scratch):
    """What a lookup says of the working tree, and what it keeps."""

    def test_a_repeated_lookup_parses_nothing_again_and_gives_the_same_rows(self) -> None:
        with mock.patch.object(names, "facts_of", wraps=names.facts_of) as parsed:
            first = names.lookup("asked")
            self.assertEqual(parsed.call_count, 3)
            self.assertTrue((self.root / names.KEPT).is_file())
            self.assertEqual(names.lookup("asked"), first)
            self.assertEqual(parsed.call_count, 3)
        self.assertEqual(first, self.fresh("asked"))
        self.assertIn("names of the working tree, 3 Python files, hash ", first)

    def test_after_each_kind_of_edit_the_rows_are_a_fresh_build_s(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "first")
        names.lookup("asked")

        def looked() -> tuple[str, int]:
            """The rows, and how many files were parsed for them."""
            with mock.patch.object(names, "facts_of", wraps=names.facts_of) as parsed:
                return names.lookup("asked"), parsed.call_count

        self.put("tools/callers.py", CALLERS + "\n\ndef late() -> str:\n    return issue.asked('e')\n")
        edited = looked()
        self.assertIn("asked tools/callers.py:33 call in late: issue.asked -> tools/issue.py:1", edited[0])
        self.assertEqual(edited, (self.fresh("asked"), 1))
        self.put("tools/more.py", "from issue import asked\nasked('f')\n")
        added = looked()
        self.assertIn("asked tools/more.py:2 call: asked -> tools/issue.py:1", added[0])
        self.assertEqual(added, (self.fresh("asked"), 1))
        (self.root / "tools/more.py").rename(self.root / "tools/moved.py")
        moved = looked()
        self.assertIn("asked tools/moved.py:2 call: asked -> tools/issue.py:1", moved[0])
        self.assertNotIn("tools/more.py", moved[0])
        self.assertEqual(moved, (self.fresh("asked"), 0))
        (self.root / "tools/callers.py").unlink()
        gone = looked()
        self.assertNotIn("tools/callers.py", gone[0])
        self.assertEqual(gone, (self.fresh("asked"), 0))

    def test_two_worktrees_at_one_commit_each_see_their_own_edits(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "first")
        other = self.root.parent / "other"
        self.git("worktree", "add", "-q", str(other), "-b", "other")
        self.put("tools/here.py", "import issue\nissue.asked('here')\n")
        self.put("tools/there.py", "import issue\nissue.asked('there')\n", other)
        here = names.lookup("asked")
        self.use(other)
        there = names.lookup("asked")
        self.assertIn("asked tools/here.py:2", here)
        self.assertNotIn("tools/there.py", here)
        self.assertIn("asked tools/there.py:2", there)
        self.assertNotIn("tools/here.py", there)
        self.assertTrue((self.root / names.KEPT).is_file() and (other / names.KEPT).is_file())
        self.assertEqual(there, self.fresh("asked"))

    def test_a_file_that_cannot_be_read_or_parsed_and_another_language_are_each_named(self) -> None:
        self.put("tools/broken.py", "def asked(:\n")
        self.put("tools/linked.py", "import issue\nissue.asked('g')\n")
        self.put("crates/a/src/lib.rs", "fn main() { asked(); }\n")
        with mock.patch.object(look, "linked", side_effect=lambda path: path == "tools/linked.py"):
            out = names.lookup("asked")
        self.assertIn("Python that does not parse, so no use inside it has a row: tools/broken.py", out)
        self.assertIn("Python that could not be read, so no use inside it has a row: tools/linked.py", out)
        self.assertIn("not Python, so a use in one has no row: 2 files (.rs 1, no ending 1)", out)
        self.assertNotIn("lib.rs:", out)
        self.assertIn("names of the working tree, 5 Python files", out)

    def test_a_worker_keeps_nothing_and_a_record_that_cannot_be_written_changes_no_row(self) -> None:
        with mock.patch.dict(os.environ, {dispatch.INSIDE: "1"}):
            inside = names.lookup("asked")
        self.assertFalse((self.root / names.FOLDER).exists())
        (self.root / "local").mkdir()
        (self.root / names.FOLDER).write_text("in the way\n", encoding="utf-8")
        self.assertEqual(names.lookup("asked"), inside)
        (self.root / names.FOLDER).unlink()
        (self.root / names.KEPT).parent.mkdir(parents=True)
        (self.root / names.KEPT).write_text('{"shape": 0, "files": {"x": 1}}', encoding="utf-8")
        self.assertEqual(names.lookup("asked"), inside)
        (self.root / names.KEPT).write_text("{cut short", encoding="utf-8")
        self.assertEqual(names.lookup("asked"), inside)

    def test_a_record_that_was_changed_or_is_of_another_shape_is_not_used(self) -> None:
        fresh = self.fresh("asked")
        content = names.blob(ISSUE.encode())
        (self.root / names.KEPT).parent.mkdir(parents=True)
        whole = names.record_of({content: names.facts_of(b"def elsewhere():\n    pass\n")})
        head, _, body = whole.partition("\n")
        other = json.dumps({**json.loads(head), "shape": names.SHAPE - 1})
        for text in (f"{head}\n{body.replace('elsewhere', 'somewhere')}", f"{other}\n{body}", f"{head}\n[[]]", "{}"):
            (self.root / names.KEPT).write_text(text, encoding="utf-8")
            self.assertEqual(names.lookup("asked", keep=False), fresh, text[:80])
        # And the same record, as it was written, is used: that is what the lines above are held against.
        (self.root / names.KEPT).write_text(whole, encoding="utf-8")
        self.assertNotEqual(names.lookup("asked", keep=False), fresh)

    def test_a_record_reached_through_a_link_is_neither_read_nor_written(self) -> None:
        fresh = self.fresh("asked")
        wrong = {names.blob(ISSUE.encode()): names.facts_of(b"def elsewhere():\n    pass\n")}
        (self.root / names.KEPT).parent.mkdir(parents=True)
        (self.root / names.KEPT).write_text(names.record_of(wrong), encoding="utf-8")
        before = (self.root / names.KEPT).read_bytes()
        self.assertNotEqual(names.lookup("asked", keep=False), fresh)
        with mock.patch.object(look, "linked", side_effect=lambda path: path == names.KEPT):
            self.assertEqual(names.lookup("asked"), fresh)
        self.assertEqual((self.root / names.KEPT).read_bytes(), before)

    def test_a_worker_is_refused_the_folder(self) -> None:
        with mock.patch.dict(os.environ, {dispatch.INSIDE: "1"}), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(names.main(["--folder"]), 2)
        self.assertFalse((self.root / names.FOLDER).exists())

    def test_a_name_whose_file_cannot_be_written_stops_no_other_and_the_index_says_so(self) -> None:
        long = "x" * 300
        self.put("tools/long.py", f"def {long}():\n    pass\n\n\ndef names():\n    {long}()\n")
        files, unread, others, mark = names.working()
        folder, count = names.write_folder(names.Tree(files, unread), "a tree", mark, others)
        index = (folder / names.INDEX).read_text(encoding="utf-8")
        self.assertIn(f"no file, since none of its name can be written: {long}", index)
        self.assertIn("names tools/long.py:5 defined in module long: def names()", (folder / "names.txt").read_text())
        self.assertTrue((folder / "asked.txt").is_file())

    def test_a_file_that_could_not_be_written_this_time_is_written_the_next(self) -> None:
        self.put("tools/broken.py", "def asked(:\n")
        files, unread, others, mark = names.working()
        tree = names.Tree(files, unread)
        write = Path.write_text

        def locked(path: Path, *args: object, **more: object) -> int:
            if path.name == "asked.txt":
                raise PermissionError(path)
            return write(path, *args, **more)

        with mock.patch.object(Path, "write_text", locked):
            folder, _ = names.write_folder(tree, "a tree", mark, others)
        index = (folder / names.INDEX).read_text(encoding="utf-8")
        self.assertIn(f"{names.FAILED}asked", index)
        self.assertIn("Python that was not read, so a name it defines is not listed: tools/broken.py", index)
        self.assertFalse((folder / "asked.txt").exists())
        names.write_folder(tree, "a tree", mark, others)
        self.assertTrue((folder / "asked.txt").is_file())
        self.assertNotIn(names.FAILED, (folder / names.INDEX).read_text(encoding="utf-8"))

    def test_the_lookup_s_name_verb_prints_the_same_rows_and_keeps_nothing(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(look.main(["name", "asked"]), 0)
        self.assertFalse((self.root / names.FOLDER).exists())
        self.assertEqual(out.getvalue(), names.lookup("asked"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(look.main(["name", "asked", "tools/callers.py"]), 0)
        self.assertEqual(out.getvalue(), names.lookup("asked", "tools/callers.py"))
        self.assertIn("not under tools/callers.py, so not shown: 1 rows", out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(look.main(["name"]), 2)
            self.assertEqual(look.main(["name", "asked", "../elsewhere"]), 2)
            self.assertEqual(look.main(["name", "asked", "tools", "more"]), 2)

    def test_the_folder_has_a_file_a_name_and_is_written_once_for_a_tree(self) -> None:
        self.put("tools/twins.py", "def Run():\n    pass\n\n\ndef run():\n    Run()\n\n\naux = 1\n")
        files, unread, others, mark = names.working()
        tree = names.Tree(files, unread)
        folder, count = names.write_folder(tree, "a tree", mark, others)
        self.assertEqual(folder, self.root / names.FOLDER / mark)
        self.assertEqual(count, len(tree.names()))
        self.assertEqual(
            (folder / "asked.txt").read_text(encoding="utf-8"), names.answer("asked", tree, "a tree", others)
        )
        both = (folder / "run.txt").read_text(encoding="utf-8")
        self.assertIn("names of a tree: `Run`", both)
        self.assertIn("names of a tree: `run`", both)
        self.assertEqual(both, (folder / "Run.txt").read_text(encoding="utf-8"))
        self.assertFalse((folder / "aux.txt").exists())
        index = (folder / names.INDEX).read_text(encoding="utf-8")
        self.assertIn("no file, since none of its name can be written: aux", index)
        self.assertTrue(index.endswith(f"{count} names\n"))
        with mock.patch.object(Path, "write_text") as written:
            self.assertEqual(names.write_folder(tree, "a tree", mark, others), (folder, count))
            written.assert_not_called()


class NamesList(Scratch):
    """The names list tools/review.py makes from the same reading."""

    def test_a_removed_name_and_one_used_under_another_name_keep_their_rows(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "first")
        start = self.git("rev-parse", "HEAD^{tree}")
        self.put("tools/issue.py", "def other() -> str:\n    return ''\n")
        self.put("tools/broken.py", "def asked(:\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "second")
        key = self.git("rev-parse", "HEAD^{tree}")
        listed, count = review.names_list(start, key)
        rows = listed.splitlines()
        self.assertIn("asked tools/callers.py:8", rows)
        self.assertIn("asked tools/callers.py:16 as ask", rows)
        self.assertIn("asked tools/idle.py:4 defined", rows)
        self.assertIn("other tools/issue.py:1 defined", rows)
        self.assertIn("Python that does not parse, so no use inside it has a row: tools/broken.py", rows)
        self.assertEqual(rows[-1], f"end of the names list: {count} rows")
        self.assertEqual(review.names_list(start, key, names.of_tree(key)), (listed, count))
        held = {f"tools/{name}.py" for name in ("broken", "callers", "idle", "issue")}
        self.assertEqual(set(names.of_tree(key)), held)

    def test_a_tree_is_read_for_the_paths_asked_however_they_are_given(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "first")
        tree = self.git("rev-parse", "HEAD^{tree}")
        asked = (path for path in ("tools/issue.py", "tools/idle.py"))
        self.assertEqual(set(names.of_tree(tree, asked, keep=False)), {"tools/issue.py", "tools/idle.py"})


class AllowRule(unittest.TestCase):
    """The one command Antigravity's worker may run: tools/dispatch.py's LOOKUP."""

    def test_it_takes_the_four_verbs_with_plain_words_and_nothing_else(self) -> None:
        line = f"python {dispatch.LOOK} "
        allowed_lines = ("list", "list tools", "find WORD", "find WORD tools/check", "name asked", "name Run.end tools")
        for allowed in (*allowed_lines, "about preview", "about Fault:"):
            self.assertIsNotNone(re.fullmatch(dispatch.LOOKUP, line + allowed), allowed)
        refused = (
            "name",
            "name asked tools more",
            "name asked; echo x",
            "name asked | more",
            "name asked > out.txt",
            'name "asked"',
            "name $(whoami)",
            "name asked && echo x",
            "names asked",
            "write asked",
            "about",
            "about preview tools",
            "about preview; echo x",
        )
        for declined in refused:
            self.assertIsNone(re.fullmatch(dispatch.LOOKUP, line + declined), declined)
        other = f"python {dispatch.LOOK.replace('look.py', 'names.py')} asked"
        self.assertIsNone(re.fullmatch(dispatch.LOOKUP, other))
        self.assertIsNone(re.fullmatch(dispatch.LOOKUP, "python tools/look.py name asked"))


if __name__ == "__main__":
    unittest.main()
