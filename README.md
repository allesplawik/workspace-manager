# Workspace Manager 3.0

Independent workspace manager: Python 3.12+, Textual management UI, real persistent tmux terminals, and independent Git worktrees. No Herdr dependency.

## Install on macOS

Install Python 3.12+, Git, tmux and uv using your package manager, for example:

```sh
brew install python@3.12 git tmux uv
cd /path/to/workspace-manager
uv tool install --python 3.12 .
wm --help
wm doctor
wm
```

## Install on Ubuntu

```sh
sudo apt update
sudo apt install git tmux python3.12 python3.12-venv pipx
pipx install uv
pipx ensurepath
# Open a fresh terminal if ~/.local/bin was not on PATH.
cd /path/to/workspace-manager
uv tool install --python 3.12 .
wm --help
wm
```

Your distribution must provide Python 3.12+; otherwise install a supported Python first. Claude and Codex are optional independent CLI dependencies. Install/authenticate them according to their providers. Workspace Manager does not inspect private conversation files or alter AI permissions.

Update after obtaining new source: `uv tool install --reinstall --python 3.12 .`.

## Use

In an interactive terminal, `wm` opens the integrated workspace with the Explorer on the left and tmux terminals on the right. `wm split` explicitly opens the same view. Use **Ctrl-b, then d** to leave the integrated view and keep its sessions available for reconnect. With redirected input or output, the bare `wm` command retains the classic dashboard fallback. For scripts use explicit subcommands.

`wm --classic` starts the classic dashboard from any directory. The following navigation and shortcuts describe the classic view. Click a workspace or use the arrow keys to select its context; Enter opens it. N opens the workspace wizard including its first repository; A adds another repository through the tree browser. Enter any accessible absolute directory to browse outside the default source root. Choose an existing branch, a new branch with a start ref/SHA, or detached HEAD; review the Git command before confirming. Each repository has its own branch.

T opens a real tmux session. C/X launch Claude/Codex with new, resume picker or continue mode and a workspace/repository cwd. Enter on a terminal row attaches to that pane. Detach with **Ctrl-b, then d** to return to the manager. When WM runs outside tmux and attaches to a selected pane, exiting that pane (for example Ctrl-D in a shell) also returns to WM; other panes and processes remain running. WM started inside tmux retains native switch-client behavior. Q exits only the manager. Processes remain in tmux; detach does not terminate them. Use **Close selected terminal** in the Terminals menu or exit the process inside tmux before removing worktrees. A live AI process is distinct from provider conversation history. G refreshes actual Git status; S edits agent defaults and provider arguments; ? opens help. Search filters workspaces; most recently changed workspaces sort first.

All four sections have a shared header with an item count, primary buttons, and a **⋯** menu. Workspace menus include Open, Memory, Settings and safe unregister; repository menus include Git status and safe worktree removal; terminal menus offer the installed providers; conversation menus offer older history, resume and metadata details. Unsupported backend operations are omitted. Disabled controls explain their requirements through tooltips.

A single click selects a row; **Enter/Space** activates it. Double-click a terminal to attach or a conversation to resume it. Tab/Shift+Tab moves between controls, arrows navigate lists/menus, and Escape closes menus or cancels a wizard. Use **▾/▸** to collapse or expand sections. Empty lists stay compact, long lists scroll, and selection survives resize/refresh. The compact footer shows Help/Open/Quit; **? Help** lists every existing shortcut, including N/A/T/V/C/X/G/R/S/M/D and / search. Destructive operations still require confirmation and preserve dirty/untracked/ignored-file safeguards.

Automation examples:

```sh
wm workspace create task --yes
wm repo add task --source ~/workspace/api --name api --branch task-api --ref HEAD --yes
wm repo add task --source ~/workspace/web --name web --branch task-web --yes
wm workspace list
wm workspace status task
wm terminal new task
wm terminal new task --cwd ~/work/task/api --split
wm terminal list task
wm workspace open task
wm ai launch task codex --mode resume
wm ai launch task claude --mode continue --cwd ~/work/task/api
wm workspace select task --print-path
wm repo remove task api  # explicit confirmation, clean including ignored files required
wm workspace delete task # unregister empty workspace, retain files
```

`wm workspace create` with no name and `wm repo add task` run interactive CLI wizards. Automation must specify a branch or `--detached` when adding a repo. Existing branches use `--existing`; occupied branches are refused without force. `wm workspace create NAME --source PATH --branch BRANCH --yes` creates and populates in one invocation.

Source `shell/wm.sh` from the checkout, or source `share/workspace-manager/wm.sh` relative to the Python environment where you installed the wheel. For example, with an activated virtual environment use `. "$VIRTUAL_ENV/share/workspace-manager/wm.sh"`. Then use `wmcd task` to change the parent shell directory. Interactive selection is `wm workspace select`; pass a name/ID with `--print-path` for scripting.

## Saved Codex conversations

Click a workspace row (or press Enter) to show saved Codex conversations whose working directory is the workspace root. Click a repository row to show conversations for that repository's worktree directory. Click a conversation to select it; double-click, Enter/Space or **Resume selected** in its section menu resumes that exact conversation in tmux; a different live Codex pane is not reused. Existing conflict warnings/policies still apply.

The history panel shows titles, last update and runtime state. Use **Load older** in the Conversations menu for earlier conversations or **Refresh** after closing a session. Saved conversations may still be open in another terminal; the list is not proof that a process has ended. Archived conversations are excluded. Directory matching is exact, so workspace-root history and repository history stay separate.

History uses the public local Codex app-server `thread/list` API, with bounded requests and no model turns. WM does not parse Codex rollout files or private databases, and does not copy conversation transcripts into workspace metadata. The Conversations header provides **Resume picker** for the selected directory when Codex is installed, including when the history API is unavailable. The new-terminal dialog offers Codex New/Continue latest; select a saved conversation from the history panel to resume it. Claude retains its native resume picker because this history list supports Codex only. See the [official app-server protocol](https://developers.openai.com/codex/app-server).

## Configuration and safety

Copy `config.example.toml` to `${XDG_CONFIG_HOME:-$HOME/.config}/workspace-manager/config.toml`. Paths expand `~`. Defaults are `~/work`, `~/workspace`, and `${XDG_STATE_HOME:-$HOME/.local/state}/workspace-manager`. Registry/metadata use schema version 1, atomic replace and advisory filesystem locks. Workspace UUIDs define the tmux namespace; existing foreign sessions are never adopted. Git commands use argument arrays, and tmux commands quote each argument. Symlink paths are deliberately refused for managed/source paths.

Workspace metadata is `.wm/workspace.json`; the global registry is an index. Actual branches and dirty/untracked state come from Git. Unknown/error never means clean. No source checkout, reset, clean, branch deletion, or forced worktree operation is performed. Ignored files also block deletion. Remove worktrees individually; workspace deletion unregisters it and preserves instructions/metadata. It never recursively deletes the workspace directory.

On interrupted add, pending/failed metadata remains visible. Inspect `git worktree list` and `git status` manually; do not retry into an existing directory. `wm workspace recover /absolute/workspace/path` reindexes known metadata after a registry failure without modifying Git or promoting an interrupted operation to ready. Existing worktrees cannot be automatically imported/migrated; audit them before any manual move. Unknown Herdr scripts are not migrated.

Generated CLAUDE.md/AGENTS.md are short and never overwritten. Repository instruction files are not guaranteed to load from a parent cwd: read them explicitly after checking access permissions. Adding a repository leaves AI processes running; inform the agent of the new path and approve access separately when requested.

`wm doctor` exports only tool availability booleans and schema version, with no environment values, paths or conversation content. Command errors are printed locally; no telemetry.

## Development and verification

```sh
uv sync --extra dev
uv run pytest -v
uv run ruff check src tests
uv run mypy src
uv tool install .
wm --help
# In an interactive terminal:
wm
```

Tests create temporary repositories, including repos without origin. Real tmux integration uses a dedicated temporary socket directory and never kills the user's server. CI is configured for macOS and Ubuntu. Without dependencies, core checks can run with `PYTHONPATH=src python3 -m unittest discover -s tests -v`; skipped interface/tmux checks are not evidence of acceptance. This UI manages terminals; it does not embed or emulate a terminal. P2 Graphify, knowledge commands, GitHub PR agent, desktop GUI and terminal embedding are outside MVP.

## Equal agent providers (P0)

Claude Code, OpenAI Codex CLI and Shell implement the same `AgentProvider` interface. Each provider owns its argv and native resume semantics; tmux owns terminals and lifetime. No private history format is inspected. Shell is the initial default, and all three choices appear in the terminal creation dialog. T opens/reuses a matching session; V requests a new session; C/X preselect Claude/Codex. Choose a workspace or repository cwd and window or split pane.

```sh
wm providers
wm config set-default codex
wm config set-default claude --workspace task
wm config set-default inherit --workspace task
wm config set-args claude --arg=--model --arg=your-claude-model
wm config set-args codex --arg=--model --arg=your-codex-model
wm terminal new task --provider shell
wm terminal new task --provider claude --mode resume
wm terminal new task --provider codex --mode continue --split
wm ai launch task codex --fresh --no-attach
wm ai launch task claude --no-attach
wm terminal list task
wm terminal attach task --pane %1
```

`terminal new` always creates another session. `ai launch` reuses a live match by provider and cwd unless `--fresh` is supplied. Omit the provider to use the workspace override or global default. New sessions may use per-call `--arg=...` in addition to provider-specific config. Claude resume uses `--resume`/`--continue`; Codex checks its installed help for `resume` and `--last`. Unsupported modes return a readable error. Missing optional CLIs do not disable the others.

Multiple AI sessions may modify the same files, including files outside their initial cwd. The launcher warns about other live agents in the workspace, and the TUI also warns in the launch dialog. Coordinate work or create separate worktrees. Warnings do not prevent work. Opt in to blocking additional agent sessions with `wm config conflict-policy block` or add `--workspace task`; `warn` restores nonblocking behavior, and workspace policy `inherit` uses the global setting. Reattachment remains available even when additional sessions are blocked.

Global TOML uses `default_agent`, `conflict_policy`, and `[agents.claude]`, `[agents.codex]`, `[agents.shell]` tables with `args = ["..."]`. Config commands preserve unrelated parsed values but normalize formatting/comments; back up hand-formatted config before using them. Workspace defaults are optional fields in schema 1, preserving compatibility with earlier metadata. Configuration is changed only by explicit CLI commands or confirmed TUI Settings actions.

For interrupted repository creation, `wm repo recover task repo` reconciles the journal: if the directory and registration are absent it forgets only the failed intent; if both exist and ownership is verified it marks the repo ready. It never removes files or branches. Ignored files (including whitespace names), assume-unchanged and skip-worktree flags block removal until manually audited.

## Task checkpoints

A checkpoint is the latest short handoff for a managed repository and its current
Git branch. From a worktree or any of its subdirectories run:

```sh
wm checkpoint show --current
revision=$(wm checkpoint revision --current)
wm checkpoint update --current --file /tmp/wm-checkpoint.md --revision "$revision"
```

The revision token is valid only for the selected scope, including on the
first write. For a shared task or detached HEAD, use
`--scope release` in place of `--current`. You can add `--workspace NAME` to
a named scope when outside the workspace. At workspace root `--current` works
when there is one ready repository. Use `--repo NAME` to select a repository
explicitly. A stale revision cannot overwrite an
existing entry. After a conflict, read, merge, and try again. `show --json`
provides both content and revision. Plain `show` prints nothing for a missing
checkpoint. Repository checkpoints are tied to the worktree registration and
source, so removing and re-adding a repository starts a new entry even when
the path and branch are reused. Older entries remain visible under **M** and
can be copied into a verified current scope.

Write one line for each required field and add the optional blocker when relevant:

```text
Stan: Session expiry now uses the server clock in api/auth.py.
Weryfikacja: Unit tests passed. Integration tests have not run.
Dalej: Run pytest tests/integration/test_auth.py.
Blokada: The integration run needs a local PostgreSQL instance.
```

Aim for 500–750 characters. The complete rendered checkpoint may contain at most
1000 characters. Include actual verification and a concrete next action. Keep
temporary proposals outside worktrees and omit secrets and transcripts.

Press **M** to see saved checkpoints and the existing shared workspace memory.
In a fresh agent conversation, ask it to take over the current task from its
checkpoint. A live tmux attach or native resume does not load a checkpoint.
Agents save after a meaningful change to the next action or blocker, or during an
unfinished handoff, when the agent has received the WM instructions. For new agents
started from a subdirectory, WM supplies the rule through Claude's appended
system prompt. If Claude has a custom system prompt argument, include the rule
there. For Codex worktree launches, add the rule or an instruction to read the
WM workspace's `AGENTS.md` to the repository's existing `AGENTS.md`. This keeps
Codex project discovery and trust settings in effect. Alternatively, if you want
Codex to discover project instructions and configuration from the workspace
root, explicitly configure the Codex provider arguments `-c` and
`project_root_markers=[".wm"]` in WM after reviewing the parent project's
configuration.

To save from a worktree, the agent needs write access to
`WORKSPACE/.wm/checkpoints`. If a Codex sandbox denies writes, create that
directory locally and use the provider's `--add-dir` option for that directory
when you want to grant access. A read-only session can still inspect an existing
checkpoint. WM keeps the provider's sandbox mode and approval settings.

WM updates exact copies of its previous instruction templates. Custom agent
instructions remain unchanged. If yours still require reading shared memory at
session start, remove that rule and use checkpoint instructions instead. The old
`.wm/MEMORY.md` is available on request through `wm memory show NAME` and is
never automatically copied into a task checkpoint.
