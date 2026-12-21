#!/usr/bin/env python3
"""PostToolUse hook: ruff-fix the edited Python file and report what is left.

Exit 2 + stderr is fed back to the agent. Exit 1 is shown to the user only.
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    payload = json.load(sys.stdin)
    file_path = (payload.get("tool_input") or {}).get("file_path") or ""
    if not file_path.endswith(".py"):
        return 0

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).parents[2]
    root = Path(project_dir).resolve()
    path = Path(file_path)
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    if not path.is_file() or not path.is_relative_to(root):
        return 0

    # F401 is reported but never auto-removed: an import added in one edit is often
    # used only in the next one.
    command = [
        "uv", "run", "ruff", "check", "--fix", "--extend-unfixable", "F401",
        "--force-exclude", str(path),
    ]  # fmt: skip
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, no shell
            command, cwd=root, capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        print("ruff hook skipped: `uv` is not on PATH.", file=sys.stderr)
        return 1
    if result.returncode == 0:
        return 0

    print(
        f"ruff found problems in {path.relative_to(root)} that it could not fix.\n"
        "Fix the root cause; do not add `# noqa` or relax the config to silence it.\n"
        "(An unused import is fine for now if your next edit uses it.)\n\n"
        f"{result.stdout}{result.stderr}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
