"""
file_tools.py — Safe file read/write operations for the Executor.

All paths are resolved relative to config.RN_PROJECT_DIR.
Paths that would escape the project root are rejected.
"""

from __future__ import annotations

from pathlib import Path

import config

# Max file size the agent is allowed to read (prevents context blowout)
MAX_READ_BYTES = 64 * 1024  # 64 KB


def _safe_resolve(relative_path: str) -> Path:
    """Resolve a relative path under RN_PROJECT_DIR, rejecting path traversal."""
    root = config.RN_PROJECT_DIR.resolve()
    target = (root / relative_path).resolve()
    if not str(target).startswith(str(root)):
        raise PermissionError(
            f"Path traversal rejected: {relative_path!r} escapes project root"
        )
    return target


def read_file(path: str) -> str:
    """
    Read a file from the RN project.

    Args:
        path: Relative path from the project root.

    Returns:
        File contents as a string, or an error message.
    """
    try:
        target = _safe_resolve(path)
        if not target.exists():
            return f"[file not found: {path}]"
        size = target.stat().st_size
        if size > MAX_READ_BYTES:
            return f"[file too large to read: {size} bytes — max {MAX_READ_BYTES}]"
        return target.read_text(encoding="utf-8")
    except PermissionError as exc:
        return f"[permission error: {exc}]"
    except Exception as exc:
        return f"[read error: {exc}]"


def write_file(path: str, content: str) -> str:
    """
    Write content to a file in the RN project.
    Creates parent directories if they don't exist.

    Args:
        path:    Relative path from the project root.
        content: Full file content to write.

    Returns:
        Success or error message.
    """
    try:
        target = _safe_resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"[wrote {len(content)} chars to {path}]"
    except PermissionError as exc:
        return f"[permission error: {exc}]"
    except Exception as exc:
        return f"[write error: {exc}]"


def list_files(directory: str = "") -> str:
    """
    List files in a directory of the RN project.

    Args:
        directory: Relative path of the directory (empty = project root).

    Returns:
        Newline-separated list of relative file paths.
    """
    try:
        target = _safe_resolve(directory or ".")
        if not target.exists():
            return f"[directory not found: {directory}]"
        root = config.RN_PROJECT_DIR.resolve()
        entries = sorted(
            str(p.relative_to(root))
            for p in target.rglob("*")
            if p.is_file()
            and ".git" not in p.parts
            and "node_modules" not in p.parts
            and "__pycache__" not in p.parts
        )
        return "\n".join(entries) if entries else "[directory is empty]"
    except PermissionError as exc:
        return f"[permission error: {exc}]"
    except Exception as exc:
        return f"[list error: {exc}]"
