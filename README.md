# Index: Terminal Runtime + MCP Architecture Tool

Desktop application for indexing codebases, visualizing architecture, and running spec-driven architecture chat through a first-class terminal runtime (Codex CLI or Claude Code CLI).

## What Changed

The app now uses a hard-cutover runtime architecture:

- Chat-time architecture reasoning runs through persistent per-project terminal sessions.
- Index-time architecture synthesis runs through the same runtime path.
- Architecture/repo/spec context is provided through an internal read-only MCP bridge.
- Legacy direct Anthropic/LangChain/LangGraph orchestration is removed from active execution paths.

## Runtime Architecture

```
Frontend (Electron + React)
  -> REST + WebSocket
Backend (FastAPI)
  -> Runtime Session Manager (per-project persistent sessions)
  -> Provider Adapter (Codex CLI or Claude Code CLI)
  -> Internal MCP Bridge (/internal/runtime/mcp/{project_id})
  -> GraphStore (SQLite)
```

## Key Behavior

- First run with no default provider: runtime selector modal is shown.
- Provider selection is persisted in `app_settings` in SQLite.
- One runtime session is maintained per project and reused across turns.
- Sessions expire after `RUNTIME_SESSION_IDLE_MINUTES`.
- Runtime mode defaults to read-only planning (`RUNTIME_READ_ONLY=true`).
- Agent dock includes a PTY-backed Terminal tab with live stream, command input, and one-click `Run Codex` / `Run Claude` actions.

## Setup

### 1) Backend

```bash
cd backend
./scripts/setup_env.sh
source .venv/bin/activate
```

If you already have a venv and only want validation, run:

```bash
SKIP_PY_DEPS_INSTALL=1 ./scripts/setup_env.sh
```

### 2) Install at least one runtime CLI

- Codex CLI (`codex`) and/or Claude Code CLI (`claude`) must be installed and authenticated.
- The backend discovers providers from `PATH` (`shutil.which`).

### 3) Frontend

```bash
cd frontend
npm install
npm run dev
```

On first run, select the runtime provider in the in-app modal.
The frontend now includes a native PTY dependency (`node-pty`) for integrated terminal sessions.

## Environment Variables

Defined in `/Users/ryanwilliamson/Development/Projects/Index/backend/.env.example`:

- `DATABASE_PATH`
- `HOST`
- `PORT`
- `RUNTIME_DEFAULT_PROVIDER`
- `RUNTIME_READ_ONLY`
- `RUNTIME_SESSION_IDLE_MINUTES`
- `CODEX_BIN`
- `CLAUDE_BIN`
- `RUNTIME_PERSONA_PATH`

## API Endpoints

### Runtime

- `GET /api/runtime/providers`
- `PUT /api/runtime/default-provider`
- `GET /api/projects/{project_id}/runtime-session`
- `POST /api/projects/{project_id}/runtime-session/reset`

### Chat (unchanged request/response contracts)

- `POST /api/chat/stream/start`
- `POST /api/chat/message`
- `GET /api/projects/{project_id}/chat-history`

### Architecture (unchanged response shape)

- `GET /api/projects/{project_id}/architecture`
- `GET /api/projects/{project_id}/architecture/{node_id}/components`

### Internal MCP Bridge

- `POST /internal/runtime/mcp/{project_id}`

## WebSocket Activity Events

`agent_activity` includes:

- `session_start`
- `persona`
- `mcp_call`
- `mcp_result`
- `drafting`
- `complete`
- `error`

## Runtime MCP Tools

Read-only tools exposed by the internal MCP bridge:

- `architecture_overview`
- `architecture_search`
- `component_lookup`
- `relationship_neighbors`
- `proposal_history`
- `spec_history`
- `repo_read_file`
- `repo_search`

Safety controls:

- File access restricted to project root.
- Traversal attempts are blocked.
- Read/search output is capped.
- No mutating MCP tools are exposed.

## Electron Terminal Integration

- The app exposes terminal lifecycle over secure preload IPC:
  - `terminal-create-session`
  - `terminal-write`
  - `terminal-kill-session`
  - `terminal-get-session`
- Streaming terminal events are forwarded to renderer:
  - `terminal:data`
  - `terminal:exit`
  - `terminal:error`

Troubleshooting:

- If terminal session creation fails with `posix_spawnp failed`, restart the frontend so the runtime permission fix is applied.
- If needed manually: `chmod +x frontend/node_modules/node-pty/prebuilds/darwin-arm64/spawn-helper`
- If native module ABI mismatch occurs: `cd frontend && npx electron-rebuild -f -w node-pty`

## Stable Playwright Smoke

To run a repeatable Electron terminal smoke flow (open app -> Terminal tab -> Start Shell -> Run Codex -> Run Claude):

```bash
cd frontend
npm run smoke:terminal:fresh
```

This harness is implemented in `/Users/ryanwilliamson/Development/Projects/Index/frontend/electron_terminal_smoke.mjs` and writes artifacts to:

- `/Users/ryanwilliamson/Development/Projects/Index/output/playwright/live-smoke/electron_terminal_smoke_results.json`
- `/Users/ryanwilliamson/Development/Projects/Index/output/playwright/live-smoke/electron_terminal_after_commands.png`
- `/Users/ryanwilliamson/Development/Projects/Index/output/playwright/live-smoke/terminal_buffer_tail.txt`

Notes:

- Renderer dev server is pinned to `http://127.0.0.1:5173/` via `frontend/electron.vite.config.ts`.
- The smoke run sets `ELECTRON_DISABLE_DEVTOOLS=1` so Playwright always targets the app window (not DevTools).

## Verification

Backend tests:

```bash
backend/.venv/bin/python -m pytest -q tests/backend
```

Frontend tests:

```bash
npm --prefix frontend run test
```

## License

MIT
