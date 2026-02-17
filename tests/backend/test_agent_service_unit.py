from services.agent_service import AgentService


def test_extracts_and_normalizes_proposal_from_json_block():
    service = AgentService()
    response_text = """
    Here's an architecture update:
    ```json
    {
      "feature_name": "Caching Layer",
      "description": "Add a read-through cache",
      "reasoning": "Reduce DB load",
      "affected_subsystems": ["API", "Data"],
      "new_components": [
        {
          "name": "CacheService",
          "type": "class",
          "file_path": "backend/services/cache_service.py",
          "subsystem": "Data",
          "architectural_layer": "service",
          "responsibility": "Cache user profiles"
        }
      ],
      "new_relationships": [
        {
          "source": "UserService",
          "target": "CacheService",
          "type": "calls",
          "semantic_relationship": "uses cache first"
        }
      ],
      "implementation_order": ["Create CacheService", "Wire into UserService"]
    }
    ```
    """

    proposal = service._extract_proposal(response_text)
    assert proposal is not None
    assert proposal["feature_name"] == "Caching Layer"
    assert proposal["new_components"][0]["name"] == "CacheService"
    assert proposal["new_components"][0]["layer"] == "service"
    assert proposal["new_relationships"][0]["source_name"] == "UserService"
    assert proposal["new_relationships"][0]["target_name"] == "CacheService"


def test_returns_none_for_malformed_proposal_json():
    service = AgentService()
    malformed = "```json\n{ this is not valid json }\n```"
    proposal = service._extract_proposal(malformed)
    assert proposal is None


async def test_build_architecture_context_handles_datetime_fields(monkeypatch):
    from datetime import datetime, UTC

    from models.domain import (
        Project,
        SystemMetadata,
        ArchitecturalNode,
        ArchitecturalEdge,
    )

    service = AgentService()

    project = Project(
        id="proj-1",
        name="Test",
        path="/tmp/test",
        status="indexed",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    metadata = SystemMetadata(
        id="meta-1",
        project_id="proj-1",
        concerns=[],
    )

    node = ArchitecturalNode(
        id="node-1",
        project_id="proj-1",
        name="API Layer",
        description="Handles requests",
        node_type="layer",
        component_ids=[],
        metadata={},
        created_at=datetime.now(UTC),
    )

    edge = ArchitecturalEdge(
        id="edge-1",
        project_id="proj-1",
        source_node_id="node-1",
        target_node_id="node-1",
        label="depends on",
        description="self edge for test",
        metadata={},
        created_at=datetime.now(UTC),
    )

    async def fake_get_project(_project_id):
        return project

    async def fake_get_system_metadata(_project_id):
        return metadata

    async def fake_get_architecture(_project_id):
        return {"nodes": [node], "edges": [edge]}

    from services import agent_service as agent_service_module

    monkeypatch.setattr(agent_service_module.graph_store, "get_project", fake_get_project)
    monkeypatch.setattr(
        agent_service_module.graph_store, "get_system_metadata", fake_get_system_metadata
    )
    monkeypatch.setattr(
        agent_service_module.graph_store, "get_architectural_graph", fake_get_architecture
    )

    context = await service._build_architecture_context("proj-1", context=None)
    assert context["project"]["id"] == "proj-1"
    assert len(context["architecture_nodes"]) == 1
