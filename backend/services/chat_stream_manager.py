"""Active chat stream orchestration and cancellation registry."""
import asyncio
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class ActiveChatStream:
    """Represents an active stream request."""

    request_id: str
    project_id: str
    user_message_id: str
    assistant_message_id: str
    task: asyncio.Task


class ChatStreamManager:
    """Tracks active chat streams and supports cancellation."""

    def __init__(self) -> None:
        self._streams_by_request: Dict[str, ActiveChatStream] = {}
        self._request_by_project: Dict[str, str] = {}
        self._lock = asyncio.Lock()

    async def register(self, stream: ActiveChatStream) -> None:
        """Register a new stream, replacing any active stream for the project."""
        async with self._lock:
            prior_request_id = self._request_by_project.get(stream.project_id)
            if prior_request_id:
                prior = self._streams_by_request.get(prior_request_id)
                if prior:
                    prior.task.cancel()

            self._streams_by_request[stream.request_id] = stream
            self._request_by_project[stream.project_id] = stream.request_id

    async def get(self, request_id: str) -> Optional[ActiveChatStream]:
        """Get active stream by request ID."""
        async with self._lock:
            return self._streams_by_request.get(request_id)

    async def cancel(self, request_id: str) -> bool:
        """Cancel an active stream by request ID."""
        async with self._lock:
            stream = self._streams_by_request.get(request_id)
            if not stream:
                return False
            stream.task.cancel()
            return True

    async def unregister(self, request_id: str) -> None:
        """Remove a stream from the registry."""
        async with self._lock:
            stream = self._streams_by_request.pop(request_id, None)
            if not stream:
                return
            mapped = self._request_by_project.get(stream.project_id)
            if mapped == request_id:
                del self._request_by_project[stream.project_id]


chat_stream_manager = ChatStreamManager()

