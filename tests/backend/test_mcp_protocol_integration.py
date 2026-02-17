import asyncio
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from database.connection import db
from database.graph_store import graph_store
from main import app
from services.mcp.server import is_fastmcp_available


pytestmark = pytest.mark.skipif(
    not is_fastmcp_available(),
    reason="FastMCP not installed in test environment",
)

def _new_project(status: str = "indexed"):
    project = asyncio.run(
        graph_store.create_project(
            name="MCP Protocol Test",
            path=f"/tmp/mcp-protocol-{uuid.uuid4().hex}",
        )
    )
    asyncio.run(graph_store.update_project(project.id, status=status))
    asyncio.run(graph_store.set_current_project_id(project.id))
    return project


def _post_mcp(client: TestClient, payload: dict, session_id: str | None = None):
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if session_id:
        headers["mcp-session-id"] = session_id

    response = client.post(
        "/mcp",
        json=payload,
        headers=headers,
    )
    if response.status_code in {307, 308}:
        response = client.post(
            "/mcp/",
            json=payload,
            headers=headers,
        )
    return response


def _post_mcp_trailing_slash(
    client: TestClient, payload: dict, session_id: str | None = None
):
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if session_id:
        headers["mcp-session-id"] = session_id

    return client.post(
        "/mcp/",
        json=payload,
        headers=headers,
    )


def _decode_mcp_payload(response):
    try:
        return response.json()
    except json.JSONDecodeError:
        # Streamable HTTP may return SSE envelope: `event: message` + `data: {...}`.
        for line in response.text.splitlines():
            if line.startswith("data: "):
                return json.loads(line[len("data: "):])
        raise


def test_mcp_initialize_tools_resources_and_prompts_flow():
    db.initialize_schema()
    project = _new_project()
    with TestClient(app) as client:
        initialize = {
            "jsonrpc": "2.0",
            "id": "init-1",
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "0.1.0"},
            },
        }
        init_response = _post_mcp_trailing_slash(client, initialize)
        assert init_response.status_code == 200
        assert init_response.headers.get("content-type", "").startswith(
            "text/event-stream"
        )
        init_payload = _decode_mcp_payload(init_response)
        assert "result" in init_payload or "error" in init_payload
        session_id = init_response.headers.get("mcp-session-id")
        assert session_id

        initialized = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {},
        }
        initialized_response = _post_mcp(client, initialized, session_id=session_id)
        assert initialized_response.status_code == 202

        tools_list = {
            "jsonrpc": "2.0",
            "id": "tools-1",
            "method": "tools/list",
            "params": {},
        }
        tools_response = _post_mcp(client, tools_list, session_id=session_id)
        assert tools_response.status_code == 200
        tools_payload = _decode_mcp_payload(tools_response)
        assert "result" in tools_payload

        resources_list = {
            "jsonrpc": "2.0",
            "id": "resources-1",
            "method": "resources/list",
            "params": {},
        }
        resources_response = _post_mcp(client, resources_list, session_id=session_id)
        assert resources_response.status_code == 200
        resources_payload = _decode_mcp_payload(resources_response)
        assert "result" in resources_payload

        prompts_list = {
            "jsonrpc": "2.0",
            "id": "prompts-1",
            "method": "prompts/list",
            "params": {},
        }
        prompts_response = _post_mcp(client, prompts_list, session_id=session_id)
        assert prompts_response.status_code == 200
        prompts_payload = _decode_mcp_payload(prompts_response)
        assert "result" in prompts_payload

        tool_call = {
            "jsonrpc": "2.0",
            "id": "call-1",
            "method": "tools/call",
            "params": {
                "name": "project_context",
                "arguments": {"project_id": project.id},
            },
        }
        call_response = _post_mcp(client, tool_call, session_id=session_id)
        assert call_response.status_code == 200
        call_payload = _decode_mcp_payload(call_response)
        assert "result" in call_payload
