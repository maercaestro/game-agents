# OpenClaw — Multi-Agent React Native Game Builder

A 4-agent system (Orchestrator → Planner → Executor → Reviewer) that builds React Native mobile games.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Fill in OPENAI_API_KEY and RN_PROJECT_DIR in .env
```

## Usage

```bash
# Build a feature
python cli.py "Add a score counter to the game board"

# Generate a Game Design Document
python cli.py --gdd "A claw machine arcade game for iOS with power-ups"

# Interactive mode
python cli.py

# Show cost log
python cli.py --cost

# Switch to Anthropic Claude models
AGENT_PROVIDER=anthropic python cli.py "Add a pause menu"
```

## Architecture

```
User → Orchestrator (routes) → Planner (structured plan)
                                     ↓
                               Executor (writes code, runs tools)
                                     ↓
                               Reviewer (approves or loops back)
```

| Agent | Default Model | Role |
|-------|--------------|------|
| Orchestrator | gpt-4o-mini | Intent parsing, routing |
| Planner | gpt-4o | Task decomposition, GDD generation |
| Executor | gpt-4o | Code writing with file/shell tools |
| Reviewer | gpt-4o-mini | QA, retry loop |

Switch all models to Claude by setting `AGENT_PROVIDER=anthropic` in `.env`.

## Project Structure

```
game-agents/
├── agents/          # BaseAgent + 4 specialized agents
├── tools/           # File, shell, and RN scaffolding tools
├── pipeline/        # Runner, context blackboard, cost tracker
├── docs/            # Agent-generated GDD and artifacts
├── cli.py           # Entry point
└── config.py        # Model selection, paths, budgets
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | — | OpenAI API key |
| `ANTHROPIC_API_KEY` | — | Anthropic API key |
| `AGENT_PROVIDER` | `openai` | `openai` or `anthropic` |
| `RN_PROJECT_DIR` | `./rn_project` | Path to your Expo project |
