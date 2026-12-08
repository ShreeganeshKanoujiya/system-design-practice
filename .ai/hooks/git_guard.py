#!/usr/bin/env python3
"""Guardrail "git-read-only", agent layer.

AI agents may only run read-only git commands. Every other git command,
and every gh (GitHub CLI) command, is blocked.

Used as a pre-tool hook by Claude Code, Codex and Gemini CLI. The hook JSON
arrives on stdin, and the shell command is in tool_input.command.

    Exit 0: allow.
    Exit 2: block. The reason is printed on stderr.

Manual test:  python .ai/hooks/git_guard.py --check "git push origin main"
Rule:         .ai/guardrails/git-read-only.md
"""

from __future__ import annotations

import json
import re
import sys

# ---------------------------------------------------------------------------
# Policy. Change the rule here.
# ---------------------------------------------------------------------------

# Git subcommands agents may run. Everything else is blocked.
ALLOWED_GIT = {"status", "log", "diff", "show"}

# Tools that are blocked completely.
BLOCKED_TOOLS = {"gh"}

# Options on an allowed subcommand that are still blocked (they write files).
BLOCKED_ARGS = ("--output",)

# Global git options (before the subcommand).
GLOBAL_OPTS_WITH_VALUE = {"-C", "--git-dir", "--work-tree", "--namespace"}
GLOBAL_FLAGS = {
    "--no-pager", "-P", "-p", "--paginate", "--bare", "--no-replace-objects",
    "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs",
    "--icase-pathspecs", "--no-optional-locks",
}
INFO_FLAGS = {"--version", "-v", "--help", "-h", "--exec-path", "--html-path",
              "--man-path", "--info-path"}
# Blocked global options: they change git config or run other programs.
BLOCKED_GLOBAL_PREFIXES = ("-c", "--config-env", "--exec-path=")

RULE_FILE = ".ai/guardrails/git-read-only.md"

# ---------------------------------------------------------------------------
# Finding git / gh calls inside a shell command line.
# ---------------------------------------------------------------------------

# A command starts at the beginning, or after one of these.
_SEP = r"(?:^|[;&|\n\r`(){}\"']|\$\()"
# Words that can sit in front of the real command.
_WRAPPER = (
    r"(?:[A-Za-z_][A-Za-z0-9_]*=\S*"          # FOO=bar git ...
    r"|sudo|env|command|exec|nohup|time|xargs|watch"
    r"|&"                                     # PowerShell call operator
    r"|start-process(?:\s+-filepath)?"
    r"|cmd(?:\.exe)?\s+/[ck]"
    r"|(?:ba|z)?sh(?:\.exe)?\s+-\w*c"
    r"|(?:powershell|pwsh)(?:\.exe)?(?:\s+-noprofile)?\s+-c(?:ommand)?)"
)
# Optional path in front of the tool: "C:\Program Files\Git\bin\", /usr/bin/
_PATH = r"(?:\"[^\"\n]*[\\/]|'[^'\n]*[\\/]|[^\s;&|\"'`(){}]*[\\/])?"
# The tool itself: git, git.exe, gh, or the dashed form git-lfs, git-commit ...
_TOOL = r"(git|gh)(?:-([A-Za-z0-9][\w-]*))?(?:\.exe)?[\"']?"
_END = r"(?=[\s;&|\"'`(){}]|$)"

TOOL_CALL = re.compile(
    _SEP + r"\s*(?:" + _WRAPPER + r"\s*)*[\"']?" + _PATH + _TOOL + _END,
    re.IGNORECASE,
)
# Where the arguments of one command end.
_SEGMENT_END = re.compile(r"[;&|\n\r`)]")


def check_git(dashed_sub: str | None, args: list[str]) -> str | None:
    """Return why this git call is blocked, or None if it is allowed."""
    if dashed_sub:
        sub, rest = dashed_sub, args
    else:
        i = 0
        while i < len(args):
            arg = args[i]
            if not arg.startswith("-"):
                break
            if arg.startswith(BLOCKED_GLOBAL_PREFIXES):
                return f"git option '{arg}' is not allowed"
            if arg in GLOBAL_OPTS_WITH_VALUE:
                i += 2
                continue
            if "=" in arg and arg.split("=", 1)[0] in GLOBAL_OPTS_WITH_VALUE:
                i += 1
                continue
            if arg in GLOBAL_FLAGS:
                i += 1
                continue
            if arg in INFO_FLAGS:
                return None
            return f"unknown git option '{arg}'"
        else:
            return None  # bare `git` only prints help
        sub, rest = args[i], args[i + 1:]

    if sub.lower() not in ALLOWED_GIT:
        return f"'git {sub}' is not allowed"
    for arg in rest:
        if arg.startswith(BLOCKED_ARGS):
            return f"'git {sub} {arg}' writes a file"
    return None


def find_violations(command: str) -> list[str]:
    """Return one reason per blocked git/gh call in a shell command line."""
    reasons = []
    for match in TOOL_CALL.finditer(command):
        tool, dashed_sub = match.group(1).lower(), match.group(2)
        segment = _SEGMENT_END.split(command[match.end():], maxsplit=1)[0]
        args = [a.strip("\"'") for a in segment.split()]
        args = [a for a in args if a]
        if tool in BLOCKED_TOOLS:
            reasons.append(f"'{tool}' is blocked")
            continue
        reason = check_git(dashed_sub, args)
        if reason:
            reasons.append(reason)
    return reasons


# ---------------------------------------------------------------------------
# Hook input
# ---------------------------------------------------------------------------

def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def commands_from_hook_input(raw: str) -> list[str]:
    """Pull the shell command(s) out of the hook JSON (Claude, Codex, Gemini)."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("hook input is not a JSON object")
    tool_input = data.get("tool_input", data.get("toolInput", {}))
    if not isinstance(tool_input, dict):
        tool_input = {"command": tool_input}
    command = tool_input.get("command")
    if command is None:
        return _strings(tool_input)
    if isinstance(command, list):
        parts = [str(p) for p in command]
        return [" ".join(parts), *parts]
    return [str(command)]


def main(argv: list[str]) -> int:
    if argv[:1] == ["--check"]:
        commands = [" ".join(argv[1:])]
    else:
        raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
        try:
            commands = commands_from_hook_input(raw)
        except ValueError:
            print(
                "Blocked by guardrail git-read-only: could not read the hook "
                f"input, so the command was not checked. Rule: {RULE_FILE}",
                file=sys.stderr,
            )
            return 2

    reasons = [r for c in commands for r in find_violations(c)]
    if reasons:
        print(
            f"Blocked by guardrail git-read-only: {'; '.join(reasons)}. "
            f"AI agents may only run: git {', git '.join(sorted(ALLOWED_GIT))}. "
            "gh is blocked. Ask the owner to run this command. "
            f"Rule: {RULE_FILE}",
            file=sys.stderr,
        )
        return 2
    if argv[:1] == ["--check"]:
        print("allowed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
