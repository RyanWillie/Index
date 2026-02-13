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
            name="Runtime Route Test",
            path=f"/tmp/runtime-routes-{uuid.uuid4().hex}",
        )
    )
    asyncio.run(graph_store.update_project(project.id, status=status))
    return project


def test_list_runtime_providers_returns_payload():
    db.initialize_schema()
    response = client.get("/api/runtime/providers")
    assert response.status_code == 200

    payload = response.json()
    assert "providers" in payload
    assert isinstance(payload["providers"], list)
    assert "default_provider" in payload


def test_set_runtime_provider_rejects_unknown():
    db.initialize_schema()
    response = client.put(
        "/api/runtime/default-provider",
        json={"provider_id": "does-not-exist"},
    )
    assert response.status_code == 400
    assert "Unknown runtime provider" in response.json()["detail"]


def test_set_runtime_provider_roundtrip_when_available():
    db.initialize_schema()
    providers_payload = client.get("/api/runtime/providers").json()
    available = [p for p in providers_payload["providers"] if p["available"]]
    if not available:
        return

    provider_id = available[0]["id"]
    put_response = client.put(
        "/api/runtime/default-provider",
        json={"provider_id": provider_id},
    )
    assert put_response.status_code == 200
    assert put_response.json()["default_provider"] == provider_id

    get_response = client.get("/api/runtime/providers")
    assert get_response.status_code == 200
    assert get_response.json()["default_provider"] == provider_id


def test_runtime_session_endpoints():
    db.initialize_schema()
    project = _new_project(status="indexed")

    get_response = client.get(f"/api/projects/{project.id}/runtime-session")
    assert get_response.status_code == 200
    session_payload = get_response.json()
    assert session_payload["project_id"] == project.id
    assert session_payload["has_session"] is False

    reset_response = client.post(f"/api/projects/{project.id}/runtime-session/reset")
    assert reset_response.status_code == 200
    reset_payload = reset_response.json()
    assert reset_payload["project_id"] == project.id
    assert reset_payload["has_session"] is False
