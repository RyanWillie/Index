import uuid

import pytest

from database.connection import db
from database.graph_store import graph_store
from services.mcp.context import MCPContextError, resolve_project


@pytest.mark.asyncio
async def test_resolve_project_uses_current_project_when_not_explicit():
    db.initialize_schema()

    project = await graph_store.create_project(
        name="MCP Context Test",
        path=f"/tmp/mcp-context-{uuid.uuid4().hex}",
    )
    await graph_store.update_project(project.id, status="indexed")
    await graph_store.set_current_project_id(project.id)

    resolved = await resolve_project()
    assert resolved.id == project.id


@pytest.mark.asyncio
async def test_resolve_project_prefers_explicit_project_id():
    db.initialize_schema()

    current = await graph_store.create_project(
        name="MCP Current",
        path=f"/tmp/mcp-current-{uuid.uuid4().hex}",
    )
    explicit = await graph_store.create_project(
        name="MCP Explicit",
        path=f"/tmp/mcp-explicit-{uuid.uuid4().hex}",
    )
    await graph_store.update_project(current.id, status="indexed")
    await graph_store.update_project(explicit.id, status="indexed")
    await graph_store.set_current_project_id(current.id)

    resolved = await resolve_project(explicit.id)
    assert resolved.id == explicit.id


@pytest.mark.asyncio
async def test_resolve_project_raises_when_no_current_project():
    db.initialize_schema()
    await graph_store.set_current_project_id("")

    with pytest.raises(MCPContextError, match="No open project selected"):
        await resolve_project()


@pytest.mark.asyncio
async def test_resolve_project_clears_stale_current_project_pointer():
    db.initialize_schema()
    await graph_store.set_current_project_id("stale-project-id")

    with pytest.raises(MCPContextError, match="Project not found"):
        await resolve_project()

    assert await graph_store.get_current_project_id() is None
