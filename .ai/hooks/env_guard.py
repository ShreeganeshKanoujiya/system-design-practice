#!/usr/bin/env python3
"""Guardrail "env-files": AI agents cannot read or write real .env files.

Only .env.example may be read or written. Every other .env-style file
(.env, .env.local, .env.production, ...) in any folder is blocked.

Used as a pre-tool hook by Claude Code, Codex and Gemini CLI. The hook JSON
arrives on stdin.
  - Shell tools: the command text is checked for .env file names.
  - File tools: only the path fields are checked, never the file content.
  - Codex apply_patch: the file names in the patch headers are checked.

    Exit 0: allow.
    Exit 2: block. The reason is printed on stderr.

Manual test:  python .ai/hooks/env_guard.py --check "cat .env"
Rule:         .ai/guardrails/env-files.md
"""

from __future__ import annotations

import json
import re
import sys

# ---------------------------------------------------------------------------
# Policy. Change the rule here.
# ---------------------------------------------------------------------------

# The only .env-style file names agents may touch (lower case).
ALLOWED_NAMES = {".env.example"}

RULE_FILE = ".ai/guardrails/env-files.md"

# A .env-style file name: .env, .env.local, .env.production.local ...
# Not matched: .venv, .envrc, process.env, os.environ, $env:PATH
ENV_FILE = re.compile(r"(?<![\w.-])\.env(?:\.[\w-]+)*(?![\w-])", re.IGNORECASE)

# Tool input fields that hold a file path or a path glob.
PATH_KEYS = ("file_path", "notebook_path", "absolute_path", "path", "paths",
             "dir_path", "include", "glob")
# Tools whose `pattern` field is a path glob (in other tools it is a regex).
GLOB_TOOLS = {"glob"}
# Tools that run shell commands.
SHELL_TOOLS = {"bash", "powershell", "run_shell_command", "shell", "exec_command"}

# File names inside a Codex patch.
PATCH_FILE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.MULTILINE)


def find_env_files(text: str) -> list[str]:
    """Return the blocked .env file names found in a command or path."""
    return [m.group(0) for m in ENV_FILE.finditer(text)
            if m.group(0).lower() not in ALLOWED_NAMES]


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def texts_to_check(tool_name: str, tool_input: dict) -> list[str]:
    """Pick the command text and path fields that must be checked."""
    name = (tool_name or "").lower()
    texts: list[str] = []

    command = tool_input.get("command")
    if command is not None:
        text = " ".join(map(str, command)) if isinstance(command, list) else str(command)
        if name == "apply_patch" or "*** Begin Patch" in text:
            texts += PATCH_FILE.findall(text)
        else:
            texts.append(text)

    for key in PATH_KEYS:
        texts += _strings(tool_input.get(key))
    if name in GLOB_TOOLS:
        texts += _strings(tool_input.get("pattern"))

    # A shell tool with an unknown input shape: check every string.
    if command is None and name in SHELL_TOOLS:
        texts += _strings(tool_input)
    return texts


def violations(tool_name: str, tool_input: dict) -> list[str]:
    found = []
    for text in texts_to_check(tool_name, tool_input):
        found += find_env_files(text)
    return sorted(set(found))


def main(argv: list[str]) -> int:
    if argv[:1] == ["--check"]:
        found = find_env_files(" ".join(argv[1:]))
    else:
        raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("hook input is not a JSON object")
            tool_input = data.get("tool_input", data.get("toolInput", {}))
            if not isinstance(tool_input, dict):
                tool_input = {"command": tool_input}
            found = violations(str(data.get("tool_name", "")), tool_input)
        except ValueError:
            print(
                "Blocked by guardrail env-files: could not read the hook input, "
                f"so the call was not checked. Rule: {RULE_FILE}",
                file=sys.stderr,
            )
            return 2

    if found:
        print(
            f"Blocked by guardrail env-files: {', '.join(found)} is a real env file. "
            "AI agents may only read or write .env.example. "
            "Add new keys to .env.example and ask the owner to fill .env. "
            f"Rule: {RULE_FILE}",
            file=sys.stderr,
        )
        return 2
    if argv[:1] == ["--check"]:
        print("allowed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
