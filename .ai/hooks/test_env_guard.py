"""Tests for env_guard.py.

Run from the repo root:
    python -m unittest discover -s .ai/hooks -p "test_*.py" -v
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import env_guard

SCRIPT = Path(__file__).with_name("env_guard.py")

ALLOWED_COMMANDS = [
    "cat .env.example",
    "Get-Content .env.example",
    "ls -la",
    "python -m venv .venv",
    ".venv\\Scripts\\Activate.ps1",
    'node -e "console.log(process.env.PORT)"',
    "python -c \"import os; print(os.environ.get('X'))\"",
    "echo $env:PATH",
    "cat .envrc",
    "uvicorn app.main:app --reload",
    "grep -n load_dotenv app/main.py",
    "cat README.md",
]

BLOCKED_COMMANDS = [
    "cat .env",
    "type .env",
    "Get-Content .env",
    "gc features/x/backend/.env",
    "cat .env.local",
    "cat .env.production",
    "cp .env.example .env",
    "echo X=1 >> .env",
    "git show HEAD:.env",
    "python -c \"open('.env').read()\"",
    "ls .env*",
    'Get-Content "C:\\repo\\.ENV"',
    "cat .env.example.bak",
]

ALLOWED_TOOL_CALLS = [
    ("Read", {"file_path": "C:\\repo\\.env.example"}),
    ("Write", {"file_path": ".env.example", "content": "API_KEY=changeme"}),
    ("Edit", {"file_path": "README.md", "old_string": "a", "new_string": "copy .env.example to .env"}),
    ("Grep", {"pattern": "\\.env", "path": "features"}),
    ("Glob", {"pattern": "**/*.py"}),
    ("read_file", {"file_path": "features/x/.env.example"}),
    ("apply_patch", {"command": "*** Begin Patch\n*** Update File: README.md\n+see .env\n*** End Patch"}),
]

BLOCKED_TOOL_CALLS = [
    ("Read", {"file_path": "C:\\repo\\.env"}),
    ("Edit", {"file_path": "features/x/.env.local", "old_string": "a", "new_string": "b"}),
    ("Write", {"file_path": ".env", "content": "X=1"}),
    ("NotebookEdit", {"notebook_path": ".env"}),
    ("Grep", {"pattern": "KEY", "path": ".env"}),
    ("Grep", {"pattern": "KEY", "glob": ".env*"}),
    ("Glob", {"pattern": "**/.env*"}),
    ("read_file", {"file_path": ".env"}),
    ("read_many_files", {"paths": ["README.md", ".env.production"]}),
    ("write_file", {"file_path": "/repo/.env", "content": "X=1"}),
    ("apply_patch", {"command": "*** Begin Patch\n*** Add File: .env\n+X=1\n*** End Patch"}),
    ("Bash", {"command": "cat .env"}),
    ("run_shell_command", {"command": "cat .env"}),
    ("run_shell_command", {"cmd": "cat .env"}),
]


class FindEnvFilesTest(unittest.TestCase):
    def test_allowed_commands(self):
        for cmd in ALLOWED_COMMANDS:
            with self.subTest(cmd=cmd):
                self.assertEqual(env_guard.find_env_files(cmd), [])

    def test_blocked_commands(self):
        for cmd in BLOCKED_COMMANDS:
            with self.subTest(cmd=cmd):
                self.assertNotEqual(env_guard.find_env_files(cmd), [])


class ToolCallTest(unittest.TestCase):
    def test_allowed_tool_calls(self):
        for tool, tool_input in ALLOWED_TOOL_CALLS:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(env_guard.violations(tool, tool_input), [])

    def test_blocked_tool_calls(self):
        for tool, tool_input in BLOCKED_TOOL_CALLS:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertNotEqual(env_guard.violations(tool, tool_input), [])


class HookInputTest(unittest.TestCase):
    def run_hook(self, stdin: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=stdin.encode("utf-8"),
            capture_output=True,
        )

    def test_hook_allows_and_blocks(self):
        ok = self.run_hook(json.dumps({"tool_name": "Read", "tool_input": {"file_path": ".env.example"}}))
        self.assertEqual(ok.returncode, 0)
        bad = self.run_hook(json.dumps({"tool_name": "Read", "tool_input": {"file_path": ".env"}}))
        self.assertEqual(bad.returncode, 2)
        self.assertIn(b"env-files", bad.stderr)

    def test_invalid_json_is_blocked(self):
        self.assertEqual(self.run_hook("not json").returncode, 2)

    def test_check_flag(self):
        ok = subprocess.run([sys.executable, str(SCRIPT), "--check", "cat .env.example"], capture_output=True)
        self.assertEqual(ok.returncode, 0)
        bad = subprocess.run([sys.executable, str(SCRIPT), "--check", "cat .env"], capture_output=True)
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
