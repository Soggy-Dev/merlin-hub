# M.E.R.L.I.N. — Multi-agent Executive Reasoning, Logistics & Intelligence Network

A locally hosted, open-source (**$0/month**) executive auditing, trend-tracking, and intelligence platform built around **The Round Table**—a collaborative frontier-model environment where independent AI models analyze problems, submit finished work, and have their numbers mathematically audited and cross-checked before decisions reach you.

---

## Architecture
```text
                  THE ROUND TABLE (Frontier Models & Repos)
  Claude Desktop / Code (MCP) ──────┐
  ChatGPT Web / Desktop (Action) ───┼──► M.E.R.L.I.N. FastAPI (/api/ingest)
  GitHub Commits (Webhook/Poller) ──┤        │
  Local inbox/ Folder Watcher ──────┘        ▼
                                     1. Unpack ZIPs & parse CSVs (Pandas)
                                     2. Local Vision Triage (Ollama Gemma 4 on GPU — $0)
                                     3. M.E.R.L.I.N. Executive Auditor (Gemini Free Tier — $0)
                                        • Re-runs math in Python sandbox
                                        • Cross-checks Round Table consensus & conflicts
                                        • Tracks multi-run trends in PostgreSQL
                                        • Renders interactive Plotly.js charts
                                        • Suggests next steps → HARD STOP (You decide)
```

---

## Quick Start (Windows 11)
1. Install and open **Docker Desktop** (wait until it says **Engine running**).
2. Extract this repo to `C:\path\to\merlin-hub`, open PowerShell inside it, and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1
   ```
3. *(Optional)* Paste your free **Gemini API key** from [aistudio.google.com](https://aistudio.google.com) into `.env` (or leave blank to run 100% locally on Ollama Gemma 4).
4. Open **[http://localhost:3000](http://localhost:3000)**.

---

## Connecting The Round Table (Automatic Push)

### 1. Claude Desktop & Claude Code (Local MCP Server)
Add the snippet from `mcp_server/claude_desktop_config.example.json` to your Claude config:
- **Claude Desktop (Windows):** `%APPDATA%\Claude\claude_desktop_config.json`
- **Claude Code:** Run `claude mcp add merlin-round-table python C:\path\to\merlin-hub\mcp_server\merlin_mcp.py`

Then add one line to your Claude project instructions:
> *"Whenever you finish a CFD run, report, or deliverable, call `submit_to_merlin` with the title, summary, key metrics, and file/ZIP paths."*

### 2. ChatGPT Web & Desktop (Custom GPT Action + Free Cloudflare Tunnel)
1. Start the built-in free Cloudflare tunnel:
   ```powershell
   docker compose --profile tunnel up -d
   docker compose logs tunnel
   ```
2. Copy the `https://....trycloudflare.com` URL from the logs.
3. In ChatGPT, create a **Custom GPT** → **Actions** → paste `connectors/chatgpt_action_schema.json` with your tunnel URL.
4. Now whenever ChatGPT finishes order analysis, website edits, or wing-section work, it calls `submitToMerlin` automatically.

### 3. Codex CLI / Local Scripts
```powershell
python connectors/push_to_merlin.py --agent CODEX --title "Wing Section B Rebuild" --summary "Updated Rib 4-6" --files wing_b.zip
```

### 4. GitHub Auto-Sync
Add your repos to `.env`:
```env
GITHUB_REPOS=yourusername/aerospace-cfd,yourusername/apparel-store
GITHUB_TOKEN=ghp_optional_for_private_repos
```
M.E.R.L.I.N. automatically ingests new commits and diffs every 60 seconds (or instantly via `POST /api/webhooks/github`).

---

## Contributing
MIT Licensed. See [CONTRIBUTING.md](CONTRIBUTING.md) to help expand parsers, Round Table connectors, and HUD visualizations!

## Audit gating and quota handling

- `MERLIN_AUTO_AUDIT` (default `false`): while off, new submissions are stored as `AUDIT_DEFERRED` and **no LLM is called**. Use **Run audit** on one entry, or set it to `true`.
- Test/smoke entries (`is_test: true`, or a `[TEST]` / `[SMOKE]` / "smoke test" title) and duplicate re-submissions are stored as `AUDIT_SKIPPED` and never audited automatically. Duplicates are archived.
- HTTP 429 / `RESOURCE_EXHAUSTED` and provider 5xx outages become `AUDIT_DEFERRED`, never `DISCREPANCY_FOUND`. At most one short Retry-After wait per model, then the next model in `GEMINI_FALLBACK_MODELS` is tried. `MODEL_DAILY_CAPS` stops a model before its daily limit.
- Fallback models get text-only prompts; images stay stored as artifacts and are listed by name/URL.
- Audit context is the active baseline (**Set as baseline**) plus the immediately preceding run, not the full history.
- `GET /api/audit/status` shows gating and per-model usage. `POST /api/submissions/{id}/audit` runs one audit on demand.
- Backend tests: `docker compose exec backend python -m unittest discover -s tests -v`

## Gemini custom connected app (remote MCP)

The backend serves stateless Streamable HTTP MCP at `POST /mcp` (JSON responses; `GET` returns 405; no SSE or stdio needed).
It is exposed only through the `mcp-gateway` + `tunnel` containers, which forward nothing except `POST /mcp...` and rate-limit it.

| Token (in `.env`) | Scope | URL |
|---|---|---|
| `MERLIN_MCP_GEMINI_TOKEN` | read-only: `list_submissions`, `get_submission`, `get_latest_handoff`, `ack_handoff` (the only write: appends an acknowledgement) | `https://<tunnel-host>/mcp/<token>`, or `POST /mcp` with `Authorization: Bearer <token>` |
| `MERLIN_MCP_TOKEN` | full, adds `submit_to_merlin` (ChatGPT / Claude) | `https://<tunnel-host>/mcp/<token>` |

None of the tools can start an LLM audit. Responses contain hashes, sizes and URIs only; no file bytes and no chart JSON.
The tunnel is a named Cloudflare tunnel: `docker compose --profile tunnel up -d` (token in `CLOUDFLARE_TUNNEL_TOKEN`; its public hostname must point at `http://mcp-gateway:8080`).
For a throwaway ngrok URL instead: `ngrok http 8080` (needs the gateway port published), then use `https://<ngrok-host>/mcp/<token>`.

Register a hand-off (local only, needs `X-Merlin-Secret`):
`curl -X POST localhost:8000/api/handoffs -H "X-Merlin-Secret: $MERLIN_INGEST_SECRET" -H "Content-Type: application/json" -d '{"division":"AEROSPACE","title":"...","commit_sha":"<sha>","manifest_sha256":"<64 hex>","artifacts":[{"name":"a.step","sha256":"<64 hex>","size_bytes":1,"uri":"/uploads/..."}]}'`

Check from a terminal: `curl -X POST <url> -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'`
