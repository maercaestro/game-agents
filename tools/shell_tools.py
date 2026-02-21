"""
shell_tools.py — Sandboxed shell execution for the Executor.

Commands are run inside config.RN_PROJECT_DIR with a strict allowlist.
Output is capped to prevent context window blowout.
"""

from __future__ import annotations

import subprocess
import shlex
from pathlib import Path

import config

# ---------------------------------------------------------------------------
# Allowlist — only these command prefixes are permitted
# ---------------------------------------------------------------------------
ALLOWED_PREFIXES = (
    "npx expo",
    "npx react-native",
    "npx tsc",
    "npx eslint",
    "jest",
    "npm test",
    "npm install",
    "yarn",
    "node",
    "ls",
    "cat",
    "echo",
)

TIMEOUT_SECONDS = 60          # Max runtime per command
MAX_OUTPUT_CHARS = 8_000      # Cap output sent back to the model


def run_command(command: str, cwd: str = "") -> str:
    """
    Run a shell command inside the RN project directory.

    Args:
        command: Shell command string.
        cwd:     Subdirectory to run in (relative to RN project root).
                 Defaults to the project root.

    Returns:
        Combined stdout + stderr (capped), or an error message.
    """
    # Safety: check allowlist
    stripped = command.strip()
    if not any(stripped.startswith(prefix) for prefix in ALLOWED_PREFIXES):
        return (
            f"[blocked] Command not in allowlist: {stripped!r}\n"
            f"Allowed prefixes: {ALLOWED_PREFIXES}"
        )

    # Resolve working directory
    root = config.RN_PROJECT_DIR.resolve()
    if cwd:
        work_dir = (root / cwd).resolve()
        if not str(work_dir).startswith(str(root)):
            return "[blocked] cwd escapes project root"
    else:
        work_dir = root

    if not work_dir.exists():
        return f"[error] Working directory does not exist: {work_dir}"

    try:
        result = subprocess.run(
            shlex.split(stripped),
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
        output = (result.stdout + result.stderr).strip()
        if len(output) > MAX_OUTPUT_CHARS:
            output = output[:MAX_OUTPUT_CHARS] + "\n...[output truncated]"
        exit_label = "exit 0" if result.returncode == 0 else f"exit {result.returncode}"
        return f"[{exit_label}]\n{output}" if output else f"[{exit_label}]"
    except subprocess.TimeoutExpired:
        return f"[timeout after {TIMEOUT_SECONDS}s]: {stripped}"
    except FileNotFoundError:
        return f"[command not found]: {stripped.split()[0]!r}"
    except Exception as exc:
        return f"[error running command]: {exc}"
