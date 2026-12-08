#!/usr/bin/env python3
"""Guardrail "ask-before-server-db".

AI agents need the owner's approval before they start, stop or connect to a
server, database or container (uvicorn, pnpm dev, docker compose up, psql,
alembic upgrade ...). This holds in every mode, including auto mode.

Modes:
    --mode ask   Claude Code. Prints a PreToolUse "ask" decision, so Claude
                 shows a permission prompt (auto mode included).
    --mode deny  Gemini CLI (its hooks can't ask). Blocks with exit 2; the
                 agent must ask the owner in chat. This is the default.

Manual test:  python .ai/hooks/server_guard.py --check "uvicorn app.main:app"
Rule:         .ai/guardrails/ask-before-server-db.md
"""

from __future__ import annotations

import json
import re
import sys

# ---------------------------------------------------------------------------
# Policy. Change the rule here.
# ---------------------------------------------------------------------------

# Any run of these tools needs approval.
ALWAYS_ASK = {
    # Python servers
    "uvicorn", "gunicorn", "hypercorn", "daphne", "waitress-serve", "streamlit",
    # Node servers
    "nodemon", "serve", "http-server", "live-server", "ts-node-dev",
    # Clusters
    "kubectl", "minikube", "kind", "helm",
    # Databases and brokers
    "postgres", "pg_ctl", "psql", "pg_dump", "pg_restore", "createdb", "dropdb",
    "mysql", "mysqld", "mysqladmin", "mariadb", "mongod", "mongosh", "mongo",
    "redis-server", "redis-cli", "memcached", "sqlite3", "cqlsh", "cassandra",
    "kafka-server-start", "kafka-topics", "kafka-console-producer",
    "kafka-console-consumer", "zookeeper-server-start", "rabbitmq-server",
    "rabbitmqctl", "nats-server", "etcd", "minio", "elasticsearch",
    # Migrations
    "alembic", "knex", "sequelize", "typeorm",
    # Windows services
    "start-service", "stop-service", "restart-service",
}

# Only these subcommands need approval.
ASK_SUBCOMMANDS = {
    "fastapi": {"dev", "run"},
    "flask": {"run"},
    "next": {"dev", "start"},
    "tsx": {"watch"},
    "prisma": {"migrate", "db", "studio"},
    "drizzle-kit": {"push", "migrate", "studio", "pull", "up"},
    "net": {"start", "stop"},
    "sc": {"start", "stop"},
}
# Every subcommand needs approval except these ("" means no subcommand).
ASK_UNLESS = {
    "vite": {"build", "optimize"},  # bare `vite` starts the dev server
}

# package.json scripts that usually start a server.
RUN_SCRIPTS = {"dev", "start", "preview", "serve", "server"}
PACKAGE_MANAGERS = {"pnpm", "npm", "yarn", "bun"}
# `npx next dev`: the real tool comes next.
PACKAGE_RUNNERS = {"npx", "pnpx", "bunx"}
# `uv run uvicorn`, `pnpm exec vite`: the real tool comes after the pair.
RUN_WRAPPERS = {("pnpm", "exec"), ("pnpm", "dlx"), ("yarn", "dlx"), ("npm", "exec"),
                ("bun", "x"), ("uv", "run"), ("poetry", "run"), ("pipenv", "run"),
                ("hatch", "run"), ("pdm", "run")}

PYTHON = {"python", "python3", "py", "pythonw"}
SERVER_MODULES = {"uvicorn", "gunicorn", "hypercorn", "daphne", "waitress", "flask",
                  "fastapi", "django", "http.server", "streamlit", "alembic"}
MANAGE_PY_ASK = {"runserver", "migrate", "dbshell", "flush", "loaddata", "sqlflush"}

DOCKER = {"docker", "podman"}
COMPOSE = {"docker-compose", "podman-compose"}
# Docker commands that only show information. These run without asking.
DOCKER_READ_ONLY = {"ps", "images", "version", "info", "logs"}
COMPOSE_READ_ONLY = {"ps", "logs", "ls", "version", "images"}

# These arguments only print text, so the command never needs approval.
SAFE_ARGS = {"--help", "--version"}

RULE_FILE = ".ai/guardrails/ask-before-server-db.md"

# ---------------------------------------------------------------------------
# Parsing shell commands
# ---------------------------------------------------------------------------

# Flags whose next word is a value, not a subcommand.
VALUE_FLAGS = {"-C", "--dir", "--filter", "-F", "--prefix", "--cwd", "-w", "--workspace",
               "-H", "--host", "--context", "-c", "-f", "--file", "-p", "--project-name",
               "--project-directory", "--env-file", "--profile", "--config", "--port",
               "--mode"}
# Words in front of the real command.
WRAPPERS = {"sudo", "env", "nohup", "time", "exec", "command", "watch", "xargs", "wsl",
            "start-process", "saps", "start", "call"}
SHELLS = {"bash", "sh", "zsh", "dash", "pwsh", "powershell", "cmd"}
SHELL_RUN_FLAGS = {"-c", "-lc", "-ic", "-command", "/c", "/k"}

_SPLIT = re.compile(r"&&|\|\||[;|&\n\r`(){}]|\$\(")
_TOKEN = re.compile(r"\"[^\"]*\"|'[^']*'|\S+")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def tool_name(token: str) -> str:
    """`.venv\\Scripts\\uvicorn.exe` -> `uvicorn`."""
    name = re.split(r"[\\/]", token)[-1].lower()
    for ext in (".exe", ".cmd", ".bat", ".ps1"):
        if name.endswith(ext):
            return name[: -len(ext)]
    return name


def first_non_flag(args: list[str]) -> tuple[str | None, list[str]]:
    i = 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("-"):
            i += 2 if (arg in VALUE_FLAGS and "=" not in arg) else 1
            continue
        return arg, args[i + 1:]
    return None, []


def skip_flags(args: list[str]) -> list[str]:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if (args[i] in VALUE_FLAGS and "=" not in args[i]) else 1
    return args[i:]


def check_python(args: list[str]) -> str | None:
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "-m" and i + 1 < len(args):
            module = args[i + 1].lower()
            return f"python -m {module}" if module in SERVER_MODULES else None
        if arg.startswith("-m") and len(arg) > 2:
            module = arg[2:].lower()
            return f"python -m {module}" if module in SERVER_MODULES else None
        if arg.startswith("-"):
            i += 1
            continue
        if tool_name(arg) == "manage.py" and i + 1 < len(args):
            sub = args[i + 1].lower()
            return f"manage.py {sub}" if sub in MANAGE_PY_ASK else None
        return None
    return None


def check_compose(label: str, args: list[str]) -> str | None:
    sub, _ = first_non_flag(args)
    if not sub or sub.lower() in COMPOSE_READ_ONLY:
        return None
    return f"{label} {sub.lower()}"


def decide(tool: str, args: list[str], depth: int) -> str | None:
    """Return what needs approval in `tool args`, or None."""
    if any(a.lower() in SAFE_ARGS for a in args):
        return None
    if tool in PACKAGE_RUNNERS:
        return check_tokens(skip_flags(args), depth)

    sub, rest = first_non_flag(args)
    subl = (sub or "").lower()

    if (tool, subl) in RUN_WRAPPERS:
        return check_tokens(skip_flags(rest), depth)
    if tool in PYTHON:
        return check_python(args)
    if tool == "manage.py":
        return f"manage.py {subl}" if subl in MANAGE_PY_ASK else None
    if tool in DOCKER:
        if not sub or subl in DOCKER_READ_ONLY:
            return None
        if subl == "compose":
            return check_compose(f"{tool} compose", rest)
        if subl in {"container", "image"}:
            sub2, _ = first_non_flag(rest)
            if sub2 and sub2.lower() in {"ls", "list", "inspect"}:
                return None
        return f"{tool} {subl}"
    if tool in COMPOSE:
        return check_compose(tool, args)
    if tool in ALWAYS_ASK:
        return tool
    if tool in PACKAGE_MANAGERS:
        if subl in {"run", "run-script"}:
            script, _ = first_non_flag(rest)
            if script and script.lower() in RUN_SCRIPTS:
                return f"{tool} run {script.lower()}"
            return None
        return f"{tool} {subl}" if subl in RUN_SCRIPTS else None
    if tool in ASK_SUBCOMMANDS:
        return f"{tool} {subl}" if subl in ASK_SUBCOMMANDS[tool] else None
    if tool in ASK_UNLESS:
        return None if subl in ASK_UNLESS[tool] else f"{tool} {subl}".strip()
    return None


def check_tokens(tokens: list[str], depth: int) -> str | None:
    # Drop wrappers like `sudo`, `FOO=1`, `Start-Process -FilePath`.
    while tokens:
        if _ASSIGN.match(tokens[0]):
            tokens = tokens[1:]
            continue
        if tokens[0].lower() in WRAPPERS:
            tokens = skip_flags(tokens[1:]) if tokens[1:2] and tokens[1].startswith("-") else tokens[1:]
            continue
        break
    if not tokens:
        return None

    tool, args = tool_name(tokens[0]), tokens[1:]
    if tool in SHELLS:  # bash -c "...", pwsh -Command "...", cmd /c ...
        for i, arg in enumerate(args):
            if arg.lower() in SHELL_RUN_FLAGS:
                found = find_matches(" ".join(args[i + 1:]), depth + 1)
                return found[0] if found else None
        return None
    return decide(tool, args, depth)


def find_matches(command: str, depth: int = 0) -> list[str]:
    """Return what needs approval in a shell command line (empty = fine)."""
    if depth > 3:
        return []
    found = []
    for segment in _SPLIT.split(command):
        tokens = [t.strip("\"'") for t in _TOKEN.findall(segment)]
        reason = check_tokens([t for t in tokens if t], depth)
        if reason:
            found.append(reason)
    return found


# ---------------------------------------------------------------------------
# Hook input and output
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


def respond(mode: str, reason: str) -> int:
    if mode == "ask":
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": (
                    f"Guardrail ask-before-server-db: {reason}. "
                    "This starts or touches a server, database or container. "
                    "Approve only if you want it to run."
                ),
            }
        }))
        return 0
    print(
        f"Blocked by guardrail ask-before-server-db: {reason}. "
        "Starting or touching a server, database or container needs the owner's OK. "
        "Ask the owner in chat; they will run it or tell you how to proceed. "
        f"Rule: {RULE_FILE}",
        file=sys.stderr,
    )
    return 2


def main(argv: list[str]) -> int:
    if argv[:1] == ["--check"]:
        found = find_matches(" ".join(argv[1:]))
        print(f"needs approval: {', '.join(found)}" if found else "allowed")
        return 2 if found else 0

    mode = "deny"
    if "--mode" in argv and argv.index("--mode") + 1 < len(argv):
        mode = argv[argv.index("--mode") + 1]

    raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
    try:
        commands = commands_from_hook_input(raw)
    except ValueError:
        return respond(mode, "could not read the hook input, so the command was not checked")

    found = list(dict.fromkeys(r for c in commands for r in find_matches(c)))
    if found:
        return respond(mode, ", ".join(found))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
