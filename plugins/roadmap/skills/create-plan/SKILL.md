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
the relevant code sections. Write no code while you plan. Settle with the user what the plan
decides that only they can ("Questions") before you show the tasks.

/roadmap:auto-build gives each task to a fresh `task-builder` subagent that knows only the
repository and this plan, runs up to three at once where the plan allows, and stops at each
checkpoint that needs a human. It builds a todo's plans one after another, in the order the
todo links them, and lands each one on its own. Plan for that.

## Asking the user

Ask every question of this skill, the plan's review included, with the `AskUserQuestion` tool:
the user answers in a dialog, picking an option or typing an answer of their own. This skill is
your instruction to use that tool here. A turn that waits for the user ends with this dialog,
never with a question in prose; the run's last turn ends with the handover ("Handing over").

- At most four questions per call; more take several calls, one after another.
- Each question stands on its own, since the dialog can hide what you wrote before it: it names
  what it is about (the task, the dependency, the file) and what you found that bears on it.
- `header` at most 12 characters. Two to four options, exclusive unless `multiSelect` is set
  for answers that combine; your recommended answer first, its label ending in
  ` (Recommended)`; each option's `description` says what follows from it.
- The dialog adds its own "Other" for a typed answer: offer no such option. A question without
  natural choices, such as a number or a name, offers your recommendation and one or two
  plausible alternatives.

If the tool is not available, ask the same questions as text, numbered, each with your
recommended answer, worded so that "yes" accepts it, and wait for the answers.

## Questions

The build can't ask: a task-builder that meets an open decision guesses or reports blocked.
A question costs the user a click, a guess they would not have made costs a build. So before
you show the tasks, ask ("Asking the user") about every decision the plan makes that only the
user can make and that the spec and the repository leave open.

1. Start with one sentence on what the spec asks for and what the plan still has to decide.
2. Ask in rounds: a round asks every open question whose prerequisites are settled; wait for
   the answers, then ask the next round. Such as:
   - a design decision the spec left to the plan where there is a real choice: a library, a
     data format, where new code goes, what to reuse;
   - what comes first where the spec doesn't say: the riskiest part, or what the user wants
     to see working first;
   - where the user wants to look at the work themselves: a checkpoint with a human check
     stops the build until they approve it, one of automated checks doesn't;
   - how to verify what the spec's test seams don't reach: a manual check, or a new seam;
   - a success criterion or boundary the plan can't meet as written, or a spec the code
     contradicts: say what you found and offer the ways on.
3. Facts are yours to find: look up what the repository, its docs or its tools tell you
   instead of asking. The slicing and sizing of the tasks ("Tasks") is yours too; where you
   doubt it, ask in the review.
4. When nothing is open, say so in one line and show the tasks.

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

Show the user the tasks (number, title, dependencies, what each delivers) and the checkpoints
in your reply. Then ask ("Asking the user"), in one call, whether to approve the plan, with the
options `Approve` and `Revise`, and in up to three more questions where you doubt it yourself:
a task to split or merge, a dependency that may not be real, a checkpoint that may need a human
or not, your recommendation first. Only `Approve` or a typed, explicit yes approves it. An
answer that changes the plan comes first, also beside `Approve`: change the plan, show what
changed and ask again. On `Revise` alone, ask what to change: the granularity, a dependency,
what to merge or split. Iterate until they approve.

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

## Handing over

End every run with a handover, the last lines of your final reply, also a run that stops early
or writes no plan: the user reads there that the run is over, how it ended and what to run
next. A reply without it waits for the user in the dialog ("Asking the user"). Write it from
`roadmap.py todos --roadmap <roadmap>`, run again once the roadmap is updated. A command it
names carries the roadmap argument the user gave, if any, before the number. It follows a
horizontal rule (`---` on a line of its own, between empty lines): a status line, then three
list items.

- The status line, in bold up to its colon: `✓ /roadmap:create-plan finished:` when the run
  did what it was asked or found nothing to do, then what it did in a few words, such as
  `**✓ /roadmap:create-plan finished:** plan 58-csv-export-plan.md written`; `✗
  /roadmap:create-plan stopped:` when something kept it from that, then why, such as `plan
  not approved` or `no todo 58`.
- **Changed:** the plan written, by path, with its spec and its number of tasks and
  checkpoints, and the todo's number and mark; or `nothing`.
- **Next:** one command, in backticks, and what it does:
  - the todo still has a spec without a plan: `/roadmap:create-plan <n>`, which plans it;
  - every spec of the todo has a plan: `/roadmap:auto-build <n>`, which builds it, an `[r]`
    todo once its plan in review has landed; a session that builds the todo already takes the
    new plan up by itself before its next step. When the todo waits for one that is not done
    (its lines, such as `Needs 57`, or the plan's dependencies name it), say so and name
    `/roadmap:auto-build` instead, which takes the todos in order;
  - a roadmap without a TODOs section: `/roadmap:fix-roadmap`;
  - `roadmap.py path` refused: what to correct, such as the path given;
  - a plan not approved: `/roadmap:create-plan <n>`, which starts again;
  - nothing to plan (no `[s]` todo, or the named todo has no spec without a plan): the first
    that applies of `/roadmap:create-spec <n>` for a named todo without a spec,
    `/roadmap:auto-build` when a todo is `[p]`, `/roadmap:create-spec` when a todo is open,
    and `/roadmap:create-spec <description>`, which adds a todo.
- **Roadmap:** the todos of the TODOs section by mark, with their numbers, such as `59, 61
  open · 58 specified · 57 planned · 60 in review`. With none open, specified or planned, say
  plainly that nothing is left to spec, plan or build, and name the todos in review, which
  /roadmap:auto-build lands; with no todo at all, that the roadmap is done; without a TODOs
  section, that it has none.
