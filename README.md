# system-design-practice

## How it's organised

Every concept is a self-contained **feature** under `features/`:

- `README.md`: what the concept is, and its requirements
- `HLD.md`: architecture, capacity estimates, trade-offs
- `LLD.md`: modules, interfaces, the core algorithm, test plan
- `PROGRESS.md`: status, next steps, and a log of every session
- `backend/`, `frontend/`, `docker-compose.yml`: the code. The stack is chosen per feature: FastAPI or Node for the backend; React, Next.js or no frontend.

## Start a new feature

1. Create `features/<feature-name>/` with the files listed above.
2. Fill in `feature.yaml` (stack, infra, concepts).
3. Work through HLD, then LLD, then code and tests. Update `PROGRESS.md` as you go.

## Working with AI agents

The rules for every AI agent (Claude Code, Codex, Gemini CLI, Cursor, Copilot...) are in [AGENTS.md](AGENTS.md). `CLAUDE.md` and `GEMINI.md` just import it.

Agents record what they did in [.ai/LOG.md](.ai/LOG.md) and in each feature's `PROGRESS.md`, so any agent can pick up where another left off.

Git is read-only for agents: they can run `git status`, `log`, `diff` and `show`, nothing else. The owner does every commit and push. See [.ai/guardrails/git-read-only.md](.ai/guardrails/git-read-only.md). After a fresh clone, run `git config core.hooksPath .githooks` once.

Rules, hooks and guardrails are locked for agents. To let an agent change them, unlock for a few minutes from your own terminal: `python .ai/hooks/guardrail_lock.py unlock 15`. It locks again by itself. See [.ai/guardrails/locked-config.md](.ai/guardrails/locked-config.md).
