#!/usr/bin/env python3
"""Lock and unlock the guardrail files for AI agents.

Run this in YOUR OWN terminal. Agents are not allowed to unlock.

    python .ai/hooks/guardrail_lock.py status
    python .ai/hooks/guardrail_lock.py unlock 15     # minutes, 1 to 120
    python .ai/hooks/guardrail_lock.py lock

While locked, agents can't change the protected files listed below.
`unlock` opens them for a fixed time. After that they lock again by themselves.

The lock state lives outside the repo, in ~/.ai-guardrails/, where agents
can't reach it (guardrail stay-in-repo).

Rule: .ai/guardrails/locked-config.md
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Policy. Change the rule here (unlock first).
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
HOME = Path.home()

# Protected files and folders inside the repo, relative to the repo root.
PROTECTED_IN_REPO = [
    "AGENTS.md", "CLAUDE.md", "GEMINI.md",
    ".ai/hooks", ".ai/guardrails", ".githooks",
    ".claude", ".codex", ".gemini",
    ".cursorignore", ".gitignore",
]

# Protected agent config outside the repo. Agents can't write these, but they
# are not hash-checked: the agent apps change them on their own (for example
# when the owner changes a setting).
PROTECTED_OUTSIDE = [
    HOME / ".claude" / "settings.json",
    HOME / ".claude" / "settings.local.json",
    HOME / ".codex" / "config.toml",
    HOME / ".codex" / "hooks.json",
    HOME / ".codex" / "rules",
    HOME / ".gemini" / "settings.json",
    HOME / ".gemini" / "policies",
]

# Inside the repo but not hash-checked: Claude Code writes this file itself
# when the owner clicks "always allow" in a permission prompt.
NOT_HASHED = {".claude/settings.local.json"}

DEFAULT_MINUTES = 15
MAX_MINUTES = 120

STATE_DIR = HOME / ".ai-guardrails"

# ---------------------------------------------------------------------------


def state_path(root: Path = REPO_ROOT) -> Path:
    digest = hashlib.sha256(str(root).lower().encode("utf-8")).hexdigest()[:12]
    return STATE_DIR / f"{root.name}-{digest}.json"


def protected_paths(root: Path = REPO_ROOT) -> list[Path]:
    return [root / p for p in PROTECTED_IN_REPO] + PROTECTED_OUTSIDE + [STATE_DIR]


def _protected_files(root: Path):
    for rel in PROTECTED_IN_REPO:
        path = root / rel
        if path.is_file():
            yield path
        elif path.is_dir():
            for f in sorted(path.rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                    yield f


def build_manifest(root: Path = REPO_ROOT) -> dict[str, str]:
    """sha256 of every protected file in the repo."""
    manifest = {}
    for f in _protected_files(root):
        rel = f.relative_to(root).as_posix()
        if rel not in NOT_HASHED:
            manifest[rel] = hashlib.sha256(f.read_bytes()).hexdigest()
    return manifest


def load_state(state_file: Path) -> dict:
    try:
        data = json.loads(state_file.read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state_file: Path, state: dict) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), "utf-8")
    os.replace(tmp, state_file)


def lock(root: Path = REPO_ROOT, state_file: Path | None = None) -> dict:
    """Lock now and accept the current protected files as the good state."""
    state = {"unlocked_until": None, "locked_at": time.time(), "manifest": build_manifest(root)}
    save_state(state_file or state_path(root), state)
    return state


def unlock(minutes: int, root: Path = REPO_ROOT, state_file: Path | None = None) -> float:
    state_file = state_file or state_path(root)
    state = load_state(state_file) or lock(root, state_file)
    until = time.time() + minutes * 60
    state["unlocked_until"] = until
    save_state(state_file, state)
    return until


def current_status(root: Path = REPO_ROOT, state_file: Path | None = None,
                   now: float | None = None) -> tuple[str, dict]:
    """Return ("locked" | "unlocked", state).

    Locks by itself when there is no lock yet, or when an unlock window has
    ended. Changes made during the window are accepted at that moment.
    """
    state_file = state_file or state_path(root)
    now = time.time() if now is None else now
    state = load_state(state_file)
    if "manifest" not in state:
        return "locked", lock(root, state_file)
    until = state.get("unlocked_until")
    if until:
        if now < until:
            return "unlocked", state
        return "locked", lock(root, state_file)
    return "locked", state


def changed_files(root: Path, state: dict) -> list[str]:
    """Protected files that differ from the locked state."""
    old = state.get("manifest", {})
    new = build_manifest(root)
    return sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))


def _hhmm(ts: float) -> str:
    return time.strftime("%H:%M", time.localtime(ts))


def main(argv: list[str]) -> int:
    command = argv[0].lower() if argv else "status"
    state_file = state_path()

    if command == "unlock":
        try:
            minutes = int(argv[1]) if len(argv) > 1 else DEFAULT_MINUTES
        except ValueError:
            minutes = -1
        if not 1 <= minutes <= MAX_MINUTES:
            print(f"Minutes must be a number from 1 to {MAX_MINUTES}.", file=sys.stderr)
            return 1
        current_status(REPO_ROOT, state_file)  # make sure a lock exists first
        until = unlock(minutes, REPO_ROOT, state_file)
        print(f"Unlocked for {minutes} min, until {_hhmm(until)}. "
              "Agents can change the protected files until then. It locks again by itself.")
        return 0

    if command == "lock":
        old = load_state(state_file)
        changed = changed_files(REPO_ROOT, old) if "manifest" in old else []
        lock(REPO_ROOT, state_file)
        print("Locked.")
        if changed:
            print("Accepted the current version of: " + ", ".join(changed))
        return 0

    if command == "status":
        status, state = current_status(REPO_ROOT, state_file)
        if status == "unlocked":
            left = max(0, int((state["unlocked_until"] - time.time()) / 60))
            print(f"Unlocked until {_hhmm(state['unlocked_until'])} (about {left} min left).")
        else:
            print("Locked.")
            changed = changed_files(REPO_ROOT, state)
            if changed:
                print("Changed since the lock (agents are paused until you run `lock`): "
                      + ", ".join(changed))
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
