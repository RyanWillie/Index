# Architecture Design Tool - Version 1 Specification
## V3.0 - With Relational Semantic Analysis

## Overview
A desktop application with a separated Python backend that helps developers visualize their codebase architecture and collaborate with an AI agent to design system changes before implementation. Features system-level semantic understanding that identifies subsystems, layers, relationships, and architectural patterns.

## Core Innovation: Relational Semantic Analysis

Unlike traditional code analysis tools that understand components in isolation, this tool analyzes the **entire system** to extract:
- **Subsystems** and their boundaries
- **Architectural layers** and their relationships  
- **Semantic relationships** between components (not just imports)
- **Data flows** through the system
- **Design patterns** in use
- **Architectural concerns** and violations

This enables the architecture agent to reason about changes at a system level, not just individual components.

## System Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────┐
│           Desktop Application (Electron)                 │
│              Pure Presentation Layer                     │
│                                                          │
│  ┌──────────────┬────────────────┬─────────────────┐   │
│  │   Graph      │   Agent Chat   │   Spec          │   │
│  │   Visualizer │   Interface    │   Viewer        │   │
│  └──────────────┴────────────────┴─────────────────┘   │
└────────────────────────┬────────────────────────────────┘
                         │
                    HTTP + WebSocket
                    localhost:8000
                         │
                         ↓
┌─────────────────────────────────────────────────────────┐
│              Python Backend (FastAPI)                    │
│               Standalone Service                         │
│                                                          │
│  ┌──────────────┬────────────────┬─────────────────┐   │
│  │   Indexer    │   Relational   │   Architecture  │   │
│  │   Service    │   Semantic     │   Agent         │   │
│  │              │   Analyzer     │                 │   │
│  └──────────────┴────────────────┴─────────────────┘   │
│  ┌──────────────┬────────────────┬─────────────────┐   │
│  │   Graph      │   Proposal     │   Spec          │   │
│  │   Service    │   Validator    │   Generator     │   │
│  └──────────────┴────────────────┴─────────────────┘   │
└────────────────────────┬────────────────────────────────┘
                         │
                         ↓
┌─────────────────────────────────────────────────────────┐
│                    Data Layer                            │
│  .arch/                                                  │
│  ├── graph.db          (SQLite with system metadata)    │
│  ├── index/            (AST cache)                      │
│  └── specs/            (JSON specs)                     │
└─────────────────────────────────────────────────────────┘
```

## Detailed Component Specifications

### Backend Components

#### 1. FastAPI Application

**File:** `backend/main.py`

```python
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from api.routes import router
from api.websocket import websocket_manager
from database.connection import init_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    yield
    # Shutdown
    # Cleanup if needed

app = FastAPI(
    title="Architecture Tool Backend",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket_manager.connect(websocket)

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "1.0.0"}
```

#### 2. REST API Routes

**File:** `backend/api/routes.py`

```python
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import List, Optional
from models.requests import IndexProjectRequest, ChatMessageRequest
from models.responses import ProjectResponse, GraphResponse, ProposalResponse
from services.indexer import IndexerService
from services.graph_service import GraphService
from services.agent_service import AgentService
from services.spec_generator import SpecGenerator
from services.proposal_validator import ProposalValidator

router = APIRouter()

# Projects
@router.post("/projects", response_model=ProjectResponse)
async def index_project(
    request: IndexProjectRequest,
    background_tasks: BackgroundTasks
):
    """Index a new Python project"""
    indexer = IndexerService()
    project_id = await indexer.create_project(request.path)
    
    # Run indexing in background
    background_tasks.add_task(
        indexer.index_project,
        project_id,
        request.path
    )
    
    return {
        "project_id": project_id,
        "status": "indexing",
        "path": request.path
    }

@router.get("/projects/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str):
    """Get project details including system metadata"""
    graph_service = GraphService()
    project = await graph_service.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project

@router.get("/projects/{project_id}/graph", response_model=GraphResponse)
async def get_graph(
    project_id: str,
    filter_type: Optional[str] = None,
    filter_subsystem: Optional[str] = None,
    filter_layer: Optional[str] = None
):
    """Get complete project graph with optional filtering"""
    graph_service = GraphService()
    graph = await graph_service.get_graph(
        project_id,
        filter_type=filter_type,
        filter_subsystem=filter_subsystem,
        filter_layer=filter_layer
    )
    return graph

@router.get("/projects/{project_id}/system-metadata")
async def get_system_metadata(project_id: str):
    """Get system-level architectural analysis"""
    graph_service = GraphService()
    metadata = await graph_service.get_system_metadata(project_id)
    if not metadata:
        raise HTTPException(status_code=404, detail="System metadata not found")
    return metadata

# Components
@router.get("/components/{component_id}")
async def get_component(component_id: str):
    """Get detailed component information"""
    graph_service = GraphService()
    component = await graph_service.get_component(component_id)
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")
    return component

@router.get("/components/{component_id}/relationships")
async def get_relationships(component_id: str):
    """Get all relationships for a component"""
    graph_service = GraphService()
    relationships = await graph_service.get_relationships(component_id)
    return relationships

# Chat
@router.post("/chat/message")
async def send_message(request: ChatMessageRequest):
    """Send message to architecture agent"""
    agent = AgentService()
    response = await agent.process_message(
        message=request.message,
        project_id=request.project_id,
        conversation_history=request.history
    )
    return response

# Proposals
@router.post("/proposals", response_model=ProposalResponse)
async def create_proposal(request: dict):
    """Create and validate architectural proposal"""
    validator = ProposalValidator()
    
    # Validate proposal
    validation = await validator.validate_proposal(request)
    
    if not validation["valid"]:
        return {
            "proposal": request,
            "validation": validation,
            "status": "invalid"
        }
    
    # Store proposal
    graph_service = GraphService()
    proposal_id = await graph_service.create_proposal(request)
    
    return {
        "proposal_id": proposal_id,
        "proposal": request,
        "validation": validation,
        "status": "valid"
    }

@router.get("/proposals/{proposal_id}")
async def get_proposal(proposal_id: str):
    """Get proposal details"""
    graph_service = GraphService()
    proposal = await graph_service.get_proposal(proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    return proposal

@router.post("/proposals/{proposal_id}/apply")
async def apply_proposal(proposal_id: str):
    """Apply proposal to architecture"""
    graph_service = GraphService()
    
    # Create snapshot before applying
    snapshot_id = await graph_service.create_snapshot(
        proposal_id,
        f"before_proposal_{proposal_id}"
    )
    
    # Apply proposal
    result = await graph_service.apply_proposal(proposal_id)
    result["snapshot_id"] = snapshot_id
    
    return result

@router.post("/proposals/{proposal_id}/reject")
async def reject_proposal(proposal_id: str):
    """Reject proposal"""
    graph_service = GraphService()
    await graph_service.update_proposal(proposal_id, {"status": "rejected"})
    return {"success": True}

# Snapshots
@router.get("/projects/{project_id}/snapshots")
async def list_snapshots(project_id: str):
    """List all snapshots for project"""
    graph_service = GraphService()
    snapshots = await graph_service.list_snapshots(project_id)
    return snapshots

@router.post("/snapshots/{snapshot_id}/restore")
async def restore_snapshot(snapshot_id: str):
    """Restore architecture to snapshot"""
    graph_service = GraphService()
    result = await graph_service.restore_snapshot(snapshot_id)
    return result

# Specs
@router.post("/specs/generate")
async def generate_spec(proposal_id: str):
    """Generate implementation spec from proposal"""
    spec_gen = SpecGenerator()
    spec = await spec_gen.generate(proposal_id)
    return spec

@router.get("/specs")
async def list_specs(project_id: str):
    """List all specs for project"""
    spec_gen = SpecGenerator()
    specs = await spec_gen.list_specs(project_id)
    return specs

@router.get("/specs/{spec_id}")
async def get_spec(spec_id: str):
    """Get spec details"""
    spec_gen = SpecGenerator()
    spec = await spec_gen.get_spec(spec_id)
    if not spec:
        raise HTTPException(status_code=404, detail="Spec not found")
    return spec
```

#### 3. WebSocket Manager

**File:** `backend/api/websocket.py`

```python
from fastapi import WebSocket
from typing import Set, Dict
import json
import asyncio

class WebSocketManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.connection_metadata: Dict[WebSocket, dict] = {}
    
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        self.connection_metadata[websocket] = {
            "connected_at": asyncio.get_event_loop().time(),
            "last_event": None
        }
        
        try:
            while True:
                data = await websocket.receive_text()
                await self.handle_message(websocket, data)
        except Exception as e:
            self.active_connections.remove(websocket)
            if websocket in self.connection_metadata:
                del self.connection_metadata[websocket]
    
    async def handle_message(self, websocket: WebSocket, message: str):
        """Handle incoming WebSocket messages"""
        try:
            data = json.loads(message)
            
            if data.get("type") == "ping":
                await self.send_to_client(websocket, "pong", {})
            elif data.get("type") == "subscribe":
                # Handle subscription to specific events
                pass
                
        except json.JSONDecodeError:
            await self.send_to_client(websocket, "error", {
                "message": "Invalid JSON"
            })
    
    async def broadcast(self, event_type: str, data: dict):
        """Broadcast event to all connected clients"""
        message = json.dumps({
            "type": event_type,
            "data": data,
            "timestamp": asyncio.get_event_loop().time()
        })
        
        dead_connections = set()
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
                self.connection_metadata[connection]["last_event"] = event_type
            except:
                dead_connections.add(connection)
        
        # Clean up dead connections
        self.active_connections -= dead_connections
        for conn in dead_connections:
            if conn in self.connection_metadata:
                del self.connection_metadata[conn]
    
    async def send_to_client(self, websocket: WebSocket, event_type: str, data: dict):
        """Send event to specific client"""
        message = json.dumps({
            "type": event_type,
            "data": data,
            "timestamp": asyncio.get_event_loop().time()
        })
        try:
            await websocket.send_text(message)
        except:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
            if websocket in self.connection_metadata:
                del self.connection_metadata[websocket]

websocket_manager = WebSocketManager()
```

#### 4. Indexer Service

**File:** `backend/services/indexer.py`

```python
import ast
import os
import uuid
from pathlib import Path
from typing import List, Dict
import hashlib
import asyncio

from database.graph_store import GraphStore
from services.semantic_analyzer import SemanticAnalyzer
from api.websocket import websocket_manager

class IndexerService:
    def __init__(self):
        self.graph_store = GraphStore()
        self.semantic_analyzer = SemanticAnalyzer()
    
    async def create_project(self, path: str) -> str:
        """Create new project entry"""
        project_id = str(uuid.uuid4())
        await self.graph_store.create_project(project_id, path)
        return project_id
    
    async def index_project(self, project_id: str, path: str):
        """Index entire Python project with relational semantic analysis"""
        
        await websocket_manager.broadcast("indexing.started", {
            "project_id": project_id,
            "phase": "structural"
        })
        
        # Phase 1: Structural analysis (AST parsing)
        python_files = self._find_python_files(path)
        total_files = len(python_files)
        
        for idx, file_path in enumerate(python_files):
            try:
                await self._index_file(project_id, file_path, path)
                
                # Send progress update
                progress = (idx + 1) / total_files * 50  # First 50%
                await websocket_manager.broadcast("indexing.progress", {
                    "project_id": project_id,
                    "phase": "structural",
                    "progress": progress,
                    "current_file": str(file_path)
                })
            except Exception as e:
                await self.graph_store.log_error(
                    project_id,
                    str(file_path),
                    f"Parse error: {str(e)}"
                )
        
        await websocket_manager.broadcast("indexing.phase_complete", {
            "project_id": project_id,
            "phase": "structural"
        })
        
        # Phase 2: System-level semantic analysis
        await websocket_manager.broadcast("indexing.started", {
            "project_id": project_id,
            "phase": "semantic"
        })
        
        await self.semantic_analyzer.analyze_system(
            project_id,
            progress_callback=lambda p: websocket_manager.broadcast(
                "indexing.progress",
                {
                    "project_id": project_id,
                    "phase": "semantic",
                    "progress": 50 + (p * 50)  # Second 50%
                }
            )
        )
        
        await websocket_manager.broadcast("indexing.phase_complete", {
            "project_id": project_id,
            "phase": "semantic"
        })
        
        # Mark project as complete
        await self.graph_store.update_project(project_id, {
            "status": "indexed"
        })
        
        await websocket_manager.broadcast("indexing.complete", {
            "project_id": project_id
        })
    
    def _find_python_files(self, path: str) -> List[Path]:
        """Find all .py files in directory"""
        root = Path(path)
        python_files = []
        
        # Directories to skip
        skip_dirs = {'.venv', 'venv', '__pycache__', '.git', 'node_modules', 
                    '.tox', '.eggs', 'build', 'dist', '.pytest_cache'}
        
        for file in root.rglob("*.py"):
            # Skip if in excluded directory
            if any(part in skip_dirs for part in file.parts):
                continue
            python_files.append(file)
        
        return python_files
    
    async def _index_file(self, project_id: str, file_path: Path, project_root: str):
        """Index a single Python file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                source = f.read()
        except UnicodeDecodeError:
            # Skip binary files
            return
        except Exception as e:
            raise Exception(f"Error reading file: {e}")
        
        try:
            tree = ast.parse(source)
        except SyntaxError as e:
            raise Exception(f"Syntax error: {e}")
        
        # Extract components
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                await self._index_class(project_id, node, file_path, project_root, source)
            elif isinstance(node, ast.FunctionDef):
                if not self._is_method(node, tree):
                    await self._index_function(project_id, node, file_path, project_root, source)
        
        # Extract imports for relationships
        await self._index_imports(project_id, tree, file_path, project_root)
    
    async def _index_class(self, project_id: str, node: ast.ClassDef, 
                          file_path: Path, project_root: str, source: str):
        """Index a class definition"""
        component_id = self._generate_component_id(file_path, node.name)
        
        # Get code snippet
        code_snippet = ast.get_source_segment(source, node)
        
        # Extract methods
        methods = [m.name for m in node.body if isinstance(m, ast.FunctionDef)]
        
        # Extract base classes
        bases = [self._get_name(base) for base in node.bases]
        
        component = {
            "id": component_id,
            "project_id": project_id,
            "type": "class",
            "name": node.name,
            "file_path": str(file_path.relative_to(project_root)),
            "line_number": node.lineno,
            "code_snippet": code_snippet[:500] if code_snippet else "",
            "metadata": {
                "methods": methods,
                "bases": bases,
                "method_count": len(methods)
            }
        }
        
        await self.graph_store.create_component(component)
        
        # Create inheritance relationships
        for base in bases:
            await self._create_relationship(
                component_id,
                base,
                "inherits",
                project_id
            )
    
    async def _index_function(self, project_id: str, node: ast.FunctionDef,
                             file_path: Path, project_root: str, source: str):
        """Index a function definition"""
        component_id = self._generate_component_id(file_path, node.name)
        
        code_snippet = ast.get_source_segment(source, node)
        
        # Extract parameters
        params = [arg.arg for arg in node.args.args]
        
        component = {
            "id": component_id,
            "project_id": project_id,
            "type": "function",
            "name": node.name,
            "file_path": str(file_path.relative_to(project_root)),
            "line_number": node.lineno,
            "code_snippet": code_snippet[:500] if code_snippet else "",
            "metadata": {
                "parameters": params
            }
        }
        
        await self.graph_store.create_component(component)
    
    async def _index_imports(self, project_id: str, tree: ast.AST,
                            file_path: Path, project_root: str):
        """Index import statements to create relationships"""
        module_id = self._generate_component_id(file_path, file_path.stem)
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    await self._create_relationship(
                        module_id,
                        alias.name,
                        "imports",
                        project_id
                    )
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    await self._create_relationship(
                        module_id,
                        node.module,
                        "imports",
                        project_id
                    )
    
    def _generate_component_id(self, file_path: Path, name: str) -> str:
        """Generate unique component ID"""
        key = f"{file_path}::{name}"
        return hashlib.md5(key.encode()).hexdigest()[:16]
    
    def _is_method(self, node: ast.FunctionDef, tree: ast.AST) -> bool:
        """Check if function is a method inside a class"""
        for parent in ast.walk(tree):
            if isinstance(parent, ast.ClassDef):
                if node in parent.body:
                    return True
        return False
    
    def _get_name(self, node) -> str:
        """Extract name from AST node"""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_name(node.value)}.{node.attr}"
        return ""
    
    async def _create_relationship(self, source_id: str, target_name: str,
                                   rel_type: str, project_id: str):
        """Create relationship between components"""
        # Try to resolve target by name
        target = await self.graph_store.find_component_by_name(
            project_id, target_name
        )
        
        if target:
            await self.graph_store.create_relationship(
                source_id,
                target["id"],
                rel_type
            )
```

#### 5. Relational Semantic Analyzer (NEW)

**File:** `backend/services/semantic_analyzer.py`

```python
from anthropic import Anthropic
import os
import json
from typing import List, Dict, Callable
import asyncio

from database.graph_store import GraphStore

class SemanticAnalyzer:
    def __init__(self):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.graph_store = GraphStore()
    
    async def analyze_system(self, project_id: str, progress_callback: Callable = None):
        """Analyze entire system to understand relationships and architecture"""
        
        # 1. Get structural graph
        components = await self.graph_store.get_all_components(project_id)
        relationships = await self.graph_store.get_all_relationships(project_id)
        
        if progress_callback:
            await progress_callback(0.1)
        
        # 2. Build context for LLM (group and summarize)
        system_context = self._build_system_context(components, relationships)
        
        if progress_callback:
            await progress_callback(0.2)
        
        # 3. Analyze system architecture with LLM
        system_analysis = await self._analyze_system_architecture(system_context)
        
        if progress_callback:
            await progress_callback(0.7)
        
        # 4. Store system-level insights
        await self._store_system_analysis(project_id, system_analysis)
        
        if progress_callback:
            await progress_callback(0.8)
        
        # 5. Enrich components with system context
        await self._enrich_components(project_id, system_analysis)
        
        if progress_callback:
            await progress_callback(1.0)
    
    def _build_system_context(self, components: List[Dict], 
                             relationships: List[Dict]) -> Dict:
        """Build a summary of the system for LLM analysis"""
        
        # Group components by module/file
        by_module = {}
        for comp in components:
            module_path = comp["file_path"]
            if module_path not in by_module:
                by_module[module_path] = []
            by_module[module_path].append(comp)
        
        # Limit context size - take most important modules
        # Priority: more components, more relationships
        module_importance = {}
        for module_path, comps in by_module.items():
            # Score by number of components and relationships
            comp_ids = {c["id"] for c in comps}
            rel_count = sum(
                1 for r in relationships 
                if r["source_id"] in comp_ids or r["target_id"] in comp_ids
            )
            module_importance[module_path] = len(comps) + rel_count
        
        # Take top 50 modules
        top_modules = sorted(
            module_importance.items(),
            key=lambda x: x[1],
            reverse=True
        )[:50]
        
        context = {
            "component_count": len(components),
            "module_count": len(by_module),
            "relationship_count": len(relationships),
            "modules": []
        }
        
        # Format top modules for LLM
        for module_path, _ in top_modules:
            comps = by_module[module_path]
            context["modules"].append({
                "path": module_path,
                "components": [
                    {
                        "name": c["name"],
                        "type": c["type"],
                        "snippet": c["code_snippet"][:200],  # Truncate
                        "metadata": c.get("metadata", {})
                    }
                    for c in comps
                ]
            })
        
        # Sample key relationships (most connected components)
        relationship_counts = {}
        for rel in relationships:
            for comp_id in [rel["source_id"], rel["target_id"]]:
                relationship_counts[comp_id] = relationship_counts.get(comp_id, 0) + 1
        
        # Get component names for top relationships
        comp_id_to_name = {c["id"]: c["name"] for c in components}
        
        context["key_relationships"] = []
        for rel in relationships[:100]:  # Sample first 100
            source_name = comp_id_to_name.get(rel["source_id"], "unknown")
            target_name = comp_id_to_name.get(rel["target_id"], "unknown")
            context["key_relationships"].append({
                "from": source_name,
                "to": target_name,
                "type": rel["type"]
            })
        
        return context
    
    def _format_modules(self, modules: List[Dict]) -> str:
        """Format modules for prompt"""
        lines = []
        for mod in modules[:30]:  # Limit output
            lines.append(f"\n**{mod['path']}**")
            for comp in mod['components']:
                lines.append(f"  - {comp['name']} ({comp['type']})")
                if comp.get('metadata', {}).get('methods'):
                    methods = comp['metadata']['methods'][:3]
                    lines.append(f"    Methods: {', '.join(methods)}")
        return "\n".join(lines)
    
    def _format_relationships(self, relationships: List[Dict]) -> str:
        """Format relationships for prompt"""
        lines = []
        for rel in relationships[:50]:  # Limit output
            lines.append(f"  - {rel['from']} --{rel['type']}--> {rel['to']}")
        return "\n".join(lines)
    
    async def _analyze_system_architecture(self, system_context: Dict) -> Dict:
        """Ask LLM to analyze the system architecture"""
        
        prompt = f"""Analyze this Python codebase architecture.

**System Overview:**
- Total components: {system_context['component_count']}
- Modules analyzed: {len(system_context['modules'])} (top modules by connectivity)
- Relationships: {system_context['relationship_count']}

**Modules and Components:**
{self._format_modules(system_context['modules'])}

**Key Relationships:**
{self._format_relationships(system_context['key_relationships'])}

Please provide a comprehensive architectural analysis:

**1. Subsystems**
Identify logical subsystems (e.g., "Authentication", "Data Access", "API Layer").
For each subsystem:
- List which components belong to it (by name)
- Explain its responsibility
- Identify entry points
- Note dependencies on other subsystems

**2. Architectural Layers**
Identify architectural layers (e.g., "Presentation", "Business Logic", "Data").
For each layer:
- List components in this layer
- Explain layer's responsibility
- Note any layer violations (e.g., UI directly accessing database)

**3. Component Relationships**
For major components, explain semantic relationships:
- "UserService interfaces with DatabaseConnection to persist user data"
- "AuthService depends on UserService for credential validation"
Focus on the "why" and "how" components interact, not just structural imports.

**4. Data Flows**
Describe main data flows through the system:
- Request/response flows
- Data transformation pipelines
- Event flows
Include the sequence of components and what data passes between them.

**5. Design Patterns**
Identify design patterns in use:
- Repository pattern? Factory? Singleton?
- Dependency injection?
- MVC/MVP/MVVM?
Note which components implement each pattern.

**6. Architectural Concerns**
Identify potential issues:
- Layer violations
- Circular dependencies
- Components with too many responsibilities
- Missing abstractions
- Inconsistent patterns

Respond in JSON format:
{{
  "subsystems": [
    {{
      "name": "Authentication",
      "components": ["AuthService", "SessionManager"],
      "responsibility": "Handle user authentication and session management",
      "entry_points": ["AuthService.login", "AuthService.validate_token"],
      "dependencies": ["User Management", "Database"]
    }}
  ],
  "layers": [
    {{
      "name": "API Layer",
      "components": ["APIHandler", "RequestValidator"],
      "responsibility": "Handle HTTP requests and responses",
      "level": 1
    }}
  ],
  "component_relationships": [
    {{
      "source": "AuthService",
      "target": "UserService",
      "relationship": "uses for credential validation and user retrieval",
      "flow_type": "synchronous call",
      "data_exchanged": "username, password -> user object"
    }}
  ],
  "data_flows": [
    {{
      "name": "User Login Flow",
      "path": ["APIHandler", "AuthService", "UserService", "DatabaseConnection"],
      "description": "User credentials flow from API through auth validation to database lookup",
      "data_transformations": "HTTP request -> credentials dict -> user query -> user object"
    }}
  ],
  "patterns": [
    {{
      "pattern": "Repository Pattern",
      "components": ["UserRepository", "DatabaseConnection"],
      "description": "Data access abstraction layer separating business logic from database"
    }}
  ],
  "concerns": [
    {{
      "type": "layer_violation",
      "description": "APIHandler directly imports Database (should go through service layer)",
      "severity": "medium",
      "affected_components": ["APIHandler", "Database"]
    }}
  ]
}}
"""
        
        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=8000,
                messages=[{"role": "user", "content": prompt}]
            )
            
            # Extract JSON from response
            response_text = response.content[0].text
            
            # Look for JSON block
            if "```json" in response_text:
                start = response_text.find("```json") + 7
                end = response_text.find("```", start)
                json_str = response_text[start:end].strip()
            else:
                json_str = response_text
            
            analysis = json.loads(json_str)
            return analysis
            
        except Exception as e:
            print(f"System analysis failed: {e}")
            # Return minimal analysis
            return {
                "subsystems": [],
                "layers": [],
                "component_relationships": [],
                "data_flows": [],
                "patterns": [],
                "concerns": []
            }
    
    async def _store_system_analysis(self, project_id: str, analysis: Dict):
        """Store system-level analysis"""
        await self.graph_store.store_system_metadata(project_id, {
            "subsystems": analysis.get("subsystems", []),
            "layers": analysis.get("layers", []),
            "data_flows": analysis.get("data_flows", []),
            "patterns": analysis.get("patterns", []),
            "concerns": analysis.get("concerns", [])
        })
    
    async def _enrich_components(self, project_id: str, analysis: Dict):
        """Enrich individual components with system context"""
        
        # Map components to subsystems
        for subsystem in analysis.get("subsystems", []):
            for comp_name in subsystem.get("components", []):
                component = await self.graph_store.find_component_by_name(
                    project_id, comp_name
                )
                if component:
                    await self.graph_store.update_component(component["id"], {
                        "subsystem": subsystem["name"],
                        "subsystem_role": subsystem.get("responsibility", "")
                    })
        
        # Map components to layers
        for layer in analysis.get("layers", []):
            for comp_name in layer.get("components", []):
                component = await self.graph_store.find_component_by_name(
                    project_id, comp_name
                )
                if component:
                    await self.graph_store.update_component(component["id"], {
                        "architectural_layer": layer["name"],
                        "layer_level": layer.get("level", 0)
                    })
        
        # Enrich relationships with semantic meaning
        for rel_info in analysis.get("component_relationships", []):
            source = await self.graph_store.find_component_by_name(
                project_id, rel_info["source"]
            )
            target = await self.graph_store.find_component_by_name(
                project_id, rel_info["target"]
            )
            
            if source and target:
                # Find the structural relationship
                structural_rel = await self.graph_store.get_relationship(
                    source["id"], target["id"]
                )
                
                if structural_rel:
                    # Enrich with semantic meaning
                    await self.graph_store.update_relationship(
                        structural_rel["id"],
                        {
                            "semantic_relationship": rel_info.get("relationship", ""),
                            "flow_type": rel_info.get("flow_type", ""),
                            "data_exchanged": rel_info.get("data_exchanged", "")
                        }
                    )
```

#### 6. Agent Service (Enhanced with System Context)

**File:** `backend/services/agent_service.py`

```python
from anthropic import Anthropic
import os
import json
from typing import List, Dict

from database.graph_store import GraphStore

class AgentService:
    def __init__(self):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.graph_store = GraphStore()
    
    async def process_message(self, message: str, project_id: str,
                             conversation_history: List[Dict]) -> dict:
        """Process user message and generate response with full system context"""
        
        # Get system metadata for architectural context
        system_metadata = await self.graph_store.get_system_metadata(project_id)
        
        # Get relevant components based on query
        relevant_context = await self._get_relevant_context(
            message, project_id, system_metadata
        )
        
        # Build system prompt with architectural understanding
        system_prompt = self._build_system_prompt(relevant_context, system_metadata)
        
        # Build conversation messages
        messages = self._build_messages(conversation_history, message)
        
        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=4000,
                system=system_prompt,
                messages=messages
            )
            
            response_text = response.content[0].text
            
            # Check if response contains a proposal
            proposal = self._extract_proposal(response_text)
            
            # If proposal exists, add project_id
            if proposal:
                proposal["project_id"] = project_id
            
            return {
                "message": response_text,
                "proposal": proposal,
                "usage": {
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens
                }
            }
            
        except Exception as e:
            return {
                "message": f"Error: {str(e)}",
                "proposal": None,
                "error": True
            }
    
    async def _get_relevant_context(self, query: str, project_id: str, 
                                   system_metadata: Dict) -> Dict:
        """Get relevant architectural context based on query"""
        
        # Simple keyword matching for now
        # V2: Use vector embeddings for semantic search
        
        query_lower = query.lower()
        relevant_subsystems = []
        relevant_components = []
        
        # Find relevant subsystems
        for subsystem in system_metadata.get("subsystems", []):
            if any(keyword in subsystem["name"].lower() for keyword in query_lower.split()):
                relevant_subsystems.append(subsystem)
                # Add components from this subsystem
                for comp_name in subsystem.get("components", []):
                    comp = await self.graph_store.find_component_by_name(
                        project_id, comp_name
                    )
                    if comp:
                        relevant_components.append(comp)
        
        # If no matches, get general overview
        if not relevant_subsystems:
            # Get all subsystems for general context
            relevant_subsystems = system_metadata.get("subsystems", [])[:5]
            # Get some representative components
            all_components = await self.graph_store.get_all_components(project_id)
            relevant_components = all_components[:20]
        
        return {
            "subsystems": relevant_subsystems,
            "components": relevant_components,
            "layers": system_metadata.get("layers", []),
            "patterns": system_metadata.get("patterns", []),
            "concerns": system_metadata.get("concerns", [])
        }
    
    def _build_system_prompt(self, context: Dict, system_metadata: Dict) -> str:
        """Build system prompt with full architectural context"""
        
        # Format subsystems
        subsystems_text = "\n".join([
            f"**{s['name']}**: {s['responsibility']}\n" +
            f"  Components: {', '.join(s['components'][:10])}\n" +
            f"  Dependencies: {', '.join(s.get('dependencies', []))}"
            for s in context.get("subsystems", [])
        ])
        
        # Format layers
        layers_text = "\n".join([
            f"**{l['name']}** (Level {l.get('level', 0)}): {l['responsibility']}\n" +
            f"  Components: {', '.join(l['components'][:10])}"
            for l in context.get("layers", [])
        ])
        
        # Format patterns
        patterns_text = "\n".join([
            f"**{p['pattern']}**: {p['description']}\n" +
            f"  Used in: {', '.join(p.get('components', []))}"
            for p in context.get("patterns", [])
        ])
        
        # Format concerns
        concerns_text = "\n".join([
            f"⚠️  [{c.get('severity', 'medium').upper()}] {c['description']}"
            for c in context.get("concerns", [])[:5]
        ])
        
        # Format data flows
        flows_text = "\n".join([
            f"**{f['name']}**: {' → '.join(f['path'])}\n" +
            f"  {f['description']}"
            for f in system_metadata.get("data_flows", [])[:5]
        ])
        
        return f"""You are an architecture agent helping design system changes.

**Current System Architecture:**

**Subsystems:**
{subsystems_text}

**Architectural Layers:**
{layers_text}

**Design Patterns in Use:**
{patterns_text}

**Key Data Flows:**
{flows_text}

**Current Architectural Concerns:**
{concerns_text}

**Your Responsibilities:**
1. Understand the existing system architecture and patterns
2. Propose architectural changes that fit the current design
3. Identify integration points and affected components
4. Make design decisions with clear reasoning
5. Respect subsystem boundaries and layer isolation
6. Follow existing patterns consistently
7. Address architectural concerns where possible

**When Proposing Changes:**
- Start with "why" this change is needed
- Identify which subsystem(s) this affects
- Ensure proper layer placement
- Follow existing design patterns
- Identify ALL affected components
- Propose new components with clear responsibilities
- Explain design tradeoffs
- Consider data flow implications
- Provide implementation order

**Output Format:**
When ready to propose architectural changes, output a JSON proposal:
```json
{{
  "feature_name": "feature_name",
  "description": "What this feature does",
  "reasoning": "Why this architectural approach",
  "affected_subsystems": ["Subsystem1", "Subsystem2"],
  "new_components": [
    {{
      "name": "ComponentName",
      "type": "class|function",
      "file_path": "path/to/file.py",
      "subsystem": "SubsystemName",
      "architectural_layer": "LayerName",
      "responsibility": "What this component does",
      "interfaces": [
        {{
          "method": "method_name",
          "signature": "def method_name(self, param: type) -> return_type",
          "description": "What this method does"
        }}
      ],
      "dependencies": ["ComponentA", "ComponentB"]
    }}
  ],
  "modified_components": [
    {{
      "name": "ExistingComponent",
      "changes": ["Add caching layer", "Modify error handling"],
      "new_methods": ["cache_result", "invalidate_cache"]
    }}
  ],
  "new_relationships": [
    {{
      "source": "ComponentA",
      "target": "ComponentB",
      "type": "calls",
      "semantic_relationship": "uses for data persistence",
      "data_flow": "user object -> database query"
    }}
  ],
  "data_flow_changes": [
    {{
      "flow": "User Login",
      "modification": "Add cache check before database lookup",
      "new_path": ["APIHandler", "AuthService", "CacheService", "UserService", "Database"]
    }}
  ],
  "implementation_order": [
    "1. Create CacheService in Data Layer",
    "2. Add cache interface to UserService",
    "3. Update AuthService to use cached data"
  ],
  "addresses_concerns": ["Reduces database load (performance concern)"]
}}
```

Be thoughtful, thorough, and maintain architectural consistency.
"""
    
    def _build_messages(self, history: List[Dict], new_message: str) -> List[Dict]:
        """Build message list for Claude API"""
        messages = []
        
        for msg in history:
            messages.append({
                "role": msg["role"],
                "content": msg["content"]
            })
        
        messages.append({
            "role": "user",
            "content": new_message
        })
        
        return messages
    
    def _extract_proposal(self, response_text: str) -> dict:
        """Extract structured proposal from response if present"""
        try:
            # Look for JSON block in response
            if "```json" in response_text:
                start = response_text.find("```json") + 7
                end = response_text.find("```", start)
                json_str = response_text[start:end].strip()
                proposal = json.loads(json_str)
                return proposal
        except:
            pass
        
        return None
```

#### 7. Proposal Validator (NEW)

**File:** `backend/services/proposal_validator.py`

```python
from typing import Dict, List
from database.graph_store import GraphStore

class ProposalValidator:
    def __init__(self):
        self.graph_store = GraphStore()
    
    async def validate_proposal(self, proposal: Dict) -> Dict:
        """Validate architectural proposal"""
        
        issues = []
        warnings = []
        
        project_id = proposal.get("project_id")
        if not project_id:
            return {"valid": False, "issues": ["No project_id provided"]}
        
        # 1. Check for naming conflicts
        for component in proposal.get("new_components", []):
            existing = await self.graph_store.find_component_by_name(
                project_id, component["name"]
            )
            if existing:
                issues.append(
                    f"Component '{component['name']}' already exists at {existing['file_path']}"
                )
        
        # 2. Check for circular dependencies
        if self._has_circular_deps(proposal.get("new_relationships", [])):
            issues.append("Proposal creates circular dependencies")
        
        # 3. Check layer violations
        system_metadata = await self.graph_store.get_system_metadata(project_id)
        layer_violations = await self._check_layer_violations(
            proposal, system_metadata
        )
        if layer_violations:
            issues.extend(layer_violations)
        
        # 4. Check pattern consistency
        pattern_warnings = self._check_pattern_consistency(
            proposal, system_metadata
        )
        if pattern_warnings:
            warnings.extend(pattern_warnings)
        
        # 5. Verify referenced components exist
        for comp in proposal.get("modified_components", []):
            existing = await self.graph_store.find_component_by_name(
                project_id, comp["name"]
            )
            if not existing:
                issues.append(
                    f"Cannot modify '{comp['name']}' - component does not exist"
                )
        
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "warnings": warnings
        }
    
    def _has_circular_deps(self, relationships: List[Dict]) -> bool:
        """Check for circular dependencies in proposed relationships"""
        # Build adjacency list
        graph = {}
        for rel in relationships:
            source = rel["source"]
            target = rel["target"]
            if source not in graph:
                graph[source] = []
            graph[source].append(target)
        
        # DFS to detect cycles
        def has_cycle(node, visited, rec_stack):
            visited.add(node)
            rec_stack.add(node)
            
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    if has_cycle(neighbor, visited, rec_stack):
                        return True
                elif neighbor in rec_stack:
                    return True
            
            rec_stack.remove(node)
            return False
        
        visited = set()
        for node in graph:
            if node not in visited:
                if has_cycle(node, visited, set()):
                    return True
        
        return False
    
    async def _check_layer_violations(self, proposal: Dict, 
                                     system_metadata: Dict) -> List[str]:
        """Check for architectural layer violations"""
        violations = []
        
        # Build layer hierarchy
        layers = {l["name"]: l.get("level", 0) 
                 for l in system_metadata.get("layers", [])}
        
        # Check new relationships respect layer hierarchy
        for rel in proposal.get("new_relationships", []):
            source_layer = None
            target_layer = None
            
            # Find layers for source and target
            for comp in proposal.get("new_components", []):
                if comp["name"] == rel["source"]:
                    source_layer = comp.get("architectural_layer")
                if comp["name"] == rel["target"]:
                    target_layer = comp.get("architectural_layer")
            
            if source_layer and target_layer:
                source_level = layers.get(source_layer, 0)
                target_level = layers.get(target_layer, 0)
                
                # Higher layers shouldn't depend on same/lower layers
                # (assuming lower level number = lower in hierarchy)
                if source_level < target_level:
                    violations.append(
                        f"Layer violation: {rel['source']} ({source_layer}) " +
                        f"depends on {rel['target']} ({target_layer})"
                    )
        
        return violations
    
    def _check_pattern_consistency(self, proposal: Dict, 
                                   system_metadata: Dict) -> List[str]:
        """Check if proposal follows existing patterns"""
        warnings = []
        
        patterns = system_metadata.get("patterns", [])
        
        # Example: if Repository pattern exists, new data access should use it
        repo_pattern = next(
            (p for p in patterns if "repository" in p["pattern"].lower()),
            None
        )
        
        if repo_pattern:
            # Check if new components doing data access follow pattern
            for comp in proposal.get("new_components", []):
                if "database" in comp.get("responsibility", "").lower():
                    if "repository" not in comp["name"].lower():
                        warnings.append(
                            f"Component '{comp['name']}' accesses data but doesn't " +
                            f"follow Repository pattern used elsewhere"
                        )
        
        return warnings
```

#### 8. Graph Service (Enhanced)

**File:** `backend/services/graph_service.py`

```python
from database.graph_store import GraphStore
from typing import Dict, List, Optional
import uuid
import json
from datetime import datetime

class GraphService:
    def __init__(self):
        self.graph_store = GraphStore()
    
    async def get_project(self, project_id: str) -> Dict:
        """Get project details"""
        project = await self.graph_store.get_project(project_id)
        if project:
            # Include system metadata summary
            metadata = await self.graph_store.get_system_metadata(project_id)
            project["subsystem_count"] = len(metadata.get("subsystems", []))
            project["layer_count"] = len(metadata.get("layers", []))
        return project
    
    async def get_graph(self, project_id: str, 
                       filter_type: Optional[str] = None,
                       filter_subsystem: Optional[str] = None,
                       filter_layer: Optional[str] = None) -> Dict:
        """Get complete graph with optional filtering"""
        
        # Get all components
        all_components = await self.graph_store.get_all_components(project_id)
        
        # Apply filters
        components = all_components
        if filter_type:
            components = [c for c in components if c["type"] == filter_type]
        if filter_subsystem:
            components = [c for c in components 
                         if c.get("subsystem") == filter_subsystem]
        if filter_layer:
            components = [c for c in components 
                         if c.get("architectural_layer") == filter_layer]
        
        # Get relationships for filtered components
        component_ids = {c["id"] for c in components}
        all_relationships = await self.graph_store.get_all_relationships(project_id)
        relationships = [
            r for r in all_relationships
            if r["source_id"] in component_ids and r["target_id"] in component_ids
        ]
        
        return {
            "nodes": [self._format_node(c) for c in components],
            "edges": [self._format_edge(r) for r in relationships],
            "stats": {
                "total_nodes": len(components),
                "total_edges": len(relationships),
                "filtered": filter_type or filter_subsystem or filter_layer
            }
        }
    
    async def get_system_metadata(self, project_id: str) -> Dict:
        """Get system-level architectural metadata"""
        return await self.graph_store.get_system_metadata(project_id)
    
    def _format_node(self, component: dict) -> dict:
        """Format component for frontend visualization"""
        return {
            "data": {
                "id": component["id"],
                "label": component["name"],
                "type": component["type"],
                "file": component["file_path"],
                "line": component["line_number"],
                
                # System context
                "subsystem": component.get("subsystem"),
                "layer": component.get("architectural_layer"),
                "layer_level": component.get("layer_level", 0),
                
                # For detail view
                "code_snippet": component.get("code_snippet", ""),
                "metadata": component.get("metadata", {})
            }
        }
    
    def _format_edge(self, relationship: dict) -> dict:
        """Format relationship for frontend visualization"""
        return {
            "data": {
                "id": f"{relationship['source_id']}-{relationship['target_id']}",
                "source": relationship["source_id"],
                "target": relationship["target_id"],
                "type": relationship["type"],
                
                # Semantic information
                "semantic": relationship.get("semantic_relationship"),
                "flow_type": relationship.get("flow_type"),
                "data_exchanged": relationship.get("data_exchanged")
            }
        }
    
    async def get_component(self, component_id: str) -> Dict:
        """Get detailed component information"""
        return await self.graph_store.get_component(component_id)
    
    async def get_relationships(self, component_id: str) -> Dict:
        """Get all relationships for a component"""
        incoming = await self.graph_store.get_incoming_relationships(component_id)
        outgoing = await self.graph_store.get_outgoing_relationships(component_id)
        
        return {
            "incoming": incoming,
            "outgoing": outgoing
        }
    
    async def create_proposal(self, proposal_data: dict) -> str:
        """Create new proposal"""
        return await self.graph_store.create_proposal(proposal_data)
    
    async def get_proposal(self, proposal_id: str) -> Dict:
        """Get proposal details"""
        return await self.graph_store.get_proposal(proposal_id)
    
    async def update_proposal(self, proposal_id: str, updates: dict):
        """Update proposal status"""
        await self.graph_store.update_proposal(proposal_id, updates)
    
    async def create_snapshot(self, project_id: str, name: str) -> str:
        """Create snapshot of current architecture"""
        snapshot_id = str(uuid.uuid4())
        
        # Get current state
        components = await self.graph_store.get_all_components(project_id)
        relationships = await self.graph_store.get_all_relationships(project_id)
        metadata = await self.graph_store.get_system_metadata(project_id)
        
        snapshot_data = {
            "components": components,
            "relationships": relationships,
            "metadata": metadata
        }
        
        await self.graph_store.create_snapshot(
            snapshot_id,
            project_id,
            name,
            json.dumps(snapshot_data)
        )
        
        return snapshot_id
    
    async def list_snapshots(self, project_id: str) -> List[Dict]:
        """List all snapshots for project"""
        return await self.graph_store.list_snapshots(project_id)
    
    async def restore_snapshot(self, snapshot_id: str) -> Dict:
        """Restore architecture to snapshot"""
        snapshot = await self.graph_store.get_snapshot(snapshot_id)
        if not snapshot:
            raise ValueError("Snapshot not found")
        
        snapshot_data = json.loads(snapshot["data"])
        project_id = snapshot["project_id"]
        
        # Delete current components and relationships
        await self.graph_store.delete_all_components(project_id)
        await self.graph_store.delete_all_relationships(project_id)
        
        # Restore from snapshot
        for comp in snapshot_data["components"]:
            await self.graph_store.create_component(comp)
        
        for rel in snapshot_data["relationships"]:
            await self.graph_store.create_relationship(
                rel["source_id"],
                rel["target_id"],
                rel["type"]
            )
        
        await self.graph_store.store_system_metadata(
            project_id,
            snapshot_data["metadata"]
        )
        
        return {"success": True, "snapshot_id": snapshot_id}
    
    async def apply_proposal(self, proposal_id: str) -> Dict:
        """Apply architectural proposal to graph"""
        proposal = await self.graph_store.get_proposal(proposal_id)
        
        if not proposal:
            raise ValueError("Proposal not found")
        
        # Create new components
        for component in proposal.get("new_components", []):
            component["project_id"] = proposal["project_id"]
            await self.graph_store.create_component(component)
        
        # Update existing components
        for component in proposal.get("modified_components", []):
            existing = await self.graph_store.find_component_by_name(
                proposal["project_id"],
                component["name"]
            )
            if existing:
                updates = {
                    "metadata": {
                        **existing.get("metadata", {}),
                        "modified_by_proposal": proposal_id,
                        "changes": component.get("changes", [])
                    }
                }
                await self.graph_store.update_component(existing["id"], updates)
        
        # Create new relationships
        for rel in proposal.get("new_relationships", []):
            source = await self.graph_store.find_component_by_name(
                proposal["project_id"],
                rel["source"]
            )
            target = await self.graph_store.find_component_by_name(
                proposal["project_id"],
                rel["target"]
            )
            
            if source and target:
                await self.graph_store.create_relationship(
                    source["id"],
                    target["id"],
                    rel.get("type", "calls"),
                    {
                        "semantic_relationship": rel.get("semantic_relationship"),
                        "flow_type": rel.get("flow_type"),
                        "data_exchanged": rel.get("data_flow")
                    }
                )
        
        # Mark proposal as applied
        await self.graph_store.update_proposal(proposal_id, {
            "status": "applied",
            "applied_at": datetime.utcnow().isoformat()
        })
        
        return {"success": True, "proposal_id": proposal_id}
```

#### 9. Spec Generator (Enhanced)

**File:** `backend/services/spec_generator.py`

```python
import json
import uuid
from datetime import datetime
from pathlib import Path

from database.graph_store import GraphStore

class SpecGenerator:
    def __init__(self):
        self.graph_store = GraphStore()
    
    async def generate(self, proposal_id: str) -> dict:
        """Generate detailed implementation spec from proposal"""
        
        proposal = await self.graph_store.get_proposal(proposal_id)
        
        if not proposal:
            raise ValueError("Proposal not found")
        
        spec_id = str(uuid.uuid4())
        
        spec = {
            "spec_id": spec_id,
            "spec_version": "1.0",
            "proposal_id": proposal_id,
            "feature": proposal.get("feature_name", "untitled"),
            "created_at": datetime.utcnow().isoformat(),
            "status": "ready_for_implementation",
            
            "overview": {
                "description": proposal.get("description", ""),
                "reasoning": proposal.get("reasoning", ""),
                "affected_subsystems": proposal.get("affected_subsystems", [])
            },
            
            "components": {
                "new": self._enhance_component_specs(
                    proposal.get("new_components", [])
                ),
                "modified": proposal.get("modified_components", [])
            },
            
            "relationships": proposal.get("new_relationships", []),
            
            "data_flow_changes": proposal.get("data_flow_changes", []),
            
            "implementation_order": proposal.get("implementation_order", []),
            
            "addresses_concerns": proposal.get("addresses_concerns", []),
            
            "implementation_checklist": self._generate_checklist(proposal),
            
            "testing_requirements": self._generate_testing_requirements(proposal)
        }
        
        # Save spec
        spec["project_id"] = proposal.get("project_id")
        await self.graph_store.create_spec(spec)
        await self._save_spec_file(spec)
        
        return spec
    
    def _enhance_component_specs(self, components: List[Dict]) -> List[Dict]:
        """Enhance component specifications with implementation details"""
        enhanced = []
        
        for comp in components:
            enhanced_comp = {
                **comp,
                "implementation_notes": self._generate_implementation_notes(comp),
                "test_requirements": self._generate_component_tests(comp)
            }
            enhanced.append(enhanced_comp)
        
        return enhanced
    
    def _generate_implementation_notes(self, component: Dict) -> List[str]:
        """Generate implementation notes for component"""
        notes = []
        
        if component.get("interfaces"):
            notes.append("Implement all interface methods with proper type hints")
        
        if component.get("dependencies"):
            notes.append(
                f"Inject dependencies: {', '.join(component['dependencies'])}"
            )
        
        if component.get("subsystem"):
            notes.append(
                f"Place in {component['subsystem']} subsystem"
            )
        
        if component.get("architectural_layer"):
            notes.append(
                f"Ensure component follows {component['architectural_layer']} layer responsibilities"
            )
        
        return notes
    
    def _generate_component_tests(self, component: Dict) -> List[str]:
        """Generate test requirements for component"""
        tests = []
        
        if component.get("interfaces"):
            for interface in component["interfaces"]:
                tests.append(
                    f"Unit test for {interface['method']}: {interface.get('description', '')}"
                )
        
        tests.append("Integration test with dependencies")
        tests.append("Error handling tests")
        
        return tests
    
    def _generate_checklist(self, proposal: dict) -> list:
        """Generate comprehensive implementation checklist"""
        checklist = []
        
        # Setup
        checklist.append("[ ] Review full specification")
        checklist.append("[ ] Create feature branch")
        
        # Implementation
        for component in proposal.get("new_components", []):
            checklist.append(f"[ ] Create {component['name']} {component['type']}")
            if component.get("interfaces"):
                for interface in component["interfaces"]:
                    checklist.append(f"  [ ] Implement {interface['method']}")
        
        for component in proposal.get("modified_components", []):
            checklist.append(f"[ ] Modify {component['name']}")
            for change in component.get("changes", []):
                checklist.append(f"  [ ] {change}")
        
        # Testing
        checklist.append("[ ] Write unit tests for new components")
        checklist.append("[ ] Write integration tests")
        checklist.append("[ ] Update existing tests")
        checklist.append("[ ] Run full test suite")
        
        # Documentation
        checklist.append("[ ] Update architecture documentation")
        checklist.append("[ ] Add docstrings to new code")
        checklist.append("[ ] Update API documentation if applicable")
        
        # Review
        checklist.append("[ ] Code review")
        checklist.append("[ ] Architecture review")
        checklist.append("[ ] Merge to main")
        
        return checklist
    
    def _generate_testing_requirements(self, proposal: dict) -> list:
        """Generate comprehensive testing requirements"""
        return [
            "Unit tests for all new components and methods",
            "Integration tests for modified data flows",
            "Regression tests for affected components",
            "Performance tests if applicable",
            "Error handling and edge case tests"
        ]
    
    async def _save_spec_file(self, spec: dict):
        """Save spec to JSON file"""
        project_id = spec.get("project_id")
        if not project_id:
            return
        
        project = await self.graph_store.get_project(project_id)
        
        if project:
            specs_dir = Path(project["path"]) / ".arch" / "specs"
            specs_dir.mkdir(parents=True, exist_ok=True)
            
            spec_file = specs_dir / f"{spec['feature']}.json"
            with open(spec_file, 'w') as f:
                json.dump(spec, f, indent=2)
    
    async def list_specs(self, project_id: str) -> list:
        """List all specs for project"""
        return await self.graph_store.get_specs(project_id)
    
    async def get_spec(self, spec_id: str) -> dict:
        """Get spec by ID"""
        return await self.graph_store.get_spec(spec_id)
```

#### 10. Enhanced Database Schema

**File:** `backend/database/graph_store.py`

```python
import sqlite3
import json
import uuid
from typing import Dict, List, Optional
from pathlib import Path
from datetime import datetime

class GraphStore:
    def __init__(self, db_path: str = None):
        if db_path is None:
            self.db_path = Path.home() / ".arch" / "global.db"
        else:
            self.db_path = Path(db_path)
        
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        """Initialize database schema with system metadata support"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Projects table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                name TEXT,
                status TEXT DEFAULT 'indexing',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # System metadata table (NEW)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_metadata (
                project_id TEXT PRIMARY KEY,
                subsystems TEXT,
                layers TEXT,
                data_flows TEXT,
                patterns TEXT,
                concerns TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        """)
        
        # Components table (ENHANCED with system context)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS components (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                type TEXT NOT NULL,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                line_number INTEGER,
                code_snippet TEXT,
                metadata TEXT,
                subsystem TEXT,
                subsystem_role TEXT,
                architectural_layer TEXT,
                layer_level INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        """)
        
        # Relationships table (ENHANCED with semantic info)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS relationships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                type TEXT NOT NULL,
                semantic_relationship TEXT,
                flow_type TEXT,
                data_exchanged TEXT,
                metadata TEXT,
                FOREIGN KEY (source_id) REFERENCES components(id),
                FOREIGN KEY (target_id) REFERENCES components(id)
            )
        """)
        
        # Proposals table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS proposals (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                feature_name TEXT,
                data TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                applied_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        """)
        
        # Snapshots table (NEW)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS snapshots (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        """)
        
        # Specs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS specs (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                proposal_id TEXT,
                feature TEXT,
                data TEXT NOT NULL,
                status TEXT DEFAULT 'draft',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id),
                FOREIGN KEY (proposal_id) REFERENCES proposals(id)
            )
        """)
        
        # Errors table (NEW)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS indexing_errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                error_message TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            )
        """)
        
        # Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_component_project ON components(project_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_component_type ON components(type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_component_subsystem ON components(subsystem)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_component_layer ON components(architectural_layer)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_relationship_source ON relationships(source_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_relationship_target ON relationships(target_id)")
        
        conn.commit()
        conn.close()
    
    def _get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    # Project operations
    async def create_project(self, project_id: str, path: str) -> str:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        name = Path(path).name
        
        cursor.execute("""
            INSERT INTO projects (id, path, name)
            VALUES (?, ?, ?)
        """, (project_id, path, name))
        
        conn.commit()
        conn.close()
        
        return project_id
    
    async def get_project(self, project_id: str) -> Optional[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        row = cursor.fetchone()
        
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    async def update_project(self, project_id: str, updates: dict):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        set_clause = ", ".join([f"{key} = ?" for key in updates.keys()])
        values = list(updates.values()) + [datetime.utcnow().isoformat(), project_id]
        
        cursor.execute(f"""
            UPDATE projects
            SET {set_clause}, updated_at = ?
            WHERE id = ?
        """, values)
        
        conn.commit()
        conn.close()
    
    # System metadata operations (NEW)
    async def store_system_metadata(self, project_id: str, metadata: Dict):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO system_metadata 
            (project_id, subsystems, layers, data_flows, patterns, concerns, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            project_id,
            json.dumps(metadata.get("subsystems", [])),
            json.dumps(metadata.get("layers", [])),
            json.dumps(metadata.get("data_flows", [])),
            json.dumps(metadata.get("patterns", [])),
            json.dumps(metadata.get("concerns", [])),
            datetime.utcnow().isoformat()
        ))
        
        conn.commit()
        conn.close()
    
    async def get_system_metadata(self, project_id: str) -> Dict:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM system_metadata WHERE project_id = ?
        """, (project_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                "subsystems": json.loads(row["subsystems"]),
                "layers": json.loads(row["layers"]),
                "data_flows": json.loads(row["data_flows"]),
                "patterns": json.loads(row["patterns"]),
                "concerns": json.loads(row["concerns"]),
                "updated_at": row["updated_at"]
            }
        
        return {
            "subsystems": [],
            "layers": [],
            "data_flows": [],
            "patterns": [],
            "concerns": []
        }
    
    # Component operations
    async def create_component(self, component: dict):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO components 
            (id, project_id, type, name, file_path, line_number, code_snippet, 
             metadata, subsystem, subsystem_role, architectural_layer, layer_level)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            component["id"],
            component["project_id"],
            component["type"],
            component["name"],
            component["file_path"],
            component.get("line_number"),
            component.get("code_snippet"),
            json.dumps(component.get("metadata", {})),
            component.get("subsystem"),
            component.get("subsystem_role"),
            component.get("architectural_layer"),
            component.get("layer_level", 0)
        ))
        
        conn.commit()
        conn.close()
    
    async def update_component(self, component_id: str, updates: dict):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        set_clause = ", ".join([f"{key} = ?" for key in updates.keys()])
        values = list(updates.values()) + [component_id]
        
        cursor.execute(f"""
            UPDATE components
            SET {set_clause}
            WHERE id = ?
        """, values)
        
        conn.commit()
        conn.close()
    
    async def get_component(self, component_id: str) -> Optional[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM components WHERE id = ?", (component_id,))
        row = cursor.fetchone()
        
        conn.close()
        
        if row:
            component = dict(row)
            if component.get("metadata"):
                component["metadata"] = json.loads(component["metadata"])
            return component
        return None
    
    async def get_all_components(self, project_id: str) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM components WHERE project_id = ?", (project_id,))
        rows = cursor.fetchall()
        
        conn.close()
        
        components = []
        for row in rows:
            component = dict(row)
            if component.get("metadata"):
                component["metadata"] = json.loads(component["metadata"])
            components.append(component)
        
        return components
    
    async def find_component_by_name(self, project_id: str, name: str) -> Optional[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM components 
            WHERE project_id = ? AND name = ?
            LIMIT 1
        """, (project_id, name))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            component = dict(row)
            if component.get("metadata"):
                component["metadata"] = json.loads(component["metadata"])
            return component
        return None
    
    async def delete_all_components(self, project_id: str):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("DELETE FROM components WHERE project_id = ?", (project_id,))
        
        conn.commit()
        conn.close()
    
    # Relationship operations
    async def create_relationship(self, source_id: str, target_id: str, 
                                 rel_type: str, metadata: dict = None):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO relationships 
            (source_id, target_id, type, semantic_relationship, flow_type, data_exchanged, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            source_id,
            target_id,
            rel_type,
            metadata.get("semantic_relationship") if metadata else None,
            metadata.get("flow_type") if metadata else None,
            metadata.get("data_exchanged") if metadata else None,
            json.dumps(metadata) if metadata else None
        ))
        
        conn.commit()
        conn.close()
    
    async def update_relationship(self, rel_id: int, updates: dict):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        set_clause = ", ".join([f"{key} = ?" for key in updates.keys()])
        values = list(updates.values()) + [rel_id]
        
        cursor.execute(f"""
            UPDATE relationships
            SET {set_clause}
            WHERE id = ?
        """, values)
        
        conn.commit()
        conn.close()
    
    async def get_relationship(self, source_id: str, target_id: str) -> Optional[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM relationships 
            WHERE source_id = ? AND target_id = ?
            LIMIT 1
        """, (source_id, target_id))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    async def get_all_relationships(self, project_id: str) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT r.* FROM relationships r
            JOIN components c ON r.source_id = c.id
            WHERE c.project_id = ?
        """, (project_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    async def get_incoming_relationships(self, component_id: str) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM relationships WHERE target_id = ?
        """, (component_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    async def get_outgoing_relationships(self, component_id: str) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM relationships WHERE source_id = ?
        """, (component_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    async def delete_all_relationships(self, project_id: str):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            DELETE FROM relationships 
            WHERE source_id IN (
                SELECT id FROM components WHERE project_id = ?
            )
        """, (project_id,))
        
        conn.commit()
        conn.close()
    
    # Proposal operations
    async def create_proposal(self, proposal_data: dict) -> str:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        proposal_id = str(uuid.uuid4())
        
        cursor.execute("""
            INSERT INTO proposals (id, project_id, feature_name, data)
            VALUES (?, ?, ?, ?)
        """, (
            proposal_id,
            proposal_data.get("project_id"),
            proposal_data.get("feature_name"),
            json.dumps(proposal_data)
        ))
        
        conn.commit()
        conn.close()
        
        return proposal_id
    
    async def get_proposal(self, proposal_id: str) -> Optional[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,))
        row = cursor.fetchone()
        
        conn.close()
        
        if row:
            proposal = dict(row)
            proposal_data = json.loads(proposal["data"])
            proposal_data["id"] = proposal["id"]
            proposal_data["status"] = proposal["status"]
            return proposal_data
        return None
    
    async def update_proposal(self, proposal_id: str, updates: dict):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        set_clause = ", ".join([f"{key} = ?" for key in updates.keys()])
        values = list(updates.values()) + [proposal_id]
        
        cursor.execute(f"""
            UPDATE proposals
            SET {set_clause}
            WHERE id = ?
        """, values)
        
        conn.commit()
        conn.close()
    
    # Snapshot operations (NEW)
    async def create_snapshot(self, snapshot_id: str, project_id: str, 
                            name: str, data: str):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO snapshots (id, project_id, name, data)
            VALUES (?, ?, ?, ?)
        """, (snapshot_id, project_id, name, data))
        
        conn.commit()
        conn.close()
    
    async def get_snapshot(self, snapshot_id: str) -> Optional[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM snapshots WHERE id = ?", (snapshot_id,))
        row = cursor.fetchone()
        
        conn.close()
        
        if row:
            return dict(row)
        return None
    
    async def list_snapshots(self, project_id: str) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT id, name, created_at FROM snapshots 
            WHERE project_id = ?
            ORDER BY created_at DESC
        """, (project_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    # Spec operations
    async def create_spec(self, spec: dict):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO specs (id, project_id, proposal_id, feature, data)
            VALUES (?, ?, ?, ?, ?)
        """, (
            spec["spec_id"],
            spec.get("project_id"),
            spec.get("proposal_id"),
            spec.get("feature"),
            json.dumps(spec)
        ))
        
        conn.commit()
        conn.close()
    
    async def get_spec(self, spec_id: str) -> Optional[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM specs WHERE id = ?", (spec_id,))
        row = cursor.fetchone()
        
        conn.close()
        
        if row:
            spec = dict(row)
            return json.loads(spec["data"])
        return None
    
    async def get_specs(self, project_id: str) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM specs WHERE project_id = ?", (project_id,))
        rows = cursor.fetchall()
        
        conn.close()
        
        specs = []
        for row in rows:
            spec = dict(row)
            specs.append(json.loads(spec["data"]))
        
        return specs
    
    # Error logging (NEW)
    async def log_error(self, project_id: str, file_path: str, error_message: str):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO indexing_errors (project_id, file_path, error_message)
            VALUES (?, ?, ?)
        """, (project_id, file_path, error_message))
        
        conn.commit()
        conn.close()
```

## Frontend Components

### API Client

**File:** `frontend/src/renderer/services/api.ts`

```typescript
export interface SystemMetadata {
  subsystems: Array<{
    name: string;
    components: string[];
    responsibility: string;
    dependencies: string[];
  }>;
  layers: Array<{
    name: string;
    components: string[];
    responsibility: string;
    level: number;
  }>;
  data_flows: Array<{
    name: string;
    path: string[];
    description: string;
  }>;
  patterns: Array<{
    pattern: string;
    components: string[];
    description: string;
  }>;
  concerns: Array<{
    type: string;
    description: string;
    severity: string;
    affected_components: string[];
  }>;
}

class ArchitectureAPI {
  private baseURL = 'http://localhost:8000/api';
  private ws: WebSocket | null = null;
  
  // Projects
  async indexProject(path: string): Promise<{ project_id: string }> {
    const response = await fetch(`${this.baseURL}/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path })
    });
    return response.json();
  }
  
  async getProject(projectId: string) {
    const response = await fetch(`${this.baseURL}/projects/${projectId}`);
    return response.json();
  }
  
  async getGraph(projectId: string, filters?: {
    type?: string;
    subsystem?: string;
    layer?: string;
  }) {
    const params = new URLSearchParams();
    if (filters?.type) params.append('filter_type', filters.type);
    if (filters?.subsystem) params.append('filter_subsystem', filters.subsystem);
    if (filters?.layer) params.append('filter_layer', filters.layer);
    
    const url = `${this.baseURL}/projects/${projectId}/graph${params.toString() ? '?' + params : ''}`;
    const response = await fetch(url);
    return response.json();
  }
  
  async getSystemMetadata(projectId: string): Promise<SystemMetadata> {
    const response = await fetch(`${this.baseURL}/projects/${projectId}/system-metadata`);
    return response.json();
  }
  
  // Components
  async getComponent(componentId: string) {
    const response = await fetch(`${this.baseURL}/components/${componentId}`);
    return response.json();
  }
  
  async getRelationships(componentId: string) {
    const response = await fetch(`${this.baseURL}/components/${componentId}/relationships`);
    return response.json();
  }
  
  // Chat
  async sendMessage(projectId: string, message: string, history: any[]) {
    const response = await fetch(`${this.baseURL}/chat/message`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: projectId, message, history })
    });
    return response.json();
  }
  
  // Proposals
  async createProposal(proposal: any) {
    const response = await fetch(`${this.baseURL}/proposals`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(proposal)
    });
    return response.json();
  }
  
  async getProposal(proposalId: string) {
    const response = await fetch(`${this.baseURL}/proposals/${proposalId}`);
    return response.json();
  }
  
  async applyProposal(proposalId: string) {
    const response = await fetch(`${this.baseURL}/proposals/${proposalId}/apply`, {
      method: 'POST'
    });
    return response.json();
  }
  
  async rejectProposal(proposalId: string) {
    const response = await fetch(`${this.baseURL}/proposals/${proposalId}/reject`, {
      method: 'POST'
    });
    return response.json();
  }
  
  // Snapshots
  async listSnapshots(projectId: string) {
    const response = await fetch(`${this.baseURL}/projects/${projectId}/snapshots`);
    return response.json();
  }
  
  async restoreSnapshot(snapshotId: string) {
    const response = await fetch(`${this.baseURL}/snapshots/${snapshotId}/restore`, {
      method: 'POST'
    });
    return response.json();
  }
  
  // Specs
  async generateSpec(proposalId: string) {
    const response = await fetch(`${this.baseURL}/specs/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ proposal_id: proposalId })
    });
    return response.json();
  }
  
  async listSpecs(projectId: string) {
    const response = await fetch(`${this.baseURL}/specs?project_id=${projectId}`);
    return response.json();
  }
  
  async getSpec(specId: string) {
    const response = await fetch(`${this.baseURL}/specs/${specId}`);
    return response.json();
  }
  
  // WebSocket
  connectWebSocket(onMessage: (data: any) => void) {
    this.ws = new WebSocket('ws://localhost:8000/ws');
    
    this.ws.onopen = () => {
      console.log('WebSocket connected');
      // Send ping every 30 seconds
      setInterval(() => {
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: 'ping' }));
        }
      }, 30000);
    };
    
    this.ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      onMessage(data);
    };
    
    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };
    
    this.ws.onclose = () => {
      console.log('WebSocket disconnected, attempting reconnection...');
      setTimeout(() => this.connectWebSocket(onMessage), 3000);
    };
  }
  
  disconnectWebSocket() {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}

export const api = new ArchitectureAPI();
```

## File Structure

```
project-root/
│
├── backend/                           # Python FastAPI backend
│   ├── main.py                       # FastAPI application
│   ├── requirements.txt              # Dependencies
│   ├── .env.example                  # Environment template
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes.py                 # REST endpoints
│   │   └── websocket.py              # WebSocket manager
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── indexer.py                # Code indexing
│   │   ├── semantic_analyzer.py      # System-level analysis
│   │   ├── agent_service.py          # Architecture agent
│   │   ├── graph_service.py          # Graph operations
│   │   ├── proposal_validator.py     # Proposal validation
│   │   └── spec_generator.py         # Spec generation
│   │
│   ├── database/
│   │   ├── __init__.py
│   │   └── graph_store.py            # Database operations
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── requests.py               # Request models
│   │   ├── responses.py              # Response models
│   │   └── domain.py                 # Domain models
│   │
│   └── config.py
│
├── frontend/                          # Electron + React
│   ├── package.json
│   ├── tsconfig.json
│   │
│   ├── src/
│   │   ├── main/                     # Electron main
│   │   │   ├── index.ts
│   │   │   └── backend.ts
│   │   │
│   │   └── renderer/                 # React app
│   │       ├── components/
│   │       │   ├── GraphView/        # Graph visualization
│   │       │   ├── ChatInterface/    # Agent chat
│   │       │   ├── DetailPanel/      # Component details
│   │       │   ├── SubsystemView/    # Subsystem explorer
│   │       │   └── SpecViewer/       # Spec viewer
│   │       │
│   │       ├── services/
│   │       │   └── api.ts            # API client
│   │       │
│   │       └── stores/
│   │           ├── graphStore.ts
│   │           ├── chatStore.ts
│   │           └── projectStore.ts
│   │
│   └── public/
│
├── tests/                             # Test suite
│   ├── backend/
│   │   ├── test_indexer.py
│   │   ├── test_semantic_analyzer.py
│   │   ├── test_agent.py
│   │   ├── test_validator.py
│   │   └── fixtures/
│   │       └── sample_project/
│   │
│   └── frontend/
│       └── GraphView.test.tsx
│
├── docs/
│   ├── API.md
│   ├── ARCHITECTURE.md
│   └── DEVELOPMENT.md
│
└── README.md
```

## Success Criteria (Updated for V1)

1. **Indexing Performance:** Index 100-500 file Python project in < 3 minutes (includes semantic analysis)
2. **Graph Accuracy:** Components, relationships, and subsystems accurately identified
3. **Agent Quality:** Proposes architecturally sound changes 80%+ of the time
4. **System Understanding:** Correctly identifies subsystems, layers, and patterns
5. **Visual Clarity:** Graph clearly shows architectural structure with subsystems/layers
6. **Proposal Validation:** Catches naming conflicts, circular deps, layer violations
7. **Spec Quality:** Generated specs detailed enough for implementation
8. **Stability:** Complete workflow without crashes

## Out of Scope for V1

- Live file watching / auto-update
- Multi-language support (Python only)
- Data flow animation
- Vector embeddings for component search
- Direct coding agent integration
- Plugin system
- Cloud sync / collaboration

## Development Timeline

- **Week 1-2:** Backend core + basic indexer
- **Week 3:** Relational semantic analyzer
- **Week 4:** Frontend graph visualization
- **Week 5-6:** Agent integration + proposal system
- **Week 7:** Validation + snapshots
- **Week 8:** Spec generation + polish
- **Week 9:** Testing + documentation

**Total:** ~9 weeks for V1

---

**Version:** 3.0 (Relational Semantic Analysis)  
**Date:** 2026-02-03  
**Status:** Ready for Implementation
