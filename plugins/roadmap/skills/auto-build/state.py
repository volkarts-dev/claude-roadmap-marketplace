#!/usr/bin/env python3
"""The state of /roadmap:auto-build: one branch, one git worktree and one state per todo.

A todo is built on the branch roadmap/<slug> in the worktree
<root>/.claude/worktrees/roadmap-<slug>; its state is <worktree>/.build/state.json. Only the
session that holds the todo (its owner) changes that state, each change one locked
read-modify-write. Sessions share only the roadmap on the base branch in the main checkout
<root>, git itself, and the claim and land locks in the shared git dir.

  state.py whoami                          this session: id, Claude process, host
  state.py init                            keep /.build/ and /.claude/worktrees/ out of git status
  state.py show [--all]                    every roadmap worktree with its plans and flags, every
                                           roadmap branch, this session's steps
  state.py get TODO [KEY]                  print the todo's state as JSON: all of it, the step
                                           whose id is KEY, else the field KEY (null if absent)
  state.py claim TODO [--roadmap ROADMAP] PLAN... [--take-over]
                                           hold a todo; creates its branch and worktree when
                                           missing; adds the PLANs its state lacks after its
                                           plans; the last line is `worktree PATH`; refused
                                           (exit 2) when that worktree's state has plans and
                                           none of them is a PLAN: it builds another todo, and
                                           when its branch exists without a worktree with
                                           commits not in the base (--take-over reuses it);
                                           ROADMAP: a leading @ is dropped; default:
                                           docs/roadmap.md in the main checkout
  state.py adopt                           take back the todos of this process's earlier
                                           conversations
  state.py release TODO [--keep]           give a todo up; its worktree and branch go when the
                                           branch is in its base, every step is dropped or
                                           landed, and the worktree has no uncommitted change
                                           and no untracked file; --keep works from inside it
  state.py set TODO ID KEY=TEXT KEY:=JSON ...
                                           change fields of one step
  state.py edit TODO <<'EOF' ... EOF       run Python on the todo's state `s` (see cmd_edit)
  state.py commit TODO [-m MESSAGE] -- FILE...
                                           git add -A + git commit of exactly FILE... in the
                                           todo's worktree; message from stdin without -m; a
                                           moved or removed file: name its old path too
  state.py commit --main [--changed] [--base BRANCH] [-m MESSAGE] -- FILE...
                                           the same in the main checkout; --changed: only the
                                           FILEs with changes (`nothing to commit` when none
                                           has); --base: refused unless BRANCH is checked out
  state.py update TODO                     merge the base into the todo's branch
  state.py update TODO --continue -- FILE...
                                           finish that merge once FILE... are resolved
  state.py update TODO --abort             give that merge up
  state.py land TODO [--plan PLAN] [-m SUBJECT]
                                           merge the todo's branch into its base in the main
                                           checkout; subject from stdin without -m; lands the
                                           finished steps without `landed`, with --plan only
                                           those of PLAN (see cmd_land)

release, set, edit, commit TODO, update and land work only on a todo this session holds; get
reads any todo's state, held or not. A step with `landed` is finished for good: set and edit
change nothing of it, and set `landed` nowhere. An update that brings new code into the
branch (fast-forward, merged, --continue) removes land_review and land_approved from the
todo's state. A fast-forward or merge (--continue too) that brought in planning files only,
every changed file being the todo's roadmap or under its plans directory (`roadmap.py path`),
the plans/ directory beside it or docs/done/ at the repository root (the layout of roadmap
2.0), keeps them and says ` planning files only` after its hash. Conflicts and --abort keep them. A commit takes only paths on disk or tracked; one that
fails puts the index entries of its files back as they were.

Exit status: 0 done, 1 error or usage error (nothing changed), 2 a claim is refused, 3 a merge
is needed (base moved) or has conflicts.
"""

import argparse
import collections
import contextlib
import copy
import datetime
import fcntl
import json
import os
import posixpath
import re
import socket
import subprocess
import sys
import tempfile
import time

FINISHED = {"done", "approved", "dropped"}
PROCESS_FIELDS = ("pid", "start", "host")
FIXED = ("version", "todo", "branch", "base", "owner")  # what `set` and `edit` can't change
LANDED = "landed"  # set by `land` only, on the state and on each step it landed: its commit
LAND_MARKS = ("land_review", "land_approved")  # what new code in the branch makes void
LAND_DONE = ("land_review", "land_fixes", "land_approved")  # what a landing uses up
EXCLUDES = ("/.build/", "/.claude/worktrees/")
ROADMAP = "docs/roadmap.md"  # the roadmap when none is named
OLD_DONE_DIR = "docs/done"  # roadmap 2.0's archive of finished specs and plans and its done roadmap
CLAIM_LOCK = "roadmap-claim.lock"  # claim, adopt, release: creating, taking, removing worktrees
LAND_LOCK = "roadmap-land.lock"  # land and commit --main: commits in the main checkout


def fail(message, status=1):
    print(message, file=sys.stderr)
    sys.exit(status)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


@contextlib.contextmanager
def flock(path):
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


# --- the session ----------------------------------------------------------------------


def proc_stat(pid):
    """The fields of /proc/<pid>/stat after the command name, or None."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            data = f.read()
    except OSError:
        return None
    return data[data.rindex(")") + 2 :].split()


def proc_start(pid):
    fields = proc_stat(pid)
    return int(fields[19]) if fields else None  # field 22: start time


def proc_name(pid):
    try:
        with open(f"/proc/{pid}/comm") as f:
            return f.read().strip()
    except OSError:
        return ""


def claude_pid():
    env = os.environ.get("CLAUDE_PID", "")
    if env.isdigit() and proc_start(int(env)) is not None:
        return int(env)
    pid = os.getppid()
    while pid > 1:
        if proc_name(pid) == "claude":
            return pid
        fields = proc_stat(pid)
        pid = int(fields[1]) if fields else 0
    fail("can't find the Claude Code process: set CLAUDE_PID")


def whoami():
    pid = claude_pid()
    start = proc_start(pid)
    session = os.environ.get("CLAUDE_CODE_SESSION_ID") or f"process-{pid}-{start}"
    return {"session": session, "pid": pid, "start": start, "host": socket.gethostname()}


def holder(owner, me):
    """free (no owner); mine; live (another running session here); foreign (another host:
    can't be checked); earlier (an earlier conversation of this process); stale (process
    gone)."""
    if not owner:
        return "free"
    if owner.get("session") == me["session"]:
        return "mine"
    if owner.get("host") != me["host"]:
        return "foreign"
    if owner.get("pid") == me["pid"] and owner.get("start") == me["start"]:
        return "earlier"
    start = owner.get("start")
    if start is not None and owner.get("pid") and proc_start(owner["pid"]) == start:
        return "live"
    return "stale"


def who(owner):
    owner = owner or {}
    return f"session {owner.get('session')} pid {owner.get('pid')} host {owner.get('host')}"


def new_owner(me):
    return {**me, "since": now()}


def refresh(s, me):
    """A resumed conversation runs in a new process: keep its owner's process current."""
    if s.get("owner") and s["owner"].get("session") == me["session"]:
        for k in PROCESS_FIELDS:
            s["owner"][k] = me[k]


# --- git ------------------------------------------------------------------------------


def git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        fail((r.stderr + r.stdout).strip() or f"git {args[0]} failed")
    return r


def is_ancestor(cwd, a, b):
    r = git(cwd, "merge-base", "--is-ancestor", a, b, check=False)
    if r.returncode > 1:
        fail((r.stderr + r.stdout).strip())
    return r.returncode == 0


def merging(cwd):
    return git(cwd, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode == 0


def dirty(cwd):
    """The uncommitted changes to tracked files, as `git status --porcelain` lines."""
    return git(cwd, "status", "--porcelain", "--untracked-files=no").stdout.splitlines()


def unsaved(cwd):
    """What a worktree must not lose: its uncommitted changes to tracked files and its
    untracked files that are not ignored, said in words; "" when it has none."""
    lines = git(cwd, "status", "--porcelain", "--untracked-files=normal").stdout.splitlines()
    changed = [line[3:] for line in lines if not line.startswith("??")]
    untracked = [line[3:] for line in lines if line.startswith("??")]
    return "; ".join(([f"uncommitted changes: {', '.join(changed)}"] if changed else [])
                     + ([f"untracked files: {', '.join(untracked)}"] if untracked else []))


def unmerged(cwd):
    return git(cwd, "diff", "--name-only", "--diff-filter=U").stdout.splitlines()


def current_branch(cwd):
    r = git(cwd, "symbolic-ref", "--short", "-q", "HEAD", check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def short_head(cwd):
    return git(cwd, "rev-parse", "--short=10", "HEAD").stdout.strip()


def run_retrying(cwd, make_cmds):
    """Run the commands make_cmds() returns, in order, each a list or a (list, stdin text)
    pair; while git's index.lock is held (the user's own git), wait and run them all again.
    git's message on failure, else None."""
    error = ""
    for _ in range(20):
        error = ""
        for cmd in make_cmds():
            cmd, data = cmd if isinstance(cmd, tuple) else (cmd, None)
            r = subprocess.run(cmd, cwd=cwd, input=data, capture_output=True, text=True)
            if r.returncode != 0:
                error = (r.stderr + r.stdout).strip() or f"{' '.join(cmd[:2])} failed"
                break
        if not error:
            return None
        if "index.lock" not in error:
            return error
        time.sleep(3)
    return f"git kept its index locked for a minute: {error}"


def addable(cwd, files):
    """The files `git add` can take: those on disk or in the index. A file gone from both
    (moved by `git mv`, removed by `git rm`) is already staged; its pathspec would make
    `git add` fail, and `git commit -- FILE` takes it from HEAD."""
    keep = []
    for f in files:
        if os.path.lexists(os.path.join(cwd, f)):
            keep.append(f)
            continue
        r = subprocess.run(["git", "ls-files", "--error-unmatch", "--", f], cwd=cwd,
                           capture_output=True, text=True)
        if r.returncode == 0:  # in the index, gone from disk: add -A stages its removal
            keep.append(f)
    return keep


def add_cmds(cwd, files):
    add = addable(cwd, files)
    return [["git", "add", "-A", "--", *add]] if add else []


def tracked(cwd, f):
    """Whether git knows the path f: in the index or in HEAD, a file or a directory."""
    r = subprocess.run(["git", "ls-files", "--error-unmatch", "--", f], cwd=cwd,
                       capture_output=True, text=True)
    if r.returncode == 0:
        return True
    r = subprocess.run(["git", "ls-tree", "--name-only", "HEAD", "--", f], cwd=cwd,
                       capture_output=True, text=True)
    return r.returncode == 0 and bool(r.stdout.strip())


def unknown(cwd, files):
    """Those of files that are neither on disk nor tracked: no commit can take them."""
    return [f for f in files if not os.path.lexists(os.path.join(cwd, f)) and not tracked(cwd, f)]


def with_changes(cwd, files):
    """Those of files that have changes: modified or deleted, staged or not, or untracked and
    not ignored. A directory has changes when a file under it has."""
    out = git(cwd, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all",
              "--", *files).stdout
    paths = [entry[3:] for entry in out.split("\0") if len(entry) > 3]
    keep = []
    for f in files:
        p = posixpath.normpath(f)
        if p == "." or any(q == p or q.startswith(p + "/") for q in paths):
            keep.append(f)
    return keep


def restore_index(cwd, files, entries):
    """Put the index entries of files back to entries (`git ls-files -s -z` of them, taken
    before): drop those added since, rewrite the rest. git's message on failure, else None."""
    now = git(cwd, "ls-files", "-z", "--", *files, check=False).stdout.split("\0")
    before = [e.split("\t", 1)[1] for e in entries.split("\0") if "\t" in e]
    paths = list(dict.fromkeys(p for p in now + before if p))
    if not paths:
        return None
    return run_retrying(cwd, lambda: [
        (["git", "update-index", "-q", "--force-remove", "-z", "--stdin"], "\0".join(paths) + "\0"),
        (["git", "update-index", "-z", "--index-info"], entries)])


def commit_files(cwd, message, files):
    """git add -A + git commit of exactly files in cwd, retried while git's index.lock is
    held; other staged changes stay staged. None when committed; else why not, starting
    `nothing changed: ` once the index entries of files are back as they were."""
    entries = git(cwd, "ls-files", "-s", "-z", "--", *files).stdout
    error = run_retrying(cwd, lambda: add_cmds(cwd, files)
                         + [["git", "commit", "-q", "-m", message, "--", *files]])
    if error is None:
        return None
    left = restore_index(cwd, files, entries)
    if left:
        return f"{error}\nputting the index entries of {', '.join(files)} back failed: {left}"
    return f"nothing changed: {error}"


class Repo:
    """The main checkout `root` and the git dir `common` that all its worktrees share."""

    def __init__(self):
        r = git(None, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False)
        if r.returncode != 0:
            fail("not inside a git repository")
        self.common = r.stdout.strip()
        if os.path.basename(self.common) != ".git":
            fail(f"{self.common}: a bare or unusual repository; roadmap builds need a main"
                 " checkout with a .git directory")
        self.root = os.path.dirname(self.common)

    def lock(self, name):
        return flock(os.path.join(self.common, name))

    def worktrees(self):
        """The linked worktrees on roadmap/ branches: [{path, branch, exists}]."""
        out = git(self.root, "worktree", "list", "--porcelain").stdout
        found = []
        for block in out.strip().split("\n\n")[1:]:  # the first one is the main checkout
            w = {}
            for line in block.splitlines():
                key, _, value = line.partition(" ")
                w[key] = value
            branch = w.get("branch", "")
            if branch.startswith("refs/heads/roadmap/") and w.get("worktree"):
                found.append({"path": w["worktree"], "branch": branch[len("refs/heads/") :],
                              "exists": os.path.isdir(w["worktree"])})
        return found

    def worktree(self, branch):
        return next((w for w in self.worktrees() if w["branch"] == branch), None)

    def branches(self):
        out = git(self.root, "for-each-ref", "--format=%(refname)", "refs/heads/roadmap/").stdout
        return [b[len("refs/heads/") :] for b in out.split()]

    def base(self):
        """The branch checked out in the main checkout: the base of a new worktree."""
        base = current_branch(self.root)
        if base is None:
            fail(f"the main checkout {self.root} has a detached HEAD: check out the branch to"
                 " build on first")
        if base.startswith("roadmap/"):
            fail(f"the main checkout {self.root} has {base} checked out: check out the branch to"
                 " build on first")
        return base


def roadmap_path(root, given):
    """The roadmap's path from the repository root: given, without a leading @ (a typed file
    mention); without one, ROADMAP when the main checkout root has it, else None."""
    if given is not None:
        return given[1:] if given.startswith("@") else given
    return ROADMAP if os.path.isfile(os.path.join(root, ROADMAP)) else None


def slug_of(todo):
    slug = re.sub(r"[^A-Za-z0-9._-]", "-", todo)
    r = subprocess.run(["git", "check-ref-format", f"refs/heads/roadmap/{slug}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        fail(f"can't name a branch after the todo {todo!r}")
    return slug


def exclude(repo):
    """Add EXCLUDES to <common>/info/exclude, so that neither shows in the git status of
    the main checkout or of any worktree. (path, the lines it added)."""
    path = os.path.join(repo.common, "info", "exclude")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "rb") as f:
            text = f.read()
    except FileNotFoundError:
        text = b""
    have = {line.strip() for line in text.splitlines()}
    missing = [x for x in EXCLUDES if x.encode() not in have]
    if missing:
        with open(path, "ab") as f:
            if text and not text.endswith(b"\n"):
                f.write(b"\n")
            f.write("".join(x + "\n" for x in missing).encode())
    return path, missing


# --- the state of a todo --------------------------------------------------------------


class Store:
    def __init__(self, worktree, todo=None):
        self.worktree = worktree
        self.todo = todo
        self.dir = os.path.join(worktree, ".build")
        self.path = os.path.join(self.dir, "state.json")

    def lock(self, name="state.lock"):
        os.makedirs(self.dir, exist_ok=True)
        return flock(os.path.join(self.dir, name))

    def read(self):
        """(state, None), or (None, why it can't be read)."""
        try:
            with open(self.path, encoding="utf-8") as f:
                s = json.load(f)
        except FileNotFoundError:
            return None, "no state file"
        except (OSError, ValueError) as e:
            return None, f"unreadable: {e}"
        if not isinstance(s, dict) or s.get("version") != 2:
            return None, "not a version 2 state"
        s.setdefault("plans", [])
        s.setdefault("ignored", [])
        s.setdefault("steps", [])
        if (not isinstance(s["steps"], list) or not all(isinstance(st, dict) for st in s["steps"])
                or not isinstance(s["plans"], list) or not all(isinstance(p, str) for p in s["plans"])
                or not isinstance(s.get("owner"), (dict, type(None)))
                or not isinstance(s.get("base"), str)):
            return None, "malformed: steps, plans, owner or base"
        return s, None

    def load(self):
        s, why = self.read()
        if s is None:
            fail(f"{self.path}: {why}")
        if self.todo is not None and s.get("todo") != self.todo:
            fail(f"{self.path} is the state of {s.get('todo')}, not of {self.todo}")
        return s

    def save(self, s):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


def todo_store(repo, todo):
    """The store of the todo's worktree; fails when it has none."""
    branch = "roadmap/" + slug_of(todo)
    w = repo.worktree(branch)
    if not w or not w["exists"]:
        fail(f"{todo} has no worktree ({branch} is not checked out in one): claim it first")
    return Store(w["path"], todo)


def fresh_state(todo, roadmap, branch, base, plans, me):
    return {"version": 2, "todo": todo, "roadmap": roadmap, "branch": branch, "base": base,
            "plans": plans, "owner": new_owner(me), "created_at": now(), "synced_at": None,
            "ignored": [], "steps": []}


def reset_running(s):
    reset = []
    for st in s["steps"]:
        if st.get("status") == "running":
            st["status"] = "pending"
            reset.append(str(st.get("id")))
    return reset


def check(before, after):
    """What a `set` or `edit` must not do; [] when the change is allowed."""
    steps = after.get("steps")
    if not isinstance(steps, list) or not all(isinstance(st, dict) for st in steps):
        return ["steps must be a list of objects"]
    errors = []
    for k in FIXED:
        if before.get(k) != after.get(k):
            errors.append("owner can't change: use claim, adopt or release" if k == "owner"
                          else f"{k} can't change")
    if (LANDED in before, before.get(LANDED)) != (LANDED in after, after.get(LANDED)):
        errors.append(f"{LANDED} can't change: only land sets it")
    old = {st.get("id"): st for st in before["steps"]}
    for st in steps:  # a landed step is finished for good
        o = old.get(st.get("id"), {})
        if (LANDED in o, o.get(LANDED)) != (LANDED in st, st.get(LANDED)):
            errors.append(f"step {st.get('id')}: {LANDED} can't change: only land sets it")
        elif LANDED in o and o != st:
            errors.append(f"step {st.get('id')} has landed: it can't change")
    ids = collections.Counter(st.get("id") for st in steps)
    if None in ids:
        errors.append("a step has no id")
    errors += [f"step id {i} occurs {n} times" for i, n in ids.items() if n > 1 and i is not None]
    gone = [st.get("id") for st in before["steps"] if st.get("id") not in ids]
    errors += [f"step {i} was removed: set it to dropped instead" for i in gone]
    return errors


def not_held(s, h):
    return (f"{s.get('todo')} is not held by this session"
            f" ({h}{': ' + who(s['owner']) if s.get('owner') else ''})")


def held(store, me):
    """The todo's state, read under its lock; fails unless this session holds the todo."""
    with store.lock():
        s = store.load()
    h = holder(s.get("owner"), me)
    if h != "mine":
        fail(not_held(s, h))
    return s


def new_code(store):
    """New code came into the todo's branch: a stored code review, and the user's approval to
    land, no longer hold. Removes LAND_MARKS from the state."""
    with store.lock():
        s, _ = store.read()
        if s is None or s.get("todo") != store.todo:  # nothing anyone could read
            return
        if any(k in s for k in LAND_MARKS):
            for k in LAND_MARKS:
                s.pop(k, None)
            store.save(s)


def plans_dir(cwd, roadmap):
    """The roadmap's plans directory, as `roadmap.py path` prints it; None when it can't tell
    or it is the repository root."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roadmap.py")
    r = subprocess.run([sys.executable, script, "path", "--roadmap", roadmap], cwd=cwd,
                       capture_output=True, text=True)
    lines = r.stdout.splitlines()
    return lines[1] if r.returncode == 0 and len(lines) == 3 and lines[1] != "." else None


def planning_only(cwd, s, before):
    """Whether every file the branch's commits since `before` changed is a planning file: the
    todo's roadmap, a file under its plans directory, or under the plans/ directory beside the
    roadmap or docs/done/ at the repository root (the layout of roadmap 2.0)."""
    roadmap = posixpath.normpath(s.get("roadmap") or ROADMAP)
    dirs = [posixpath.join(posixpath.dirname(roadmap), "plans", ""), OLD_DONE_DIR + "/"]
    out = git(cwd, "diff", "--name-only", "--no-renames", "-z", before, "HEAD").stdout
    files = [f for f in out.split("\0") if f]
    if all(f == roadmap or f.startswith(tuple(dirs)) for f in files):
        return True
    plans = plans_dir(cwd, roadmap)
    return plans is not None and all(
        f == roadmap or f.startswith((*dirs, plans + "/")) for f in files)


def brought_in(store, s, before):
    """After a fast-forward or merge into the todo's branch: planning files only keep
    LAND_MARKS (returns the note to print), anything else removes them."""
    if planning_only(store.worktree, s, before):
        return " planning files only"
    new_code(store)
    return ""


def locked_change(store, me, change):
    """Run change(s) under the lock, check it, save it when it changed anything."""
    with store.lock():
        s = store.load()
        h = holder(s.get("owner"), me)
        if h != "mine":
            fail("nothing saved: " + not_held(s, h))
        before = copy.deepcopy(s)
        change(s)
        errors = check(before, s)
        if errors:
            fail("nothing saved:\n  " + "\n  ".join(errors))
        refresh(s, me)
        if s != before:
            store.save(s)
            return True
    return False


# --- commands -------------------------------------------------------------------------


def cmd_whoami(repo, me, args):
    print(f"session {me['session']} pid {me['pid']} start {me['start']} host {me['host']}")


def cmd_init(repo, me, args):
    legacy = os.path.join(repo.root, ".build", "state.json")
    if os.path.exists(legacy):
        try:
            with open(legacy, encoding="utf-8") as f:
                old = json.load(f)
            unfinished = [str(st.get("id")) for st in old.get("steps", [])
                          if st.get("status") not in FINISHED]
        except (OSError, ValueError, AttributeError, TypeError) as e:
            fail(f"can't read {legacy}, the state of a roadmap 1.x build: {e}\n"
                 "Delete it if no roadmap 1.x build uses it.")
        if unfinished:
            n = len(unfinished)
            fail(f"{legacy}: a roadmap 1.x build with {n} unfinished step{'' if n == 1 else 's'}"
                 f" ({', '.join(unfinished[:8])}{', ...' if len(unfinished) > 8 else ''}).\n"
                 "Finish that build with roadmap 1.x, or delete the file to give it up.")
        print(f"{legacy}: a finished roadmap 1.x build, ignored")
    with repo.lock(CLAIM_LOCK):
        path, added = exclude(repo)
    print(f"{path}: added {' '.join(added)}" if added else f"{path}: has {' '.join(EXCLUDES)}")


def cmd_show(repo, me, args):
    print(f"me: session {me['session']} pid {me['pid']} host {me['host']}")
    rows, unreadable, mine, checked_out = [], [], [], set()
    for w in repo.worktrees():
        if not w["exists"]:
            continue
        checked_out.add(w["branch"])
        s, why = Store(w["path"]).read()
        if s is None:
            unreadable.append(f"  {w['path']}  {w['branch']}: {why}")
            continue
        h = holder(s.get("owner"), me)
        owner = s.get("owner") or {}
        done = sum(st.get("status") in FINISHED for st in s["steps"])
        extra = f"  {who(owner)}" if h not in ("mine", "free") else ""
        rows.append(f"  {s.get('todo')}  {h}  since {owner.get('since', '-')}  synced {s.get('synced_at')}"
                    f"  base {s.get('base')}  {done} of {len(s['steps'])} finished  {w['path']}{extra}")
        rows.append(f"    plans: {', '.join(s['plans']) or 'none'}")
        flags = []
        if s.get("unverified_merge") is not None:
            flags.append(f"unverified merge {s['unverified_merge']}")
        if s.get("land_review") is not None:
            flags.append("land review stored")
        if s.get("land_approved") is True:
            flags.append("land approved")
        if s.get(LANDED):
            flags.append(f"landed {s[LANDED]}")
        waiting = [str(st.get("id")) for st in s["steps"] if st.get("status") == "awaiting_review"]
        if waiting:
            flags.append(f"awaiting review {','.join(waiting)}")
        if flags:
            rows.append("    " + "  ".join(flags))
        if h == "mine":
            mine.append(s)
    print("worktrees:" if rows else "worktrees: none")
    for row in rows:
        print(row)
    only = [b for b in repo.branches() if b not in checked_out]
    if only:
        print("branch only (claim recreates its worktree; with commits of its own only with"
              " --take-over):")
        print("\n".join(f"  {b}" for b in only))
    if unreadable:
        print("worktrees without a readable state file:")
        print("\n".join(unreadable))

    print("this session's steps:" if mine else "this session's steps: none")
    for s in mine:
        by_plan = collections.defaultdict(list)
        for st in s["steps"]:
            by_plan[st.get("plan_file")].append(st)
        for p in dict.fromkeys(s["plans"] + list(by_plan)):
            steps = by_plan.get(p, [])
            done = sum(st.get("status") in FINISHED for st in steps)
            print(f"  {s.get('todo')}  {p}: {done} of {len(steps)} finished")
            for st in steps:
                if args.all or st.get("status") not in FINISHED:
                    after = st.get("after")
                    waits = "" if after is None else f"  after {','.join(map(str, after)) or '-'}"
                    print(f"    {st.get('id')}  {st.get('kind')}  {st.get('status')}{waits}  {st.get('title')}")


def cmd_get(repo, me, args):
    """Read only, any holder: the save's atomic replace keeps a read whole without the lock."""
    s = todo_store(repo, args.todo).load()
    if args.key is None:
        value = s
    else:
        value = next((st for st in s["steps"] if st.get("id") == args.key), s.get(args.key))
    print(json.dumps(value, indent=2, ensure_ascii=False))


def take(store, me, args, plans, branch):
    """Claim the todo whose worktree has a state: refuse a worktree that builds another todo
    (none of its plans is given) and a live or foreign owner."""
    with store.lock():
        s = store.load()
        if s["plans"] and not set(s["plans"]) & set(plans):
            fail(f"not claimed: {branch} builds another todo (plans: {', '.join(s['plans'])})", 2)
        h = holder(s.get("owner"), me)
        if h in ("live", "foreign") and not args.take_over:
            fail(f"not claimed: {args.todo} is held by a {h} session: {who(s['owner'])}\n"
                 "Ask the user; claim with --take-over only when they say so.", 2)
        reset = []
        if h != "mine":
            if h != "free":
                print(f"taken from a{'n' if h == 'earlier' else ''} {h} session: {who(s['owner'])}")
            s["owner"] = new_owner(me)
            reset = reset_running(s)
        refresh(s, me)
        # new plans at the end: a plan keeps its place, which the ids of its landing fixes name
        s["plans"] += [p for p in plans if p not in s["plans"]]
        if args.roadmap is not None and args.roadmap != s.get("roadmap"):
            print(f"note: the state was made for the roadmap {s.get('roadmap')}, not {args.roadmap}")
        store.save(s)
    if reset:
        print(f"set to pending (their subagents are gone): {', '.join(reset)}")


def cmd_claim(repo, me, args):
    plans = list(dict.fromkeys(args.plans))
    slug = slug_of(args.todo)
    branch = f"roadmap/{slug}"
    if args.roadmap is not None:
        args.roadmap = roadmap_path(repo.root, args.roadmap)
    roadmap = roadmap_path(repo.root, args.roadmap) or ROADMAP
    with repo.lock(CLAIM_LOCK):
        exclude(repo)
        w = repo.worktree(branch)
        gone = bool(w and not w["exists"])  # its directory is gone
        if gone:
            w = None
        if w:
            path = w["path"]
            store = Store(path, args.todo)
            if os.path.exists(store.path):
                take(store, me, args, plans, branch)
                print(f"claimed {args.todo}: {', '.join(plans)}")
                print(f"worktree {path}")
                return
            base = repo.base()
            print(f"note: {path} had no state: a new one starts")
        else:
            base = repo.base()
            path = os.path.join(repo.root, ".claude", "worktrees", f"roadmap-{slug}")
            known = git(repo.root, "show-ref", "--verify", "-q", f"refs/heads/{branch}", check=False)
            ahead = 0
            if known.returncode == 0:  # left by another build, maybe of a todo since renumbered
                ahead = int(git(repo.root, "rev-list", "--count", f"{base}..{branch}").stdout)
                commits = f"{ahead} commit{'' if ahead == 1 else 's'}"
                if ahead and not args.take_over:
                    fail(f"not claimed: the branch {branch} exists without a worktree, {commits}"
                         f" ahead of {base}", 2)
            if gone:
                git(repo.root, "worktree", "prune")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if ahead:
                git(repo.root, "worktree", "add", "-q", path, branch)
                print(f"note: the branch {branch} existed, {commits} ahead of its merge-base with"
                      f" {base}; its worktree is new, and so is its state")
            elif known.returncode == 0:  # nothing of its own: start it again from the base
                git(repo.root, "worktree", "add", "-q", "-B", branch, path, base)
                print(f"created the branch {branch} from {base} again: it had no commits of its own")
            else:
                git(repo.root, "worktree", "add", "-q", "-b", branch, path, base)
                print(f"created the branch {branch} from {base}")
            store = Store(path, args.todo)
        with store.lock():
            store.save(fresh_state(args.todo, roadmap, branch, base, plans, me))
    print(f"claimed {args.todo}: {', '.join(plans)}")
    print(f"worktree {path}")


def cmd_adopt(repo, me, args):
    adopted = 0
    with repo.lock(CLAIM_LOCK):
        for w in repo.worktrees():
            store = Store(w["path"])
            if not w["exists"] or not os.path.exists(store.path):
                continue
            with store.lock():
                s, _ = store.read()
                if s is None or holder(s.get("owner"), me) != "earlier":
                    continue
                s["owner"]["session"] = me["session"]
                refresh(s, me)
                reset = reset_running(s)
                store.save(s)
            adopted += 1
            print(f"adopted {s.get('todo')} {w['path']}")
            if reset:
                print(f"  set to pending (their subagents are gone): {', '.join(reset)}")
    if not adopted:
        print("adopted: none")


def cmd_release(repo, me, args):
    with repo.lock(CLAIM_LOCK):
        store = todo_store(repo, args.todo)
        path = store.worktree
        with store.lock():
            s = store.load()
            h = holder(s.get("owner"), me)
            if h != "mine":
                fail(not_held(s, h))
            running = [str(st.get("id")) for st in s["steps"] if st.get("status") == "running"]
            if running:
                fail(f"still running: {', '.join(running)}; record their reports first")
            cwd, real = os.path.realpath(os.getcwd()), os.path.realpath(path)
            if not args.keep and (cwd == real or cwd.startswith(real + os.sep)):
                fail(f"the current directory is inside {path}: leave the worktree first")
            branch, base = "roadmap/" + slug_of(args.todo), s.get("base")
            if args.keep:
                why = "--keep"
            elif merging(path):
                why = "a merge is in progress"
            elif unsaved(path):
                why = unsaved(path)
            elif not is_ancestor(repo.root, branch, base):
                why = f"{branch} is not merged into {base}"
            else:  # in the base, maybe only for having no commits of its own: land decides
                left = [str(st.get("id")) for st in s["steps"]
                        if st.get("status") != "dropped" and LANDED not in st]
                why = (f"steps not landed: {', '.join(left[:8])}{', ...' if len(left) > 8 else ''}"
                       if left else None)
            if why:
                s["owner"] = None
                store.save(s)
        if why:
            print(f"kept {path}, its state and the branch {branch}: {why}")
        else:
            git(repo.root, "worktree", "remove", "--force", path)
            git(repo.root, "branch", "-D", branch)  # landed and in its base: checked above
            print(f"removed {path} and the branch {branch} (merged into {base})")
    print(f"released {args.todo}")


def cmd_set(repo, me, args):
    store = todo_store(repo, args.todo)
    fields = {}
    for item in args.fields:
        eq = item.find("=")
        if eq <= 0:
            fail(f"not KEY=TEXT or KEY:=JSON: {item}")
        if item[eq - 1] == ":":
            key = item[: eq - 1]
            try:
                fields[key] = json.loads(item[eq + 1 :])
            except json.JSONDecodeError as e:
                fail(f"{key}: no JSON: {e}")
        else:
            key = item[:eq]
            fields[key] = item[eq + 1 :]
        if not key or key == "id":
            fail(f"can't set {key or 'an empty key'}")

    def change(s):
        st = next((x for x in s["steps"] if x.get("id") == args.id), None)
        if st is None:
            fail(f"no step {args.id}")
        st.update(fields)

    print("saved" if locked_change(store, me, change) else "unchanged")


def cmd_edit(repo, me, args):
    """stdin is Python run with: s (the todo's state), me, now(), json, step(id) (KeyError if
    missing), steps(plan_file=None). Saved when s changed and `check` allows it."""
    store = todo_store(repo, args.todo)
    code = sys.stdin.read()

    def change(s):
        def step(i):
            for st in s["steps"]:
                if st.get("id") == i:
                    return st
            raise KeyError(f"no step {i}")

        def steps(plan_file=None):
            return [st for st in s["steps"] if plan_file is None or st.get("plan_file") == plan_file]

        ns = {"s": s, "me": me, "now": now, "json": json, "step": step, "steps": steps}
        try:
            exec(compile(code, "<edit>", "exec"), ns)
        except SystemExit:
            raise
        except BaseException as e:  # nothing is saved
            fail(f"nothing saved: {type(e).__name__}: {e}")
        if ns["s"] is not s:
            if not isinstance(ns["s"], dict):
                fail("nothing saved: s is no longer a dict")
            s.clear()
            s.update(ns["s"])

    print("saved" if locked_change(store, me, change) else "unchanged")


def cmd_commit(repo, me, args):
    if args.main and args.todo:
        fail("commit --main takes no todo")
    if not args.main and not args.todo:
        fail("name the todo, or commit --main")
    if not args.main and (args.changed or args.base is not None):
        fail("--changed and --base go with commit --main only")
    message = args.message if args.message is not None else sys.stdin.read().strip()
    if not message:
        fail("no commit message")
    if not args.files:
        fail("no files: commit ... -- FILE...")
    store = None
    if args.main:
        cwd, lock = repo.root, repo.lock(LAND_LOCK)
    else:
        me = me or whoami()
        store = todo_store(repo, args.todo)
        cwd, lock = store.worktree, store.lock("git.lock")
    with lock:
        if store:
            held(store, me)
        if args.base is not None:
            current = current_branch(cwd)
            if current != args.base:
                fail(f"the main checkout {cwd} has {current or 'a detached HEAD'} checked out,"
                     f" not {args.base}")
        files = args.files
        if args.changed:
            files = with_changes(cwd, files)
            if not files:
                print("nothing to commit")
                return
        else:
            missing = unknown(cwd, files)
            if missing:
                fail(f"nothing changed: neither on disk nor tracked: {', '.join(missing)}")
        error = commit_files(cwd, message, files)
        if error:
            fail(error)
        print(short_head(cwd))


def cmd_update(repo, me, args):
    store = todo_store(repo, args.todo)
    path = store.worktree
    with store.lock("git.lock"):
        s = held(store, me)
        base = s.get("base")
        if args.abort or args.cont:
            if not merging(path):
                fail("no merge in progress")
            if args.abort:
                git(path, "merge", "--abort")
                print("aborted")
                return
            error = run_retrying(path, lambda: add_cmds(path, args.files))
            if error:
                fail(error)
            left = unmerged(path)
            if left:
                fail("still unmerged:\n" + "\n".join(left))
            out = git(path, "diff", "--cached", "--check", check=False).stdout
            markers = [line for line in out.splitlines() if "leftover conflict marker" in line]
            if markers:
                fail("leftover conflict markers:\n" + "\n".join(markers))
            before = git(path, "rev-parse", "HEAD").stdout.strip()
            error = run_retrying(path, lambda: [["git", "commit", "--no-edit", "-q"]])
            if error:
                fail(error)
            note = brought_in(store, s, before)
            print(f"merged {short_head(path)}{note}")
            return
        if args.files:
            fail("files only go with --continue")
        if merging(path):
            fail("a merge is in progress: finish it with `update --continue -- FILE...`, or"
                 " `update --abort`")
        changed = dirty(path)
        if changed:
            fail("uncommitted changes:\n" + "\n".join(changed))
        if is_ancestor(path, base, "HEAD"):
            print("up to date")
            return
        before = git(path, "rev-parse", "HEAD").stdout.strip()
        if is_ancestor(path, "HEAD", base):
            error = run_retrying(path, lambda: [["git", "merge", "--ff-only", "-q", base]])
            if error:
                fail(error)
            note = brought_in(store, s, before)
            print(f"fast-forward {short_head(path)}{note}")
            return
        error = run_retrying(path, lambda: [["git", "merge", "--no-edit", "-q", base]])
        if error is None:
            note = brought_in(store, s, before)
            print(f"merged {short_head(path)}{note}")
            return
        if not merging(path):  # git refused before it changed anything
            fail(error)
        # land_review and land_approved stay: --continue decides by what the merge brings in
        left = unmerged(path)
        print("conflicts:")
        for f in left:
            print(f)
        if not left:  # no conflicted file: a hook stopped the merge commit
            print(error, file=sys.stderr)
        sys.exit(3)


def first_sentence(text, limit=80):
    """The first sentence of text, on one line and at most limit characters long."""
    text = " ".join(str(text or "").split())
    m = re.match(r"(.*?[.!?])(?:\s|$)", text)
    if m:
        text = m.group(1)
    if len(text) <= limit:
        return text
    cut = text[: limit - 3]
    if text[limit - 3] != " " and " " in cut:  # don't end in half a word
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip() + "..."


def to_land(s, plan=None):
    """The steps the next landing records and marks: the finished ones without `landed`, with
    plan only those of that plan. Unfinished steps belong to the todo's later plans and stay
    as they are, and so do the finished steps of the other plans when plan is given."""
    return [st for st in s["steps"] if LANDED not in st and st.get("status") in FINISHED
            and (plan is None or posixpath.normpath(str(st.get("plan_file"))) == plan)]


def record(s, plan=None):
    """For the merge message of `land`: one line per step it lands (`to_land`), then one per
    fix of the code review before landing (`land_fixes`)."""
    lines = []
    for st in to_land(s, plan):
        line = f"{st.get('id')} {st.get('kind')} {st.get('status')} {st.get('commit') or '-'} {st.get('title') or ''}"
        line = line.rstrip()
        if st.get("auto_approved"):
            line += " (approved automatically)"
        fixes = st.get("fixes")
        if fixes:
            n = len(fixes) if isinstance(fixes, list) else fixes
            line += f" ({n} {'fix' if n == 1 else 'fixes'})"
        lines.append(line)
    land_fixes = s.get("land_fixes")
    for fix in land_fixes if isinstance(land_fixes, list) else []:
        if isinstance(fix, dict):
            line = (f"{fix.get('id')} fix {fix.get('status')} {fix.get('commit') or '-'}"
                    f" {first_sentence(fix.get('summary'))}")
            lines.append(line.rstrip())
    return "\n".join(lines)


def mark_landed(store, ids, commit):
    """After a landing at the base's commit: `landed` on the steps ids and on the state; the
    landing's own land_review, land_fixes and land_approved go."""
    with store.lock():
        s = store.load()
        for st in s["steps"]:
            if st.get("id") in ids and LANDED not in st:
                st[LANDED] = commit
        s[LANDED] = commit
        for k in LAND_DONE:
            s.pop(k, None)
        store.save(s)


def cmd_land(repo, me, args):
    """A todo lands once per finished plan. The merge message records the finished steps
    without `landed` (`to_land`), with --plan only those of that plan, and the `land_fixes`;
    then those steps and the state get `landed`, the merge commit, and land_review, land_fixes
    and land_approved go. When the base has the branch already (`nothing to land`), the same
    with the base's commit."""
    store = todo_store(repo, args.todo)
    path = store.worktree
    plan = posixpath.normpath(args.plan) if args.plan is not None else None
    subject = args.message if args.message is not None else sys.stdin.read().strip()
    if not subject:
        fail("no subject")
    with repo.lock(LAND_LOCK):
        s = held(store, me)
        branch, base = "roadmap/" + slug_of(args.todo), s.get("base")
        known = dict.fromkeys(posixpath.normpath(p) for p in
                              [*s["plans"], *(st.get("plan_file") for st in s["steps"])]
                              if isinstance(p, str))
        if plan is not None and plan not in known:
            fail(f"{args.plan} is no plan of {args.todo} (its plans: {', '.join(known) or 'none'})")
        if merging(path):
            fail(f"{path} has a merge in progress: finish it with `update --continue`, or"
                 " `update --abort`")
        changed = dirty(path)
        if changed:
            fail(f"{path} has uncommitted changes:\n" + "\n".join(changed))
        current = current_branch(repo.root)
        if current != base:
            fail(f"the main checkout {repo.root} has {current or 'a detached HEAD'} checked out,"
                 f" not {base}, the base of {branch}")
        if merging(repo.root):
            fail(f"the main checkout {repo.root} has a merge in progress")
        ids = {st.get("id") for st in to_land(s, plan)}
        if is_ancestor(repo.root, branch, base):
            mark_landed(store, ids, git(repo.root, "rev-parse", "--short=10", base).stdout.strip())
            print(f"nothing to land: {branch} is already merged into {base}")
            return
        if not is_ancestor(repo.root, base, branch):
            fail("base moved: update first", 3)
        steps = record(s, plan)
        fd, msg = tempfile.mkstemp(prefix="roadmap-land-", suffix=".txt", dir=repo.common)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(subject + ("\n\n" + steps if steps else "") + "\n")
            error = run_retrying(repo.root, lambda: [["git", "merge", "--no-ff", "-q", "-F", msg, branch]])
        finally:
            os.unlink(msg)
        if error:
            if merging(repo.root):  # a hook refused the merge commit: undo the merge
                git(repo.root, "merge", "--abort", check=False)
            fail(error)
        landed = short_head(repo.root)
        mark_landed(store, ids, landed)
        print(landed)


class Parser(argparse.ArgumentParser):
    """argparse, but a usage error exits 1: exit status 2 means a refused claim. The
    subparsers are of this class too."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def main():
    argv = sys.argv[1:]
    files = []
    if argv and argv[0] in ("commit", "update") and "--" in argv:
        i = argv.index("--")
        argv, files = argv[:i], argv[i + 1 :]
    p = Parser(prog="state.py", description=__doc__,
               formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("whoami")
    sub.add_parser("init")
    sub.add_parser("show").add_argument("--all", action="store_true")
    c = sub.add_parser("get", usage="state.py get TODO [KEY]")
    c.add_argument("todo")
    c.add_argument("key", nargs="?")
    c = sub.add_parser("claim")
    c.add_argument("todo")
    c.add_argument("plans", nargs="+")
    c.add_argument("--roadmap", help="default " + ROADMAP)
    c.add_argument("--take-over", action="store_true")
    sub.add_parser("adopt")
    c = sub.add_parser("release")
    c.add_argument("todo")
    c.add_argument("--keep", action="store_true")
    c = sub.add_parser("set")
    c.add_argument("todo")
    c.add_argument("id")
    c.add_argument("fields", nargs="+")
    sub.add_parser("edit").add_argument("todo")
    c = sub.add_parser("commit", usage="state.py commit (TODO | --main [--changed] [--base BRANCH])"
                                       " [-m MESSAGE] -- FILE...")
    c.add_argument("todo", nargs="?")
    c.add_argument("--main", action="store_true")
    c.add_argument("--changed", action="store_true")
    c.add_argument("--base")
    c.add_argument("-m", "--message")
    c = sub.add_parser("update", usage="state.py update TODO [--continue -- FILE... | --abort]")
    c.add_argument("todo")
    g = c.add_mutually_exclusive_group()
    g.add_argument("--continue", dest="cont", action="store_true")
    g.add_argument("--abort", action="store_true")
    c = sub.add_parser("land")
    c.add_argument("todo")
    c.add_argument("--plan")
    c.add_argument("-m", "--message")
    args = p.parse_args(argv)
    args.files = files

    me = whoami() if args.command not in ("init", "get", "commit") else None  # commit: cmd_commit
    repo = Repo() if args.command != "whoami" else None
    globals()["cmd_" + args.command](repo, me, args)


if __name__ == "__main__":
    main()
