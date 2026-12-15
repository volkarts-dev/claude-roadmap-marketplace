#!/usr/bin/env python3
"""The roadmap of /roadmap:auto-build: read and change the todos of its TODOs section.

The roadmap is a path from the repository root: --roadmap R (a leading @, as a typed file
mention has, is dropped), else docs/roadmap.md in the main checkout. It is read and changed in
the main checkout only, from any directory of the repository, worktrees included. Its section
headed `TODOs` (any level, any case; it ends at the next heading of the same or a higher
level) holds the todos: top-level items `<n>. [<mark>] <title and links>` with the indented
lines below them, the mark plain or in backticks. Marks: [ ] open, [s] specified, [p] planned,
[r] in review, [x] done. A todo written otherwise (`- [ ] …`, `* …`, `+ …`, `[ ] …`, `<n>. …`
without a box, a 1.x label such as `F57. [ ] …`) is unnumbered: it has no label until `fix`
numbers it; nor has a todo whose number another todo has too. Nothing outside that section is
read, and nothing there is changed but links to files `fix` moves. Links are relative to the
roadmap's directory: one whose text is `spec` is a spec, one whose text is `plan` a plan, one
whose text is `plan ✓` a finished plan (any case); no other link is either. A spec is planned
when a plan link follows it before the next spec link.

Specs and plans live in the plans directory and stay there when they are done. It is taken
from the specs and plans the TODOs section links, leaving out those in the layout of roadmap
2.0 (plans/work/ and plans/done/ beside the roadmap, docs/done/): the nearest directory at or
above a linked file's own that has an old_roadmap.md, the first such link deciding; else the
directory most of them are in, the first on a tie. Without such links it is the directory of
the repository's only old_roadmap.md, else docs/plans. Done todos go to the done roadmap
<plans directory>/old_roadmap.md, marked [x], links relative to its directory: at its end,
or, for a todo under a sub-heading of the TODOs section, after the last line under
`## <that heading>` there (the heading added at the end when missing). A plan of roadmap 2.0 in
docs/done/ or in plans/done/ beside the roadmap is finished until `fix` moves it.

  roadmap.py path [--roadmap R]            the roadmap's path from the repository root, the
                                           plans directory's (`.` for the root) and the done
                                           roadmap's, one per line (read-only; works without
                                           a TODOs section)
  roadmap.py todos [--roadmap R]           the todos as a JSON list: label (null without a
                                           usable one), number (as written, null without),
                                           mark, line, title, specs, plans, done_plans (the
                                           finished ones of plans), problem (null,
                                           unnumbered, duplicate)
  roadmap.py mark TODO r|back [--roadmap R] [--base B]
                                           set [r]; back: [p] when every spec is planned and
                                           a plan is linked, else [s]
  roadmap.py finish TODO [--roadmap R] [--base B] [-- PLAN...]
                                           PLAN... (plans the todo links) are finished: their
                                           links become `plan ✓`; a finished todo (every spec
                                           planned, every plan finished) goes to the done
                                           roadmap, another gets its mark as by `mark back`
  roadmap.py fix [--roadmap R] [--dry-run]
                                           [x] todos to the done roadmap, their labels as
                                           written (`57.`, `F57.`; one without gets a number);
                                           roadmap 2.0's done roadmap, docs/done/<the
                                           roadmap's file name>, into the done roadmap; the
                                           specs and plans the TODOs section or the done
                                           roadmap links outside the plans directory, or in
                                           the layout of roadmap 2.0, into it, and the links
                                           of plans that were in roadmap 2.0's archives made
                                           `plan ✓`; numbering from the done roadmap's highest
                                           + 1 (letters don't count); the label prefix of the
                                           open todos' spec and plan files in the plans
                                           directory renamed to their todo's number;
                                           sub-headings of the TODOs section removed

A file `fix` moves goes to the plans directory: to its path below the directory of roadmap
2.0's layout it is in, else to its name (a name in use there gets the prefix `<label>-`); an
open todo's file directly in such a directory takes its todo's number as its label prefix. One
in a subdirectory of that layout (a split plan) takes that whole top subdirectory along when
every spec and plan the TODOs section links in it moves now. Files a build lists in its plans,
and every file of their todo, stay where they are (`not moved`, `not renamed`).

--roadmap R may also come before the command (`roadmap.py --roadmap R todos`), and in finish
also after `--`. TODO is a todo's label or the path from the repository root of a spec or
plan it links. mark, finish and fix take the lock `state.py land` takes, refuse while a
merge, rebase, cherry-pick or revert is in progress in the main checkout, and commit exactly
the files they changed: the roadmap as a whole file, the done roadmap, the old and new paths
of moved files, the files whose links they fixed. They name no file whose links they fixed; a
file other than these with uncommitted changes keeps its links (`not relinked`). --base B
refuses unless the main checkout has the branch B checked out. A file to move that is missing
on disk keeps only its links changed (`relinked … (no such file)`).

Exit status: 0 done, 1 error or usage error (nothing changed).
"""

import argparse
import collections
import itertools
import json
import os
import posixpath
import re
import subprocess
import sys
import urllib.parse

sys.dont_write_bytecode = True  # importing state.py must leave no __pycache__ beside it
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import state  # noqa: E402
from state import fail, git  # noqa: E402

os.environ["GIT_LITERAL_PATHSPECS"] = "1"  # file names are names, not patterns

LAYOUT = """\
Expected: a section headed `TODOs` (any heading level) whose top-level list items are the
todos, `<n>. [<mark>] <title and links>` with the mark ' ', s, p, r or x, each followed by
its indented lines; ideas belong in a section `Ideas`, which no script reads."""

HEADING = re.compile(r"(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
# 1 the number of `<n>.`; 2 a 1.x label with a section letter, such as `F57.`
ITEM = re.compile(r"(?:(\d{1,9})\.|([A-Za-z]+\d{1,9})\.|[-*+])(?=[ \t]|$)[ \t]*")
BOX = re.compile(r"(`?)\[([ sprxSPRX])\]\1(?=[ \t]|$)[ \t]*")  # 2 the mark; in backticks too
DONE_ITEM = re.compile(r"([A-Za-z]*)(\d{1,9})\.(?=[ \t]|$)")  # 57. or a 1.x label F57.
# [text](target "title") and ![alt](target): 1 the !, 2 the text, 3 the target
LINK = re.compile(r"(!?)\[((?:[^\[\]\n]|\[[^\[\]\n]*\])*)\]\([ \t]*"
                  r"(<[^<>\n]*>|[^\s()<>]*(?:\([^\s()]*\)[^\s()<>]*)*)"
                  r"(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^()\n]*\)))?[ \t]*\)")
URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:|//")
LABEL_PREFIX = re.compile(r"[A-Za-z]*\d+(?=[._-])")  # F59 of F59.5-x.md, 59 of 59-plan.md
DONE_NAME = "old_roadmap.md"  # the done roadmap's file name, in the plans directory
DEFAULT_PLANS = "docs/plans"  # the plans directory when nothing names another
TICKED = "plan ✓"  # the text of a finished plan's link
TICKED_TEXT = re.compile(r"plan ?[✓✔]")  # a finished plan's link text, spaces made one, lower case


# --- files and links ------------------------------------------------------------------


def read_text(root, path):
    """The file's text, line endings kept; None when it is missing, a directory or no UTF-8."""
    try:
        with open(os.path.join(root, path), encoding="utf-8", newline="") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def is_file(root, path):
    full = os.path.join(root, path)
    return os.path.lexists(full) and not os.path.isdir(full)


def repo_path(path, what):
    p = posixpath.normpath(path)
    if p.startswith("/") or p == "." or p == ".." or p.startswith("../"):
        fail(f"{what} {path}: not a path from the repository root")
    return p


def parse_target(raw):
    """(path, fragment, in angle brackets, %-encoded) of a link target."""
    angle = raw.startswith("<") and raw.endswith(">")
    t = raw[1:-1] if angle else raw
    cut = t.find("#")
    path, fragment = (t, "") if cut < 0 else (t[:cut], t[cut:])
    quoted = "%" in path
    return (urllib.parse.unquote(path) if quoted else path), fragment, angle, quoted


def resolve(path, base):
    """The repository path a link's path points to from the directory base, or None for a URL,
    an anchor or a path outside the repository. A path starting with / is from the root."""
    if not path or URL.match(path):
        return None
    p = posixpath.normpath(path[1:] if path.startswith("/") else posixpath.join(base, path))
    if p == "." or p == ".." or p.startswith("../") or p.startswith("/"):
        return None
    return p


def links(text, base):
    """[(link text, repository path, is an image)] of the local links in text, in order."""
    found = []
    for m in LINK.finditer(text):
        path = parse_target(m.group(3))[0]
        p = resolve(path, base)
        if p is not None and not path.endswith("/"):
            found.append((m.group(2), p, bool(m.group(1))))
    return found


def retarget(raw, old_base, new_base, where):
    """The link target raw, written in a file in old_base, rewritten for a file in new_base to
    point where it pointed, or where that file moved (where(old) -> new), from new_base; raw
    when neither the file nor the base moved."""
    path, fragment, angle, quoted = parse_target(raw)
    p = resolve(path, old_base)
    if p is None:
        return raw
    to = where(p)
    if path.startswith("/"):
        if to == p:
            return raw
        new = "/" + to
    else:
        if to == p and new_base == old_base:
            return raw
        new = posixpath.relpath(to, new_base or ".")
    if path.endswith("/") and not new.endswith("/"):
        new += "/"
    if quoted:
        new = urllib.parse.quote(new, safe="/")
    elif re.search(r"[\s()<>]", new):
        angle = True
    new += fragment
    return f"<{new}>" if angle else new


def relink(text, old_base, new_base, where):
    """text with every link target rewritten by retarget."""
    def sub(m):
        raw = m.group(3)
        new = retarget(raw, old_base, new_base, where)
        if new == raw:
            return m.group(0)
        at = m.start(3) - m.start(0)
        return m.group(0)[:at] + new + m.group(0)[at + len(raw) :]
    return LINK.sub(sub, text)


def tick(text, base, paths):
    """text with the text of every `plan` link to one of paths (a link from the directory base)
    made `plan ✓`."""
    if not paths:
        return text

    def sub(m):
        path = parse_target(m.group(3))[0]
        if (m.group(1) or " ".join(m.group(2).split()).lower() != "plan"
                or resolve(path, base) not in paths):
            return m.group(0)
        a, b = m.start(2) - m.start(0), m.end(2) - m.start(0)
        return m.group(0)[:a] + TICKED + m.group(0)[b:]
    return LINK.sub(sub, text)


def title_of(text):
    """A todo's text without its links, and without the separators and brackets they leave."""
    t = LINK.sub("", text)
    t = re.sub(r"\(\s*(?:[,;·|/]\s*)*\)", "", t)
    return " ".join(t.split()).strip(" ,;:·|/-–—")


def kinds_of(lines):
    """Per line: (level, text) of a heading at the start of the line, "fence" in or at a fenced
    code block, else None."""
    out, fence = [], None
    for line in lines:
        body = line.rstrip("\r\n")
        m = FENCE.match(body)
        if fence:
            out.append("fence")
            if (m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence)
                    and not body[m.end() :].strip()):
                fence = None
            continue
        if m:
            fence = m.group(1)
            out.append("fence")
            continue
        h = HEADING.match(body)
        out.append((len(h.group(1)), (h.group(2) or "").strip()) if h else None)
    return out


def done_items(text):
    """[(line index, number, label)] of the done roadmap's todos: top-level `<n>.` items, and
    `F57.` ones of 1.x, whose number is 57 (letters don't count) and label F57."""
    found = []
    for i, (line, kind) in enumerate(zip(text.splitlines(), kinds_of(text.splitlines()))):
        m = DONE_ITEM.match(line)
        if m and kind is None:
            found.append((i, int(m.group(2)), m.group(1) + m.group(2)))
    return found


def number_of(label):
    """The number in a label, letters left out: 57 of `57` and of `F57`."""
    return int(re.search(r"\d+", label).group())


def planned(kinds):
    """Whether every spec link (in the kinds of a todo's links, in order) has a plan link
    after it before the next spec link."""
    waiting = False
    for kind in kinds:
        if kind == "spec" and waiting:
            return False
        waiting = kind == "spec"
    return not waiting


# --- the roadmap ----------------------------------------------------------------------


class Todo:
    def __init__(self, start, body, eol, heading, digits, mark, box_at, rest, lettered, number):
        self.start, self.end = start, start + 1  # its lines: [start, end)
        self.body, self.eol = body, eol  # its first line, without and with the line ending
        self.heading = heading  # the text of the sub-heading of TODOs it is under, or None
        self.digits = digits  # the number of `<n>. [<mark>]`; None when unnumbered
        self.lettered = lettered  # a 1.x label such as F57 (the todo is unnumbered)
        self.number = number  # the number or 1.x label as written, even without a box
        self.mark = mark
        self.box_at = box_at  # where the mark is in body; None without a box
        self.rest = rest  # where the title and links start in body
        self.title = title_of(body[rest:])
        self.links = []  # [(spec or plan, repository path)] in order
        self.ticked = set()  # the plans whose link says `plan ✓`
        self.finished = set()  # the finished plans: ticked, or in an archive of roadmap 2.0
        self.problem = None if digits is not None else "unnumbered"

    @property
    def label(self):
        """The number, when it is one this todo alone has."""
        return self.digits if self.problem is None else None

    def paths(self, kind=None):
        return list(dict.fromkeys(p for k, p in self.links if kind is None or k == kind))

    def line(self, number, mark):
        """The first line as `<number>. [<mark>] <title and links>`, the mark plain."""
        rest = self.body[self.rest :]
        return f"{number}. [{mark}]" + (" " + rest if rest else "") + self.eol

    def marked(self, mark):
        return self.body[: self.box_at] + mark + self.body[self.box_at + 1 :] + self.eol

    def json(self):
        return {"label": self.label, "number": self.number, "mark": self.mark,
                "line": self.start + 1, "title": self.title, "specs": self.paths("spec"),
                "plans": self.paths("plan"),
                "done_plans": [p for p in self.paths("plan") if p in self.finished],
                "problem": self.problem}


def parse_item(body):
    """(digits, mark, where the mark is, where the title starts, 1.x label, number as
    written) of a top-level todo line, or None. Numbered means `<n>. [<mark>]`; `<n>.`
    without a box, and a 1.x label with a section letter (`F57.`), are unnumbered."""
    m = ITEM.match(body)
    pos = m.end() if m else 0
    b = BOX.match(body, pos)
    if not m and not b:
        return None
    lettered = m.group(2) if m else None
    number = (m.group(1) or m.group(2)) if m else None
    if not b:
        return None, " ", None, pos, lettered, number
    digits = m.group(1) if m else None
    return digits, b.group(2).lower(), b.start(2), b.end(), lettered, number


class Roadmap:
    """The roadmap path (default docs/roadmap.md) of the main checkout root: its todos, its
    plans directory and its done roadmap. It fails without a TODOs section, or with several;
    with strict=False it has no todos then."""

    def __init__(self, root, path, strict=True):
        self.root = root
        given = state.roadmap_path(root, path)
        if given is None:
            fail(f"no roadmap {state.ROADMAP} in {root}: name it with --roadmap")
        self.path = repo_path(given, "the roadmap")
        self.dir = posixpath.dirname(self.path)
        # the layout of roadmap 2.0: specs and plans in plans/work/ beside the roadmap, the
        # finished ones in docs/done/, and before 2.0 in plans/done/ beside the roadmap
        self.old_work = posixpath.join(self.dir, "plans", "work")
        self.old_archives = (posixpath.join(self.dir, "plans", "done"), state.OLD_DONE_DIR)
        self.old_dirs = (self.old_work, *self.old_archives)
        self.old_done_roadmap = posixpath.join(state.OLD_DONE_DIR, posixpath.basename(self.path))
        full = os.path.join(root, self.path)
        if not os.path.isfile(full):
            fail(f"no roadmap {self.path} in {root}")
        self.text = read_text(root, self.path)
        if self.text is None:
            fail(f"{full}: can't read it as UTF-8 text")
        self.lines = self.text.splitlines(keepends=True)
        self.parse(strict)
        self.plans = self.plans_dir()
        self.done_roadmap = posixpath.join(self.plans, DONE_NAME)
        self.done_dir = self.plans

    def old(self, p):
        """In the layout of roadmap 2.0."""
        return any(p.startswith(d + "/") for d in self.old_dirs)

    def archived(self, p):
        """In an archive of roadmap 2.0 (docs/done/, plans/done/ beside the roadmap): finished."""
        return any(p.startswith(d + "/") for d in self.old_archives)

    def placed(self, p):
        """In the plans directory, and not in the layout of roadmap 2.0."""
        return (not self.plans or p.startswith(self.plans + "/")) and not self.old(p)

    def split_top(self, p):
        """For a file in a subdirectory of a directory of roadmap 2.0's layout (a split plan),
        that top subdirectory; else None."""
        for d in self.old_dirs:
            if p.startswith(d + "/") and "/" in p[len(d) + 1 :]:
                return posixpath.join(d, p[len(d) + 1 :].split("/", 1)[0])
        return None

    def kind(self, text, p, image):
        """spec, plan, done (a finished plan) or None: what a link to the repository path p
        with this text is."""
        if image or os.path.isdir(os.path.join(self.root, p)):
            return None
        kind = " ".join(text.split()).lower()
        if kind in ("spec", "plan"):
            return kind
        return "done" if TICKED_TEXT.fullmatch(kind) else None

    def plans_dir(self):
        """The plans directory (see the description of this module)."""
        linked = [p for t in self.todos for _, p in t.links if not self.old(p)]
        dirs = list(dict.fromkeys(posixpath.dirname(p) for p in linked))
        for d in dirs:
            while True:
                if is_file(self.root, posixpath.join(d, DONE_NAME)):
                    return d
                if not d:
                    break
                d = posixpath.dirname(d)
        if dirs:
            count = collections.Counter(posixpath.dirname(p) for p in linked)
            return max(dirs, key=count.__getitem__)  # max takes the first on a tie
        out = git(self.root, "ls-files", "-z", "-co", "--exclude-standard").stdout
        found = {f for f in out.split("\0") if posixpath.basename(f) == DONE_NAME
                 and not f.startswith(".claude/worktrees/") and is_file(self.root, f)}
        return posixpath.dirname(found.pop()) if len(found) == 1 else DEFAULT_PLANS

    def parse(self, strict=True):
        kinds = kinds_of(self.lines)
        found = [i for i, k in enumerate(kinds) if isinstance(k, tuple) and k[1].lower() == "todos"]
        self.todos, self.headings = [], []
        problem = None
        if not found:
            problem = f"{self.path} has no TODOs section.\n{LAYOUT}"
        elif len(found) > 1:
            problem = (f"{self.path} has {len(found)} TODOs sections (lines"
                       f" {', '.join(str(i + 1) for i in found)}): keep one.\n{LAYOUT}")
        if problem:
            if strict:
                fail(problem)
            self.start = self.end = None
            return
        self.start = start = found[0]
        level = kinds[start][0]
        self.end = next((i for i in range(start + 1, len(self.lines))
                         if isinstance(kinds[i], tuple) and kinds[i][0] <= level), len(self.lines))
        self.todos, self.headings, cur, heading = [], [], None, None
        for i in range(start + 1, self.end):
            line = self.lines[i]
            body = line.rstrip("\r\n")
            if not body.strip():
                continue  # a blank line belongs to a todo when an indented line follows
            if isinstance(kinds[i], tuple):  # a sub-heading: the todos below are under it
                heading = kinds[i][1]
                self.headings.append((i, heading))
                cur = None
                continue
            if body[0] in " \t":
                if cur:
                    cur.end = i + 1
                continue
            cur = None
            item = parse_item(body) if kinds[i] is None else None
            if item:
                cur = Todo(i, body, line[len(body) :], heading, *item)
                self.todos.append(cur)
        for t in self.todos:
            for i in range(t.start, t.end):
                for text, p, image in links(self.lines[i], self.dir):
                    kind = self.kind(text, p, image)
                    if kind == "done":
                        kind = "plan"
                        t.ticked.add(p)
                    if kind:
                        t.links.append((kind, p))
                    if kind == "plan" and (p in t.ticked or self.archived(p)):
                        t.finished.add(p)
        count = collections.Counter(int(t.digits) for t in self.todos if t.digits is not None)
        for t in self.todos:
            if t.digits is not None and count[int(t.digits)] > 1:
                t.problem = "duplicate"

    def find(self, key):
        """The todo a label or a linked spec's or plan's path names."""
        if re.fullmatch(r"\d+", key):
            hits = [t for t in self.todos if t.digits is not None and int(t.digits) == int(key)]
            what = f"todo {key}"
        else:
            p = posixpath.normpath(os.path.relpath(key, self.root) if os.path.isabs(key) else key)
            hits = [t for t in self.todos if p in t.paths()]
            what = f"todo linking {p}"
        if not hits:
            fail(f"no {what} in the TODOs section of {self.path}")
        if len(hits) > 1:
            fail(f"{len(hits)} todos match {key} (lines {', '.join(str(t.start + 1) for t in hits)}):"
                 " name a spec or plan of the one you mean, or fix the roadmap")
        t = hits[0]
        if t.digits is None:
            fail(f"the todo at line {t.start + 1} of {self.path} has no number: fix the roadmap first")
        if t.problem == "duplicate":
            fail(f"the todo at line {t.start + 1} of {self.path} has the number {t.digits}, which"
                 " another todo has too: fix the roadmap first")
        return t

    def back(self, t):
        kinds = [k for k, _ in t.links]
        return "p" if planned(kinds) and "plan" in kinds else "s"

    def owners(self):
        """{line index: the todo whose lines it is in}."""
        return {i: t for t in self.todos for i in range(t.start, t.end)}


# --- changing it ----------------------------------------------------------------------


class Change:
    """What a command changes, decided in memory first: files moved or renamed (`moves`, old
    -> new, every file of a moved directory too; `dirs`, directories moved whole; those in
    `missing` are not on disk, only their links change; those in `removes` are deleted, their
    links going to their new path all the same), the new contents of files (`writes`, at their
    final paths), the plans whose links become `plan ✓` (`ticks`), the lines it reports and
    commits (`report`) and the lines it only prints (`notes`). `moving` names every file the
    command moves into the plans directory, before the first `move`; `tops` keeps the place
    there of each split plan's directory; `joining` is roadmap 2.0's done roadmap when it joins
    the done roadmap."""

    def __init__(self, rm):
        self.rm = rm
        self.root = rm.root
        self.moves = {}
        self.dirs = {}
        self.missing = set()
        self.removes = set()
        self.writes = {}
        self.ticks = set()
        self.report = []
        self.notes = []
        self.moving = set()
        self.tops = {}
        self.joining = None
        self._index = None

    def where(self, p):
        """Where the repository path p is once the moves are made."""
        if p in self.moves:
            return self.moves[p]
        for d, n in self.dirs.items():
            if p == d or p.startswith(d + "/"):
                return n + p[len(d) :]
        return p

    def changed(self):
        return bool(self.writes or self.moves or self.dirs)

    def taken(self, path):
        """Whether path, a file or a directory, is in use: on disk, in the index, or a target
        of the moves."""
        if self._index is None:
            self._index = set(git(self.root, "ls-files", "-z").stdout.split("\0")) - {""}
        under = path + "/"
        targets = [*self.moves.values(), *self.dirs.values()]
        return (path == self.rm.done_roadmap or os.path.lexists(os.path.join(self.root, path))
                or path in self._index or any(f.startswith(under) for f in self._index)
                or any(x == path or x.startswith(under) for x in targets))

    def names(self, name, label):
        """The paths in the plans directory for name, in the order tried: name,
        `<label>-<name>`, `<label>-2-<name>`, …"""
        yield posixpath.join(self.rm.plans, name)
        for k in itertools.count(1):
            new = f"{label}-{name}" if k == 1 else f"{label}-{k}-{name}"
            yield posixpath.join(self.rm.plans, new)

    def files_in(self, top):
        """The files under the directory top, tracked or untracked and not ignored."""
        out = git(self.root, "ls-files", "-z", "-co", "--exclude-standard", "--", top).stdout
        return [f for f in dict.fromkeys(out.split("\0"))
                if f and os.path.lexists(os.path.join(self.root, f))]

    def place(self, top, label, rels):
        """The directory in the plans directory for the split plan's directory top, the files
        rels (paths inside top) going there now: its name, `<label>-<name>`, …, the first one
        not in use, or in use as the place of top's files moved earlier (the TODOs section
        links a spec or plan in it) without any of rels there."""
        linked = {p for t in self.rm.todos for _, p in t.links}
        for new in self.names(posixpath.basename(top), label):
            if not self.taken(new):
                return new
            if (any(p.startswith(new + "/") for p in linked)
                    and not any(self.taken(posixpath.join(new, r)) for r in rels)):
                return new

    def move(self, old, label, name=None):
        """Move the file old into the plans directory, once, named name (default: its own
        name); a name in use there gets `<label>-`. A file in a subdirectory of a directory of
        roadmap 2.0's layout (a split plan) takes that whole top subdirectory along when every
        spec and plan the TODOs section links in it is in `moving`; else it goes alone, to its
        path inside that directory's place in the plans directory (see `place`)."""
        rm = self.rm
        if self.where(old) != old:
            return
        top = rm.split_top(old)
        if top is not None:
            linked = [p for t in rm.todos for _, p in t.links if rm.split_top(p) == top]
            if all(p in self.moving for p in linked):
                self.move_dir(top, label)
                return
            if top not in self.tops:
                rels = [p[len(top) + 1 :] for p in self.moving if rm.split_top(p) == top]
                self.tops[top] = self.place(top, label, rels)
            new = posixpath.join(self.tops[top], old[len(top) + 1 :])
        else:
            new = next(n for n in self.names(name or posixpath.basename(old), label)
                       if not self.taken(n))
        self.moves[old] = new
        if is_file(self.root, old):
            self.report.append(f"moved {old} -> {new}")
        else:
            self.missing.add(old)
            self.report.append(f"relinked {old} -> {new} (no such file)")

    def move_dir(self, top, label):
        """Move the directory top whole to its place in the plans directory (see `place`), into
        the files of it that went there earlier."""
        on_disk = os.path.isdir(os.path.join(self.root, top))
        files = self.files_in(top) if on_disk else []
        new = self.tops.get(top) or self.place(top, label, [f[len(top) + 1 :] for f in files])
        self.tops[top] = self.dirs[top] = new
        if not on_disk:
            self.report.append(f"relinked {top}/ -> {new}/ (no such directory)")
            return
        for f in files:
            self.moves[f] = new + f[len(top) :]
        self.report.append(f"moved {top}/ -> {new}/")

    def join(self, old):
        """Roadmap 2.0's done roadmap old joins the done roadmap: it moves there, or, when the
        done roadmap exists, its todos go to the done roadmap's end (see `render`)."""
        rm = self.rm
        self.joining = old
        self.moves[old] = rm.done_roadmap
        if is_file(self.root, rm.done_roadmap):
            self.removes.add(old)
            self.report.append(f"merged {old} into {rm.done_roadmap}")
        else:
            self.report.append(f"moved {old} -> {rm.done_roadmap}")

    def rename(self, old, new):
        self.moves[old] = new
        self.report.append(f"renamed {old} -> {new}")

    def write(self, path, old, new):
        if new != old:
            self.writes[path] = new

    def render(self, gone=(), numbers=None, marks=None, flat=False):
        """Fill `writes`: the todos in `gone` [(todo, number)] leave the TODOs section for the
        done roadmap (see `place`); `numbers` {todo: number} and `marks` {todo: mark} rewrite
        first lines; the links to the plans in `ticks` become `plan ✓`; `flat` drops the
        sub-headings of the TODOs section; `joining` joins the done roadmap; links to moved
        files are fixed in the roadmap, the done roadmap, the moved files and the tracked files
        `git grep` finds them in, unless such a file has uncommitted changes."""
        rm, where = self.rm, self.where
        numbers, marks = numbers or {}, marks or {}
        leaving = {t.start: t for t, _ in gone}
        firsts = {t.start: t for t in rm.todos}
        heads = {i for i, _ in rm.headings} if flat else set()
        section, i = [], rm.start + 1
        while i < rm.end:
            t = firsts.get(i)
            if (t is not None and i in leaving) or i in heads:
                section.append(None)
                i = t.end if t is not None else i + 1
                continue
            line = rm.lines[i]
            if t in numbers:
                line = t.line(numbers[t], t.mark)
            elif t in marks:
                line = t.marked(marks[t])
            section.append(relink(tick(line, rm.dir, self.ticks), rm.dir, rm.dir, where))
            i += 1
        kinds = kinds_of(rm.lines)  # outside the TODOs section only links to moved files change
        outside = [line if kinds[k] == "fence" else relink(line, rm.dir, rm.dir, where)
                   for k, line in enumerate(rm.lines)]
        before, after = outside[: rm.start + 1], outside[rm.end :]
        self.write(rm.path, rm.text, "".join(before + tidy(section, after) + after))

        old = read_text(self.root, rm.done_roadmap)
        if old is None and is_file(self.root, rm.done_roadmap):
            fail(f"{rm.done_roadmap}: can't read it as UTF-8 text")
        text = relink(old or "", rm.done_dir, rm.done_dir, where)
        if self.joining:
            joined = read_text(self.root, self.joining)
            if joined is None:
                fail(f"{self.joining}: can't read it as UTF-8 text")
            joined = relink(joined, posixpath.dirname(self.joining), rm.done_dir, where)
            if old is None:
                text = joined
            else:  # its todos after the done roadmap's, without its title
                lines = joined.splitlines(keepends=True)
                first = next((k for k, line in enumerate(lines) if line.strip()), None)
                title = kinds_of(lines)[first] if first is not None else None
                if isinstance(title, tuple) and title[0] == 1:
                    lines = lines[first + 1 :]
                body = "".join(lines).lstrip("\r\n")
                if body.strip():
                    text = (text.rstrip("\r\n") + "\n\n" if text.strip() else "") + body
        if gone:
            if not text.strip():
                text = "# Done\n\n"
            elif not text.endswith("\n"):
                text += "\n"
            for t, number in gone:
                block = []
                for k in range(t.start, t.end):
                    line = t.line(number, "x") if k == t.start else rm.lines[k]
                    line = relink(tick(line, rm.dir, self.ticks), rm.dir, rm.done_dir, where)
                    block.append(line if line.endswith("\n") else line + "\n")
                text = place(text, t.heading, block)
        self.write(rm.done_roadmap, old or "", text)

        for o, n in self.moves.items():
            if o not in self.missing and o != self.joining:
                text = read_text(self.root, o)
                if text is not None:
                    self.write(n, text, relink(text, posixpath.dirname(o), posixpath.dirname(n), where))
        names = sorted({posixpath.basename(o) for o in [*self.moves, *self.dirs]})
        if names:
            r = git(self.root, "grep", "-l", "-I", "-z", "-F", *[a for n in names for a in ("-e", n)],
                    check=False)
            if r.returncode > 1:
                fail((r.stderr + r.stdout).strip() or "git grep failed")
            skip, dirty = {rm.path, rm.done_roadmap, *self.moves}, None
            for f in r.stdout.split("\0"):
                if not f or f in skip or f.startswith(".claude/worktrees/"):
                    continue
                text = read_text(self.root, f)
                if text is None:
                    continue
                base = posixpath.dirname(f)
                new = relink(text, base, base, where)
                if new == text:
                    continue
                if dirty is None:
                    dirty = uncommitted(self.root)
                if f in dirty:  # the user's edits don't go into this commit
                    self.notes.append(f"not relinked {f} (uncommitted changes)")
                    continue
                self.writes[f] = new

    def apply(self, message):
        """Make the changes on disk and commit exactly their files; on any failure undo them,
        the index included, and fail. The commit's short hash."""
        root = self.root
        real = {o: n for o, n in self.moves.items() if o not in self.missing | self.removes}
        paths = list(dict.fromkeys([*real, *real.values(), *self.removes, *self.writes]))
        tracked = set(git(root, "ls-files", "-z", "--", *paths).stdout.split("\0"))
        tracked |= set(git(root, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *paths,
                           check=False).stdout.split("\0"))
        files = [p for p in paths if p in tracked or p in real.values() or p in self.writes]
        index = git(root, "ls-files", "-s", "-z", "--", *paths).stdout
        before = {p: read_bytes(os.path.join(root, p)) for p in paths}
        made, error = [], None
        try:
            for o, n in real.items():
                makedirs(root, posixpath.dirname(n), made)
                os.rename(os.path.join(root, o), os.path.join(root, n))
            for o in self.removes:
                os.remove(os.path.join(root, o))
            for p, text in self.writes.items():
                makedirs(root, posixpath.dirname(p), made)
                with open(os.path.join(root, p), "w", encoding="utf-8", newline="") as f:
                    f.write(text)
            error = state.commit_files(root, message, files)
        except BaseException as e:
            undo(root, real, before, made, paths, index)
            if isinstance(e, Exception):
                fail(f"nothing changed: {type(e).__name__}: {e}")
            raise
        if error:
            undo(root, real, before, made, paths, index)
            fail(error)
        for d in self.dirs:  # what is left of a directory moved whole: empty directories
            for parent, _, _ in sorted(os.walk(os.path.join(root, d)), key=lambda w: -len(w[0])):
                try:
                    os.rmdir(parent)
                except OSError:
                    pass
        for o in [*real, *self.removes]:  # the directories that their last file left
            d = posixpath.dirname(o)
            while d:
                try:
                    os.rmdir(os.path.join(root, d))
                except OSError:
                    break
                d = posixpath.dirname(d)
        return state.short_head(root)


def uncommitted(root):
    """The tracked files with uncommitted changes, staged or not."""
    out = git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=no").stdout
    return {entry[3:] for entry in out.split("\0") if len(entry) > 3}


def place(text, heading, block):
    """The done roadmap's text with the lines of a todo (block) added: at its end; for a todo
    under a heading, after the last line under `## <heading>`, that heading being added at
    the end first when the done roadmap has none."""
    if heading is None:
        return text + "".join(block)
    lines = text.splitlines(keepends=True)
    kinds = kinds_of(lines)
    at = next((i for i, k in enumerate(kinds) if k == (2, heading)), None)
    if at is None:
        gap = "" if not text or text.endswith("\n\n") else "\n"
        return text + gap + f"## {heading}\n\n" + "".join(block)
    end = next((i for i in range(at + 1, len(lines))
                if isinstance(kinds[i], tuple) and kinds[i][0] <= 2), len(lines))
    filled = [i for i in range(at + 1, end) if lines[i].strip()]
    if filled:
        cut = filled[-1] + 1
    else:  # nothing under the heading yet
        cut, block = at + 1, ["\n"] + block
    if cut < len(lines) and lines[cut].strip():  # a heading right after it
        block = block + ["\n"]
    return "".join(lines[:cut] + block + lines[cut:])


def tidy(section, after):
    """The TODOs section's lines, None where a todo left: where one left between two blank
    lines, one of them goes; at the end of the file, the blank line before it goes."""
    out, skip_blank = [], False
    for k, line in enumerate(section):
        if line is None:
            if k + 1 < len(section) and section[k + 1] is None:
                continue
            nxt = next((x for x in section[k + 1 :] if x is not None), None)
            prev_blank = bool(out) and not out[-1].strip()
            if prev_blank and nxt is not None and not nxt.strip():
                skip_blank = True
            elif prev_blank and nxt is None and not after:
                out.pop()
            continue
        if skip_blank:
            skip_blank = False
            if not line.strip():
                continue
        out.append(line)
    return out


def makedirs(root, d, made):
    """Create the directory d (from root) and its missing parents; note those it made."""
    missing = []
    while d and not os.path.isdir(os.path.join(root, d)):
        missing.append(d)
        d = posixpath.dirname(d)
    for m in reversed(missing):
        os.mkdir(os.path.join(root, m))
        made.append(m)


def undo(root, real, before, made, paths, index):
    """Put the files and the index entries of paths back as they were."""
    for o, n in real.items():
        if os.path.lexists(os.path.join(root, n)) and not os.path.lexists(os.path.join(root, o)):
            os.rename(os.path.join(root, n), os.path.join(root, o))
    for p, data in before.items():
        full = os.path.join(root, p)
        if data is None:
            if os.path.lexists(full):
                os.remove(full)
        elif read_bytes(full) != data:
            with open(full, "wb") as f:
                f.write(data)
    for d in reversed(made):
        try:
            os.rmdir(os.path.join(root, d))
        except OSError:
            pass
    subprocess.run(["git", "update-index", "-q", "--force-remove", "--", *paths], cwd=root,
                   capture_output=True)
    subprocess.run(["git", "update-index", "-z", "--index-info"], cwd=root, input=index.encode(),
                   capture_output=True)


# --- commands -------------------------------------------------------------------------


def guard(repo, base=None):
    """Refuse while the main checkout is in the middle of something, or (with base) has
    another branch than base checked out."""
    busy = "a merge" if state.merging(repo.root) else None
    for name, what in (("rebase-merge", "a rebase"), ("rebase-apply", "a rebase or git am"),
                       ("CHERRY_PICK_HEAD", "a cherry-pick"), ("REVERT_HEAD", "a revert")):
        if busy is None and os.path.exists(os.path.join(repo.common, name)):
            busy = what
    if busy:
        fail(f"the main checkout {repo.root} has {busy} in progress: finish it first")
    if base is not None:
        current = state.current_branch(repo.root)
        if current != base:
            fail(f"the main checkout {repo.root} has {current or 'a detached HEAD'} checked out,"
                 f" not {base}")


def cmd_path(repo, args):
    rm = Roadmap(repo.root, args.roadmap, strict=False)
    print(rm.path)
    print(rm.plans or ".")
    print(rm.done_roadmap)


def cmd_todos(repo, args):
    rm = Roadmap(repo.root, args.roadmap)
    print(json.dumps([t.json() for t in rm.todos], indent=2, ensure_ascii=False))


def cmd_mark(repo, args):
    with repo.lock(state.LAND_LOCK):
        guard(repo, args.base)
        rm = Roadmap(repo.root, args.roadmap)
        t = rm.find(args.todo)
        mark = "r" if args.mark == "r" else rm.back(t)
        if t.body[t.box_at] == mark:
            print(f"unchanged {t.label} [{mark}]")
            return
        change = Change(rm)
        change.write(rm.path, rm.text, "".join(
            t.marked(mark) if i == t.start else line for i, line in enumerate(rm.lines)))
        done = change.apply(f"{t.label}: {'in review' if mark == 'r' else 'back to building'}")
    print(f"marked {t.label} [{mark}]")
    print(f"committed {done}")


def cmd_finish(repo, args):
    with repo.lock(state.LAND_LOCK):
        guard(repo, args.base)
        rm = Roadmap(repo.root, args.roadmap)
        t = rm.find(args.todo)
        named = list(dict.fromkeys(repo_path(p, "the plan") for p in args.files))
        plans = t.paths("plan")
        strangers = [p for p in named if p not in plans]
        if strangers:
            fail(f"not a plan of todo {t.label}: {', '.join(strangers)}"
                 f" (its plans: {', '.join(plans) or 'none'})")
        kinds = [k for k, _ in t.links]
        finished = (planned(kinds) and bool(plans)
                    and all(p in t.finished or p in named for p in plans))
        change = Change(rm)
        change.ticks = {p for p in named if p not in t.ticked}
        mark = rm.back(t)
        if finished:
            change.render(gone=[(t, t.digits)])
        else:
            change.render(marks={t: mark} if t.body[t.box_at] != mark else None)
        if not change.changed():
            print(f"unchanged {t.label} [{mark}]")
            return
        subject = "done" if finished else "plan done" if change.ticks else "back to building"
        done = change.apply(f"{t.label}: {subject}")
    for p in named:
        if p in change.ticks:
            print(f"finished {p}")
    print(f"done {t.label}" if finished else f"marked {t.label} [{mark}]")
    print(f"committed {done}")


def renumbered(name, number):
    """The file name with its label prefix (`F59` of `F59.5-x.md`, `59` of `59-plan.md`)
    replaced by number; None when it has none or has that number already."""
    m = LABEL_PREFIX.match(name)
    new = f"{number}{name[m.end() :]}" if m else name
    return new if new != name else None


def cmd_fix(repo, args):
    with repo.lock(state.LAND_LOCK):
        guard(repo)
        rm = Roadmap(repo.root, args.roadmap)
        change = Change(rm)
        old = rm.old_done_roadmap  # (0) roadmap 2.0's done roadmap joins the done roadmap
        joining = old != rm.done_roadmap and is_file(repo.root, old)
        done_roadmaps = [rm.done_roadmap, *([old] if joining else [])]
        texts = {}
        for p in done_roadmaps:
            texts[p] = read_text(repo.root, p)
            if texts[p] is None and is_file(repo.root, p):
                fail(f"{p}: can't read it as UTF-8 text")
        if joining:
            change.join(old)
        top = max((n for p in done_roadmaps for _, n, _ in done_items(texts[p] or "")), default=0)

        gone = []  # (1) [x] todos leave for the done roadmap
        for t in rm.todos:
            if t.mark != "x":
                continue  # the label as written, F57 too; only a todo without one gets a number
            number = t.digits if t.digits is not None else t.lettered or str(top + 1)
            top = max(top, number_of(number))
            gone.append((t, number))
            change.report.append(f"done {number}: {t.title}")
        leaving = {t for t, _ in gone}
        staying = [t for t in rm.todos if t not in leaving]
        numbers = {t: top + 1 + k for k, t in enumerate(staying)}

        # (2) numbering
        branches = set(repo.branches())

        def note(old):
            branch = f"roadmap/{state.slug_of(old)}" if old else None
            return f" (its build {branch} keeps its name)" if branch in branches else ""

        renumber = {}
        for t in staying:
            n = numbers[t]
            if t.digits is None:
                renumber[t] = n
                change.report.append(f"numbered {n}: {t.title}{note(t.lettered)}")
            elif t.digits != str(n):
                renumber[t] = n
                change.report.append(f"renumbered {t.digits} -> {n}{note(t.digits)}")

        # (3) TODOs is one flat list
        for _, text in rm.headings:
            change.report.append(f"removed heading {text}")

        # (4) the specs and plans that the TODOs section and the done roadmap link go to the
        # plans directory, except those of a todo that a build lists in its plans
        building = {}  # plan -> the branch whose build lists it in its plans
        for w in repo.worktrees():
            s = state.Store(w["path"]).read()[0] if w["exists"] else None
            for plan in (s or {}).get("plans", []):
                building.setdefault(plan, w["branch"])
        busy = {t: next((building[p] for p in t.paths() if p in building), None) for t in rm.todos}
        owners, labels = rm.owners(), dict(gone)
        sources = []  # (a line, the directory its links start from, its todo, its label)
        for i in range(rm.start + 1, rm.end):
            t = owners.get(i)
            label = labels.get(t) or (str(numbers[t]) if t in numbers else None)
            sources.append((rm.lines[i], rm.dir, t, label))
        for p in done_roadmaps:
            label, by_line = None, {i: written for i, _, written in done_items(texts[p] or "")}
            for i, line in enumerate((texts[p] or "").splitlines()):
                if i in by_line:
                    label = by_line[i]
                elif line.strip() and line[0] not in " \t":
                    label = None
                sources.append((line, posixpath.dirname(p), None, label))
        wanted, kept, linked = {}, set(), set()  # wanted: file -> (label, new name or None)
        for line, base, t, label in sources:
            for text, p, image in links(line, base):
                if not rm.kind(text, p, image):
                    continue
                linked.add(p)
                if rm.placed(p) or p in wanted or p in kept:
                    continue
                user = building.get(p) or (busy[t] if t is not None else None)
                if user:
                    kept.add(p)
                    change.notes.append(f"not moved {p} (its build {user} uses it)")
                    continue
                name = None
                if t in numbers and rm.split_top(p) is None:
                    name = renumbered(posixpath.basename(p), numbers[t])
                wanted[p] = (label or "old", name)
        change.moving = set(wanted)
        for p, (label, name) in wanted.items():
            change.move(p, label, name)

        # (5) a plan in an archive of roadmap 2.0 is finished: its link says so
        change.ticks = {p for t in staying for p in t.paths("plan")
                        if rm.archived(p) and p not in t.ticked}
        for p in sorted(change.ticks):
            change.report.append(f"finished {change.where(p)}")

        # (6) the label prefix of the open todos' files in the plans directory: their number
        for t in staying:
            for p in t.paths():
                if (posixpath.dirname(p) != rm.plans or change.where(p) != p
                        or not is_file(repo.root, p)):
                    continue
                name = renumbered(posixpath.basename(p), numbers[t])
                if name is None:
                    continue
                new = posixpath.join(rm.plans, name)
                if busy[t]:
                    change.notes.append(f"not renamed {p} (its build {busy[t]} uses it)")
                elif change.taken(new):
                    change.notes.append(f"not renamed {p} ({new} exists)")
                else:
                    change.rename(p, new)

        # (7) what nothing links stays in the layout of roadmap 2.0
        for d in rm.old_dirs:
            left = [f for f in change.files_in(d) if change.where(f) == f and f not in linked]
            if left:
                n = len(left)
                change.notes.append(f"left {n} unlinked file{'' if n == 1 else 's'} in {d}/")

        change.render(gone=gone, numbers=renumber, flat=True)
        if not change.changed():
            for line in change.notes:
                print(line)
            print("nothing to fix")
            return
        for line in change.report + change.notes:
            print(line)
        if args.dry_run:
            return
        done = change.apply("roadmap: fix-roadmap\n\n" + "\n".join(change.report))
    print(f"committed {done}")


def split_files(argv):
    """(the arguments before `--`, the plans after it, the --roadmap values among those) of a
    finish; (argv, [], []) of any other command. The command may follow --roadmap R."""
    i = 0
    while i < len(argv) and (argv[i] == "--roadmap" or argv[i].startswith("--roadmap=")):
        i += 2 if argv[i] == "--roadmap" else 1
    if argv[i : i + 1] != ["finish"] or "--" not in argv[i:]:
        return argv, [], []
    cut = argv.index("--", i)
    files, given, k = [], [], 0
    after = argv[cut + 1 :]
    while k < len(after):
        if after[k] == "--roadmap":
            if k + 1 == len(after):
                fail("--roadmap after -- needs a roadmap")
            given.append(after[k + 1])
            k += 2
            continue
        if after[k].startswith("--roadmap="):
            given.append(after[k][len("--roadmap=") :])
        else:
            files.append(after[k])
        k += 1
    return argv[:cut], files, given


def main():
    argv, files, given = split_files(sys.argv[1:])
    p = state.Parser(prog="roadmap.py", description=__doc__,
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    help_ = "default: " + state.ROADMAP
    p.add_argument("--roadmap", dest="roadmap_first", metavar="ROADMAP", help=help_)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("path")
    c.add_argument("--roadmap", help=help_)
    c = sub.add_parser("todos")
    c.add_argument("--roadmap", help=help_)
    c = sub.add_parser("mark")
    c.add_argument("todo")
    c.add_argument("mark", choices=("r", "back"))
    c.add_argument("--roadmap", help=help_)
    c.add_argument("--base")
    c = sub.add_parser("finish", usage="roadmap.py finish TODO [--roadmap R] [--base B] [-- PLAN...]")
    c.add_argument("todo")
    c.add_argument("--roadmap", help=help_)
    c.add_argument("--base")
    c = sub.add_parser("fix")
    c.add_argument("--roadmap", help=help_)
    c.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    args.files = files
    roadmaps = {state.roadmap_path(None, r): r for r in (args.roadmap_first, args.roadmap, *given)
                if r is not None}
    if len(roadmaps) > 1:
        p.error(f"--roadmap given more than once: {', '.join(roadmaps.values())}")
    args.roadmap = next(iter(roadmaps.values()), None)
    globals()["cmd_" + args.command](state.Repo(), args)


if __name__ == "__main__":
    main()
