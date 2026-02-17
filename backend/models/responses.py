"""Response models for API endpoints."""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from models.domain import (
    Project,
    Component,
    Relationship,
    SystemMetadata,
    Proposal,
    Spec,
    Snapshot,
    ChatHistoryMessage,
    ValidationResult,
    ArchitecturalNode,
    ArchitecturalEdge,
)


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str = "1.0.0"


class IndexProjectResponse(BaseModel):
    """Response after starting project indexing."""

    project: Project
    message: str = "Indexing started"


class ProjectResponse(BaseModel):
    """Response containing project details."""

    project: Project


class GraphResponse(BaseModel):
    """Response containing graph data."""

    components: List[Component]
    relationships: List[Relationship]


class ComponentResponse(BaseModel):
    """Response containing component details."""

    component: Component
    relationships: List[Relationship] = Field(default_factory=list)


class SystemMetadataResponse(BaseModel):
    """Response containing system metadata."""

    metadata: SystemMetadata


class ChatMessageResponse(BaseModel):
    """Response from the agent."""

    message: str
    proposal: Optional[Dict[str, Any]] = None
    usage: Optional[Dict[str, int]] = None


class ChatHistoryResponse(BaseModel):
    """Response containing persisted chat history and availability state."""

    messages: List[ChatHistoryMessage]
    chat_enabled: bool
    disabled_reason: Optional[str] = None


class ChatStreamStartResponse(BaseModel):
    """Response after creating a stream request."""

    request_id: str
    user_message_id: str
    assistant_message_id: str


class ChatMessageMetadataResponse(BaseModel):
    """Response containing the updated chat message."""

    message: ChatHistoryMessage


class ProposalResponse(BaseModel):
    """Response containing proposal details."""

    proposal: Proposal
    validation: ValidationResult


class SpecResponse(BaseModel):
    """Response containing spec details."""

    spec: Spec


class SpecListResponse(BaseModel):
    """Response containing list of specs."""

    specs: List[Spec]


class SnapshotListResponse(BaseModel):
    """Response containing list of snapshots."""

    snapshots: List[Snapshot]


class ArchitectureGraphResponse(BaseModel):
    """Response containing the architectural graph."""

    nodes: List[ArchitecturalNode]
    edges: List[ArchitecturalEdge]


class ArchNodeComponentsResponse(BaseModel):
    """Response containing components inside an architectural node."""

    components: List[Component]
    relationships: List[Relationship]


class RuntimeProviderResponse(BaseModel):
    """Terminal runtime provider status."""

    id: str
    label: str
    available: bool
    binary_path: Optional[str] = None
    reason: Optional[str] = None


class RuntimeProvidersResponse(BaseModel):
    """Runtime providers plus current default selection."""

    providers: List[RuntimeProviderResponse]
    default_provider: Optional[str] = None


class RuntimeSessionResponse(BaseModel):
    """Runtime session details for a project."""

    project_id: str
    provider_id: Optional[str] = None
    has_session: bool
    cli_session_id: Optional[str] = None
    last_used_at: Optional[str] = None


class RuntimeDefaultProviderResponse(BaseModel):
    """Response after changing default provider."""

    default_provider: str


class CurrentProjectResponse(BaseModel):
    """Response containing the currently open project for MCP context."""

    project_id: Optional[str] = None
    project: Optional[Project] = None


class MCPStatusResponse(BaseModel):
    """Response describing whether MCP server is running and reachable."""

    fastmcp_available: bool
    server_initialized: bool
    asgi_app_ready: bool
    session_manager_running: bool = False
    import_error: Optional[str] = None
    asgi_error: Optional[str] = None
    mcp_endpoint: str


class ErrorResponse(BaseModel):
    """Error response."""

    error: str
    detail: Optional[str] = None
