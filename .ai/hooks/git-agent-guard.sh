#!/bin/sh
# Guardrail "git-read-only", git layer (backup).
#
# Called by the hooks in .githooks/. Stops the git action when an AI agent
# runs it. The owner's own terminal and the VS Code git UI have none of the
# variables below, so the owner can still commit and push.
#
# Usage: git-agent-guard.sh <hook-name> [hook args...]
# Rule:  .ai/guardrails/git-read-only.md

# Environment variables that AI agents set in the shells they run.
# Add more here when a new agent is used.
AGENT_ENV_VARS="AI_AGENT CLAUDECODE GEMINI_CLI CODEX_SANDBOX CODEX_SANDBOX_NETWORK_DISABLED CODEX_THREAD_ID CURSOR_AGENT"

hook_name="$1"
shift

# These hooks get data on stdin. Read it so git never hits a closed pipe.
case "$hook_name" in
  pre-push|reference-transaction) cat >/dev/null ;;
esac

# reference-transaction runs for "prepared", "committed" and "aborted".
# Only "prepared" can stop the change.
if [ "$hook_name" = "reference-transaction" ] && [ "$1" != "prepared" ]; then
  exit 0
fi

for var in $AGENT_ENV_VARS; do
  eval "value=\${$var:-}"
  if [ -n "$value" ]; then
    echo "Blocked by guardrail git-read-only ($hook_name): AI agents cannot change git ($var is set)." >&2
    echo "Ask the owner to run this git command. Rule: .ai/guardrails/git-read-only.md" >&2
    exit 1
  fi
done

exit 0
