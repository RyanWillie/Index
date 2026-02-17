"""Tests for the cross-language relationship resolver."""
import pytest

from models.domain import Component, Relationship
from services.cross_language_resolver import CrossLanguageResolver, _normalize_url


# ---------------------------------------------------------------------------
# URL normalization
# ---------------------------------------------------------------------------

def test_normalize_url_fastapi_params():
    assert _normalize_url("/api/projects/{project_id}") == "/api/projects/{_}"


def test_normalize_url_template_literals():
    assert _normalize_url("/api/projects/${id}") == "/api/projects/{_}"


def test_normalize_url_express_params():
    assert _normalize_url("/api/projects/:projectId") == "/api/projects/{_}"


def test_normalize_url_strips_trailing_slash():
    assert _normalize_url("/api/projects/") == "/api/projects"


def test_normalize_url_mixed():
    assert _normalize_url("/api/${version}/items/{id}/") == "/api/{_}/items/{_}"


# ---------------------------------------------------------------------------
# Resolver integration tests using seeded components
# ---------------------------------------------------------------------------

class FakeGraphStore:
    """In-memory graph store for testing."""

    def __init__(self, components, relationships=None):
        self.components = list(components)
        self.relationships = list(relationships or [])
        self._created_rels = []

    async def get_all_components(self, project_id):
        return [c for c in self.components if c.project_id == project_id]

    async def get_all_relationships(self, project_id):
        return [r for r in self.relationships if r.project_id == project_id]

    async def create_relationship(self, rel):
        self._created_rels.append(rel)
        self.relationships.append(rel)


@pytest.fixture
def resolver():
    return CrossLanguageResolver()


# ---------------------------------------------------------------------------
# Pass 1: API Call Resolution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_call_resolution(resolver, monkeypatch):
    """TS fetch call matches Python route handler."""
    py_handler = Component(
        id="p::api::get_project",
        project_id="p",
        name="get_project",
        type="function",
        file_path="api.py",
        language="python",
        metadata={"route_path": "/api/projects/{project_id}", "http_method": "GET"},
    )
    ts_caller = Component(
        id="p::services.api::fetchProject",
        project_id="p",
        name="fetchProject",
        type="function",
        file_path="services/api.ts",
        language="typescript",
        metadata={"api_calls": [{"url": "/api/projects/${id}", "method": "GET"}]},
    )

    fake_store = FakeGraphStore([py_handler, ts_caller])
    import services.cross_language_resolver as mod
    monkeypatch.setattr(mod, "graph_store", fake_store)

    counts = await resolver.resolve("p")

    assert counts["api_call"] == 1
    rel = fake_store._created_rels[0]
    assert rel.type == "api_call"
    assert rel.source_id == ts_caller.id
    assert rel.target_id == py_handler.id


@pytest.mark.asyncio
async def test_api_call_no_match(resolver, monkeypatch):
    """No relationship created when URLs don't match."""
    py_handler = Component(
        id="p::api::get_users",
        project_id="p",
        name="get_users",
        type="function",
        file_path="api.py",
        language="python",
        metadata={"route_path": "/api/users", "http_method": "GET"},
    )
    ts_caller = Component(
        id="p::client::fetchProjects",
        project_id="p",
        name="fetchProjects",
        type="function",
        file_path="client.ts",
        language="typescript",
        metadata={"api_calls": [{"url": "/api/projects", "method": "GET"}]},
    )

    fake_store = FakeGraphStore([py_handler, ts_caller])
    import services.cross_language_resolver as mod
    monkeypatch.setattr(mod, "graph_store", fake_store)

    counts = await resolver.resolve("p")
    assert counts["api_call"] == 0


# ---------------------------------------------------------------------------
# Pass 2: WebSocket Event Resolution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ws_event_resolution(resolver, monkeypatch):
    """Python emitter matches TS handler."""
    py_emitter = Component(
        id="p::indexer::update_progress",
        project_id="p",
        name="update_progress",
        type="function",
        file_path="indexer.py",
        language="python",
        metadata={"ws_events_emitted": ["indexing_progress", "indexing_complete"]},
    )
    ts_handler = Component(
        id="p::stores.useProgress::handleWS",
        project_id="p",
        name="handleWS",
        type="function",
        file_path="stores/useProgress.ts",
        language="typescript",
        metadata={"ws_events_handled": ["indexing_progress"]},
    )

    fake_store = FakeGraphStore([py_emitter, ts_handler])
    import services.cross_language_resolver as mod
    monkeypatch.setattr(mod, "graph_store", fake_store)

    counts = await resolver.resolve("p")

    assert counts["ws_event"] == 1
    rel = fake_store._created_rels[0]
    assert rel.type == "ws_event"
    assert rel.source_id == py_emitter.id
    assert rel.target_id == ts_handler.id
    assert rel.metadata["event_type"] == "indexing_progress"


# ---------------------------------------------------------------------------
# Pass 3: Type Contract Resolution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_type_contract_exact_name(resolver, monkeypatch):
    """Python BaseModel matches TS interface with same name."""
    py_model = Component(
        id="p::models::Component",
        project_id="p",
        name="Component",
        type="class",
        file_path="models.py",
        language="python",
        metadata={"bases": ["BaseModel"]},
        code_snippet="class Component(BaseModel):\n    id: str\n    name: str\n    type: str",
    )
    ts_interface = Component(
        id="p::types::Component",
        project_id="p",
        name="Component",
        type="interface",
        file_path="types.ts",
        language="typescript",
        metadata={"fields": ["id", "name", "type"]},
    )

    fake_store = FakeGraphStore([py_model, ts_interface])
    import services.cross_language_resolver as mod
    monkeypatch.setattr(mod, "graph_store", fake_store)

    counts = await resolver.resolve("p")

    assert counts["type_contract"] == 1
    rel = fake_store._created_rels[0]
    assert rel.type == "type_contract"
    assert rel.metadata["match_type"] == "exact_name"


@pytest.mark.asyncio
async def test_type_contract_field_overlap(resolver, monkeypatch):
    """Python BaseModel matches TS interface by field overlap (>70%)."""
    py_model = Component(
        id="p::models::ProjectData",
        project_id="p",
        name="ProjectData",
        type="class",
        file_path="models.py",
        language="python",
        metadata={"bases": ["BaseModel"]},
        code_snippet="class ProjectData(BaseModel):\n    id: str\n    name: str\n    path: str\n    status: str",
    )
    ts_interface = Component(
        id="p::types::ProjectInfo",
        project_id="p",
        name="ProjectInfo",
        type="interface",
        file_path="types.ts",
        language="typescript",
        metadata={"fields": ["id", "name", "path", "status", "created_at"]},
    )

    fake_store = FakeGraphStore([py_model, ts_interface])
    import services.cross_language_resolver as mod
    monkeypatch.setattr(mod, "graph_store", fake_store)

    counts = await resolver.resolve("p")

    assert counts["type_contract"] == 1
    rel = next(r for r in fake_store._created_rels if r.type == "type_contract")
    assert rel.metadata["match_type"] == "field_overlap"


@pytest.mark.asyncio
async def test_no_duplicate_relationships(resolver, monkeypatch):
    """Resolver skips relationships that already exist."""
    py_handler = Component(
        id="p::api::list",
        project_id="p",
        name="list",
        type="function",
        file_path="api.py",
        language="python",
        metadata={"route_path": "/api/items", "http_method": "GET"},
    )
    ts_caller = Component(
        id="p::client::getItems",
        project_id="p",
        name="getItems",
        type="function",
        file_path="client.ts",
        language="typescript",
        metadata={"api_calls": [{"url": "/api/items", "method": "GET"}]},
    )
    existing_rel = Relationship(
        id="p::client::getItems->api_call->p::api::list",
        project_id="p",
        source_id=ts_caller.id,
        target_id=py_handler.id,
        type="api_call",
        metadata={},
    )

    fake_store = FakeGraphStore([py_handler, ts_caller], [existing_rel])
    import services.cross_language_resolver as mod
    monkeypatch.setattr(mod, "graph_store", fake_store)

    counts = await resolver.resolve("p")

    assert counts["api_call"] == 0  # Should skip existing


# ---------------------------------------------------------------------------
# All passes together
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_all_three_passes(resolver, monkeypatch):
    """Run all three passes with a mix of components."""
    components = [
        # Python route handler
        Component(
            id="p::routes::get_project",
            project_id="p", name="get_project", type="function",
            file_path="routes.py", language="python",
            metadata={"route_path": "/api/projects/{id}", "http_method": "GET"},
        ),
        # Python WS emitter
        Component(
            id="p::indexer::do_index",
            project_id="p", name="do_index", type="function",
            file_path="indexer.py", language="python",
            metadata={"ws_events_emitted": ["progress"]},
        ),
        # Python model
        Component(
            id="p::models::Project",
            project_id="p", name="Project", type="class",
            file_path="models.py", language="python",
            metadata={"bases": ["BaseModel"]},
            code_snippet="class Project(BaseModel):\n    id: str\n    name: str",
        ),
        # TS API caller
        Component(
            id="p::api::fetchProject",
            project_id="p", name="fetchProject", type="function",
            file_path="api.ts", language="typescript",
            metadata={"api_calls": [{"url": "/api/projects/${id}", "method": "GET"}]},
        ),
        # TS WS handler
        Component(
            id="p::ws::onMessage",
            project_id="p", name="onMessage", type="function",
            file_path="ws.ts", language="typescript",
            metadata={"ws_events_handled": ["progress"]},
        ),
        # TS interface matching Python model
        Component(
            id="p::types::Project",
            project_id="p", name="Project", type="interface",
            file_path="types.ts", language="typescript",
            metadata={"fields": ["id", "name"]},
        ),
    ]

    fake_store = FakeGraphStore(components)
    import services.cross_language_resolver as mod
    monkeypatch.setattr(mod, "graph_store", fake_store)

    counts = await resolver.resolve("p")

    assert counts["api_call"] >= 1
    assert counts["ws_event"] >= 1
    assert counts["type_contract"] >= 1

    types = {r.type for r in fake_store._created_rels}
    assert "api_call" in types
    assert "ws_event" in types
    assert "type_contract" in types
