# Guardrail: ask-before-server-db

## Rule

AI agents never start, stop or connect to a server, database or container on their own. They ask the owner first, in every mode, including auto mode.

| Needs approval | Examples |
|---|---|
| Python servers | `uvicorn`, `gunicorn`, `fastapi dev/run`, `flask run`, `python -m http.server`, `manage.py runserver` |
| Node servers | `pnpm/npm/yarn/bun dev`, `start`, `preview`, `serve`, `next dev/start`, `vite`, `nodemon`, `serve` |
| Containers and infra | `docker run/exec/start/stop...`, `docker compose up/down/run/config...`, `podman`, `kubectl`, `helm`, `Start-Service`, `net start` |
| Databases and brokers | `psql`, `redis-server`, `redis-cli`, `mongosh`, `mysql`, `sqlite3`, Kafka, RabbitMQ, NATS |
| Migrations | `alembic`, `prisma migrate/db/studio`, `drizzle-kit push/migrate`, `manage.py migrate`, `knex`, `sequelize`, `typeorm` |

**Runs without asking:**
- Tests and builds: `pytest`, `pnpm test`, `pnpm install`, `pnpm build`, `vite build`.
- Read-only docker: `docker ps`, `docker images`, `docker logs`, `docker version`, `docker info`, `docker compose ps/logs/ls`.
- Any command with `--help` or `--version`.

The check also finds these commands behind wrappers: `cd x && ...`, `python -m ...`, `.venv\Scripts\uvicorn.exe`, `npx`, `pnpm exec`, `uv run`, `Start-Process`, `bash -c "..."`, `powershell -Command "..."`, `cmd /c`, `nohup`, `FOO=1 ...`.

## How it is enforced

| Tool | Where | What happens |
|---|---|---|
| Claude Code | `.claude/settings.json`: `server_guard.py --mode ask` on `Bash\|PowerShell` | The hook returns `permissionDecision: "ask"`, and Claude shows a permission prompt. Verified live in auto mode on 2026-12-08: the prompt appeared for `docker compose config`. |
| Codex | `.codex/rules/server-db.rules` with `decision = "prompt"` | Codex prompts before running the command. Codex hooks can't "ask", so this uses rules. |
| Gemini CLI | `.gemini/settings.json`: `server_guard.py --mode deny` on `run_shell_command` | Blocked. The agent asks in chat and the owner runs the command. Gemini hooks can't "ask", and project-level policies are disabled in Gemini. |
| Cursor, Copilot and others | `AGENTS.md` rule only | Not enforced. |

## Change the rule

- Tool lists: the constants at the top of `.ai/hooks/server_guard.py` (`ALWAYS_ASK`, `ASK_SUBCOMMANDS`, `RUN_SCRIPTS`, `DOCKER_READ_ONLY` ...).
- Codex: `.codex/rules/server-db.rules`. Keep it in sync with the Python lists.
- After a change, run the tests:
  ```sh
  python -m unittest discover -s .ai/hooks -p "test_*.py" -v
  ```

## Known limits

- Claude's docs don't say what a hook `"ask"` does in `bypassPermissions` mode. In `dontAsk` mode and in non-interactive runs (`claude -p`), an ask becomes a deny.
- Codex docs don't say what `"prompt"` rules do under `--full-auto`, `--yolo` or approval policy `never`. The project `.codex/` layer must be trusted for the rules to load.
- A server started from inside a script is not seen. Examples: `python main.py` that calls `uvicorn.run()`, or `python -c "..."`.
- A plain `node server.js` is not covered, because `node` can run any script.
- Codex rules match prefixes only, so wrappers like `cd x && uvicorn` or `Start-Process` may not prompt in Codex.
- Codex and Gemini configs were not tested on this machine (neither was installed).
- Guardrail files are not locked. An agent could edit them.
