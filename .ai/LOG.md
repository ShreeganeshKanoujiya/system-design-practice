# Activity log

Append-only log of every session that changed this repo, by any agent or by the owner. Newest at the bottom. Never edit or delete existing entries.

Format: `- YYYY-MM-DD | <agent> | <feature or "repo"> | <one-line summary>`

Details go in each feature's `PROGRESS.md`.

- 2026-12-08 | claude | repo | Set up feature-based structure: AGENTS.md (shared rules), CLAUDE.md/GEMINI.md imports, features/_template, .ai log, hooks/guardrails placeholders.
- 2026-12-08 | claude | repo | Added "Response style" rules (section 2) to AGENTS.md.
- 2026-12-08 | claude | repo | Removed the README roadmap table and the AGENTS.md rules that pointed to it. Features are open-ended.
- 2026-12-08 | claude | repo | Added guardrail git-read-only: agent hooks (git_guard.py for Claude/Codex/Gemini) + git hooks backup (.githooks, local core.hooksPath). Agents may only run git status/log/diff/show; gh blocked.
- 2026-12-08 | claude | repo | Added guardrail env-files: env_guard.py wired into Claude/Codex/Gemini, Claude permissions.deny, .cursorignore. Agents can't read or write .env / .env.*; only .env.example.
- 2026-12-08 | claude | repo | Added guardrail stay-in-repo: path_guard.py wired into Claude/Codex/Gemini. Agents work only inside the repo; outside, only ~/.claude, ~/.codex, ~/.gemini and system temp.
- 2026-12-08 | claude | repo | Removed features/_template references from AGENTS.md and README (template was deleted; owner will add one later).
- 2026-12-08 | claude | repo | Added guardrail ask-before-server-db: server_guard.py (Claude: ask prompt, Gemini: block), Codex prompt rules in .codex/rules/server-db.rules. Server, DB and container commands need the owner's approval, even in auto mode.
- 2026-12-08 | claude | repo | Verified ask-before-server-db live: Claude showed a permission prompt in auto mode; owner approved. Guards now accept input with a UTF-8 BOM.
- 2026-12-08 | claude | repo | Added guardrail locked-config: lock_guard.py (Claude/Codex/Gemini) + owner CLI guardrail_lock.py (status / unlock <min> / lock, auto re-lock). Rules, hooks, guardrails and agent config are now locked for agents; tamper check pauses agents if a locked file changes.
