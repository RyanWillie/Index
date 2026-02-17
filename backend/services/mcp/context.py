"""Project-context resolution for MCP tools/resources/prompts."""
from __future__ import annotations

from typing import Optional

from database.graph_store import graph_store
from models.domain import Project


class MCPContextError(ValueError):
    """Raised when MCP context resolution fails."""


async def resolve_project(project_id: Optional[str] = None) -> Project:
    """Resolve the effective project for an MCP call.

    Resolution order:
    1. Explicit ``project_id`` argument
    2. Persisted current project in app settings (``ui.current_project_id``)
    """
    explicit_id = (project_id or "").strip()
    candidate = explicit_id

    if not candidate:
        candidate = (await graph_store.get_current_project_id()) or ""

    candidate = candidate.strip()
    if not candidate:
        raise MCPContextError(
            "No open project selected. Set /api/projects/current or pass project_id explicitly."
        )

    project = await graph_store.get_project(candidate)
    if not project:
        if not explicit_id:
            # Clear stale current-project pointer.
            await graph_store.set_current_project_id("")
        raise MCPContextError(f"Project not found: {candidate}")

    return project
