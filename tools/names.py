"""names: where a Python name of this repository is defined, and each place that may call it.

Usage, from the repo root:
    python tools/names.py NAME [FOLDER]    the rows for NAME: each definition with its signature, then each
                                           place a Python file uses the name. With FOLDER, the uses under it
    python tools/names.py --folder         write the rows of every name a Python file defines, a file a name,
                                           under local/names/, and print that folder. Never inside a worker

NAME is a name as it is written where it is defined: a function, a class, a method, or a value a module or a
class binds. `OWNER.NAME` keeps to one owner's definitions: those of the class OWNER; those the module OWNER
holds at its top, outside any class; or the one inside the function OWNER. It leaves out each use that was
traced to another definition. `python tools/look.py name NAME [FOLDER]` prints the same rows, for a worker:
tools/look.py has what it may be given.

What is read is the working tree as it stands, the files tools/look.py lists: tracked or not, with what
.gitignore names left out, and never a file reached through a link. Only a `.py` file is read for names.

The first line names the tree. Then the rows, in one order whatever the run: the definitions, then the
uses, each by path and line.
    NAME path:line defined in WHERE: SIGNATURE
    NAME path:line KIND in FUNCTION: TEXT -> path:line      traced to that definition: through the file's
                                                            imports, its own definitions, or a method's
                                                            first argument
    NAME path:line KIND in FUNCTION: TEXT, by name alone    not traced, or not to one definition for sure:
                                                            it may be any definition of the name, or none
                                                            of this repository's
KIND is `call`, `use` (read and not called, as a value passed on), `set`, `del`, `keyword` (an argument
given by this name, a row only when a class has a field of the name) or `import`. A use under another name
that an import gives it, `from issue import asked as ask`, is a row too, and says so: in that file, and in
any file that has the name from that one, through however many modules.

What is not a row is counted under the rows, so that a gap is never read as no caller: a use traced to
another definition of the name, when OWNER is given; a use traced to a module this repository does not
hold, `json.loads` for a lookup of `loads`, by module; and a plain name that nothing of its module binds as
a definition, which is a function's own variable or argument, or a builtin. Then what the rows cannot
show: how many definitions share the name; each Python file that does not parse; each that could not be
read; and how many files are not Python, by their endings, since a use in a Rust or a Slang file, in a hook
or in a doc has no row. The last line is always the count. At most LIMIT rows are printed, and a row is cut
at WIDTH characters. A use that names nothing, `getattr(module, "main")` or a command line in a string, has
no row anywhere: `python tools/look.py find NAME` finds the text.

A row is an aid and the file is the source: open the line before relying on a row. How a use is traced:
    a plain name     as Python looks one up: the functions around it, the nearest first, then its module.
                     A name a function assigns anywhere, or takes as an argument, is that function's own;
                     an import inside a function binds its name for that function alone
    `a.b.name`       through what `a` is: a module the file imports, a class of the file, or the first
                     argument of a method, which is the method's class. An attribute of anything else, a
                     value or a call's result, is `by name alone`
    a module         a file whose path ends as the module's name does; one named from where the file is,
                     `from .helpers import x`, is the file at that place and no other. A module that has
                     the name from another module is followed there
    not for sure     when a name may be one of several things, an import in one branch and a definition
                     in another, every place it may be is given; when one of them could not be followed,
                     a module that did not parse or could not be read, the use is `by name alone`
It knows nothing of inheritance, of what a value's type is, or of a name a loop or a `with` binds at a
module's top.

The folder is for a worker with no shell: it opens `NAME.txt` there by its path, and finds what the lookup
prints for NAME. It is named by a hash of the tree it was made from, so one made for a tree is found again
and not written twice; its INDEX lists the names, and says which have no file and which Python files were
not read. tools/review.py writes one for the tree a reviewer reads, with write_folder(), and makes its
names list from the same reading: touched(), uses_of() and renamed().

What is kept, none of it committed: `local/names/facts.json`, what each Python file defines and uses, by
the hash of the file's content. A file that has not changed is not parsed again, and one that has, or is
new, is: so the rows are those of a fresh build whatever was kept, and two worktrees, each with its own
`local/`, never share a record. The record opens with a line that gives its shape and a hash of the rest,
and one whose line does not fit is not used: one an older shape of this script kept, one cut short, one
changed by hand. Nothing is kept by a run inside a worker, nor by tools/look.py, which only reads; a
record that cannot be written, as in a sandbox that refuses a write, changes no row; and a record reached
through a link is neither read nor written.

Exit codes: 0 it looked, whatever it found; 2 usage, a FOLDER outside the repository, or `--folder` inside
a worker.
"""

from __future__ import annotations

import ast
import hashlib
import itertools
import json
import os
import posixpath
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent / "check")]

import dispatch  # noqa: E402
import launch  # noqa: E402
import look  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# The files read for names.
NAMED = ".py"
FOLDER = "local/names"
KEPT = f"{FOLDER}/facts.json"
# The file of a folder that lists its names: no Python name is spelt so.
INDEX = "all-names.txt"
# How INDEX opens the line for the files that could not be written when the folder was made: a folder
# whose INDEX has that line is written again.
FAILED = "not written this time: "
# The longest name a file may have, in bytes, on the file systems a checkout sits on.
LONGEST = 255
# Raised when facts_of() gives another shape, so that a record an older one kept is not read.
SHAPE = 2
LIMIT = 200
WIDTH = 200
# The kinds of definition.
DEF, CLASS, VALUE = "def", "class", "value"
# A lambda or a comprehension, in the name of the function a use is in: neither has a name, so each has a
# number of its own there, which no row shows.
UNNAMED = re.compile(r"\.?<\d+>")
# How a use is traced: to a definition here; to one of several things, not every one of which could be
# followed; to a module this tree does not hold; not at all; or to nothing outside its own function.
TO, MAYBE, OUTSIDE, ALONE, LOCAL = "to", "maybe", "outside", "alone", "local"
# A name Windows keeps for a device, which no file can have there.
DEVICES = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(1, 10)), *(f"lpt{n}" for n in range(1, 10))}
# How a use was traced, what to (the places, or the module outside), and each name the thing it was traced
# to has where it is defined: `asked` for a use of `ask` that `from issue import asked as ask` gives.
Traced = tuple[str, object, frozenset[str]]


# --- one file


def facts_of(data: bytes) -> dict | None:
    """What one Python file defines and uses, in a shape JSON keeps; None if it does not parse.

    `defs` has a row for each definition: the name, its kind, its line, the first and last line of its
    statement, the class it is in, whether a module or a class holds it (and no function), its signature,
    and the function or class around it. `uses` has, by name, a row for each place the name stands: the
    line, the kind, the function or class it is in, for an attribute what it is an attribute of (the names
    of `a.b` in `a.b.name`, and nothing when it is no such run of names), and the class around it.
    `imports` has a row for each name an import binds, with the function or class the import is in.
    `bound` has, for each function, the names that are its own: its arguments and what it assigns.
    `first` has each function's first argument. `global` has the names a function binds for its module.
    """
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError):  # ValueError: a NUL byte
        return None
    defs: list[list] = []
    uses: dict[str, list[list]] = {}
    imports: list[list] = []
    called: set[int] = set()
    bound: dict[str, set[str]] = {}
    first: dict[str, str] = {}
    loose: dict[str, set[str]] = {}
    unnamed = itertools.count(1)

    def names_in(target: ast.expr) -> list[str]:
        if isinstance(target, ast.Name):
            return [target.id]
        if isinstance(target, ast.Starred):
            return names_in(target.value)
        parts = target.elts if isinstance(target, ast.Tuple | ast.List) else []
        return [name for part in parts for name in names_in(part)]

    def first_line(node: ast.AST) -> str:
        return (ast.unparse(node).splitlines() or [""])[0]

    def typed(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> str:
        """The type parameters a `def` or a `class` line declares, as it writes them."""
        return f"[{', '.join(ast.unparse(given) for given in node.type_params)}]" if node.type_params else ""

    def run_of(node: ast.expr) -> str:
        """What an attribute is an attribute of, when that is a run of names, `a.b`; else nothing."""
        parts: list[str] = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else ""

    def define(names: Iterable[str], kind: str, node: ast.stmt, scope: str, cls: str, top: bool, said: str) -> None:
        start = min([node.lineno, *(line.lineno for line in getattr(node, "decorator_list", []))])
        for name in names:
            defs.append([name, kind, node.lineno, start, node.end_lineno or start, cls, top, said[:WIDTH], scope])

    def own(scope: str, names: Iterable[str | None]) -> None:
        """Note the names a function binds for itself. A module's and a class's are its definitions."""
        if scope in bound:
            bound[scope].update(name for name in names if name)

    def each(nodes: Iterable[ast.AST | None], scope: str, cls: str, top: bool) -> None:
        for node in nodes:
            if node is not None:
                visit(node, scope, cls, top)

    def visit(node: ast.AST, scope: str, cls: str, top: bool) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            word = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
            said = f"{word} {node.name}{typed(node)}({ast.unparse(node.args)}){returns}"
            define([node.name], DEF, node, scope, cls, top, said)
            own(scope, [node.name])
            inner = f"{scope}.{node.name}".lstrip(".")
            given = node.args
            every = [*given.posonlyargs, *given.args, given.vararg, *given.kwonlyargs, given.kwarg]
            bound.setdefault(inner, set()).update(arg.arg for arg in every if arg)
            if given.posonlyargs or given.args:
                first[inner] = [*given.posonlyargs, *given.args][0].arg
            # What a `def` line holds is worked out where the function is defined, and its body inside it.
            each([*node.decorator_list, node.args, node.returns, *node.type_params], scope, cls, top)
            each(node.body, inner, cls, False)
            return
        if isinstance(node, ast.ClassDef):
            bases = [ast.unparse(base) for base in node.bases] + [ast.unparse(word) for word in node.keywords]
            said = f"class {node.name}{typed(node)}" + (f"({', '.join(bases)})" if bases else "")
            define([node.name], CLASS, node, scope, cls, top, said)
            own(scope, [node.name])
            inner = f"{scope}.{node.name}".lstrip(".")
            each([*node.decorator_list, *node.bases, *node.keywords, *node.type_params], scope, cls, top)
            each(node.body, inner, inner, top)
            return
        if isinstance(node, ast.Lambda | ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
            # Each has names of its own, so each is a function of its own here, under a number.
            inner = f"{scope}.<{next(unnamed)}>".lstrip(".")
            bound.setdefault(inner, set())
            if isinstance(node, ast.Lambda):
                given = node.args
                every = [*given.posonlyargs, *given.args, given.vararg, *given.kwonlyargs, given.kwarg]
                own(inner, [arg.arg for arg in every if arg])
                each([node.args], scope, cls, top)
                each([node.body], inner, cls, False)
                return
            # What the first `for` runs over is worked out where the comprehension stands, before any of
            # its own names is bound.
            opening = node.generators[0]
            each([opening.iter], scope, cls, top)
            result = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
            each([opening.target, *opening.ifs, *node.generators[1:], *result], inner, cls, False)
            return
        if top and isinstance(node, ast.Assign):
            names = [name for target in node.targets for name in names_in(target)]
            define(names, VALUE, node, scope, cls, top, first_line(node))
        elif top and isinstance(node, ast.AnnAssign | ast.AugAssign):
            define(names_in(node.target), VALUE, node, scope, cls, top, first_line(node))
        elif top and isinstance(node, ast.TypeAlias):
            define(names_in(node.name), VALUE, node, scope, cls, top, first_line(node))
        elif isinstance(node, ast.Call):
            called.add(id(node.func))
        elif isinstance(node, ast.Name | ast.Attribute):
            kind = {ast.Load: "use", ast.Store: "set", ast.Del: "del"}[type(node.ctx)]
            kind = "call" if id(node) in called else kind
            if isinstance(node, ast.Name):
                uses.setdefault(node.id, []).append([node.lineno, kind, scope, None, cls])
                if kind in ("set", "del"):
                    own(scope, [node.id])
            else:
                uses.setdefault(node.attr, []).append([node.lineno, kind, scope, run_of(node.value), cls])
        elif isinstance(node, ast.keyword):
            if node.arg is not None:
                uses.setdefault(node.arg, []).append([node.lineno, "keyword", scope, None, cls])
        elif isinstance(node, ast.Import | ast.ImportFrom):
            source = [1, node.module or "", node.level] if isinstance(node, ast.ImportFrom) else [0, "", 0]
            imports.extend([alias.lineno, *source, alias.name, alias.asname, scope] for alias in node.names)
        elif isinstance(node, ast.Global):
            loose.setdefault(scope, set()).update(node.names)
        elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
            own(scope, [node.name])
        elif isinstance(node, ast.MatchMapping):
            own(scope, [node.rest])
        each(ast.iter_child_nodes(node), scope, cls, top)

    visit(tree, "", "", True)
    return {
        "defs": defs,
        "uses": uses,
        "imports": imports,
        "bound": {scope: sorted(names - loose.get(scope, set())) for scope, names in sorted(bound.items())},
        "first": first,
        "global": sorted(set().union(*loose.values())),
    }


def touched(facts: dict, spans: list[range]) -> set[str]:
    """The names whose definition holds a line of `spans`: those a module or a class defines, in a block or not.

    A function, a class, a type alias, and each name an assignment binds, whether one alone, several unpacked,
    or a class's field. A function inside a function has no name here: its outer function has.
    """
    spans = [span for span in spans if span]
    return {
        name
        for name, _, _, start, last, _, top, *_ in facts["defs"]
        if top and any(start < span.stop and span.start <= last for span in spans)
    }


def renamed(facts: dict) -> list[tuple[str, str]]:
    """Each other name an import of this file gives a name: the name as its module has it, then the other."""
    return [(name, other) for _, is_from, _, _, name, other, _ in facts["imports"] if is_from and other]


def bindings(facts: dict) -> list[tuple[str, tuple]]:
    """What binds a name at a file's top, outside any function or class, in the order it stands: each import and
    each definition, as the name bound and what binds it, `("import", module, level, name)` with the name None for
    a module itself, or `("def", kind)`. A `from module import *` binds `*`. Lines are left out, so moving a file's
    lines alone changes nothing here; which of two bindings of a name wins does."""
    events: list[tuple[int, str, tuple]] = []
    for line, is_from, module, level, name, other, scope in facts["imports"]:
        if scope:
            continue
        if is_from:
            events.append((line, other or name, ("import", module, level, name)))
        else:
            module = name if other else name.split(".", 1)[0]
            events.append((line, other or module, ("import", module, 0, None)))
    for name, kind, line, _, _, cls, top, _, scope in facts["defs"]:
        if top and not cls and not scope:
            events.append((line, name, ("def", kind)))
    return [(name, how) for _, name, how in sorted(events, key=lambda event: event[0])]


def uses_of(facts: dict) -> Iterable[tuple[str, int, str]]:
    """Each place this file has a name: the name, the line, and `defined`, `ref`, `keyword` or `import`.

    `defined` is a function's or a class's own line, wherever it stands. `ref` is a name or an attribute,
    read or set, and the one kind a use under another name can be.
    """
    for name, kind, line, *_ in facts["defs"]:
        if kind != VALUE:
            yield name, line, "defined"
    for name, rows in facts["uses"].items():
        for line, kind, *_ in rows:
            yield name, line, "keyword" if kind == "keyword" else "ref"
    for line, _, _, _, name, other, _ in facts["imports"]:
        yield name.rsplit(".", 1)[-1], line, "import"
        if other:
            yield other, line, "import"


# --- the files of a tree


def blob(data: bytes) -> str:
    """The hash git gives a file's content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def record_of(files: dict[str, dict | None]) -> str:
    """The text of a kept record: a line with the shape and a hash of the rest, then each content's facts."""
    body = json.dumps(files, separators=(",", ":"))
    head = {"shape": SHAPE, "sum": hashlib.sha1(body.encode(), usedforsecurity=False).hexdigest()}
    return f"{json.dumps(head)}\n{body}"


def kept_record() -> dict[str, dict | None]:
    """What the kept record has, by the hash of a file's content: nothing when it is not this shape's, whole."""
    try:
        head, _, body = (ROOT / KEPT).read_text(encoding="utf-8").partition("\n")
        files = json.loads(body)
    except (OSError, ValueError):
        return {}  # no record, or one that is not JSON
    return files if isinstance(files, dict) and record_of(files).partition("\n")[0] == head else {}


def table(
    ids: dict[str, str], read: Callable[[list[str]], dict[str, bytes]], keep: bool = True
) -> dict[str, dict | None]:
    """What each Python file of `ids` defines and uses: its path to its facts, or to None if it does not parse.

    `ids` gives each path the hash of its content, and `read` the content of the paths it is asked for,
    which are those whose facts are not kept. With `keep`, and outside a worker, the record then holds
    these files' facts and no other's. A record reached through a link is left alone: what a link points
    at may lie outside the repository.
    """
    linked = look.linked(KEPT)
    kept = {} if linked else kept_record()
    new = [path for path, content in ids.items() if content not in kept]
    data = read(new) if new else {}
    # Through JSON, as a kept record is read: a fresh reading and a kept one are then the same value.
    fresh = {path: json.loads(json.dumps(facts_of(data[path]))) for path in new}
    found = {path: fresh[path] if path in fresh else kept[content] for path, content in ids.items()}
    stale = bool(new) or set(kept) != set(ids.values())
    if keep and stale and not linked and not os.environ.get(dispatch.INSIDE):
        try:
            path = ROOT / KEPT
            path.parent.mkdir(parents=True, exist_ok=True)
            # A file of this process's own, put in place whole: a reader never finds half a record.
            scratch = path.with_name(f"{path.name}.{os.getpid()}.new")
            scratch.write_text(record_of({ids[path]: facts for path, facts in found.items()}), encoding="utf-8")
            scratch.replace(path)
        except OSError:
            pass  # a record saves a parse and answers nothing: the rows are the same without it
    return found


def working(keep: bool = True) -> tuple[dict[str, dict | None], list[str], list[str], str]:
    """The working tree: each Python file's facts, the Python files not read, the other files, and its hash.

    The hash is of every path, and of each Python file's content: two trees with one hash give the same rows.
    """
    paths = [path for path in look.files("") if not path.startswith(FOLDER + "/")]
    held: dict[str, bytes] = {}
    unread: list[str] = []
    for path in (path for path in paths if path.endswith(NAMED)):
        try:
            if look.linked(path):
                raise OSError
            held[path] = (ROOT / path).read_bytes()
        except OSError:
            unread.append(path)
    ids = {path: blob(data) for path, data in held.items()}
    lines = [f"{path} {ids.get(path, '')}" for path in paths]
    mark = hashlib.sha1("\n".join(lines).encode(), usedforsecurity=False).hexdigest()[:12]
    files = table(ids, lambda wanted: {path: held[path] for path in wanted}, keep)
    return files, unread, [path for path in paths if not path.endswith(NAMED)], mark


def of_tree(tree: str, paths: Iterable[str] | None = None, keep: bool = True) -> dict[str, dict | None]:
    """A tree git holds: each Python file's facts, or None for one that does not parse. `paths` keeps to those.

    A link has no facts: what git holds for one is where it points.
    """
    wanted = None if paths is None else set(paths)
    done = launch.run(["git", "ls-tree", "-r", "-z", tree], cwd=ROOT, capture_output=True, check=True)
    ids: dict[str, str] = {}
    links: list[str] = []
    for row in done.stdout.decode("utf-8", errors="surrogateescape").split("\0"):
        if not row:
            continue
        (mode, kind, content), path = row.split("\t", 1)[0].split(" "), row.split("\t", 1)[1]
        if kind == "blob" and path.endswith(NAMED) and (wanted is None or path in wanted):
            if mode == "120000":
                links.append(path)
            else:
                ids[path] = content

    def read(asked: list[str]) -> dict[str, bytes]:
        given = "".join(f"{ids[path]}\n" for path in asked).encode()
        out = launch.run(
            ["git", "cat-file", "--batch"], cwd=ROOT, input=given, capture_output=True, check=True
        ).stdout
        found: dict[str, bytes] = {}
        at = 0
        for path in asked:
            # `hash blob size`, the content, and a line's end.
            end = out.index(b"\n", at)
            size = int(out[at:end].split()[2])
            found[path] = out[end + 1 : end + 1 + size]
            at = end + size + 2
        return found

    return table(ids, read, keep) | dict.fromkeys(links)


# --- the rows for a name


def module_of(path: str) -> list[str]:
    """The parts of the module a path is, as an import would name it from some folder above."""
    parts = path.removesuffix(NAMED).split("/")
    return parts[:-1] if parts[-1] == "__init__" and len(parts) > 1 else parts


def merged(ways: list[Traced], name: str) -> Traced:
    """One answer from the several things a use of `name` may be.

    TO every place any way gave; MAYBE those places when a way could not be followed, since the use may
    be what that way leads to; OUTSIDE when every way leaves the tree; else ALONE. With no way at all it
    is ALONE, and the one name it has is `name`.
    """
    places = sorted({place for how, what, _ in ways if how in (TO, MAYBE) for place in what})
    ends = frozenset().union(*(ends for _, _, ends in ways)) or frozenset({name})
    if places:
        return (MAYBE if any(how in (MAYBE, ALONE) for how, _, _ in ways) else TO), places, ends
    if ways and all(how == OUTSIDE for how, _, _ in ways):
        return OUTSIDE, ways[0][1], ends
    return ALONE, None, ends


class Tree:
    """The Python files of one tree, and how a use in one is traced to a definition in another.

    `files` gives each Python file its facts, or None when it does not parse; `unread` is the Python files
    that could not be read.
    """

    def __init__(self, files: dict[str, dict | None], unread: Iterable[str] = ()) -> None:
        self.files = {path: facts for path, facts in sorted(files.items()) if facts is not None}
        self.unparsed = sorted(path for path, facts in files.items() if facts is None)
        self.unread = sorted(unread)
        # What a file's imports bind, by the name bound: each module, level and name it may stand for,
        # the name None when it is the module itself, and the function or class the import is in.
        self.binds: dict[str, dict[str, list[tuple[str, int, str | None, str]]]] = {}
        # The files where a plain name may be bound out of sight: by `from module import *`.
        self.starred: set[str] = set()
        for path, facts in self.files.items():
            binds = self.binds.setdefault(path, {})
            for _, is_from, module, level, name, other, scope in facts["imports"]:
                if is_from and name == "*":
                    self.starred.add(path)
                elif is_from:
                    binds.setdefault(other or name, []).append((module, level, name, scope))
                elif other:
                    binds.setdefault(other, []).append((name, 0, None, scope))
                else:
                    binds.setdefault(name.split(".", 1)[0], []).append((name.split(".", 1)[0], 0, None, scope))

    def names(self) -> list[str]:
        """Every name a file of the tree defines."""
        return sorted({row[0] for facts in self.files.values() for row in facts["defs"]})

    def holding(self, module: str, path: str = "", level: int = 0) -> list[str]:
        """The files that may be the module an import in `path` names.

        One named from where the file is, `from .helpers import x`, is the file at that place and no
        other. Any other is each file whose path ends as the module's name does.
        """
        parts = module.split(".") if module else []
        if level:
            here = path.split("/")[:-1]
            place = [*here[: max(len(here) - level + 1, 0)], *parts]
            exact = ("/".join(place) + NAMED, "/".join([*place, "__init__"]) + NAMED)
            return [file for file in exact if file in self.files]
        return [file for file in self.files if parts and module_of(file)[-len(parts) :] == parts]

    def dark(self, module: str) -> bool:
        """Whether a file that was not read, or did not parse, may be the module an import names, or in it."""
        parts = module.split(".")
        return any(
            module_of(file)[at : at + len(parts)] == parts
            for file in (*self.unparsed, *self.unread)
            for at in range(len(module_of(file)))
        )

    def defined(self, paths: Iterable[str], name: str, cls: str = "") -> list[tuple[str, int]]:
        """Where the files of `paths` define `name` in the class `cls`, or with none at their top."""
        return [
            (path, row[2])
            for path in paths
            for row in self.files[path]["defs"]
            if row[0] == name and row[6] and row[5] == cls
        ]

    def through(
        self, path: str, module: str, level: int, name: str, cls: str = "", seen: frozenset = frozenset()
    ) -> Traced:
        """How `name` of a module that `path` imports is traced. `cls` is the class of the module it is in.

        Each place the module's files define it, and each place it leads to when the module has it from
        another by an import of its own: both, when a module has both. `seen` is the modules already
        followed for this use, each with the name asked of it.
        """
        files = self.holding(module, path, level)
        if not files:
            # A module named from where the file is, is of this tree whatever was read of it; and so
            # may one be that a file not read could be.
            lost = bool(level) or not module or self.dark(module)
            return (ALONE if lost else OUTSIDE), (None if lost else module), frozenset({name})
        places = self.defined(files, name, cls)
        ways: list[Traced] = [(TO, places, frozenset({name}))] if places else []
        for file in files if not cls else []:
            if (file, name) in seen:
                continue
            for far, up, real, scope in self.binds[file].get(name, []):
                # An import the module itself makes, and no function of it: what the module then has.
                if real is not None and scope not in self.files[file]["bound"]:
                    ways.append(self.through(file, far, up, real, seen=seen | {(file, name)}))
        return merged(ways, name)

    def reach(self, path: str, far: str, up: int, run: list[str], name: str) -> Traced:
        """How `name` is traced through a module `far` and the names `run` after it, `far.a.b.name`.

        The run names modules under `far`, then perhaps a class: the longest module that is held is the
        one, and what is left of the run is the class.
        """
        tried = [".".join([*([far] if far else []), *run[:count]]) for count in range(len(run), -1, -1)]
        for count, module in zip(range(len(run), -1, -1), tried, strict=True):
            if (module or up) and self.holding(module, path, up):
                return self.through(path, module, up, name, ".".join(run[count:]))
        lost = bool(up) or any(module and self.dark(module) for module in tried)
        return (ALONE if lost else OUTSIDE), (None if lost else far or run[0]), frozenset({name})

    def imported(self, path: str, binds: list[tuple], name: str, rest: str | None) -> Traced:
        """How a use is traced through the imports `binds`, each of which may be what it stands on.

        `rest` is None for a plain name that an import binds, and then `name` is asked of what each
        import names. For an attribute it is the names between the imported one and `name`, `b` in
        `a.b.name`, or nothing.
        """
        ways: list[Traced] = []
        for far, up, real, _ in binds:
            if rest is not None:
                run = [*([real] if real is not None else []), *(rest.split(".") if rest else [])]
                ways.append(self.reach(path, far, up, run, name))
            elif real is not None:
                ways.append(self.through(path, far, up, real))
        return merged(ways, name)

    def traced(self, path: str, line: int, name: str, base: str | None, scope: str, cls: str) -> Traced:
        """How the use of `name` on `line` of `path` is traced: the module's docstring has the rules.

        `base` is what an attribute is an attribute of: None for a plain name, and nothing when it is no
        run of names. `scope` is the function or class the use is in, and `cls` the class. LOCAL is a
        plain name that nothing of the module binds as a definition: a function's own variable or
        argument, or a builtin, and so no use of a definition elsewhere.
        """
        facts, binds = self.files[path], self.binds[path]
        me = frozenset({name})
        head, _, rest = (base or "").partition(".")
        # The name that has to be found: the plain one, or what the attribute stands on.
        stood = name if base is None else head
        own = False
        # As Python looks a plain name up: the functions around it, the nearest first, then its module.
        parts = scope.split(".") if scope else []
        for around in (".".join(parts[:count]) for count in range(len(parts), 0, -1)):
            if base is None:
                near = [(path, row[2]) for row in facts["defs"] if row[0] == name and not row[6] and row[8] == around]
                if near:
                    return TO, near, me
            here = [bind for bind in binds.get(stood, []) if bind[3] == around]
            if here:
                return self.imported(path, here, name, None if base is None else rest)
            if stood in facts["bound"].get(around, ()):
                if base is None:
                    return LOCAL, None, me
                # A function's own name is a value nothing here follows: but for the first argument of
                # a function a class holds, which is that class.
                own = not rest and bool(cls) and around.rpartition(".")[0] == cls and facts["first"].get(around) == head
                if not own:
                    return ALONE, None, me
                break
        if own:
            places = self.defined([path], name, cls)
            return (TO, places, me) if places else (ALONE, None, me)
        if base == "":
            return ALONE, None, me
        # What the module has: an import that no function of it makes, and what it defines.
        outer = [bind for bind in binds.get(stood, []) if bind[3] not in facts["bound"]]
        if base is not None:
            if outer:
                return self.imported(path, outer, name, rest)
            places = self.defined([path], name, base)
            return (TO, places, me) if places else (ALONE, None, me)
        if cls and scope == cls:
            # In a class's own body, the names the class has bound by then come first.
            rows = (row for row in facts["defs"] if row[0] == name and row[6] and row[5] == cls and row[4] < line)
            near = [(path, row[2]) for row in rows]
            if near:
                return TO, near, me
        places = self.defined([path], name)
        ways: list[Traced] = [(TO, places, me)] if places else []
        if outer:
            ways.append(self.imported(path, outer, name, None))
        if ways:
            return merged(ways, name)
        return (ALONE if name in facts["global"] or path in self.starred else LOCAL), None, me

    def rows(self, asked: str) -> tuple[list[tuple[int, str, int, str]], dict]:
        """The rows for `asked`, a name or `OWNER.NAME`, in their order; and the counts the last lines give.

        A row is 0 for a definition or 1 for a use, the path, the line, and what stands there.
        """
        owner, _, name = asked.rpartition(".")
        every: set[tuple[str, int]] = set()
        places: set[tuple[str, int]] = set()
        rows: set[tuple[int, str, int, str]] = set()
        fields = False
        for path, facts in self.files.items():
            for held, kind, line, _, _, cls, top, said, scope in facts["defs"]:
                if held != name:
                    continue
                every.add((path, line))
                module = module_of(path)[-1]
                # An owner is a class; a module, for what it holds at its top outside any class; or
                # the function a definition is inside.
                if top:
                    mine = owner in (("", cls, cls.rsplit(".", 1)[-1]) if cls else ("", module))
                else:
                    mine = owner in ("", scope.rsplit(".", 1)[-1])
                if not mine:
                    continue
                where = f"class {cls} of module {module}" if cls else f"module {module}"
                places.add((path, line))
                fields = fields or (bool(cls) and kind == VALUE)
                rows.add((0, path, line, f"defined in {where if top else f'a function of {where}'}: {said}"))
        counts = {"defined": len(places), "outside": Counter(), "other": 0, "alone": 0, "traced": 0, "local": 0}

        def add(path: str, line: int, kind: str, scope: str, text: str, found: Traced) -> None:
            how, what, _ = found
            reached = set(what) if how in (TO, MAYBE) else set()
            mine = sorted(reached & places)
            if how == OUTSIDE:
                counts["outside"][what] += 1
            elif how == LOCAL:
                counts["local"] += 1
            elif how == TO and not mine:
                # For sure a use of something else: another definition of the name, when it is one.
                counts["other"] += bool(reached & every)
            else:
                shown = UNNAMED.sub("", scope)
                mark = " -> " + ", ".join(f"{at}:{number}" for at, number in mine) if mine else ", by name alone"
                before = len(rows)
                rows.add((1, path, line, f"{kind}{f' in {shown}' if shown else ''}: {text}{mark}"))
                counts["traced" if mine else "alone"] += len(rows) - before

        # Every name this one may go by: one an import gives it, and one an import gives that, and so on.
        words = {name}
        while True:
            more = {
                local
                for binds in self.binds.values()
                for local, ways in binds.items()
                if local not in words and any(real in words for _, _, real, _ in ways)
            }
            if not more:
                break
            words |= more
        for path, facts in self.files.items():
            for word in sorted(words):
                for line, kind, scope, base, cls in facts["uses"].get(word, []):
                    if kind == "keyword":
                        if word == name:
                            # An argument given by this name is a use of a class's field, and of no function.
                            add(path, line, kind, scope, f"{name}=", (ALONE if fields else LOCAL, None, frozenset()))
                        continue
                    if kind == "set" and base is None and scope in ("", cls):
                        continue  # a module or a class binds the name here: a definition, and no use of one
                    found = self.traced(path, line, word, base, scope, cls)
                    if name not in found[2]:
                        continue  # under this word, something that is not this name
                    text = word if base is None else f"{base or '(...)'}.{word}"
                    add(path, line, kind, scope, text + (f", as `{word}`" if word != name else ""), found)
            for line, is_from, module, level, real, other, _ in facts["imports"]:
                if is_from and real in words:
                    found = self.through(path, module, level, real)
                    if name not in found[2]:
                        continue
                elif name in (real.rsplit(".", 1)[-1], other):
                    found = (ALONE, None, frozenset())  # `import NAME`, or something else `as NAME`
                else:
                    continue
                text = f"from {'.' * level}{module} import {real}" if is_from else f"import {real}"
                add(path, line, "import", "", text + (f" as {other}" if other else ""), found)
        return sorted(rows), counts


def answer(asked: str, tree: Tree, label: str, others: list[str], folder: str = "") -> str:
    """What a lookup of `asked` prints: the tree, the rows, what they cannot show, and the count.

    `others` is the files that are not Python. `folder` keeps the uses to those under it.
    """
    rows, counts = tree.rows(asked)
    name = asked.rpartition(".")[2]
    shown = [
        f"{name} {path}:{line} {text}"[:WIDTH]
        for use, path, line, text in rows
        if not use or not folder or path == folder or path.startswith(folder + "/")
    ]
    lines = [f"names of {label}: `{asked}`, each row `name path:line` and what stands there", *shown[:LIMIT]]
    if len(shown) > LIMIT:
        lines.append(f"the first {LIMIT} of {len(shown)} rows are shown: name a folder, or `OWNER.{name}`, for fewer")
    if len(shown) < len(rows):
        lines.append(f"not under {folder}, so not shown: {len(rows) - len(shown)} rows")
    if counts["defined"] > 1:
        lines.append(
            f"{counts['defined']} definitions share the name: a row `by name alone` may be any one's, "
            f"and `OWNER.{name}` keeps to one"
        )
    if counts["defined"] == 0:
        lines.append(f"no Python file here defines `{asked}`: a row is a use of something this tree does not define")
    if counts["other"]:
        lines.append(f"traced to another definition of the name, so not a row: {counts['other']} uses")
    if counts["outside"]:
        by = ", ".join(f"{module} {count}" for module, count in sorted(counts["outside"].items()))
        lines.append(f"traced to a module this tree does not hold, so not a row: {by}")
    if counts["local"]:
        lines.append(f"a function's own variable or argument, or a builtin, so not a row: {counts['local']} uses")
    if tree.unparsed:
        lines.append(f"Python that does not parse, so no use inside it has a row: {', '.join(tree.unparsed)}")
    if tree.unread:
        lines.append(f"Python that could not be read, so no use inside it has a row: {', '.join(tree.unread)}")
    endings = Counter(posixpath.splitext(path)[1] or "no ending" for path in others)
    by = ", ".join(f"{ending} {count}" for ending, count in sorted(endings.items()))
    lines.append(f"not Python, so a use in one has no row: {len(others)} files{f' ({by})' if by else ''}")
    gap = ", and a file above was not read: that is not no caller" if tree.unparsed or tree.unread else ""
    lines.append(
        f"{len(rows)} rows for {asked}: {counts['defined']} defined, {counts['traced']} traced to "
        f"{'it' if counts['defined'] == 1 else 'one'}, {counts['alone']} by name alone{gap}"
    )
    return "\n".join(lines) + "\n"


def lookup(asked: str, folder: str = "", keep: bool = True) -> str:
    """What a lookup of `asked` in the working tree prints. `folder` is a path from the repo root, or nothing."""
    files, unread, others, mark = working(keep)
    label = f"the working tree, {len(files) + len(unread)} Python files, hash {mark}"
    return answer(asked, Tree(files, unread), label, others, folder)


def write_folder(tree: Tree, label: str, mark: str, others: list[str]) -> tuple[Path, int]:
    """Write the rows of every name the tree defines, a file a name, and return the folder and how many names.

    The folder is named by `mark`, which is its tree's, so one made for a tree is found again and not written
    twice. Two names that differ by case alone share their rows in each one's file, since some file systems
    hold one file for both. A name no file can have has none: one Windows keeps for a device, or one too
    long. The folder's INDEX lists the names and says which those are, and which Python files were not
    read, since a name one of those defines is not listed. A file that could not be written for another
    reason is named there too, and the folder is then written again the next time it is asked for.
    """
    folder = ROOT / FOLDER / mark
    names = tree.names()
    try:
        if FAILED not in (folder / INDEX).read_text(encoding="utf-8"):
            return folder, len(names)
    except OSError:
        pass  # no folder yet, or one whose index was never written
    folder.mkdir(parents=True, exist_ok=True)
    alike: dict[str, list[str]] = {}
    for name in names:
        alike.setdefault(name.lower(), []).append(name)
    without = [name for name in names if name.lower() in DEVICES or len(f"{name}.txt".encode()) > LONGEST]
    failed: list[str] = []
    for name in sorted(set(names) - set(without)):
        text = "".join(answer(each, tree, label, others) for each in alike[name.lower()])
        try:
            (folder / f"{name}.txt").write_text(text, encoding="utf-8")
        except OSError:
            failed.append(name)
    head = [f"names of {label}: {len(names)} names a Python file defines, each with a file `NAME.txt` beside this one"]
    if without:
        head.append(f"no file, since none of its name can be written: {', '.join(without)}")
    if failed:
        head.append(f"{FAILED}{', '.join(failed)}")
    unseen = [*tree.unparsed, *tree.unread]
    if unseen:
        head.append(f"Python that was not read, so a name it defines is not listed: {', '.join(unseen)}")
    (folder / INDEX).write_text("\n".join([*head, *names, f"{len(names)} names"]) + "\n", encoding="utf-8")
    return folder, len(names)


def main(argv: list[str]) -> int:
    if not 1 <= len(argv) <= 2 or (argv[0].startswith("-") and argv != ["--folder"]):
        print(__doc__, file=sys.stderr)
        return 2
    if argv == ["--folder"]:
        if os.environ.get(dispatch.INSIDE):
            print("names: a worker writes no folder: its lead does, and names it in the prompt", file=sys.stderr)
            return 2
        files, unread, others, mark = working()
        label = f"the working tree, {len(files) + len(unread)} Python files, hash {mark}"
        folder, count = write_folder(Tree(files, unread), label, mark, others)
        print(f"{folder.relative_to(ROOT).as_posix()}: {count} names")
        return 0
    folder = look.within(argv[1]) if len(argv) == 2 else ""
    if folder is None:
        print(f"names: {argv[1]} is not a path inside the repository", file=sys.stderr)
        return 2
    print(lookup(argv[0], folder), end="")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")  # a line can hold a character the console cannot print
    sys.exit(main(sys.argv[1:]))
