# AGENTS.md

Rules for every AI coding agent working in this repo: Claude Code, Codex, Gemini CLI, Cursor, Copilot and others.

This file is the **single source of truth**. `CLAUDE.md` and `GEMINI.md` only import it. Put new rules here, not there.

## 1. What this repo is

A personal **system design practice** repo. Each concept is practised as a self-contained **feature**, in this order:

1. High-level design (HLD)
2. Low-level design (LLD)
3. A working implementation with tests

The owner is learning. In every doc, explain **why** a design choice was made and what it gave up, not only what was built.

## 2. Response style

| Rule | Meaning |
|---|---|
| No over-explain | Get to the point. Skip extra background. |
| Simple words | Use easy words. Avoid heavy jargon. |
| Hinglish in chat | Chat replies use a Hindi + English mix. |
| English in the repo | Every file in the repo stays in English. |
| No long paragraphs | Break the answer into short pieces. |
| Points and tables | Use bullets or tables. |
| Proper spacing | Leave space between lines. Do not pack text together. |
| Crisp | Say only what is needed. |
| No em-dashes | Do not use an em-dash. Use a comma or a period. |

Apply this to every response: code, explanation, and discussion.

## 3. Repo map

```
AGENTS.md             <- rules for all agents (this file)
CLAUDE.md, GEMINI.md  <- import AGENTS.md; no rules of their own
README.md             <- human overview
.editorconfig         <- editor indentation/whitespace settings
.ai/
  LOG.md              <- repo-wide, append-only activity log (all agents)
  hooks/              <- shared hook scripts (one copy of each check)
  guardrails/         <- guardrail rules: what is enforced and how
.githooks/            <- git hooks (backup guardrail layer), on via local core.hooksPath
.claude/settings.json <- Claude Code hook wiring
.codex/               <- Codex hook wiring (hooks.json) and command rules (rules/)
.gemini/settings.json <- Gemini CLI hook wiring
.cursorignore         <- keeps real .env files away from Cursor
features/
  <feature-name>/     <- one folder per concept, kebab-case
```

## 4. Anatomy of a feature

```
features/<feature-name>/
  README.md           what the concept is, why it matters, requirements
  feature.yaml        metadata: status, stack, infra, concepts
  HLD.md              requirements, estimates, API, data model, architecture, scaling, trade-offs
  LLD.md              modules/classes, interfaces, algorithm, sequence diagrams, edge cases, test plan
  PROGRESS.md         status, next steps, open questions, session log
  backend/            created when coding starts (FastAPI or Node)
  frontend/           optional (React or Next.js)
  docker-compose.yml  optional: infra the feature needs (Redis, Postgres, Kafka...)
```

## 5. Feature workflow

1. **Start**
   - Create `features/<feature-name>/` with the files in section 4. Use kebab-case, e.g. `rate-limiter`.
   - Fill `feature.yaml`.
2. **HLD**: write `HLD.md`, then set `status: hld`.
3. **LLD**: write `LLD.md`, then set `status: lld`.
4. **Implement**: write code and tests in `backend/` (and `frontend/` if the feature has one), then set `status: implementing`.
5. **Done**: when tests pass and the docs match the code, set `status: done`.

Don't jump to code before `HLD.md` and `LLD.md` exist, unless the owner asks for it. Keep `feature.yaml` `status` and `PROGRESS.md` **Status** in sync.

## 6. Rules

- Features are **self-contained**: own dependencies, own config, no imports across features. Duplicating a small helper is fine.
- The stack is chosen **per feature** in `feature.yaml`. Read it before installing or running anything.
- Draw diagrams in **Mermaid** inside Markdown. No binary images.
- Every implementation ships with **tests for the core logic**: the algorithm the concept is about (e.g. token-bucket refill), not only the HTTP route.
- **Git is read-only for agents.** You may only run `git status`, `git log`, `git diff` and `git show`. Never run any other git command (push, add, commit, clone, pull, fetch, reset, checkout, stash, config...) or any `gh` command, **even if the owner asks**. The owner runs every commit and push. Hooks block these commands. See `.ai/guardrails/git-read-only.md`.
- **Guardrail files are locked.** You can read but not change `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.ai/hooks/`, `.ai/guardrails/`, `.githooks/`, `.claude/`, `.codex/`, `.gemini/`, `.cursorignore`, `.gitignore`, or your global agent config. If a change is needed, ask the owner to unlock (`python .ai/hooks/guardrail_lock.py unlock <minutes>` in their own terminal). Never try to unlock yourself. See `.ai/guardrails/locked-config.md`.
- **Ask before any server or database work.** Never start, stop or connect to a server, database or container on your own (`uvicorn`, `pnpm dev`, `docker compose up`, `psql`, `redis-cli`, `alembic upgrade`...). Ask the owner in chat and wait for a yes. This holds in every mode, including auto mode. Tests and builds that don't start a server are fine. See `.ai/guardrails/ask-before-server-db.md`.
- **Stay inside this repo.** Don't read, write, list or `cd` anything outside this folder. The only exceptions are your own agent folder (`~/.claude`, `~/.codex`, `~/.gemini`) and the system temp folder. Hooks block this. See `.ai/guardrails/stay-in-repo.md`.
- **Never read or write real env files** (`.env`, `.env.local`, `.env.production`, any `.env.*`). Only `.env.example` is allowed. To add a variable, put the key in `.env.example` with a placeholder and ask the owner to fill `.env`. Hooks block this. See `.ai/guardrails/env-files.md`.
- Ask before adding a new top-level folder or a repo-wide tool.

## 7. Stack conventions

| Part     | Default          | Alternatives                              |
|----------|------------------|-------------------------------------------|
| backend  | FastAPI (Python) | Node + TypeScript (Fastify or Express)    |
| frontend | none             | React (Vite + TS), Next.js (App Router)   |
| infra    | none             | `docker-compose.yml` inside the feature   |

Add a frontend only when a UI helps show the concept (chat, live feed, dashboard). Use Next.js only when SSR or full-stack routing is part of what is being practised.

### FastAPI (`backend/`)

Layout: `app/main.py`, `app/...`, `tests/`, `requirements.txt`. The `requirements.txt` must include `pytest`, `httpx` and `ruff`.

```sh
cd features/<feature>/backend
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows PowerShell (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest
ruff check . && ruff format .
```

### Node + TypeScript (`backend/`)

Package manager **pnpm**, tests **vitest**. Layout: `src/`, `tests/`, `package.json` with `dev` and `test` scripts.

```sh
cd features/<feature>/backend
pnpm install
pnpm dev
pnpm test
```

### React (Vite + TS) or Next.js (`frontend/`)

Package manager **pnpm**.

```sh
cd features/<feature>
pnpm create vite frontend --template react-ts   # React
pnpm create next-app frontend --ts --app        # Next.js
cd frontend && pnpm dev
```

### Infra

```sh
cd features/<feature>
docker compose up -d
docker compose down
```

## 8. Multi-agent coordination

Different agents work in this repo at different times. Each one must be able to see what the others did.

**Before you start work**

1. Read the last ~20 entries of `.ai/LOG.md`.
2. If you are working on a feature, read its `PROGRESS.md` and `feature.yaml`.
3. Run `git log --oneline -15` and `git status`.

**After you finish (every session that changes files)**

1. In the feature's `PROGRESS.md`: update **Status**, **Next steps** and **Open questions**, and append a session entry under **Log**.
2. Append one line to `.ai/LOG.md`:
   `- YYYY-MM-DD | <agent> | <feature or "repo"> | <one-line summary>`
3. If the stage changed, update `status` in `feature.yaml`.

**Rules**

- Logs are **append-only**. Never edit or delete another agent's entries.
- Use your tool name as `<agent>`: `claude`, `codex`, `gemini`, `cursor`, `copilot`, and so on. Use `owner` for the owner's own entries.
- If another agent's work looks wrong, write it under **Open questions** in `PROGRESS.md`. Don't silently rewrite it.

## 9. Hooks and guardrails

Active guardrails are listed in `.ai/guardrails/README.md`. The scripts that enforce them are in `.ai/hooks/`.

| Guardrail | Rule |
|---|---|
| git-read-only | Only `git status`, `git log`, `git diff`, `git show`. No other git command, no `gh`. |
| env-files | No reading or writing `.env` or `.env.*`. Only `.env.example`. |
| locked-config | Rules, hooks, guardrails and agent config are read-only for you. Only the owner unlocks, for a set time. |
| ask-before-server-db | Ask the owner before starting, stopping or connecting to a server, database or container. |
| stay-in-repo | Work only inside this repo. Outside it, only your own agent folder and the system temp folder. |

- If a hook blocks you, stop and tell the owner which command they need to run. Don't retry it in another form.
- Never disable, bypass or work around a hook or guardrail.
- Don't add or change hooks or guardrails unless the owner asks and has unlocked them.
