"""REST API routes."""
import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect, Request

from models.requests import (
    IndexProjectRequest,
    ChatMessageRequest,
    ChatStreamStartRequest,
    UpdateChatMessageMetadataRequest,
    CreateProposalRequest,
    ApplyProposalRequest,
    GenerateSpecRequest,
    SetDefaultRuntimeProviderRequest,
    SetCurrentProjectRequest,
)
from models.responses import (
    HealthResponse,
    IndexProjectResponse,
    ProjectResponse,
    GraphResponse,
    ComponentResponse,
    SystemMetadataResponse,
    ChatMessageResponse,
    ChatHistoryResponse,
    ChatStreamStartResponse,
    ChatMessageMetadataResponse,
    ProposalResponse,
    SpecResponse,
    SpecListResponse,
    SnapshotListResponse,
    ArchitectureGraphResponse,
    ArchNodeComponentsResponse,
    RuntimeProvidersResponse,
    RuntimeProviderResponse,
    RuntimeSessionResponse,
    RuntimeDefaultProviderResponse,
    CurrentProjectResponse,
    MCPStatusResponse,
    ErrorResponse,
)
from database.graph_store import graph_store
from api.websocket import websocket_manager
from config import settings

router = APIRouter()


async def _ensure_chat_enabled(project_status: str) -> Optional[str]:
    """Return disabled reason when chat should not be available."""
    from services.runtime.session_manager import runtime_session_manager

    return await runtime_session_manager.get_chat_disabled_reason(project_status)


async def _start_stream_task(
    project_id: str,
    request_id: str,
    assistant_message_id: str,
    message: str,
    history: list[dict],
    context: Optional[dict],
) -> None:
    """Run agent stream and mirror output to DB + websocket."""
    from services.agent_service import agent_service
    from services.chat_stream_manager import chat_stream_manager

    assistant_content = ""

    async def on_chunk(chunk: str) -> None:
        nonlocal assistant_content
        assistant_content += chunk
        await graph_store.update_chat_message_content(assistant_message_id, assistant_content)
        await websocket_manager.send_message(
            project_id,
            "chat_stream_chunk",
            {
                "request_id": request_id,
                "assistant_message_id": assistant_message_id,
                "chunk": chunk,
                "content": assistant_content,
            },
        )

    try:
        result = await agent_service.stream_message(
            project_id=project_id,
            message=message,
            history=history,
            context=context,
            on_chunk=on_chunk,
        )

        final_content = result["message"]
        if final_content != assistant_content:
            await graph_store.update_chat_message_content(assistant_message_id, final_content)
            assistant_content = final_content

        metadata_updates: Dict[str, Any] = {
            "status": "completed",
            "request_id": request_id,
        }
        if result.get("usage"):
            metadata_updates["usage"] = result["usage"]
        if result.get("proposal"):
            metadata_updates["proposal"] = result["proposal"]
        await graph_store.update_chat_message_metadata(assistant_message_id, metadata_updates)

        await websocket_manager.send_message(
            project_id,
            "chat_stream_completed",
            {
                "request_id": request_id,
                "assistant_message_id": assistant_message_id,
                "content": assistant_content,
                "proposal": result.get("proposal"),
                "usage": result.get("usage"),
            },
        )
    except asyncio.CancelledError:
        await graph_store.update_chat_message_metadata(
            assistant_message_id,
            {
                "status": "canceled",
                "request_id": request_id,
                "content_length": len(assistant_content),
            },
        )
        await websocket_manager.send_message(
            project_id,
            "chat_stream_canceled",
            {
                "request_id": request_id,
                "assistant_message_id": assistant_message_id,
                "content": assistant_content,
            },
        )
        raise
    except Exception as exc:
        await graph_store.update_chat_message_metadata(
            assistant_message_id,
            {
                "status": "error",
                "request_id": request_id,
                "error": str(exc),
            },
        )
        await websocket_manager.send_message(
            project_id,
            "chat_stream_error",
            {
                "request_id": request_id,
                "assistant_message_id": assistant_message_id,
                "error": str(exc),
            },
        )
    finally:
        await chat_stream_manager.unregister(request_id)


# Health check
@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(status="healthy", version="1.0.0")


# Runtime endpoints
@router.get("/api/runtime/providers", response_model=RuntimeProvidersResponse)
async def get_runtime_providers():
    """Get terminal runtime providers and default selection."""
    from services.runtime.session_manager import runtime_session_manager

    providers = await runtime_session_manager.list_providers()
    default_provider = await runtime_session_manager.get_default_provider()
    return RuntimeProvidersResponse(
        providers=[RuntimeProviderResponse(**provider) for provider in providers],
        default_provider=default_provider,
    )


@router.put(
    "/api/runtime/default-provider",
    response_model=RuntimeDefaultProviderResponse,
)
async def set_default_runtime_provider(request: SetDefaultRuntimeProviderRequest):
    """Persist default terminal runtime provider."""
    from services.runtime.session_manager import runtime_session_manager

    try:
        provider_id = await runtime_session_manager.set_default_provider(
            request.provider_id
        )
        return RuntimeDefaultProviderResponse(default_provider=provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        await graph_store.log_error("set_default_runtime_provider", str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


@router.get(
    "/api/projects/{project_id}/runtime-session",
    response_model=RuntimeSessionResponse,
)
async def get_runtime_session(project_id: str):
    """Get runtime session state for a project."""
    from services.runtime.session_manager import runtime_session_manager

    project = await graph_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    snapshot = await runtime_session_manager.get_session_snapshot(project_id)
    return RuntimeSessionResponse(**snapshot)


@router.post(
    "/api/projects/{project_id}/runtime-session/reset",
    response_model=RuntimeSessionResponse,
)
async def reset_runtime_session(project_id: str):
    """Reset runtime session state for a project."""
    from services.runtime.session_manager import runtime_session_manager

    project = await graph_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    snapshot = await runtime_session_manager.reset_session(project_id)
    return RuntimeSessionResponse(**snapshot)


@router.post("/internal/runtime/mcp/{project_id}")
async def runtime_mcp_endpoint(project_id: str, request: Request):
    """Internal MCP bridge endpoint for runtime providers."""
    from services.runtime.architecture_mcp_server import architecture_mcp_server

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Payload must be an object")

    return await architecture_mcp_server.handle_payload(payload, project_id)


# WebSocket endpoint
@router.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket endpoint for real-time updates."""
    from services.chat_stream_manager import chat_stream_manager

    await websocket_manager.connect(websocket, project_id)
    try:
        while True:
            payload = await websocket.receive_text()

            # Keep-alive ping or unknown payload
            if not payload:
                continue

            try:
                message = json.loads(payload)
            except json.JSONDecodeError:
                continue

            message_type = message.get("type")
            if message_type == "chat_cancel":
                request_id = (message.get("data") or {}).get("request_id")
                if request_id:
                    await chat_stream_manager.cancel(str(request_id))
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

        normalized_path = str(Path(request.path).expanduser().resolve())
        existing_project = await graph_store.find_project_by_path(normalized_path)
        if existing_project and existing_project.status == "indexed":
            await graph_store.set_current_project_id(existing_project.id)
            return IndexProjectResponse(
                project=existing_project,
                message="Project already indexed",
            )

        if existing_project and existing_project.status in {"indexing", "analyzing"}:
            await graph_store.set_current_project_id(existing_project.id)
            return IndexProjectResponse(
                project=existing_project,
                message="Project indexing already in progress",
            )

        # Create project
        name = request.name or Path(normalized_path).name
        project = await graph_store.create_project(name, normalized_path)
        await graph_store.set_current_project_id(project.id)

        # Start indexing in background
        background_tasks.add_task(
            indexer_service.index_project, project.id, normalized_path
        )

        return IndexProjectResponse(project=project, message="Indexing started")
    except Exception as e:
        await graph_store.log_error("index_project", str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/projects/current", response_model=CurrentProjectResponse)
async def get_current_project():
    """Get current active project used as default MCP project context."""
    project_id = await graph_store.get_current_project_id()
    if not project_id:
        return CurrentProjectResponse(project_id=None, project=None)

    project = await graph_store.get_project(project_id)
    if not project:
        # Clear stale pointer.
        await graph_store.set_current_project_id("")
        return CurrentProjectResponse(project_id=None, project=None)

    return CurrentProjectResponse(project_id=project.id, project=project)


@router.put("/api/projects/current", response_model=CurrentProjectResponse)
async def set_current_project(request: SetCurrentProjectRequest):
    """Set current active project used as default MCP project context."""
    project = await graph_store.get_project(request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    await graph_store.set_current_project_id(project.id)
    return CurrentProjectResponse(project_id=project.id, project=project)


@router.get("/api/mcp/status", response_model=MCPStatusResponse)
async def get_mcp_status():
    """Return MCP server status for diagnostics and setup validation."""
    from services.mcp.server import get_mcp_status as _get_mcp_status

    status = _get_mcp_status()
    return MCPStatusResponse(
        **status,
        mcp_endpoint=f"http://{settings.host}:{settings.port}/mcp",
    )


@router.get("/api/projects/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: str):
    """Get project details."""
    project = await graph_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await graph_store.set_current_project_id(project.id)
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


# Chat endpoints
@router.get("/api/projects/{project_id}/chat-history", response_model=ChatHistoryResponse)
async def get_chat_history(project_id: str):
    """Get persisted chat history and whether chat is currently enabled."""
    project = await graph_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    disabled_reason = await _ensure_chat_enabled(project.status)
    messages = await graph_store.list_chat_history(project_id)
    return ChatHistoryResponse(
        messages=messages,
        chat_enabled=disabled_reason is None,
        disabled_reason=disabled_reason,
    )


@router.post("/api/chat/stream/start", response_model=ChatStreamStartResponse)
async def start_chat_stream(request: ChatStreamStartRequest):
    """Start a streamed chat response over the project websocket."""
    from services.chat_stream_manager import ActiveChatStream, chat_stream_manager

    project = await graph_store.get_project(request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    disabled_reason = await _ensure_chat_enabled(project.status)
    if disabled_reason:
        raise HTTPException(status_code=400, detail=disabled_reason)

    request_id = str(uuid.uuid4())
    user_message = await graph_store.create_chat_message(
        project_id=request.project_id,
        role="user",
        content=request.message,
        metadata={"request_id": request_id},
    )
    assistant_message = await graph_store.create_chat_message(
        project_id=request.project_id,
        role="assistant",
        content="",
        metadata={"status": "streaming", "request_id": request_id},
    )

    task = asyncio.create_task(
        _start_stream_task(
            project_id=request.project_id,
            request_id=request_id,
            assistant_message_id=assistant_message.id,
            message=request.message,
            history=request.history,
            context=request.context,
        )
    )
    await chat_stream_manager.register(
        ActiveChatStream(
            request_id=request_id,
            project_id=request.project_id,
            user_message_id=user_message.id,
            assistant_message_id=assistant_message.id,
            task=task,
        )
    )

    await websocket_manager.send_message(
        request.project_id,
        "chat_stream_started",
        {
            "request_id": request_id,
            "user_message_id": user_message.id,
            "assistant_message_id": assistant_message.id,
        },
    )

    return ChatStreamStartResponse(
        request_id=request_id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
    )


@router.patch(
    "/api/chat/messages/{message_id}/metadata",
    response_model=ChatMessageMetadataResponse,
)
async def patch_chat_message_metadata(
    message_id: str, request: UpdateChatMessageMetadataRequest
):
    """Patch metadata fields on a persisted chat message."""
    try:
        message = await graph_store.update_chat_message_metadata(
            message_id, request.metadata
        )
        return ChatMessageMetadataResponse(message=message)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        await graph_store.log_error("patch_chat_message_metadata", str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/api/chat/message", response_model=ChatMessageResponse)
async def send_chat_message(request: ChatMessageRequest):
    """Compatibility endpoint for non-streaming chat requests."""
    assistant_message_id: Optional[str] = None
    try:
        from services.agent_service import agent_service

        project = await graph_store.get_project(request.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        disabled_reason = await _ensure_chat_enabled(project.status)
        if disabled_reason:
            raise HTTPException(status_code=400, detail=disabled_reason)

        await graph_store.create_chat_message(
            project_id=request.project_id,
            role="user",
            content=request.message,
            metadata={"mode": "sync"},
        )
        assistant_message = await graph_store.create_chat_message(
            project_id=request.project_id,
            role="assistant",
            content="",
            metadata={"status": "pending", "mode": "sync"},
        )
        assistant_message_id = assistant_message.id

        result = await agent_service.process_message(
            project_id=request.project_id,
            message=request.message,
            history=request.history,
            context=request.context,
        )

        await graph_store.update_chat_message_content(
            assistant_message.id, result.get("message", "")
        )
        metadata_updates: Dict[str, Any] = {"status": "completed", "mode": "sync"}
        if result.get("usage"):
            metadata_updates["usage"] = result["usage"]
        if result.get("proposal"):
            metadata_updates["proposal"] = result["proposal"]
        await graph_store.update_chat_message_metadata(assistant_message.id, metadata_updates)

        return ChatMessageResponse(
            message=result["message"],
            proposal=result.get("proposal"),
            usage=result.get("usage"),
        )
    except HTTPException:
        raise
    except Exception as exc:
        if assistant_message_id:
            await graph_store.update_chat_message_metadata(
                assistant_message_id,
                {"status": "error", "mode": "sync", "error": str(exc)},
            )
        await graph_store.log_error(
            "chat_message",
            str(exc),
            project_id=request.project_id,
        )
        raise HTTPException(status_code=500, detail=str(exc))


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
