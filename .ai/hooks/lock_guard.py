#!/usr/bin/env python3
"""Guardrail "locked-config": agents can't change rules, hooks, guardrails or
agent config while they are locked.

Two checks:
  1. Prevent: block file tools and shell commands that would change a
     protected file (see PROTECTED_IN_REPO in guardrail_lock.py).
  2. Detect: if a protected file changed since the lock (by any means),
     pause every write or shell call until the owner reviews it.

Agents may never unlock (only the owner, from their own terminal).

    Exit 0: allow.
    Exit 2: block. The reason is printed on stderr.

Rule: .ai/guardrails/locked-config.md
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
from pathlib import Path  # noqa: E402

import guardrail_lock as gl  # noqa: E402
import path_guard as pg  # noqa: E402

RULE_FILE = ".ai/guardrails/locked-config.md"
UNLOCK_HINT = "python .ai/hooks/guardrail_lock.py unlock <minutes>"

# Commands that only read or print. If a command mentions a protected path,
# every command word in it must be one of these.
READ_ONLY = {
    "cat", "type", "gc", "get-content", "head", "tail", "less", "more",
    "grep", "egrep", "fgrep", "rg", "findstr", "select-string", "sls",
    "ls", "dir", "gci", "get-childitem", "tree", "wc", "diff", "fc", "cmp",
    "stat", "file", "test-path", "resolve-path", "get-item", "gi", "get-filehash",
    "code", "git", "echo", "write-output", "write-host", "pytest", "jq",
    "sha256sum", "md5sum", "realpath", "readlink", "basename", "dirname", "pwd",
    "convertfrom-json", "convertto-json", "out-null", "out-host", "out-string",
    "select-object", "select", "where-object", "where", "?", "foreach-object", "%",
    "measure-object", "measure", "sort-object", "sort", "format-table", "ft",
    "format-list", "fl", "join-path", "split-path", "exit", "true", "false",
    "sed", "find",
}
# PowerShell / shell keywords: not commands by themselves.
CONTROL = {"foreach", "for", "if", "elseif", "else", "while", "do", "try", "catch",
           "finally", "switch", "function", "param", "return", "then", "fi", "done"}
CD_WORDS = {"cd", "chdir", "pushd", "set-location", "sl"}
WRAPPERS = {"sudo", "env", "nohup", "time", "exec", "command", "&", "call"}
PYTHON = {"python", "python3", "py", "pythonw"}
SHELLS = {"sh", "bash"}
SAFE_PY_MODULES = {"unittest", "pytest", "json.tool"}
FIND_WRITES = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls"}
# Folders whose scripts agents may run (running is reading).
RUNNABLE_DIRS = (".ai/hooks", ".githooks")

FILE_WRITE_KEYS = ("file_path", "notebook_path", "absolute_path")
SHELL_TOOLS = {"bash", "powershell", "run_shell_command", "shell", "exec_command"}

_SPLIT = re.compile(r"&&|\|\||[;|\n\r{}]")
_TOKEN = re.compile(r"\"[^\"]*\"|'[^']*'|[^\s(),]+")
_PARTS = re.compile(r"[\s(),'\"=;]+")
_REDIRECT = re.compile(r"(?:\d|&|\*)?>>?\s*(?!&)(\"[^\"]*\"|'[^']*'|[^\s;&|<>()]+)")
_PATCH_FILE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.MULTILINE)


def _norm(path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def is_protected(path: str, root: Path) -> bool:
    target = _norm(path)
    for p in gl.protected_paths(root):
        base = _norm(p)
        if target == base or target.startswith(base.rstrip(os.sep) + os.sep):
            return True
    return False


def touches_protected(path: str, root: Path) -> bool:
    """Protected, or a folder that contains protected files (e.g. `.ai`, `.`)."""
    if is_protected(path, root):
        return True
    target = _norm(path).rstrip(os.sep) + os.sep
    return any(_norm(p).startswith(target) for p in gl.protected_paths(root))


def _resolve(token: str, base: str) -> str | None:
    text = token.strip().strip("\"'")
    if not text or "://" in text:
        return None
    cut = [i for i in (text.find(c) for c in "*?[") if i >= 0]
    if cut:
        text = text[:min(cut)]
        if not text:
            return os.path.normpath(base)
    return pg.to_abs(text, base)


def _tool(token: str) -> str:
    name = re.split(r"[\\/]", token.strip("\"'"))[-1].lower()
    for ext in (".exe", ".cmd", ".bat", ".ps1"):
        if name.endswith(ext):
            return name[: -len(ext)]
    return name


def _first_arg(args: list[str]) -> str | None:
    for a in args:
        if not a.startswith("-"):
            return a
    return None


def _runnable(script: str | None, base: str, root: Path) -> bool:
    if not script:
        return False
    path = _resolve(script, base)
    if not path:
        return False
    target = _norm(path)
    return any(target.startswith(_norm(root / d) + os.sep) for d in RUNNABLE_DIRS)


def _is_read_only(raw_first: str, args: list[str], base: str, root: Path) -> bool:
    if raw_first[:1] in "\"'":  # a string literal: PowerShell just prints it
        return True
    name = _tool(raw_first)
    if name in CONTROL:
        return True
    if name == "sed":
        return not any(a == "--in-place" or a.startswith("-i") for a in args)
    if name == "find":
        return not any(a in FIND_WRITES for a in args)
    if name in READ_ONLY:
        return True
    if name in PYTHON:
        if "-c" in args:
            return False
        if "-m" in args:
            i = args.index("-m")
            return i + 1 < len(args) and args[i + 1] in SAFE_PY_MODULES
        return _runnable(_first_arg(args), base, root)
    if name in SHELLS:
        return "-c" not in args and _runnable(_first_arg(args), base, root)
    return False


def check_command(command: str, cwd: str, root: Path) -> list[str]:
    """Reasons a shell command would change a protected path (empty = fine)."""
    reasons = []
    base = cwd
    mentions: list[str] = []
    words: list[tuple[str, list[str], str]] = []

    for segment in _SPLIT.split(command):
        segment = segment.strip()
        if not segment:
            continue
        for m in _REDIRECT.finditer(segment):
            target = _resolve(m.group(1), base)
            if target and is_protected(target, root):
                reasons.append(f"writes to {m.group(1).strip(chr(34) + chr(39))}")
        tokens = [t for t in _TOKEN.findall(segment) if t.strip("\"'")]
        while tokens and (tokens[0].lower() in WRAPPERS or re.match(r"^[A-Za-z_]\w*=", tokens[0])):
            tokens = tokens[1:]
        if not tokens:
            continue
        if tokens[0].lower() in CD_WORDS:
            rest = [t for t in tokens[1:] if t.lower() not in ("/d", "-path", "-literalpath")]
            new_base = _resolve(rest[0], base) if rest else None
            if new_base:
                base = new_base
            continue
        for token in tokens:
            # Look inside quoted code and --flag=value too.
            for part in _PARTS.split(token):
                if not part:
                    continue
                path = _resolve(part, base)
                if path and touches_protected(path, root):
                    mentions.append(part)
        words.append((tokens[0], [t.strip("\"'") for t in tokens[1:]], base))

    if mentions:
        for first, args, word_base in words:
            if not _is_read_only(first, args, word_base, root):
                reasons.append(f"'{_tool(first)}' in a command that touches {mentions[0]}")
                break
    return reasons


def owner_only_violations(text: str) -> list[str]:
    """Things agents may never do, locked or not."""
    low = text.lower()
    if "guardrail_lock" in low and "unlock" in low:
        return ["only the owner can unlock"]
    if ".ai-guardrails" in low:
        return ["the lock state is owner-only"]
    return []


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def _command_text(tool_input: dict) -> str | None:
    command = tool_input.get("command")
    if command is None:
        return None
    return " ".join(map(str, command)) if isinstance(command, list) else str(command)


def check(tool_name: str, tool_input: dict, cwd: str, root: Path = gl.REPO_ROOT,
          state_file: Path | None = None) -> list[str]:
    """Reasons to block this tool call (empty = allow)."""
    name = (tool_name or "").lower()
    text = _command_text(tool_input)
    is_patch = text is not None and (name == "apply_patch" or "*** Begin Patch" in text)
    shell_texts = []
    if text is not None and not is_patch:
        shell_texts = [text]
    elif text is None and name in SHELL_TOOLS:
        shell_texts = _strings(tool_input)

    reasons = [r for t in shell_texts for r in owner_only_violations(t)]
    for key in FILE_WRITE_KEYS:
        for value in _strings(tool_input.get(key)):
            path = pg.to_abs(value, cwd)
            if path and _norm(path).startswith(_norm(gl.STATE_DIR) + os.sep):
                reasons.append("the lock state is owner-only")
    if reasons:
        return reasons

    status, state = gl.current_status(root, state_file)
    if status == "unlocked":
        return []

    changed = gl.changed_files(root, state)
    if changed:
        return [f"protected files changed while locked: {', '.join(changed)}. "
                "Agents are paused until the owner reviews. Owner: if the change is yours, "
                "run `python .ai/hooks/guardrail_lock.py lock` to accept it; otherwise restore "
                "the files (`git diff` shows the change)"]

    for key in FILE_WRITE_KEYS:
        for value in _strings(tool_input.get(key)):
            path = pg.to_abs(value, cwd)
            if path and is_protected(path, root):
                reasons.append(f"{value} is locked")
    if is_patch:
        for file_name in _PATCH_FILE.findall(text):
            path = pg.to_abs(file_name.strip(), cwd)
            if path and is_protected(path, root):
                reasons.append(f"{file_name.strip()} is locked")
    for t in shell_texts:
        reasons += check_command(t, cwd, root)
    return reasons


def main() -> int:
    raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("hook input is not a JSON object")
        tool_input = data.get("tool_input", data.get("toolInput", {}))
        if not isinstance(tool_input, dict):
            tool_input = {"command": tool_input}
    except ValueError:
        print("Blocked by guardrail locked-config: could not read the hook input, "
              f"so the call was not checked. Rule: {RULE_FILE}", file=sys.stderr)
        return 2

    cwd = str(data.get("cwd") or os.getcwd())
    reasons = check(str(data.get("tool_name", "")), tool_input, cwd)
    if reasons:
        print(f"Blocked by guardrail locked-config: {'; '.join(dict.fromkeys(reasons))}. "
              "Rules, hooks, guardrails and agent config are locked for agents. "
              f"If a change is needed, ask the owner to unlock it from their own terminal: "
              f"`{UNLOCK_HINT}`. Never try to unlock yourself. Rule: {RULE_FILE}",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
