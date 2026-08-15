"""
title: Daytona Sandbox Terminal
author: ai-tools contributors
git_url: https://github.com/wheelofduri/ai-tools
description: Executes small, policy-limited commands inside a disposable Daytona sandbox.
required_open_webui_version: 0.4.0
requirements: daytona,pydantic
version: 1.0.0
licence: MIT
"""

from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field


class Tools:
    """Run modest developer commands in a temporary Daytona sandbox, never on the Open WebUI host."""

    class Valves(BaseModel):
        command_timeout_seconds: int = Field(
            default=20, ge=3, le=60, description="Maximum sandbox command runtime."
        )
        maximum_command_characters: int = Field(
            default=500, ge=50, le=2000, description="Maximum requested command length."
        )
        maximum_output_characters: int = Field(
            default=12000, ge=1000, le=50000, description="Maximum output returned to chat."
        )
        allowed_command_prefixes: str = Field(
            default="python --version,python3 --version,node --version,npm --version,pip --version,pip3 --version,git --version,pwd,ls,find .,cat,head,tail,grep,echo,whoami,uname -a",
            description="Comma-separated safe command prefixes. Anything else is denied unless an administrator changes this valve."
        )

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def run_sandbox_command(
        self,
        command: str,
        working_directory: str = ".",
        explanation: str = "",
    ) -> str:
        """
        Runs an approved command in a disposable Daytona sandbox and returns bounded output.

        :param command: A short command matching an administrator-approved prefix, such as "python --version" or "ls -la".
        :param working_directory: Relative directory in the sandbox. Absolute paths and parent traversal are rejected.
        :param explanation: Brief reason for the command, retained in the response for review.
        :return: Markdown result including exit code and bounded standard output/error.
        """
        clean_command = command.strip()
        if not clean_command:
            return "Please provide a command."
        if len(clean_command) > self.valves.maximum_command_characters:
            return f"Command is longer than the configured {self.valves.maximum_command_characters}-character limit."
        if not self._safe_working_directory(working_directory):
            return "Working directory must be a relative sandbox path without `..` traversal."
        policy_error = self._validate_command(clean_command)
        if policy_error:
            return policy_error

        try:
            from daytona import Daytona  # Imported lazily so other tools work without the SDK.
        except ImportError:
            return "Daytona SDK is not installed. Install `daytona` in the Open WebUI environment and set its API credentials."

        sandbox: Optional[object] = None
        daytona: Optional[object] = None
        try:
            daytona = Daytona()
            sandbox = daytona.create()
            response = sandbox.process.exec(
                clean_command,
                cwd=working_directory.strip() or ".",
                timeout=self.valves.command_timeout_seconds,
            )
            result = str(getattr(response, "result", ""))
            exit_code = getattr(response, "exit_code", getattr(response, "exitCode", "unknown"))
            output = self._truncate(result)
            reason = explanation.strip()
            return "\n".join(
                [
                    "## Daytona sandbox command result",
                    f"**Command:** `{clean_command}`",
                    f"**Working directory:** `{working_directory}`",
                    f"**Exit code:** `{exit_code}`",
                    *( [f"**Purpose:** {reason}"] if reason else [] ),
                    "",
                    "```text",
                    output or "(Command returned no output.)",
                    "```",
                    "The sandbox is deleted after this command.",
                ]
            )
        except Exception as exc:
            return f"Daytona command failed: `{exc.__class__.__name__}`. Check the Daytona API key, quota, and sandbox policy."
        finally:
            if sandbox is not None:
                self._delete_sandbox(daytona, sandbox)

    def _validate_command(self, command: str) -> str:
        forbidden_fragments = (
            "sudo", "su ", "rm ", "mkfs", "dd ", "shutdown", "reboot", "poweroff", "kill ",
            "chmod", "chown", "curl ", "wget ", "ssh ", "scp ", "nc ", "netcat", "nmap",
            "apt ", "apt-get", "yum ", "dnf ", "brew ", "pip install", "npm install",
            "docker ", "kubectl", "terraform", "git push", "git commit", "git config",
        )
        lowered = command.lower()
        if any(fragment in lowered for fragment in forbidden_fragments):
            return "Command denied by safety policy. This starter tool allows only short, non-destructive inspection commands."
        if any(token in command for token in (";", "&&", "||", "|", "`", "$(`", ">", "<", "\n", "\r")):
            return "Command denied by safety policy: shell chaining, redirection, pipes, and substitution are not allowed."
        prefixes = [item.strip() for item in self.valves.allowed_command_prefixes.split(",") if item.strip()]
        if not any(command == prefix or command.startswith(prefix + " ") for prefix in prefixes):
            return (
                "Command denied by the approved-prefix policy. Ask an administrator to add a narrowly scoped prefix "
                "after reviewing the risk."
            )
        if not re.fullmatch(r"[A-Za-z0-9_./:=+,@%\-\s*?\[\]]+", command):
            return "Command denied because it contains unsupported characters."
        return ""

    @staticmethod
    def _safe_working_directory(value: str) -> bool:
        clean = (value or ".").strip()
        return bool(clean) and not clean.startswith(("/", "~")) and ".." not in clean.split("/")

    def _truncate(self, output: str) -> str:
        limit = self.valves.maximum_output_characters
        return output if len(output) <= limit else output[:limit] + "\n… output truncated by policy …"

    @staticmethod
    def _delete_sandbox(daytona: Optional[object], sandbox: object) -> None:
        """Best-effort cleanup across Daytona SDK minor-version method shapes."""
        try:
            if hasattr(sandbox, "delete"):
                sandbox.delete()
            elif daytona is not None and hasattr(daytona, "delete"):
                daytona.delete(sandbox)
        except Exception:
            # The original command result is more useful than a cleanup warning. Production code should alert on this.
            pass
