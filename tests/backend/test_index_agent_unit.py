"""Unit tests for the Index Agent (LangGraph orchestrator + Explore Agent)."""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from models.domain import Component, Relationship, ArchitecturalNode, ArchitecturalEdge


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_components():
    """Create sample components for testing."""
    return [
        Component(
            id="proj::api.routes",
            project_id="proj",
            name="api.routes",
            type="module",
            file_path="api/routes.py",
            metadata={"full_path": "/code/api/routes.py"},
        ),
        Component(
            id="proj::api.routes::Router",
            project_id="proj",
            name="Router",
            type="class",
            file_path="api/routes.py",
            metadata={"methods": ["get", "post"], "bases": ["APIRouter"]},
        ),
        Component(
            id="proj::services.auth",
            project_id="proj",
            name="services.auth",
            type="module",
            file_path="services/auth.py",
            metadata={"full_path": "/code/services/auth.py"},
        ),
        Component(
            id="proj::services.auth::AuthService",
            project_id="proj",
            name="AuthService",
            type="class",
            file_path="services/auth.py",
            metadata={"methods": ["login", "logout"], "bases": []},
        ),
        Component(
            id="proj::models.user",
            project_id="proj",
            name="models.user",
            type="module",
            file_path="models/user.py",
            metadata={"full_path": "/code/models/user.py"},
        ),
    ]


@pytest.fixture
def sample_relationships():
    """Create sample relationships for testing."""
    return [
        Relationship(
            id="proj::api.routes->imports->proj::services.auth",
            project_id="proj",
            source_id="proj::api.routes",
            target_id="proj::services.auth",
            type="imports",
        ),
        Relationship(
            id="proj::services.auth->imports->proj::models.user",
            project_id="proj",
            source_id="proj::services.auth",
            target_id="proj::models.user",
            type="imports",
        ),
        Relationship(
            id="proj::api.routes->contains->proj::api.routes::Router",
            project_id="proj",
            source_id="proj::api.routes",
            target_id="proj::api.routes::Router",
            type="contains",
        ),
    ]


# ---------------------------------------------------------------------------
# Structural summary builder tests
# ---------------------------------------------------------------------------

class TestStructuralSummaryBuilder:
    """Tests for _build_structural_summary."""

    @pytest.mark.asyncio
    async def test_builds_summary_with_modules_and_imports(
        self, sample_components, sample_relationships, monkeypatch
    ):
        """Summary should include module listing, class info, and import graph."""
        import services.index_agent as agent_module

        fake_store = MagicMock()
        fake_store.get_all_components = AsyncMock(return_value=sample_components)
        fake_store.get_all_relationships = AsyncMock(return_value=sample_relationships)
        monkeypatch.setattr(agent_module, "graph_store", fake_store)

        summary = await agent_module._build_structural_summary("proj")

        assert "api/routes.py" in summary
        assert "services/auth.py" in summary
        assert "models/user.py" in summary
        assert "class Router" in summary
        assert "class AuthService" in summary
        assert "5 modules" in summary or "3 modules" in summary  # depends on filtering
        assert "Import graph:" in summary

    @pytest.mark.asyncio
    async def test_empty_project_produces_summary(self, monkeypatch):
        """An empty project should produce a valid but minimal summary."""
        import services.index_agent as agent_module

        fake_store = MagicMock()
        fake_store.get_all_components = AsyncMock(return_value=[])
        fake_store.get_all_relationships = AsyncMock(return_value=[])
        monkeypatch.setattr(agent_module, "graph_store", fake_store)

        summary = await agent_module._build_structural_summary("proj")

        assert "0 modules" in summary
        assert "File listing" in summary


# ---------------------------------------------------------------------------
# Architecture output parser tests
# ---------------------------------------------------------------------------

class TestArchitectureOutputParser:
    """Tests for _parse_architecture_output."""

    def test_parses_valid_json(self, monkeypatch):
        """Parser should handle clean JSON output."""
        import services.index_agent as agent_module

        # Mock the component resolution
        monkeypatch.setattr(
            agent_module, "_resolve_component_names", lambda pid, names: ["comp1", "comp2"]
        )

        state = {"project_id": "proj"}
        json_output = json.dumps({
            "nodes": [
                {
                    "name": "API Layer",
                    "description": "Handles HTTP requests",
                    "node_type": "layer",
                    "component_names": ["api.routes", "Router"],
                    "metadata": {"patterns": ["REST"]},
                },
                {
                    "name": "Auth Service",
                    "description": "Authentication logic",
                    "node_type": "service",
                    "component_names": ["services.auth"],
                    "metadata": {},
                },
            ],
            "edges": [
                {
                    "source": "API Layer",
                    "target": "Auth Service",
                    "label": "depends on",
                    "description": "API routes call auth for verification",
                }
            ],
        })

        nodes, edges = agent_module._parse_architecture_output(json_output, state)

        assert len(nodes) == 2
        assert nodes[0]["name"] == "API Layer"
        assert nodes[0]["node_type"] == "layer"
        assert nodes[0]["project_id"] == "proj"
        assert len(nodes[0]["component_ids"]) > 0

        assert len(edges) == 1
        assert edges[0]["label"] == "depends on"
        assert edges[0]["source_node_id"] == nodes[0]["id"]
        assert edges[0]["target_node_id"] == nodes[1]["id"]

    def test_parses_json_in_markdown_code_block(self, monkeypatch):
        """Parser should extract JSON from markdown fences."""
        import services.index_agent as agent_module

        monkeypatch.setattr(
            agent_module, "_resolve_component_names", lambda pid, names: []
        )

        state = {"project_id": "proj"}
        wrapped = '```json\n{"nodes": [{"name": "Test", "description": "d", "node_type": "layer", "component_names": []}], "edges": []}\n```'

        nodes, edges = agent_module._parse_architecture_output(wrapped, state)

        assert len(nodes) == 1
        assert nodes[0]["name"] == "Test"

    def test_handles_invalid_json_gracefully(self, monkeypatch):
        """Parser should return empty results on garbage input."""
        import services.index_agent as agent_module

        monkeypatch.setattr(
            agent_module, "_resolve_component_names", lambda pid, names: []
        )

        state = {"project_id": "proj"}

        nodes, edges = agent_module._parse_architecture_output("not json at all", state)

        assert nodes == []
        assert edges == []

    def test_edge_references_to_missing_nodes_are_dropped(self, monkeypatch):
        """Edges referencing nonexistent node names should be silently dropped."""
        import services.index_agent as agent_module

        monkeypatch.setattr(
            agent_module, "_resolve_component_names", lambda pid, names: []
        )

        state = {"project_id": "proj"}
        json_output = json.dumps({
            "nodes": [
                {
                    "name": "Only Node",
                    "description": "desc",
                    "node_type": "service",
                    "component_names": [],
                }
            ],
            "edges": [
                {
                    "source": "Only Node",
                    "target": "Nonexistent",
                    "label": "depends on",
                    "description": "should be dropped",
                }
            ],
        })

        nodes, edges = agent_module._parse_architecture_output(json_output, state)

        assert len(nodes) == 1
        assert len(edges) == 0  # edge dropped because target doesn't exist


# ---------------------------------------------------------------------------
# LangGraph routing tests
# ---------------------------------------------------------------------------

class TestGraphRouting:
    """Tests for the LangGraph routing logic."""

    def test_route_to_explore_when_status_is_exploring(self):
        """When status is 'exploring', route to the explore node."""
        from services.index_agent import route_after_analyze

        state = {"status": "exploring"}
        assert route_after_analyze(state) == "explore"

    def test_route_to_synthesize_when_status_is_synthesizing(self):
        """When status is 'synthesizing', route to the synthesize node."""
        from services.index_agent import route_after_analyze

        state = {"status": "synthesizing"}
        assert route_after_analyze(state) == "synthesize"

    def test_route_to_synthesize_on_unknown_status(self):
        """Default routing should go to synthesize."""
        from services.index_agent import route_after_analyze

        state = {"status": "unknown"}
        assert route_after_analyze(state) == "synthesize"


# ---------------------------------------------------------------------------
# Explore Agent tests
# ---------------------------------------------------------------------------

class TestExploreAgent:
    """Tests for the Explore Agent (Anthropic SDK wrapper)."""

    def test_read_files_concatenates_contents(self, tmp_path):
        """_read_files should read and concatenate file contents."""
        from services.index_agent import ExploreAgent

        # Create test files
        (tmp_path / "a.py").write_text("print('hello')")
        (tmp_path / "b.py").write_text("print('world')")

        agent = ExploreAgent()
        result = agent._read_files(["a.py", "b.py"], str(tmp_path))

        assert "a.py" in result
        assert "b.py" in result
        assert "print('hello')" in result
        assert "print('world')" in result

    def test_read_files_handles_missing_files(self, tmp_path):
        """_read_files should gracefully handle missing files."""
        from services.index_agent import ExploreAgent

        agent = ExploreAgent()
        result = agent._read_files(["nonexistent.py"], str(tmp_path))

        assert "file not found" in result

    @pytest.mark.asyncio
    async def test_explore_returns_error_on_empty_files(self, tmp_path):
        """explore() should return a message when no readable code is found."""
        from services.index_agent import ExploreAgent

        agent = ExploreAgent()
        result = await agent.explore(["nonexistent.py"], "What does this do?", str(tmp_path))

        assert "No readable code found" in result


# ---------------------------------------------------------------------------
# Index Agent skip logic tests
# ---------------------------------------------------------------------------

class TestIndexAgentSkipLogic:
    """Tests for graceful fallback when no API key is configured."""

    @pytest.mark.asyncio
    async def test_skips_analysis_without_api_key(self, monkeypatch):
        """Index Agent should skip analysis when no API key is available."""
        import services.index_agent as agent_module

        # Mock settings to have no API key
        mock_settings = MagicMock()
        mock_settings.anthropic_api_key = ""
        mock_settings.openai_api_key = ""
        mock_settings.index_agent_provider = "anthropic"
        mock_settings.langfuse_enabled = False
        mock_settings.langfuse_public_key = ""
        mock_settings.langfuse_secret_key = ""
        monkeypatch.setattr(agent_module, "settings", mock_settings)

        # Mock websocket manager
        mock_ws = MagicMock()
        mock_ws.send_message = AsyncMock()
        monkeypatch.setattr(agent_module, "websocket_manager", mock_ws)

        agent = agent_module.IndexAgent()
        await agent.analyze("test-project-id")

        # Should have sent a skip message
        mock_ws.send_message.assert_called()
        call_args = mock_ws.send_message.call_args_list[-1]
        assert "Skipped" in call_args[0][2]["message"]


# ---------------------------------------------------------------------------
# Graph compilation test
# ---------------------------------------------------------------------------

class TestGraphCompilation:
    """Tests that the LangGraph compiles without errors."""

    def test_graph_compiles(self):
        """The StateGraph should compile without errors."""
        from services.index_agent import build_index_agent_graph

        compiled = build_index_agent_graph()
        assert compiled is not None


# ---------------------------------------------------------------------------
# Domain model tests
# ---------------------------------------------------------------------------

class TestDomainModels:
    """Tests for the new ArchitecturalNode and ArchitecturalEdge models."""

    def test_architectural_node_creation(self):
        """ArchitecturalNode should accept all required fields."""
        node = ArchitecturalNode(
            id="arch_test123",
            project_id="proj",
            name="API Layer",
            description="Handles HTTP requests",
            node_type="layer",
            component_ids=["comp1", "comp2"],
            metadata={"patterns": ["REST"]},
        )

        assert node.id == "arch_test123"
        assert node.name == "API Layer"
        assert node.node_type == "layer"
        assert len(node.component_ids) == 2

    def test_architectural_edge_creation(self):
        """ArchitecturalEdge should accept all required fields."""
        edge = ArchitecturalEdge(
            id="edge_test123",
            project_id="proj",
            source_node_id="node1",
            target_node_id="node2",
            label="depends on",
            description="API calls auth service",
        )

        assert edge.source_node_id == "node1"
        assert edge.target_node_id == "node2"
        assert edge.label == "depends on"

    def test_architectural_node_defaults(self):
        """ArchitecturalNode should have proper defaults for optional fields."""
        node = ArchitecturalNode(
            id="test",
            project_id="proj",
            name="Test",
            description="Test node",
            node_type="service",
        )

        assert node.component_ids == []
        assert node.metadata == {}
        assert node.created_at is None
