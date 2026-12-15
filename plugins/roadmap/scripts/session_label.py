#!/usr/bin/env python3
"""What this Claude session builds, for its title.

Reads the hook's JSON on stdin, finds the main checkout from its working directory (the
part before /.claude/worktrees/, else the nearest directory upwards with a .git directory)
and reads the state of every roadmap worktree, .claude/worktrees/roadmap-*/.build/state.json,
whose owner is its session_id.

  session_label.py title        hook output that sets the session title (SessionStart,
                                UserPromptSubmit); prints nothing when nothing changes

A title this script sets starts with "<repo> build ", then `<todo> · <what>` per held todo:
`starting` (no steps yet), `landing` (the first of its plans with steps not landed is
finished), `review <id>`, the running steps, `stopped` or `done`, the last four counting only
steps without `landed`. A title the user gave is overwritten only while the session holds a
claim.
"""

import glob
import json
import os
import sys

FINISHED = {"done", "approved", "dropped"}


def find_root(cwd):
    d = os.path.abspath(cwd or os.getcwd())
    i = d.find("/.claude/worktrees/")
    if i >= 0:
        return d[:i] or "/"
    while True:
        if os.path.isdir(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def describe(data):
    """(repo, [(todo, its state's steps, its plans)]) of this session."""
    root = find_root(data.get("cwd"))
    session = data.get("session_id")
    if not root or not session:
        return None, []
    pattern = os.path.join(glob.escape(root), ".claude", "worktrees", "roadmap-*", ".build", "state.json")
    out = []
    for path in sorted(glob.glob(pattern)):
        try:
            with open(path, encoding="utf-8") as f:
                s = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(s, dict) or s.get("version") != 2:
            continue
        owner = s.get("owner")
        if not isinstance(owner, dict) or owner.get("session") != session:
            continue
        steps = [x for x in s.get("steps") or [] if isinstance(x, dict)]
        plans = [p for p in s.get("plans") or [] if isinstance(p, str)]
        out.append((s.get("todo", "?"), steps, plans))
    return os.path.basename(root), out


def landing(steps, plans):
    """Whether the todo waits to land: every step of its first plan (in the order of its
    plans) that still has a step without `landed` is finished."""
    left = [x for x in steps if "landed" not in x]
    order = list(dict.fromkeys(plans + [x.get("plan_file") for x in left]))
    first = next((p for p in order if any(x.get("plan_file") == p for x in left)), None)
    return bool(left) and all(x.get("status") in FINISHED for x in left if x.get("plan_file") == first)


def step_text(x, with_title):
    return f"{x.get('id')} {x.get('title', '')}".strip() if with_title else str(x.get("id"))


def title(data):
    repo, claims = describe(data)
    if repo is None:
        return None
    if not claims:
        old = data.get("session_title") or ""
        return f"{repo} build idle" if old.startswith(f"{repo} build ") else None
    parts = []
    for todo, steps, plans in claims:
        left = [x for x in steps if "landed" not in x]  # landed steps are done for good
        running = [x for x in left if x.get("status") == "running"]
        review = [x for x in left if x.get("status") == "awaiting_review"]
        if not steps:
            parts.append(f"{todo} · starting")
        elif landing(steps, plans):
            parts.append(f"{todo} · landing")
        elif review:
            parts.append(f"{todo} · review {review[0].get('id')}")
        elif running:
            one = len(running) == 1
            parts.append(f"{todo} · " + ", ".join(step_text(x, one) for x in running))
        elif any(x.get("status") not in FINISHED for x in left):
            parts.append(f"{todo} · stopped")
        else:
            parts.append(f"{todo} · done")
    return f"{repo} build " + "; ".join(parts)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    if mode == "title":
        t = title(data)
        if t and t != data.get("session_title"):
            event = data.get("hook_event_name") or "UserPromptSubmit"
            print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "sessionTitle": t}},
                             ensure_ascii=False))


if __name__ == "__main__":
    main()
