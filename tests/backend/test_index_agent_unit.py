"""Unit tests for the index-agent compatibility wrapper."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from models.domain import Component, Relationship


@pytest.mark.asyncio
async def test_build_structural_summary_contains_modules_and_import_graph(monkeypatch):
    import services.index_agent as agent_module

    fake_components = [
        Component(
            id="proj::api.routes",
            project_id="proj",
            name="api.routes",
            type="module",
            file_path="api/routes.py",
        ),
        Component(
            id="proj::services.auth",
            project_id="proj",
            name="services.auth",
            type="module",
            file_path="services/auth.py",
        ),
        Component(
            id="proj::services.auth::AuthService",
            project_id="proj",
            name="AuthService",
            type="class",
            file_path="services/auth.py",
        ),
    ]
    fake_relationships = [
        Relationship(
            id="r1",
            project_id="proj",
            source_id="proj::api.routes",
            target_id="proj::services.auth",
            type="imports",
        )
    ]

    fake_store = MagicMock()
    fake_store.get_all_components = AsyncMock(return_value=fake_components)
    fake_store.get_all_relationships = AsyncMock(return_value=fake_relationships)
    monkeypatch.setattr(agent_module, "graph_store", fake_store)

    summary = await agent_module._build_structural_summary("proj")
    assert "2 modules" in summary
    assert "Import graph" in summary
    assert "api/routes.py" in summary


def test_parse_architecture_output_parses_json():
    import services.index_agent as agent_module

    nodes, edges = agent_module._parse_architecture_output(
        json.dumps(
            {
                "nodes": [
                    {
                        "name": "API Layer",
                        "description": "desc",
                        "node_type": "layer",
                        "component_names": [],
                        "metadata": {},
                    }
                ],
                "edges": [],
            }
        ),
        {"project_id": "proj"},
    )
    assert len(nodes) == 1
    assert nodes[0]["name"] == "API Layer"
    assert edges == []


def test_route_after_analyze():
    from services.index_agent import route_after_analyze

    assert route_after_analyze({"status": "exploring"}) == "explore"
    assert route_after_analyze({"status": "synthesizing"}) == "synthesize"


class TestExploreAgent:
    def test_read_files_handles_missing_file(self, tmp_path):
        from services.index_agent import ExploreAgent

        agent = ExploreAgent()
        result = agent._read_files(["missing.py"], str(tmp_path))
        assert "file not found" in result

    @pytest.mark.asyncio
    async def test_explore_returns_no_readable_message(self, tmp_path):
        from services.index_agent import ExploreAgent

        agent = ExploreAgent()
        result = await agent.explore(["missing.py"], "question", str(tmp_path))
        assert "No readable code found" in result


@pytest.mark.asyncio
async def test_index_agent_delegates_to_runtime_analyzer(monkeypatch):
    import services.index_agent as agent_module

    runtime_analyzer = MagicMock()
    runtime_analyzer.analyze = AsyncMock()
    monkeypatch.setattr(agent_module, "runtime_architecture_analyzer", runtime_analyzer)

    agent = agent_module.IndexAgent()
    await agent.analyze("test-project")

    runtime_analyzer.analyze.assert_awaited_once_with("test-project")


def test_graph_compiles_compatibility():
    from services.index_agent import build_index_agent_graph

    assert build_index_agent_graph() is not None
