import asyncio
import uuid

from fastapi.testclient import TestClient

from database.connection import db
from database.graph_store import graph_store
from main import app


client = TestClient(app)


def _new_project(status: str = "indexed"):
    project = asyncio.run(
        graph_store.create_project(
            name="Current Project Route Test",
            path=f"/tmp/current-project-routes-{uuid.uuid4().hex}",
        )
    )
    asyncio.run(graph_store.update_project(project.id, status=status))
    return project


def test_get_current_project_empty_when_unset():
    db.initialize_schema()
    asyncio.run(graph_store.set_current_project_id(""))

    response = client.get("/api/projects/current")
    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] is None
    assert payload["project"] is None


def test_set_current_project_round_trip():
    db.initialize_schema()
    project = _new_project()

    put_response = client.put(
        "/api/projects/current",
        json={"project_id": project.id},
    )
    assert put_response.status_code == 200
    assert put_response.json()["project_id"] == project.id

    get_response = client.get("/api/projects/current")
    assert get_response.status_code == 200
    payload = get_response.json()
    assert payload["project_id"] == project.id
    assert payload["project"]["id"] == project.id


def test_set_current_project_rejects_unknown_project():
    db.initialize_schema()

    response = client.put(
        "/api/projects/current",
        json={"project_id": "does-not-exist"},
    )
    assert response.status_code == 404
    assert "project not found" in response.json()["detail"].lower()


def test_get_project_sets_current_project_pointer():
    db.initialize_schema()
    asyncio.run(graph_store.set_current_project_id(""))
    project = _new_project()

    response = client.get(f"/api/projects/{project.id}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["id"] == project.id
    assert asyncio.run(graph_store.get_current_project_id()) == project.id
