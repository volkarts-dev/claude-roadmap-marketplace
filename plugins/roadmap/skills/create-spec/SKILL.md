---
name: create-spec
description: Create a spec of a todo on the roadmap, the next open one, the one named by its number, or a new one described in the arguments
disable-model-invocation: true
argument-hint: "[roadmap] [todo number | description of a new todo]"
---

`roadmap.py` stands for `python3 "${CLAUDE_SKILL_DIR}/../auto-build/roadmap.py"`. Find the
roadmap with `roadmap.py path`, given `--roadmap` with the first argument if it ends in `.md`,
else with the roadmap the project's CLAUDE.md names, if it names one: it prints the roadmap's
path from the repository root, `<roadmap>` from then on, on its second line the plans
directory, `<plans>` from then on, and on its third the done roadmap's. If it exits 1, show
what it said and stop. Links in the roadmap are relative to its
directory. The rest of the arguments name the todo: a number, or a number with letters (`F58`,
`f58`: the number counts), names the todo with that number; any other text describes a new
todo; without them, the todo is the next open one.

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
roadmap order, each with its `number` (as written), `mark`, `line`, `specs` and `problem`. If
it exits 1, such as for a roadmap without a TODOs section, show what it said, tell the user
that /roadmap:fix-roadmap brings the roadmap into shape, and stop.

- A named todo is the one whose `number`, letters left out, is the number named. If there is
  none, say so and stop. If it has a spec already, say so and ask whether to write another one
  for it; on no, stop.
- A new todo: add the line `<n>. [ ] <short title>` at the end of the TODOs section, the title a
  few words from the description, `<n>` one more than the highest number in the TODOs section
  and in the done roadmap (letters in a number don't count). Then spec it as below; the
  description is what it asks for.
- Without either, take the first todo whose `mark` is `" "` (open, `[ ]`). If there is none,
  say so and stop.

If the todo has a `problem` (no number, or one another todo has too), tell the user to run
/roadmap:fix-roadmap, which numbers the todos, and stop: the spec's file name needs the number.

Read the todo's lines from its `line` on. Read CLAUDE.md, the docs it points to and the code the
todo touches before you ask anything. The spec gets built by agents that work unattended and
know only the repository: whatever one of them would have to guess belongs in this interview.

## Asking the user

Ask every question of this skill, in the interview and outside it, with the `AskUserQuestion`
tool: the user answers in a dialog, picking an option or typing an answer of their own. This
skill is your instruction to use that tool here. A turn that waits for the user ends with this
dialog, never with a question in prose; the run's last turn ends with the handover ("Handing
over").

- At most four questions per call; more take several calls, one after another.
- Each question stands on its own, since the dialog can hide what you wrote before it: it names
  what it is about (the todo, the behavior, the file) and what you found that bears on it.
- `header` at most 12 characters. Two to four options, exclusive unless `multiSelect` is set
  for answers that combine; your recommended answer first, its label ending in
  ` (Recommended)`; each option's `description` says what follows from it.
- The dialog adds its own "Other" for a typed answer: offer no such option. A question without
  natural choices, such as a number or a name, offers your recommendation and one or two
  plausible alternatives.

If the tool is not available, ask the same questions as text, numbered, each with your
recommended answer, worded so that "yes" accepts it, and wait for the answers.

## Interview

1. Start with one sentence on what you think the todo asks for, and what is still open.
2. Map the decisions as a tree: each one opens the decisions that depend on it. Ask in rounds
   ("Asking the user"). A round asks every open question whose prerequisites are settled. A
   question that depends on one still open in this round waits for a later round. Wait for the
   answers, then ask the next round.
3. Facts are yours to find, decisions are the user's. Look up what the repository, its docs or
   its tools can tell you (a subagent for a wide search) instead of asking. When the user says
   how something works and the code disagrees, say so.
4. An answer that names a quality instead of an outcome ("fast", "robust", "the usual way")
   settles nothing yet: ask for the number, the case or the behavior that shows it.
5. Cover what "The spec" needs. Settle "ask first" boundaries now where you can: the build
   can't ask, and a task-builder that reaches one reports blocked.
6. The interview is done when no question is open and nothing is silently assumed.

If the todo bundles several capabilities that could ship and be tested apart (success criteria
fall into separate groups, each with its own users or data), first propose a capability map and
get it approved: a table of modules, each with a stable id, its responsibility and the modules it
depends on, without cycles, and the build order. Then interview and spec each module in that
order, one spec per module.

## The spec

Write it in the project's terms, under these headings:

- **Problem**: what is wrong or missing today, and for whom.
- **Solution**: the behavior that solves it, as the user sees it.
- **Success criteria**: numbered, each specific and checkable by a test or a command. What must
  not change belongs here too.
- **Test seams**: the public interfaces where tests observe the behavior, what each catches and
  misses, and the existing tests to follow. Prefer existing seams, as high and as few as
  possible; propose a new one only where none reaches the behavior.
- **Design decisions**: the modules and interfaces to add or change, data formats and
  contracts, and the reason where there was a real choice. No file paths or code, except a
  snippet that states a decision more exactly than prose (a type, a schema, a state machine).
- **Boundaries**: always / ask first / never, only what CLAUDE.md doesn't already say.
- **Out of scope**: one line each: what, and why it waits.

Don't repeat the commands, project structure or code style CLAUDE.md gives; name them only where
the spec changes them.

## Review and writing

Show the spec in your reply, then ask for approval with the options `Approve` and `Revise`; a
typed answer says what to change. Only `Approve` or a typed, explicit yes approves it: on
`Revise` alone, ask what to change; on "sounds good" or "whatever you think", ask what they
would refine, or offer two concrete options. Once approved,
write the spec to file in `<plans>`, named `<n>-<slug>.md`: `<n>` the todo's number without
letters, `<slug>` a few words of its title in lower case joined by `-`, such as
`58-csv-export.md`. Several specs of one todo are its parts, `<n>.<part>-<slug>.md`, numbered
from 1 (`58.1-csv-reader.md`, `58.2-csv-writer.md`); a todo that has a spec already gives the
next one the part after the highest it has, 2 after an unnumbered one. Specs stay in
`<plans>` when they are done.

In the same turn, add the link `[spec](<path relative to the roadmap's directory>)` to the
todo's lines, beside its other links, and mark it `[s]` in the roadmap, in backticks if its mark
has them, unless it is `[r]`: /roadmap:auto-build gives that mark back when it finishes the plan
it is landing. Change nothing else there. With several specs, link each one when you write it.
The roadmap update is part of writing the file. It is never a separate step waiting for another
approval, and no turn ends with a spec file the roadmap does not link. If a written draft still
awaits review, link it anyway: the review changes the file, and a rejected draft loses its file
and its link.

## Handing over

End every run with a handover, the last lines of your final reply, also a run that stops early
or writes no spec: the user reads there that the run is over, how it ended and what to run
next. A reply without it waits for the user in the dialog ("Asking the user"). Write it from
`roadmap.py todos --roadmap <roadmap>`, run again once the roadmap is updated. A command it
names carries the roadmap argument the user gave, if any, before the number. It follows a
horizontal rule (`---` on a line of its own, between empty lines): a status line, then three
list items.

- The status line, in bold up to its colon: `✓ /roadmap:create-spec finished:` when the run
  did what it was asked or found nothing to do, then what it did in a few words, such as
  `**✓ /roadmap:create-spec finished:** spec 58-csv-export.md written`; `✗
  /roadmap:create-spec stopped:` when something kept it from that, then why, such as `draft
  not approved`, `no todo 58` or `todo without a number`.
- **Changed:** each spec written, by path, and the todo's number and mark; or `nothing`, and
  for a draft not approved, that its file and link are removed.
- **Next:** one command, in backticks, and what it does:
  - a spec written: `/roadmap:create-plan <n>`, which plans the todo's first spec without a
    plan, one spec per run;
  - a roadmap without a TODOs section, or a todo with a `problem`: `/roadmap:fix-roadmap`;
  - `roadmap.py path` refused: what to correct, such as the path given;
  - a draft not approved, or an interview the user broke off: `/roadmap:create-spec <n>`,
    which starts again;
  - nothing to spec (no open todo, a number no todo has, no other spec wanted): the first that
    applies of `/roadmap:create-plan <n>` for the first `[s]` todo, `/roadmap:auto-build`
    when a todo is `[p]`, and `/roadmap:create-spec <description>`, which adds a todo.
- **Roadmap:** the todos of the TODOs section by mark, with their numbers, such as `59, 61
  open · 58 specified · 57 planned · 60 in review`. With none open, specified or planned, say
  plainly that nothing is left to spec, plan or build, and name the todos in review, which
  /roadmap:auto-build lands; with no todo at all, that the roadmap is done; without a TODOs
  section, that it has none.
