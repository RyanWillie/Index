import asyncio
import uuid

from fastapi.testclient import TestClient

import api.routes as routes_module
from database.connection import db
from database.graph_store import graph_store
from main import app


client = TestClient(app)


def _new_project(status: str = "indexing"):
    project = asyncio.run(
        graph_store.create_project(
            name="Chat Route Test",
            path=f"/tmp/chat-routes-{uuid.uuid4().hex}",
        )
    )
    asyncio.run(graph_store.update_project(project.id, status=status))
    return project


def test_chat_history_disabled_when_no_runtime_provider():
    db.initialize_schema()
    asyncio.run(graph_store.set_default_runtime_provider(""))

    project = _new_project(status="indexed")
    response = client.get(f"/api/projects/{project.id}/chat-history")

    assert response.status_code == 200
    payload = response.json()
    assert payload["chat_enabled"] is False
    assert "runtime provider" in payload["disabled_reason"].lower()


def test_stream_start_creates_user_and_assistant_messages(monkeypatch):
    db.initialize_schema()
    asyncio.run(graph_store.set_default_runtime_provider("codex"))

    async def chat_enabled(_status: str):
        return None

    async def fake_stream_task(*args, **kwargs):
        return None

    monkeypatch.setattr(routes_module, "_ensure_chat_enabled", chat_enabled)
    monkeypatch.setattr(routes_module, "_start_stream_task", fake_stream_task)

    project = _new_project(status="indexed")

    response = client.post(
        "/api/chat/stream/start",
        json={
            "project_id": project.id,
            "message": "How should we split boundaries?",
            "history": [],
            "context": None,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["request_id"]
    assert payload["user_message_id"]
    assert payload["assistant_message_id"]

    history = asyncio.run(graph_store.list_chat_history(project.id))
    assert len(history) == 2
    assert history[0].role == "user"
    assert history[1].role == "assistant"


def test_patch_chat_message_metadata_endpoint(monkeypatch):
    db.initialize_schema()
    asyncio.run(graph_store.set_default_runtime_provider("codex"))

    project = _new_project(status="indexed")
    message = asyncio.run(
        graph_store.create_chat_message(
            project.id,
            "assistant",
            "proposal draft",
            {"status": "completed"},
        )
    )

    response = client.patch(
        f"/api/chat/messages/{message.id}/metadata",
        json={"metadata": {"proposal_id": "proposal-123", "proposal_status": "pending"}},
    )

    assert response.status_code == 200
    payload = response.json()["message"]
    assert payload["metadata"]["proposal_id"] == "proposal-123"
    assert payload["metadata"]["proposal_status"] == "pending"
