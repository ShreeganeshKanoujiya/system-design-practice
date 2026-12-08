"""Tests for path_guard.py.

Run from the repo root:
    python -m unittest discover -s .ai/hooks -p "test_*.py" -v
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import path_guard as pg

SCRIPT = Path(__file__).with_name("path_guard.py")
ROOT = str(pg.REPO_ROOT)
HOME = str(pg.HOME)
TEMP = str(pg.TEMP_DIR)
OUTSIDE = str(pg.REPO_ROOT.parent / "other-project")
REPO_NAME = pg.REPO_ROOT.name

ALLOWED_COMMANDS = [
    "ls features",
    "cat README.md",
    "cd features && cd .. && ls",
    'python -m unittest discover -s .ai/hooks -p "test_*.py" -v',
    "git log --oneline HEAD~3..HEAD",
    "git diff main...feature",
    'grep -rn "/api/users" features',
    "curl https://example.com/home/x",
    "cmd /c dir",
    "ls 2>/dev/null",
    "echo hi > /dev/null",
    f'cat "{ROOT}\\README.md"',
    f"cd {ROOT} && ls",
    "cat /tmp/x.txt",
    f"type {TEMP}\\x.txt",
    "Get-Content $env:TEMP\\x.txt",
    "Get-Content ~/.claude/settings.json",
    f"ls ../{REPO_NAME}/features",
    "echo $null",
    "$x = 1; echo $x",
    "uvicorn app.main:app --reload",
]

BLOCKED_COMMANDS = [
    "cat ../secret.txt",
    "cd ..",
    "cd .. && ls",
    "ls ..\\..",
    f"Get-Content {OUTSIDE}\\a.txt",
    'cat "C:\\Program Files\\x\\y"',
    "type D:\\data\\x",
    "cat /c/Users/someone/x",
    "cat /etc/passwd",
    "cat ~/.ssh/id_rsa",
    "ls ~",
    "Get-Content $env:USERPROFILE\\Desktop\\x",
    "type %USERPROFILE%\\x",
    "cat $HOME/.bashrc",
    "ls \\\\server\\share",
    "cd",
    "cd features && cd ../..",
    "git -C .. status",
    "Set-Location -Path ..",
    "cd /d D:\\x",
    "cp README.md ../README.md",
    "python script.py --out=../x.txt",
]

ALLOWED_TOOL_CALLS = [
    ("Read", {"file_path": ROOT + "\\README.md"}),
    ("Read", {"file_path": "README.md"}),
    ("Glob", {"pattern": "**/*.py"}),
    ("Write", {"file_path": TEMP + "\\scratch.txt", "content": "x"}),
    ("Write", {"file_path": HOME + "\\.claude\\plans\\p.md", "content": "x"}),
    ("Grep", {"pattern": "C:\\\\Users", "path": "features"}),
    ("read_file", {"file_path": "features/x/README.md"}),
    ("run_shell_command", {"command": "ls", "dir_path": "features"}),
    ("apply_patch", {"command": "*** Begin Patch\n*** Add File: features/x/a.py\n+x\n*** End Patch"}),
]

BLOCKED_TOOL_CALLS = [
    ("Read", {"file_path": OUTSIDE + "\\x.txt"}),
    ("Read", {"file_path": "../x.txt"}),
    ("Edit", {"file_path": HOME + "\\Desktop\\x.txt", "old_string": "a", "new_string": "b"}),
    ("Glob", {"pattern": "C:/Users/**"}),
    ("Grep", {"pattern": "x", "path": ".."}),
    ("list_directory", {"dir_path": HOME}),
    ("read_many_files", {"paths": ["README.md", "../other/x"]}),
    ("run_shell_command", {"command": "ls", "dir_path": OUTSIDE}),
    ("Bash", {"command": "cat ../x"}),
    ("apply_patch", {"command": "*** Begin Patch\n*** Add File: ../evil.py\n+x\n*** End Patch"}),
    ("exec_command", {"cmd": "cat /etc/passwd"}),
]


class CommandTest(unittest.TestCase):
    def test_allowed(self):
        for cmd in ALLOWED_COMMANDS:
            with self.subTest(cmd=cmd):
                self.assertEqual(pg.check_command(cmd, ROOT), [])

    def test_blocked(self):
        for cmd in BLOCKED_COMMANDS:
            with self.subTest(cmd=cmd):
                self.assertNotEqual(pg.check_command(cmd, ROOT), [])


class ToolCallTest(unittest.TestCase):
    def test_allowed(self):
        for tool, tool_input in ALLOWED_TOOL_CALLS:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(pg.check_tool(tool, tool_input, ROOT), [])

    def test_blocked(self):
        for tool, tool_input in BLOCKED_TOOL_CALLS:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertNotEqual(pg.check_tool(tool, tool_input, ROOT), [])


class HookInputTest(unittest.TestCase):
    def run_hook(self, stdin: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=stdin.encode("utf-8"),
            capture_output=True,
        )

    def test_hook_allows_and_blocks(self):
        ok = self.run_hook(json.dumps({"cwd": ROOT, "tool_name": "Read", "tool_input": {"file_path": "README.md"}}))
        self.assertEqual(ok.returncode, 0)
        bad = self.run_hook(json.dumps({"cwd": ROOT, "tool_name": "Read", "tool_input": {"file_path": OUTSIDE}}))
        self.assertEqual(bad.returncode, 2)
        self.assertIn(b"stay-in-repo", bad.stderr)

    def test_cwd_from_hook_input(self):
        sub = str(pg.REPO_ROOT / "features")
        ok = self.run_hook(json.dumps({"cwd": sub, "tool_name": "Bash", "tool_input": {"command": "cd .."}}))
        self.assertEqual(ok.returncode, 0)
        bad = self.run_hook(json.dumps({"cwd": ROOT, "tool_name": "Bash", "tool_input": {"command": "cd .."}}))
        self.assertEqual(bad.returncode, 2)

    def test_invalid_json_is_blocked(self):
        self.assertEqual(self.run_hook("not json").returncode, 2)


if __name__ == "__main__":
    unittest.main()
