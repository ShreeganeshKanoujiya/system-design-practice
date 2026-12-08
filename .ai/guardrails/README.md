# Guardrails

Rules agents must not break, and how each one is enforced. The checks run through the scripts in `../hooks/`.

## Active

| Guardrail | Rule | Details |
|---|---|---|
| git-read-only | Agents may only run `git status`, `git log`, `git diff`, `git show`. All other git commands and all `gh` commands are blocked. | [git-read-only.md](git-read-only.md) |
| env-files | Agents can't read or write `.env` or `.env.*`. Only `.env.example` is allowed. | [env-files.md](env-files.md) |
| ask-before-server-db | Agents ask the owner before they start, stop or connect to a server, database or container, even in auto mode. | [ask-before-server-db.md](ask-before-server-db.md) |
| locked-config | Rules, hooks, guardrails and agent config are locked for agents. The owner unlocks for a set time; it locks again by itself. | [locked-config.md](locked-config.md) |
| stay-in-repo | Agents work only inside this repo. Outside it, only their own folder (`~/.claude`, `~/.codex`, `~/.gemini`) and the system temp folder. | [stay-in-repo.md](stay-in-repo.md) |

## Add a new guardrail

0. Guardrail files are locked. Unlock first: `python .ai/hooks/guardrail_lock.py unlock 30`.
1. Write `<name>.md` here: the rule, how it is enforced, known limits.
2. Put the check script in `../hooks/` and wire it into each agent's config.
3. Add a row to the table above and a line to `AGENTS.md` section 9.
