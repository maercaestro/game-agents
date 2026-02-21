"""
config.py — Model selection, token budgets, and project paths.

Switch between providers by setting PROVIDER = "openai" or "anthropic".
Model IDs update automatically via the MODEL_MAP.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Provider — "openai" (default) or "anthropic"
# ---------------------------------------------------------------------------
PROVIDER: str = os.getenv("AGENT_PROVIDER", "openai")

# ---------------------------------------------------------------------------
# API keys (pulled from .env or environment)
# ---------------------------------------------------------------------------
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")

# Comma-separated list of allowed Telegram user IDs (empty = allow all)
TELEGRAM_ALLOWED_USERS: list[int] = [
    int(uid.strip())
    for uid in os.getenv("TELEGRAM_ALLOWED_USERS", "").split(",")
    if uid.strip().isdigit()
]

# ---------------------------------------------------------------------------
# Model map — drop-in swap between providers
# ---------------------------------------------------------------------------
MODEL_MAP = {
    "openai": {
        "orchestrator": "gpt-4o-mini",
        "planner":      "gpt-4o",
        "executor":     "gpt-4o",
        "reviewer":     "gpt-4o-mini",
    },
    "anthropic": {
        "orchestrator": "claude-haiku-4-5-20251001",
        "planner":      "claude-sonnet-4-6",
        "executor":     "claude-sonnet-4-6",
        "reviewer":     "claude-haiku-4-5-20251001",
    },
}

MODELS = MODEL_MAP[PROVIDER]

# ---------------------------------------------------------------------------
# Token budgets (max output tokens per agent call)
# ---------------------------------------------------------------------------
TOKEN_BUDGETS = {
    "orchestrator": 1_024,
    "planner":      2_048,
    "executor":     4_096,
    "reviewer":     1_024,
}

# ---------------------------------------------------------------------------
# Pipeline settings
# ---------------------------------------------------------------------------
MAX_REVIEW_RETRIES: int = 3   # Reviewer → Executor retry limit before escalating

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT_DIR      = Path(__file__).parent.resolve()
DOCS_DIR      = ROOT_DIR / "docs"
COST_LOG_PATH = ROOT_DIR / "pipeline" / "cost_log.jsonl"

# Path to the React Native project being built (set via env or override)
RN_PROJECT_DIR = Path(os.getenv("RN_PROJECT_DIR", str(ROOT_DIR / "rn_project")))
