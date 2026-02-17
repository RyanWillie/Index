"""Pydantic schemas for MCP tool argument validation."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ProposalPayloadSchema(BaseModel):
    """Flexible proposal payload shape expected by proposal tools."""

    feature_name: str = Field(min_length=1)
    description: str = ""
    reasoning: str = ""
    affected_subsystems: List[str] = Field(default_factory=list)
    new_components: List[Dict[str, Any]] = Field(default_factory=list)
    modified_components: List[Dict[str, Any]] = Field(default_factory=list)
    new_relationships: List[Dict[str, Any]] = Field(default_factory=list)
    data_flow_changes: List[Dict[str, Any]] = Field(default_factory=list)
    implementation_order: List[str] = Field(default_factory=list)

    model_config = {
        "extra": "allow",
    }


class ProposalApplySchema(BaseModel):
    proposal_id: str = Field(min_length=1)
    snapshot_name: Optional[str] = None


class SpecGenerateSchema(BaseModel):
    proposal_id: str = Field(min_length=1)


class SpecGetSchema(BaseModel):
    spec_id: str = Field(min_length=1)
