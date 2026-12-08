# Guardrail: stay-in-repo

## Rule

AI agents work only inside this repo folder. They can't read, write, list or `cd` anywhere else.

| Place | Agents |
|---|---|
| This repo (any subfolder) | allowed |
| Their own agent folder: `~/.claude`, `~/.codex`, `~/.gemini` | allowed (plans, memory, config) |
| System temp folder (`%TEMP%`, `/tmp`) | allowed (scratch files) |
| Everything else: home folder, Desktop, Documents, `~/.ssh`, other repos, `C:\`, `/etc` ... | blocked |

## How it is enforced

| Tool | Where | What is checked |
|---|---|---|
| Claude Code | `.claude/settings.json`: hook on `Bash\|PowerShell\|Read\|Edit\|Write\|MultiEdit\|NotebookEdit\|Grep\|Glob` | file paths and paths in commands |
| Codex | `.codex/hooks.json`: hook on `Bash` and `apply_patch` | paths in commands, `workdir`, file names in patch headers |
| Gemini CLI | `.gemini/settings.json`: hook on shell, read, write, replace, glob, grep and list tools | file paths, `dir_path`, paths in commands |
| Cursor, Copilot and others | `AGENTS.md` rule only | no repo-level setting exists |

The shared check is `.ai/hooks/path_guard.py`. The repo root comes from the script's own location (two folders above `.ai/hooks/`), so it doesn't depend on any agent's settings.

In shell commands it looks for:

- Windows paths (`C:\...`, `"C:\Program Files\..."`) and network paths (`\\server\share`)
- Git Bash drive paths (`/c/Users/...`)
- Unix system paths starting with `/home`, `/etc`, `/usr`, `/var`, `/tmp`, `/Users` and other top-level folders. Only these count, so a string like `"/api/users"` is not treated as a path.
- The home folder: `~`, `$HOME`, `$env:USERPROFILE`, `%APPDATA%` and similar variables
- Paths with `..`. These are resolved, so `cd features && cd ..` is fine, but `cd ..` from the repo root is blocked.
- A bare `cd` (it goes to the home folder)

Always fine: `/dev/null`, `NUL`, `$null`, and URLs such as `https://...`.

## Change the rule

- Allowed outside folders: `ALLOWED_OUTSIDE` at the top of `.ai/hooks/path_guard.py`.
- After a change, run the tests:
  ```sh
  python -m unittest discover -s .ai/hooks -p "test_*.py" -v
  ```

## Known limits

- **Paths built at runtime are not caught.** For example `$p = "C:\" + "Users"; ls $p`, or a script that opens an outside path by itself.
- **Tools still use their own folders.** `pip`, `pnpm` and `docker` read caches and global installs outside the repo. That is allowed, because the path is not in the command text.
- **Some false blocks:**
  - Docker container paths like `-v data:/var/lib/postgresql/data` look like outside paths. Put such mounts in `docker-compose.yml`.
  - A string like `"/v/1"` looks like a Git Bash drive path.
- Codex and Gemini configs were not tested on this machine (neither was installed).
- Guardrail files are not locked. An agent could edit them.
