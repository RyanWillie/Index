import uuid

import pytest

from database.connection import db
from database.graph_store import graph_store


@pytest.fixture(autouse=True)
def init_schema():
    db.initialize_schema()


@pytest.mark.asyncio
async def test_chat_history_roundtrip_and_metadata_patch():
    project = await graph_store.create_project(
        name="Chat Test",
        path=f"/tmp/chat-test-{uuid.uuid4().hex}",
    )

    user_message = await graph_store.create_chat_message(
        project.id,
        "user",
        "How should we split API and service layers?",
        {"source": "test"},
    )
    assistant_message = await graph_store.create_chat_message(
        project.id,
        "assistant",
        "Use a thin API layer and push orchestration into services.",
        {"status": "completed"},
    )

    history = await graph_store.list_chat_history(project.id)
    assert [entry.id for entry in history] == [user_message.id, assistant_message.id]
    assert history[0].metadata["source"] == "test"
    assert history[1].metadata["status"] == "completed"

    updated = await graph_store.update_chat_message_metadata(
        assistant_message.id,
        {"proposal_id": "proposal-1", "proposal_status": "pending"},
    )
    assert updated.metadata["proposal_id"] == "proposal-1"
    assert updated.metadata["proposal_status"] == "pending"


@pytest.mark.asyncio
async def test_chat_message_content_update():
    project = await graph_store.create_project(
        name="Chat Content Test",
        path=f"/tmp/chat-content-{uuid.uuid4().hex}",
    )

    assistant_message = await graph_store.create_chat_message(
        project.id,
        "assistant",
        "",
        {"status": "streaming"},
    )

    await graph_store.update_chat_message_content(
        assistant_message.id,
        "streamed content",
    )
    refreshed = await graph_store.get_chat_message(assistant_message.id)
    assert refreshed is not None
    assert refreshed.content == "streamed content"

