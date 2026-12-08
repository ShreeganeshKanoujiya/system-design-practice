#!/usr/bin/env python3
"""Guardrail "stay-in-repo": AI agents only work inside this repo.

Agents may read, write, list and cd only inside the repo folder. The only
places outside the repo they may use are their own folders (~/.claude,
~/.codex, ~/.gemini) and the system temp folder.

Used as a pre-tool hook by Claude Code, Codex and Gemini CLI. The hook JSON
arrives on stdin.
  - File tools: every path field is resolved and checked.
  - Shell tools: paths in the command text are found, resolved and checked.
    `cd` is followed, so `cd features && cd ..` stays inside the repo.
  - Codex apply_patch: the file names in the patch headers are checked.

    Exit 0: allow.
    Exit 2: block. The reason is printed on stderr.

Manual test:  python .ai/hooks/path_guard.py --check "cat ../secret.txt"
Rule:         .ai/guardrails/stay-in-repo.md
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------------------
# Policy. Change the rule here.
# ---------------------------------------------------------------------------

# The repo root: this file lives in <repo>/.ai/hooks/.
REPO_ROOT = Path(__file__).resolve().parents[2]
HOME = Path.home()
TEMP_DIR = Path(tempfile.gettempdir())
WINDOWS = os.name == "nt"

# Places outside the repo that agents may still use.
ALLOWED_OUTSIDE = [HOME / ".claude", HOME / ".codex", HOME / ".gemini", TEMP_DIR]
if not WINDOWS:
    ALLOWED_OUTSIDE.append(Path("/tmp"))

RULE_FILE = ".ai/guardrails/stay-in-repo.md"

# Device paths that are always fine (e.g. `2>/dev/null`).
DEVICE_PATHS = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/dev/tty"}
# Environment variables that point to folders outside the repo.
PATH_VARS = {"HOME", "USERPROFILE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "TEMP",
             "TMP", "TMPDIR", "PROGRAMFILES", "PROGRAMDATA", "SYSTEMROOT", "WINDIR",
             "ONEDRIVE", "PUBLIC", "ALLUSERSPROFILE"}
TEMP_VARS = {"TEMP", "TMP", "TMPDIR"}
# Unix top-level folders. Only these count as absolute paths, so strings
# like "/api/users" are not treated as paths.
UNIX_ROOTS = ("home", "etc", "usr", "var", "root", "opt", "mnt", "Users", "Volumes",
              "private", "proc", "sys", "bin", "sbin", "lib", "lib64", "srv", "boot",
              "media", "tmp", "dev")

# Tool input fields that hold a file path, a folder or a path glob.
PATH_KEYS = ("file_path", "notebook_path", "absolute_path", "path", "paths",
             "dir_path", "directory", "workdir", "include", "glob")
# Fields that set the working folder of a shell tool.
WORKDIR_KEYS = ("workdir", "dir_path", "directory")
# Tools whose `pattern` field is a path glob (in other tools it is a regex).
GLOB_TOOLS = {"glob"}
SHELL_TOOLS = {"bash", "powershell", "run_shell_command", "shell", "exec_command"}

# ---------------------------------------------------------------------------
# Finding paths in a shell command.
# ---------------------------------------------------------------------------

_P = r"[^\s\"'|;&<>(){}`]"  # one unquoted path character
_WIN_QUOTED = re.compile(r"(?<=[\"'])[A-Za-z]:[\\/][^\"'\n]*")
_WIN = re.compile(r"(?<![\w\"'])[A-Za-z]:[\\/]" + _P + "*")
_UNC = re.compile(r"(?<![\w\\])\\\\" + _P + "+")
_UNIX = re.compile(
    r"(?<![\w.:/\\~-])/(?:[A-Za-z]/|(?:" + "|".join(UNIX_ROOTS)
    + r")(?=[/\s\"'|;&<>(){}`]|$))" + _P + "*",
    re.IGNORECASE,
)
_TILDE = re.compile(r"(?<![\w.~-])~(?:[\\/]" + _P + r"*)?(?=[\s\"'|;&<>(){}`]|$)")
_VAR = re.compile(r"(?:\$env:(\w+)|\$\{(\w+)\}|\$(\w+)|%(\w+)%)(" + _P + "*)", re.IGNORECASE)
_TOKEN = re.compile(r"[^\s\"'|;&<>(){}`=,]+")
_SEGMENTS = re.compile(r"&&|\|\||;|\r?\n")
_BARE_CD = re.compile(r"(?:cd|chdir|pushd|set-location|sl)", re.IGNORECASE)
_CD = re.compile(r"(?:cd|chdir|pushd|set-location|sl)\s+(.+)", re.IGNORECASE | re.DOTALL)
_CD_FLAGS = re.compile(r"^(?:/d\s+|-(?:literal)?path\s+)", re.IGNORECASE)
_PATCH_FILE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.MULTILINE)


def _norm(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def is_allowed(path: str) -> bool:
    """True if the path is inside the repo or an allowed outside folder."""
    target = _norm(path)
    for root in [REPO_ROOT, *ALLOWED_OUTSIDE]:
        base = _norm(root)
        if target == base or target.startswith(base.rstrip(os.sep) + os.sep):
            return True
    return False


def to_abs(raw: str, base: str) -> str | None:
    """Turn a path as written in a command into an absolute path.

    Returns None when it is not a path we can judge (e.g. `-` or /dev/null).
    """
    text = raw.strip().strip("\"'")
    if not text or text == "-" or text.lower() in DEVICE_PATHS:
        return None

    var = _VAR.match(text)
    if var:
        name = next(g for g in var.groups()[:4] if g).upper()
        if name not in PATH_VARS:
            return None  # unknown variable: can't tell
        value = os.environ.get(name)
        if not value:
            if name == "HOME":
                value = str(HOME)
            elif name in TEMP_VARS:
                value = str(TEMP_DIR)
            else:
                value = os.sep + name  # unknown value: treat as outside
        text = value + var.group(5)

    if text.startswith("~"):
        text = str(HOME) + text[1:]
    if WINDOWS:
        if re.match(r"^/[A-Za-z](?:/|$)", text):  # Git Bash: /c/Users -> C:/Users
            text = f"{text[1]}:/{text[3:]}"
        elif re.match(r"^/tmp(?:/|$)", text, re.IGNORECASE):  # Git Bash /tmp is %TEMP%
            text = str(TEMP_DIR) + text[4:]
    return os.path.normpath(os.path.join(base, text))


def _candidates(segment: str) -> list[str]:
    found = []
    found += _WIN_QUOTED.findall(segment)
    found += _WIN.findall(segment)
    found += _UNC.findall(segment)
    found += _UNIX.findall(segment)
    found += _TILDE.findall(segment)
    found += [m.group(0) for m in _VAR.finditer(segment)]
    found += [t for t in _TOKEN.findall(segment)
              if "://" not in t and ".." in re.split(r"[\\/]", t)]
    return found


def check_command(command: str, cwd: str) -> list[str]:
    """Return the paths in a shell command that lead outside the repo."""
    blocked = []
    base = cwd
    for segment in _SEGMENTS.split(command):
        segment = segment.strip()
        if not segment:
            continue
        if _BARE_CD.fullmatch(segment):
            blocked.append(f"{segment} (goes to the home folder)")
            continue
        cd = _CD.fullmatch(segment)
        if cd:
            target = _CD_FLAGS.sub("", cd.group(1).strip())
            new_base = to_abs(target, base)
            if new_base is None:
                continue
            if is_allowed(new_base):
                base = new_base
            else:
                blocked.append(target)
            continue
        for candidate in _candidates(segment):
            path = to_abs(candidate, base)
            if path and not is_allowed(path):
                blocked.append(candidate)
    return blocked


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


def _strip_glob(path: str) -> str:
    cut = [i for i in (path.find(c) for c in "*?[{") if i >= 0]
    return path[:min(cut)] if cut else path


def check_tool(tool_name: str, tool_input: dict, cwd: str) -> list[str]:
    """Return the paths in one tool call that lead outside the repo."""
    name = (tool_name or "").lower()
    blocked = []

    paths = []
    for key in PATH_KEYS:
        paths += _strings(tool_input.get(key))
    if name in GLOB_TOOLS:
        paths += _strings(tool_input.get("pattern"))
    for path in paths:
        plain = _strip_glob(path)
        resolved = to_abs(plain, cwd) if plain.strip() else None
        if resolved and not is_allowed(resolved):
            blocked.append(path)

    base = cwd
    for key in WORKDIR_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str) and value.strip():
            resolved = to_abs(value, cwd)
            if resolved and is_allowed(resolved):
                base = resolved
            break

    command = tool_input.get("command")
    if command is not None:
        text = " ".join(map(str, command)) if isinstance(command, list) else str(command)
        if name == "apply_patch" or "*** Begin Patch" in text:
            for file_name in _PATCH_FILE.findall(text):
                resolved = to_abs(file_name, cwd)
                if resolved and not is_allowed(resolved):
                    blocked.append(file_name.strip())
        else:
            blocked += check_command(text, base)
    elif name in SHELL_TOOLS:
        for text in _strings(tool_input):
            blocked += check_command(text, base)
    return blocked


def main(argv: list[str]) -> int:
    if argv[:1] == ["--check"]:
        blocked = check_command(" ".join(argv[1:]), os.getcwd())
    else:
        raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("hook input is not a JSON object")
            tool_input = data.get("tool_input", data.get("toolInput", {}))
            if not isinstance(tool_input, dict):
                tool_input = {"command": tool_input}
            cwd = data.get("cwd") or os.getcwd()
            blocked = check_tool(str(data.get("tool_name", "")), tool_input, str(cwd))
        except ValueError:
            print(
                "Blocked by guardrail stay-in-repo: could not read the hook input, "
                f"so the call was not checked. Rule: {RULE_FILE}",
                file=sys.stderr,
            )
            return 2

    if blocked:
        unique = list(dict.fromkeys(blocked))
        print(
            f"Blocked by guardrail stay-in-repo: {', '.join(unique)} is outside the repo. "
            f"AI agents may only work inside {REPO_ROOT} "
            "(plus ~/.claude, ~/.codex, ~/.gemini and the system temp folder). "
            f"Rule: {RULE_FILE}",
            file=sys.stderr,
        )
        return 2
    if argv[:1] == ["--check"]:
        print("allowed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
