# Hooks

Shared hook scripts. The logic lives here once. Each agent's config only calls these scripts.

## Scripts

| Script | Guardrail | Called by |
|---|---|---|
| `git_guard.py` | git-read-only (agent layer) | Claude Code: `.claude/settings.json` (`PreToolUse`, `Bash\|PowerShell`)<br>Codex: `.codex/hooks.json` (`PreToolUse`, `Bash`)<br>Gemini CLI: `.gemini/settings.json` (`BeforeTool`, `run_shell_command`) |
| `git-agent-guard.sh` | git-read-only (git layer) | `.githooks/pre-commit`, `.githooks/pre-push`, `.githooks/reference-transaction` |
| `env_guard.py` | env-files | Claude Code: `.claude/settings.json` (`PreToolUse`, shell + file tools)<br>Codex: `.codex/hooks.json` (`PreToolUse`, `Bash` and `apply_patch`)<br>Gemini CLI: `.gemini/settings.json` (`BeforeTool`, shell + file tools) |
| `path_guard.py` | stay-in-repo | Claude Code: `.claude/settings.json` (`PreToolUse`, shell + file tools)<br>Codex: `.codex/hooks.json` (`PreToolUse`, `Bash` and `apply_patch`)<br>Gemini CLI: `.gemini/settings.json` (`BeforeTool`, shell + file + list tools) |
| `server_guard.py` | ask-before-server-db | Claude Code: `.claude/settings.json` (`PreToolUse`, `Bash\|PowerShell`, `--mode ask`)<br>Gemini CLI: `.gemini/settings.json` (`BeforeTool`, `run_shell_command`, `--mode deny`)<br>Codex uses `.codex/rules/server-db.rules` instead (its hooks can't ask) |
| `lock_guard.py` | locked-config | Claude Code: `.claude/settings.json` (`PreToolUse`, `Bash\|PowerShell\|Edit\|Write\|MultiEdit\|NotebookEdit`)<br>Codex: `.codex/hooks.json` (`PreToolUse`, `Bash` and `apply_patch`)<br>Gemini CLI: `.gemini/settings.json` (`BeforeTool`, `run_shell_command\|write_file\|replace`) |
| `guardrail_lock.py` | locked-config (owner CLI) | The owner, from their own terminal: `status`, `unlock <minutes>`, `lock` |
| `test_*.py` | tests for the Python guards | `python -m unittest discover -s .ai/hooks -p "test_*.py" -v` |

## Conventions

- Agent hooks read the tool call JSON on stdin and exit `2` to block, with the reason on stderr. Claude Code, Codex and Gemini CLI all accept this.
- To ask instead of block (Claude Code only), a hook exits `0` and prints `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", ...}}`.
- Git hooks exit `1` to stop the git action.
- Stdlib-only Python and POSIX `sh`, so nothing needs installing.
- Git hooks are turned on per clone with `git config core.hooksPath .githooks` (local config, not global).
