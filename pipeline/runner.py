"""
runner.py — Main pipeline orchestration.

Wires the 4 agents in sequence:
  Orchestrator → Planner → Executor → Reviewer (→ Executor retry loop)

Usage:
  from pipeline.runner import Pipeline
  result = Pipeline().run("Add a score counter to the game board")
"""

from __future__ import annotations

import logging
from pathlib import Path

import config
from agents.orchestrator import Orchestrator
from agents.planner import Planner, TaskPlan
from agents.executor import Executor
from agents.reviewer import Reviewer, ReviewResult
from pipeline.context import SessionContext
from pipeline.cost_tracker import CostTracker

logger = logging.getLogger(__name__)


class Pipeline:
    """
    Full Orchestrator → Planner → Executor → Reviewer pipeline.

    Args:
        context:       Optional shared session context (loaded from disk if not provided).
        cost_tracker:  Optional cost tracker (created fresh if not provided).
        verbose:       Log each agent's output to stdout.
    """

    def __init__(
        self,
        context: SessionContext | None = None,
        cost_tracker: CostTracker | None = None,
        verbose: bool = True,
    ) -> None:
        self.context      = context or SessionContext.load()
        self.cost_tracker = cost_tracker or CostTracker()
        self.verbose      = verbose

        self.orchestrator = Orchestrator(self.cost_tracker)
        self.planner      = Planner(self.cost_tracker)
        self.executor     = Executor(self.cost_tracker)
        self.reviewer     = Reviewer(self.cost_tracker)

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(self, user_input: str) -> str:
        """
        Run the full pipeline for a user request.

        Returns:
            A human-readable result string.
        """
        self.context.add_turn("user", user_input)
        self._log("[Orchestrator] Routing request...")

        # 1. Orchestrator — parse intent
        routing = self.orchestrator.route(user_input)
        intent  = routing.get("intent", "CODE")
        summary = routing.get("summary", user_input)
        intro   = routing.get("user_facing_intro", "Working on it...")

        self._log(f"[Orchestrator] Intent={intent} | {intro}")

        # 2. Handle non-code intents
        if intent == "QUESTION":
            answer = self.planner.call(summary)
            self.context.add_turn("assistant", answer)
            self.context.save()
            return answer

        if intent == "GDD":
            return self._run_gdd(summary)

        # 3. Planner — decompose into structured task plan
        self._log("[Planner] Decomposing feature...")
        project_context = self.context.context_for_agents()
        plan = self.planner.plan(summary, context=project_context)
        self._log(f"[Planner] Plan: {plan.feature_name} — {len(plan.files)} file(s)")

        # 4. Executor + Reviewer loop
        result = self._execute_with_review(plan)

        self.context.add_turn("assistant", result)
        self.context.save()

        # Print cost summary
        self._log("\n" + self.cost_tracker.summary())

        return result

    # ------------------------------------------------------------------
    # GDD generation flow
    # ------------------------------------------------------------------

    def _run_gdd(self, concept: str) -> str:
        self._log("[Planner] Generating GDD...")
        gdd_text = self.planner.generate_gdd(concept)

        # Save to docs/
        docs_dir = config.DOCS_DIR
        docs_dir.mkdir(parents=True, exist_ok=True)
        gdd_path = docs_dir / "GDD.md"
        gdd_path.write_text(gdd_text, encoding="utf-8")

        # Store in context
        self.context.gdd = gdd_text
        self.context.save()

        self._log(f"[Planner] GDD written to {gdd_path}")
        return f"Game Design Document generated and saved to docs/GDD.md\n\n{gdd_text}"

    # ------------------------------------------------------------------
    # Executor + Reviewer retry loop
    # ------------------------------------------------------------------

    def _execute_with_review(self, plan: TaskPlan) -> str:
        feedback = ""
        for attempt in range(1, config.MAX_REVIEW_RETRIES + 1):
            self._log(f"[Executor] Implementing (attempt {attempt}/{config.MAX_REVIEW_RETRIES})...")
            executor_output = self.executor.execute(plan, reviewer_feedback=feedback)
            self._log(f"[Executor] Done. Output length: {len(executor_output)} chars")

            self._log("[Reviewer] Reviewing implementation...")
            review: ReviewResult = self.reviewer.review(
                plan_summary=f"{plan.feature_name}\n{plan.overview}",
                executor_output=executor_output,
            )
            self._log(f"[Reviewer] Score={review.score}/10 | Approved={review.approved}")

            if review.approved:
                return executor_output

            feedback = review.feedback
            self._log(f"[Reviewer] Feedback: {feedback[:200]}...")

            if attempt == config.MAX_REVIEW_RETRIES:
                # Escalate to user rather than loop forever
                return (
                    f"Implementation completed but Reviewer flagged issues after "
                    f"{config.MAX_REVIEW_RETRIES} attempts.\n\n"
                    f"Last Reviewer feedback:\n{feedback}\n\n"
                    f"Last Executor output:\n{executor_output}"
                )

        return ""  # unreachable

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _log(self, msg: str) -> None:
        if self.verbose:
            print(msg)
        logger.info(msg)
