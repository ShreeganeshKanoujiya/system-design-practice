# Guardrail: env-files

## Rule

AI agents cannot read or write real env files. Only `.env.example` is open to them.

| Agents can read and write | Agents can't read or write |
|---|---|
| `.env.example` (any folder) | `.env`, `.env.local`, `.env.development`, `.env.production`, `.env.test`, any other `.env.*` (any folder) |

When an agent needs a new variable, it adds the key to `.env.example` with a placeholder value. The owner copies it into `.env` and fills in the real value.

## How it is enforced

| Tool | Where | What is checked |
|---|---|---|
| Claude Code | `.claude/settings.json`: hook on `Bash\|PowerShell\|Read\|Edit\|Write\|MultiEdit\|NotebookEdit\|Grep\|Glob`, plus `permissions.deny` for `.env` and common variants | command text and file paths |
| Codex | `.codex/hooks.json`: hook on `Bash` and `apply_patch` | command text and file names in patch headers |
| Gemini CLI | `.gemini/settings.json`: hook on shell, read, write, replace, glob and grep tools | command text and file paths |
| Cursor | `.cursorignore` | best-effort, Cursor's own handling |
| Copilot and others | `AGENTS.md` rule only | no repo-level setting exists |

The shared check is `.ai/hooks/env_guard.py`. It only looks at **paths and command text**, never at file content. So writing a README that mentions `.env` is fine.

Names that are **not** treated as env files: `.venv`, `.envrc`, `process.env`, `os.environ`, `$env:PATH`.

## Change the rule

- Allowed names: `ALLOWED_NAMES` at the top of `.ai/hooks/env_guard.py`.
- Claude's extra deny list: `permissions.deny` in `.claude/settings.json`.
- After a change, run the tests:
  ```sh
  python -m unittest discover -s .ai/hooks -p "test_*.py" -v
  ```

## Known limits

- **Indirect reads are not caught.** `grep -r SECRET .`, or a script that opens `.env` by itself, does not name the file in the command text.
- **Running the app is allowed.** `uvicorn`, `pnpm dev` or `docker compose up` may load `.env` at runtime. Values only reach the agent if something prints them.
- Only `.env` and `.env.*` names are covered. Files like `prod.env` are not.
- A Python virtualenv folder named `.env` would also be blocked. Use `.venv` (the repo convention).
- `.cursorignore` was not verified against Cursor's current docs.
- Codex and Gemini configs were not tested on this machine (neither was installed).
- Guardrail files are not locked. An agent could edit them.
