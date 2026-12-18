# roadmap

Roadmap-driven development for Claude Code. A roadmap file lists todos; each todo gets a
spec, then a plan of tasks and checkpoints, and the build runs every task in a fresh
subagent, up to three at once where the plan allows, stopping at the checkpoints that need
a human. The work is reviewed at every checkpoint and before it lands, and clear-cut findings
are fixed without asking. Each todo is built on its own branch in its own git worktree, one
plan after another, and each finished plan is merged into the base branch. Several sessions
can build the same repository at once, each on the todos it claims.

## Commands

| Command | What it does |
|---|---|
| `/roadmap:create-spec [roadmap] [todo number \| description]` | Interviews you about the next open todo (`[ ]`), the todo with that number, or a new todo it adds from your description, writes its spec in the plans directory, links it and marks the todo `[s]`. |
| `/roadmap:create-plan [roadmap] [todo number]` | Breaks the next unplanned spec of an `[s]` todo, or of the todo with that number, into tasks and checkpoints, writes the plan beside its spec, links it and marks the todo `[p]` once every spec has a plan. |
| `/roadmap:auto-build [roadmap] [todos…]` | Builds the planned todos: claims a todo (committing its spec and plan files and the roadmap on the base branch first), builds it on its own branch in a worktree under `.claude/worktrees/`, delegates each task to `roadmap:task-builder`, commits each result there, reviews the work at every checkpoint and fixes the clear-cut findings itself, approves checkpoints that are only automated checks, stops at the others and at findings that need your judgement, and when every step of a plan is done marks the todo `[r]`, has the plan's work code-reviewed, merges it into the base branch and marks the plan's link `plan ✓`; then it goes on with the todo's next plan, and a todo with nothing left to build moves to the done roadmap. |
| `/roadmap:fix-roadmap [roadmap]` | Brings the roadmap into the layout below, in one commit: moves `[x]` todos to the done roadmap, moves every spec and plan the roadmap links into the plans directory (also out of roadmap 2.0's `plans/work/` and `docs/done/`) and fixes the links to them, numbers the todos in order and renames their files to match. Offers to restructure a roadmap that has no `TODOs` section, and commits that on its own first. |

A todo number may carry letters, as in `F58` or `f58`: the number counts. A path argument may
start with `@`.

Every command asks its questions in Claude Code's question dialog: `/roadmap:create-spec` its
interview, `/roadmap:create-plan` the decisions the plan makes that only you can, such as where
you want to look at the work yourself, `/roadmap:auto-build` at every stop (a checkpoint, a
blocked task, findings before landing, new steps to confirm), `/roadmap:fix-roadmap` a
restructure, and `/roadmap:create-spec` and `/roadmap:create-plan` the approval of the spec or
plan. Every run ends with a handover: a bold line `✓ /roadmap:<command> finished: …` or `✗
/roadmap:<command> stopped: …`, then what it changed (the file written and the todo's mark,
the plans landed, the commits), the one command to run next, such as `/roadmap:create-plan
58` after a spec or `/roadmap:auto-build 58` once every spec of the todo has a plan, and the
todos left on the roadmap by mark, or that nothing is left to spec, plan or build. A reply
without that line is not the end: the command waits for your answer in the dialog.

## The roadmap

Without a path, the roadmap is the one your project's `CLAUDE.md` names, else
`docs/roadmap.md`. The todos are the numbered items of its `TODOs` section, one flat list; its
`Ideas` section, and everything else outside the TODOs section, is yours: no command reads it,
and only `/roadmap:fix-roadmap` changes links there, to the files it moves.

```markdown
# Roadmap

## TODOs

57. [p] Export as CSV [spec](plans/57-csv-export.md) [plan](plans/57-csv-export-plan.md)
58. [s] Import from CSV [spec](plans/58-csv-import.md)
    Needs 57. Large files: see [the notes](notes/import.md).
59. [ ] Undo for bulk edits
60. [p] Sharing [spec](plans/60.1-links.md) [plan ✓](plans/60.1-links-plan.md)
    [spec](plans/60.2-teams.md) [plan](plans/60.2-teams-plan.md)

## Ideas

- Sync with a spreadsheet service
```

- A todo is `<n>. [<mark>] <title and links>` and the indented lines below it; its number is
  its label (`57`). Marks, also in backticks: `[ ]` open, `[s]` specified, `[p]` planned,
  `[r]` in review (a plan's steps are done, its final code review is running or waiting for
  you), `[x]` done.
- A link whose text is `spec` is a spec, one whose text is `plan` is a plan, and plans the
  spec before it; `plan ✓` is a plan that has landed. Other links are neither.
- Specs and plans are in the plans directory, named after the todo's number:
  `57-csv-export.md`, its plan `57-csv-export-plan.md`, and parts such as `60.1-links.md`
  when a todo has several specs. They stay there: when a plan lands, its link becomes
  `plan ✓`, and a todo with nothing left to build moves from the TODOs section to the end of
  the done roadmap, `old_roadmap.md` in the plans directory, marked `[x]`.
- The plans directory is `docs/plans/`, unless the specs and plans the TODOs section links
  are elsewhere: then it is the directory at or above them that has an `old_roadmap.md`, else
  the one most of them are in. Without such links it is the directory of the repository's
  only `old_roadmap.md`, else `docs/plans/`.
- `/roadmap:fix-roadmap` numbers the todos: the first gets one more than the highest number in
  the done roadmap (1 without one), each next one one more than the one above it, and their
  files in the plans directory are renamed to match. It moves the specs and plans the roadmap
  and the done roadmap link from anywhere else into the plans directory, and fixes the links
  to them: run it once after updating from roadmap 2.0, whose files are in `plans/work/` and
  `docs/done/` and whose done roadmap, `docs/done/<roadmap file name>`, becomes
  `old_roadmap.md`. Done todos keep their labels as written (`F57`
  too), their headings and their file names. A todo without a number, or with one another todo
  has too, is not built until `/roadmap:fix-roadmap` has numbered it. A roadmap whose todos are
  in category sections (`## A. …`, `## B. …`) becomes one flat list: the done todos go to the
  done roadmap under their old headings.
- A todo's build (its branch, worktree and state) keeps the name it was claimed under, such
  as `roadmap/57`, and its files keep theirs, when the todo is renumbered:
  `/roadmap:auto-build` finds the build by the todo's plans. A todo that gets a number an
  older build still uses is built as `57-2`.

## How a todo is built

`/roadmap:auto-build` builds each todo on its own branch, `roadmap/<label>`, in its own git
worktree, `.claude/worktrees/roadmap-<label>` in the main checkout, `<label>` being the todo's
number when it was claimed, branched from the branch checked out there (the base, usually
`main`). The session works in that worktree, one todo at a time, and so do its
task-builders; the todo's build state is the worktree's `.build/state.json`. Both `.build/`
and `.claude/worktrees/` go into the repository's `info/exclude`, so `git status` doesn't
show them; tools that don't read that file need them in the project's `.gitignore`.

A worktree has only committed files. So when the build claims a todo, it first commits the
todo's spec and plan files on the base, together with the roadmap file as it is in the main
checkout, your uncommitted changes to other roadmap lines included; it does the same when a
plan written later has to reach the todo's worktree.

A todo's plans are built one after another, in the order the todo links them. When it enters
a todo, and again before a plan lands, the build merges the base into the todo's branch, so
the todo builds on what landed meanwhile. When both sides changed, a task-builder resolves any
conflicts and checks that the merged code still builds and passes its tests. When every step
of a plan is done, the todo is marked `[r]` and the plan's work reviewed (see "How the work is
reviewed"); then the branch is merged into the base with a merge commit that lists the plan's
steps, the plan's link becomes `plan ✓`, and the todo gets `[s]` or `[p]` back, or, with
nothing left to build, moves to the done roadmap as `[x]`. The build goes on with the todo's
next plan in the same worktree; after the last one, the worktree and the
branch are removed, the build directories in it with it. The build commits each change it
makes to the roadmap on the base: the whole file, your uncommitted lines in it included.

The roadmap is only read and changed in the main checkout; `/roadmap:create-spec`,
`/roadmap:create-plan` and `/roadmap:fix-roadmap` leave a worktree first, or write the
roadmap, specs and plans in the main checkout when started inside one. To change the plan of a
todo under build, change it in its worktree: the build tells you the path when it claims the
todo. Sessions share only the roadmap on the base branch, git and two lock files in the
repository's git directory. Start `/roadmap:auto-build` from the main checkout: the session
returns there after each todo. Sessions in containers and on the host can share one working
tree when they see it at the same absolute path, or with git 2.48 or later and relative
worktree paths (INSTALL.md "Hosts and containers").

A new worktree has only the tracked files: no build directories, no untracked config such
as `.env`, no installed dependencies. So the first build of each todo starts cold. Put the
setup a fresh checkout needs (installing dependencies, creating config) into the project's
`CLAUDE.md`, which the task-builders follow. Their build directories stay in the worktree
until it is removed, which happens only when nothing untracked is left there: let the
project's `.gitignore` ignore them.

## How the work is reviewed

The review is mostly automatic: findings that are clear-cut are fixed without asking, and you
see only what needs a judgement. It looks at the work twice, and each time the same way: the
work is reviewed once, its clear-cut findings get one fix, and that fix's commit alone is
reviewed then; what this last review finds comes to you. A fresh review of the whole work
finds something new every time, so it never runs in a loop until clean.

- At every checkpoint, automatic ones too, `roadmap:checkpoint-reviewer` compares the work
  since the previous checkpoint with the spec and the plan, and at a plan's last checkpoint
  with the whole spec. It catches the wrong work before later tasks build on it. Each
  finding is tagged `[fix]` (a criterion missing, something the spec excludes, a
  contradicted design decision, a test of a criterion that doesn't fail when the criterion's
  main path breaks) or `[ask]` (behavior nobody asked for, a spec that looks wrong, anything
  unsure). A task-builder fixes the `[fix]` findings, and the reviewer then checks only that
  fix: whether it answers its findings completely without breaking the spec. A checkpoint of
  automated checks is approved without you once nothing is left; any other checkpoint, or
  one with findings left, stops for you with the fixes made and the findings left.
  A plan whose last step is no checkpoint never has its work compared with the whole spec:
  the build says so when it shows the plan's steps and when the plan lands.
  `/roadmap:create-plan` ends every plan with a checkpoint.
- Before a plan lands, Claude Code's built-in `code-review` skill reviews the plan's work on
  the todo's branch for bugs the change introduces. Its findings get one fix the same way,
  and `code-review` then reviews that fix's commit alone. With nothing left, the plan lands
  without asking; otherwise the build stops
  before landing, shows you the findings and asks: land it, fix the findings, or stop; or
  type the changes you want. "Land
  it" holds, also across `/clear`, until the branch or the plan's steps change. The merge
  commit lists these fixes after the steps.

A fix you ask for is reviewed the same way, by its commit, and what that review finds comes
back to you; the build lists every fix a checkpoint or plan has had so far.

A task-builder that gets findings of an automatic review treats them as claims: it
reproduces each one first, fixes only what reproduces and names the rest, with the reason.
For each finding it fixes, it names the rule broken and looks through the plan's work for
other places that break it the same way, preferring one fix that makes the rule hold
everywhere over one fix per case. Where a finding doesn't reproduce, it leaves a comment or a
test at the spot for the next reviewer; a later finding that repeats one a fix declined is
shown to you and starts no fix.

The code review needs Claude Code's bundled skills: with `disableBundledSkills` on, the
build says so and lands each plan without it. A skill of your own named `code-review` in
`~/.claude/skills` or `.claude/skills` would take its place.

## Parts

- `skills/auto-build/`: the build coordinator; `state.py`, the helper that creates each
  todo's branch and worktree, keeps its build state in the worktree's `.build/state.json`
  (locked read-modify-write, one owner per todo), commits, merges the base into a todo and
  lands it; and `roadmap.py`, which lists the roadmap's todos and marks, finishes and numbers
  them, renaming their files and moving those it finds outside the plans directory, each
  change in one commit.
- `skills/create-spec/`, `skills/create-plan/`: writing the specs and plans.
- `skills/fix-roadmap/`: bringing the roadmap into its layout.
- `agents/task-builder.md`: the subagent that implements one task, verifies one
  checkpoint or verifies one merge of the base, in the todo's worktree, and reports
  `STATUS`, `SUMMARY`, `NOTES` and `FILES`. It can't invoke skills or start subagents.
- `agents/checkpoint-reviewer.md`: the read-only subagent that, at every checkpoint,
  compares the work since the previous checkpoint with the spec and the plan, and lists what
  is missing, what nobody asked for and what looks wrong, each finding tagged `[fix]` or
  `[ask]` and numbered so you can name the findings to fix.
- `hooks/hooks.json` and `scripts/session_label.py`: on session start and on every
  prompt, a session that holds a todo gets a title such as
  `myrepo build 58 · 58-02 Poll and slot`, or `58 · starting` and `58 · landing`. Sessions
  that hold none are left alone.

## Requirements

- Claude Code with plugin support (tested with 2.1.330), `python3`, and `git` 2.31 or later:
  worktrees, and `git rev-parse --path-format`; 2.48 or later for relative worktree paths.
- Claude Code's bundled skills turned on (the default) for the code review before landing:
  the build uses the built-in `code-review` skill, never a plugin's.
- For unattended runs, permission for the two scripts and the `code-review` skill (INSTALL.md
  "Each project that builds").

No other plugin: the interview, spec, planning, building and testing guidance is part of the
skills and the agent.

## Credits

That guidance condenses and merges ideas from two MIT-licensed skill collections:
[addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) (Addy Osmani) and
[mattpocock/skills](https://github.com/mattpocock/skills) (Matt Pocock).

## Install

```sh
claude plugin marketplace add ~/claude-plugins/roadmap-marketplace
claude plugin install roadmap@roadmap-marketplace
```

The full steps, updating an existing installation and releasing: see `INSTALL.md` at the
root of the marketplace.
