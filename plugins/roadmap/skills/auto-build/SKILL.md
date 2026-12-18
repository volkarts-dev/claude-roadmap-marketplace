---
name: auto-build
description: Build the roadmap's planned todos, one plan after another. Each todo is built on its own branch in its own git worktree; when every step of a plan is done, the todo is marked [r] while the plan's final review runs, and the plan's work is merged into the base branch once Claude Code's built-in code review has nothing left to fix; the plan's link then reads `plan ✓` (specs and plans stay where they are), and a todo with nothing left to build moves to the done roadmap. Each task goes to a fresh task-builder subagent, up to three at once where the plan's dependencies allow. At every checkpoint a reviewer compares the work with the spec and clear-cut findings are fixed automatically; a checkpoint whose objectives are all automated checks is approved automatically once they pass and the review leaves nothing, the build stops at every other checkpoint until the user approves, resumes from the todo's .build/state.json, and picks up changes to the roadmap and its plans. Several sessions can build at once, each on the todos it claims.
disable-model-invocation: true
argument-hint: "[roadmap file] [todos to build, such as 57 58]"
---

# Build the roadmap

You are the build coordinator. Never implement a task yourself: every task goes to a
fresh `roadmap:task-builder` subagent, so each one starts with a clean context and the base
prompt from this plugin's `agents/task-builder.md`. Your job is to pick the steps that are
ready, delegate them, up to three at once, record the results, have the work of every
checkpoint compared with the spec by a `roadmap:checkpoint-reviewer` and its clear-cut
findings fixed, stop at the checkpoints that need a human or a judgement, and land each plan
whose steps are all done once Claude Code's built-in `code-review` has reviewed its work.
The user sees only what needs a judgement.

Each todo is built on a branch of its own, in a git worktree of its own, one plan after
another, and each plan's work is merged into the base branch when its steps are done (see
"Branches and worktrees" and "Landing a plan"). Other sessions may run this skill at the
same time on the same repository, each on todos of its own, in their own worktrees (see
"Sessions and claims"). This session builds, syncs and changes only the todos it holds.

A todo's `.build/state.json`, in its worktree, is the single source of truth for its steps,
their status and its owner. Read the states through `state.py show` and `state.py get` (see
"The state helper") before you start steps and after each report, because earlier parts of
this conversation may have been compacted and another session may have taken a todo over.

What a step asks for lives in the roadmap and the plans, not in the state: the state keeps
no copy of a step's text. `task-builder` reads a task's text from the plan itself; you read
only a checkpoint's text, to show it to the user, and a plan's dependency statements, to
order its tasks. Sync the step list with the roadmap and the plans (step 2) whenever they
may have changed.

## The state

Each todo has its own state, `.build/state.json` in the todo's worktree:

```json
{
  "version": 2,
  "todo": "57",
  "roadmap": "docs/roadmap.md",
  "branch": "roadmap/57",
  "base": "main",
  "plans": ["docs/plans/57-plan.md"],
  "owner": {"session": "<session id>", "pid": 6, "start": 1234, "host": "<host>",
            "since": "<ISO time>"},
  "created_at": "<ISO time>",
  "synced_at": null,
  "ignored": [],
  "steps": [
    {"id": "57-01", "kind": "task", "plan_file": "docs/plans/57-plan.md",
     "title": "...", "heading": "Task 1: ...", "after": [], "status": "pending"}
  ]
}
```

- `todo`: the build's name, the label the todo had when it was claimed (see "Sessions and
  claims"); `branch` and `base`: see "Branches and worktrees".
- `roadmap`, `plans` and `plan_file`: paths relative to the repository root, the same in the
  main checkout and in the worktree. `plans` are the plans of the todo this build takes (see
  "Reading the steps from the roadmap").
- `owner`: the session that holds the todo (see "Sessions and claims"); `null` when the todo
  was released and its worktree kept.
- `synced_at`: when the last sync of the todo started reading the roadmap and its plans;
  `null` before the first.
- `title`: the task's or checkpoint's name, without "Task <n>:" or "Checkpoint <n>:".
- `heading`: the text of the step's heading in the plan, without the leading `#`s; `null`
  for a step that stands for a whole plan.
- `after`: the ids of the tasks a task waits for, read from its plan (see "Reading the
  dependencies"); `[]` when it waits for none. A checkpoint has none: "Which steps are
  ready" orders it. A task without `after` waits for the step right before it.
- `status`: "pending", "running", "done", "blocked", "failed", "awaiting_review",
  "approved" or "dropped". A step is "dropped" when it left the roadmap or its plan before
  it was finished; it stays in the list for the record and is never built. Up to three
  steps of one session are "running" at once.
- `ignored`: steps and plans the user took out of the list. Each entry has a `plan_file`,
  plus `kind` and `title` when it means one step only. The sync never adds them again.
- A finished step also carries its `summary` and the `commit` that recorded it; a
  checkpoint with fixes, its `fixes` list, each `{"id", "feedback", "status", "summary",
  "notes", "commit"}`, with `"auto": true` for the fix of the automatic review and
  `"reviewed": true` once a review has covered its commit, the id being
  `<checkpoint-id>-fix<n>`, n counting that checkpoint's fixes from 1; a checkpoint approved
  without the user, `"auto_approved": true`. A reviewed checkpoint carries the `review` of
  its last review (see "Checkpoint step"); the sync removes it from an open checkpoint when
  a step before it in its plan is added or reopened (step 2).
- `landed`: on a step, the merge commit of the `state.py land` that landed it; on the state,
  the merge commit of its last `land` (see "Landing a plan"). Only `land` sets them. A step
  with `landed` never changes again: `set` and `edit` refuse it.
- `unverified_merge`: present only while a merge of the base into the todo waits for its
  verification (see "Verifying a merge").
- `land_review` and `land_fixes`: the result of the last code review before a plan lands,
  of the plan's work or of a fix, and the fixes, each `{"id", "feedback", "status",
  "summary", "notes", "commit"}`, with `"auto": true` for the fix of the review's findings
  and `"reviewed": true` once a review has covered its commit, the id being
  `<todo>-<k>-fix<n>`, k the plan's place in `plans` and n counting the fixes of that
  landing from 1; `land_approved`:
  `true` once the user said to land the plan as it is (see "Reviewing a plan"). `state.py land`
  removes all three. `state.py update` removes `land_review` and `land_approved` whenever it
  changes the branch with more than planning files (see "Branches and worktrees"), and the sync
  removes them when it adds or reopens a step of the todo's current plan (step 2): neither
  covers what would land then.

**A step's text** is every section of its plan whose heading text equals `heading`: the
heading line and everything up to the next heading of the same or a higher level. A plan
may give one checkpoint two such sections (an entry in the task list and a detail section);
take both, in plan order. For a step without `heading`, the text is the whole plan.

## The state helper

`state.py` stands for `python3 "${CLAUDE_SKILL_DIR}/state.py"`; it finds the main checkout
and every todo's worktree from any directory of the repository, so a command that names a
todo acts on that todo's state and worktree wherever you run it. Every change to a state goes
through it: it reads, changes and writes the file in one go under a lock. Never write a
`.build/state.json` yourself, and never save a copy of one you read earlier.

- `state.py init`: puts `/.build/` and `/.claude/worktrees/` into the repository's
  `info/exclude`, so they show in no `git status`. It refuses while a state of roadmap 1.x,
  `.build/state.json` in the main checkout, still has open steps: that build is finished
  with roadmap 1.x first, or the file is deleted.
- `state.py show`: this session; every roadmap worktree with its todo, holder, since,
  `synced_at`, base, path and `plans`, and its flags: `unverified merge <id>`, `land review
  stored`, `land approved` and `awaiting review <ids>`; roadmap branches without a
  worktree; then this session's todos with each plan's progress and their open steps with
  what they wait for (`--all` adds the finished steps).
- `state.py get <todo> [<key>]`: prints the todo's state as JSON; with a step id as key,
  that step; with a top-level field, that field (`null` when the state has none).
  Read-only; exit status 1 when the todo has no state. Read what `show` doesn't print with
  it, such as a step's `heading`, `commit`, `review`, `fixes` or `landed`, or the state's
  `landed`, `unverified_merge`, `land_review` or `land_fixes`: never read a
  `.build/state.json` yourself.
- `state.py set <todo> <id> key=text key:=json …`: set fields of one step of the todo, such
  as `status=running` or `auto_approved:=true`.
- `state.py edit <todo> <<'EOF' … EOF`: any other change, as Python run on the todo's state
  `s`, with `step(id)`, `steps(plan_file)`, `me`, `now()` and `json`; saved when it changed.
  Text from a report (a summary, the user's feedback) goes in this way, in the quoted
  heredoc, never in a shell-quoted argument.
- `state.py claim`, `state.py adopt`, `state.py release`: see "Sessions and claims".
- `state.py update`, `state.py land`: see "Branches and worktrees" and "Landing a plan".
- `state.py commit <todo> -- <files> <<'EOF' <message> EOF`: commits exactly these files in
  the todo's worktree; prints the new commit. A moved or removed file is named by its old
  and its new path, whether `git mv` staged it or not. A commit that fails leaves the index
  as it was.
- `state.py commit --main --changed --base <base> -- <files> <<'EOF' <message> EOF`: the
  same in the main checkout, under the lock `land` takes, for the files that have changes,
  untracked ones included; a path that neither exists nor is tracked is skipped. With none
  changed it prints `nothing to commit` and exits with status 0. `--base <base>` refuses
  unless the main checkout has `<base>` checked out. The user's changes to other files
  there, staged or not, stay as they are; a file it names goes in whole, with whatever the
  user changed in it and didn't commit, such as other lines of the roadmap. It runs git in
  the main checkout itself, so it works from inside a worktree too (see "Branches and
  worktrees").

`set`, `edit`, `commit <todo>`, `update`, `land` and `release` work only on a todo this
session holds; `commit --main` names no todo. `set` and `edit` refuse removing a step, a
duplicate step id, any change to a step with `landed`, and any change to `version`, `todo`,
`branch`, `base` and `owner`. Exit status: 0 done; 1 an error, a refusal or a wrong use of the
command, with nothing changed; 2 a claim refused, and nothing else; 3 a merge is needed or has
conflicts.

## The roadmap

The roadmap is a Markdown file named by its path from the repository root (which one: see
step 1). It lives in the main checkout and is changed only there (see "Branches and
worktrees"). This skill reads it through `roadmap.py todos` and changes it only through
`roadmap.py`.

- Its todos are the top-level list items of the section whose heading text is `TODOs`, up
  to the next heading of the same or a higher level: each `<n>. [<mark>] <title and links>`
  with the indented lines below it; a mark in backticks counts too. The section `Ideas`
  lists possible todos: never read, build or change them, nor anything else outside the
  TODOs section.
- A todo's label is its number `<n>`, such as `57`. A todo without a number, or with a
  number another todo has too, has a `problem` and its `label` is `null`: claim none and
  land none, and tell the user in one line to run /roadmap:fix-roadmap, which numbers the
  todos in order. Go by `problem`, and find a todo the user names by its `number`.
- Its mark is `[ ]` open, `[s]` specified, `[p]` planned, `[r]` in review or `[x]` done.
  `[r]` is set when a plan's final review starts ("Landing a plan" step 1), stays while
  that review waits for the user, while its fixes run and until the landed plan is
  finished ("Landing a plan" step 5), and goes then, when a sync gives the plan steps to
  build again (step 2.5), or when the user gives the todo up (see "Sessions and claims").
- A link in a todo's lines whose text is `spec` is a spec, one whose text is `plan` is a
  plan, and one whose text is `plan ✓` is a finished plan; other links, also to files in the
  plans directory, are neither. A plan's spec is the last spec link before it, if any; a
  spec is planned when a plan link, finished or not, follows it before the next spec link.
- Specs and plans are in the plans directory, which `roadmap.py path` names (`docs/plans/`
  unless the roadmap's links lead elsewhere), named after the todo's number, such as
  `57-csv-export.md` and `57-csv-export-plan.md`, and they stay there: /roadmap:fix-roadmap
  renames them when the number changes, but not while the todo has a build. When a plan
  lands, `roadmap.py finish` makes its link `plan ✓`. A plan of roadmap 2.0 in `docs/done/`,
  or in `plans/done/` beside the roadmap, is finished too, until /roadmap:fix-roadmap moves
  it into the plans directory and makes its link `plan ✓`. A todo whose specs are all planned
  and whose plans are all finished is done: its lines leave the TODOs section for the end of
  the done roadmap, `old_roadmap.md` in the plans directory, marked `[x]`.

`roadmap.py` stands for `python3 "${CLAUDE_SKILL_DIR}/roadmap.py"`; pass it `--roadmap
<roadmap>` every time once `roadmap.py path` has found it (step 1), right after the command
name and before any `--`, such as `roadmap.py todos --roadmap <roadmap>` and `roadmap.py finish
--roadmap <roadmap> <plan> --base <base> -- <plan>`. It works from any directory of the
repository, worktrees included, always on the main checkout's roadmap. A command that changes
something takes the lock `land` takes, refuses while a merge, rebase or cherry-pick is in
progress in the main checkout and, with `--base <base>`, while the main checkout has another
branch checked out, and commits exactly the files it changed: the roadmap goes in whole, with
whatever the user changed in it and didn't commit. It changes nothing in the roadmap outside
the TODOs section. Exit status 1 is an error or a refusal, with nothing changed and the reason
on stderr.

- `roadmap.py path`: prints the roadmap's path from the repository root on its first line
  (the one `--roadmap` names, a leading `@` dropped; without it `docs/roadmap.md`), the plans
  directory's on its second and the done roadmap's on its third. Read-only; it works also
  without a TODOs section.
- `roadmap.py todos`: the todos of the TODOs section in line order, as JSON, each with its
  `label` (`null` with a `problem`), `number` (as written, `null` without one), `mark`,
  `line` (its line number), `title`, `specs` and `plans` (paths from the repository root,
  as `plan_file` has them; `plans` finished or not), `done_plans` (the finished ones of
  `plans`) and `problem` (`null`, `unnumbered` or `duplicate`). Read-only.
- `roadmap.py mark <plan> r --base <base>`: marks `[r]` the todo whose lines link the plan.
  `roadmap.py mark <plan> back --base <base>`: gives it back `[p]` when every spec it links
  is planned, else `[s]`. Each commits the roadmap and prints `marked <label> [<mark>]` and
  `committed <hash>`, or only `unchanged <label> [<mark>]`.
- `roadmap.py finish`: see "Landing a plan" step 5.

## Sessions and claims

A session holds a todo when it is the `owner` of the todo's build, which it becomes by claiming
the todo. The build (the todo's state, branch and worktree) is named by the label the todo had
when it was claimed (see "The roadmap"): the state's `todo`, which every `state.py` command
takes as `<todo>`. When /roadmap:fix-roadmap renumbers the roadmap, the line's label changes
and the build keeps its name, and so do the plan files the build uses. So a todo and its build
are matched by their plans: the build's `plans` (`state.py show` lists them) share a file with
the plans the todo's lines link, and that todo is the build's line. A todo that no build
matches has no build yet. Use the build's name in `state.py` commands, and the line's current
label in what you tell the user and in the landing subject. A session claims a todo before it
reads its plans' steps, and a todo is held by at most one session.

`state.py show` names each todo's holder:

- `mine`: this conversation.
- `live`: another running session on this machine. Never build its todos.
- `foreign`: a session on another host (another container sharing the repository), which
  the helper can't check: treat it as live. A container gets a new host name each time it
  starts, so what a session held in it before shows as foreign afterwards: take it over
  only on the user's word (see below).
- `earlier`: an earlier conversation of this Claude process, before a /clear;
  `state.py adopt` takes it back.
- `stale`: its process is gone; any session may claim the todo.
- `free`: released with its worktree kept; any session may claim the todo.

The commands:

- `state.py claim <todo> --roadmap <roadmap> <plan files>…`: for a todo without a branch,
  creates its branch from the base, its worktree and a fresh state owned by this session
  (see "Branches and worktrees"); for a branch without a worktree that has no commits the
  base lacks, its worktree. For a todo this session holds, it adds the plans its `plans`
  lack after them, so that each plan keeps its place there. Its last output line is
  `worktree <absolute path>`. Claim a todo that has a build under the build's name, and one
  without under its label.
- `state.py adopt`: takes back every todo whose holder is `earlier` and prints
  `adopted <todo> <absolute path of its worktree>` for each.
- `state.py release <todo>`: refused while one of the todo's steps is "running", and,
  without `--keep`, while the current directory is inside its worktree. It removes the
  worktree and deletes the branch when the branch is in its base, every step of the todo
  is "dropped" or has `landed`, and the worktree has no uncommitted changes and no
  untracked files; otherwise, or with `--keep`, it keeps both, sets the owner to `null`
  and says why. Then it prints `released <todo>`.

`state.py claim` refuses (exit status 2) a name whose worktree builds a todo with other
plans, printing `not claimed: roadmap/<slug> builds another todo (plans: …)`: that todo had
the label when it was claimed. Claim the todo as `<label>-2` then, or `<label>-3` if that is
refused the same way, and so on.

`state.py claim` also refuses (exit status 2) a branch without a worktree that has commits
its base lacks, printing `not claimed: the branch roadmap/<slug> exists without a worktree,
<n> commits ahead of <base>`, such as a branch left after its worktree was removed by hand.
Ask the user (see "Asking the user"): `Build on it`, which claims again with `--take-over`
and builds on that branch, `Retry`, which claims again once they have deleted the branch,
and `Skip`, which leaves the todo unclaimed.

`state.py claim` also refuses (exit status 2) a todo whose holder is live or foreign. Ask
the user, naming who holds it and since when: `Skip`, which leaves the todo to that session,
recommended for a live holder, and `Take over`, which claims again with `--take-over`: the
task-builders of a live session may still run in the worktree after the take-over and
change files there. Claiming a todo whose holder is earlier, stale or free, or taking one
over, keeps its branch, worktree and state, and sets its "running" steps to "pending";
whatever their subagents changed stays in the worktree for the next one to find. A session
that finds a todo of its own held by another session (taken over) starts, records and
commits nothing more for it (`set`, `edit`, `commit` and `update` refuse for it anyway),
leaves its worktree (`ExitWorktree` with `action: "keep"`) and tells the user.

When the user wants a todo given up unfinished, wait until none of its steps runs and leave
its worktree as above. If its line is `[r]`, `roadmap.py mark <a plan of its line> back
--base <base>`; if that exits 1, tell the user what it said: the line keeps `[r]` until
they change it. Then `state.py release <todo>`: work that has not landed keeps its branch
and worktree, free for the next session that claims the todo; tell the user what it
printed.

## Branches and worktrees

Each todo is built on its own branch, `roadmap/<slug>`, in its own worktree,
`<root>/.claude/worktrees/roadmap-<slug>`:

- `<root>` is the main checkout, the repository's main working tree: the first line of
  `git worktree list`.
- `<slug>` is the build's name with every character outside `[A-Za-z0-9._-]` replaced by
  `-`.
- The base is the branch checked out in the main checkout when the todo's worktree was made,
  usually `main`; the state keeps it in `base`.
- git records the worktree by its path: it works on another host only when that host
  mounts the repository at the same absolute path, or when every host has git 2.48 or later
  and `worktree.useRelativePaths` set.

The session builds one todo at a time: the first, in roadmap order, of the todos it holds.
It works in that todo's worktree (see "Entering a todo"), and so do its task-builders. Once
the session is in a worktree, Claude Code refuses its and its subagents' Bash commands that
run in the main checkout or point git at it (`git -C <root> …`, `cd <root> && …`) and
their edits of files there. So never run git on the main checkout yourself: `state.py` and
`roadmap.py` run git there themselves and work from the worktree. Reading the main
checkout's files, such as with the Read tool or `find`, is not refused. The roadmap is read
and changed only in the main checkout, at `<root>/<roadmap>`. A held todo's
plans are read in its worktree, where the branch changes them (ticked boxes, `Note:`
lines); the plans of a todo not claimed yet, in the main checkout. When a todo is claimed,
tell the user its worktree path in one line: changes to the plan of a todo under build
belong in its worktree.

What landed on the base reaches a todo's branch through `state.py update <todo>`, run while no
subagent of this session runs. It merges the base into the branch, in the todo's worktree, and
prints `up to date`, `fast-forward <hash>` (the branch had no commits of its own) or `merged
<hash>`, the last two followed by `planning files only` when all the merge brought in is the
roadmap and files under its plans directory, or under the `plans/` directory beside it or
under `docs/done/` (the layout of roadmap 2.0), such as what "Committing the planning files"
and `roadmap.py` commit on the base. On conflicts it
prints `conflicts:` and the files, leaves the merge in progress and exits with status 3.
`state.py update <todo> --continue -- <files>` stages these files and finishes the merge; it
refuses while conflicts or conflict markers remain. `state.py update <todo> --abort` gives the
merge up. `up to date` and `fast-forward` need nothing more; conflicts need "Verifying a merge"
before any step starts, and so does `merged` without `planning files only`. Whenever `update`
changes the branch (fast-forward, merged, and `--continue` finishing a merge), it removes the
state's `land_review` and `land_approved`, unless it printed `planning files only`: the code
review still holds for such a merge; conflicts and `--abort` keep them. Exit status 3 with
`conflicts:` and no file means a hook stopped the merge commit: stop (see "Stopping") and show
the user what `update` wrote to stderr.

`update` refuses while tracked files in the worktree have uncommitted changes. Steps that
finished are committed, so these come from the user, such as a change to a plan, or from a step
or fix that was blocked, failed or interrupted. Commit the changes to the todo's plans with
`state.py commit <todo>` and run `update` again. If other files are still changed: when
entering a todo, and in "Landing a plan" step 2 while the state has a `land_review` with
findings (a fix of the code review was interrupted, see "Reviewing a plan" step 3), go on
without the update, since the step or fix that runs again finds them; anywhere else, stop (see
"Stopping") and show the user `git status --short` of the worktree: they commit or discard
those changes.

`update` also refuses while a merge is in progress in the worktree, such as one left by a
conversation that ended between `update` and noting `unverified_merge`. Treat it as an
unverified merge: note it and verify it (see "Verifying a merge"), with the files
`git diff --name-only --diff-filter=U` lists in the worktree as its conflicts.

A todo's plans go into its base one at a time, each when its steps are finished, through
`state.py land` (see "Landing a plan"). Start the build from the main checkout:
`ExitWorktree` returns the session to the directory it started in, and `state.py release`
refuses while the session is inside the worktree it removes.

### Committing the planning files

A todo's worktree has only what is committed: a spec or plan that /roadmap:create-spec or
/roadmap:create-plan wrote in the main checkout, and nobody committed, is not there, and
`update` can't bring it in. So before you claim a todo this session doesn't hold, and before you
run `update` to bring in a plan its worktree lacks, commit the roadmap and every spec and plan
the todo links (`roadmap.py todos`), those of them that changed, on the base: `state.py commit
--main --changed --base <base> -- <roadmap> <files>` with a message such as `<label>: spec and
plan`. `<base>` is the todo's base when it has a build (`state.py show`); before claiming a todo
that has none, leave `--base <base>` out: the claim branches from the branch checked out in the
main checkout. `nothing to commit` means the worktree can get them already. Exit status 1, such
as when the main checkout has another branch than the todo's base checked out: stop (see
"Stopping") and tell the user what it said. An `update` that brings in nothing else prints
`planning files only`.

This commits the whole roadmap file as it is in the main checkout, other lines the user
changed and didn't commit included, as `roadmap.py` does. The user's changes to other files
stay as they are.

### Entering a todo

The session enters a todo when it starts to build it: at the start of a run, after /clear,
and when it moves on to its next todo.

1. The todo's worktree is the path that `state.py claim` printed last, that `state.py adopt`
   printed after the todo, or that `state.py show` lists. Unless `pwd` is already inside it,
   switch the session into it with the `EnterWorktree` tool and that `path`. This skill is
   your instruction to use that tool here.
2. Before anything else, while no subagent of this session runs: if `state.py show` flags
   an unverified merge for the todo, verify that merge again (see "Verifying a merge"),
   with the files `git diff --name-only --diff-filter=U` lists in the worktree as its
   conflicts. Then `state.py update <todo>`. It brings in what landed on the base
   meanwhile, earlier todos of this session included: that is why named todos claimed up
   front still build on each other. Conflicts, and `merged` without `planning files only`,
   need "Verifying a merge"; for a refusal because of uncommitted changes or a merge in
   progress, see "Branches and worktrees".

## Reading the steps from the roadmap

Read the todos with `roadmap.py todos` (see "The roadmap"), and the plan files of this
session's todos, in roadmap order: a held todo's plans in its worktree (see "Branches and
worktrees"), at the paths from the repository root that `todos` prints and `plan_file`
keeps.

- Skip an `[x]` todo and don't read its plans.
- Of any other todo, `[r]` included, take every plan it links, in the order it links them,
  except the finished ones, its `done_plans` in `roadmap.py todos`. These are the plans its
  build takes. A `[p]` todo has a plan for each of its specs; an `[s]` todo
  has plans for its first specs only, and those get built.
- A spec is no plan: it gets no step.
- A todo with no plan left to take has nothing to build.

Read the plans you picked and list the steps:

- Each task a plan defines becomes one step of kind "task", in plan order.
- A plan that defines no tasks becomes exactly one "task" step for the whole plan.
- Each human-review checkpoint becomes a step of kind "checkpoint", where it appears.
- `id`: short, readable and unique within the todo, starting with the build's name in lower
  case, such as "57-03".
- A task the plan already marks complete gets status "done"; such a checkpoint, "approved".
- Leave out everything listed in `ignored`.

A plan's headings are enough to list its steps (`grep -n '^#' <plan>`). Read further only
where you need a step's completion marks or the plan's dependencies.

A todo's plans are built one after another, each landing before the next one starts:

- A plan of the build is **left out** when the user took it out as a whole (an entry for
  it without `kind` and `title` in `ignored`), or when it has steps and every one is
  "dropped". It is neither built nor landed nor finished, and its link stays `plan`.
- **The todo's current plan** is the first plan its build takes that is not left out. It
  is the one built, landed and finished next (see "Landing a plan"); once `finish` has
  made its link `plan ✓`, the build no longer takes it and the next plan is current. A
  plan the worktree doesn't have yet is current too when it comes first: it has no steps
  until `update` brings it in (step 2). A todo without a current plan has nothing left to
  build.

## Reading the dependencies

Tasks of one plan may run at the same time, but only where the plan says so. Find what it
says in each task's dependency line (such as `**Dependencies:** Tasks 1–3`), in its
dependency graph, and in its statements about parallel work and order (a "Parallelisation"
section, or sentences such as "Tasks 1 and 2 are independent" or "these run one after
another"). A plan's "Task 3" is the step whose heading names Task 3. Give each open task of
the plan its `after`:

- Every task its dependency line or the graph names, "Tasks 1–3" meaning 1, 2 and 3.
- An order the plan recommends or prefers counts as a dependency, such as "Task 3 should
  come first" or "Task 5 recommended first".
- Tasks the plan says share files or must not run at the same time go one after another,
  in plan order: each waits for the one before it in that group.
- A statement that keeps tasks in order wins over one that lets them run in parallel.
- A dependency on another plan of the same todo adds nothing: a todo's plans are built and
  land one after another. A dependency on a plan of another todo decides which todos are
  free (step 1); if that plan comes later in the roadmap, say so when you show the steps.
- A task the statements don't cover, and every task of a plan that has no such statements,
  waits for the task right before it. When in doubt, wait for the task right before it.

The statements only allow parallel work; never more than three steps of one session run
at once.

## 1. Start the session

1. Find the roadmap with `roadmap.py path`, given `--roadmap` with the first argument if it
   ends in `.md`, else with the roadmap the project's CLAUDE.md names, if it names one; the
   first line it prints is the roadmap, `<roadmap>` from then on. If it exits 1, show the user
   what it said and hand over (see "Handing over"). Every other argument names a todo by its
   current number; letters in it don't count (`F58` and `f58` name 58). Run `state.py
   init`, then `state.py show`. If `init` refuses because of a roadmap 1.x state, show the
   user what it said and hand over. If `roadmap.py todos` exits 1, such as for a roadmap
   without a TODOs section, show the user what it said and hand over: /roadmap:fix-roadmap
   brings the roadmap into shape.
2. A "running" step of a todo this session holds (`mine`), with no subagent of this
   conversation working on it, belonged to an earlier part of this conversation: set it to
   "pending".
3. Pick the todos. Before you claim one, commit its planning files (see "Committing the
   planning files").
   - Named todos: find each number's todo in `roadmap.py todos` by its `number` and its
     build (see "Sessions and claims"), and claim each one that has plans to build
     (`state.py claim <todo> --roadmap <roadmap> <the plans its build takes>`). A number no
     todo has, a todo with a `problem` (see "The roadmap") and a todo with nothing to build
     (see "Reading the steps from the roadmap") are not claimed: say so in one line and
     skip them. Build one that waits for an unfinished todo anyway, and say so in one line.
   - No todo named: `state.py adopt` takes back what an earlier conversation of this
     process held. If this session then holds no todo, claim the next free todo.
   - The next free todo is the first, in roadmap order, that has plans to build, has no
     `problem`, is not held by a live or foreign session, and waits for no unfinished
     todo: neither its lines (such as "Needs 57" while the TODOs section has a todo 57
     that is not `[x]`) nor its plans' dependency statements name one. If `state.py claim`
     refuses it because another session was faster, take the next one. If no todo is free,
     hand over.
4. Enter the todo this session builds (see "Entering a todo").
5. Sync every todo this session holds (step 2). A todo whose steps the state doesn't have
   yet gets them from this sync, which shows them to the user and asks for their word.
6. If a checkpoint of the todo this session builds is "awaiting_review" (`state.py show`
   flags `awaiting review <id>`), it still waits for the user: show it to them and ask again
   as in step 6 of "Checkpoint step". The answer goes to its step 7.

## 2. Sync with the roadmap

Sync a todo of this session when it is claimed, at the start of every run, and before you
start its steps whenever `find <root>/<roadmap> <the plans its build takes> -newermt "<its
synced_at>"`, run in its worktree, lists a file or reports one as missing, and whenever an
open step's heading is no longer in its plan. A todo whose `synced_at` is `null` has never been
synced. Other sessions change the roadmap when they land their plans, and `update` rewrites
the files a merge touched: a sync that finds this todo's line and plans unchanged changes
nothing.

1. Note the current time as the todo's new `synced_at`, then read the todo's line (see
   "Sessions and claims") and its steps (see "Reading the steps from the roadmap"). If the line
   links a plan the todo's `plans` lack and the worktree has it, `state.py claim <todo>
   --roadmap <roadmap> <the build's plans> <that plan>` adds it, the build's `plans` as
   `state.py get <todo> plans` prints them; `claim` refuses a list that names none of them
   (`builds another todo`). If the worktree doesn't have a plan the line links yet
   (/roadmap:create-plan wrote it in the main checkout meanwhile), leave it out and keep the
   old `synced_at`, so that the next `find` check syncs again; once no subagent of this session
   runs, step 3.1 commits it on the base and brings it in with `update`. Its steps wait until
   then. Plans that are in the state and that `find` did not list are unchanged: take their
   steps from the state instead of reading them again.
2. Match the listed steps with the state's steps, dropped ones included, by plan file, kind
   and title; when a title occurs more than once in a plan, match them in order.
   - A step with `landed` stays exactly as it is, listed or not: `set` and `edit` refuse to
     change it. The rules below are for the others.
   - A matched step keeps its id, status, summary, commit, fixes, review, `auto_approved`
     and `after`, and takes the listed `heading`. A dropped step that is listed again
     becomes "pending".
   - A listed step without a match is new: it gets an id no step of the todo has had,
     dropped ones included, and its status from the plan's completion marks.
   - A step that is not listed any more stays as it is if it is "done" or "approved". Any
     other status becomes "dropped".
   - Order the steps as listed. A step that is no longer listed stays right after the step
     it followed.
   - Read the dependencies of every plan that is new, whose steps were added, dropped or
     moved, or that has an open task without `after`, and set the `after` of its open
     tasks. The tasks of every other plan keep theirs. Read them again when the user asks.
   - A step that is added, or that becomes "pending" again, also removes the `review` of
     every open checkpoint after it in its plan, and, in the todo's current plan, the
     state's `land_review` and `land_approved`, if it has them: they don't cover the steps
     still to come (see "Checkpoint step" and "Reviewing a plan").
3. If no step was added, dropped or moved and you read no plan's dependencies, save the
   changes and `synced_at` in one `state.py edit <todo>` and carry on without asking.
4. Otherwise stop the build (see "Stopping"); if subagents of this session were still
   running, sync again once their reports are recorded. Show the user the added, dropped
   and moved steps (id and title); for every plan whose dependencies you read, what each of
   its open tasks waits for; and for every plan whose steps you show and whose last step is
   no checkpoint, one line saying that its work gets no comparison with the whole spec,
   which only a plan's last checkpoint makes. Then ask (see "Asking the user") whether to
   build them so: `Confirm`, recommended, and `Revise`; a typed answer names the steps or
   plans to take out or the dependencies to correct, and on `Revise` alone, ask what to
   change. Save nothing before the answer. Once they confirm, apply the changes in one
   `state.py edit <todo>` and carry on. Add whatever they take out to `ignored`, and put
   their corrections to the dependencies into `after`, before you apply the rest.
5. When the changes saved in 3 or 4 add a step to the todo's current plan or make one of
   its steps "pending" again, and the todo's line is `[r]`, the plan is no longer in
   review: `roadmap.py mark <the plan> back --base <base>`. If that exits 1, tell the user
   in one line what it said and go on; the line keeps `[r]` until the plan is finished.

## 3. Work through the steps

Repeat until the todo this session builds has no current plan (see "Reading the steps from
the roadmap"), or its current plan has steps and every one of them is finished:

1. Run the `find` check from step 2 and sync first if it lists or misses a file. If a sync
   left out a plan the worktree doesn't have yet and no subagent of this session runs,
   commit the todo's planning files (see "Committing the planning files"), run
   `state.py update <todo>` and sync again. If the worktree still lacks the plan then,
   stop (see "Stopping") and tell the user.
2. Start the steps that are ready, in list order, as long as fewer than three subagents of
   this session run: a task as in "Task step", a checkpoint as in "Checkpoint step". Spawn
   the subagents you start in the same message, so that they run at the same time.
3. Wait for the next report, record it as its step's kind describes, and go back to 1.

Then land the current plan (see "Landing a plan"): the session goes on with the todo's next
plan from there, or releases the todo when it has none left. Once it has released the todo:
with named todos, go on with the next one this session holds (see "Entering a todo"), and
when none is left, the run is finished: hand over (see "Handing over"). With none named,
claim the next free todo (step 1), enter it, sync it and carry on; when no todo is free,
hand over.

### Which steps are ready

A step is finished when its status is "done", "approved" or "dropped", and open otherwise.
An open step that is neither "running" nor "awaiting_review" is ready when

- its todo is the one this session builds, this session holds it, and the session is in its
  worktree (see "Branches and worktrees");
- `state.py show` flags no unverified merge for the todo (see "Verifying a merge");
- its plan is the todo's current plan (see "Reading the steps from the roadmap"): a todo's
  plans are built one at a time, each landing before the next one starts;
- every checkpoint before it in its plan is finished;
- every step in its `after` is finished, or, without `after`, the step right before it;
- it is a task, or a checkpoint whose earlier steps in its plan are all finished.

So a checkpoint always runs alone in its session, and nothing of the session runs while one
waits for the user. Other sessions go on with their todos meanwhile, in their own worktrees.

### Stopping

This session's build stops when one of its steps or merge verifications is blocked or
failed, when one of its checkpoints or the review of a plan waits for the user, when a sync
needs the user's confirmation, and when `update`, `land`, `commit --main` or `roadmap.py`
needs the user; other sessions go on. Start no new step then. Wait for the subagents of this
session that are still running and record their reports as usual, so a task that reports
done is still committed. Only then show the user what stopped the build and ask (see "Asking
the user"), with the options named where it stopped; where none are named, `Retry`, which
runs again what stopped the build once the user has dealt with it, and `Stop`. `Stop`, at
every stop, ends the run with the handover (see "Handing over"): running /roadmap:auto-build
again resumes where it stopped. If the user writes while subagents run, answer and keep the
build going: their reports still arrive.

### Task step

1. `state.py set <todo> <id> status=running`.
2. Spawn the `task-builder` subagent (subagent type `roadmap:task-builder`, never a fork,
   which would carry this conversation into the task). Pass only the task id, title, plan
   file, roadmap file, the step's `heading` (`state.py get <todo> <id>`), the todo's
   worktree (its absolute path), review feedback if there is any, and the id, plan file and
   `heading` of every other step of this session running at that moment (other sessions
   build in other worktrees). Don't read or pass the task's text: the subagent finds it in
   the plan. Add no instructions of your own; the subagent's base prompt already has them.
3. When its report arrives and STATUS is done: commit the files its FILES line names, if
   any, and nothing else, with `state.py commit <todo>` and a short change description.
   Other subagents of this session and the user may have changes in the worktree that are
   not part of this step; a file that a running step changes too goes in as it is now, and
   that step's commit brings the rest. Set the step's status to "done" and store the
   summary and the printed commit, if there is one, on it (`state.py edit <todo>`), and go
   on without asking the user.
4. Otherwise set the status to "blocked" or "failed" and stop the build (see "Stopping"):
   show the user what the subagent reported and ask with `Retry`, which runs the step again
   in a fresh task-builder, and `Stop`. When the user's answer settles what the task-builder
   needs, such as a decision it asked for, add it at the end of the task's text in its plan
   in the worktree as one line `- Note: <the decision>`, commit the plan with `state.py
   commit <todo>` and retry: the task-builder reads it there. After `Stop`, running
   /roadmap:auto-build again retries the step.

### Checkpoint step

Every checkpoint is reviewed, automatic ones too: a `checkpoint-reviewer` compares the work
since the previous checkpoint with the spec and the plan and tags each finding `[fix]`,
clear-cut, or `[ask]`, a judgement for the user. The work is reviewed once, a task-builder
fixes its `[fix]` findings without asking, once, and the reviewer then checks that fix's
commit alone; the user sees what is left. A fresh review of the whole work finds something
new every time, so none runs after a fix. A fix the user asks for has its commit reviewed
the same way. Read a step's `review`, `fixes`, `commit` and `heading` with `state.py get
<todo> <id>`.

A finding is **set aside** when it matches one that a fix of this checkpoint, or of an
earlier checkpoint of its plan, declined: the same file and the same claim, which the fix's
`notes` name with the reason. It starts no fix and goes to the user with the rest; a
`review` whose findings are all set aside counts as having none.

1. Read the step's text from its plan. If its heading is no longer there, sync first.
2. Decide whether the checkpoint needs a human. It does when any of its objectives asks for
   something no command decides: a review, decision or confirmation by the user (such as
   "Review ... with the user"), running the app by hand, or a visual or interactive check.
   Builds, test runs, sanitizer, formatter and linter runs, size limits, greps and "every
   success criterion has a test" need none. When in doubt, it needs a human.
3. Have the checkpoint reviewed when a review is due: set its status to "running" and spawn
   the `checkpoint-reviewer` subagent (subagent type `roadmap:checkpoint-reviewer`). Pass
   only the checkpoint's id, title, plan file, roadmap file and `heading`, the todo's
   worktree, its spec file (the `spec` link right before its plan in the todo, or none),
   whether the checkpoint is the last step of its plan, and what is due:
   - Without a `review`, the checkpoint's work: the commits to review, oldest first, the
     `commit` of each task finished since the previous checkpoint of its plan, with the
     task's id and `heading`, and of each of this checkpoint's fixes, with the fix's `id`
     and the checkpoint's `heading`; then the `feedback` of each fix, with its id. Store
     its report as the checkpoint's `review` and set `"reviewed": true` on each of its
     fixes (`state.py edit <todo>`). If there is no commit to review, or the subagent ends
     without a report, store one line that says so instead.
   - With a `review`, when the checkpoint's last fix reported done, has a `commit` and is
     not `reviewed`, that fix: its `commit` alone, with the fix's id and the checkpoint's
     `heading`, its `feedback`, and the `review` as the earlier review. The report
     carries the earlier review's `[ask]` findings over: store it as the checkpoint's
     `review` in place of the earlier one and set `"reviewed": true` on the fix. If the
     subagent ends without a report, add a line that says so after the earlier `review`
     instead, and set `reviewed` all the same.

   Otherwise no review is due.
4. If the `review` has `[fix]` findings that are not set aside and the checkpoint has no
   fixes yet, fix them without asking: set the checkpoint's status to "running" and spawn
   `task-builder` for a fix with id `<checkpoint-id>-fix<n>`, n one more than the entries
   the checkpoint's `fixes` has, the checkpoint's title, plan file, roadmap file and
   `heading`, the todo's worktree, and as review feedback the line `Findings of the
   automatic review:` followed by the text of each of those findings. When its report
   arrives, commit the files its FILES line names, if any, as for a task, and add `{"id",
   "feedback", "status", "summary", "notes", "commit", "auto": true}` to the checkpoint's
   `fixes`, `notes` being its NOTES line. A fix that reports done and names files: go back
   to 3, which reviews its commit. Any other fix (blocked, failed, or done without a file,
   so there is nothing new to review): go to 6 with the fix's report. Once the checkpoint
   has a fix, the `[fix]` findings of its reviews go to the user with the `[ask]` ones.
5. A checkpoint that needs no human, with a `review` that has no findings or says there was
   no commit to review, is verified automatically: set its status to "running" and spawn
   `task-builder` as for a task, with the checkpoint's id, title, plan file, roadmap file and
   `heading`, the todo's worktree and the kind `checkpoint`. No step runs beside it. If
   STATUS is done, approve the checkpoint without asking: commit the files its FILES line
   names (the ticked boxes and the approval note in the plan) as for a task, with a short
   description, set status "approved" and store the summary, the commit and
   `"auto_approved": true`, and continue with the next step. Tell the user in one line (id,
   "approved automatically", the number of fixes if there were any, the findings set aside
   if there are any, one phrase). Otherwise (blocked or failed) go to 6 and show the
   subagent's report with the rest. A checkpoint that needs no human but whose `review` left
   findings, or whose reviewer ended without a report, is not verified, since the
   verification notes an automatic approval in the plan: it goes to 6.
6. Set its status to "awaiting_review" and show the user:
   - what to verify (the step's text); for a checkpoint that needs no human and was not
     verified, that it stops for the review and that `Verify it` runs its checks;
   - every fix of the checkpoint, one line each (id, automatic or asked for, one phrase,
     and the findings it did not fix and why, from its `notes`);
   - the `review` as it is: it holds the findings left; say which are set aside;
   - the tasks finished since the previous checkpoint of its plan, and the todo's worktree,
     where the work is to be run and looked at;
   - the command `git show <commits>` with the `commit` of each of those steps and of this
     checkpoint's fixes, oldest first: merges of the base come in between, so a diff from
     one base commit would show what landed on the base too.

   Then ask (see "Asking the user") with the options `Approve`; `Fix findings`, when the
   `review` has findings, which hands those that are not set aside to a fix; `Verify it`,
   for a checkpoint that needs no human and was not verified; and `Stop`, which ends the run
   and leaves the checkpoint awaiting review. At a checkpoint that needs a human, recommend
   none. Never answer for the user or go on without an answer, even if everything looks fine:
   the checkpoint exists so that a human decides.
7. When the user answers:
   - `Approve`, or approval in their words: set status "approved" and continue with the next
     step.
   - `Fix findings`, or change requests: spawn `task-builder` for a fix as in 4, with as
     review feedback the user's words, for `Fix findings` alone `Fix these findings of the
     review:`, followed by the text of each `review` finding they name, for `Fix findings`
     each one that is not set aside. Record it and go on as in 4, but add its entry to
     `fixes` without `"auto"`.
   - `Verify it`, or a request to verify it: verify it as in 5, whatever its `review` says.
   - A request to review it again: remove its `review` and go back to 3.
   - `Stop`: hand over (see "Handing over"); the next run asks again (step 1.6).
   - Questions: answer them, then ask again. The checkpoint stays open until the user
     approves.

### Verifying a merge

When `state.py update` printed conflicts, or `merged` without `planning files only`, or
refused because a merge is in progress (see "Branches and worktrees"), the base now meets
the todo's work, and no step of the todo starts until the merge is verified. The merge is
no step: it gets no entry in `steps`.

1. Its id is `<todo>-merge<n>`, counting n from 1 in this conversation; note it as the
   state's `unverified_merge` (`state.py edit <todo>`). A merge verified again keeps the id
   `unverified_merge` has (`state.py get <todo> unverified_merge`).
2. Spawn `task-builder` with that id, the kind `merge`, no title and no heading, the todo's
   worktree, the plan file of the todo's current plan (see "Reading the steps from the
   roadmap"), the roadmap file, and the files `update` listed as conflicts, if any.
   Nothing runs beside it.
3. If STATUS is done: while the merge is in progress (it had conflicts, or `update` found
   it in progress; `git rev-parse -q --verify MERGE_HEAD`, run in the worktree, prints a
   commit),
   `state.py update <todo> --continue -- <the files its FILES line names>` finishes it;
   after a clean merge, commit the files its FILES line names, if any, with `state.py
   commit <todo>`. Remove `unverified_merge` and tell the user in one line (id, "merge
   verified", one phrase, and the failures its NOTES names that exist without the merge).
4. Otherwise stop the build (see "Stopping"), show the user its report and ask (see "Asking
   the user"). `Verify again` runs 2 again, with the same id; `Stop` leaves the merge to the
   next run, which verifies it again (see "Entering a todo").
   - A merge with conflicts stays in progress in the worktree. Options: `Resolved`, once the
     user has resolved it: finish it with `state.py update <todo> --continue -- <the
     conflicted files>` and remove `unverified_merge`; `Abort`, which gives it up:
     `state.py update <todo> --abort` and remove `unverified_merge`; `Verify again`;
     `Stop`.
   - A clean merge is committed already. Options: `Accept it`, as it is: remove
     `unverified_merge` and go on, and when the FILES line names files, ask whether to keep
     those changes, and commit them if so; `Verify again`; `Stop`. When the user undid the
     merge themselves, remove `unverified_merge`, and the next `update` merges again.

### Landing a plan

When every step of the todo's current plan is finished, land the plan: merge the todo's
branch into its base. The todo's earlier plans have landed, so what lands is this plan's
work. Its line in the roadmap is the todo whose plans share a file with the build's `plans`
(see "Sessions and claims").

1. If no todo matches the build any more, or its line has no current plan, land nothing:
   leave the worktree as in 6, run `state.py release <todo>` as in 7, and tell the user in
   one line what happened and what `release` printed. That happens when an earlier
   conversation finished the todo's last plan in 5 and stopped before 7, and when the user
   removed the todo's line or its plans' links: `release` keeps the branch and the worktree
   while they hold work that has not landed. If the line has a `problem`, stop (see
   "Stopping") and tell the user to run /roadmap:fix-roadmap: the landing needs the line's
   label. If every step of the plan that is not "dropped" has `landed` (an earlier
   conversation landed the plan and stopped before 5; `state.py get <todo> landed` names
   the merge), go on with 5. Otherwise the plan's final review starts: unless the line is
   `[r]` already, `roadmap.py mark <the plan> r --base <base>`. Exit status 1 means
   something is in the way, such as a main checkout that is not on the base: stop (see
   "Stopping") and tell the user what it said; running /roadmap:auto-build again lands the
   plan.
2. `state.py update <todo>`; when it found conflicts, or printed `merged` without
   `planning files only`, verify the merge (see "Verifying a merge"); for a refusal because
   of uncommitted changes or a merge in progress, see "Branches and worktrees". The commit
   of the mark comes in as planning files only.
3. Have the plan's work reviewed (see "Reviewing a plan"). Go on with 4 when the review
   lets the plan land, or when the user's word to land it as it is (`land_approved`) skips
   the review; when it stops for the user, so does the landing, and the line stays `[r]`.
4. `state.py land <todo> --plan <the plan> <<'EOF' … EOF`, `<the plan>` being the plan that
   lands as its steps' `plan_file` has it, with the subject `<label>: <its title> (<plan>)`:
   the label is the line's current label; the title is the first bold text (`**…**`) of the
   line's `title` in `roadmap.py todos`, without the asterisks, if it has one, else that
   `title` up to its first `:` or `.`, at most 72 characters; `<plan>` is the file name of
   the plan that lands, without `.md`, left out when the todo links only one plan. It merges
   the branch into the base with a message that records the finished steps of that plan
   without `landed`, one line each, and the `land_fixes`; then it sets `landed` on those
   steps and on the state, removes `land_review`, `land_fixes` and `land_approved`, and
   prints the merge commit. The steps of the todo's other plans stay as they are. Exit
   status 3 means the base moved since the update: go back to 2. Exit status 1 means
   something is in the way, such as a main checkout that is not on the base or the user's
   uncommitted changes there: stop (see "Stopping") and tell the user what it said; running
   /roadmap:auto-build again lands the plan. When `land` prints `nothing to land` (the base
   has the branch already), it sets `landed` the same way: go on with 5.
5. Finish the plan, from the worktree where the session is: `roadmap.py finish <the plan>
   --base <base> -- <the plan>`, the current plan. In one commit in the main checkout it makes
   the plan's link `plan ✓` (`finished <plan>`), and then moves the todo's lines to the done
   roadmap marked `[x]` if the todo is done (`done <label>`), or else gives it `[s]` or `[p]`
   back (`marked <label> [<mark>]`): `[s]` still has specs without a plan, and `[p]` still has
   plans to build. With nothing to change it prints only `unchanged <label> [<mark>]` and
   commits nothing. The plan and its spec stay where they are, so the line, as long as it is
   in the TODOs section, still matches the build (see "Sessions and claims"), also after a
   /clear before 6. Then tell the user in one line, starting with `✓`, that the plan landed:
   the line's label, the plan's file name, the merge commit (`state.py get <todo> landed`),
   and the todo's mark now, or that it is done and moved to the done roadmap.
   - Exit status 1: stop (see "Stopping") and tell the user what it said; running
     /roadmap:auto-build again finishes the plan, since its steps have landed.
6. Read the line again in `roadmap.py todos`: the todo with the label `finish` printed. If it
   still has a current plan, the todo goes on in this worktree: commit the todo's planning
   files (see "Committing the planning files"), run `state.py update <todo>`, which brings in
   the commits of the landing as planning files only, and add the plans the line links that
   the build's `plans` lack: `state.py claim <todo> --roadmap <roadmap> <the build's plans>
   <the plans its build takes>`, the build's `plans` as `state.py get <todo> plans` prints
   them. Then sync the todo (step 2) and go back to "Work through the steps".
   Otherwise:
   - If the user took plans of the line out as a whole, tell them that their links stay
     `plan`, that the todo stays unfinished, and that a later run builds them again
     unless they remove their links from the roadmap or mark the todo `[x]` themselves: the
     todo's state, with its `ignored`, goes away with the worktree.
   - Leave the worktree with the `ExitWorktree` tool and `action: "keep"`, which returns
     the session to the directory it started in. This skill is your instruction to use
     that tool here; never `remove`, which `state.py release` does. If `pwd` is still
     inside the worktree afterwards (the session was started there, or `ExitWorktree` finds
     no worktree session after /clear), stay there, and in 7 keep the worktree.
7. `state.py release <todo>`: with every step landed or dropped, it removes the worktree,
   the build directories in it included, and deletes the branch. If it keeps them, tell the
   user in one line why, as it says. A session still inside the worktree runs `state.py
   release <todo> --keep` there instead, which leaves both, and tells the user to remove
   them once the session has ended: `git worktree remove <worktree>` and `git branch -d
   roadmap/<slug>`.

### Reviewing a plan

Before a plan lands, Claude Code's built-in `code-review` skill reviews its work: the todo's
branch since its base, which has the todo's earlier plans already. A plan whose last step is
a checkpoint had its work compared with the whole spec there (`checkpoint-reviewer` at the
plan's last step); a plan whose last step is no checkpoint had not, and this review doesn't
make up for it: it is about the code only. It reports bugs the change introduces, each with
a concrete failure, so every finding counts as `[fix]`. The plan's work is reviewed once, a
task-builder fixes its findings without asking, once, and that fix's commit alone is
reviewed then; the user sees what is left. The review is built to surface findings for a
person to sift, and a fresh review of the whole work finds something new every time, so none
runs after a fix. A fix the user asks for has its commit reviewed the same way. Landing the
plan, below, means going on with "Landing a plan" step 4.

The review's result has one line per finding, `<file>:<line> — important|pre_existing|nit —
<what's wrong and the concrete failure>. Fix: <…>`, security findings tagged `[security]`,
and reads exactly `(none)` when nothing qualifies. Its findings are the `important` lines; a
`pre_existing` or `nit` line, which some models report, is not the plan's to fix. A finding
is **set aside** when it matches one that a fix of this plan declined, of its checkpoints'
`fixes` or of `land_fixes`: the same file and the same claim, which the fix's `notes` name
with the reason. It starts no fix and goes to the user with the rest. A result lets the plan
land when it is `(none)`, a list with no `important` line that is not set aside, or the
line that says the skill was not available.

The state keeps the result of the last review as `land_review` and the fixes in
`land_fixes`, each `{"id", "feedback", "status", "summary", "notes", "commit"}`, with
`"auto": true` for the automatic fix and `"reviewed": true` once a review has covered its
commit; the merge message of `land` lists the fixes. Read them with `state.py get <todo>
land_review` and `state.py get <todo> land_fixes`. `update` removes `land_review` whenever
it changes the branch with more than planning files, the sync when it adds or reopens a step
of the current plan, and `land` once the plan has landed, so what lands is always what was
reviewed; `land_approved`, the user's word to land the plan as it is, goes the same way.

1. If the state has `land_approved` (`state.py show` flags `land approved`), land the plan
   without a review. Otherwise, when a review is due, invoke the built-in skill with the
   Skill tool, in the todo's worktree, where the session is: name `code-review`, arguments
   `high <target>`.
   - Without a `land_review`, the plan's work: the target `<base>...roadmap/<slug>`. After
     the update the base is an ancestor of the branch, so this is the work the todo has not
     landed yet: the plan's, with its fixes so far. Store the result as `land_review` and
     set `"reviewed": true` on each entry of `land_fixes` (`state.py edit <todo>`).
   - With a `land_review`, when the last entry of `land_fixes` reported done, has a
     `commit` and is not `reviewed`, that fix: the target is its full hash, `git rev-parse
     <commit>` in the worktree, since a short hash of digits only reads as a pull request
     number. `code-review` reads a commit with `git show --first-parent`, so a bug in the
     plan's other code counts as `pre_existing`. Store the result as `land_review` in place
     of the earlier one and set `"reviewed": true` on that entry.

   It must be Claude Code's bundled `code-review`, never a plugin's `<plugin>:code-review`;
   never pass `--fix` or `--comment` (fixes go through task-builder and your commits), nor
   the level `max` or `ultra`. It runs in the background: the Skill call returns at once,
   saying it was launched, and the result arrives later as a task notification. Wait for it
   before anything else. If the Skill tool has no `code-review` (the user turned Claude
   Code's bundled skills off with `disableBundledSkills`), tell the user so in one line,
   store that line as `land_review` and land the plan without the code review. When no
   review is due, the `land_review` an earlier run stored (such as before a /clear) decides.
2. A result that lets the plan land: land it without asking. Tell the user in one line
   (todo, plan, "code review clean", the number of fixes, the findings set aside and the
   `pre_existing` and `nit` lines if there are any, and, if the plan's last step is no
   checkpoint, that its work got no comparison with the whole spec).
3. Findings, and `land_fixes` has no entry yet: spawn `task-builder` for the automatic fix,
   with id `<todo>-<k>-fix<n>`, k the place of the plan that lands in the build's `plans`
   (`state.py get <todo> plans`, counting from 1) and n one more than the entries
   `land_fixes` has, the todo's worktree, the plan file of the plan that lands, the roadmap
   file, no title and no heading, and as review feedback the line `Findings of the automatic
   code review:` followed by the findings that are not set aside. When its report arrives,
   commit the files its FILES line names, if any, with `state.py commit <todo>`, and append
   its entry with `"auto": true` to `land_fixes`, `notes` being its NOTES line. A fix that
   reports done and names files: go back to 1, which reviews its commit. Any other fix
   (blocked, failed, or done without a file): go to 4 with its report. A fix that a /clear
   interrupted has no entry in `land_fixes` and runs again with the same id; the files it
   left uncommitted in the worktree are treated as those of an interrupted task step (see
   "Branches and worktrees"): the fix finds them.
4. Anything else (findings once `land_fixes` has an entry, those of a fix's review
   included, or a result that is no list of findings because the review failed): stop
   before landing (see "Stopping"). Show the user the result, which findings are set aside
   and why, every fix in `land_fixes`, one line each (id, automatic or asked for, one
   phrase, and the findings it did not fix and why, from its `notes`), the command `git
   show <commits>` with the `commit` of each fix in `land_fixes`, and the todo's worktree,
   where the work is to be run and looked at. Then ask (see "Asking the user") with the
   options `Land it`; `Fix findings`, which hands the findings that are not set aside to a
   fix; and `Stop`, which ends the run with the plan unlanded and its line `[r]`. When the
   user answers:
   - `Land it`, or "land it" in their words: set the state's `land_approved` to `true`
     (`state.py edit <todo>`) and land the plan. While it is set, step 1 skips the review,
     also when `land` sends you back to "Landing a plan" step 2 and after a /clear; once an
     `update` that changes the branch with more than planning files or a sync that adds or
     reopens a step of the current plan has removed it, the review runs again.
   - `Fix findings`, or change requests: spawn `task-builder` for a fix as in 3, with as
     review feedback the user's words, for `Fix findings` alone `Fix these findings of the
     code review:`, followed by the findings they name, for `Fix findings` each one that is
     not set aside. Record it and go on as in 3, but append its entry without `"auto"`.
   - `Stop`: hand over (see "Handing over"); the next run asks again, from the
     `land_review` it stored.
   - Questions: answer them, then ask again. The plan stays unlanded until the user says to
     land it.

## Asking the user

Ask every question of this skill with the `AskUserQuestion` tool: the user answers in a
dialog, picking an option or typing an answer of their own. This skill is your instruction to
use that tool here. The build asks when it stops (see "Stopping"), so no subagent or code
review of this session runs while the dialog waits, and when a claim needs the user's word
(see "Sessions and claims"). A turn that waits for the user ends with this dialog, never with
a question in prose; the run's last turn ends with the handover (see "Handing over").

- Show in your reply first what the place that asks says to show: the step's text, the
  review, the report, the commands to look at the work. The dialog holds the decision. Each
  question stands on its own all the same, since the dialog can hide what you wrote before
  it: it names the todo by its label, the step or plan (id and title) and, in a sentence,
  what happened.
- `header` at most 12 characters, such as the step's id. The options are the ones the place
  that asks names, each with a `description` that says what happens next. Where one is
  clearly the better answer, put it first, its label ending in ` (Recommended)`; at a
  checkpoint that needs a human, recommend none.
- The dialog adds its own "Other" for a typed answer: offer no such option. A typed answer is
  the user's reply at that place: one of its options in other words, a change request, or a
  question, which you answer before you ask again.
- When several things wait for the user at once, such as two blocked tasks, ask about each in
  one call, one question each, at most four per call.

If the tool is not available, show the same options as text, numbered, and end your turn: the
user's reply is the answer.

## Handing over

End the run with a handover, the last lines of your final reply: when the build is finished,
when the user answers `Stop`, and wherever this skill says to hand over. The user reads there
that the run is over, how it ended and what to run next; a turn that waits for the user ends
with the dialog instead (see "Asking the user"). Write it from `state.py show` and
`roadmap.py todos --roadmap <roadmap>`, run again at that point. A command it names carries
the roadmap argument the user gave, if any, before the numbers. It follows a horizontal rule
(`---` on a line of its own, between empty lines): a status line, then three list items.

- The status line, in bold up to its colon: `✓ /roadmap:auto-build finished:` when the run has
  nothing left to build (the todos it claimed are released, and with none named no todo is
  free), then what it did in a few words, such as `**✓ /roadmap:auto-build finished:** 58
  done`; `✗ /roadmap:auto-build stopped:` otherwise, then what waits, such as `checkpoint
  58-04 awaits your review` or `task 58-03 blocked`.
- **Landed:** each plan that landed in this run: the line's label, the plan's file name, the
  merge commit, and the todo's mark now, or `done` when it moved to the done roadmap; or
  `nothing`.
- **Next:** one command, in backticks, and what it does:
  - stopped: `/roadmap:auto-build <labels>`, the labels of the todos this session holds,
    which resumes where it stopped, with what the user has to do first, such as resolving a
    conflict or committing their changes in the worktree (its path); for a roadmap without a
    TODOs section or a todo with a `problem`, `/roadmap:fix-roadmap`; for a refused
    `roadmap.py path`, what to correct, such as the path given;
  - finished: the first that applies of `/roadmap:auto-build` when a todo is free (step 1),
    `/roadmap:create-plan <n>` for the first `[s]` todo, `/roadmap:create-spec` when a
    todo is open, and `/roadmap:create-spec <description>`, which adds a todo.
- **Roadmap:** the todos of the TODOs section by mark, with their numbers, such as `59, 61
  open · 58 specified · 57 planned · 60 in review`. With none open, specified or planned, say
  plainly that nothing is left to spec, plan or build, and name the todos in review; with no
  todo at all, that the roadmap is done; without a TODOs section, that it has none.

## Keep the coordinator lean

- Run at most three subagents of this session at once, and only steps that are ready: a
  task waits for the tasks it builds on, as its plan says, and for the step before it
  where the plan says nothing. Other sessions run theirs in their own worktrees.
- Read the states with `state.py show`, and a field it doesn't print with `state.py get
  <todo> <step id or field>`: never the files. Read the todos with `roadmap.py todos`, and
  a todo's lines, where you need their text, from its `line` on: never the whole roadmap.
- Between tasks, write at most one line per task (id, status, one phrase): a short
  conversation keeps you from losing track.
- If the conversation gets long, tell the user they can run /clear and then
  /roadmap:auto-build once no subagent or code review of this session is running: the states
  hold everything needed to resume, `state.py adopt` takes this session's todos back, and
  "Entering a todo" brings the session back into the worktree.
