"""
base.py — BaseAgent

Shared wrapper for both OpenAI and Anthropic clients.
Handles streaming, retries, and token usage tracking.
"""

from __future__ import annotations

import time
import logging
from typing import Any, Generator

import config
from pipeline.cost_tracker import CostTracker

logger = logging.getLogger(__name__)


class BaseAgent:
    """Abstract base for all agents. Subclasses set self.role and self.system_prompt."""

    role: str = "base"

    def __init__(self, cost_tracker: CostTracker | None = None) -> None:
        self.model = config.MODELS[self.role]
        self.max_tokens = config.TOKEN_BUDGETS[self.role]
        self.cost_tracker = cost_tracker
        self._client = self._build_client()

    # ------------------------------------------------------------------
    # Client factory — same interface regardless of provider
    # ------------------------------------------------------------------

    def _build_client(self) -> Any:
        if config.PROVIDER == "openai":
            from openai import OpenAI
            return OpenAI(api_key=config.OPENAI_API_KEY)
        elif config.PROVIDER == "anthropic":
            from anthropic import Anthropic
            return Anthropic(api_key=config.ANTHROPIC_API_KEY)
        else:
            raise ValueError(f"Unknown provider: {config.PROVIDER!r}")

    # ------------------------------------------------------------------
    # Core call — returns full text; records token usage
    # ------------------------------------------------------------------

    def call(
        self,
        user_message: str,
        tools: list[dict] | None = None,
        max_retries: int = 3,
        system_override: str | None = None,
    ) -> str:
        """Send a message and return the assistant's reply as a string."""
        for attempt in range(1, max_retries + 1):
            try:
                if config.PROVIDER == "openai":
                    return self._call_openai(user_message, tools, system_override)
                else:
                    return self._call_anthropic(user_message, tools, system_override)
            except Exception as exc:
                logger.warning("Attempt %d/%d failed: %s", attempt, max_retries, exc)
                if attempt == max_retries:
                    raise
                time.sleep(2 ** attempt)
        return ""  # unreachable

    def stream(
        self,
        user_message: str,
    ) -> Generator[str, None, None]:
        """Stream the assistant reply token-by-token. Yields text chunks."""
        if config.PROVIDER == "openai":
            yield from self._stream_openai(user_message)
        else:
            yield from self._stream_anthropic(user_message)

    # ------------------------------------------------------------------
    # OpenAI implementation
    # ------------------------------------------------------------------

    def _call_openai(self, user_message: str, tools: list[dict] | None, system_override: str | None = None) -> str:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system", "content": system_override or self.system_prompt},
                {"role": "user",   "content": user_message},
            ],
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        response = self._client.chat.completions.create(**kwargs)

        usage = response.usage
        if self.cost_tracker and usage:
            self.cost_tracker.record(
                agent=self.role,
                model=self.model,
                input_tokens=usage.prompt_tokens,
                output_tokens=usage.completion_tokens,
            )

        # Handle tool calls if present
        message = response.choices[0].message
        if message.tool_calls:
            return self._handle_openai_tool_calls(message, kwargs)

        return message.content or ""

    def _handle_openai_tool_calls(self, message: Any, original_kwargs: dict) -> str:
        """Agentic loop: keep executing tool calls until the model stops requesting them."""
        import json
        from tools.file_tools import read_file, write_file, list_files
        from tools.shell_tools import run_command
        from tools.rn_tools import scaffold_component, scaffold_screen, scaffold_game_loop

        tool_fn_map = {
            "read_file":           read_file,
            "write_file":          write_file,
            "list_files":          list_files,
            "run_command":         run_command,
            "scaffold_component":  scaffold_component,
            "scaffold_screen":     scaffold_screen,
            "scaffold_game_loop":  scaffold_game_loop,
        }

        messages = list(original_kwargs["messages"])
        current_message = message
        max_iterations = 10

        for _ in range(max_iterations):
            # Append assistant message with tool calls
            messages.append({"role": "assistant", "content": None, "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in current_message.tool_calls
            ]})

            # Execute each tool call and append results
            for tc in current_message.tool_calls:
                fn = tool_fn_map.get(tc.function.name)
                if fn is None:
                    result = f"Error: unknown tool {tc.function.name!r}"
                else:
                    try:
                        args = json.loads(tc.function.arguments)
                        result = str(fn(**args))
                    except Exception as exc:
                        result = f"Error calling {tc.function.name}: {exc}"
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

            # Call model again WITH tools so it can request more if needed
            next_kwargs = {**original_kwargs, "messages": messages}
            response = self._client.chat.completions.create(**next_kwargs)
            usage = response.usage
            if self.cost_tracker and usage:
                self.cost_tracker.record(
                    agent=self.role,
                    model=self.model,
                    input_tokens=usage.prompt_tokens,
                    output_tokens=usage.completion_tokens,
                )

            next_message = response.choices[0].message
            if not next_message.tool_calls:
                # Model is done with tools — return final text
                return next_message.content or ""

            # Model wants more tool calls — loop
            current_message = next_message

        # Safety fallback after max iterations
        return response.choices[0].message.content or ""

    def _stream_openai(self, user_message: str) -> Generator[str, None, None]:
        stream = self._client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            stream=True,
            messages=[
                {"role": "system", "content": self.system_prompt},
                {"role": "user",   "content": user_message},
            ],
        )
        for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content:
                yield delta.content

    # ------------------------------------------------------------------
    # Anthropic implementation
    # ------------------------------------------------------------------

    def _call_anthropic(self, user_message: str, tools: list[dict] | None, system_override: str | None = None) -> str:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system_override or self.system_prompt,
            "messages": [{"role": "user", "content": user_message}],
        }
        if tools:
            kwargs["tools"] = tools

        response = self._client.messages.create(**kwargs)

        if self.cost_tracker:
            self.cost_tracker.record(
                agent=self.role,
                model=self.model,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
            )

        # Handle tool use blocks
        for block in response.content:
            if block.type == "tool_use":
                return self._handle_anthropic_tool_use(response, kwargs)

        # Text reply
        for block in response.content:
            if hasattr(block, "text"):
                return block.text
        return ""

    def _handle_anthropic_tool_use(self, response: Any, original_kwargs: dict) -> str:
        """Agentic loop: keep executing tool_use blocks until stop_reason is not tool_use."""
        from tools.file_tools import read_file, write_file, list_files
        from tools.shell_tools import run_command
        from tools.rn_tools import scaffold_component, scaffold_screen, scaffold_game_loop

        tool_fn_map = {
            "read_file":           read_file,
            "write_file":          write_file,
            "list_files":          list_files,
            "run_command":         run_command,
            "scaffold_component":  scaffold_component,
            "scaffold_screen":     scaffold_screen,
            "scaffold_game_loop":  scaffold_game_loop,
        }

        messages = list(original_kwargs["messages"])
        current_response = response
        max_iterations = 10

        for _ in range(max_iterations):
            # Append assistant turn with all content blocks
            messages.append({"role": "assistant", "content": current_response.content})

            # Execute every tool_use block in this turn
            tool_results = []
            for block in current_response.content:
                if block.type != "tool_use":
                    continue
                fn = tool_fn_map.get(block.name)
                if fn is None:
                    result = f"Error: unknown tool {block.name!r}"
                else:
                    try:
                        result = str(fn(**block.input))
                    except Exception as exc:
                        result = f"Error calling {block.name}: {exc}"
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

            messages.append({"role": "user", "content": tool_results})

            # Call model again WITH tools so it can request more if needed
            next_kwargs = {**original_kwargs, "messages": messages}
            next_response = self._client.messages.create(**next_kwargs)
            if self.cost_tracker:
                self.cost_tracker.record(
                    agent=self.role,
                    model=self.model,
                    input_tokens=next_response.usage.input_tokens,
                    output_tokens=next_response.usage.output_tokens,
                )

            if next_response.stop_reason != "tool_use":
                # Model is done with tools — return final text
                for block in next_response.content:
                    if hasattr(block, "text"):
                        return block.text
                return ""

            # Model wants more tool calls — loop
            current_response = next_response

        # Safety fallback after max iterations
        for block in current_response.content:
            if hasattr(block, "text"):
                return block.text
        return ""

    def _stream_anthropic(self, user_message: str) -> Generator[str, None, None]:
        with self._client.messages.stream(
            model=self.model,
            max_tokens=self.max_tokens,
            system=self.system_prompt,
            messages=[{"role": "user", "content": user_message}],
        ) as stream:
            for text in stream.text_stream:
                yield text
