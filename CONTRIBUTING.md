# Contributing to M.E.R.L.I.N.

Thanks for helping build **M.E.R.L.I.N.** (*Multi-agent Executive Reasoning, Logistics and Intelligence Network*) and **The Round Table**—an open-source, $0/month local AI executive command network!

## Architecture Principles
1. **Human-in-the-Loop (No Runaway Loops):** M.E.R.L.I.N. ingests finished deliverables from The Round Table, verifies numbers mathematically, surfaces consensus & contradictions, tracks trends, and recommends next steps—it never autonomously re-prompts external agents.
2. **$0 Default Stack:** Core routing & vision triage run locally via Ollama (`gemma4:e2b`); executive auditing & interactive charting run on Google AI Studio's free Gemini tier (or 100% local Ollama if no key is set).
3. **Push-First Ingestion:** Frontier models at **The Round Table** (Claude Desktop/Code via MCP, ChatGPT via Custom GPT Action, Codex CLI, GitHub commits) push finished artifacts into `/api/ingest`.

## Great Places to Contribute
- **New Parsers (`backend/unpacker.py`):** Add native support for OpenFOAM logs, STL/STEP CAD metadata, Shopify CSV templates, or Excel workbooks.
- **New Round Table Connectors (`connectors/` & `mcp_server/`):** Add bridges for Notion, Linear, Slack, Discord, or local CAD/CFD pipelines.
- **Dashboard Widgets (`frontend/`):** Multi-run overlay selectors, side-by-side CFD image diff sliders, or voice briefings (Faster-Whisper + Kokoro TTS).

## Local Dev
```bash
docker compose up --build
```
Open a PR against `main` with a clear description of what you added or fixed.
