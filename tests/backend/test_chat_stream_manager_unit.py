import asyncio

import pytest

from services.chat_stream_manager import ActiveChatStream, ChatStreamManager


@pytest.mark.asyncio
async def test_cancel_active_stream():
    manager = ChatStreamManager()
    started = asyncio.Event()

    async def worker():
        started.set()
        await asyncio.sleep(10)

    task = asyncio.create_task(worker())
    await started.wait()

    await manager.register(
        ActiveChatStream(
            request_id="req-1",
            project_id="proj-1",
            user_message_id="user-1",
            assistant_message_id="assistant-1",
            task=task,
        )
    )

    canceled = await manager.cancel("req-1")
    assert canceled is True

    await asyncio.sleep(0)
    assert task.cancelled() or task.done()
    with pytest.raises(asyncio.CancelledError):
        await task

    await manager.unregister("req-1")
    assert await manager.get("req-1") is None
