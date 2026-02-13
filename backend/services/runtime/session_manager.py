"""Terminal runtime session orchestration."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, Optional
import uuid

from api.websocket import websocket_manager
from config import settings
from database.graph_store import graph_store
from services.runtime.provider_registry import (
    list_runtime_providers,
    validate_provider_choice,
)
from services.runtime.providers import PROVIDERS
from services.runtime.providers.base import RuntimeExecutionRequest


ActivityCallback = Callable[[str, dict], Awaitable[None]]


@dataclass
class RuntimeSessionState:
    """In-memory per-project runtime session state."""

    project_id: str
    provider_id: str
    created_at: datetime
    last_used_at: datetime
    cli_session_id: Optional[str] = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class RuntimeSessionManager:
    """Maintains persistent runtime sessions keyed by project."""

    def __init__(self) -> None:
        self._sessions: Dict[str, RuntimeSessionState] = {}
        self._lock = asyncio.Lock()

    async def list_providers(self) -> list[dict]:
        """Return provider availability for UI selection."""
        return [provider.to_dict() for provider in list_runtime_providers()]

    async def get_default_provider(self) -> Optional[str]:
        """Get persisted default provider (or env default)."""
        stored = await graph_store.get_default_runtime_provider()
        if stored:
            return stored

        env_default = settings.runtime_default_provider.strip()
        if env_default:
            return env_default

        return None

    async def set_default_provider(self, provider_id: str) -> str:
        """Persist default provider after validating local availability."""
        validate_provider_choice(provider_id)
        await graph_store.set_default_runtime_provider(provider_id)
        return provider_id

    async def get_chat_disabled_reason(self, project_status: str) -> Optional[str]:
        """Return disabled reason when runtime chat should be unavailable."""
        if project_status != "indexed":
            return "Chat is available after indexing completes."

        providers = list_runtime_providers()
        if not any(provider.available for provider in providers):
            return "No runtime providers detected. Install Codex CLI or Claude Code CLI."

        default_provider = await self.get_default_provider()
        if not default_provider:
            return "Select a terminal runtime provider to enable architecture chat."

        try:
            validate_provider_choice(default_provider)
        except ValueError as exc:
            return str(exc)

        return None

    async def get_session_snapshot(self, project_id: str) -> dict:
        """Return lightweight session info for API/UI."""
        await self._cleanup_idle_sessions()
        async with self._lock:
            session = self._sessions.get(project_id)
            if not session:
                return {
                    "project_id": project_id,
                    "provider_id": None,
                    "has_session": False,
                    "cli_session_id": None,
                    "last_used_at": None,
                }
            return {
                "project_id": project_id,
                "provider_id": session.provider_id,
                "has_session": True,
                "cli_session_id": session.cli_session_id,
                "last_used_at": session.last_used_at.isoformat(),
            }

    async def reset_session(self, project_id: str) -> dict:
        """Reset per-project session state."""
        async with self._lock:
            self._sessions.pop(project_id, None)
        return await self.get_session_snapshot(project_id)

    async def execute_prompt(
        self,
        project_id: str,
        prompt: str,
        on_chunk: Optional[Callable[[str], Awaitable[None]]] = None,
        provider_id: Optional[str] = None,
    ) -> dict:
        """Execute prompt via selected terminal runtime provider."""
        session = await self._get_or_create_session(project_id, provider_id=provider_id)
        project = await graph_store.get_project(project_id)
        if not project:
            raise RuntimeError(f"Project not found: {project_id}")

        mcp_url = self._build_mcp_url(project_id)

        await self._send_activity(
            project_id,
            "persona",
            {
                "message": "Applying architecture persona and project context",
                "provider_id": session.provider_id,
            },
        )
        await self._send_activity(
            project_id,
            "mcp_call",
            {
                "message": "Attaching architecture MCP context",
                "provider_id": session.provider_id,
                "mcp_url": mcp_url,
            },
        )

        provider = PROVIDERS.get(session.provider_id)
        if not provider:
            raise RuntimeError(f"Unsupported runtime provider: {session.provider_id}")

        async with session.lock:
            session.last_used_at = self._now()
            request = RuntimeExecutionRequest(
                project_id=project_id,
                project_path=project.path,
                prompt=prompt,
                read_only=settings.runtime_read_only,
                mcp_url=mcp_url,
                session_id=session.cli_session_id,
                on_chunk=on_chunk,
            )

            await self._send_activity(
                project_id,
                "drafting",
                {
                    "message": f"{provider.label} is drafting response",
                    "provider_id": session.provider_id,
                },
            )

            try:
                result = await provider.execute(request)
            except Exception as exc:
                await self._send_activity(
                    project_id,
                    "error",
                    {
                        "message": str(exc),
                        "provider_id": session.provider_id,
                    },
                )
                raise

            session.last_used_at = self._now()
            if result.session_id:
                session.cli_session_id = result.session_id

            await self._send_activity(
                project_id,
                "mcp_result",
                {
                    "message": "Runtime response complete",
                    "provider_id": session.provider_id,
                    "content_length": len(result.message or ""),
                },
            )
            await self._send_activity(
                project_id,
                "complete",
                {
                    "message": f"{provider.label} finished response",
                    "provider_id": session.provider_id,
                },
            )

            return {
                "message": result.message,
                "usage": result.usage,
                "provider_id": session.provider_id,
                "session_id": session.cli_session_id,
            }

    async def _get_or_create_session(
        self,
        project_id: str,
        provider_id: Optional[str] = None,
    ) -> RuntimeSessionState:
        await self._cleanup_idle_sessions()

        async with self._lock:
            existing = self._sessions.get(project_id)
            if existing:
                if provider_id and existing.provider_id != provider_id:
                    # Provider was explicitly changed; recreate session.
                    self._sessions.pop(project_id, None)
                else:
                    return existing

            selected_provider = provider_id or await self.get_default_provider()
            if not selected_provider:
                raise RuntimeError(
                    "No default runtime provider is selected. Choose Codex or Claude in Runtime settings."
                )
            validate_provider_choice(selected_provider)

            now = self._now()
            session = RuntimeSessionState(
                project_id=project_id,
                provider_id=selected_provider,
                created_at=now,
                last_used_at=now,
                cli_session_id=self._default_cli_session_id(selected_provider, project_id),
            )
            self._sessions[project_id] = session

        await self._send_activity(
            project_id,
            "session_start",
            {
                "message": f"Started runtime session ({selected_provider})",
                "provider_id": selected_provider,
            },
        )
        return session

    async def _cleanup_idle_sessions(self) -> None:
        cutoff = self._now() - timedelta(minutes=max(1, settings.runtime_session_idle_minutes))
        async with self._lock:
            stale = [
                project_id
                for project_id, session in self._sessions.items()
                if session.last_used_at < cutoff
            ]
            for project_id in stale:
                self._sessions.pop(project_id, None)

    def _build_mcp_url(self, project_id: str) -> str:
        return f"http://{settings.host}:{settings.port}/internal/runtime/mcp/{project_id}"

    def _default_cli_session_id(self, provider_id: str, project_id: str) -> Optional[str]:
        # Claude supports explicit session IDs. Codex IDs are discovered from output.
        if provider_id == "claude":
            return str(uuid.uuid5(uuid.NAMESPACE_URL, f"runtime:{project_id}"))
        return None

    async def _send_activity(self, project_id: str, activity_type: str, detail: dict) -> None:
        await websocket_manager.send_message(
            project_id,
            "agent_activity",
            {
                "timestamp": self._now().timestamp(),
                "activity_type": activity_type,
                **detail,
            },
        )

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)


runtime_session_manager = RuntimeSessionManager()
