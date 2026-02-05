# Architecture Design Tool

A desktop application for visualizing codebase architecture and collaborating with an AI agent to design system changes.

## Current Status: Phase 4 Complete ✓

### What's Working

**Frontend (Electron + React):**
- ✓ Electron app with automatic backend startup
- ✓ Graph visualization with react-flow
- ✓ Nodes colored by subsystem
- ✓ Interactive graph (zoom, pan, click)
- ✓ Side panel with filters (subsystem, layer)
- ✓ Detail panel showing component info
- ✓ Real-time progress updates via WebSocket
- ✓ Project selection dialog
- ✓ Dark theme UI with TailwindCSS

**Backend (Python + FastAPI):**
- ✓ FastAPI server with CORS configured
- ✓ SQLite database schema (10 tables)
- ✓ WebSocket manager for real-time updates
- ✓ Complete REST API endpoints
- ✓ Pydantic models for type safety
- ✓ GraphStore for database operations
- ✓ **AST-based code indexer** - Extracts classes, functions, relationships
- ✓ **Semantic analyzer** - Uses Claude API to identify subsystems, layers, patterns
- ✓ Progress tracking via WebSocket

**Indexing Capabilities:**
- ✓ Parses Python files with AST
- ✓ Extracts components: modules, classes, functions/methods
- ✓ Detects relationships: imports, contains, inheritance
- ✓ Captures code snippets for context
- ✓ Tracks function calls and parameters

**Semantic Analysis (Claude API):**
- ✓ Identifies subsystems and their responsibilities
- ✓ Identifies architectural layers (API, Service, Data)
- ✓ Detects data flows between subsystems
- ✓ Identifies architectural patterns (MVC, Repository, etc.)
- ✓ Flags architectural concerns
- ✓ Enriches components with subsystem/layer tags

### Quick Start

#### Option 1: Run the Full App (Recommended)

```bash
# 1. Setup backend
cd backend
uv venv
source .venv/bin/activate
uv pip install -r requirements.txt

# 2. Configure API key (optional but recommended)
cp .env.example .env
# Edit .env and add: ANTHROPIC_API_KEY=your_key_here

# 3. Run frontend (automatically starts backend)
cd ../frontend
npm install
npm run dev
```

The Electron app will launch and automatically start the backend server!

#### Option 2: Run Backend Standalone (for testing)

```bash
cd backend
source .venv/bin/activate
python main.py
# Server runs at http://127.0.0.1:8000

# Test
curl http://127.0.0.1:8000/health
python test_indexer.py
```

**Note:** Semantic analysis requires `ANTHROPIC_API_KEY` in `.env`. Without it, the tool still works but skips semantic analysis.

## Testing

### Backend
```bash
pytest
```

### Frontend
```bash
cd frontend
npm test
```

## Architecture Overview

```
┌─────────────────────────────────────────────────┐
│           Frontend (Electron + React)           │
│  ┌───────────────────────────────────────────┐  │
│  │  Graph Visualization (react-flow)         │  │
│  │  Chat Interface                           │  │
│  │  Proposal Viewer                          │  │
│  └───────────────────────────────────────────┘  │
└─────────────────┬───────────────────────────────┘
                  │ REST API + WebSocket
┌─────────────────▼───────────────────────────────┐
│          Backend (FastAPI + Python)             │
│  ┌───────────────────────────────────────────┐  │
│  │  Indexer (AST parsing)                    │  │
│  │  Semantic Analyzer (Claude API)           │  │
│  │  Architecture Agent (Claude API)          │  │
│  │  Proposal Validator                       │  │
│  │  Spec Generator (Claude API)              │  │
│  └───────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────┐  │
│  │  GraphStore (SQLite)                      │  │
│  └───────────────────────────────────────────┘  │
└─────────────────────────────────────────────────┘
```

## Technology Stack

### Backend
- **Framework:** FastAPI 0.115+
- **Python:** 3.10+ (tested with 3.13)
- **Database:** SQLite3
- **AI:** Anthropic Claude API (claude-sonnet-4-20250514)
- **Package Manager:** UV (fast dependency management)

### Frontend (Coming in Phase 4)
- **Framework:** Electron 28+
- **UI:** React 18+ with TypeScript
- **State:** Zustand
- **Graph:** react-flow
- **Styling:** TailwindCSS

## API Endpoints

### Core Endpoints
- `GET /health` - Health check
- `WS /ws/{project_id}` - WebSocket connection

### Projects
- `POST /api/projects` - Index a new project
- `GET /api/projects/{id}` - Get project details
- `GET /api/projects/{id}/graph` - Get graph with filters
- `GET /api/projects/{id}/system-metadata` - Get semantic analysis

### Components
- `GET /api/components/{id}` - Get component details
- `GET /api/components/{id}/relationships` - Get relationships

### Chat
- `POST /api/chat/message` - Send message to agent

### Proposals
- `POST /api/proposals` - Create and validate proposal
- `GET /api/proposals/{id}` - Get proposal
- `POST /api/proposals/{id}/apply` - Apply proposal
- `POST /api/proposals/{id}/reject` - Reject proposal

### Snapshots
- `GET /api/projects/{id}/snapshots` - List snapshots
- `POST /api/snapshots/{id}/restore` - Restore snapshot

### Specs
- `POST /api/specs/generate` - Generate spec
- `GET /api/specs` - List specs
- `GET /api/specs/{id}` - Get spec

## Database Schema

### Components Table
Stores code components (classes, functions, modules)
- Subsystem and layer classification
- Code snippets for context
- File path and line number

### Relationships Table
Stores relationships between components
- Types: imports, calls, inherits, uses
- Metadata for additional context

### System Metadata Table
Stores semantic analysis results
- Identified subsystems
- Architectural layers
- Data flows and patterns
- Architectural concerns

## Next Steps: Phase 5 - Architecture Agent

**Implement the AI Agent for Proposing Changes:**
1. Build agent service with Claude API
2. Create system prompt with architectural context
3. Generate architectural change proposals
4. Extract and parse proposal JSON
5. Integrate chat interface in frontend

The frontend is ready with a beautiful graph visualization!

## Development Notes

### Why UV?
Using UV for dependency management because it's:
- **Fast:** 10-100x faster than pip
- **Reliable:** Better dependency resolution
- **Compatible:** Drop-in replacement for pip

### Database Location
SQLite database is stored at: `~/.arch/global.db`

This allows multiple projects to be indexed and managed from a single database.

### WebSocket Events
The backend sends real-time updates via WebSocket:
- `indexing_progress` - Progress during indexing (0-100%)
- `indexing_complete` - When indexing finishes
- `analysis_progress` - Progress during semantic analysis
- `proposal_applied` - When a proposal is applied

## Implementation Progress

This project follows a phased implementation approach:
- ✅ Phase 1: Foundation (FastAPI, Database, WebSocket, REST API)
- ✅ Phase 2: Indexing System (AST parsing, component extraction)
- ✅ Phase 3: Semantic Analysis (Claude API integration, subsystem identification)
- ✅ Phase 4: Frontend Visualization (Electron + React + Graph visualization)
- ⏭️ Phase 5: Architecture Agent (next - AI-powered proposal generation)
- 📋 Phase 6: Proposal System (validation, application)
- 📋 Phase 7: Snapshots & Validation
- 📋 Phase 8: Spec Generation
- 📋 Phase 9: Testing & Polish

## License

MIT
