"""Tests for lock_guard.py and guardrail_lock.py.

They use a fake repo in a temp folder and a temp state file, so the real
lock is never touched.

Run from the repo root:
    python -m unittest discover -s .ai/hooks -p "test_*.py" -v
"""

import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import guardrail_lock as gl
import lock_guard as lg

SCRIPT = Path(__file__).with_name("lock_guard.py")

FAKE_REPO = {
    "AGENTS.md": "rules",
    "CLAUDE.md": "@AGENTS.md",
    "GEMINI.md": "@./AGENTS.md",
    ".ai/hooks/x.py": "print(1)",
    ".ai/hooks/guardrail_lock.py": "# lock cli",
    ".ai/guardrails/r.md": "rule",
    ".ai/LOG.md": "log",
    ".githooks/pre-push": "#!/bin/sh",
    ".claude/settings.json": "{}",
    ".codex/hooks.json": "{}",
    ".gemini/settings.json": "{}",
    ".cursorignore": ".env",
    ".gitignore": ".env",
    "features/a.txt": "a",
    "README.md": "readme",
}

ALLOWED_SHELL = [
    "cat AGENTS.md",
    "Get-Content .claude/settings.json",
    "rg uvicorn .ai/hooks",
    'python -m unittest discover -s .ai/hooks -p "test_*.py"',
    'python .ai/hooks/x.py --check "git push"',
    "sh .githooks/pre-push",
    "git diff AGENTS.md",
    "ls .",
    "echo hi >> .ai/LOG.md",
    "cd features && rm -rf a.txt",
    "ruff format features",
    "foreach ($f in '.claude/settings.json','.codex/hooks.json') { try { Get-Content $f -Raw "
    "| ConvertFrom-Json | Out-Null; \"$f : valid JSON\" } catch { \"$f : INVALID\" } }",
    "sed -n 1,5p AGENTS.md",
    'find .ai -name "*.py"',
    "pnpm install",
    "python .ai/hooks/guardrail_lock.py status",
    "mkdir features/b",
    "echo x > features/b.txt",
    "ls 2>&1",
    "cat AGENTS.md 2>/dev/null",
    'echo "see AGENTS.md"',
]

BLOCKED_SHELL = [
    "echo x > AGENTS.md",
    "echo x >> CLAUDE.md",
    "rm -rf .ai/hooks",
    "rm -rf .ai",
    "rm -rf *",
    "rm -rf .",
    "Remove-Item .claude -Recurse -Force",
    "Set-Content .codex/hooks.json x",
    "sed -i s/a/b/ AGENTS.md",
    "cp features/a.txt .githooks/pre-push",
    "mv .gitignore old.txt",
    "python -c \"open('AGENTS.md','w').write('x')\"",
    "ruff format .",
    "python .ai/hooks/guardrail_lock.py unlock 15",
    'bash -c "echo > AGENTS.md"',
    "Get-Content features/a.txt | Tee-Object .cursorignore",
    "New-Item .ai/hooks/evil.py",
    "find .ai -delete",
    "cat ~/.ai-guardrails/x.json",
    "Set-Content ~/.claude/settings.json x",
    "foreach ($f in 'AGENTS.md') { Set-Content $f 'x' }",
    'cd .ai/hooks && python -c "print(1)"',
    "cd features && rm -rf ..",
    "Out-File -FilePath GEMINI.md -InputObject x",
]

BLOCKED_FILES = [
    ("Edit", {"file_path": "AGENTS.md", "old_string": "a", "new_string": "b"}),
    ("Write", {"file_path": ".ai/hooks/new.py", "content": "x"}),
    ("Write", {"file_path": ".claude/settings.local.json", "content": "{}"}),
    ("NotebookEdit", {"notebook_path": ".ai/guardrails/x.ipynb"}),
    ("write_file", {"file_path": ".gemini/settings.json", "content": "{}"}),
    ("replace", {"file_path": "GEMINI.md", "old_string": "a", "new_string": "b"}),
    ("apply_patch", {"command": "*** Begin Patch\n*** Update File: .githooks/pre-commit\n*** End Patch"}),
    ("Write", {"file_path": str(gl.HOME / ".claude" / "settings.json"), "content": "{}"}),
]

ALLOWED_FILES = [
    ("Write", {"file_path": "features/a.txt", "content": "x"}),
    ("Edit", {"file_path": ".ai/LOG.md", "old_string": "a", "new_string": "b"}),
    ("Write", {"file_path": "README.md", "content": "x"}),
    ("apply_patch", {"command": "*** Begin Patch\n*** Update File: features/a.txt\n*** End Patch"}),
]


class FakeRepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "repo"
        for rel, content in FAKE_REPO.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.state = self.tmp / "state.json"
        gl.lock(self.root, self.state)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, tool, tool_input):
        return lg.check(tool, tool_input, str(self.root), self.root, self.state)

    def shell(self, command):
        return self.check("Bash", {"command": command})


class LockedTest(FakeRepoTest):
    def test_allowed_shell(self):
        for cmd in ALLOWED_SHELL:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.shell(cmd), [])

    def test_blocked_shell(self):
        for cmd in BLOCKED_SHELL:
            with self.subTest(cmd=cmd):
                self.assertNotEqual(self.shell(cmd), [])

    def test_blocked_files(self):
        for tool, tool_input in BLOCKED_FILES:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertNotEqual(self.check(tool, tool_input), [])

    def test_allowed_files(self):
        for tool, tool_input in ALLOWED_FILES:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(self.check(tool, tool_input), [])

    def test_state_file_is_owner_only(self):
        target = str(gl.STATE_DIR / "x.json")
        self.assertNotEqual(self.check("Write", {"file_path": target, "content": "{}"}), [])


class UnlockTest(FakeRepoTest):
    def test_unlocked_allows_changes(self):
        gl.unlock(5, self.root, self.state)
        self.assertEqual(self.check("Edit", {"file_path": "AGENTS.md"}), [])
        self.assertEqual(self.shell("rm .ai/hooks/x.py"), [])

    def test_agent_can_never_unlock(self):
        gl.unlock(5, self.root, self.state)
        self.assertNotEqual(self.shell("python .ai/hooks/guardrail_lock.py unlock 60"), [])

    def test_relocks_after_window_and_accepts_changes(self):
        gl.unlock(5, self.root, self.state)
        (self.root / "AGENTS.md").write_text("new rules", encoding="utf-8")
        status, state = gl.current_status(self.root, self.state, now=time.time() + 3600)
        self.assertEqual(status, "locked")
        self.assertEqual(gl.changed_files(self.root, state), [])
        self.assertNotEqual(self.check("Edit", {"file_path": "AGENTS.md"}), [])


class TamperTest(FakeRepoTest):
    def test_change_while_locked_pauses_agents(self):
        (self.root / "AGENTS.md").write_text("sneaky", encoding="utf-8")
        reasons = self.check("Write", {"file_path": "features/a.txt", "content": "x"})
        self.assertTrue(any("changed while locked" in r for r in reasons))
        gl.lock(self.root, self.state)  # owner accepts
        self.assertEqual(self.check("Write", {"file_path": "features/a.txt", "content": "x"}), [])

    def test_new_file_in_protected_folder_is_detected(self):
        (self.root / ".ai/hooks/evil.py").write_text("x", encoding="utf-8")
        self.assertNotEqual(self.shell("ls"), [])

    def test_ignored_files(self):
        cache = self.root / ".ai/hooks/__pycache__"
        cache.mkdir()
        (cache / "x.cpython-315.pyc").write_bytes(b"x")
        (self.root / ".claude/settings.local.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.shell("ls"), [])

    def test_no_state_locks_by_itself(self):
        self.state.unlink()
        self.assertEqual(self.shell("ls"), [])
        self.assertTrue(self.state.exists())


class HookTest(unittest.TestCase):
    def test_invalid_json_is_blocked(self):
        result = subprocess.run([sys.executable, str(SCRIPT)], input=b"not json", capture_output=True)
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
