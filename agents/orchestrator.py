"""
orchestrator.py — Orchestrator (Leader)

Uses the cheapest model (gpt-4o-mini / claude-haiku).
Parses user intent, routes tasks to Planner, and surfaces final output.
"""

from __future__ import annotations

from agents.base import BaseAgent
from pipeline.cost_tracker import CostTracker


SYSTEM_PROMPT = """\
You are the Orchestrator of a multi-agent system that builds React Native mobile games.

Your responsibilities:
1. Understand what the user is asking for (feature, bug fix, question, GDD generation, etc.)
2. Classify the request into one of: PLAN, CODE, REVIEW, QUESTION, GDD
3. Summarise the request concisely so the next agent has clear context
4. Present the final result to the user in a friendly, clear way

Output format:
Return a JSON object with keys:
  - "intent": one of PLAN | CODE | REVIEW | QUESTION | GDD
  - "summary": a single paragraph describing what needs to be done
  - "user_facing_intro": a short message to show the user while we work

Example:
{
  "intent": "CODE",
  "summary": "Add a score counter to the GameBoard component. It should display the current score at the top of the screen and update whenever the player collects a gem.",
  "user_facing_intro": "Got it! I'll implement a score counter for you."
}
"""


class Orchestrator(BaseAgent):
    role = "orchestrator"
    system_prompt = SYSTEM_PROMPT

    def __init__(self, cost_tracker: CostTracker | None = None) -> None:
        super().__init__(cost_tracker)

    def route(self, user_input: str) -> dict:
        """Parse user input. Returns a routing dict with intent + summary."""
        import json
        import re

        raw = self.call(user_input)

        # Extract JSON even if the model adds prose around it
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        # Fallback — treat as CODE intent
        return {
            "intent": "CODE",
            "summary": user_input,
            "user_facing_intro": "Working on it...",
        }
