"""Tests for server_guard.py.

Run from the repo root:
    python -m unittest discover -s .ai/hooks -p "test_*.py" -v
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import server_guard as sg

SCRIPT = Path(__file__).with_name("server_guard.py")

NEEDS_APPROVAL = [
    # Python servers
    "uvicorn app.main:app --reload",
    "cd backend && uvicorn app.main:app",
    "python -m uvicorn app.main:app",
    ".venv\\Scripts\\uvicorn.exe app.main:app",
    ".venv/Scripts/python -m uvicorn app.main:app",
    "fastapi dev app/main.py",
    "flask run",
    "python manage.py runserver",
    "python manage.py migrate",
    "python -m http.server 8000",
    "gunicorn app:app",
    "uv run uvicorn app.main:app",
    "poetry run python -m flask run",
    # Node servers
    "pnpm dev",
    "pnpm run dev",
    "pnpm -C frontend dev",
    "pnpm --filter web start",
    "npm start",
    "npm run dev",
    "yarn dev",
    "npx next dev",
    "npx --yes next start",
    "next dev",
    "vite",
    "vite --port 3000",
    "pnpm exec vite",
    "nodemon server.js",
    # Containers and infra
    "docker compose up -d",
    "docker-compose up",
    "docker run -d redis",
    "docker exec -it pg psql",
    "docker compose down",
    "docker compose config --services",
    "kubectl apply -f k8s.yaml",
    "Start-Service postgresql-x64-16",
    "net start postgresql",
    # Databases and migrations
    "redis-server",
    "redis-cli ping",
    "psql -U postgres",
    "mongosh",
    "sqlite3 app.db",
    "alembic upgrade head",
    "npx prisma migrate dev",
    "pnpm dlx drizzle-kit push",
    # Wrappers
    "Start-Process uvicorn -ArgumentList app.main:app",
    "Start-Process -FilePath pnpm -ArgumentList dev",
    'bash -c "pnpm dev"',
    'powershell -NoProfile -Command "uvicorn app.main:app"',
    "cmd /c npm start",
    "FOO=1 uvicorn app.main:app",
    "nohup uvicorn app.main:app &",
    "& uvicorn app.main:app",
    "ls; docker compose up",
]

ALLOWED = [
    "pytest",
    "python -m pytest -q",
    "pnpm test",
    "pnpm install",
    "pnpm add redis",
    "pnpm build",
    "npm run build",
    "npm run test",
    "vite build",
    "pnpm create vite frontend --template react-ts",
    "python -m pip install fastapi uvicorn",
    "pip install uvicorn",
    "npx prisma generate",
    "docker ps",
    "docker images",
    "docker --version",
    "docker compose ps",
    "docker compose logs -f api",
    "docker container ls",
    "uvicorn --help",
    "docker compose up --help",
    "ls",
    "git status",
    'echo "run uvicorn later"',
    "cat docker-compose.yml",
    "grep -rn uvicorn .",
    "python script.py",
    "ruff check .",
    "sc README.md hello",
]


class FindMatchesTest(unittest.TestCase):
    def test_needs_approval(self):
        for cmd in NEEDS_APPROVAL:
            with self.subTest(cmd=cmd):
                self.assertNotEqual(sg.find_matches(cmd), [])

    def test_allowed(self):
        for cmd in ALLOWED:
            with self.subTest(cmd=cmd):
                self.assertEqual(sg.find_matches(cmd), [])


class HookTest(unittest.TestCase):
    def run_hook(self, stdin: str, mode: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--mode", mode],
            input=stdin.encode("utf-8"),
            capture_output=True,
        )

    def test_ask_mode_prints_ask_decision(self):
        result = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "pnpm dev"}}), "ask")
        self.assertEqual(result.returncode, 0)
        out = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertEqual(out["permissionDecision"], "ask")
        self.assertIn("pnpm dev", out["permissionDecisionReason"])

    def test_deny_mode_blocks(self):
        result = self.run_hook(json.dumps({"tool_input": {"command": "uvicorn app:app"}}), "deny")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"ask-before-server-db", result.stderr)

    def test_allowed_command_is_silent(self):
        for mode in ("ask", "deny"):
            result = self.run_hook(json.dumps({"tool_input": {"command": "pnpm test"}}), mode)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), b"")

    def test_invalid_json(self):
        ask = self.run_hook("not json", "ask")
        self.assertEqual(json.loads(ask.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")
        self.assertEqual(self.run_hook("not json", "deny").returncode, 2)


if __name__ == "__main__":
    unittest.main()
