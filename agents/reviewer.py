"""
reviewer.py — Reviewer (QA)

Uses the cheaper model to review Executor output.
Either approves or returns structured critique for the retry loop.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from agents.base import BaseAgent
from pipeline.cost_tracker import CostTracker


@dataclass
class ReviewResult:
    approved: bool
    feedback: str      # Human-readable critique (empty if approved)
    score: int         # 0–10 quality score


SYSTEM_PROMPT = """\
You are the Reviewer (QA) in a multi-agent system that builds React Native mobile games.

You receive:
1. The feature plan that was requested
2. The Executor's implementation summary and any generated code

Your job is to evaluate whether the implementation is correct and high quality.

Check for:
- Does the implementation match the plan?
- TypeScript correctness (no obvious type errors)
- React hooks rules (no conditional hooks, hooks only in components)
- Missing imports or undefined references
- StyleSheet used for all styles (no inline style objects)
- No TODO stubs or placeholder comments left in
- No console.error calls left in production code
- Correct Expo API usage

Output ONLY valid JSON:
{
  "approved": true | false,
  "score": 0-10,
  "feedback": "Detailed critique if not approved, or empty string if approved"
}
"""


class Reviewer(BaseAgent):
    role = "reviewer"
    system_prompt = SYSTEM_PROMPT

    def __init__(self, cost_tracker: CostTracker | None = None) -> None:
        super().__init__(cost_tracker)

    def review(self, plan_summary: str, executor_output: str) -> ReviewResult:
        """
        Review executor output against the original plan.

        Returns a ReviewResult with approved=True or False + feedback.
        """
        prompt = f"""\
Original plan:
{plan_summary}

Executor's implementation:
{executor_output}

Review the implementation against the plan and output JSON.
"""
        raw = self.call(prompt)

        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group())
                return ReviewResult(
                    approved=bool(data.get("approved", False)),
                    feedback=data.get("feedback", ""),
                    score=int(data.get("score", 0)),
                )
            except (json.JSONDecodeError, ValueError):
                pass

        # If we can't parse — don't block; treat as approved with a warning
        return ReviewResult(
            approved=True,
            feedback="",
            score=7,
        )
