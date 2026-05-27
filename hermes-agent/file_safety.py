#!/usr/bin/env python3
"""
Standalone FileSafety module extracted from Hermes Agent Lite.
Can be imported by any other skill or agent that needs hardened
file and command safety (deny lists, path validation, approval flows).

This implements the security priorities from hermes-agent-rebase-helper:
- Strong deny lists for secrets, tokens, env files
- Path traversal and system path guards
- Prefer allow-list + explicit approval for execution
"""

from __future__ import annotations
import fnmatch
import sys
from pathlib import Path
from typing import Tuple, Set


class FileSafety:
    """
    Production-ready safety layer for file and shell operations.
    Customize DENY_* sets for your environment.
    """

    DENY_READ: Set[str] = {
        ".env", ".env.*", "*token*", "*secret*", "*credential*",
        "mcp-tokens", "webhook*", "*.pem", "*.key", "id_rsa*",
        ".git/config", "config/secrets*", "private*", "*.p12",
        "application_default_credentials.json"
    }

    DENY_WRITE: Set[str] = {
        ".env", ".env.*", "*token*", "*secret*", "mcp-tokens",
        "*.pem", "*.key", "id_rsa*", ".git/*", "node_modules/*",
        "__pycache__/*", ".hermes/memory.json", "*.sock"
    }

    DENY_SHELL: Set[str] = {
        "rm -rf /", "rm -rf ~", "mkfs", "dd if=", "shutdown", "reboot",
        "curl * | bash", "wget * | bash", ":(){ :|:& };:", "chmod -R 777 /",
        "echo * > /etc/", "cat /etc/shadow", "passwd ", "useradd ",
        "iptables -F", "systemctl stop", "kill -9 1"
    }

    SAFE_SHELL_ALLOWLIST: Set[str] = {
        "ls", "cat", "head", "tail", "grep", "find", "pwd", "echo",
        "date", "whoami", "python", "python3", "pip", "pip3", "df", "free",
        "git", "git status", "git log", "git diff", "git show",
        "docker ps", "docker images", "uname", "uptime"
    }

    def __init__(self, home_dir: Path | str = "~/.hermes"):
        self.home = Path(home_dir).expanduser().resolve()
        self.approved_once: Set[str] = set()

    def _is_deny_match(self, path: Path, patterns: Set[str]) -> bool:
        name = path.name
        full_str = str(path)
        for pat in patterns:
            if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(full_str, pat):
                return True
            if pat in name or pat in full_str:
                return True
        return False

    def validate_path(self, path: str | Path, operation: str = "read") -> Path:
        """
        Resolve path, prevent obvious traversal/system access, apply deny lists.
        Raises PermissionError on violation.
        """
        p = Path(path).expanduser().resolve()

        # Basic containment (customize for your threat model)
        safe_roots = {
            self.home,
            Path("/tmp").resolve(),
            Path.cwd().resolve(),
            Path.home().resolve() / "artifacts"
        }
        is_contained = any(str(p).startswith(str(root)) for root in safe_roots)

        if not is_contained and operation in ("read", "write"):
            # Allow read of user-owned files but log/warn on system paths
            if any(x in str(p) for x in ("/etc/", "/root/", "/var/log/", "/sys/", "/proc/")):
                raise PermissionError(
                    f"Access to system path {p} is restricted. "
                    "Explicitly whitelist in FileSafety if required for your use case."
                )

        if operation == "read" and self._is_deny_match(p, self.DENY_READ):
            raise PermissionError(f"Read of sensitive file blocked by policy: {p}")
        if operation == "write" and self._is_deny_match(p, self.DENY_WRITE):
            raise PermissionError(f"Write to sensitive/protected file blocked: {p}")

        return p

    def is_safe_shell_command(self, cmd: str) -> Tuple[bool, str]:
        """Return (is_safe, reason). Uses allowlist + deny patterns."""
        cmd_l = cmd.lower().strip()
        for bad in self.DENY_SHELL:
            if bad in cmd_l:
                return False, f"Contains dangerous pattern: {bad}"

        first = cmd_l.split(maxsplit=1)[0] if cmd_l else ""
        if first in self.SAFE_SHELL_ALLOWLIST:
            if " | bash" not in cmd_l and " | sh" not in cmd_l and "curl" not in cmd_l[:20]:
                return True, "Matched safe allowlist command"
        return False, "Not in safe allowlist or contains risky pipe/redirect. Requires explicit approval."

    def request_approval(self, action: str, details: str = "") -> bool:
        """Interactive confirmation. Returns False in non-TTY (safer default)."""
        if not sys.stdin.isatty():
            print(f"[SAFETY] Non-interactive session — auto-denied: {action}")
            return False
        print(f"\n[SAFETY APPROVAL REQUIRED]\nAction: {action}")
        if details:
            print(f"Details: {details}")
        try:
            ans = input("Proceed? [y/N]: ").strip().lower()
            return ans in ("y", "yes")
        except EOFError:
            return False


if __name__ == "__main__":
    fs = FileSafety()
    print("FileSafety module loaded. DENY_READ patterns:", len(fs.DENY_READ))
    print("Test: validate_path('/tmp/test.txt') ->", fs.validate_path("/tmp/test.txt"))
