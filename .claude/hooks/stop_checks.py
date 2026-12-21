#!/usr/bin/env python3
"""Stop hook: fast checks before the agent finishes.

On failure, blocks once (exit 2 + stderr). If the agent is already continuing because
of this hook (`stop_hook_active`), it never blocks again; it warns the user instead.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

CHECKS = [
    ["uv", "run", "ruff", "check", "."],
    ["uv", "run", "pytest", "-x", "-q"],
]
MAX_OUTPUT_CHARS = 6000


def main() -> int:
    payload = json.load(sys.stdin)
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).parents[2]
    root = Path(project_dir).resolve()

    failures = []
    for command in CHECKS:
        try:
            result = subprocess.run(  # noqa: S603 - fixed argv, no shell
                command, cwd=root, capture_output=True, text=True, check=False
            )
        except FileNotFoundError:
            print("stop hook skipped: `uv` is not on PATH.", file=sys.stderr)
            return 1
        if result.returncode != 0:
            output = (result.stdout + result.stderr)[-MAX_OUTPUT_CHARS:]
            header = f"$ {' '.join(command)}  (exit {result.returncode})"
            failures.append(f"{header}\n{output}")

    if not failures:
        return 0

    if payload.get("stop_hook_active"):
        message = "Stop hook: checks still fail. Run pytest and ruff before merging."
        print(json.dumps({"systemMessage": message}))
        return 0

    print(
        "Checks failed, so the task is not done. Fix the root cause: do not skip\n"
        "or delete tests, add `# noqa`, or relax the config. If you cannot fix it,\n"
        "say so plainly.\n\n"
        + "\n".join(failures),
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
