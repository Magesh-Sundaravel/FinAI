#!/usr/bin/env python3
"""Claude Code PreToolUse hook.

Blocks plaintext secrets in Bash/Write/Edit and non-conventional git commit messages.
"""

import json
import re
import sys

GEMINI_KEY_PATTERN = re.compile(r"AIzaSy[A-Za-z0-9_\-]{33}")
GITHUB_TOKEN_PATTERN = re.compile(r"gh[oprs]_[A-Za-z0-9]{36}")

COMMIT_PATTERN = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|chore|build|ci|revert)(\([a-z0-9\-]+\))?:\s[a-z0-9].+$",
    re.IGNORECASE,
)

# Claude typically commits with: git commit -m "$(cat <<'EOF'\n<subject>\n...\nEOF\n)"
HEREDOC_PATTERN = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?\s*\n\s*(.+)")


def scan_for_secrets(text: str) -> str | None:
    if GEMINI_KEY_PATTERN.search(text):
        return "Gemini API key"
    if GITHUB_TOKEN_PATTERN.search(text):
        return "GitHub token"
    return None


def validate_commit_message(command: str) -> tuple[bool, str]:
    match = re.search(r"git\s+commit\s+.*-(?:m|-message)(?:\s+|=)([\"'])(.*?)\1", command)
    if match:
        message = match.group(2)
    else:
        match = re.search(r"git\s+commit\s+.*-(?:m|-message)\s+(\S+)", command)
        if not match:
            return True, ""  # no inline message to check
        message = match.group(1).strip("\"'")
    if COMMIT_PATTERN.match(message):
        return True, ""
    return False, (
        f"Commit message '{message}' does not follow Conventional Commits.\n"
        "Format required: <type>[optional scope]: <description>"
    )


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
