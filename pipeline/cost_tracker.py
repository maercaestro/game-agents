"""
cost_tracker.py — Token usage logging and cost estimation.

Writes a JSONL log to pipeline/cost_log.jsonl and prints
a running summary after each session.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

import config

# ---------------------------------------------------------------------------
# Pricing tables (per 1M tokens)  — update as providers change rates
# ---------------------------------------------------------------------------

_OPENAI_PRICING: dict[str, dict[str, float]] = {
    "gpt-4o":      {"input": 2.50,  "output": 10.00},
    "gpt-4o-mini": {"input": 0.15,  "output": 0.60},
}

_ANTHROPIC_PRICING: dict[str, dict[str, float]] = {
    "claude-haiku-4-5-20251001": {"input": 0.25, "output": 1.25},
    "claude-sonnet-4-6":         {"input": 3.00, "output": 15.00},
    "claude-opus-4-6":           {"input": 15.00, "output": 75.00},
}

PRICING = {**_OPENAI_PRICING, **_ANTHROPIC_PRICING}


@dataclass
class UsageRecord:
    timestamp: float
    agent: str
    model: str
    input_tokens: int
    output_tokens: int
    input_cost_usd: float
    output_cost_usd: float
    total_cost_usd: float


@dataclass
class CostTracker:
    """Accumulates token usage across a session."""

    session_id: str = field(default_factory=lambda: str(int(time.time())))
    records: list[UsageRecord] = field(default_factory=list)

    def record(
        self,
        agent: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        pricing = PRICING.get(model, {"input": 0.0, "output": 0.0})
        in_cost  = (input_tokens  / 1_000_000) * pricing["input"]
        out_cost = (output_tokens / 1_000_000) * pricing["output"]

        rec = UsageRecord(
            timestamp=time.time(),
            agent=agent,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            input_cost_usd=round(in_cost, 6),
            output_cost_usd=round(out_cost, 6),
            total_cost_usd=round(in_cost + out_cost, 6),
        )
        self.records.append(rec)
        self._append_to_log(rec)

    def summary(self) -> str:
        """Return a human-readable cost summary for this session."""
        if not self.records:
            return "No API calls recorded."

        total_in  = sum(r.input_tokens  for r in self.records)
        total_out = sum(r.output_tokens for r in self.records)
        total_usd = sum(r.total_cost_usd for r in self.records)

        lines = [
            f"Session {self.session_id} — cost summary",
            f"  Total input tokens : {total_in:,}",
            f"  Total output tokens: {total_out:,}",
            f"  Estimated cost     : ${total_usd:.4f} USD",
            "",
            "  Per-agent breakdown:",
        ]
        by_agent: dict[str, dict] = {}
        for r in self.records:
            key = r.agent
            if key not in by_agent:
                by_agent[key] = {"in": 0, "out": 0, "usd": 0.0}
            by_agent[key]["in"]  += r.input_tokens
            by_agent[key]["out"] += r.output_tokens
            by_agent[key]["usd"] += r.total_cost_usd

        for agent, vals in by_agent.items():
            lines.append(
                f"    {agent:<14} in={vals['in']:>6,}  out={vals['out']:>6,}  "
                f"${vals['usd']:.4f}"
            )
        return "\n".join(lines)

    def _append_to_log(self, rec: UsageRecord) -> None:
        try:
            log_path = config.COST_LOG_PATH
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({**asdict(rec), "session_id": self.session_id}) + "\n")
        except Exception:
            pass  # Never let logging break the pipeline
