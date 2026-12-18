---
name: fix-roadmap
description: Bring the roadmap into the layout the roadmap skills read. Moves done todos to the done roadmap, moves every spec and plan the roadmap links into the plans directory (also out of roadmap 2.0's plans/work/ and docs/done/) and fixes the links to them, numbers the todos of the TODOs section in order and renames their files to match, and offers to restructure a roadmap that has no TODOs section.
disable-model-invocation: true
argument-hint: "[roadmap]"
---

`roadmap.py` stands for `python3 "${CLAUDE_SKILL_DIR}/../auto-build/roadmap.py"`. It works
from any directory of the repository, always on the main checkout's roadmap. Find the roadmap
with `roadmap.py path`, given `--roadmap` with the argument if there is one, else with the
roadmap the project's CLAUDE.md names, if it names one: it prints the roadmap's path from
the repository root, `<roadmap>` from then on, then the plans directory and the done roadmap,
one per line; pass the roadmap to `roadmap.py` as `--roadmap <roadmap>`, right after the
command name. If it exits 1, show what it said and stop.

The roadmap lives in the main checkout. If the current directory is under `.claude/worktrees/`
(a todo's worktree of /roadmap:auto-build), first leave it with the `ExitWorktree` tool and
`action: "keep"`: inside a worktree the session may not change the main checkout's files, and
the tool does nothing when the session never entered one. This skill is your instruction to use
that tool here. If the current directory is still under `.claude/worktrees/` then (the session
was started there), read and write the roadmap under `<root>`, the first line of `git worktree
list`, instead.

## The layout

- The section whose heading text is `TODOs` holds the todos, up to the next heading of the same
  or a higher level: one flat list, each todo a top-level list item `<n>. [<mark>] <title and
  links>`, with the indented lines below it; a mark in backticks counts too. The section
  `Ideas` lists possible todos that no skill considers. Apart from "Restructuring" and the
  links to files that `fix` moves, no skill reads or changes anything outside the TODOs
  section.
- Marks: `[ ]` open, `[s]` specified, `[p]` planned, `[r]` in review, `[x]` done.
- A link whose text is `spec` is a spec, one whose text is `plan` is a plan, one whose text is
  `plan ✓` is a finished plan; other links are neither.
- Specs and plans are in the plans directory, the second line of `roadmap.py path`:
  `docs/plans/`, unless the links of the TODOs section lead to another one. They are named
  after the todo's number, `<n>[.<part>]-<slug>.md` and `<n>[.<part>]-<slug>-plan.md`, and
  stay there when they are done.
- Done todos are in the done roadmap, `old_roadmap.md` in the plans directory (the third line
  of `roadmap.py path`). They keep their old form there: under the headings they had, with
  their labels as written (`57.`, `F57.`; a done todo without one gets the next number), their
  files with their names.
- `fix` moves every spec and plan that the TODOs section or the done roadmap links into the
  plans directory, and fixes the links to them: those of the layout of roadmap 2.0
  (`plans/work/` and `plans/done/` beside the roadmap, `docs/done/`) and any other outside
  the plans directory. Roadmap 2.0's done roadmap, `docs/done/<roadmap file name>`, becomes the
  done roadmap, or joins its end when there is one already. A plan of roadmap 2.0 in
  `docs/done/` or `plans/done/` was finished: its link becomes `plan ✓`.
- The first todo of the TODOs section has one more than the highest number in the done roadmap
  (letters don't count; 1 when there is none), each following todo one more than the one above
  it.
- A todo's build in /roadmap:auto-build keeps the name it was claimed under when its number
  changes, and its files keep theirs: auto-build finds the build by its plans.

## Fixing

1. Run `roadmap.py fix --dry-run`.
2. If it exits 1 because the roadmap has no TODOs section, offer to restructure it (see
   "Restructuring"). Any other exit status 1: show the user what it said and stop.
3. If it prints `nothing to fix`, say so and stop.
4. Note whether `git status --porcelain -- <roadmap>`, run in the main checkout, lists the
   roadmap, then run `roadmap.py fix`. The user's command is the request: don't ask again. If
   it exits 1, show what it said and stop; it changed nothing.
5. Report in a few lines, before the handover ("Handing over"), which names the commits:
   - the todos moved to the done roadmap (`done`), the sub-headings of the TODOs section it
     removed (`removed heading`), roadmap 2.0's done roadmap moved or merged into the done
     roadmap (`moved`, `merged`), the files moved into the plans directory (`moved`) and
     renamed (`renamed`), the plans it marked finished (`finished`), and the links to
     missing files it only rewrote (`relinked`);
   - the files it left alone: those of a todo whose build still uses them (`not moved …`,
     `not renamed … (its build roadmap/<slug> uses it)`), which a later run moves and
     renames once that build is released; and the directories of roadmap 2.0's layout with
     files nothing links (`left <n> unlinked files in <dir>`), for the user to move or
     delete;
   - the files whose links it did not fix because they have uncommitted changes (`not
     relinked <file> (uncommitted changes)`): their links to the moved and renamed files
     still name the old paths, for the user to fix;
   - the numbers changed, old → new (`renumbered`, `numbered`), and the builds that keep their
     old name: /roadmap:auto-build still finds them by their plans. The numbering starts
     after the highest done number, so a todo that waited while later ones were done can move
     far up: warn about each open todo whose number grew by 10 or more, since its old number
     in notes, commit messages and other documents now means another todo or none;
   - the todos whose text mentions a number that changed: grep the TODOs section for each old
     number as a word (such as "Needs 57"), and name each todo and the number; change nothing;
   - if `git status` listed the roadmap, that its uncommitted lines went into the commit.

## Restructuring

1. Show the user an outline of the roadmap with a `TODOs` section:
   - Todos in one section, or in none: a `TODOs` section, at the level of its other sections
     and where its first todo is now, holding every todo line, with the lines below it, in
     roadmap order, done ones included (`fix` moves them to the done roadmap).
   - Todos in several sections, such as categories `## A. …` to `## F. …` numbered straight
     through: a new `## TODOs` heading where the first of them starts, and below it each of
     these sections as it is, demoted one level (`### A. …` to `### F. …`, their own
     sub-headings too). `fix` then moves each done todo, under its old heading, to the done
     roadmap, and removes the sub-headings: the TODOs section becomes one flat list.
   - An `Ideas` section for the items the user names as ideas, with your recommendation of
     which items look like ideas rather than todos; a section that already holds ideas, such
     as `## G. Ideas`, becomes `## Ideas`.
   - Everything else stays where it is; say which headings that leaves empty. Each todo line
     keeps its old label, also one with a section letter (such as `F57`): `fix` numbers the
     open todos, and the done ones keep theirs in the done roadmap.
2. Ask whether to restructure it with the `AskUserQuestion` tool, which shows the user a
   dialog; this skill is your instruction to use that tool here. The question stands on its
   own, since the dialog can hide the outline: it names the roadmap, says that it has no
   `TODOs` section and that the restructure is committed on its own, before the fix. Options
   `Restructure` and `Leave it`, each with a `description` of what follows; the dialog's
   own "Other" takes changes to the outline, such as items to make ideas or not: show the
   changed outline and ask again. Without the tool, ask as text, worded so that "yes"
   accepts it, and wait for the answer. Only `Restructure` or a typed, explicit yes approves
   it; on anything else, stop. Then write the roadmap as shown, changing nothing else, and
   commit it at once, on its own, so that `git revert` can undo it
   apart from the fix: `python3 "${CLAUDE_SKILL_DIR}/../auto-build/state.py" commit --main
   --changed -m "roadmap: restructure" -- <roadmap>`. It commits the whole
   roadmap file, with any lines the user had not committed, and prints the commit's hash:
   tell the user. If it exits 1, show what it said and stop. Then run the dry run again
   ("Fixing" step 1).

## Handing over

End every run with a handover, the last lines of your final reply, also a run that stops early
or changes nothing: the user reads there that the run is over, how it ended and what to run
next. Write it from `roadmap.py todos --roadmap <roadmap>`, run again at the end. A command it
names carries the roadmap argument the user gave, if any. It follows a horizontal rule (`---`
on a line of its own, between empty lines): a status line, then three list items.

- The status line, in bold up to its colon: `✓ /roadmap:fix-roadmap finished:` when the
  roadmap is in shape (`fix` committed, or printed `nothing to fix`), then what it did in a
  few words, such as `**✓ /roadmap:fix-roadmap finished:** 3 todos done, 12 renumbered`; `✗
  /roadmap:fix-roadmap stopped:` when it is not, then why, such as `restructure not
  approved` or what `roadmap.py` refused.
- **Changed:** the commits, by hash, the restructure's first, and that `git revert` undoes
  them, the last one first; or `nothing`.
- **Next:** one command, in backticks, and what it does:
  - `roadmap.py path` or `fix` refused: what to correct, such as the path given;
  - the restructure not approved: `/roadmap:fix-roadmap`, once the roadmap has a `TODOs`
    section;
  - otherwise the first that applies of `/roadmap:auto-build` when a todo is `[p]`,
    `/roadmap:create-plan <n>` for the first `[s]` todo, `/roadmap:create-spec` when a
    todo is open, and `/roadmap:create-spec <description>`, which adds a todo.
- **Roadmap:** the todos of the TODOs section by mark, with their numbers, such as `59, 61
  open · 58 specified · 57 planned · 60 in review`. With none open, specified or planned, say
  plainly that nothing is left to spec, plan or build, and name the todos in review, which
  /roadmap:auto-build lands; with no todo at all, that the roadmap is done; without a TODOs
  section, that it has none.
