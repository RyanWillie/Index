import pytest

from database.connection import db
from database.graph_store import graph_store
from models.domain import Component
from services.runtime.mcp_tools import MCPToolError, mcp_tools


@pytest.mark.asyncio
async def test_component_lookup_rejects_cross_project_component_id(tmp_path):
    db.initialize_schema()

    project_a = await graph_store.create_project(
        name="Runtime MCP Security A",
        path=str(tmp_path / "a"),
    )
    project_b = await graph_store.create_project(
        name="Runtime MCP Security B",
        path=str(tmp_path / "b"),
    )
    await graph_store.update_project(project_a.id, status="indexed")
    await graph_store.update_project(project_b.id, status="indexed")

    component_b = Component(
        id=f"{project_b.id}::mod",
        project_id=project_b.id,
        name="pkg.mod",
        type="module",
        file_path="pkg/mod.py",
        metadata={},
    )
    await graph_store.create_component(component_b)

    with pytest.raises(MCPToolError, match="Component not found"):
        await mcp_tools.component_lookup(project_id=project_a.id, name_or_id=component_b.id)


@pytest.mark.asyncio
async def test_relationship_neighbors_rejects_cross_project_component_id(tmp_path):
    db.initialize_schema()

    project_a = await graph_store.create_project(
        name="Runtime MCP Neighbors A",
        path=str(tmp_path / "a"),
    )
    project_b = await graph_store.create_project(
        name="Runtime MCP Neighbors B",
        path=str(tmp_path / "b"),
    )
    await graph_store.update_project(project_a.id, status="indexed")
    await graph_store.update_project(project_b.id, status="indexed")

    component_b = Component(
        id=f"{project_b.id}::only",
        project_id=project_b.id,
        name="only",
        type="module",
        file_path="only.py",
        metadata={},
    )
    await graph_store.create_component(component_b)

    with pytest.raises(MCPToolError, match="Component not found"):
        await mcp_tools.relationship_neighbors(
            project_id=project_a.id,
            component_id=component_b.id,
            depth=1,
        )

