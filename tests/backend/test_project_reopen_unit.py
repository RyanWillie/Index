import asyncio
import uuid

from fastapi.testclient import TestClient

from database.connection import db
from database.graph_store import graph_store
from main import app


client = TestClient(app)


def test_index_project_reuses_existing_indexed_project(monkeypatch):
    db.initialize_schema()
    asyncio.run(graph_store.set_current_project_id(""))

    async def fake_index_project(*args, **kwargs):
        return None

    import services.indexer as indexer_module

    monkeypatch.setattr(indexer_module.indexer_service, "index_project", fake_index_project)

    project_path = f"/tmp/reopen-{uuid.uuid4().hex}"

    first = client.post(
        "/api/projects",
        json={"path": project_path, "name": "Reopen Test"},
    )
    assert first.status_code == 200
    first_payload = first.json()

    project_id = first_payload["project"]["id"]
    asyncio.run(graph_store.update_project(project_id, status="indexed"))

    second = client.post(
        "/api/projects",
        json={"path": project_path, "name": "Reopen Test"},
    )
    assert second.status_code == 200
    second_payload = second.json()

    assert second_payload["project"]["id"] == project_id
    assert second_payload["message"] == "Project already indexed"
    assert asyncio.run(graph_store.get_current_project_id()) == project_id
