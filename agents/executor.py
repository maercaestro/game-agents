"""
executor.py — Executor (Coder)

Uses a strong model with tool access to write React Native code
based on the Planner's structured task list.
"""

from __future__ import annotations

import json
from pathlib import Path

from agents.base import BaseAgent
from agents.planner import TaskPlan, FileTask
from pipeline.cost_tracker import CostTracker
import config


SYSTEM_PROMPT = """\
You are the Executor (Coder) in a multi-agent system that builds React Native mobile games using Expo.

You receive a structured task plan and implement it by:
1. Reading existing files for context (use the read_file tool)
2. Writing new or modified files (use the write_file tool)
3. Running shell commands when needed (use the run_command tool)

Coding standards:
- TypeScript strict mode — no implicit any
- Functional components with React hooks
- Use StyleSheet.create() for all styles
- Use Expo SDK APIs (expo-av, expo-haptics, expo-constants, etc.)
- No class components
- Export components as named exports
- Add JSDoc only for non-obvious logic

When you write a file, write the COMPLETE file content — never partial snippets.
After writing all files, summarise what you did in plain English.
"""

# ---------------------------------------------------------------------------
# Tool schemas (OpenAI function calling format — also used for Anthropic)
# ---------------------------------------------------------------------------

TOOLS_OPENAI = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file from the React Native project",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path from the RN project root"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write (create or overwrite) a file in the React Native project",
            "parameters": {
                "type": "object",
                "properties": {
                    "path":    {"type": "string", "description": "Relative path from the RN project root"},
                    "content": {"type": "string", "description": "Full file content to write"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files in a directory of the React Native project",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {"type": "string", "description": "Relative path of the directory"},
                },
                "required": ["directory"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command inside the React Native project directory",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run"},
                    "cwd":     {"type": "string", "description": "Working directory (defaults to RN project root)", "default": ""},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scaffold_component",
            "description": "Scaffold a blank React Native functional component (.tsx)",
            "parameters": {
                "type": "object",
                "properties": {
                    "name":      {"type": "string", "description": "PascalCase component name (e.g. GameBoard)"},
                    "directory": {"type": "string", "description": "Relative directory inside the RN project (default: components)"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scaffold_screen",
            "description": "Scaffold a blank Expo Router screen under app/",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "PascalCase screen name (e.g. GameScreen)"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scaffold_game_loop",
            "description": "Scaffold a useGameLoop hook using requestAnimationFrame",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "PascalCase hook name prefix (e.g. Main → useMainGameLoop)"},
                },
                "required": ["name"],
            },
        },
    },
]

TOOLS_ANTHROPIC = [
    {
        "name": "read_file",
        "description": "Read a file from the React Native project",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path from the RN project root"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write (create or overwrite) a file in the React Native project",
        "input_schema": {
            "type": "object",
            "properties": {
                "path":    {"type": "string", "description": "Relative path from the RN project root"},
                "content": {"type": "string", "description": "Full file content to write"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_files",
        "description": "List files in a directory of the React Native project",
        "input_schema": {
            "type": "object",
            "properties": {
                "directory": {"type": "string"},
            },
            "required": ["directory"],
        },
    },
    {
        "name": "run_command",
        "description": "Run a shell command inside the React Native project directory",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "cwd":     {"type": "string", "default": ""},
            },
            "required": ["command"],
        },
    },
    {
        "name": "scaffold_component",
        "description": "Scaffold a blank React Native functional component (.tsx)",
        "input_schema": {
            "type": "object",
            "properties": {
                "name":      {"type": "string"},
                "directory": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "scaffold_screen",
        "description": "Scaffold a blank Expo Router screen under app/",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "scaffold_game_loop",
        "description": "Scaffold a useGameLoop hook using requestAnimationFrame",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
            },
            "required": ["name"],
        },
    },
]


class Executor(BaseAgent):
    role = "executor"
    system_prompt = SYSTEM_PROMPT

    def __init__(self, cost_tracker: CostTracker | None = None) -> None:
        super().__init__(cost_tracker)

    @property
    def _tools(self) -> list[dict]:
        return TOOLS_OPENAI if config.PROVIDER == "openai" else TOOLS_ANTHROPIC

    def execute(self, plan: TaskPlan, reviewer_feedback: str = "") -> str:
        """
        Implement a TaskPlan. Returns a human-readable summary of what was done.

        Args:
            plan:              Structured plan from Planner.
            reviewer_feedback: Optional critique from a previous Reviewer pass.
        """
        prompt = self._build_prompt(plan, reviewer_feedback)
        return self.call(prompt, tools=self._tools)

    def stream_execute(self, plan: TaskPlan):
        """Stream the Executor's output for live display."""
        prompt = self._build_prompt(plan)
        yield from self.stream(prompt)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_prompt(self, plan: TaskPlan, reviewer_feedback: str = "") -> str:
        files_block = "\n".join(
            f"  - [{t.action.upper()}] {t.file_path}: {t.description}"
            for t in plan.files
        )
        commands_block = (
            "\n".join(f"  - {c}" for c in plan.commands) if plan.commands else "  (none)"
        )

        prompt = f"""\
Feature: {plan.feature_name}

Overview:
{plan.overview}

Files to modify/create:
{files_block}

Commands to run after coding:
{commands_block}

Notes:
{plan.notes or "(none)"}
"""

        if reviewer_feedback:
            prompt += f"""
---
The Reviewer rejected a previous attempt. Here is their feedback — fix every issue:
{reviewer_feedback}
"""
        return prompt
