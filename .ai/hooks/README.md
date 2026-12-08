# Hooks (TBD)

Not defined yet. The owner will add them.

## Planned design

- **One copy of the logic.** Hook scripts live here, in `.ai/hooks/`.
- **Thin wiring per tool.** Each agent's own config only calls these scripts:
  - Claude Code: the `hooks` section of `.claude/settings.json`
  - Gemini CLI, Codex and others: their own hook config, pointing to the scripts here
- **Git hooks for checks every agent must obey.** All agents commit through git, so a check that must apply to everyone goes in a `.githooks/` folder. It is turned on for this repo only with `git config core.hooksPath .githooks` (local config, not global).
