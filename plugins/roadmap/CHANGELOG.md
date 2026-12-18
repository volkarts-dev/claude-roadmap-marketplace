# Changelog

## 2.2.1 (2026-12-18)

More questions in the dialog, and a clear end to every run.

- `/roadmap:auto-build` asks with the `AskUserQuestion` dialog wherever it stops, once no
  subagent runs: a checkpoint (`Approve`, `Fix findings`, `Verify it`, `Stop`), findings
  before landing (`Land it`, `Fix findings`, `Stop`), new or changed steps from a sync
  (`Confirm`, `Revise`), a blocked or failed task, a merge that wasn't verified, a todo held
  by another session or a leftover branch, and `Retry` / `Stop` at every other stop. A
  typed answer still works everywhere. `Fix findings` hands the findings that are not set
  aside to a fix. A decision the user gives for a blocked task goes into the plan as a
  `- Note:` line under the task's boxes before it runs again. `Stop` ends the run; the next
  run asks again where it stopped.
- `/roadmap:create-plan` asks before it shows the tasks ("Questions"): design decisions the
  spec left open, what comes first, where the user wants to look at the work (a human
  checkpoint), how to verify what no test seam reaches, and a spec the code contradicts.
- `/roadmap:fix-roadmap` asks for the restructure in the dialog (`Restructure`, `Leave it`).
- Every skill ends every run with a handover that starts, after a rule, with a bold status
  line: `✓ /roadmap:<skill> finished: …` or `✗ /roadmap:<skill> stopped: …`. A reply
  without it waits for the user. Its first item is **Changed** (was **Done**, which read
  `Done: Nothing changed` on a run that stopped); `auto-build` lists the plans **Landed**
  in the run instead. `auto-build` and `fix-roadmap` get the handover too, with **Next** and
  **Roadmap** as in the other skills, and `auto-build` announces each landed plan in a
  line that starts with `✓`.

## 2.2.0 (2026-12-17)

Review rounds converge. Each automatic round was a fresh review of the whole work, built to
surface findings for a person, so every round found something new and few builds got to a
clean review.

- One review, one fix, one review of the fix. At a checkpoint and before a plan lands, the
  work is reviewed once, its clear-cut findings get one automatic fix, and the review after
  it gets that fix's commit alone: `checkpoint-reviewer`, given the earlier review, checks
  that the fix answers its findings completely without breaking the spec and carries the
  earlier `[ask]` findings over; `code-review` gets `high <the fix's full commit hash>`,
  for which a bug in the plan's other code is `pre_existing`. What that review finds goes
  to the user. This replaces up to two automatic rounds. A fix the user asks for has its
  commit reviewed the same way, its findings go to the user too, and it no longer starts the
  automatic rounds again: the automatic fix runs only while a checkpoint or landing has no
  fix. The user sees every fix so far.
- task-builder fixes the class, not the instance: for each finding that reproduces it names
  the rule broken (a spec line, an invariant of the code), looks through the plan's work for
  other places that break it the same way and fixes those too, each with a test, preferring
  one fix that makes the rule hold by construction (one check every path goes through, an
  allowlist rather than a blocklist), and names them in `NOTES`. "Keep the change small"
  is gone.
- Declined findings don't come back as rounds. Where a finding doesn't reproduce, task-builder
  leaves a short comment at the spot, or a test that pins the behaviour, for the next
  reviewer. A finding that matches one a fix of the same checkpoint or plan declined (same
  file, same claim, named in its `NOTES`) is set aside: it goes to the user and starts no
  fix, and a review left with only such findings counts as having none.
- `checkpoint-reviewer` tags a test `[fix]` only when it stands for a named acceptance
  criterion and doesn't fail when that criterion's main path breaks; a test that misses some
  other change is `[ask]` at most.
- State: the entries of a checkpoint's `fixes` and of `land_fixes` get `notes` (the fix's
  `NOTES`) and `"reviewed": true` once a review has covered their commit; `land_review`
  is the result of the last review, of the plan's work or of a fix. In a build of 2.1 that
  is still under way, a last fix without `reviewed` has its commit reviewed once more.

A clear handover in `/roadmap:create-spec` and `/roadmap:create-plan`.

- Every run ends with three lines, also a run that stops early or writes nothing: **Done**
  (the spec or plan written, the todo's mark, or why nothing changed), **Next** (the one
  command to run now, with the todo's number and the roadmap argument given, such as
  `/roadmap:create-plan 58` after a spec, `/roadmap:auto-build 58` once every spec of the
  todo has a plan, `/roadmap:fix-roadmap` for a roadmap it can't use) and **Roadmap** (the
  todos left by mark, or that nothing is left to spec, plan or build).
- `/roadmap:create-plan` asks with the `AskUserQuestion` dialog too: the plan's approval
  (`Approve`, `Revise`) together with its own doubts about the slicing and the dependencies,
  and what the spec leaves open for the user. In both skills a turn that waits for the user
  ends with the dialog, never with a question in prose.
- `/roadmap:create-spec` without a todo number says so, and hands over, when no todo is open.

## 2.1.1 (2026-12-16)

- `/roadmap:create-spec` asks its questions with Claude Code's `AskUserQuestion` dialog: the
  interview, the capability map, a second spec for a todo and the spec's approval
  (`Approve` / `Revise`). At most four questions per dialog, so a bigger round takes several;
  the recommended answer is the first option, and "Other" takes a typed answer. Without the
  tool it asks as before, numbered questions as text.

## 2.1.0 (2026-12-15)

- New default paths. The roadmap is `docs/roadmap.md` unless the skill's argument or the
  project's CLAUDE.md names another (no more search through `ROADMAP.md`, `docs/ROADMAP.md`
  and `roadmap.md`). Specs and plans are in the plans directory, `docs/plans/` unless the spec
  and plan links of the TODOs section lead elsewhere (the directory at or above them with an
  `old_roadmap.md`, else the one most of them are in; without links, the directory of the
  repository's only `old_roadmap.md`). The done roadmap is `old_roadmap.md` in the plans
  directory. `roadmap.py path` prints the roadmap, the plans directory and the done roadmap,
  one per line; `create-spec` writes into the plans directory, `create-plan` beside the spec.
- Specs and plans no longer move when they are done. When a plan lands, `roadmap.py finish`
  makes its link `[plan ✓](…)` (`finished <plan>`) and moves a todo with nothing left to build
  to the done roadmap as `[x]`; a todo's current plan is its first plan whose link is not
  `plan ✓`. `roadmap.py todos` lists the finished plans as `done_plans`.
- `/roadmap:fix-roadmap` migrates: it moves every spec and plan the TODOs section or the done
  roadmap links outside the plans directory, or in roadmap 2.0's `plans/work/`, `plans/done/`
  or `docs/done/`, into the plans directory, renumbering open todos' files on the way, makes
  `docs/done/<roadmap file name>` the done roadmap (or appends it to an existing one), marks
  the links of plans that were in 2.0's archives `plan ✓`, and fixes the links to all of them:
  in the roadmap, outside the TODOs section too, in the done roadmap, in the moved files and
  in the repository's other files. It leaves the files of a todo whose build uses them
  (`not moved`). Until it runs, a plan in `docs/done/` or `plans/done/` counts as finished.
  Run it once after updating.
- `state.py update` also counts files under the plans directory as planning files.

## 2.0.0 (2026-12-15)

- Each todo is built on its own branch, `roadmap/<label>`, in its own git worktree under
  `.claude/worktrees/` of the main checkout, branched from the branch checked out there (the
  base). The coordinator enters the worktree with `EnterWorktree`; its task-builders get the
  worktree and check that they are in it before anything else. Sessions no longer share a
  working tree, and their commits no longer interleave on one branch. The roadmap is read
  and changed only in the main checkout. Hosts and containers that share a working tree need
  the repository at the same absolute path, or git 2.48 or later on every side with
  `worktree.useRelativePaths` (INSTALL.md "Hosts and containers").
- Safe in a worktree-isolated session, where Claude Code refuses commands that run in the
  main checkout or point git at it and edits of its files: no skill runs `git -C <root>` or
  `cd <root>`; `state.py` and `roadmap.py` run git in the main checkout themselves, a session
  stuck in a worktree releases with `state.py release --keep` from inside, and
  `create-spec`, `create-plan` and `fix-roadmap` leave a worktree with `ExitWorktree` before
  they write.
- A worktree has only committed files: before it claims a todo, and before an `update` that
  is to bring in a plan written later, auto-build commits the todo's spec and plan files and
  the whole roadmap file on the base, those of them that changed (`state.py commit --main
  --changed --base <base>`).
- The build state is per todo: `.build/state.json` in the todo's worktree (`"version": 2`),
  with the todo's `owner` in place of the shared list of claims. A todo's holder can also be
  `free`, after it was released without its worktree being removed. `/.build/` and
  `/.claude/worktrees/` go into the repository's `info/exclude`. Sessions share only the
  roadmap, git and two lock files in the git directory.
- `state.py update` merges the base into a todo's branch when a session enters the todo and
  before a plan lands. A merge that conflicts, or that brings in more than the roadmap, files
  under `plans/` beside it and files under `docs/done/` (for one that doesn't, `update` adds
  `planning files only` to its output), goes to `task-builder` with the new kind `merge`,
  which resolves conflicts so that both sides' intent survives and runs the builds, tests
  and linter. It may report done with a failure that also exists without the merge, named in
  `NOTES`; the user can also accept a clean merge that failed it. A merge left in progress
  (after `/clear`) is verified like any other.
- Each plan lands on its own. A todo's plans are built one after another, in the order its line
  links them; when every step of a plan is finished, auto-build marks the todo `[r]`, updates
  the branch, has the plan's work code-reviewed, and `state.py land --plan <plan>` merges the
  branch into the base with a merge commit, its subject `<label>: <title> (<plan>)` (the title
  being the line's first bold text, or its text up to the first `:` or `.`), that records the
  finished steps of that plan not landed yet and sets `landed` on them and on the state; a step
  with `landed` can't be changed any more. Then `roadmap.py finish` moves the plan, and its
  spec once all the spec's plans are done, to `docs/done/`, fixes the links to them, and moves
  a todo with nothing left to build to the done roadmap as `[x]` (any other gets `[s]` or `[p]`
  back), in one commit in the main checkout. The session goes on with the next plan in the same
  worktree; after the last one `state.py release` removes the worktree and the branch. A build
  resumed after `/clear` whose plan landed but was not finished goes on with `finish`; one
  whose roadmap line is gone lands nothing and is released. A plan the user took out as a whole
  stays in `plans/work/`, and the build says so.
- `state.py`: `init` takes no roadmap; `claim` takes `--roadmap` and prints the worktree;
  `set`, `edit` and `commit` take the todo; `release` takes `--keep`, also from inside the
  worktree; new `update`, `land`, `commit --main` and `get` (a todo's state, one step or one
  field as JSON, read-only). `show` also prints each worktree's plans and flags (unverified
  merge, land review stored, land approved, steps awaiting review). `commit <todo>` and
  `update` refuse a todo the session doesn't hold. `update` removes `land_review` and
  `land_approved` whenever it changes the branch, unless it brought in planning files only,
  also after a merge whose conflicts were in planning files only. `claim` refuses a name
  whose worktree builds a todo with other plans (`builds another todo`), and a branch left
  without a worktree that has commits its base lacks (`--take-over` reuses it). `release`
  removes the worktree and the branch only when the branch is in its base, every step is
  dropped or landed and nothing uncommitted or untracked is left; otherwise it keeps them,
  frees the todo and says why, so unlanded work is never lost. A commit that fails puts the
  index back as it was. `commit --main --changed` commits only the named files that changed,
  untracked ones included, and `--base` refuses unless that branch is checked out. Exit
  status 1 now also for usage errors; 2 only for a refused claim; 3 a merge is needed or has
  conflicts.
- Checkpoint verification and `checkpoint-reviewer` no longer work around other sessions'
  changes in the tree.
- New roadmap layout. The todos are the top-level list items of a section whose heading text
  is `TODOs` (any level), one flat list of `<n>. [<mark>] <title and links>` with the
  indented lines below them, marks also in backticks; an `Ideas` section lists possible
  todos. No skill or script reads or changes anything outside the TODOs section. A todo's
  label is its plain number (`57`): section letters (`F57`) are gone. Only a link whose text
  is `spec` is a spec and only one whose text is `plan` is a plan: `create-spec` writes
  `[spec](…)`, `create-plan` `[plan](…)` right after its spec. Both find their todo in the
  TODOs section with `roadmap.py todos`; `create-plan` skips `[r]` todos.
- Without a roadmap argument, every skill takes the roadmap the project's CLAUDE.md names,
  else the first of `ROADMAP.md`, `docs/ROADMAP.md`, `roadmap.md` and `docs/roadmap.md` that
  exists; a leading `@` in a path argument is dropped. A todo named by its number may carry
  letters (`F58`, `f58`).
- New mark `[r]`, in review: auto-build sets it when a plan's steps are all finished and its
  final review starts, keeps it while the review waits for the user and its fixes run, and
  removes it when the plan is finished, when a sync adds or reopens a step of that plan, or
  when the user gives the todo up.
- Done todos leave the TODOs section for the done roadmap, `docs/done/<roadmap file name>` at
  the repository root (`docs/done/roadmap.md` for `docs/roadmap.md`), in the order they finish,
  marked `[x]`. Finished specs and plans, also those of an unfinished todo, move to
  `docs/done/` there, a spec or plan in a subdirectory of `plans/work/` to the same path under
  `docs/done/`, the last one the TODOs section links there with the rest of its top
  subdirectory; `plans/done/` is no longer used.
- Specs and plans are named after the todo's number: `create-spec` writes
  `<n>[.<part>]-<slug>.md`, `create-plan` the spec's name with `-plan`. Files in `docs/done/`
  keep their names.
- New skill `/roadmap:fix-roadmap`: moves the `[x]` todos to the done roadmap, under the
  headings they had and with their labels as written (`F57` too), moves their files and the
  linked files in the `plans/done/` beside the roadmap (no other `done/`) to `docs/done/`,
  numbers the todos (the first one more than the done roadmap's highest number, each next one
  one more), renames the files of open todos in `plans/work/` to their new numbers, except
  those a build still uses, and removes the sub-headings of the TODOs section, all in one
  commit; it offers to restructure a roadmap without a TODOs section, also one with category
  sections (`## A.` …), which become sub-headings of a new TODOs section, and commits the
  restructure on its own first. Its report names what it renamed, left alone or could not
  relink, and warns about todos whose numbers moved far. A todo without a number, or with a
  number another todo has too, is not built until it is fixed.
- New script `roadmap.py` beside `state.py`: `todos` (read-only JSON, with each todo's `number`
  as written), `path` (the roadmap's and the done roadmap's paths), `mark` (`[r]` and back),
  `finish` (landing) and `fix` (`--dry-run`); `--roadmap` goes before or after the command, in
  `finish` also after `--`. It works from any directory of the repository on the main
  checkout's roadmap; its changing commands take the land lock, refuse during a merge, rebase
  or cherry-pick in the main checkout, and commit exactly the files they changed, the roadmap
  as a whole file. `finish` and `fix` relink only files without uncommitted changes (`not
  relinked` for the others) and never change the roadmap outside its TODOs section.
- A todo's build (state, branch, worktree) is named by the todo's label when it was claimed
  and keeps that name, and its files theirs, when the todo is renumbered; auto-build finds
  it by its plans. A todo whose label an older build still uses is claimed as `<label>-2`,
  `-3`, ….
- Breaking: a build started with 1.x can't be resumed. `state.py init` refuses while the
  shared `.build/state.json` at the repository root has open steps: finish that build with
  1.x first, or delete the file. An external `build.py` that read the shared file must be
  changed to read the per-todo files. Needs git 2.31 or later. A new worktree has only the
  tracked files, so each todo's first build starts cold: put the project's setup into its
  `CLAUDE.md`, and let its `.gitignore` ignore the build directories (INSTALL.md "Each
  project that builds"). Run `/roadmap:fix-roadmap` once, after the last 1.x build: the
  skills need the TODOs section and numbered todos.
- `task-builder` can't invoke skills or start subagents (`disallowedTools: Skill, Agent`):
  another plugin's model-invoked skill or agent can't take an unattended task off course,
  subagents of its own don't count toward the user's limit of concurrent subagents, and
  everything it needs is in its own text. `checkpoint-reviewer` is given the todo's worktree
  and reads it there.
- No longer depends on `agent-skills@addy-agent-skills`. What the skills and the agent used
  of it is now in their own text, condensed and merged with ideas from `mattpocock/skills`.
  Disable `agent-skills` if nothing else uses it, once 2.0 is installed: 1.1.1's
  `task-builder` preloads its skills.
- `task-builder` no longer preloads `incremental-implementation` and
  `test-driven-development` (26 KB in every task). Its "How to build" now has thin slices,
  red-green-refactor at the seam the task names, tests through public interfaces with
  independent expected values and mocks only at system boundaries, and a reproducing command
  before any theory when a failure is not plain. It runs the tests of the code it changes
  while it works and the full suite once all slices are done, no longer after every slice.
- `create-spec` takes a todo's number, or a description of a new todo, which it adds to the
  end of the TODOs section with the next free number before it specs it. It asks in rounds:
  every question whose prerequisites are settled, each with a recommended answer. It looks
  facts up instead of asking for them. Specs have Problem, Solution, Success criteria, Test
  seams, Design decisions, Boundaries and Out of scope, and no longer repeat the commands,
  structure and style that CLAUDE.md gives. The capability map for a todo with several
  capabilities is described in the skill itself.
- `create-plan` takes a todo's number. It writes the format auto-build reads (`Task <n>:` and
  `Checkpoint <n>:` headings, a `Dependencies:` line on every task), puts prefactoring and
  risky tasks first, names each task's test seam, and words checkpoint objectives so that
  auto-build can tell automated checks from human reviews.
- New subagent `checkpoint-reviewer`, after the spec axis of Matt Pocock's `code-review`.
  At every checkpoint, automatic ones too, it compares the commits since the previous
  checkpoint (and the checkpoint's fixes) with the spec and the plan, and reports what is
  missing, what nobody asked for and what looks wrong, including tests that could not fail.
  At the plan's last step it checks every success criterion of the spec. It tags each
  finding `[fix]`, clear-cut, or `[ask]`, a judgement for the user. The report is stored as
  the checkpoint's `review` in the todo's state; a change request passes the findings it
  names to the fix, and the review runs again after each fix or when the user asks. It gets
  each commit with its step's id and heading, and takes a task's text from that heading.
  The sync drops the `review` of an open checkpoint after a step added or reopened in its
  plan. A plan whose last step is no checkpoint gets no comparison with the whole spec, and
  the build says so. A checkpoint awaiting review when a run starts is shown again.
- The review is mostly automatic. A checkpoint's `[fix]` findings go to a task-builder fix
  without asking (`"auto": true` in its `fixes`), up to two rounds since the user last asked
  for a fix, each followed by a new review; each fix has an `id`. A checkpoint of automated
  checks is approved automatically only once the review leaves no finding; one with findings
  left stops for the user like a checkpoint that needs a human, and the user sees the
  automatic fixes and the findings left.
- Before a plan lands, auto-build runs Claude Code's built-in `code-review` skill (`high
  <base>...roadmap/<label>`, the plan's work) and waits for its result, which arrives in the
  background. Its findings, bugs the change introduces, are fixed the same way, up to two
  rounds. With none left the plan lands without asking; otherwise the build stops before
  landing, and the user says "land it" or asks for changes. The state keeps the result as
  `land_review`, the fixes as `land_fixes` (ids `<todo>-<k>-fix<n>`, k the plan's place in the
  build's plans) and "land it" as `land_approved`; a change to the branch drops the review and
  the approval, and `land` removes all three. `state.py land` adds one line per fix to the
  merge message. Needs Claude Code's bundled skills: without them the plan lands without the
  code review.
- `task-builder` treats the findings of an automatic review as claims to check: it
  reproduces each one first, fixes only what reproduces, and names the rest in `NOTES` with
  the reason.
- Session titles show `<todo> · starting` before a todo has steps and `<todo> · landing` while
  its plan's final review runs.

## 1.1.1 (2026-12-07)

- `state.py`: an `edit` that adds a step is no longer refused with "None is not held by
  this session". The check asked for the plan of the step's earlier version too, which a
  new step doesn't have, so a sync could never save the steps of a newly claimed todo.
  A new step is still refused when its plan is not held or it has no `plan_file`.

## 1.1.0 (2026-11-30)

- The status line segment is gone: `session_label.py` only sets session titles, has no
  `statusline` mode and no longer keeps a copy in the plugin's data folder. Remove a
  `statusLine` that calls it from `~/.claude/settings.json`.

## 1.0.0 (2026-11-30)

- First plugin release, from the personal skills `roadmap-auto-build`,
  `roadmap-create-plan`, `roadmap-create-spec` and the agent `task-builder`.
- Commands are now `/roadmap:auto-build`, `/roadmap:create-plan` and
  `/roadmap:create-spec`; the subagent type is `roadmap:task-builder`.
- `state.py` is found through `${CLAUDE_SKILL_DIR}`, so the skill no longer names a path
  under `~/.claude`.
- `state.py commit` takes moved and removed files (old and new path).
- Session titles and the status line segment from `scripts/session_label.py`; the hooks
  come with the plugin, the status line is set up by hand (INSTALL.md).
