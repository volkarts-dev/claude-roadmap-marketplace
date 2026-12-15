# Installing the roadmap plugin

This folder is a local Claude Code marketplace, `roadmap-marketplace`, holding one plugin,
`roadmap` (in `plugins/roadmap/`; what it does: its `README.md`).

```
roadmap-marketplace/
├── .claude-plugin/marketplace.json
├── INSTALL.md
└── plugins/roadmap/
    ├── .claude-plugin/plugin.json      name, version
    ├── README.md, CHANGELOG.md
    ├── agents/{task-builder,checkpoint-reviewer}.md
    ├── hooks/hooks.json
    ├── scripts/session_label.py
    └── skills/
        ├── auto-build/{SKILL.md,state.py,roadmap.py}
        └── {create-plan,create-spec,fix-roadmap}/SKILL.md
```

## 1. Requirements

- Claude Code with plugins (tested with 2.1.330), `python3`, and `git` 2.31 or later (each
  todo is built in a git worktree; `state.py` uses `git rev-parse --path-format`); git 2.48
  or later where one working tree is used from several hosts or containers at different
  paths (see "Hosts and containers" below).

Up to 1.1.1, `roadmap` depended on the `agent-skills@addy-agent-skills` plugin. 2.0 no longer
does: once you run roadmap 2.0, and if nothing else of yours uses that plugin, disable it
(`claude plugin disable agent-skills@addy-agent-skills`) to keep its skills and commands out
of every session. Not before: the `task-builder` of 1.1.1 preloads two of its skills.

If you use Matt Pocock's skills (`mattpocock/skills`), install them as a plugin, not into
`~/.claude/skills` or a project's `.claude/skills`: a skill named `code-review` there would
replace Claude Code's bundled `code-review`, which `/roadmap:auto-build` runs before each plan
lands.

## 2. Install

Unzip to a folder you keep: Claude Code reads the marketplace from there, also for later
updates.

```sh
mkdir -p ~/claude-plugins
unzip roadmap-marketplace-<version>.zip -d ~/claude-plugins
claude plugin validate ~/claude-plugins/roadmap-marketplace          # optional check
claude plugin marketplace add ~/claude-plugins/roadmap-marketplace
claude plugin install roadmap@roadmap-marketplace                    # user scope: every project
```

Start a new session (or run `/reload-plugins` in a running one) and check with
`claude plugin list` or `/plugin`. The commands are `/roadmap:create-spec`,
`/roadmap:create-plan`, `/roadmap:auto-build` and `/roadmap:fix-roadmap`.

Do this on every machine or container whose Claude Code should build; sessions on other
hosts share only the repository (its roadmap, git and the lock files in its git directory),
not the plugin.

### Hosts and containers

git records each worktree by its path, in the worktree and in the repository's git directory.
A working tree used from a host and from containers, one at a time or at once, works with the
worktrees `/roadmap:auto-build` makes only when either

- every side mounts the repository at the same absolute path, or
- every side has git 2.48 or later and the repository has `git config worktree.useRelativePaths
  true` before the builds make their worktrees: git then records relative paths and sets
  `extensions.relativeWorktrees`, which older git can't read.

A container gets a new host name each time it starts, so the todos a session in it held show
as held by a `foreign` session afterwards: `/roadmap:auto-build` takes such a todo over
(`--take-over`) only when you say so.

### Each project that builds

- `state.py init` keeps `/.build/` and `/.claude/worktrees/` out of `git status` through the
  repository's `.git/info/exclude`. Tools of your project that don't read that file (some file
  explorers and watchers) show the worktrees and their state: add both lines to the project's
  `.gitignore` then.
- A new worktree has only the tracked files: no build directories, no untracked config such
  as `.env`, no installed dependencies, so the first build of each todo starts cold. Put the
  setup a fresh checkout needs into the project's `CLAUDE.md`, which the task-builders follow.
- The task-builders build in directories of their own (`build-<id>`) inside the todo's
  worktree, several per worktree. They go away with the worktree once the todo's last plan
  has landed, but `release` removes a worktree only when nothing untracked is left in it, so
  the project's `.gitignore` must ignore those directories. Leave room on the disk for them.
- Start `/roadmap:auto-build` from the main checkout, with the base branch checked out
  there: each plan lands into that branch, and the session returns there after each todo.
- A worktree has only committed files, so `/roadmap:auto-build` commits a todo's spec and
  plan files on the base branch when it claims the todo, together with the whole roadmap
  file as it is in the main checkout; it commits the whole roadmap also when it marks a
  todo `[r]` or finishes a plan, and so does `/roadmap:fix-roadmap`. Don't leave changes in
  the roadmap that are not to be committed while a build runs.
- For unattended runs: `/roadmap:auto-build` runs `state.py` and `roadmap.py` (`land` merges
  into the base branch, `release` removes worktrees and branches) and the bundled
  `code-review` skill. In auto mode, the project's repository must count as trusted: an
  `autoMode.environment` in `~/.claude/settings.json` without `"$defaults"` replaces the
  built-in entries, and auto mode may then block `land` and `release`; keep `"$defaults"` in
  it, or name the repository there. In default mode, allow the scripts and the skill, such as
  in the project's `.claude/settings.json`:

  ```json
  {"permissions": {"allow": ["Bash(python3 *auto-build/state.py*)",
                             "Bash(python3 *auto-build/roadmap.py*)",
                             "Skill(code-review *)"]}}
  ```

## 3. Updating an existing installation

`claude plugin list` shows the installed version. How an update arrives depends on where the
marketplace was added from (`claude plugin marketplace list` shows its source).

From a git host (`Source: Git (…)` or `GitHub (…)`): an install is a copy of one version,
taken when the marketplace was last updated. A release reaches it once its version bump is
pushed:

```sh
claude plugin marketplace update roadmap-marketplace     # fetch the marketplace's new state
claude plugin update roadmap@roadmap-marketplace          # install the new version
```

Then start new sessions, or run `/reload-plugins` in the running ones; check the version with
`claude plugin list`. Do this on every machine and in every container whose Claude Code
builds: each has its own `~/.claude` and its own copy, and sessions with different versions
must not build in the same repository.

From a local folder (`Source: Directory (…)`): the folder is read in place (`claude plugin
list` shows `Read from: …/roadmap-marketplace/plugins/roadmap`), so what is in the folder is
what runs. Update the folder (`git pull`, or unzip a newer zip over it with `unzip -o`), then
start new sessions or run `/reload-plugins`; `claude plugin update` is not needed.

Before a session builds with a new version, let running builds of the old one stop, and read
the version's entry in `plugins/roadmap/CHANGELOG.md`: a major version can change the roadmap
layout or the build state.

To try a version in one session without touching the install:
`claude --plugin-dir <path to the marketplace>/plugins/roadmap`. It replaces the installed
copy for that session.

## 4. Releasing

The version is `version` in `plugins/roadmap/.claude-plugin/plugin.json`. Keep the folder in
git; each release is a commit and a tag:

1. Edit the files, bump `version` (for example `2.0.0` → `2.1.0`) and add a `CHANGELOG.md`
   entry.
2. `claude plugin validate plugins/roadmap`, commit, `claude plugin tag plugins/roadmap`
   (it tags `roadmap--v<version>` and checks `plugin.json` against `marketplace.json`).
3. Push the commit and the tag where installs take the marketplace from, then update each
   installation (section 3).

To go back to a version, check out its tag (`git checkout roadmap--v2.0.0`), or on a git
host install from it.

## 5. Uninstall

```sh
claude plugin uninstall roadmap@roadmap-marketplace
claude plugin marketplace remove roadmap-marketplace
```
