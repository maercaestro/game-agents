"""
context.py — Shared session blackboard.

Stores the GDD, milestone status, and conversation history
so all agents have access to the same project state.
Persists to disk between sessions.
"""

from __future__ import annotations

import json
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Any

import config


CONTEXT_PATH = config.ROOT_DIR / "pipeline" / "session_context.json"


@dataclass
class Milestone:
    name: str
    done: bool = False


@dataclass
class SessionContext:
    """Blackboard shared across all agents in a session."""

    gdd: str = ""                           # Full GDD markdown text
    milestones: list[Milestone] = field(default_factory=list)
    history: list[dict[str, str]] = field(default_factory=list)  # {role, content}
    project_notes: str = ""                 # Freeform notes (architecture decisions, etc.)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self) -> None:
        """Persist context to disk."""
        CONTEXT_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "gdd": self.gdd,
            "milestones": [asdict(m) for m in self.milestones],
            "history": self.history[-50:],  # Keep last 50 turns to limit size
            "project_notes": self.project_notes,
        }
        CONTEXT_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @classmethod
    def load(cls) -> "SessionContext":
        """Load context from disk. Returns a fresh context if none exists."""
        if not CONTEXT_PATH.exists():
            return cls()
        try:
            data = json.loads(CONTEXT_PATH.read_text(encoding="utf-8"))
            ctx = cls(
                gdd=data.get("gdd", ""),
                milestones=[Milestone(**m) for m in data.get("milestones", [])],
                history=data.get("history", []),
                project_notes=data.get("project_notes", ""),
            )
            return ctx
        except Exception:
            return cls()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def add_turn(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})

    def pending_milestones(self) -> list[Milestone]:
        return [m for m in self.milestones if not m.done]

    def complete_milestone(self, name: str) -> bool:
        for m in self.milestones:
            if m.name.lower() == name.lower():
                m.done = True
                self.save()
                return True
        return False

    def context_for_agents(self) -> str:
        """Return a compact context string to inject into agent prompts."""
        parts: list[str] = []
        if self.gdd:
            # Send only first 2000 chars of GDD to avoid blowing context
            excerpt = self.gdd[:2000] + ("..." if len(self.gdd) > 2000 else "")
            parts.append(f"Game Design Document (excerpt):\n{excerpt}")
        if self.milestones:
            pending = [m.name for m in self.pending_milestones()]
            done    = [m.name for m in self.milestones if m.done]
            if done:
                parts.append(f"Completed milestones: {', '.join(done)}")
            if pending:
                parts.append(f"Pending milestones: {', '.join(pending)}")
        if self.project_notes:
            parts.append(f"Project notes:\n{self.project_notes}")
        return "\n\n".join(parts)
