"""WebSocket connection manager."""
import json
from typing import Dict, Set
from fastapi import WebSocket


class WebSocketManager:
    """Manages WebSocket connections and broadcasts."""

    def __init__(self):
        """Initialize WebSocket manager."""
        self.active_connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, project_id: str) -> None:
        """Accept WebSocket connection and register it.

        Args:
            websocket: WebSocket connection
            project_id: Project ID to associate with connection
        """
        await websocket.accept()
        if project_id not in self.active_connections:
            self.active_connections[project_id] = set()
        self.active_connections[project_id].add(websocket)

    def disconnect(self, websocket: WebSocket, project_id: str) -> None:
        """Remove WebSocket connection.

        Args:
            websocket: WebSocket connection
            project_id: Project ID
        """
        if project_id in self.active_connections:
            self.active_connections[project_id].discard(websocket)
            if not self.active_connections[project_id]:
                del self.active_connections[project_id]

    async def send_message(
        self, project_id: str, event_type: str, data: dict
    ) -> None:
        """Send message to all connections for a project.

        Args:
            project_id: Project ID
            event_type: Type of event
            data: Event data
        """
        if project_id not in self.active_connections:
            return

        message = json.dumps({"type": event_type, "data": data})

        # Send to all active connections for this project
        dead_connections = set()
        for connection in self.active_connections[project_id]:
            try:
                await connection.send_text(message)
            except Exception:
                # Connection is dead, mark for removal
                dead_connections.add(connection)

        # Clean up dead connections
        for connection in dead_connections:
            self.active_connections[project_id].discard(connection)

    async def broadcast(self, event_type: str, data: dict) -> None:
        """Broadcast message to all connections.

        Args:
            event_type: Type of event
            data: Event data
        """
        message = json.dumps({"type": event_type, "data": data})

        for connections in self.active_connections.values():
            dead_connections = set()
            for connection in connections:
                try:
                    await connection.send_text(message)
                except Exception:
                    dead_connections.add(connection)

            # Clean up dead connections
            for connection in dead_connections:
                connections.discard(connection)


# Global WebSocket manager instance
websocket_manager = WebSocketManager()
