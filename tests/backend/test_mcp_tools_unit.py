from __future__ import annotations

from pathlib import Path

import pytest

from database.connection import db
from database.graph_store import graph_store
from models.domain import ArchitecturalEdge, ArchitecturalNode, Component, Relationship
from services.mcp import tools as mcp_tools


async def _seed_project(project_root: Path):
    project = await graph_store.create_project(
        name="MCP Tools Test",
        path=str(project_root),
    )
    await graph_store.update_project(project.id, status="indexed")
    await graph_store.set_current_project_id(project.id)

    (project_root / "src").mkdir(parents=True, exist_ok=True)
    (project_root / "src" / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    (project_root / "src" / "b.py").write_text("def b():\n    return a()\n", encoding="utf-8")

    comp_a = Component(
        id=f"{project.id}::a",
        project_id=project.id,
        name="src.a",
        type="module",
        file_path="src/a.py",
        language="python",
        subsystem="core",
        layer="application",
        metadata={},
    )
    comp_b = Component(
        id=f"{project.id}::b",
        project_id=project.id,
        name="src.b",
        type="module",
        file_path="src/b.py",
        language="python",
        subsystem="api",
        layer="application",
        metadata={},
    )
    await graph_store.create_component(comp_a)
    await graph_store.create_component(comp_b)

    relationship = Relationship(
        id=f"{comp_b.id}->imports->{comp_a.id}",
        project_id=project.id,
        source_id=comp_b.id,
        target_id=comp_a.id,
        type="imports",
        metadata={},
    )
    await graph_store.create_relationship(relationship)

    return project, comp_a, comp_b


@pytest.mark.asyncio
async def test_architecture_bootstrap_returns_bounded_summary(tmp_path: Path):
    db.initialize_schema()
    project, _comp_a, _comp_b = await _seed_project(tmp_path)

    payload = await mcp_tools.architecture_bootstrap(detail_level="quick")

    assert payload["project"]["id"] == project.id
    assert payload["counts"]["components"] >= 2
    assert "component_breakdown" in payload
    assert "top_hubs" in payload
    assert "architecture" in payload
    assert "context_pack" in payload
    assert "summary" in payload["context_pack"]
    assert "hotspots" in payload["context_pack"]


@pytest.mark.asyncio
async def test_repo_read_file_blocks_path_escape(tmp_path: Path):
    db.initialize_schema()
    await _seed_project(tmp_path)

    with pytest.raises(Exception, match="escapes project root"):
        await mcp_tools.repo_read_file(path="../outside.txt")


@pytest.mark.asyncio
async def test_proposal_create_then_apply_updates_status(tmp_path: Path):
    db.initialize_schema()
    project, _comp_a, _comp_b = await _seed_project(tmp_path)

    proposal_payload = {
        "feature_name": "Add MCP validation",
        "description": "Validate architecture writes",
        "reasoning": "Need stronger correctness checks",
        "affected_subsystems": ["core"],
        "new_components": [],
        "modified_components": [],
        "new_relationships": [],
        "data_flow_changes": [],
        "implementation_order": ["step1"],
    }

    created = await mcp_tools.proposal_create(proposal=proposal_payload)
    proposal_id = created["proposal"]["id"]

    applied = await mcp_tools.proposal_apply(
        proposal_id=proposal_id,
        project_id=project.id,
        snapshot_name="Before apply in MCP test",
    )

    assert "message" in applied
    assert applied["proposal"]["status"] == "applied"


@pytest.mark.asyncio
async def test_spec_generate_and_get_round_trip(tmp_path: Path):
    db.initialize_schema()
    project, _comp_a, _comp_b = await _seed_project(tmp_path)

    proposal_payload = {
        "feature_name": "Spec generation",
        "description": "Generate a spec",
        "reasoning": "Need implementation plan",
        "affected_subsystems": ["api"],
        "new_components": [],
        "modified_components": [],
        "new_relationships": [],
        "data_flow_changes": [],
        "implementation_order": ["draft", "review"],
    }
    created = await mcp_tools.proposal_create(proposal=proposal_payload, project_id=project.id)
    proposal_id = created["proposal"]["id"]

    generated = await mcp_tools.spec_generate(proposal_id=proposal_id)
    spec_id = generated["spec"]["id"]

    fetched = await mcp_tools.spec_get(spec_id=spec_id, project_id=project.id)
    assert fetched["spec"]["id"] == spec_id
    assert fetched["spec"]["proposal_id"] == proposal_id


@pytest.mark.asyncio
async def test_architecture_graph_limit_keeps_node_edge_consistency(tmp_path: Path):
    db.initialize_schema()
    project, _comp_a, _comp_b = await _seed_project(tmp_path)

    nodes = [
        ArchitecturalNode(
            id="n1",
            project_id=project.id,
            name="N1",
            description="Node 1",
            node_type="layer",
            component_ids=[],
            metadata={},
        ),
        ArchitecturalNode(
            id="n2",
            project_id=project.id,
            name="N2",
            description="Node 2",
            node_type="layer",
            component_ids=[],
            metadata={},
        ),
        ArchitecturalNode(
            id="n3",
            project_id=project.id,
            name="N3",
            description="Node 3",
            node_type="layer",
            component_ids=[],
            metadata={},
        ),
    ]
    edges = [
        ArchitecturalEdge(
            id="e23",
            project_id=project.id,
            source_node_id="n2",
            target_node_id="n3",
            label="depends",
            description="n2 -> n3",
            metadata={},
        ),
        ArchitecturalEdge(
            id="e12",
            project_id=project.id,
            source_node_id="n1",
            target_node_id="n2",
            label="depends",
            description="n1 -> n2",
            metadata={},
        ),
    ]
    await graph_store.store_architectural_nodes(project.id, nodes)
    await graph_store.store_architectural_edges(project.id, edges)

    payload = await mcp_tools.architecture_graph(project_id=project.id, limit=1)
    node_ids = {node["id"] for node in payload["nodes"]}
    assert node_ids == {"n1"}
    assert all(
        edge["source_node_id"] in node_ids and edge["target_node_id"] in node_ids
        for edge in payload["edges"]
    )


@pytest.mark.asyncio
async def test_impact_analysis_rejects_cross_project_component_id(tmp_path: Path):
    db.initialize_schema()
    project, _comp_a, _comp_b = await _seed_project(tmp_path / "p1")

    other_project = await graph_store.create_project(
        name="Other Project",
        path=str(tmp_path / "p2"),
    )
    await graph_store.update_project(other_project.id, status="indexed")
    foreign_component = Component(
        id=f"{other_project.id}::foreign",
        project_id=other_project.id,
        name="foreign.component",
        type="module",
        file_path="foreign.py",
        language="python",
        metadata={},
    )
    await graph_store.create_component(foreign_component)

    with pytest.raises(ValueError, match="No components matched targets"):
        await mcp_tools.impact_analysis(
            targets=[foreign_component.id],
            project_id=project.id,
        )
