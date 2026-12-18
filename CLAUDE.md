# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

A local Claude Code plugin marketplace (`.claude-plugin/marketplace.json`) holding one plugin,
`roadmap` (`plugins/roadmap/`). The plugin is mostly prose: four skills, two subagents and a
hook. The only code is three stdlib-only Python 3 scripts. There is no build, no test suite and
no linter.

The skills are user-invoked only (`disable-model-invocation: true`): `/roadmap:create-spec`,
`/roadmap:create-plan`, `/roadmap:auto-build`, `/roadmap:fix-roadmap`. The plugin depends on no
other plugin: the interview, spec, planning and TDD guidance it once took from
`agent-skills@addy-agent-skills` is condensed into `create-spec`, `create-plan` and
`task-builder`'s "How to build", merged with ideas from `mattpocock/skills`. Keep it there
rather than preloading skills into `task-builder`: whatever its front matter preloads is paid
again by every task. Its `disallowedTools: Skill, Agent` keeps other plugins' model-invoked
skills (such as a `tdd` that wants the user to confirm test seams) out of unattended tasks, and
keeps a task-builder from starting subagents of its own: it does one task, its subagents would
count toward the user's limit of concurrent subagents, and they could reach other plugins'
agents.

## Commands

```sh
claude plugin validate plugins/roadmap                # manifest/frontmatter check
claude --plugin-dir plugins/roadmap                   # try a change in one session
claude plugin tag plugins/roadmap                     # tag roadmap--v<version> after a release commit
```

A marketplace added from a local folder is read in place: edits take effect in the next session
or after `/reload-plugins`, without `claude plugin update`. The author's install, though, is
from this repository's GitHub source, a copy of a version: try a change with `claude
--plugin-dir plugins/roadmap`, which replaces the installed copy for that session. A change
reaches the installs only after a push, `claude plugin marketplace update roadmap-marketplace`
and `claude plugin update roadmap@roadmap-marketplace`.

Smoke-testing the scripts (they need a git repo with a commit to branch from, and `state.py`
needs a Claude process or `CLAUDE_PID`):

```sh
T=$(mktemp -d) && git -C "$T" init -q -b main && cd "$T" && git commit -q --allow-empty -m init
export CLAUDE_PID=$$ CLAUDE_CODE_SESSION_ID=test-session
S=/path/to/plugins/roadmap/skills/auto-build/state.py
python3 $S init && python3 $S claim 1 --roadmap docs/roadmap.md docs/plans/1-plan.md  # last line: worktree <path>
W="$T/.claude/worktrees/roadmap-1" && echo x > "$W/f" && python3 $S commit 1 -- f <<<'1: add f'
python3 $S show && python3 $S update 1
echo '{"session_id":"test-session","cwd":"'"$W"'"}' | python3 /path/to/plugins/roadmap/scripts/session_label.py title
python3 $S land 1 <<<'1: smoke test' && python3 $S release 1 && git log --oneline --graph
```

The hooks wrap `session_label.py` in `2>/dev/null || true`, so errors there are silent: test it by
piping JSON in as above.

`roadmap.py` in the same repository, with the base branch checked out (each changing command
commits); the roadmap is `docs/roadmap.md`, found without `--roadmap`, its plans directory
`docs/plans/` and its done roadmap `docs/plans/old_roadmap.md`:

```sh
R=/path/to/plugins/roadmap/skills/auto-build/roadmap.py
mkdir -p docs/plans && touch docs/plans/1-add-g.md docs/plans/1-add-g-plan.md
printf '# Roadmap\n\n## TODOs\n\n1. [p] Add g [spec](plans/1-add-g.md) [plan](plans/1-add-g-plan.md)\n\n## Ideas\n\n- h\n' >docs/roadmap.md
git add -A && git commit -qm roadmap && python3 $R todos        # label "1", mark "p", done_plans []
python3 $R path                                                  # docs/roadmap.md, docs/plans, docs/plans/old_roadmap.md
python3 $R mark docs/plans/1-add-g-plan.md r --base main         # marked 1 [r], committed <hash>
python3 $R finish docs/plans/1-add-g-plan.md --base main -- docs/plans/1-add-g-plan.md
cat docs/plans/old_roadmap.md && ls docs/plans                   # 1. [x] Add g … [plan ✓](1-add-g-plan.md); nothing moved
python3 $R fix --dry-run                                         # nothing to fix
```

A roadmap of 2.0 (files in `docs/plans/work/` and `docs/done/`, done roadmap
`docs/done/roadmap.md`) shows `fix`'s migration: `python3 $R fix --dry-run` lists the moves.

## Releasing

Bump `version` in `plugins/roadmap/.claude-plugin/plugin.json`, add a `CHANGELOG.md` entry,
validate, commit, `claude plugin tag plugins/roadmap` (INSTALL.md section 4).

## Architecture

Workflow on a user's repository: a roadmap (the path given, else the one the project's CLAUDE.md
names, else `docs/roadmap.md`) has a `TODOs` section, one flat list of numbered todos, `<n>.
[<mark>] <title and links>`, marked `[ ]` open, `[s]` specified, `[p]` planned, `[r]` in review,
`[x]` done, and an `Ideas` section no skill reads. `create-spec` specs the next open todo, a
todo named by its number, or a new one it adds from a description: it writes
`<n>[.<part>]-<slug>.md` in the plans directory (`docs/plans/` unless the roadmap's links lead
elsewhere, see `roadmap.py`), links it as `[spec](…)` and marks the todo `[s]`; `create-plan`
writes a plan of tasks and checkpoints, named after its spec with `-plan`, links it as
`[plan](…)` right after its spec and marks the todo `[p]` once every spec has a plan;
`auto-build` builds each todo on its own branch, one plan after another: when a plan's steps are
finished it marks the todo `[r]`, has the plan's work code-reviewed, merges it into the base
branch, makes the plan's link `[plan ✓](…)` and moves a todo with nothing left to build to the
done roadmap, `old_roadmap.md` in the plans directory, as `[x]`: specs and plans never move when
they are done. `fix-roadmap` moves `[x]` todos there too, under the headings they had and with
their labels as written (`F57` too), numbers the todos in order, the first one more than the
done roadmap's highest number (letters don't count), renames the files of open todos in the
plans directory to their new numbers, and moves every spec and plan the roadmap and the done
roadmap link outside the plans directory, or in the layout of roadmap 2.0 (`plans/work/` and
`plans/done/` beside the roadmap, `docs/done/`), into it, fixing the links to them; 2.0's done
roadmap, `docs/done/<roadmap file name>`, becomes or joins `old_roadmap.md`.

Every skill asks with the `AskUserQuestion` tool, so that a turn waiting for the user ends with
the dialog: `create-spec`, `create-plan` and `auto-build` every question (their "Asking the
user"), the approval of a spec or plan and every stop of the build included, `fix-roadmap` the
restructure ("Restructuring"). `create-plan` asks what the plan decides that only the user can
before it shows the tasks ("Questions"). `auto-build` asks only once it has stopped, with no
subagent running, and names the options at each place it stops (`Retry` and `Stop` where it
names none). Every skill ends every run, also one that stops early, with a handover ("Handing
over"): after a rule, a bold status line `✓ /roadmap:<skill> finished:` or `✗
/roadmap:<skill> stopped:` and a few words, then what changed (`auto-build`: the plans
landed), the one command to run next and the todos left by mark, or that nothing is left to
spec, plan or build. The commands it names use the other skills' arguments and what they pick
without one: changing those means changing the handovers.

`auto-build` (`skills/auto-build/SKILL.md`) is a coordinator that never implements anything
itself. It hands each task to a fresh `roadmap:task-builder` subagent (`agents/task-builder.md`),
up to three at once. It commits the files each one reports. The review is mostly automatic:
the work is reviewed once, its clear-cut findings go to one task-builder fix, whose commit
alone is reviewed then, and the user sees what is left: a fresh review of the whole work finds
something new every time, so it never runs in a loop until clean. At every checkpoint a `roadmap:checkpoint-reviewer` subagent
(`agents/checkpoint-reviewer.md`) compares the work since the previous checkpoint with the spec
and tags each finding `[fix]` or `[ask]`; the build stops at checkpoints that need a human or
still have findings. Before a plan lands, Claude Code's built-in `code-review` skill reviews
its work on the todo's branch, and its findings are fixed the same way.

Each todo is built on its own branch, `roadmap/<slug>`, in its own git worktree,
`<root>/.claude/worktrees/roadmap-<slug>`, branched from the branch checked out in the main
checkout (the base, stored in the todo's state). A worktree has only committed files, so before
it claims a todo, and before an `update` that is to bring in a plan the worktree lacks, the
coordinator commits the todo's specs and plans and the whole roadmap file on the base, those of
them that changed (`state.py commit --main --changed`, SKILL.md "Committing the planning
files"). A session builds one todo at a time: it enters the worktree with `EnterWorktree`, and
its task-builders work there too. From then on Claude Code refuses the session's and its
subagents' Bash commands that run in the main checkout or point git at it (`git -C <root>`,
`cd <root> && …`) and their edits of files there; scripts that run git there themselves are
not affected. So the prose never has the coordinator or a subagent do that: `state.py` and
`roadmap.py` do it, and `create-spec`, `create-plan` and `fix-roadmap` first leave a worktree
with `ExitWorktree`.

A todo's plans are built one after another: a plan's steps are ready only once every plan the
todo links before it has landed and been finished (its "current plan", SKILL.md "Reading the
steps from the roadmap"). When every step of the current plan is finished, the plan lands
(SKILL.md "Landing a plan"): `roadmap.py mark` sets `[r]`; `state.py update` merges the base
into the branch, as it does when the session enters the todo, and a merge that conflicts, or
that `update` doesn't report as `planning files only`, is checked by a task-builder of kind
`merge`; when the code review lets the plan land, `state.py land` merges the branch into the
base with `--no-ff` and a message that records every finished step of that plan without `landed`
(`land --plan <plan>`), one line each, and every fix of the code review (`land_fixes`) as `<id>
fix <status> <commit or -> <summary's first sentence, at most 80 characters>`, and sets `landed`
on those steps; then `roadmap.py finish` makes the plan's link `plan ✓` and moves or re-marks
the todo's lines in one commit in the main checkout. With plans left, the session goes on with
the next one in the same worktree; after the last, it leaves the worktree (`ExitWorktree`) and
`state.py release` removes the worktree and the branch, which it does only when everything of
the todo has landed. A build (state, branch `roadmap/<slug>`, worktree) is named by the todo's
label when it was claimed and keeps that name, and `fix-roadmap` keeps the names of its files,
when the line is renumbered; auto-build matches a todo to its build by their plans. The roadmap
is read and changed only in the main checkout. Sessions share only the roadmap on the base
branch, git and two lock files in the shared git dir, so several, also on other hosts sharing
the repository, can build at once, each on its own todos. git records worktree paths, so every
host mounts the repository at the same absolute path, or every host has git 2.48 or later and
`worktree.useRelativePaths` set (INSTALL.md).

Contracts that span files. Changing one side means changing the other:

- **Coordinator ↔ task-builder.** SKILL.md passes exactly: id, title, plan file, roadmap file,
  `heading`, the todo's worktree (absolute path), optional review feedback, optional kind
  `checkpoint` or `merge`, and the steps of this session running at the same time. A merge
  gets no title and no `heading`, and the conflicted files, if any; a fix before landing
  gets no title and no `heading` either; a checkpoint's fix gets the checkpoint's title and
  `heading`. task-builder checks with `git rev-parse --show-toplevel` that it is in the
  worktree and enters it with `EnterWorktree` if not. It ends with exactly four lines,
  `STATUS` / `SUMMARY` / `NOTES` / `FILES`, and never commits; for a merge it neither commits
  nor aborts. The coordinator commits only the files in `FILES`, if any (`state.py commit
  <todo>`, or `state.py update <todo> --continue` while a merge is in progress). SKILL.md,
  task-builder and checkpoint-reviewer define a step's text the same way: every plan section
  whose heading equals `heading`; without a `heading`, the whole plan (for a merge and a fix
  before landing, the plan the todo builds or lands, its current plan). A fix ticks no box in
  the plan. A merge may report done with failures that also exist without the merge, named in
  `NOTES`. Review feedback that starts with `Findings of the automatic review:` or `Findings of
  the automatic code review:` is checked, not obeyed (task-builder's "Checking review
  findings"): it reproduces each finding first, fixes only what reproduces, also where the
  plan's work breaks the same rule elsewhere, names the rest in `NOTES`, and leaves a comment
  or test where a finding that didn't reproduce would be reported again. The coordinator keeps
  a fix's `NOTES` as its `notes`: a later finding that matches one a fix declined is set
  aside, goes to the user and starts no fix.
- **Coordinator ↔ checkpoint-reviewer.** At every checkpoint, automatic ones too (SKILL.md
  checkpoint step 3), the coordinator passes exactly: id, title, plan file, roadmap file,
  `heading`, the todo's worktree, the spec file or none, the commits since the previous
  checkpoint, each with its task's id and `heading`, and of the checkpoint's fixes, each with
  the fix's id and the checkpoint's `heading`, each fix's feedback, and whether the
  checkpoint is the plan's last step; to review a fix, only that fix's commit, with its id and
  the checkpoint's `heading`, its feedback and the earlier review, whose `[ask]` findings
  the report carries over ("Reviewing a fix"). `agents/checkpoint-reviewer.md` takes a task's text
  from the heading given with its commits, reads the files and runs git in the worktree it
  is given, whatever directory it starts in, changes nothing and ends with the sections
  `Missing` / `Not asked for` / `Looks wrong`, numbered straight through, each finding
  tagged `[fix]` (clear-cut) or `[ask]` (a judgement for the user), and a `SUMMARY` line
  that includes `<n> to fix, <n> to ask`. The coordinator stores that report as the
  checkpoint's `review`, sends the `[fix]` findings to a task-builder fix (checkpoint step 4,
  one automatic fix while the checkpoint has none, whose commit alone is reviewed next; what
  that review finds goes to the user) and passes the findings the user names to the user's
  fix.
  At the plan's last step it checks the whole spec: one spec per plan.
- **Coordinator ↔ the built-in `code-review`.** Before a plan lands (SKILL.md "Reviewing a
  plan"), the coordinator invokes Claude Code's bundled `code-review` skill with the Skill
  tool: name exactly `code-review` (never a plugin's `<plugin>:code-review`), arguments
  `high <base>...roadmap/<slug>` for the plan's work and, after a fix, `high <the fix's full
  commit hash>` (read with `git show --first-parent`), never `--fix` or `--comment`, never
  `max` or `ultra`. After the update that range is the plan's work: the earlier plans are in
  the base. It runs as a
  forked agent in the background: the call returns at once and the result arrives as a task
  notification. The result has one line per finding, `<file>:<line> —
  important|pre_existing|nit — <what's wrong and the failure>. Fix: …`, `[security]` tagged,
  or exactly `(none)`. Every `important` finding counts as `[fix]`: the plan's work gets
  one automatic fix, and what the review of its commit finds goes to the user. The skill is not in this
  repository, and its output format is taken from what Claude Code's skill prints, not from a
  documented interface, and checked by no test; in the desktop app it reports its findings
  through a tool rather than as text lines. When Claude Code changes its arguments or output,
  SKILL.md follows. Without Claude Code's bundled skills (`disableBundledSkills`) the plan
  lands without it.
- **Plan format.** `create-plan` writes what `auto-build` and `task-builder` read: headings
  `Task <n>: <title>` and `Checkpoint <n>: <title>`, a `**Dependencies:**` line on every task
  (auto-build's "Reading the dependencies"), and checkpoint objectives worded so that
  auto-build's checkpoint step 2 can tell automated checks from human ones. The spec's
  "Success criteria" and "Test seams" are what task-builder's tests and checkpoint step 5
  refer to; checkpoint-reviewer also reads its "Out of scope" and "Boundaries". File names:
  `<n>[.<part>]-<slug>.md` for a spec, the spec's name with `-plan` for its plan; `fix`
  renames files of that form when the todo's number changes.
- **Roadmap layout.** `create-spec`, `create-plan`, `auto-build` (SKILL.md "The roadmap"),
  `fix-roadmap` and `roadmap.py` share it. The section whose heading text is `TODOs` (any
  level, any case, up to the next heading of the same or a higher level) holds the todos:
  top-level list items `<n>. [<mark>] <title and links>` plus their indented lines, `<n>` the
  label, marks `[ ]` `[s]` `[p]` `[r]` `[x]`, also in backticks. Nothing outside it (`Ideas`,
  intro, other sections) is read or changed by any skill or script, except `fix-roadmap`
  restructuring a roadmap that has no TODOs section, on the user's yes, in a commit of its own
  (`state.py commit --main --changed`), `fix` removing sub-headings inside it after moving
  their done todos to the done roadmap under `## <heading>`, and `fix` relinking links to the
  files it moves. A link whose text is `spec` is a spec, one whose text is `plan` a plan, one
  whose text is `plan ✓` a finished plan (`finish` writes it, `todos` lists those as
  `done_plans`); other links are neither. A spec is planned when a plan link, finished or not,
  follows it before the next spec link. A todo without a number or with a duplicate one
  has a `problem` and a `null` label in `roadmap.py todos` (`number` keeps what is written):
  auto-build claims and lands none, `fix` numbers it; the skills go by `problem` and find a
  named todo by `number`. Specs and plans are in the plans directory, done or not, and done
  todos in `old_roadmap.md` there. The plans directory is derived from the TODOs section's
  spec and plan links outside the layout of roadmap 2.0 (`roadmap.py`'s docstring has the
  rule), `docs/plans/` without them; `path` prints it. A plan of 2.0 still in `docs/done/` or
  in `plans/done/` beside the roadmap is finished until `fix` moves it and marks its link; a
  spec or plan in a subdirectory of 2.0's layout goes to the same path under the plans
  directory, the last one the TODOs section links there taking the rest of the directory
  along. `state.py update`'s `planning files only` counts the roadmap, the plans directory,
  `plans/` beside the roadmap and `docs/done/`. `[r]` lasts from auto-build's landing step 1
  to `finish` (landing step 5), or to `mark back` from a sync or when the user gives the todo
  up. The skills read `path`'s three lines, `todos`' JSON fields, the output lines of `mark` and
  `finish` (auto-build) and of `fix` (fix-roadmap's report): changing one means changing the
  skill that reads it.
- **The todo's state format.** One `.build/state.json` per todo, in its worktree, `"version":
  2`, with `todo`, `roadmap`, `branch`, `base`, `plans`, `owner` (`null` once released without
  removing the worktree), `synced_at`, `ignored`, `steps`, `landed` (the merge commit of the
  last `land`), while a merge waits for its task-builder `unverified_merge`, and before a plan
  lands `land_review` (the code review's result), `land_fixes` (`{"id", "feedback", "status",
  "summary", "notes", "commit"}`, `"auto": true` for the automatic fix, `"reviewed": true`
  once a review covered its commit; `land` puts one line per entry into its merge message) and `land_approved` (the user said to land it as it is). `land`
  removes all three and sets `landed` on the steps it recorded; `set` and `edit` refuse to
  change a step with `landed`. `update` removes `land_review` and `land_approved` whenever it
  changes the branch, unless it brought in planning files only. `todo` is the build's name,
  kept when the line is renumbered. The coordinator sets these through `state.py edit`, so
  `edit` must allow them, and reads what `show` doesn't print through `state.py get`, never the
  file. A checkpoint carries its `review` and `fixes`, each `{"id", "feedback", "status",
  "summary", "notes", "commit"}` with the id `<checkpoint-id>-fix<n>`, `"auto": true` for
  the automatic fix and `"reviewed": true` once a review covered its commit: a last fix that
  reported done with a commit and lacks it is reviewed next. A landing fix's id is
  `<todo>-<k>-fix<n>`, k the landing plan's place in `plans`: `claim` adds new plans after the
  others, so a plan keeps its place. Written only by `state.py`. Documented in SKILL.md ("The
  state"). Read by `scripts/session_label.py` (owner, step statuses, `landed`). The 1.x shared
  `<root>/.build/state.json` is not migrated: `state.py init` refuses while it has open steps.
- **Status vocabulary.** `pending`, `running`, `done`, `blocked`, `failed`, `awaiting_review`,
  `approved`, `dropped`. `FINISHED = {done, approved, dropped}` is duplicated in `state.py` and
  `session_label.py`.

`state.py` (invoked as `python3 "${CLAUDE_SKILL_DIR}/state.py"` by auto-build, and by
fix-roadmap as `python3 "${CLAUDE_SKILL_DIR}/../auto-build/state.py"` for `commit --main`) finds
the main checkout from the main checkout and from any worktree, and a todo's worktree from its
build's name:

- Every change to a todo's state is one locked read-modify-write (`fcntl.flock` on a lock file
  beside the worktree's `.build/state.json`, atomic replace). `commit` takes a per-worktree git
  lock and retries while git's `index.lock` is held; a commit that fails puts the index entries
  of its files back as they were. Claiming (branch and worktree creation) and landing each take
  a lock file in the shared git dir (`git rev-parse --git-common-dir`).
- `init` adds `/.build/` and `/.claude/worktrees/` to the repository's `info/exclude`.
- `check()` refuses, with exit 1 and nothing saved, any `set`/`edit` on a todo the session
  doesn't hold, that removes a step, adds a duplicate id, changes a step with `landed`, or
  changes `version`, `todo`, `branch`, `base` or `owner`. `commit <todo>`, `update`, `land`
  and `release` refuse a todo the session doesn't hold too; `commit --main` checks nothing
  of the kind. `get` prints a todo's state, one step or one field as JSON and changes nothing.
  Exit 1 is any error, usage errors included; exit 2 means only that a claim was refused,
  exit 3 that a merge is needed (`land`: update first) or has conflicts (`update`).
- `commit --main --changed --base <base> -- <files>` commits only the named files that changed,
  untracked ones included, skipping paths that neither exist nor are tracked, and prints
  `nothing to commit` with exit 0 when none did; `--base` refuses unless the main checkout has
  that branch checked out.
- `update` prints ` planning files only` after `fast-forward <hash>` or `merged <hash>` when all
  the merge brought in is the roadmap or files under its plans directory (it runs `roadmap.py
  path`), under `plans/` beside it or under `docs/done/`; it then keeps `land_review` and
  `land_approved`, and auto-build verifies no such merge. A merge whose conflicts are in
  planning files only keeps them too after `--continue … planning files only`.
- `land --plan <plan>` records the finished steps of that plan without `landed` (without
  `--plan`, of every plan) and the `land_fixes`, then sets `landed` on those steps and on the
  state and removes `land_review`, `land_fixes` and `land_approved`; `nothing to land` (the
  base has the branch) marks the same way. A plan that is no plan of the state is refused.
- `release` without `--keep` removes the worktree and the branch only when the branch is in
  its base, every step is dropped or has `landed`, and the worktree has nothing uncommitted or
  untracked; otherwise it keeps both, sets the owner to `null` and says why. `--keep` works
  from inside the worktree too.
- `claim` refuses with exit 2 and `not claimed: roadmap/<slug> builds another todo (plans: …)`
  when that name's worktree builds a todo with other plans (another todo had the label);
  auto-build then claims the todo as `<label>-2`, `-3`, …. It also refuses with exit 2 a
  branch without a worktree that has commits its base lacks (`not claimed: the branch
  roadmap/<slug> exists without a worktree, <n> commits ahead of <base>`); `--take-over`
  reuses that branch.
- Holders of a todo (`mine`/`live`/`foreign`/`earlier`/`stale`, and `free` when its owner is
  `null`) are decided from the owner's session id plus pid, `/proc/<pid>/stat` start time and
  hostname. This is Linux-only by design. A container that restarts gets a new hostname, so its
  earlier claims show as `foreign`.

`roadmap.py` (invoked as `python3 "${CLAUDE_SKILL_DIR}/roadmap.py"` by auto-build and as
`python3 "${CLAUDE_SKILL_DIR}/../auto-build/roadmap.py"` by the other skills) works from any
directory of the repository, worktrees included, always on the main checkout's roadmap
(`--roadmap`, a leading `@` stripped, before or after the command name, in `finish` also after
`--`; without it `docs/roadmap.md`). `path` prints that roadmap's path, its plans directory's
(`.` for the root) and the done roadmap's, one per line, also without a TODOs section, and is
how every skill finds the roadmap (passing the user's argument or the one the project's
CLAUDE.md names as `--roadmap`); `todos` doesn't say which one it read. `todos` is read-only
JSON. `mark`, `finish` and `fix` take the land lock, refuse while a merge, rebase or cherry-pick
is in progress in the main checkout (and, with `--base`, while another branch is checked out
there), and commit exactly the files they changed: the roadmap whole, the user's uncommitted
lines in it included, the done roadmap, and nothing else of the user's. `finish` moves no file:
it makes the named plans' links `plan ✓` (`finished <plan>`). `fix` fixes the links to every
file it moves or renames, in the main checkout, but only in files without uncommitted changes
(`not relinked <file> (uncommitted changes)` for the others; it names no file whose links it
fixed), and in the roadmap outside its TODOs section only those links. `fix` renames the files
in the plans directory of open todos to their current number, and moves the specs and plans to
it, except those of a todo a build uses (`not renamed`, `not moved`), and reports `renamed`,
`merged`, `finished`, `removed heading` and `left <n> unlinked files in <dir>` besides `done`,
`moved`, `relinked`, `renumbered` and `numbered`. Exit 1 is any error, with nothing changed;
`fix --dry-run` changes nothing.

`session_label.py` serves the `SessionStart`/`UserPromptSubmit` hooks (`title` mode, which sets
the session title). It finds the main checkout from the hook's `cwd`, also inside a worktree,
and reads the states of the todos its session owns: `<todo> · starting` before a todo has
steps, `<todo> · landing` when every step of its first plan with a step not landed is finished.
It is display only: nothing else reads it.

## Editing the prose

SKILL.md, task-builder.md and checkpoint-reviewer.md are precise specifications, not loose
guidance. They define terms ("ready", "finished", "open", "current plan", a step's text) and
refer to their own sections by quoted title (for example "Sessions and claims", "Branches and
worktrees", "Landing a plan", "Working beside other tasks"). Renaming a section or a term means
updating every reference to it. Keep the existing terse, plain style.
