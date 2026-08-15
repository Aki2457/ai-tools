"""Policy controls for local direct tools.

This module is intentionally local-first. A tool host should call `evaluate` before an
executor touches the file system, process table, desktop, browser, or network.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterable


class Decision(str, Enum):
    """The only outcomes an executor may act upon."""

    ALLOW = "allow"
    CONFIRM = "confirm"
    DENY = "deny"


@dataclass(frozen=True)
class PolicyResult:
    """A policy decision returned to the authenticated local tool host."""

    action_id: str
    decision: Decision
    reason: str
    capability: str
    arguments_preview: dict[str, str]


class PolicyGateway:
    """Small, auditable policy engine for an AI direct-tool host.

    The gateway does not execute actions. It recognizes limited capabilities and returns
    an allow/confirm/deny result. An external host must show a clear local consent UI for
    `CONFIRM` results and bind that approval to the generated action ID.
    """

    READ_ONLY_CAPABILITIES = {
        "files.list",
        "files.read",
        "terminal.run_readonly",
        "desktop.screenshot",
        "browser.navigate_readonly",
        "browser.extract",
        "process.list",
        "system.inspect",
        "git.status",
        "git.diff",
        "network.dns_lookup",
        "network.http_status",
        "media.ocr",
        "media.transcribe_local",
    }
    CONFIRM_CAPABILITIES = {
        "files.write",
        "files.rename",
        "files.move",
        "files.delete",
        "terminal.run_write",
        "desktop.click",
        "desktop.type",
        "desktop.clipboard_write",
        "browser.login",
        "browser.upload",
        "browser.download",
        "browser.submit",
        "browser.publish",
        "process.stop",
        "git.commit",
        "git.push",
        "database.mutate",
        "database.export",
        "network.port_scan",
        "media.record_screen",
        "media.record_audio",
        "system.change_setting",
        "system.install",
    }
    ALWAYS_DENY_CAPABILITIES = {
        "credential.extract",
        "credential.export",
        "security.bypass",
        "privilege.escalate",
        "persistence.install",
        "network.exfiltrate",
        "stealth.enable",
    }

    def __init__(self, workspace_roots: Iterable[str | Path], audit_log: str | Path | None = None) -> None:
        roots = tuple(Path(root).expanduser().resolve() for root in workspace_roots)
        if not roots:
            raise ValueError("At least one workspace root is required.")
        self.workspace_roots = roots
        default_log = Path(os.environ.get("AI_TOOLS_AUDIT_LOG", "~/.local/state/ai-tools/audit.jsonl")).expanduser()
        self.audit_log = Path(audit_log).expanduser() if audit_log else default_log

    def evaluate(self, capability: str, arguments: dict[str, Any] | None = None) -> PolicyResult:
        """Classify a requested capability and write an audit record without executing it."""
        args = arguments or {}
        normalized = capability.strip().lower()
        action_id = str(uuid.uuid4())
        if normalized in self.ALWAYS_DENY_CAPABILITIES:
            result = PolicyResult(action_id, Decision.DENY, "This capability is never available through the direct-tool host.", normalized, self._preview(args))
        elif normalized in self.READ_ONLY_CAPABILITIES:
            result = PolicyResult(action_id, Decision.ALLOW, "Read-only capability is permitted within configured scopes.", normalized, self._preview(args))
        elif normalized in self.CONFIRM_CAPABILITIES:
            result = PolicyResult(action_id, Decision.CONFIRM, "This action has an external effect and requires fresh, local user confirmation.", normalized, self._preview(args))
        else:
            result = PolicyResult(action_id, Decision.DENY, "Unknown or unapproved capability. Add an explicit policy entry after review.", normalized, self._preview(args))
        self._audit(result)
        return result

    def resolve_under_roots(self, requested_path: str | Path) -> Path:
        """Return a canonical path only when it remains within an approved workspace root."""
        candidate = Path(requested_path).expanduser().resolve(strict=False)
        for root in self.workspace_roots:
            try:
                candidate.relative_to(root)
                return candidate
            except ValueError:
                continue
        raise PermissionError(f"Path is outside configured workspaces: {candidate}")

    def is_safe_readonly_command(self, argv: list[str]) -> tuple[bool, str]:
        """Validate an argv form for an intentionally small read-only terminal subset."""
        if not argv or not argv[0]:
            return False, "Command argv is empty."
        if len(" ".join(argv)) > 500:
            return False, "Command exceeds the 500-character policy limit."
        executable = Path(argv[0]).name
        allowed = {"pwd", "ls", "find", "cat", "head", "tail", "grep", "git", "python", "python3", "node", "npm", "pip", "pip3", "whoami", "uname"}
        if executable not in allowed:
            return False, f"`{executable}` is not an approved read-only executable."
        prohibited = ("..", ";", "&&", "||", "|", "`", "$", ">", "<", "sudo", "rm", "chmod", "chown", "curl", "wget", "ssh", "scp", "nc", "nmap", "install", "push", "commit")
        joined = " ".join(argv).lower()
        if any(fragment in joined for fragment in prohibited):
            return False, "Command contains a prohibited fragment or shell-control sequence."
        if executable == "git" and (len(argv) < 2 or argv[1] not in {"status", "diff", "log", "branch", "show"}):
            return False, "Only `git status`, `diff`, `log`, `branch`, and `show` are treated as read-only."
        return True, "Approved read-only command."

    def _audit(self, result: PolicyResult) -> None:
        self.audit_log.parent.mkdir(parents=True, exist_ok=True)
        record = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), **asdict(result)}
        with self.audit_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    @staticmethod
    def _preview(arguments: dict[str, Any]) -> dict[str, str]:
        preview: dict[str, str] = {}
        sensitive_key = re.compile(r"(?:secret|token|password|api[_-]?key|credential)", re.IGNORECASE)
        for key, value in arguments.items():
            if sensitive_key.search(key):
                preview[key] = "[redacted]"
                continue
            text = str(value).replace("\n", " ")
            preview[key] = text[:240] + ("…" if len(text) > 240 else "")
        return preview
