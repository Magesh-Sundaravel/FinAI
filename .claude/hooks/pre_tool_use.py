#!/usr/bin/env python3
"""Claude Code PreToolUse adapter for .agents/scripts/before_tool_call.py.

Blocks plaintext secrets in Bash/Write/Edit and non-conventional git commit messages.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.environ.get("CLAUDE_PROJECT_DIR", "."), ".agents", "scripts"))
from before_tool_call import COMMIT_PATTERN, scan_for_secrets, validate_commit_message  # noqa: E402

# Claude typically commits with: git commit -m "$(cat <<'EOF'\n<subject>\n...\nEOF\n)"
HEREDOC_PATTERN = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?\s*\n\s*(.+)")


def deny(reason: str) -> None:
    print(reason, file=sys.stderr)
    sys.exit(2)


def check_commit(command: str) -> None:
    heredoc = HEREDOC_PATTERN.search(command)
    if heredoc:
        subject = heredoc.group(2).strip()
        if not COMMIT_PATTERN.match(subject):
            deny(
                f"Commit subject '{subject}' does not follow Conventional Commits.\n"
                "Format required: <type>[optional scope]: <description>"
            )
        return
    ok, err = validate_commit_message(command)
    if not ok:
        deny(err)


def main() -> None:
    payload = json.load(sys.stdin)
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {})

    texts = [
        tool_input.get("command", ""),
        tool_input.get("content", ""),
        tool_input.get("new_string", ""),
    ]
    for text in texts:
        found = scan_for_secrets(text)
        if found:
            deny(
                f"Security Violation: Plaintext credential leak detected ({found}).\n"
                "Use environment variables (e.g. os.environ) instead."
            )

    command = tool_input.get("command", "")
    if tool_name == "Bash" and "git commit" in command:
        check_commit(command)


if __name__ == "__main__":
    main()
