"""Request models for API endpoints."""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class IndexProjectRequest(BaseModel):
    """Request to index a new project."""

    path: str
    name: Optional[str] = None


class ChatMessageRequest(BaseModel):
    """Request to send a chat message to the agent."""

    project_id: str
    message: str
    history: List[Dict[str, str]] = Field(default_factory=list)
    context: Optional[Dict[str, Any]] = None


class ChatStreamStartRequest(BaseModel):
    """Request to start a streamed chat response."""

    project_id: str
    message: str
    history: List[Dict[str, str]] = Field(default_factory=list)
    context: Optional[Dict[str, Any]] = None


class UpdateChatMessageMetadataRequest(BaseModel):
    """Request to patch chat message metadata."""

    metadata: Dict[str, Any] = Field(default_factory=dict)


class CreateProposalRequest(BaseModel):
    """Request to create and validate a proposal."""

    project_id: str
    proposal: Dict[str, Any]


class ApplyProposalRequest(BaseModel):
    """Request to apply a proposal."""

    snapshot_name: Optional[str] = "Before applying proposal"


class GenerateSpecRequest(BaseModel):
    """Request to generate an implementation spec."""

    project_id: str
    proposal_id: str


class RestoreSnapshotRequest(BaseModel):
    """Request to restore a snapshot."""

    snapshot_id: str


class SetDefaultRuntimeProviderRequest(BaseModel):
    """Request to set the default terminal runtime provider."""

    provider_id: str


class SetCurrentProjectRequest(BaseModel):
    """Request to set the currently open project for MCP default targeting."""

    project_id: str
