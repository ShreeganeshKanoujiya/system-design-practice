# Guardrail: git-read-only

## Rule

AI agents can **look** at git, but never **change** anything through it. This holds even when the owner asks. The owner runs every commit, push, pull and clone personally.

| Allowed for agents | Blocked for agents |
|---|---|
| `git status` | every other git command: `push`, `add`, `commit`, `clone`, `pull`, `fetch`, `reset`, `checkout`, `switch`, `restore`, `stash`, `branch`, `tag`, `merge`, `rebase`, `config`, `remote`, `rev-parse`... |
| `git log` | `git -c ...` and `--config-env` (they change git config) |
| `git diff` | `--output` on an allowed command (it writes a file) |
| `git show` | every `gh` (GitHub CLI) command |

## How it is enforced

| Layer | Where | Covers | Blocks |
|---|---|---|---|
| 1. Agent hooks | `.ai/hooks/git_guard.py`, wired in `.claude/settings.json`, `.codex/hooks.json`, `.gemini/settings.json` | Claude Code, Codex, Gemini CLI | any git command outside the allowlist, and all `gh`, before the shell runs it |
| 2. Git hooks (backup) | `.githooks/` calling `.ai/hooks/git-agent-guard.sh` | every agent, including Cursor and Copilot | commit, push, and any ref change (merge, rebase, reset, stash, branch, tag, fetch, pull) |

Layer 2 spots an agent by the environment variables agents set (`AI_AGENT`, `CLAUDECODE`, `GEMINI_CLI`, `CODEX_*`, `CURSOR_AGENT`). The owner's terminal has none of them, so the owner is not blocked.

## One-time setup (per clone)

1. Turn on the git hooks for this repo only (local config, not global):
   ```sh
   git config core.hooksPath .githooks
   ```
2. Codex: trust the project and approve the hook with `/hooks`.
3. Gemini CLI: approve the `git-read-only` hook when it warns on first run (or use `/hooks`).
4. Claude Code: nothing to do. If a session started before the hook was added, restart it.

Python must be on `PATH` as `python` (Windows) or `python3` (Linux/macOS, Codex only).

## Change the rule

- Allowed git subcommands: `ALLOWED_GIT` at the top of `.ai/hooks/git_guard.py`.
- Blocked tools: `BLOCKED_TOOLS` in the same file.
- Agent env variables for layer 2: `AGENT_ENV_VARS` in `.ai/hooks/git-agent-guard.sh`.
- After a change, run the tests:
  ```sh
  python -m unittest discover -s .ai/hooks -p "test_*.py" -v
  ```

## Known limits

- `git add`, `clone` and other index-only commands have no git hook, so only layer 1 blocks them.
- Layer 2 depends on env variables. Claude Code is confirmed. The variables for other agents are best-effort.
- Layer 1 reads command text. Unusual forms (for example building the command in a variable) can slip past it. Layer 2 still stops commit, push and ref changes.
- `git commit --no-verify` skips `pre-commit`, but `reference-transaction` still stops the commit.
- Codex and Gemini configs follow their docs but were not tested on this machine (neither was installed).
- Guardrail files are not locked. An agent could edit them. Locking can be added later.
