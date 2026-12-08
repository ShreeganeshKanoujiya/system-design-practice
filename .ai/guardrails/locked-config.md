# Guardrail: locked-config

## Rule

Rules, hooks, guardrails and agent config are **locked** for AI agents. Agents can read them but can't change, move or delete them. Only the owner can unlock them, for a limited time. After that they lock again by themselves.

| Locked | Files |
|---|---|
| Rules | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` |
| Guardrails and hooks | `.ai/hooks/`, `.ai/guardrails/`, `.githooks/` |
| Agent config in the repo | `.claude/`, `.codex/`, `.gemini/`, `.cursorignore`, `.gitignore` |
| Agent config outside the repo | `~/.claude/settings.json`, `~/.claude/settings.local.json`, `~/.codex/config.toml`, `~/.codex/hooks.json`, `~/.codex/rules/`, `~/.gemini/settings.json`, `~/.gemini/policies/` |
| Lock state | `~/.ai-guardrails/` (agents can never touch it, locked or not) |

Not locked: `.ai/LOG.md` (agents append to it) and everything else, such as `features/` and `README.md`.

## Owner: lock and unlock

Run these in **your own terminal**. Agents are blocked from unlocking.

```sh
python .ai/hooks/guardrail_lock.py status        # locked or not, time left, changed files
python .ai/hooks/guardrail_lock.py unlock 15     # unlock for 15 minutes (1 to 120)
python .ai/hooks/guardrail_lock.py lock          # lock now, and accept the current files
```

- When the unlock time ends, the files lock again by themselves. No background process is needed. The next agent call checks the time.
- Changes made while unlocked are accepted when it locks again.
- The lock state lives in `~/.ai-guardrails/`, outside the repo, where agents can't reach it (guardrail stay-in-repo).

## How it is enforced

Two checks, in `.ai/hooks/lock_guard.py`:

| Check | What it does |
|---|---|
| 1. Prevent | Blocks file tools and shell commands that would change a locked file: `>` / `>>` redirects, `rm`, `mv`, `cp`, `Set-Content`, `Out-File`, `New-Item`, `Remove-Item`, `sed -i`, `python -c`, formatters run on `.`, and so on. If a command mentions a locked path, every command in it must be read-only (`cat`, `rg`, `git diff`, `Get-Content`, `sed -n`, `find` without `-delete`). Running the hook scripts and their tests is allowed. |
| 2. Detect | At lock time it saves a sha256 of every locked file in the repo. If any of them changes while locked, by any means, every agent write or shell call is paused until the owner reviews it. |

**If you edit a locked file yourself** (for example in VS Code) without unlocking first, check 2 pauses the agents. Run `python .ai/hooks/guardrail_lock.py lock` to accept your change. The block message says this too.

| Tool | Wiring |
|---|---|
| Claude Code | `.claude/settings.json`: `PreToolUse` on `Bash\|PowerShell\|Edit\|Write\|MultiEdit\|NotebookEdit` |
| Codex | `.codex/hooks.json`: `PreToolUse` on `Bash` and `apply_patch` |
| Gemini CLI | `.gemini/settings.json`: `BeforeTool` on `run_shell_command`, `write_file`, `replace` |
| Cursor, Copilot and others | `AGENTS.md` rule only |

## Change the rule

Unlock first, then edit `PROTECTED_IN_REPO`, `PROTECTED_OUTSIDE`, `DEFAULT_MINUTES` or `MAX_MINUTES` in `.ai/hooks/guardrail_lock.py`. Run the tests:

```sh
python -m unittest discover -s .ai/hooks -p "test_*.py" -v
```

## Known limits

- **A script that changes a locked file by itself** (for example `python features/x/tool.py` with no locked path in the command) is not stopped by check 1. Check 2 catches it on the agent's next write or shell call.
- **Deleting the lock state.** If `~/.ai-guardrails/` is deleted, the next call creates a new lock and accepts the files as they are at that moment.
- `~/.claude/settings*.json` and the other files outside the repo are write-blocked for agents, but not hash-checked. The agent apps change them on their own.
- `.claude/settings.local.json` is write-blocked for agents but not hash-checked. Claude Code writes it when you click "always allow".
- MCP tools that write files are not covered.
- Codex and Gemini configs were not tested on this machine (neither was installed).
