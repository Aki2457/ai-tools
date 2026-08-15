"""Policy-gated, read-only local terminal sample.

Example:
    python3 local_terminal.py --workspace /tmp --command "pwd"

This is a local demonstration component, not a remote shell. It only accepts a small
read-only command subset and never uses `shell=True`.
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
from dataclasses import asdict
from pathlib import Path

from policy_gateway import Decision, PolicyGateway


MAX_OUTPUT_CHARACTERS = 12_000
COMMAND_TIMEOUT_SECONDS = 15


def run_readonly_command(workspace: str, command: str) -> dict[str, object]:
    """Authorize and run a bounded read-only command inside exactly one workspace root."""
    workspace_path = Path(workspace).expanduser().resolve()
    if not workspace_path.is_dir():
        return {"ok": False, "error": f"Workspace is not a directory: {workspace_path}"}

    gateway = PolicyGateway([workspace_path])
    try:
        argv = shlex.split(command, posix=True)
    except ValueError as exc:
        return {"ok": False, "error": f"Command parsing failed: {exc}"}

    approved, command_reason = gateway.is_safe_readonly_command(argv)
    capability = "terminal.run_readonly" if approved else "terminal.run_write"
    decision = gateway.evaluate(capability, {"workspace": str(workspace_path), "argv": argv})
    if not approved:
        return {"ok": False, "policy": asdict(decision), "error": command_reason}
    if decision.decision is not Decision.ALLOW:
        return {"ok": False, "policy": asdict(decision), "error": decision.reason}

    try:
        completed = subprocess.run(
            argv,
            cwd=workspace_path,
            shell=False,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"},
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "policy": asdict(decision), "error": f"Command timed out after {COMMAND_TIMEOUT_SECONDS} seconds."}
    except OSError as exc:
        return {"ok": False, "policy": asdict(decision), "error": f"Command could not start: {exc.__class__.__name__}"}

    stdout = _truncate(completed.stdout)
    stderr = _truncate(completed.stderr)
    return {
        "ok": completed.returncode == 0,
        "policy": asdict(decision),
        "exit_code": completed.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "output_truncated": len(completed.stdout) > MAX_OUTPUT_CHARACTERS or len(completed.stderr) > MAX_OUTPUT_CHARACTERS,
    }


def _truncate(value: str) -> str:
    return value if len(value) <= MAX_OUTPUT_CHARACTERS else value[:MAX_OUTPUT_CHARACTERS] + "\n… output truncated by policy …"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a policy-limited read-only command in a chosen workspace.")
    parser.add_argument("--workspace", required=True, help="Existing directory that becomes the command's working directory.")
    parser.add_argument("--command", required=True, help="Read-only command, for example: 'ls -la' or 'git status'.")
    args = parser.parse_args()
    result = run_readonly_command(args.workspace, args.command)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
