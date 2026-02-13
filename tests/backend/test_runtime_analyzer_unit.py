from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.asyncio
async def test_runtime_analyzer_fails_when_runtime_unavailable(monkeypatch):
    from services.runtime_analyzer import RuntimeArchitectureAnalyzer
    import services.runtime_analyzer as module

    fake_project = MagicMock()
    fake_project.id = "proj"
    fake_project.name = "Project"
    fake_project.path = "/tmp/proj"

    fake_store = MagicMock()
    fake_store.get_project = AsyncMock(return_value=fake_project)
    monkeypatch.setattr(module, "graph_store", fake_store)

    fake_runtime = MagicMock()
    fake_runtime.get_chat_disabled_reason = AsyncMock(
        return_value="No runtime providers detected."
    )
    monkeypatch.setattr(module, "runtime_session_manager", fake_runtime)

    analyzer = RuntimeArchitectureAnalyzer()

    with pytest.raises(RuntimeError, match="Architecture analysis unavailable"):
        await analyzer.analyze("proj")
