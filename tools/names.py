"""names: where a Python or a Rust name of this repository is defined, and each place that may call it.

Usage, from the repo root:
    python tools/names.py NAME [FOLDER]    the rows for NAME: each definition with its signature, then each
                                           place a Python file uses the name; then the same of the Rust files,
                                           when one defines it. With FOLDER, the uses under it
    python tools/names.py --folder         write the rows of every name a Python or a Rust file defines, a file
                                           a name, under local/names/, and print that folder. Never inside a
                                           worker

NAME is a name as it is written where it is defined: a function, a class, a method, or a value a module or a
class binds. `OWNER.NAME` keeps to one owner's definitions: those of the class OWNER; those the module OWNER
holds at its top, outside any class; or the one inside the function OWNER. It leaves out each use that was
traced to another definition. `python tools/look.py name NAME [FOLDER]` prints the same rows, for a worker:
tools/look.py has what it may be given.

What is read is the working tree as it stands, the files tools/look.py lists: tracked or not, with what
.gitignore names left out, and never a file reached through a link. A `.py` file is read for Python's names,
and a `.rs` file, with each Cargo.toml, for Rust's: "Rust" below has how.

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

Rust. A Rust file is read token by token, with no compiler: its comments dropped, a doc test with them. Its
rows follow the Python rows, under a line `rust names of ...`, when a Rust file defines NAME, in the same shape:
    NAME path:line defined in impl TYPE of module CRATE::MODULE: SIGNATURE
    NAME path:line KIND in FUNCTION: TEXT -> path:line                for sure: the one definition it reaches
    NAME path:line KIND in FUNCTION: TEXT -> possibly path:line, ...  each definition it may reach, and why not
                                                                      for sure, in brackets
    NAME path:line KIND in FUNCTION: TEXT, by name alone              not traced to any definition here
WHERE is an impl, `impl TRAIT for TYPE`, a trait or a module, with `a function of` before it for an item inside a
function, and `, under #[cfg(...)]` after it for each cfg the item is under. KIND is `call` (a method's too),
`macro`, `use` (named and not called: a type, a value) or `import` (in a `use`). A crate is a Cargo.toml with a
`[package]`; its roots are src/lib.rs, src/main.rs, src/bin/, tests/, examples/, benches/ and build.rs, and a
file's module is found by following each `mod name;` from a root. `OWNER.NAME` keeps to the definitions of the
type OWNER's impls, the trait OWNER's own, the module OWNER's, or the function OWNER's. How a use is traced:
    a path           as rustc reads one: `crate`, `self`, `super` and `Self`, then a name the functions around
                     it bind, the nearest first, then its module's items and `use`s, through `pub use` too, then
                     what a glob `use` gives it, then a crate of the workspace by its name, or by the name a
                     manifest's `package = "..."` gives it. A crate a manifest depends on, `std` among them, is
                     outside: counted, no row. A module's uses reach its `mod` line
    `Type::name`     each impl of the type that holds `name`, its trait impls among them. Through a trait,
                     `Trait::name`, for sure its own declaration and possibly each impl's. Through a name no
                     part of the tree binds, a type's argument as `T::name`, possibly every function `name` of
                     an impl or a trait
    `.name(`         on `self` in an impl, the type's own; on anything else the receiver's type is not read, so
                     possibly every function `name` of an impl or a trait that takes `self`
    `name!`          each `macro_rules! name` of the tree
    not for sure     a use in the input of a macro that is not one of PLAIN_MACROS, or in a `macro_rules!`'s
                     body; one whose definitions, or whose `use`s, are under different cfgs; one with two ways
                     to its name
A name a `let`, a `for` or an argument binds is the function's own where it is seen: from a `let`'s end to the end
of its block, in the block a `for`, an `if let` or a `while let` opens, and in the function's body. It hides no
module a path goes through, and a closure's argument is not read. A `use` or an item inside a function is seen in
its block alone. A field's name in a struct's value is no use. A cfg on a `mod name;` is on each item of its file.
Under the rows, as for Python, is counted what is no row: a use traced to another definition, one traced outside the
tree's definitions (by what it is in), and a function's own name or a name of the prelude. A call of a name nothing
here binds, or of one no file defines any more, is a row by name alone. Then what the rows cannot show: the macros
the tree invokes whose expansion is not read, and its derive and attribute macros, by name; the cfgs on a statement,
which no row says; a call Rust makes where no name is written, for a name such a call has (`fmt`, `from`, `drop` and
the like); each Rust file that does not read, that could not be read, and that no root reaches by `mod`; and how
many rows sit under a cfg. Nothing knows a value's type but `self`'s, nor a field, an enum's variant, a `#[path]`
module, or what a macro makes. The last line counts the rows for sure, possible and by name alone.

The folder is for a worker with no shell: it opens `NAME.txt` there by its path, and finds what the lookup
prints for NAME. It is named by a hash of the tree it was made from, so one made for a tree is found again
and not written twice; its INDEX lists the names, and says which have no file and which Python files were
not read. tools/review.py writes one for the tree a reviewer reads, with write_folder(), and makes its
names list from the same reading: touched(), uses_of() and renamed(); rust_touched(), RustTree and
rust_answer(). A folder written without the Rust names is written again with them. Nothing removes an old folder
under local/names/: it goes when its worktree does. The `tracer` is not given the folder: not built.

What is kept, none of it committed: `local/names/facts.json`, what each file read for names defines and uses,
by the hash of the file's content and its kind. A file that has not changed is not parsed again, and one that has, or is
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
# The files read for names: Python, and Rust with the manifests that make its crates.
NAMED = ".py"
RUST = ".rs"
# The file that makes a folder a crate, read for the crate's name and what it depends on.
MANIFEST = "Cargo.toml"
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
SHAPE = 4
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


# --- one Rust file


# The words Rust keeps: none is a name a row is for.
RUST_WORDS = frozenset(
    "as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move "
    "mut pub ref return self Self static struct super trait true type union unsafe use where while yield macro_rules "
    "abstract become box do final macro override priv typeof unsized virtual try gen".split()
)
# The macros of the standard library whose input is expressions, read as any other code: a call inside one is traced.
# A call in the input of any other macro is traced too, but shown as possible, since what the macro does with its
# input is not read.
PLAIN_MACROS = frozenset(
    "assert assert_eq assert_ne debug_assert debug_assert_eq debug_assert_ne vec format print println eprint eprintln "
    "write writeln panic dbg todo unreachable unimplemented format_args matches".split()
)
# What may stand before an item's keyword, on its line: `pub(crate) const unsafe extern "C" fn`.
QUALIFIERS = frozenset({"pub", "const", "async", "unsafe", "extern", "default", "safe"})
ITEMS = frozenset({"fn", "struct", "enum", "union", "trait", "type", "const", "static", "mod", "impl", "use"})
OPEN, CLOSE = "([{", ")]}"
# How a Rust token is spelt: an identifier (in any script, as Rust allows), a number, a lifetime, `::`, `->`, `=>` or
# one character.
RUST_IDENT = re.compile(r"[^\W\d]\w*")
RUST_NUMBER = re.compile(r"[0-9]\w*(?:\.[0-9]\w*)?")
# A function's frame in the functions around a place is its name and where its name stands among the file's tokens,
# `run@12`, so two methods `run` of two impls in one file are two functions; a row shows the name alone.
AT_LINE = re.compile(r"@\d+")


def rust_tokens(text: str) -> list[tuple[str, str, int]] | None:
    """The tokens of a Rust file: each its kind (`id`, `raw`, `lit`, `life` or `p`), its text and its line.

    Comments are dropped, doc comments too, so a doc test is not read. A string, a raw string, a byte or C string
    and a character are each one `lit`, a string with its text, its spaces run together. A raw identifier, `r#type`,
    is `raw`, spelt `type`, and is never a keyword. None when a literal or a comment does not end, or a bracket does
    not close what it should: the file does not parse.
    """
    tokens: list[tuple[str, str, int]] = []
    line = 1
    at = 0
    end = len(text)
    depth: list[str] = []

    def string(start: int, hashes: int | None) -> int | None:
        """Where a string that opens at `start` (its quote) ends, just past it. `hashes` is None for an escaped one."""
        nonlocal line
        at = start + 1
        if hashes is None:
            while at < end:
                char = text[at]
                if char == "\\":
                    line += text[at + 1 : at + 2] == "\n"
                    at += 2
                    continue
                line += char == "\n"
                at += 1
                if char == '"':
                    return at
            return None
        close = '"' + "#" * hashes
        found = text.find(close, at)
        if found < 0:
            return None
        line += text.count("\n", at, found)
        return found + len(close)

    while at < end:
        char = text[at]
        if char == "\n":
            line += 1
            at += 1
        elif char.isspace():
            at += 1
        elif text.startswith("//", at):
            found = text.find("\n", at)
            at = end if found < 0 else found
        elif text.startswith("/*", at):
            level, at = 1, at + 2
            while level and at < end:
                if text.startswith("/*", at):
                    level, at = level + 1, at + 2
                elif text.startswith("*/", at):
                    level, at = level - 1, at + 2
                else:
                    line += text[at] == "\n"
                    at += 1
            if level:
                return None
        elif char == '"':
            start = line
            done = string(at, None)
            if done is None:
                return None
            tokens.append(("lit", " ".join(text[at:done].split()), start))
            at = done
        elif char == "'":
            # A character, `'a'` or `'\n'`, or a lifetime or a label, `'a`.
            if text[at + 1 : at + 2] == "\\":
                found = text.find("'", at + 3)
                if found < 0:
                    return None
                tokens.append(("lit", "''", line))
                at = found + 1
            elif text[at + 2 : at + 3] == "'" and text[at + 1 : at + 2] != "\n":
                tokens.append(("lit", "''", line))
                at += 3
            else:
                word = RUST_IDENT.match(text, at + 1)
                if word is None:
                    return None
                tokens.append(("life", "'" + word.group(), line))
                at = word.end()
        elif char in "0123456789":
            number = RUST_NUMBER.match(text, at)
            # `1..2` is a range: a dot after a number is the number's only when a digit follows it.
            tokens.append(("lit", "0", line))
            at = number.end() if number else at + 1
        elif RUST_IDENT.match(text, at):
            word = RUST_IDENT.match(text, at)
            assert word is not None
            spelt, after = word.group(), word.end()
            nxt = text[after : after + 1]
            if spelt in ("r", "br", "cr") and nxt in ('"', "#"):
                hashes = len(text[after:]) - len(text[after:].lstrip("#"))
                if text[after + hashes : after + hashes + 1] == '"':
                    start = line
                    done = string(after + hashes, hashes)
                    if done is None:
                        return None
                    tokens.append(("lit", " ".join(text[at:done].split()), start))
                    at = done
                    continue
                if spelt == "r" and hashes == 1:
                    raw = RUST_IDENT.match(text, after + 1)
                    if raw is not None:
                        tokens.append(("raw", raw.group(), line))
                        at = raw.end()
                        continue
            if spelt in ("b", "c") and nxt == '"':
                start = line
                done = string(after, None)
                if done is None:
                    return None
                tokens.append(("lit", " ".join(text[at:done].split()), start))
                at = done
                continue
            if spelt == "b" and nxt == "'":
                found = text.find("'", after + (3 if text[after + 1 : after + 2] == "\\" else 2))
                if found < 0:
                    return None
                tokens.append(("lit", "''", line))
                at = found + 1
                continue
            tokens.append(("id", spelt, line))
            at = after
        else:
            pair = text[at : at + 2]
            if pair in ("::", "->", "=>"):
                tokens.append(("p", pair, line))
                at += 2
                continue
            if char in OPEN:
                depth.append(char)
            elif char in CLOSE:
                if not depth or OPEN.index(depth.pop()) != CLOSE.index(char):
                    return None
            tokens.append(("p", char, line))
            at += 1
    return None if depth else tokens


def rust_facts_of(data: bytes) -> dict | None:
    """What one Rust file defines, declares, imports and names, in a shape JSON keeps; None if it does not read.

    `defs` has a row for each definition, `fn`, `struct`, `enum`, `union`, `trait`, `type`, `const`, `static`, `mod`
    or `macro` (a `macro_rules!`): the name, the kind, its line, the first line of its attributes and the last of
    its body, the module inside the file it is in (`a::b` for inline modules, or nothing), what holds it (an index
    of `impls`, a trait's name, or None), the functions around it (`name@line` each, nothing for an item a module,
    an impl or a trait holds), each `cfg` it is under, its signature, whether it takes `self`, and, inside a
    function, where the brackets it stands in open and close among the file's tokens (else None). `mods` has each
    `mod name;`: the name, its line, whether a `#[path]` moves it, the module inside the file it is in, and each
    `cfg` it is under. `uses` has each name a `use` binds: the name (`*` for a glob), the path to it, the module and
    the functions it is in, its line, the first and last line of its `use`, each `cfg` it is under, and its brackets
    as a definition has them. `impls` has each impl block: the type's path, the trait's path or nothing, the module,
    each `cfg` it is under, and the first and last line of its header. `refs` has, by name, each place the name
    stands that is not its own definition: the line, the kind (`call`, `method`, `macro`, `use` or `path`), the path
    before it (`a::b`, `?` when it is not a run of names), whether a method's receiver is `self` alone, an index of
    `places`, and where it stands among the file's tokens; which has the module, the functions, what holds them, the
    macro whose input it is in (`name!`, `macro_rules! name`, or nothing) and each `cfg`. `bound` has, for each
    function, the names its arguments, `let`s and `for`s bind, each with the tokens it is seen between: from a
    `let`'s `;` or the block an `if let`, a `while let`, a `for` or the function's body opens, to where that block,
    or the one around, closes. `macros` counts each macro invoked that is not of PLAIN_MACROS, and the derive and
    attribute macros, by name; `hidden` counts the `cfg`s on a statement or an expression, which no row says.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    tokens = rust_tokens(text)
    if tokens is None:
        return None
    count = len(tokens)
    spelt = [token[1] for token in tokens]
    lines = [token[2] for token in tokens]
    ident = [token[0] in ("id", "raw") for token in tokens]
    raw = [token[0] == "raw" for token in tokens]
    punct = [token[0] == "p" for token in tokens]
    # The bracket that closes each one that opens, and the one that opens each one that closes.
    pair: dict[int, int] = {}
    opener: dict[int, int] = {}
    waiting: list[int] = []
    for at in range(count):
        if punct[at] and spelt[at] in OPEN:
            waiting.append(at)
        elif punct[at] and spelt[at] in CLOSE:
            opener[at] = waiting.pop()
            pair[opener[at]] = at
    defs: list[list] = []
    mods: list[list] = []
    uses: list[list] = []
    impls: list[list] = []
    refs: dict[str, list[list]] = {}
    places: list[list] = []
    place_of: dict[tuple, int] = {}
    bound: dict[str, dict[str, int]] = {}
    skip: set[int] = set()  # a name an argument or a `let` binds, where it binds it: no use of anything
    macros: Counter = Counter()
    hidden = 0
    # Each open bracket: [kind, name, cfgs, where it opens]. kind is `mod`, `impl`, `trait`, `fn`, `macro`, `rules`,
    # `fields`, `variants` or `block`; name is the item's (an impl's index); cfgs those of its item.
    frames: list[list] = []
    # The item whose header is being read: [kind, name, cfgs, how many frames were open at its keyword].
    header: list | None = None
    attrs: list[str] = []  # the cfgs of the attributes just read, for the next item, and `#[path]`
    attr_line: int | None = None

    def module() -> str:
        return "::".join(frame[1] for frame in frames if frame[0] == "mod")

    def functions() -> str:
        return ".".join(frame[1] for frame in frames if frame[0] == "fn")

    def holder(within: bool = False) -> object:
        """The impl (its index) or the trait (its name) that holds an item here; `within` a function's body too."""
        for frame in reversed(frames):
            if frame[0] in ("impl", "trait"):
                return frame[1]
            if frame[0] == "mod" or (frame[0] == "fn" and not within):
                return None
        return None

    def cfgs() -> list[str]:
        return [cfg for frame in frames for cfg in frame[2]]

    def block() -> list[int] | None:
        """Where the innermost brackets inside a function open and close, which a `use` or an item there is seen in;
        None outside any function."""
        if not functions():
            return None
        start = frames[-1][3]
        return [start, pair.get(start, count)]

    def lead(at: int) -> int:
        """The first line of the item whose keyword is at `at`: its attributes', or its qualifiers', `pub(crate)`."""
        back = at
        while back > 0 and (ident[back - 1] and spelt[back - 1] in QUALIFIERS or spelt[back - 1] == ")"
                            and opener[back - 1] > 0 and spelt[opener[back - 1] - 1] == "pub"):
            back = back - 1 if spelt[back - 1] != ")" else opener[back - 1] - 1
        return min(lines[back], attr_line or lines[back])

    def conditions() -> list[str]:
        """The cfgs of the attributes just read: a `#[path]` among them is none."""
        return [cfg for cfg in attrs if cfg != "#[path]"]

    def in_macro() -> str:
        for frame in reversed(frames):
            if frame[0] == "rules":
                return f"macro_rules! {frame[1]}"
            if frame[0] == "macro" and frame[1] not in PLAIN_MACROS:
                return f"{frame[1]}!"
        return ""

    def place(extra: Iterable[str] = ()) -> int:
        here = (module(), functions(), holder(within=True), in_macro(), tuple([*cfgs(), *extra]))
        if here not in place_of:
            place_of[here] = len(places)
            places.append([here[0], here[1], here[2], here[3], list(here[4])])
        return place_of[here]

    def item_start(at: int) -> bool:
        """Whether the keyword at `at` stands where an item starts: after `;`, a brace, an attribute or nothing,
        with only qualifiers between, `pub(crate) const unsafe extern "C"`."""
        back = at - 1
        while back >= 0:
            if ident[back] and not raw[back] and spelt[back] in QUALIFIERS:
                back -= 1
            elif tokens[back][0] == "lit" and back > 0 and spelt[back - 1] == "extern":
                back -= 1
            elif punct[back] and spelt[back] == ")" and opener[back] > 0 and spelt[opener[back] - 1] == "pub":
                back = opener[back] - 1
            else:
                break
        if back < 0:
            return True
        if not punct[back]:
            return False
        if spelt[back] in (";", "{", "}"):
            return True
        return spelt[back] == "]" and opener[back] > 0 and spelt[opener[back] - 1] in ("#", "!")

    def path_before(at: int) -> str:
        """The run of names before the token at `at`, `a::b` for `a::b::name`; `?` when what stands there is no
        such run, as in `<T as Trait>::name`; nothing when no `::` stands before it."""
        parts: list[str] = []
        back = at - 1
        while back >= 1 and punct[back] and spelt[back] == "::" and ident[back - 1]:
            parts.append(spelt[back - 1])
            back -= 2
        if back >= 0 and punct[back] and spelt[back] == "::":
            return "?"
        return "::".join(reversed(parts))

    def note(at: int, kind: str, recv: bool = False) -> None:
        prefix = "" if kind == "method" else path_before(at)
        refs.setdefault(spelt[at], []).append([lines[at], kind, prefix, recv, place(), at])

    def head_end(at: int, ends: str = "{;") -> int:
        """The `{` or `;` that ends the header of the item at `at`, past any bracket inside it."""
        while at < count:
            if punct[at]:
                if spelt[at] in ends:
                    return at
                if spelt[at] in OPEN:
                    at = pair[at]
            at += 1
        return count - 1

    def said(start: int, stop: int) -> str:
        """The text of the tokens from `start` to `stop`, spaced as Rust is written."""
        out = " ".join(spelt[start:stop])
        out = re.sub(r" ?(::|\.) ?", r"\1", out)
        out = re.sub(r" ([,;:)\]>?])", r"\1", out).replace(":: ", "::").replace(" :", ":")
        out = re.sub(r"([(\[<&!#]) ", r"\1", out)
        out = re.sub(r"(\w|>) ([(\[<])", r"\1\2", out)
        return out.replace(":::", ": ::")

    def binds(start: int, stop: int, scope: str, seen: list[int] | None) -> list[int]:
        """Note the names a pattern from `start` to `stop` binds for the function `scope`, seen between the tokens
        `seen` gives: each name in lower case or opening with `_` that no `(`, `{`, `::` or `!` follows. Return where
        each stands. With `seen` None, nothing is noted."""
        found = []
        for inner in range(start, stop):
            first = spelt[inner][:1]
            if ident[inner] and (raw[inner] or spelt[inner] not in RUST_WORDS) and (first.islower() or first == "_"):
                after = spelt[inner + 1] if inner + 1 < count else ""
                if after not in ("(", "{", "::", "!") and not (inner and spelt[inner - 1] in ("::", ".")):
                    if seen is not None:
                        bound.setdefault(scope, {}).setdefault(spelt[inner], []).append(seen)
                    found.append(inner)
        return found

    def define(name: str, kind: str, at: int, last: int, signature: str, takes_self: bool, cfg: list[str]) -> None:
        first = attr_line if attr_line is not None else lines[at]
        defs.append(
            [name, kind, lines[at], min(first, lines[at]), last, module(), holder(), functions(), cfgs() + cfg,
             signature[:WIDTH], takes_self, block()]
        )

    def use_tree(start: int, stop: int, base: list[str], span: list) -> None:
        """Read a `use` tree from `start` to `stop`: each name it binds, and a ref for each name in it. `span` is
        the `use`'s first and last line and its cfgs, which each binding keeps."""
        parts = list(base)
        at = start
        while at < stop:
            word = spelt[at]
            if punct[at] and word == "{":
                close = pair[at]
                inner = at + 1
                while inner < close:
                    end = inner
                    while end < close and not (punct[end] and spelt[end] == ","):
                        end = pair[end] + 1 if punct[end] and spelt[end] == "{" else end + 1
                    use_tree(inner, end, parts, span)
                    inner = end + 1
                return
            if punct[at] and word == "*":
                if parts:
                    uses.append(["*", parts, module(), functions(), lines[at], *span, block()])
                return
            if ident[at]:
                last = at + 1 >= stop or spelt[at + 1] != "::"
                if word == "self" and parts and last:
                    alias = spelt[at + 2] if at + 2 < stop and spelt[at + 1] == "as" else parts[-1]
                    if alias != "_":
                        uses.append([alias, parts, module(), functions(), lines[at], *span, block()])
                    return
                if word not in ("crate", "self", "super", "Self"):
                    refs.setdefault(word, []).append([lines[at], "use", "::".join(parts), False, place(span[2]), at])
                parts = [*parts, word]
                if last:
                    alias = spelt[at + 2] if at + 2 < stop and spelt[at + 1] == "as" else word
                    if alias != "_":
                        uses.append([alias, parts, module(), functions(), lines[at], *span, block()])
                    return
            at += 1

    at = 0
    while at < count:
        word = spelt[at]
        if punct[at] and word == "#" and at + 1 < count and spelt[at + 1] in ("[", "!"):
            opened = at + 1 if spelt[at + 1] == "[" else at + 2
            if opened < count and spelt[opened] == "[" and punct[opened]:
                close = pair[opened]
                body = [part for part in spelt[opened + 1 : close] if part != "::"]
                inner_attr = spelt[at + 1] == "!"
                if attr_line is None and not inner_attr:
                    attr_line = lines[at]
                if body and body[0] in ("cfg", "cfg_attr"):
                    if inner_attr and frames:
                        frames[-1][2].append(said(opened + 1, close))
                    elif not inner_attr:  # a whole file's own cfg is on the `mod` that declares it
                        attrs.append(said(opened + 1, close))
                elif body and body[0] == "path" and not inner_attr:
                    attrs.append("#[path]")
                elif body and body[0] == "derive":
                    macros["#[derive]"] += 1
                elif body and body[0] not in PLAIN_ATTRIBUTES:
                    macros[f"#[{'::'.join(body[:2]) if len(body) > 1 and body[1][:1].isalpha() else body[0]}]"] += 1
                at = close + 1
                continue
        if punct[at]:
            if word in OPEN:
                kind, name, cfg = "block", "", []
                if header is not None and header[3] == len(frames) and word == "{":
                    kind, name, cfg = header[0], header[1], header[2]
                    kind = {"struct": "fields", "union": "fields", "enum": "variants"}.get(kind, kind)
                    header = None
                elif at > 1 and spelt[at - 1] == "!" and ident[at - 2]:
                    kind, name = "macro", spelt[at - 2]
                if kind in ("block", "macro") and conditions() and word == "{":
                    hidden += 1
                if word == "{":
                    attrs, attr_line = [], None
                frames.append([kind, name, list(cfg), at])
            elif word in CLOSE:
                frames.pop()
                if word == "}":
                    attrs, attr_line = [], None
            elif word == ";":
                if header is not None and header[3] == len(frames):
                    header = None
                if conditions() and functions():
                    hidden += 1
                attrs, attr_line = [], None
            at += 1
            continue
        if not ident[at] or at in skip:
            at += 1
            continue
        nxt = spelt[at + 1] if at + 1 < count else ""
        top = frames[-1][0] if frames else "mod"
        if top in ("fields", "variants"):
            # A field's name, `name: Type`, or a variant's, at the top of a struct's or an enum's braces.
            before = spelt[at - 1]
            plain = before in ("{", ",", "pub", "]") or before == ")" and spelt[opener[at - 1] - 1] == "pub"
            if plain and (top == "variants" or nxt == ":") and word not in ("pub",):
                attrs, attr_line = [], None
                at += 1
                continue
        if word == "macro_rules" and nxt == "!" and at + 2 < count and ident[at + 2]:
            name = spelt[at + 2]
            opened = at + 3
            close = pair.get(opened, opened)
            define(name, "macro", at + 2, lines[min(close, count - 1)], f"macro_rules! {name}", False, conditions())
            attrs, attr_line = [], None
            if opened < count and punct[opened] and spelt[opened] in OPEN:
                frames.append(["rules", name, [], opened])
                at = opened + 1
            else:
                at = opened
            continue
        if word in ITEMS and not raw[at] and item_start(at):
            if word == "use":
                stop = head_end(at, ";")
                use_tree(at + 1, stop, [], [lead(at), lines[stop], cfgs() + conditions()])
                attrs, attr_line = [], None
                at = stop + 1
                continue
            if word == "const" and nxt in ("fn", "unsafe", "async", "extern"):
                at += 1
                continue
            if word == "impl":
                stop = head_end(at)
                start = at + 1
                if start < stop and spelt[start] == "<":
                    level = 0
                    while start < stop:
                        level += spelt[start] == "<"
                        level -= spelt[start] == ">"
                        start += 1
                        if level == 0:
                            break
                trait_path, side, level = "", [], 0
                for inner in range(start, stop):
                    part = spelt[inner]
                    if part == "<":
                        level += 1
                    elif part == ">" or part == "->":
                        level -= part == ">"
                    elif level == 0 and part == "for" and not trait_path:
                        trait_path, side = "::".join(side), []
                    elif level == 0 and part == "where":
                        break
                    elif level == 0 and ident[inner] and part not in ("dyn", "mut", "unsafe", "const"):
                        side.append(part)
                first = lead(at)
                impls.append(["::".join(side), trait_path, module(), cfgs() + conditions(), first, lines[stop]])
                header = ["impl", len(impls) - 1, conditions(), len(frames)]
                attrs, attr_line = [], None
                at += 1
                continue
            name_at = at + 2 if word == "static" and nxt == "mut" else at + 1
            if name_at < count and ident[name_at]:
                name = spelt[name_at]
                stop = head_end(at)
                last = lines[pair[stop]] if stop in pair else lines[stop]
                start = at
                while start > 0 and ident[start - 1] and spelt[start - 1] in QUALIFIERS:
                    start -= 1
                if start > 0 and spelt[start - 1] == ")" and spelt[opener[start - 1] - 1] == "pub":
                    start = opener[start - 1] - 1
                takes_self = False
                framed = f"{name}@{name_at}" if word == "fn" else name
                if word == "fn":
                    # The arguments' brackets: the first `(` past the type parameters, `<F: Fn(u32)>` among them.
                    opened, level = None, 0
                    for inner in range(name_at + 1, stop):
                        level += (spelt[inner] == "<") - (spelt[inner] == ">")
                        if level == 0 and punct[inner] and spelt[inner] == "(":
                            opened = inner
                            break
                    if opened is not None:
                        inside = spelt[opened + 1 : pair[opened]]
                        takes_self = "self" in (inside[: inside.index(",")] if "," in inside else inside)
                        scope = ".".join(filter(None, [functions(), framed]))
                        for inner in range(opened + 1, pair[opened]):
                            # An argument's pattern: what stands before its `:` at the top of the brackets.
                            if spelt[inner] == ":" and punct[inner]:
                                back = inner - 1
                                while back > opened and spelt[back] != ",":
                                    back = opener.get(back, back) - 1 if spelt[back] in CLOSE else back - 1
                                body = [stop, pair[stop]] if spelt[stop] == "{" else None
                                skip.update(binds(back + 1, inner, scope, body))
                cfg = conditions()
                if word == "mod" and spelt[stop] == ";":
                    mods.append([name, lines[at], "#[path]" in attrs, module(), cfgs() + cfg])
                if not (word == "const" and name == "_"):
                    define(name, word, name_at, last, said(start, stop), takes_self, cfg)
                if spelt[stop] == "{" and word in ("fn", "mod", "trait", "struct", "enum", "union"):
                    header = [word, framed, cfg, len(frames)]
                attrs, attr_line = [], None
                at = name_at + 1
                continue
        if word in ("let", "for") and not raw[at] and functions():
            # What a `let` or a `for` binds: up to its `=`, `:` or `in`; seen from the `;` that ends a `let`, or in
            # the block an `if let`, a `while let` or a `for` opens, to where that block, or the one around, ends.
            stop = at + 1
            while stop < count and not (punct[stop] and spelt[stop] in ("=", ";", ":")) and spelt[stop] != "in":
                stop = pair[stop] + 1 if punct[stop] and spelt[stop] in OPEN else stop + 1
            opens = word == "for" or (at > 0 and spelt[at - 1] in ("if", "while", "&&"))
            end = stop
            while end < count and not (punct[end] and spelt[end] == ";"):
                if punct[end] and spelt[end] == "{" and (opens and spelt[end - 1] != "else"):
                    break
                end = pair[end] + 1 if punct[end] and spelt[end] in OPEN else end + 1
            if end < count and spelt[end] == "{":
                seen = [end, pair[end]]
            else:
                seen = [end, pair.get(frames[-1][3], count) if frames else count]
            skip.update(binds(at + 1, stop, functions(), seen))
        if word in RUST_WORDS and not raw[at]:
            at += 1
            continue
        before = spelt[at - 1] if at else ""
        if nxt == ":" and before in ("{", ",") and frames and frames[-1][0] in ("block", "macro"):
            at += 1  # a field's name in a struct's value, `Scene { stats: ... }`: no use of anything named so
            continue
        if before == "." and punct[at - 1]:
            if nxt == "(" or nxt == "::":
                recv = at >= 2 and spelt[at - 2] == "self" and (at < 3 or spelt[at - 3] not in (".", "::"))
                note(at, "method", recv)
            at += 1
            continue
        if nxt == "!" and at + 2 < count and spelt[at + 2] in OPEN and punct[at + 2]:
            if word not in PLAIN_MACROS:
                macros[f"{word}!"] += 1
            note(at, "macro")
            at += 1
            continue
        call = nxt == "(" or (nxt == "::" and at + 2 < count and spelt[at + 2] == "<" and turbofish(spelt, at + 2))
        note(at, "call" if call else "path")
        at += 1
    # A closure's arguments, `|a, b|`, are not read: a name one binds that a module also defines reads as that
    # definition's, which errs towards a row.
    return {
        "defs": defs,
        "mods": mods,
        "uses": uses,
        "impls": impls,
        "refs": refs,
        "places": places,
        "bound": {scope: dict(sorted(names.items())) for scope, names in sorted(bound.items())},
        "macros": dict(sorted(macros.items())),
        "hidden": hidden,
    }


def rust_touched(facts: dict, spans: list[range]) -> set[str]:
    """The Rust names whose definition holds a line of `spans`, as touched() finds Python's: each item a module, an
    impl or a trait holds, but a `mod`, whose lines are its items'. A function inside a function has no name here: its
    outer function has. Each name a `use` that holds such a line binds, with the name it stands for: a re-export
    changed changes what its callers reach. And each item of an impl whose header holds one."""
    spans = [span for span in spans if span]

    def held(first: int, last: int) -> bool:
        return any(first < span.stop and span.start <= last for span in spans)

    names = {row[0] for row in facts["defs"] if row[1] != "mod" and not row[7] and held(row[3], row[4])}
    for name, parts, _, _, _, first, last, *_ in facts["uses"]:
        if held(first, last):
            names |= {name, parts[-1]} - {"*"}  # a glob's names are RustTree.globbed()'s
    # An impl's header changed, its type or its trait: each of its items, and the type.
    for index, (typed, _, _, _, first, last) in enumerate(facts["impls"]):
        if held(first, last):
            names |= {row[0] for row in facts["defs"] if row[6] == index} | {typed.rsplit("::", 1)[-1]} - {""}
    return names


# The attributes that are no macro: what they do is known, and makes no call.
PLAIN_ATTRIBUTES = frozenset(
    "doc allow warn deny expect forbid must_use inline test cold non_exhaustive repr deprecated track_caller ignore "
    "should_panic automatically_derived macro_export macro_use no_mangle link export_name unsafe rustfmt clippy "
    "diagnostic target_feature used no_std no_main windows_subsystem crate_type crate_name recursion_limit "
    "feature unstable stable".split()
)


def turbofish(spelt: list[str], at: int) -> bool:
    """Whether the `<` at `at` closes with a `>` that a `(` follows: a call with its types given, `name::<T>(`."""
    level = 0
    for inner in range(at, len(spelt)):
        level += spelt[inner] == "<"
        level -= spelt[inner] == ">"
        if level == 0:
            return inner + 1 < len(spelt) and spelt[inner + 1] == "("
    return False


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


def read_for_names(path: str) -> bool:
    """Whether a file is read for names: a Python file, a Rust file, or a manifest that makes a Rust crate."""
    return path.endswith((NAMED, RUST)) or posixpath.basename(path) == MANIFEST


def facts_for(path: str, data: bytes) -> dict | None:
    """What one file read for names holds, by its kind: facts_of(), rust_facts_of() or manifest_facts()."""
    if path.endswith(NAMED):
        return facts_of(data)
    return rust_facts_of(data) if path.endswith(RUST) else manifest_facts(data)


def keyed(path: str, content: str) -> str:
    """The key of a file's facts in the kept record: its content's hash, and for a file that is not Python its kind,
    since one content read as Python and as Rust has two sets of facts."""
    return content if path.endswith(NAMED) else f"{'rs' if path.endswith(RUST) else 'toml'}:{content}"


def table(
    ids: dict[str, str], read: Callable[[list[str]], dict[str, bytes]], keep: bool = True
) -> dict[str, dict | None]:
    """What each file of `ids` defines and uses: its path to its facts, or to None if it does not parse.

    `ids` gives each path the hash of its content, and `read` the content of the paths it is asked for,
    which are those whose facts are not kept. With `keep`, and outside a worker, the record then holds
    these files' facts and no other's. A record reached through a link is left alone: what a link points
    at may lie outside the repository.
    """
    linked = look.linked(KEPT)
    kept = {} if linked else kept_record()
    keys = {path: keyed(path, content) for path, content in ids.items()}
    new = [path for path, key in keys.items() if key not in kept]
    data = read(new) if new else {}
    # Through JSON, as a kept record is read: a fresh reading and a kept one are then the same value.
    fresh = {path: json.loads(json.dumps(facts_for(path, data[path]))) for path in new}
    found = {path: fresh[path] if path in fresh else kept[key] for path, key in keys.items()}
    stale = bool(new) or set(kept) != set(keys.values())
    if keep and stale and not linked and not os.environ.get(dispatch.INSIDE):
        try:
            path = ROOT / KEPT
            path.parent.mkdir(parents=True, exist_ok=True)
            # A file of this process's own, put in place whole: a reader never finds half a record.
            scratch = path.with_name(f"{path.name}.{os.getpid()}.new")
            scratch.write_text(record_of({keys[path]: facts for path, facts in found.items()}), encoding="utf-8")
            scratch.replace(path)
        except OSError:
            pass  # a record saves a parse and answers nothing: the rows are the same without it
    return found


def working(keep: bool = True) -> tuple[dict[str, dict | None], list[str], list[str], str]:
    """The working tree: the facts of each file read for names, those not read, the files not Python, and its hash.

    The hash is of every path, and of each read file's content: two trees with one hash give the same rows.
    """
    paths = [path for path in look.files("") if not path.startswith(FOLDER + "/")]
    held: dict[str, bytes] = {}
    unread: list[str] = []
    for path in (path for path in paths if read_for_names(path)):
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


def of_tree(
    tree: str, paths: Iterable[str] | None = None, keep: bool = True, rust: bool = False
) -> dict[str, dict | None]:
    """A tree git holds: each Python file's facts, or None for one that does not parse. `paths` keeps to those.

    With `rust`, each Rust file's and each Cargo.toml's too, which RustTree reads and Tree leaves alone. A link has
    no facts: what git holds for one is where it points.
    """
    wanted = None if paths is None else set(paths)
    done = launch.run(["git", "ls-tree", "-r", "-z", tree], cwd=ROOT, capture_output=True, check=True)
    ids: dict[str, str] = {}
    links: list[str] = []
    for row in done.stdout.decode("utf-8", errors="surrogateescape").split("\0"):
        if not row:
            continue
        (mode, kind, content), path = row.split("\t", 1)[0].split(" "), row.split("\t", 1)[1]
        named = read_for_names(path) if rust else path.endswith(NAMED)
        if kind == "blob" and named and (wanted is None or path in wanted):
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
    that could not be read. A path in either that is not Python's is left out, for RustTree.
    """

    def __init__(self, files: dict[str, dict | None], unread: Iterable[str] = ()) -> None:
        python = {path: facts for path, facts in files.items() if path.endswith(NAMED)}
        self.files = {path: facts for path, facts in sorted(python.items()) if facts is not None}
        self.unparsed = sorted(path for path, facts in python.items() if facts is None)
        self.unread = sorted(path for path in unread if path.endswith(NAMED))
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


# --- Rust: the crates of a tree, and the rows for a name

# A crate every crate may name without a manifest's word.
BUILTIN_CRATES = frozenset({"std", "core", "alloc", "proc_macro", "test"})
# The trait methods Rust calls where no name is written: `?` calls `from`, `{}` in a format calls `fmt`, an
# operator calls `add` or `eq`, a `for` loop `into_iter` and `next`, a scope's end `drop`, `*` `deref`.
UNNAMED_CALLS = frozenset(
    "from fmt drop deref deref_mut add sub mul div rem neg not bitand bitor bitxor shl shr add_assign sub_assign "
    "mul_assign div_assign rem_assign index index_mut eq ne partial_cmp cmp lt le gt ge into_iter next call call_mut "
    "call_once poll branch from_residual from_output".split()
)
# A section of a manifest whose keys are the crates it depends on.
DEPENDS = re.compile(r"(?:^|\.)(?:dev-|build-)?dependencies$")
# A dependency's own name, where the key the code uses is another: `engine = { package = "o2-engine" }`.
PACKAGE = re.compile(r"""package\s*=\s*["']([^"']*)["']""")


def manifest_facts(data: bytes) -> dict:
    """What a Cargo.toml says of names: the package's name, if it has one, as Rust spells it; each crate it depends
    on, by the name its code uses for it; and each of those a `package = "..."` renames, to the package's name as
    Rust spells it. Read line by line, a table header and a key at a time."""
    text = data.decode("utf-8", errors="replace")
    section = ""
    table = None
    crate = None
    depends: set[str] = set()
    renamed: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        header = re.fullmatch(r"\[\[?\s*([^\]]+?)\s*\]\]?", line)
        if header:
            section = header.group(1).replace('"', "")
            # `[dependencies.serde]`, a table of its own.
            table = re.fullmatch(r"(?:.*\.)?(?:dev-|build-)?dependencies\.([A-Za-z0-9_-]+)", section)
            if table:
                depends.add(table.group(1).replace("-", "_"))
            continue
        if table and line.startswith("package"):
            package = PACKAGE.search(line)
            if package:
                renamed[table.group(1).replace("-", "_")] = package.group(1).replace("-", "_")
        key = re.match(r'"?([A-Za-z0-9_.-]+)"?\s*=\s*(.*)', line)
        if not key:
            continue
        if section == "package" and key.group(1) == "name":
            crate = key.group(2).strip().strip("\"'").replace("-", "_")
        elif DEPENDS.search(section):
            name = key.group(1).split(".", 1)[0].replace("-", "_")
            # The key is the name the code uses, whatever `package = "..."` names the crate itself.
            depends.add(name)
            package = PACKAGE.search(key.group(2))
            if package:
                renamed[name] = package.group(1).replace("-", "_")
    return {"crate": crate, "depends": sorted(depends), "renamed": dict(sorted(renamed.items()))}


# What a use or a path is traced to: a definition, by its file and its index in `defs`; or a module.
Target = tuple
# How each target was reached ("to" for sure, "maybe" not), and what it is when there is none: ALONE, OUTSIDE
# with what it is outside in, or LOCAL; and each reason it is not for sure.
Found = tuple[dict, tuple, frozenset]
NOTHING: Found = ({}, (LOCAL, None), frozenset())


def unsure(result: Found, why: str) -> Found:
    """The same targets, none of them for sure, with the reason."""
    targets, rest, reasons = result
    return {target: MAYBE for target in targets}, rest, reasons | {why}


def joined(results: list[Found]) -> Found:
    """One result from several things one name may be: each target, and how it was reached when one way alone
    reached anything; when two did, none is for sure."""
    targets: dict = {}
    reasons: frozenset = frozenset()
    rests = []
    for each, rest, why in results:
        for target, how in each.items():
            targets[target] = MAYBE if target in targets and targets[target] != how else how
        reasons |= why
        rests.append(rest)
    if sum(bool(each) for each, _, _ in results) > 1:
        targets = dict.fromkeys(targets, MAYBE)
    if targets:
        return targets, (ALONE, None), reasons
    if any(rest[0] == ALONE for rest in rests):
        return {}, (ALONE, None), reasons
    outside = [rest for rest in rests if rest[0] == OUTSIDE]
    return {}, (outside[0] if outside else (LOCAL, None)), reasons


class RustTree:
    """The Rust files of one tree, the crates its manifests make, and how a name in one is traced to a definition.

    `files` gives each path its facts: a `.rs` file's from rust_facts_of(), None when it does not read; a
    Cargo.toml's from manifest_facts(). Any other path is left out, so one table serves both languages.
    """

    def __init__(self, files: dict[str, dict | None], unread: Iterable[str] = ()) -> None:
        self.files = {path: facts for path, facts in sorted(files.items()) if path.endswith(RUST) and facts}
        self.unparsed = sorted(path for path, facts in files.items() if path.endswith(RUST) and facts is None)
        self.unread = sorted(path for path in unread if path.endswith(RUST))
        manifests = {
            posixpath.dirname(path): facts
            for path, facts in sorted(files.items())
            if posixpath.basename(path) == MANIFEST and facts
        }
        # The crates: each root file, the crate's name, and the names its code may use for other crates.
        self.roots: dict[str, str] = {}
        self.libs: dict[str, str] = {}
        self.depends: set[str] = set(BUILTIN_CRATES)
        for folder, facts in manifests.items():
            self.depends |= set(facts["depends"])
            name = facts["crate"]
            if not name:
                continue
            base = f"{folder}/" if folder else ""
            lib = f"{base}src/lib.rs"
            if lib in self.files:
                self.libs[name] = lib
                self.roots[lib] = name
            for path in self.files:
                rest = path[len(base) :] if path.startswith(base) else None
                if rest is None or path in self.roots:
                    continue
                parts = rest.split("/")
                root = (
                    rest in ("src/main.rs", "build.rs")
                    or (parts[0] in ("tests", "examples", "benches") and len(parts) == 2)
                    or (parts[:2] == ["src", "bin"] and (len(parts) == 3 or parts[3:] == ["main.rs"]))
                )
                if root and not any(path.startswith(f"{other}/") for other in manifests if other != folder
                                    and other.startswith(base)):
                    self.roots[path] = rest
        # Each root's own manifest, by its folder; and the workspace libraries by the names that manifest gives
        # them: their own, or the one a rename there gives.
        self.manifest_of: dict[str, str] = {
            root: max((folder for folder in manifests if not folder or root.startswith(f"{folder}/")), key=len)
            for root in self.roots
        }
        self.crates: dict[str, dict[str, str]] = {}
        for folder, facts in manifests.items():
            crates = self.crates.setdefault(folder, dict(self.libs))
            for alias, package in facts["renamed"].items():
                if package in self.libs:
                    crates[alias] = self.libs[package]
        # Each file's module, `(root, "a::b")`, found by following each `mod name;` from each root; and the cfgs
        # each `mod` that leads to the file is under.
        self.module_of: dict[str, tuple[str, str]] = {}
        self.file_cfgs: dict[str, list[str]] = {}
        for root in sorted(self.roots):
            self.walk(root, root, [], True, [])
        self.unreached = sorted(path for path in self.files if path not in self.module_of)
        for path in self.unreached:
            self.module_of[path] = (path, "")  # read as a crate of its own
        # What each module binds at its top, by name: its items, its modules and its `use`s; and its globs.
        self.scope: dict[tuple[str, str], dict[str, list[tuple]]] = {}
        self.globs: dict[tuple[str, str], list[tuple[str, int]]] = {}
        # What a function binds, by (path, module, functions): its own items and `use`s; and its globs.
        self.inner: dict[tuple[str, str, str], dict[str, list[tuple]]] = {}
        self.inner_globs: dict[tuple[str, str, str], list[tuple[str, int]]] = {}
        for path, facts in self.files.items():
            root, base = self.module_of[path]
            for index, row in enumerate(facts["defs"]):
                name, kind, _, _, _, inside, held, around = row[:8]
                if held is not None:
                    continue
                where = self.join(base, inside)
                entry = ("mod", (root, self.join(where, name))) if kind == "mod" else ("def", path, index)
                if around:
                    self.inner.setdefault((path, where, around), {}).setdefault(name, []).append(entry)
                else:
                    self.scope.setdefault((root, where), {}).setdefault(name, []).append(entry)
            for index, (name, _, inside, around, *_) in enumerate(facts["uses"]):
                where = self.join(base, inside)
                if name == "*" and around:
                    self.inner_globs.setdefault((path, where, around), []).append((path, index))
                elif name == "*":
                    self.globs.setdefault((root, where), []).append((path, index))
                elif around:
                    self.inner.setdefault((path, where, around), {}).setdefault(name, []).append(("use", path, index))
                else:
                    self.scope.setdefault((root, where), {}).setdefault(name, []).append(("use", path, index))
        # Each impl block's type and trait, traced where the block stands; and the impls of each definition.
        self.impls_of: dict[Target, list[tuple[str, int]]] = {}
        self.trait_impls: dict[Target, list[tuple[str, int]]] = {}
        self.types_of: dict[tuple[str, int], list[Target]] = {}
        self.cache: dict[tuple, Found] = {}
        for path, facts in self.files.items():
            root, base = self.module_of[path]
            for index, (typed, trait, inside, *_) in enumerate(facts["impls"]):
                here = (root, self.join(base, inside))
                types = [t for t in self.resolve(here, typed.split("::"), path, "", None)[0] if t[0] == "def"]
                self.types_of[path, index] = types
                for target in types:
                    self.impls_of.setdefault(target, []).append((path, index))
                if trait:
                    for target in self.resolve(here, trait.split("::"), path, "", None)[0]:
                        self.trait_impls.setdefault(target, []).append((path, index))

    @staticmethod
    def join(*parts: str) -> str:
        return "::".join(part for part in parts if part)

    def walk(self, path: str, root: str, module: list[str], is_root: bool, cfgs: list[str]) -> None:
        """Give `path` its module and the cfgs its `mod` is under, and each module its `mod name;` lines declare
        theirs."""
        if path in self.module_of:
            return
        self.module_of[path] = (root, "::".join(module))
        self.file_cfgs[path] = cfgs
        folder = posixpath.dirname(path)
        stem = posixpath.basename(path)
        if not (is_root or stem == "mod.rs"):
            folder = f"{folder}/{stem.removesuffix(RUST)}" if folder else stem.removesuffix(RUST)
        for name, _, moved, inside, under in self.files[path]["mods"]:
            if moved:
                continue  # a `#[path]` file is not followed: the file is named as no root's
            place = "/".join(filter(None, [folder, *inside.split("::"), name])) if inside else (
                f"{folder}/{name}" if folder else name)
            for candidate in (f"{place}{RUST}", f"{place}/mod{RUST}"):
                if candidate in self.files:
                    inner = [*module, *filter(None, inside.split("::")), name]
                    self.walk(candidate, root, inner, False, [*cfgs, *under])
                    break

    def label(self, module: tuple[str, str]) -> str:
        """A module as a row names it: the crate (a library's name, else its root's path) and the module's path."""
        root, inside = module
        crate = self.roots.get(root, root)
        crate = crate if root in self.libs.values() else root
        return f"{crate}::{inside}" if inside else crate

    # --- tracing

    def lookup(self, module: tuple[str, str], name: str, seen: frozenset) -> Found:
        """What `name` is at the top of `module`: an item or module of its own, what a `use` there binds it to, or
        what a glob there may give it, which is not for sure when two globs give it."""
        key = ("lookup", module, name)
        if key in self.cache:
            return self.cache[key]
        if key in seen:
            return NOTHING
        seen = seen | {key}
        entries = self.scope.get(module, {}).get(name, [])
        result = self.entries(entries, seen)
        if not result[0] and result[1][0] != OUTSIDE:
            ways = []
            globs = self.globs.get(module, [])
            for path, index in globs:
                use = self.files[path]["uses"][index]
                source = self.resolve_use(path, index, use[1], seen)
                for target in source[0]:
                    if target[0] == "mod":
                        ways.append(self.lookup(target[1], name, seen))
            ways = [way for way in ways if way[0]]
            if ways:
                result = joined(ways)
                # Two globs under cfgs, a test's and a build's: what one gives is in one build alone.
                if len(globs) > 1 and any(self.files[path]["uses"][index][7] for path, index in globs):
                    result = unsure(result, "its imports are under different cfgs")
        self.cache[key] = result
        return result

    def entries(self, entries: list[tuple], seen: frozenset) -> Found:
        ways: list[Found] = []
        for entry in entries:
            if entry[0] == "def":
                ways.append(({(entry[0], entry[1], entry[2]): TO}, (ALONE, None), frozenset()))
            elif entry[0] == "mod":
                ways.append(({entry: TO}, (ALONE, None), frozenset()))
            else:
                _, path, index = entry
                ways.append(self.resolve_use(path, index, self.files[path]["uses"][index][1], seen))
        if not ways:
            return NOTHING
        # A name a module binds twice, as a type and a function of one name, is each: both are kept, for sure. But
        # two `use`s of one name under cfgs, a test's and a build's, are each in one build alone.
        targets: dict = {}
        for each, _, _ in ways:
            targets.update(each)
        conditional = len(entries) > 1 and any(
            entry[0] == "use" and self.files[entry[1]]["uses"][entry[2]][7] for entry in entries
        )
        if targets:
            result = targets, (ALONE, None), frozenset().union(*(why for _, _, why in ways))
            return unsure(result, "its imports are under different cfgs") if conditional else result
        return joined(ways)

    def resolve_use(self, path: str, index: int, parts: list[str], seen: frozenset) -> Found:
        key = ("use", path, index)
        if key in self.cache:
            return self.cache[key]
        if key in seen:
            return NOTHING
        root, base = self.module_of[path]
        use = self.files[path]["uses"][index]
        here = (root, self.join(base, use[2]))
        result = self.resolve(here, parts, path, use[3], None, seen | {key})
        self.cache[key] = result
        return result

    def resolve(
        self, here: tuple[str, str], parts: list[str], path: str, around: str, held: object,
        seen: frozenset = frozenset(), at: int | None = None,
    ) -> Found:
        """What the path `parts` names, read in the module `here` of the file `path`, inside the functions
        `around` and the impl or trait `held`, at the token `at` (None for a `use`, which no `let` hides)."""
        root, inside = here
        if not parts:
            return NOTHING
        first, rest = parts[0], parts[1:]
        if first == "crate":
            current: Found = ({("mod", (root, "")): TO}, (ALONE, None), frozenset())
        elif first == "self":
            current = ({("mod", here): TO}, (ALONE, None), frozenset())
        elif first == "super":
            up = inside.split("::")[:-1] if inside else []
            while rest and rest[0] == "super":
                up, rest = up[:-1], rest[1:]
            current = ({("mod", (root, "::".join(up))): TO}, (ALONE, None), frozenset())
        elif first == "Self":
            current = self.itself(path, held)
        else:
            current = self.plain(here, first, path, around, seen, at, value=not rest)
            if not current[0] and current[1][0] == LOCAL and rest:
                if first in self.depends:
                    return {}, (OUTSIDE, first), frozenset()
                # A path through no name this tree binds: a type's argument, `T::name`, whose type is not read.
                return self.anything(rest[-1], "the type before it is not read") if len(rest) == 1 else (
                    {}, (OUTSIDE, first), frozenset())
        for part in rest:
            if not current[0]:
                return current
            current = self.member(current, part, seen)
        return current

    def plain(
        self, here: tuple[str, str], name: str, path: str, around: str, seen: frozenset, at: int | None,
        value: bool = True,
    ) -> Found:
        """A name with no path before it: what the functions around it bind, nearest first, in the blocks around
        the token `at`, and, for a `value` (a path's first name is none), a `let` or an argument seen there; then the
        module; then a crate of the workspace by the name its manifest gives it; else nothing this tree binds."""
        parts = around.split(".") if around else []
        facts = self.files[path]

        def seen_here(block: list[int] | None) -> bool:
            return at is None or block is None or block[0] <= at <= block[1]

        for count in range(len(parts), 0, -1):
            chain = ".".join(parts[:count])
            entries = [
                entry
                for entry in self.inner.get((path, here[1], chain), {}).get(name, [])
                if entry[0] == "mod" or seen_here(facts["defs" if entry[0] == "def" else "uses"][entry[2]][-1])
            ]
            if entries:
                return self.entries(entries, seen)
            ways = []
            for _, index in self.inner_globs.get((path, here[1], chain), []):
                if seen_here(facts["uses"][index][-1]):
                    source = self.resolve_use(path, index, facts["uses"][index][1], seen)
                    ways += [self.lookup(target[1], name, seen) for target in source[0] if target[0] == "mod"]
            ways = [way for way in ways if way[0]]
            if ways:
                return joined(ways)
            spans = facts["bound"].get(chain, {}).get(name, [])
            if value and at is not None and any(start < at <= end for start, end in spans):
                return {}, (LOCAL, "bound"), frozenset()
        result = self.lookup(here, name, seen)
        if result[0] or result[1][0] != LOCAL:
            return result
        crates = self.crates.get(self.manifest_of.get(here[0], ""), self.libs)
        if name in crates and crates[name] != here[0]:
            return {("mod", (crates[name], "")): TO}, (ALONE, None), frozenset()
        if name in self.depends:
            return {}, (OUTSIDE, name), frozenset()
        return NOTHING

    def itself(self, path: str, held: object) -> Found:
        """What `Self` is: the type of the impl around it, or the trait."""
        if isinstance(held, int):
            types = self.types_of.get((path, held), [])
            return ({target: TO for target in types}, (ALONE, None), frozenset()) if types else (
                {}, (ALONE, None), frozenset())
        if isinstance(held, str):
            for row_index, row in enumerate(self.files[path]["defs"]):
                if row[0] == held and row[1] == "trait":
                    return {("def", path, row_index): TO}, (ALONE, None), frozenset()
            return {}, (ALONE, None), frozenset()
        return {}, (ALONE, None), frozenset()

    def member(self, current: Found, name: str, seen: frozenset) -> Found:
        """What `name` is in each thing `current` may be: a module's item, or a type's or a trait's."""
        targets, _, why = current
        ways: list[Found] = []
        for target, how in targets.items():
            if target[0] == "mod":
                way = self.lookup(target[1], name, seen)
                ways.append(way if way[0] or way[1][0] == OUTSIDE else ({}, (ALONE, None), frozenset()))
            else:
                way = self.associated(target, name)
                if not way[0]:
                    kind = self.files[target[1]]["defs"][target[2]][1]
                    if kind == "enum":
                        way = {}, (OUTSIDE, "an enum's variant"), frozenset()
                    else:
                        way = {}, (ALONE, None), frozenset()
                ways.append(way)
            if how == MAYBE:
                ways[-1] = {item: MAYBE for item in ways[-1][0]}, ways[-1][1], ways[-1][2]
        result = joined(ways)
        return result[0], result[1], result[2] | why

    def items_of(self, path: str, held: object, name: str) -> list[Target]:
        return [
            ("def", path, index)
            for index, row in enumerate(self.files[path]["defs"])
            if row[0] == name and row[6] == held and not row[7]
        ]

    def associated(self, target: Target, name: str) -> Found:
        """A type's item `name`, from each impl of it; or a trait's: for sure its own declaration, and each impl's."""
        _, path, index = target
        kind = self.files[path]["defs"][index][1]
        if kind == "trait":
            own = self.items_of(path, self.files[path]["defs"][index][0], name)
            theirs = [item for at, block in self.trait_impls.get(target, []) for item in self.items_of(at, block, name)]
            mine = {item: TO for item in own}
            mine.update({item: MAYBE for item in theirs})
            why = {"the type it is called on is not read"} if theirs else set()
            return mine, (ALONE, None), frozenset(why)
        items = [item for at, block in self.impls_of.get(target, []) for item in self.items_of(at, block, name)]
        how = TO if len(items) == 1 else MAYBE
        return {item: how for item in items}, (ALONE, None), frozenset()

    def anything(self, name: str, why: str, method: bool = False) -> Found:
        """Every function `name` an impl or a trait holds, none for sure: what a call on a value whose type is not
        read may reach. With `method`, only those that take `self`."""
        items = [
            ("def", path, index)
            for path, facts in self.files.items()
            for index, row in enumerate(facts["defs"])
            if row[0] == name and row[1] == "fn" and row[6] is not None and (row[10] or not method)
        ]
        if not items:
            return {}, (OUTSIDE, "a type outside the workspace"), frozenset()
        return {item: MAYBE for item in items}, (ALONE, None), frozenset({why})

    def traced(self, path: str, word: str, ref: list) -> Found:
        """How one ref of `word` in `path` is traced: the module docstring has the rules."""
        _, kind, prefix, recv, at, _ = ref
        inside, around, held, macro, cfgs = self.files[path]["places"][at]
        root, base = self.module_of[path]
        here = (root, self.join(base, inside))
        if kind == "method":
            result: Found = NOTHING
            if recv and held is not None:
                result = self.member(self.itself(path, held), word, frozenset())
                if not result[0]:
                    result = {}, (ALONE, None), frozenset()
            if not result[0] and not (recv and held is not None):
                result = self.anything(word, "the receiver's type is not read", method=True)
        elif kind == "macro":
            items = [
                ("def", other, index)
                for other, facts in self.files.items()
                for index, row in enumerate(facts["defs"])
                if row[0] == word and row[1] == "macro"
            ]
            how = TO if len(items) == 1 else MAYBE
            result = ({item: how for item in items}, (ALONE, None), frozenset()) if items else (
                {}, (OUTSIDE, "a macro outside the workspace"), frozenset())
        elif prefix == "?":
            result = {}, (ALONE, None), frozenset()
        else:
            parts = [*(prefix.split("::") if prefix else []), word]
            result = self.resolve(here, parts, path, around, held, at=ref[5])
        if macro and result[0]:
            result = unsure(result, f"inside the input of {macro}")
        if result[0] and len(result[0]) > 1:
            conditions = {tuple(self.cfgs_of(t[1], self.files[t[1]]["defs"][t[2]])) for t in result[0] if t[0] == "def"}
            if len(conditions) > 1:
                result = unsure(result, "the definitions are under different cfgs")
        return result

    def globbed(self, path: str, spans: list[range]) -> set[str]:
        """The names each glob `use` of `path` that holds a line of `spans` may bring in: each name the module it
        names binds at its top."""
        found: set[str] = set()
        for index, use in enumerate(self.files.get(path, {}).get("uses", [])):
            if use[0] == "*" and any(use[5] < span.stop and span.start <= use[6] for span in spans if span):
                for target in self.resolve_use(path, index, use[1], frozenset())[0]:
                    if target[0] == "mod":
                        found |= set(self.scope.get(target[1], {}))
        return found

    # --- the rows for a name

    def names(self) -> list[str]:
        """Every name a Rust file of the tree defines."""
        return sorted({row[0] for facts in self.files.values() for row in facts["defs"]})

    def cfgs_of(self, path: str, row: list) -> list[str]:
        """Each cfg a definition is under: those of the `mod`s that lead to its file, then its own."""
        return [*self.file_cfgs.get(path, []), *row[8]]

    def where(self, path: str, row: list) -> str:
        """Where a definition stands, as its row says it: its impl or trait, its module, the function around it."""
        module = self.label((self.module_of[path][0], self.join(self.module_of[path][1], row[5])))
        held = row[6]
        if isinstance(held, int):
            typed, trait, *_ = self.files[path]["impls"][held]
            said = f"impl {trait} for {typed}" if trait else f"impl {typed}"
            where = f"{said} of module {module}"
        elif isinstance(held, str):
            where = f"trait {held} of module {module}"
        else:
            where = f"module {module}"
        if row[7]:
            where = f"a function of {where}"
        return where + "".join(f", under #[{cfg}]" for cfg in self.cfgs_of(path, row))

    def owner_of(self, path: str, row: list) -> set[str]:
        """The names `OWNER.NAME` may give a definition's owner: the type of its impl, its trait (for the trait's own
        declaration), its module, or the function around it."""
        held = row[6]
        owners: set[str] = set()
        if isinstance(held, int):
            owners.add(self.files[path]["impls"][held][0].rsplit("::", 1)[-1])
        elif isinstance(held, str):
            owners.add(held)
        elif row[7]:
            owners.add(AT_LINE.sub("", row[7].rsplit(".", 1)[-1]))
        else:
            module = self.join(self.module_of[path][1], row[5])
            owners.add(module.rsplit("::", 1)[-1] if module else self.label(self.module_of[path]).rsplit("::", 1)[-1])
        return owners

    def text_of(self, path: str, word: str, ref: list) -> tuple[str, str]:
        """A ref's kind and what stands there, as its row says them; and the function it is in."""
        _, kind, prefix, recv, at, _ = ref
        inside, around, held, _, _ = self.files[path]["places"][at]
        if kind == "method":
            text = f"{'self' if recv else ''}.{word}"
        elif kind == "macro":
            text = f"{word}!"
        elif kind == "use":
            text = f"use {prefix}::{word}" if prefix else f"use {word}"
        else:
            text = f"{prefix}::{word}" if prefix else word
        scope = AT_LINE.sub("", around).replace(".", "::") if around else ""
        if isinstance(held, int) and scope:
            typed = self.files[path]["impls"][held][0].rsplit("::", 1)[-1]
            scope = f"{typed}::{scope}"
        elif isinstance(held, str) and scope:
            scope = f"{held}::{scope}"
        return {"call": "call", "method": "call", "macro": "macro", "use": "import", "path": "use"}[kind], text, scope

    def rows(self, asked: str) -> tuple[list[tuple[int, str, int, str]], dict]:
        """The rows for `asked`, a name or `OWNER.NAME`, in their order; and the counts the last lines give."""
        owner, _, name = asked.rpartition(".")
        places: set[Target] = set()
        every: set[Target] = set()
        # Where each definition stands; a module's as both its `mod` line and the module it makes.
        located: dict[Target, set[tuple[str, int]]] = {}
        kinds: set[str] = set()
        rows: set[tuple[int, str, int, str]] = set()
        for path, facts in self.files.items():
            root, base = self.module_of[path]
            for index, row in enumerate(facts["defs"]):
                if row[0] != name:
                    continue
                these = [("def", path, index)]
                if row[1] == "mod" and row[6] is None and not row[7]:
                    these.append(("mod", (root, self.join(base, row[5], name))))
                every.update(these)
                if owner and owner not in self.owner_of(path, row):
                    continue
                places.update(these)
                kinds.add(row[1])
                for target in these:
                    located.setdefault(target, set()).add((path, row[2]))
                rows.add((0, path, row[2], f"defined in {self.where(path, row)}: {row[9]}"))
        counts = {"defined": len(rows), "outside": Counter(), "other": 0, "local": 0, "sure": 0, "maybe": 0,
                  "alone": 0, "cfg": 0}
        # Every name this one may go by: one a `use` gives it, `use a::name as other`, and one that gives that.
        words = {name}
        grown = True
        while grown:
            grown = False
            for facts in self.files.values():
                for local, parts, *_ in facts["uses"]:
                    if local != "*" and parts and parts[-1] in words and local not in words:
                        words.add(local)
                        grown = True
        for path, facts in self.files.items():
            for word in sorted(words):
                for ref in facts["refs"].get(word, []):
                    targets, rest, why = self.traced(path, word, ref)
                    mine = sorted({place for target in targets if target in places for place in located[target]})
                    if targets and not mine:
                        if word == name or targets.keys() & every:
                            counts["other"] += 1
                        continue  # under another word, something that is not this name
                    if not targets:
                        # A call of a name no definition here is left for, or that nothing here binds, is a lead:
                        # a removed definition leaves its callers so, under another name too.
                        if rest[0] == OUTSIDE:
                            # Left for: a definition of the namespace the use is in, a macro's or a function's.
                            spaces = {"macro": {"macro"}, "method": {"fn"}}.get(ref[1], kinds - {"macro", "mod"})
                            if kinds & spaces or ref[1] not in ("method", "call", "macro"):
                                counts["outside"][rest[1]] += 1
                                continue
                        elif rest[0] == LOCAL:
                            if rest[1] is not None or ref[1] not in ("call", "macro"):
                                counts["local"] += 1
                                continue
                    kind, text, scope = self.text_of(path, word, ref)
                    text += f", as `{word}`" if word != name else ""
                    reached = {target: how for target, how in targets.items() if target in places}
                    if mine:
                        # For sure when it reaches one definition of this name, for sure, and no other for sure.
                        sure = len(mine) == 1 and all(how == TO for how in reached.values())
                        sure = sure and all(target in places for target, how in targets.items() if how == TO)
                        at = ", ".join(f"{place}:{number}" for place, number in mine)
                        mark = f" -> {at}" if sure else f" -> possibly {at}"
                    else:
                        sure, mark = False, ", by name alone"
                    cfgs = [*self.file_cfgs.get(path, []), *facts["places"][ref[4]][4]]
                    notes = sorted(why) + [f"under #[{cfg}]" for cfg in cfgs]
                    others = {target for target in targets if target not in places}
                    if others and mine:
                        notes.append(f"or {len(others)} other definitions")
                    shown = f" ({'; '.join(notes)})" if notes else ""
                    before = len(rows)
                    rows.add((1, path, ref[0], f"{kind}{f' in {scope}' if scope else ''}: {text}{mark}{shown}"))
                    if len(rows) > before:
                        counts["sure" if sure else "maybe" if mine else "alone"] += 1
                        counts["cfg"] += bool(cfgs)
        return sorted(rows), counts


def rust_answer(asked: str, tree: RustTree, label: str, folder: str = "") -> str:
    """What a lookup of `asked` prints of the Rust files: the tree, the rows, what they cannot show, and the count."""
    rows, counts = tree.rows(asked)
    name = asked.rpartition(".")[2]
    shown = [
        f"{name} {path}:{line} {text}"[:WIDTH]
        for use, path, line, text in rows
        if not use or not folder or path == folder or path.startswith(folder + "/")
    ]
    lines = [
        f"rust names of {label}: `{asked}`, each row `name path:line` and what stands there; `->` the definition it "
        "is for sure, `-> possibly` one it may be",
        *shown[:LIMIT],
    ]
    if len(shown) > LIMIT:
        lines.append(f"the first {LIMIT} of {len(shown)} rows are shown: name a folder, or `OWNER.{name}`, for fewer")
    if len(shown) < len(rows):
        lines.append(f"not under {folder}, so not shown: {len(rows) - len(shown)} rows")
    if counts["defined"] > 1:
        lines.append(f"{counts['defined']} definitions share the name: `OWNER.{name}` keeps to one")
    if counts["defined"] == 0:
        lines.append(f"no Rust file here defines `{asked}`: a row is a call of the name, which may be of anything")
    if counts["other"]:
        lines.append(f"traced to another definition of the name, so not a row: {counts['other']} uses")
    if counts["outside"]:
        by = ", ".join(f"{what} {count}" for what, count in sorted(counts["outside"].items()))
        lines.append(f"traced outside this tree's definitions, so not a row: {by}")
    if counts["local"]:
        local = counts["local"]
        lines.append(f"a function's own variable or argument, or a name of the prelude, so not a row: {local} uses")
    if counts["cfg"]:
        lines.append(f"under a cfg, so not in every build: {counts['cfg']} rows")
    if name in UNNAMED_CALLS:
        lines.append(
            "a call Rust makes where no name is written (`?`, an operator, `{}` in a format, a `for` loop, a "
            f"scope's end) has no row, and `{name}` is a name such a call has"
        )
    lines.append("a doc test, a closure's argument, a field and an enum's variant are not read for names")
    made = Counter()
    hidden = 0
    for facts in tree.files.values():
        made.update(facts["macros"])
        hidden += facts["hidden"]
    if made:
        by = ", ".join(f"{macro} {count}" for macro, count in sorted(made.items()))
        lines.append(f"macros whose expansion is not read, so a call one makes has no row: {by}"[:WIDTH * 2])
    if hidden:
        lines.append(f"a cfg on a statement or an expression, which no row says: {hidden}")
    if tree.unreached:
        alone = ", ".join(tree.unreached)
        lines.append(f"Rust that no crate's root reaches by `mod`, read as a crate of its own: {alone}")
    if tree.unparsed:
        lines.append(f"Rust that does not read, so no use inside it has a row: {', '.join(tree.unparsed)}")
    if tree.unread:
        lines.append(f"Rust that could not be read, so no use inside it has a row: {', '.join(tree.unread)}")
    gap = ", and a file above was not read: that is not no caller" if tree.unparsed or tree.unread else ""
    lines.append(
        f"{len(rows)} rows for {asked} in Rust: {counts['defined']} defined, {counts['sure']} for sure, "
        f"{counts['maybe']} possible, {counts['alone']} by name alone{gap}"
    )
    return "\n".join(lines) + "\n"


def labels(files: dict[str, dict | None], unread: list[str], mark: str, rust: RustTree) -> tuple[str, str]:
    """How the rows of the working tree name it: for its Python, and for its Rust, `rust`."""
    python = sum(path.endswith(NAMED) for path in [*files, *unread])
    count = len(rust.files) + len(rust.unparsed) + len(rust.unread)
    return (
        f"the working tree, {python} Python files, hash {mark}",
        f"the working tree, {count} Rust files in {len(rust.roots)} crate roots, hash {mark}",
    )


def lookup(asked: str, folder: str = "", keep: bool = True) -> str:
    """What a lookup of `asked` in the working tree prints. `folder` is a path from the repo root, or nothing.

    The Python rows, then the Rust rows when a Rust file of the tree defines the name."""
    files, unread, others, mark = working(keep)
    tree = RustTree(files, unread)
    python, rust = labels(files, unread, mark, tree)
    text = answer(asked, Tree(files, unread), python, others, folder)
    if asked.rpartition(".")[2] in tree.names():
        text += rust_answer(asked, tree, rust, folder)
    return text


def write_folder(
    tree: Tree, label: str, mark: str, others: list[str], rust: RustTree | None = None, rust_label: str = ""
) -> tuple[Path, int]:
    """Write the rows of every name the tree defines, a file a name, and return the folder and how many names.

    The folder is named by `mark`, which is its tree's, so one made for a tree is found again and not written
    twice. Two names that differ by case alone share their rows in each one's file, since some file systems
    hold one file for both. A name no file can have has none: one Windows keeps for a device, or one too
    long. The folder's INDEX lists the names and says which those are, and which Python files were not
    read, since a name one of those defines is not listed. A file that could not be written for another
    reason is named there too, and the folder is then written again the next time it is asked for. With
    `rust`, a name a Rust file defines has its Rust rows too, under `rust_label`: after the Python rows when a
    Python file defines it as well.
    """
    folder = ROOT / FOLDER / mark
    python = set(tree.names())
    written = set(rust.names()) if rust else set()
    names = sorted(python | written)
    which = "a Python or a Rust file" if rust else "a Python file"
    try:
        # One written before Rust was read, or without it, says so on its first line: it is written again.
        index = (folder / INDEX).read_text(encoding="utf-8")
        if FAILED not in index and f" names {which} defines," in index.partition("\n")[0]:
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
        text = "".join(
            (answer(each, tree, label, others) if each in python else "")
            + (rust_answer(each, rust, rust_label) if rust and each in written else "")
            for each in alike[name.lower()]
        )
        try:
            (folder / f"{name}.txt").write_text(text, encoding="utf-8")
        except OSError:
            failed.append(name)
    head = [f"names of {label}: {len(names)} names {which} defines, each with a file `NAME.txt` beside this one"]
    if without:
        head.append(f"no file, since none of its name can be written: {', '.join(without)}")
    if failed:
        head.append(f"{FAILED}{', '.join(failed)}")
    unseen = [*tree.unparsed, *tree.unread]
    if unseen:
        head.append(f"Python that was not read, so a name it defines is not listed: {', '.join(unseen)}")
    unseen = [*rust.unparsed, *rust.unread] if rust else []
    if unseen:
        head.append(f"Rust that was not read, so a name it defines is not listed: {', '.join(unseen)}")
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
        tree = RustTree(files, unread)
        python, rust = labels(files, unread, mark, tree)
        folder, count = write_folder(Tree(files, unread), python, mark, others, tree, rust)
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
