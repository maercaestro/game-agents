"""
cli.py — OpenClaw user-facing CLI.

Usage:
  python cli.py "Add a score counter to the game board"
  python cli.py --gdd "A claw machine arcade game for iOS"
  python cli.py --cost           # Show cost log summary
  python cli.py --reset-context  # Clear saved session context
"""

from __future__ import annotations

import argparse
import sys
import json
import logging
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text

# Configure logging before importing pipeline modules
logging.basicConfig(level=logging.WARNING)

import config
from pipeline.runner import Pipeline
from pipeline.context import SessionContext, CONTEXT_PATH

console = Console()


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="openclaw",
        description="OpenClaw — multi-agent React Native game builder",
    )
    parser.add_argument(
        "request",
        nargs="?",
        help="What you want to build or fix (e.g. 'Add a score display')",
    )
    parser.add_argument(
        "--gdd",
        metavar="CONCEPT",
        help="Generate a Game Design Document from a free-text concept",
    )
    parser.add_argument(
        "--cost",
        action="store_true",
        help="Show cost log summary for all past sessions",
    )
    parser.add_argument(
        "--reset-context",
        action="store_true",
        help="Clear the saved session context (GDD, milestones, history)",
    )
    parser.add_argument(
        "--provider",
        choices=["openai", "anthropic"],
        help="Override AGENT_PROVIDER from .env",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        default=True,
        help="Show agent-by-agent progress (default: on)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress agent progress logs",
    )

    args = parser.parse_args()

    # Override provider if specified
    if args.provider:
        config.PROVIDER = args.provider
        config.MODELS = config.MODEL_MAP[args.provider]

    verbose = not args.quiet

    # ------------------------------------------------------------------
    # --cost: show log summary
    # ------------------------------------------------------------------
    if args.cost:
        _show_cost_log()
        return

    # ------------------------------------------------------------------
    # --reset-context: wipe saved context
    # ------------------------------------------------------------------
    if args.reset_context:
        if CONTEXT_PATH.exists():
            CONTEXT_PATH.unlink()
            console.print("[green]Session context cleared.[/green]")
        else:
            console.print("[yellow]No context file found.[/yellow]")
        return

    # ------------------------------------------------------------------
    # --gdd: Game Design Document generation
    # ------------------------------------------------------------------
    if args.gdd:
        _run_request(f"GDD: {args.gdd}", verbose)
        return

    # ------------------------------------------------------------------
    # Regular request
    # ------------------------------------------------------------------
    if not args.request:
        # Interactive mode — read from stdin
        if sys.stdin.isatty():
            console.print(Panel(
                "[bold cyan]OpenClaw[/bold cyan] — React Native Game Agent\n"
                "Type your request and press Enter. Ctrl-C to exit.",
                border_style="cyan",
            ))
        try:
            while True:
                request = input("\n> ").strip()
                if request:
                    _run_request(request, verbose)
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Bye![/dim]")
    else:
        _run_request(args.request, verbose)


def _run_request(request: str, verbose: bool) -> None:
    """Run the pipeline for a single request and print the result."""
    console.print(f"\n[bold]Request:[/bold] {request}\n")

    pipeline = Pipeline(verbose=verbose)
    result = pipeline.run(request)

    console.print(Panel(
        Markdown(result),
        title="[bold green]Result[/bold green]",
        border_style="green",
    ))


def _show_cost_log() -> None:
    """Print a summary of the cost_log.jsonl file."""
    log_path = config.COST_LOG_PATH
    if not log_path.exists():
        console.print("[yellow]No cost log found. Run some requests first.[/yellow]")
        return

    records = []
    with open(log_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass

    if not records:
        console.print("[yellow]Cost log is empty.[/yellow]")
        return

    total_usd = sum(r.get("total_cost_usd", 0) for r in records)
    total_in  = sum(r.get("input_tokens", 0)   for r in records)
    total_out = sum(r.get("output_tokens", 0)   for r in records)

    console.print(Panel(
        f"[bold]All-time cost summary[/bold]\n"
        f"  Records   : {len(records)}\n"
        f"  Input     : {total_in:,} tokens\n"
        f"  Output    : {total_out:,} tokens\n"
        f"  Total cost: [bold green]${total_usd:.4f} USD[/bold green]",
        border_style="blue",
    ))


if __name__ == "__main__":
    main()
