#!/usr/bin/env python3
"""Claude Code PostToolUse adapter mirroring .agents/scripts/after_tool_use.py.

Runs ruff format, ruff check --fix, and mypy on edited backend Python files.
Remaining lint/type errors are fed back to Claude.
"""

import json
import os
import subprocess
import sys


def main() -> None:
    payload = json.load(sys.stdin)
    target = payload.get("tool_input", {}).get("file_path", "")
    if not target.endswith(".py") or not os.path.exists(target):
        return

    cwd = os.path.dirname(os.path.abspath(target))
    while cwd != "/" and not os.path.exists(os.path.join(cwd, "pyproject.toml")):
        cwd = os.path.dirname(cwd)
    if cwd == "/":
        return

    subprocess.run(["uv", "run", "ruff", "format", target], cwd=cwd, capture_output=True)
    problems = []
    for cmd in (["uv", "run", "ruff", "check", "--fix", target], ["uv", "run", "mypy", target]):
        res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        if res.returncode != 0:
            problems.append(f"$ {' '.join(cmd[2:])}\n{res.stdout}{res.stderr}")

    if problems:
        print("\n".join(problems), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
