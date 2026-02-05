"""REST API routes."""
from typing import Optional
from fastapi import APIRouter, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from models.requests import (
    IndexProjectRequest,
    ChatMessageRequest,
    CreateProposalRequest,
    ApplyProposalRequest,
    GenerateSpecRequest,
)
from models.responses import (
    HealthResponse,
    IndexProjectResponse,
    ProjectResponse,
    GraphResponse,
    ComponentResponse,
    SystemMetadataResponse,
    ChatMessageResponse,
    ProposalResponse,
    SpecResponse,
    SpecListResponse,
    SnapshotListResponse,
    ArchitectureGraphResponse,
    ArchNodeComponentsResponse,
    ErrorResponse,
)
from database.graph_store import graph_store
from api.websocket import websocket_manager

router = APIRouter()


# Health check
@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(status="healthy", version="1.0.0")


# WebSocket endpoint
@router.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket endpoint for real-time updates."""
    await websocket_manager.connect(websocket, project_id)
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket, project_id)


# Project endpoints
@router.post("/api/projects", response_model=IndexProjectResponse)
async def index_project(
    request: IndexProjectRequest, background_tasks: BackgroundTasks
):
    """Create and start indexing a new project."""
    try:
        # Import here to avoid circular dependency
        from services.indexer import indexer_service

        # Create project
        name = request.name or request.path.split("/")[-1]
        project = await graph_store.create_project(name, request.path)

        # Start indexing in background
        background_tasks.add_task(
            indexer_service.index_project, project.id, request.path
        )

        return IndexProjectResponse(project=project, message="Indexing started")
    except Exception as e:
        await graph_store.log_error("index_project", str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/projects/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str):
    """Get project details."""
    project = await graph_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectResponse(project=project)


@router.get("/api/projects/{project_id}/graph", response_model=GraphResponse)
async def get_graph(
    project_id: str,
    component_type: Optional[str] = None,
    subsystem: Optional[str] = None,
    layer: Optional[str] = None,
):
    """Get project graph with optional filters."""
    try:
        components = await graph_store.get_all_components(
            project_id, component_type, subsystem, layer
        )
        relationships = await graph_store.get_all_relationships(project_id)

        return GraphResponse(components=components, relationships=relationships)
    except Exception as e:
        await graph_store.log_error("get_graph", str(e), project_id=project_id)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/projects/{project_id}/system-metadata", response_model=SystemMetadataResponse)
async def get_system_metadata(project_id: str):
    """Get system metadata (semantic analysis results)."""
    metadata = await graph_store.get_system_metadata(project_id)
    if not metadata:
        raise HTTPException(status_code=404, detail="System metadata not found")
    return SystemMetadataResponse(metadata=metadata)


# Architecture endpoints
@router.get("/api/projects/{project_id}/architecture", response_model=ArchitectureGraphResponse)
async def get_architecture(project_id: str):
    """Get the high-level architectural graph for a project."""
    try:
        result = await graph_store.get_architectural_graph(project_id)
        return ArchitectureGraphResponse(
            nodes=result["nodes"],
            edges=result["edges"],
        )
    except Exception as e:
        await graph_store.log_error("get_architecture", str(e), project_id=project_id)
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/api/projects/{project_id}/architecture/{node_id}/components",
    response_model=ArchNodeComponentsResponse,
)
async def get_arch_node_components(project_id: str, node_id: str):
    """Get the fine-grained components inside an architectural node (drill-down)."""
    try:
        result = await graph_store.get_arch_node_components(project_id, node_id)
        return ArchNodeComponentsResponse(
            components=result["components"],
            relationships=result["relationships"],
        )
    except Exception as e:
        await graph_store.log_error(
            "get_arch_node_components", str(e), project_id=project_id
        )
        raise HTTPException(status_code=500, detail=str(e))


# Component endpoints
@router.get("/api/components/{component_id}", response_model=ComponentResponse)
async def get_component(component_id: str):
    """Get component details."""
    component = await graph_store.get_component(component_id)
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")

    relationships = await graph_store.get_all_relationships(
        component.project_id, component_id
    )

    return ComponentResponse(component=component, relationships=relationships)


@router.get("/api/components/{component_id}/relationships")
async def get_component_relationships(component_id: str):
    """Get component relationships."""
    component = await graph_store.get_component(component_id)
    if not component:
        raise HTTPException(status_code=404, detail="Component not found")

    relationships = await graph_store.get_all_relationships(
        component.project_id, component_id
    )

    return {"relationships": relationships}


# Chat endpoint
@router.post("/api/chat/message", response_model=ChatMessageResponse)
async def send_chat_message(request: ChatMessageRequest):
    """Send a message to the architecture agent."""
    try:
        # Import here to avoid circular dependency
        from services.agent_service import agent_service

        result = await agent_service.process_message(
            request.project_id, request.message, request.history
        )

        return ChatMessageResponse(
            message=result["message"],
            proposal=result.get("proposal"),
            usage=result.get("usage"),
        )
    except Exception as e:
        await graph_store.log_error(
            "chat_message", str(e), project_id=request.project_id
        )
        raise HTTPException(status_code=500, detail=str(e))


# Proposal endpoints
@router.post("/api/proposals", response_model=ProposalResponse)
async def create_proposal(request: CreateProposalRequest):
    """Create and validate a proposal."""
    try:
        # Import here to avoid circular dependency
        from services.proposal_validator import proposal_validator
        from models.domain import Proposal
        import uuid

        # Create proposal object
        proposal_data = request.proposal
        proposal = Proposal(
            id=str(uuid.uuid4()),
            project_id=request.project_id,
            status="pending",
            **proposal_data,
        )

        # Validate proposal
        validation = await proposal_validator.validate_proposal(proposal)

        # Store proposal with validation result
        proposal.validation_result = validation.model_dump()
        await graph_store.create_proposal(proposal)

        return ProposalResponse(proposal=proposal, validation=validation)
    except Exception as e:
        await graph_store.log_error(
            "create_proposal", str(e), project_id=request.project_id
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/proposals/{proposal_id}", response_model=ProposalResponse)
async def get_proposal(proposal_id: str):
    """Get proposal details."""
    proposal = await graph_store.get_proposal(proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")

    # Convert validation_result back to ValidationResult
    from models.domain import ValidationResult

    validation = ValidationResult(**(proposal.validation_result or {}))

    return ProposalResponse(proposal=proposal, validation=validation)


@router.post("/api/proposals/{proposal_id}/apply")
async def apply_proposal(proposal_id: str, request: ApplyProposalRequest):
    """Apply a proposal to the graph."""
    try:
        proposal = await graph_store.get_proposal(proposal_id)
        if not proposal:
            raise HTTPException(status_code=404, detail="Proposal not found")

        # Create snapshot before applying
        await graph_store.create_snapshot(
            proposal.project_id,
            request.snapshot_name or "Before applying proposal",
            f"Auto-snapshot before applying proposal {proposal_id}",
        )

        # Apply proposal
        await graph_store.apply_proposal(proposal_id)

        # Send WebSocket update
        await websocket_manager.send_message(
            proposal.project_id,
            "proposal_applied",
            {"proposal_id": proposal_id},
        )

        return {"message": "Proposal applied successfully"}
    except Exception as e:
        await graph_store.log_error("apply_proposal", str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api/proposals/{proposal_id}/reject")
async def reject_proposal(proposal_id: str):
    """Reject a proposal."""
    try:
        await graph_store.update_proposal(proposal_id, status="rejected")
        return {"message": "Proposal rejected"}
    except Exception as e:
        await graph_store.log_error("reject_proposal", str(e))
        raise HTTPException(status_code=500, detail=str(e))


# Snapshot endpoints
@router.get("/api/projects/{project_id}/snapshots", response_model=SnapshotListResponse)
async def list_snapshots(project_id: str):
    """List all snapshots for a project."""
    snapshots = await graph_store.list_snapshots(project_id)
    return SnapshotListResponse(snapshots=snapshots)


@router.post("/api/snapshots/{snapshot_id}/restore")
async def restore_snapshot(snapshot_id: str):
    """Restore a snapshot."""
    try:
        await graph_store.restore_snapshot(snapshot_id)
        return {"message": "Snapshot restored successfully"}
    except Exception as e:
        await graph_store.log_error("restore_snapshot", str(e))
        raise HTTPException(status_code=500, detail=str(e))


# Spec endpoints
@router.post("/api/specs/generate", response_model=SpecResponse)
async def generate_spec(request: GenerateSpecRequest):
    """Generate an implementation spec from a proposal."""
    try:
        # Import here to avoid circular dependency
        from services.spec_generator import spec_generator

        spec = await spec_generator.generate(request.project_id, request.proposal_id)

        return SpecResponse(spec=spec)
    except Exception as e:
        await graph_store.log_error(
            "generate_spec", str(e), project_id=request.project_id
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/specs", response_model=SpecListResponse)
async def list_specs(project_id: str):
    """List all specs for a project."""
    specs = await graph_store.list_specs(project_id)
    return SpecListResponse(specs=specs)


@router.get("/api/specs/{spec_id}", response_model=SpecResponse)
async def get_spec(spec_id: str):
    """Get spec details."""
    spec = await graph_store.get_spec(spec_id)
    if not spec:
        raise HTTPException(status_code=404, detail="Spec not found")
    return SpecResponse(spec=spec)
