"""
telegram_bot.py — Telegram front-end for OpenClaw.

Each message from an authorised user is fed directly into Pipeline.run().
Long responses are split into chunks so Telegram's 4096-char limit is respected.

Run:
  python telegram_bot.py

Required .env vars:
  TELEGRAM_BOT_TOKEN=...
  TELEGRAM_ALLOWED_USERS=123456789,987654321   (optional; empty = allow anyone)
"""

from __future__ import annotations

import asyncio
import logging
import textwrap
from typing import Any

from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import config
from pipeline.runner import Pipeline
from pipeline.context import SessionContext
from pipeline.cost_tracker import CostTracker

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Telegram hard limit per message
_TG_MAX_CHARS = 4_096

# One pipeline + context per chat_id so each conversation is isolated
_pipelines: dict[int, Pipeline] = {}


# ---------------------------------------------------------------------------
# Auth helper
# ---------------------------------------------------------------------------

def _is_allowed(user_id: int) -> bool:
    if not config.TELEGRAM_ALLOWED_USERS:
        return True  # open to anyone if no allowlist configured
    return user_id in config.TELEGRAM_ALLOWED_USERS


# ---------------------------------------------------------------------------
# Send helpers
# ---------------------------------------------------------------------------

async def _send_chunks(update: Update, text: str) -> None:
    """Split long text into ≤4096-char chunks and send each as a message."""
    # Try Markdown first; fall back to plain text if Telegram rejects it
    for chunk in textwrap.wrap(text, _TG_MAX_CHARS, replace_whitespace=False, break_long_words=False):
        try:
            await update.message.reply_text(chunk, parse_mode=ParseMode.MARKDOWN)
        except Exception:
            await update.message.reply_text(chunk)


def _get_pipeline(chat_id: int) -> Pipeline:
    """Return (or create) the Pipeline for this chat."""
    if chat_id not in _pipelines:
        context      = SessionContext.load()
        cost_tracker = CostTracker(session_id=str(chat_id))
        _pipelines[chat_id] = Pipeline(
            context=context,
            cost_tracker=cost_tracker,
            verbose=False,        # no stdout noise; Telegram is the output
        )
    return _pipelines[chat_id]


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not _is_allowed(user.id):
        await update.message.reply_text("Sorry, you're not authorised to use this bot.")
        return
    await update.message.reply_text(
        f"Hey {user.first_name}! I'm *OpenClaw* — your React Native game-building agent.\n\n"
        "Just tell me what to build:\n"
        "  • `Add a score counter to the game board`\n"
        "  • `Fix the bug where the claw resets too early`\n\n"
        "Commands:\n"
        "  /gdd <concept> — Generate a Game Design Document\n"
        "  /cost — Show token usage & cost for this session\n"
        "  /reset — Clear session context\n"
        "  /cancel — Cancel a running task",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_gdd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return
    concept = " ".join(context.args or [])
    if not concept:
        await update.message.reply_text("Usage: /gdd <game concept>")
        return
    await _run_pipeline(update, context, f"GDD: {concept}")


async def cmd_cost(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return
    pipeline = _get_pipeline(update.effective_chat.id)
    summary  = pipeline.cost_tracker.summary()
    await _send_chunks(update, f"```\n{summary}\n```")


async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return
    chat_id = update.effective_chat.id
    _pipelines.pop(chat_id, None)
    from pipeline.context import CONTEXT_PATH
    if CONTEXT_PATH.exists():
        CONTEXT_PATH.unlink()
    await update.message.reply_text("Session context cleared. Starting fresh.")


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("No task is currently running.")


# ---------------------------------------------------------------------------
# Message handler — main entry point
# ---------------------------------------------------------------------------

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        await update.message.reply_text("Sorry, you're not authorised.")
        return

    user_text = update.message.text.strip()
    if not user_text:
        return

    await _run_pipeline(update, context, user_text)


async def _run_pipeline(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    request: str,
) -> None:
    """Run Pipeline.run() in a thread and stream the result back."""
    chat_id  = update.effective_chat.id
    pipeline = _get_pipeline(chat_id)

    # Show typing indicator while the agents work
    await update.message.chat.send_action(ChatAction.TYPING)

    thinking_msg = await update.message.reply_text("_Thinking..._", parse_mode=ParseMode.MARKDOWN)

    try:
        # Pipeline is synchronous — run it in a thread pool so we don't block the event loop
        loop   = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, pipeline.run, request)
    except Exception as exc:
        logger.exception("Pipeline error for chat %s", chat_id)
        await thinking_msg.delete()
        await update.message.reply_text(f"An error occurred:\n`{exc}`", parse_mode=ParseMode.MARKDOWN)
        return

    await thinking_msg.delete()
    await _send_chunks(update, result)


# ---------------------------------------------------------------------------
# Bot startup
# ---------------------------------------------------------------------------

def main() -> None:
    token = config.TELEGRAM_BOT_TOKEN
    if not token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN is not set. Add it to your .env file."
        )

    app = (
        Application.builder()
        .token(token)
        .build()
    )

    app.add_handler(CommandHandler("start",  cmd_start))
    app.add_handler(CommandHandler("gdd",    cmd_gdd))
    app.add_handler(CommandHandler("cost",   cmd_cost))
    app.add_handler(CommandHandler("reset",  cmd_reset))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("OpenClaw Telegram bot starting (provider=%s)...", config.PROVIDER)
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
