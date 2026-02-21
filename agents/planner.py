"""
planner.py — Planner (Architect)

Uses a strong model (gpt-4o / claude-sonnet) to decompose feature requests
into a structured task list consumed by the Executor.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from agents.base import BaseAgent
from pipeline.cost_tracker import CostTracker


# ---------------------------------------------------------------------------
# Pydantic schemas — Planner produces these; Executor consumes them
# ---------------------------------------------------------------------------

class FileTask(BaseModel):
    """A single file operation the Executor must perform."""
    file_path: str = Field(description="Relative path inside the RN project")
    action: str    = Field(description="One of: create | modify | delete")
    description: str = Field(description="What to write or change in this file")

class TaskPlan(BaseModel):
    """Full structured plan output from the Planner."""
    feature_name: str      = Field(description="Short name for this feature/task")
    overview: str          = Field(description="One-paragraph description of what will be built")
    files: list[FileTask]  = Field(description="Ordered list of file operations")
    commands: list[str]    = Field(default_factory=list, description="Shell commands to run after coding (e.g., npx expo start)")
    notes: str             = Field(default="", description="Any caveats, dependencies, or open questions")


SYSTEM_PROMPT = """\
You are the Planner (Architect) in a multi-agent system that builds React Native mobile games using Expo.

Given a feature request or bug summary, you produce a structured implementation plan.

Rules:
- Think step-by-step before writing the plan
- Keep file paths relative to the RN project root
- Order file tasks so dependencies come first (e.g., create types before components)
- Only include files that actually need to change
- Use TypeScript (.tsx for components, .ts for logic/types)
- Prefer Expo APIs over bare React Native APIs

Output ONLY valid JSON matching this schema (no prose before or after):
{
  "feature_name": "string",
  "overview": "string",
  "files": [
    {
      "file_path": "string",
      "action": "create | modify | delete",
      "description": "string"
    }
  ],
  "commands": ["string"],
  "notes": "string"
}
"""


class Planner(BaseAgent):
    role = "planner"
    system_prompt = SYSTEM_PROMPT

    def __init__(self, cost_tracker: CostTracker | None = None) -> None:
        super().__init__(cost_tracker)

    def plan(self, summary: str, context: str = "") -> TaskPlan:
        """
        Decompose a feature summary into a TaskPlan.

        Args:
            summary: What needs to be built (from Orchestrator).
            context: Optional existing code/GDD context to inform the plan.
        """
        prompt = summary
        if context:
            prompt = f"Project context:\n{context}\n\nFeature request:\n{summary}"

        raw = self.call(prompt)

        # Extract JSON block
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                data: dict[str, Any] = json.loads(match.group())
                return TaskPlan(**data)
            except Exception:
                pass

        # Fallback minimal plan
        return TaskPlan(
            feature_name="Unknown",
            overview=summary,
            files=[],
            commands=[],
            notes=f"Planner could not parse structured output. Raw response:\n{raw}",
        )

    def generate_gdd(self, game_concept: str) -> str:
        """
        Generate a Game Design Document in Markdown from a free-text concept.
        Returns raw Markdown text.
        """
        gdd_system = (
            "You are a senior game designer. "
            "Output only well-structured Markdown — no JSON, no code fences around the whole document."
        )
        gdd_prompt = f"""\
Generate a Game Design Document (GDD) in Markdown for the following game concept.

Include these sections:
1. Overview (genre, platform, core loop in 3 sentences)
2. Game Mechanics (detailed list)
3. Screen Map (list every screen + its purpose)
4. Data Model (key types and state shape)
5. Tech Stack (Expo version, libraries, tools)
6. Milestones (feature breakdown into 5–8 shippable milestones)

Game concept:
{game_concept}
"""
        return self.call(gdd_prompt, system_override=gdd_system)
