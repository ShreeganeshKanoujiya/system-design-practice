"""Tests for git_guard.py.

Run from the repo root:
    python -m unittest discover -s .ai/hooks -p "test_*.py" -v
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import git_guard

SCRIPT = Path(__file__).with_name("git_guard.py")

ALLOWED = [
    "git status",
    "git log --oneline -15",
    "git -C features/x diff",
    "git --no-pager show HEAD",
    "git diff --stat",
    "git status && git log",
    "git log | head -5",
    "git --version",
    '"C:\\Program Files\\Git\\bin\\git.exe" status',
    "cat .gitignore",
    "ls .git",
    "grep git README.md",
    "cd features/rate-limiter && pnpm test",
    "python -m pytest",
    "echo hello",
]

BLOCKED = [
    "git push",
    "git push origin main",
    "git add .",
    'git commit -m "msg"',
    "git clone https://github.com/x/y.git",
    "git pull",
    "git fetch",
    "git reset --hard HEAD~1",
    "git checkout -b x",
    "git switch main",
    "git restore README.md",
    "git stash",
    "git branch -D x",
    "git tag v1",
    "git config user.email x@y.z",
    "git remote add origin u",
    "git rebase main",
    "git merge x",
    "git rev-parse HEAD",
    "git status && git push",
    "git log; git push",
    "cd a; git reset --hard",
    "echo ok | git apply",
    "git -c core.pager=cat log",
    "git --config-env=core.pager=X log",
    "git log --output=out.txt",
    "git diff --output out.txt",
    "git --unknown-opt status",
    "& git.exe push",
    "& 'C:\\Program Files\\Git\\bin\\git.exe' push",
    '"C:\\Program Files\\Git\\bin\\git.exe" push',
    "/usr/bin/git push",
    'bash -c "git push"',
    "bash -lc git push",
    "cmd /c git push",
    'powershell -Command "git push"',
    "FOO=1 git push",
    "sudo git push",
    "echo $(git rev-parse HEAD)",
    "GIT.EXE PUSH",
    "git-lfs push",
    "gh repo clone x/y",
    "gh pr create",
    "gh --version",
]


class FindViolationsTest(unittest.TestCase):
    def test_allowed(self):
        for cmd in ALLOWED:
            with self.subTest(cmd=cmd):
                self.assertEqual(git_guard.find_violations(cmd), [])

    def test_blocked(self):
        for cmd in BLOCKED:
            with self.subTest(cmd=cmd):
                self.assertNotEqual(git_guard.find_violations(cmd), [])


class HookInputTest(unittest.TestCase):
    def run_hook(self, stdin: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=stdin.encode("utf-8"),
            capture_output=True,
        )

    def test_claude_and_codex_shape(self):
        ok = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status"}}))
        self.assertEqual(ok.returncode, 0)
        bad = self.run_hook(json.dumps({"tool_name": "PowerShell", "tool_input": {"command": "git push"}}))
        self.assertEqual(bad.returncode, 2)
        self.assertIn(b"git-read-only", bad.stderr)

    def test_command_as_argv_list(self):
        bad = self.run_hook(json.dumps({"tool_input": {"command": ["bash", "-lc", "git push"]}}))
        self.assertEqual(bad.returncode, 2)
        bad = self.run_hook(json.dumps({"tool_input": {"command": ["git", "push"]}}))
        self.assertEqual(bad.returncode, 2)

    def test_unknown_shape_checks_all_strings(self):
        bad = self.run_hook(json.dumps({"tool_input": {"cmd": "git push"}}))
        self.assertEqual(bad.returncode, 2)

    def test_invalid_json_is_blocked(self):
        bad = self.run_hook("not json")
        self.assertEqual(bad.returncode, 2)

    def test_check_flag(self):
        ok = subprocess.run([sys.executable, str(SCRIPT), "--check", "git log"], capture_output=True)
        self.assertEqual(ok.returncode, 0)
        bad = subprocess.run([sys.executable, str(SCRIPT), "--check", "git push"], capture_output=True)
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
