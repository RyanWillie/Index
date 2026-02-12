"""Domain models for the application."""
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class Component(BaseModel):
    """Represents a code component (class, function, etc.)."""

    id: str
    project_id: str
    name: str
    type: str  # 'class', 'function', 'module', 'method', 'component', 'interface', 'type_alias', 'hook', 'enum'
    file_path: str
    line_number: Optional[int] = None
    language: Optional[str] = None  # 'python', 'typescript', 'javascript'
    subsystem: Optional[str] = None
    layer: Optional[str] = None
    code_snippet: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class Relationship(BaseModel):
    """Represents a relationship between components."""

    id: str
    project_id: str
    source_id: str
    target_id: str
    type: str  # 'imports', 'calls', 'inherits', 'uses'
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class Subsystem(BaseModel):
    """Represents a subsystem in the architecture."""

    name: str
    responsibility: str
    components: List[str] = Field(default_factory=list)


class Layer(BaseModel):
    """Represents a layer in the architecture."""

    name: str
    level: int
    components: List[str] = Field(default_factory=list)


class DataFlow(BaseModel):
    """Represents a data flow in the system."""

    from_subsystem: str
    to_subsystem: str
    description: str
    data_type: Optional[str] = None


class Pattern(BaseModel):
    """Represents an architectural pattern."""

    name: str
    description: str
    components: List[str] = Field(default_factory=list)


class SystemMetadata(BaseModel):
    """System-level metadata from semantic analysis."""

    id: str
    project_id: str
    subsystems: List[Subsystem] = Field(default_factory=list)
    layers: List[Layer] = Field(default_factory=list)
    data_flows: List[DataFlow] = Field(default_factory=list)
    patterns: List[Pattern] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None


class Project(BaseModel):
    """Represents a project being analyzed."""

    id: str
    name: str
    path: str
    status: str  # 'indexing', 'indexed', 'analyzing', 'ready', 'error'
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class Snapshot(BaseModel):
    """Represents a snapshot of the system state."""

    id: str
    project_id: str
    name: str
    description: Optional[str] = None
    graph_state: Dict[str, Any]  # Serialized graph state
    created_at: Optional[datetime] = None


class NewComponent(BaseModel):
    """Represents a new component to be created."""

    name: str
    type: str
    file_path: str
    subsystem: str
    layer: str
    description: str
    implementation_notes: Optional[str] = None


class ModifiedComponent(BaseModel):
    """Represents a component to be modified."""

    component_id: str
    changes: str
    reasoning: str


class NewRelationship(BaseModel):
    """Represents a new relationship to be created."""

    source_name: str
    target_name: str
    type: str
    description: str


class Proposal(BaseModel):
    """Represents an architectural change proposal."""

    id: str
    project_id: str
    feature_name: str
    description: str
    reasoning: str
    affected_subsystems: List[str] = Field(default_factory=list)
    new_components: List[NewComponent] = Field(default_factory=list)
    modified_components: List[ModifiedComponent] = Field(default_factory=list)
    new_relationships: List[NewRelationship] = Field(default_factory=list)
    data_flow_changes: List[DataFlow] = Field(default_factory=list)
    implementation_order: List[str] = Field(default_factory=list)
    validation_result: Optional[Dict[str, Any]] = None
    status: str  # 'pending', 'applied', 'rejected'
    created_at: Optional[datetime] = None
    applied_at: Optional[datetime] = None


class Spec(BaseModel):
    """Represents an implementation specification."""

    id: str
    project_id: str
    proposal_id: Optional[str] = None
    title: str
    content: str  # Markdown content
    created_at: Optional[datetime] = None


class ChatHistoryMessage(BaseModel):
    """Represents a persisted chat message for a project."""

    id: str
    project_id: str
    role: str  # 'user' | 'assistant' | 'system'
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class ValidationResult(BaseModel):
    """Represents the result of proposal validation."""

    valid: bool
    issues: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ArchitecturalNode(BaseModel):
    """Represents a high-level architectural grouping of components."""

    id: str
    project_id: str
    name: str  # e.g., "API Layer", "Auth Service"
    description: str  # What this group does
    node_type: str  # 'subsystem', 'service', 'layer', 'module_group'
    component_ids: List[str] = Field(default_factory=list)  # IDs of child components
    metadata: Dict[str, Any] = Field(default_factory=dict)  # patterns, concerns, etc.
    created_at: Optional[datetime] = None


class ArchitecturalEdge(BaseModel):
    """Represents a relationship between architectural nodes."""

    id: str
    project_id: str
    source_node_id: str  # Architectural node ID
    target_node_id: str  # Architectural node ID
    label: str  # e.g., "depends on", "sends data to"
    description: str  # Semantic explanation
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
