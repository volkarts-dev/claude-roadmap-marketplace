---
name: create-plan
description: Create a plan of the next spec on the roadmap, or of the todo named by its number
disable-model-invocation: true
argument-hint: "[roadmap] [todo number]"
---

`roadmap.py` stands for `python3 "${CLAUDE_SKILL_DIR}/../auto-build/roadmap.py"`. Find the
roadmap with `roadmap.py path`, given `--roadmap` with the first argument if it ends in `.md`,
else with the roadmap the project's CLAUDE.md names, if it names one: the first line it prints
is the roadmap's path from the repository root, `<roadmap>` from then on. If it exits 1, show
what it said and stop. Links in the roadmap are relative to its directory. A number among the
arguments, or a number with letters (`F58`, `f58`: the number counts), names the todo to plan.

The roadmap, the specs and the plans live in the main checkout. If the current directory is
under `.claude/worktrees/` (a todo's worktree of /roadmap:auto-build), first leave it with the
`ExitWorktree` tool and `action: "keep"`: inside a worktree the session may not change the main
checkout's files, and the tool does nothing when the session never entered one. This skill is
your instruction to use that tool here. If the current directory is still under
`.claude/worktrees/` then (the session was started there), read and write them under `<root>`,
the first line of `git worktree list`, instead.

The todos are the top-level list items of the roadmap's `TODOs` section, `<n>. [<mark>] <title
and links>` with the indented lines below them; the `Ideas` section and everything else outside
the TODOs section are not todos. `roadmap.py todos --roadmap <roadmap>` lists them as JSON in
roadmap order, each with its `number` (as written), `mark`, `specs` and `plans`. If it exits 1,
such as for a roadmap without a TODOs section, show what it said, tell the user that
/roadmap:fix-roadmap brings the roadmap into shape, and stop.

Take the named todo, the one whose `number`, letters left out, is the number named; without a
number, the first todo whose `mark` is `s` (`[s]`, specified), skipping `[r]` todos, whose
plan's final review is running, also when they have specs without a plan. A spec is planned
when a plan link (`plan`, or `plan ✓` for a finished plan) follows it before the next spec
link: pick the todo's first spec that is not.
If the named todo has none, or there is no such todo, say so and stop. Read the spec, and find
the relevant code sections. Write no code while you plan.

/roadmap:auto-build gives each task to a fresh `task-builder` subagent that knows only the
repository and this plan, runs up to three at once where the plan allows, and stops at each
checkpoint that needs a human. It builds a todo's plans one after another, in the order the
todo links them, and lands each one on its own. Plan for that.

## Tasks

1. Map the dependency graph between the components, then slice the work vertically: each task
   makes one narrow path work end to end, through every layer it needs, and can be tested on
   its own. Never one layer at a time.
2. Size each task for one fresh agent: about one to five files and at most three acceptance
   criteria. A task with "and" in its title is two tasks.
3. Changes to existing code that make the work easier come first, as tasks of their own; then
   the riskiest tasks, which may prove the approach wrong. Every task leaves the build green.
4. A mechanical change to something used everywhere (renaming or retyping it) can't land green
   in one slice: add the new form beside the old, move the users over in batches of one task
   each, then remove the old form in a task that depends on every batch.
5. Give each task a heading `Task <n>: <title>`, numbered in plan order, and below it:
   - **Description:** one paragraph on what it achieves.
   - **Acceptance criteria:** checkboxes, each specific and testable, naming the spec's success
     criteria it covers.
   - **Verification:** the tests and the seam they use, from the spec's test seams (without
     one, name the highest public interface that shows the behavior), plus build and linter; a
     manual check only where nothing else can tell.
   - **Dependencies:** exactly the tasks it needs, such as `Tasks 1–3`, or `None`. auto-build
     runs tasks at the same time only where these lines allow; tasks that change the same files
     depend on each other.
   - **Files likely touched:** the files, as far as you can tell.

## Checkpoints

Add a checkpoint after each phase of two to four tasks and at the end of the plan, with a
heading `Checkpoint <n>: <title>` and its objectives as checkboxes. At every checkpoint
auto-build compares the work with the spec and fixes the clear-cut findings itself. It approves
a checkpoint without a human when a command or the repository decides every objective (builds,
test runs, sanitizers, formatters, linters, greps, size limits, every success criterion having a
test) and that review leaves nothing for the user; it stops for the user at any other. Word each
objective so its kind is plain: a check names its command; a human check says what the user
reviews, runs or decides. The plan's last checkpoint is where the work is compared with the
whole spec, so end every plan with one.

## Review and writing

Show the user the tasks (number, title, dependencies, what each delivers) and the checkpoints,
and ask whether the granularity fits, whether each dependency is real, and what to merge or
split. Iterate until they approve.

The plan starts with a link to its spec, an overview, and the design decisions the spec left to
it; then the tasks and checkpoints in build order, then the risks and how the plan meets them.

Once approved, write the plan to file beside its spec, named after the spec with `-plan`:
`58-csv-export-plan.md` for the spec `58-csv-export.md`. In the same turn, add the link
`[plan](<path relative to the roadmap's directory>)` to the todo right after the link to its
spec, and change nothing else there but the mark. Mark the todo `[p]` in the roadmap, in
backticks if its mark has them, only when every spec linked to it has a plan; otherwise it stays
`[s]`. A `[r]` todo keeps its mark: /roadmap:auto-build gives it back when it finishes the plan
it is landing. The roadmap update is part of writing the file. It is never a separate step
waiting for another approval, and no turn ends with a plan file the roadmap does not link.
