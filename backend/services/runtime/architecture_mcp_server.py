"""Minimal internal MCP-compatible bridge for architecture/repo tools."""
from __future__ import annotations

import json
from typing import Any, Awaitable, Callable, Dict

from services.runtime.mcp_tools import MCPToolError, mcp_tools


class ArchitectureMCPServer:
    """Implements a small subset of MCP methods used by runtime CLIs."""

    def __init__(self) -> None:
        self._tool_handlers: Dict[str, Callable[..., Awaitable[dict]]] = {
            "architecture_overview": mcp_tools.architecture_overview,
            "architecture_search": mcp_tools.architecture_search,
            "component_lookup": mcp_tools.component_lookup,
            "relationship_neighbors": mcp_tools.relationship_neighbors,
            "proposal_history": mcp_tools.proposal_history,
            "spec_history": mcp_tools.spec_history,
            "repo_read_file": mcp_tools.repo_read_file,
            "repo_search": mcp_tools.repo_search,
        }

    def tool_schemas(self) -> list[dict]:
        """Return MCP tool schemas for discovery."""
        return [
            {
                "name": "architecture_overview",
                "description": "Return high-level project architecture context.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"project_id": {"type": "string"}},
                    "required": ["project_id"],
                },
            },
            {
                "name": "architecture_search",
                "description": "Search architecture nodes/edges/components by query.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "query": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["project_id", "query"],
                },
            },
            {
                "name": "component_lookup",
                "description": "Lookup component details and relationships by id or name.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "name_or_id": {"type": "string"},
                    },
                    "required": ["project_id", "name_or_id"],
                },
            },
            {
                "name": "relationship_neighbors",
                "description": "Find relationship neighborhood around a component.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "component_id": {"type": "string"},
                        "depth": {"type": "integer"},
                    },
                    "required": ["project_id", "component_id"],
                },
            },
            {
                "name": "proposal_history",
                "description": "List recent proposals for this project.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["project_id"],
                },
            },
            {
                "name": "spec_history",
                "description": "List recent specs for this project.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                    "required": ["project_id"],
                },
            },
            {
                "name": "repo_read_file",
                "description": "Read file content from the indexed project root.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "path": {"type": "string"},
                        "start_line": {"type": "integer"},
                        "end_line": {"type": "integer"},
                    },
                    "required": ["project_id", "path"],
                },
            },
            {
                "name": "repo_search",
                "description": "Search repository files with regex pattern.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "project_id": {"type": "string"},
                        "pattern": {"type": "string"},
                        "globs": {"type": "array", "items": {"type": "string"}},
                        "max_matches": {"type": "integer"},
                    },
                    "required": ["project_id", "pattern"],
                },
            },
        ]

    async def handle_payload(self, payload: dict, route_project_id: str) -> dict:
        """Handle a JSON-RPC-like MCP payload."""
        req_id = payload.get("id")
        method = payload.get("method")
        params = payload.get("params") or {}

        try:
            if method in {"initialize", "mcp.initialize"}:
                return self._result(
                    req_id,
                    {
                        "serverInfo": {"name": "architecture-runtime-mcp", "version": "1.0.0"},
                        "capabilities": {"tools": {}},
                    },
                )

            if method in {"tools/list", "mcp.tools.list"}:
                return self._result(req_id, {"tools": self.tool_schemas()})

            if method in {"tools/call", "mcp.tools.call"}:
                name = str(params.get("name", "")).strip()
                args = dict(params.get("arguments") or {})
                args.setdefault("project_id", route_project_id)

                tool = self._tool_handlers.get(name)
                if not tool:
                    raise MCPToolError(f"Unknown tool: {name}")

                result = await tool(**args)
                return self._result(
                    req_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(result, ensure_ascii=True, default=str),
                            }
                        ],
                        "isError": False,
                    },
                )

            raise MCPToolError(f"Unsupported method: {method}")
        except MCPToolError as exc:
            return self._error(req_id, -32602, str(exc))
        except Exception as exc:
            return self._error(req_id, -32000, f"Internal MCP error: {exc}")

    def _result(self, req_id: Any, result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def _error(self, req_id: Any, code: int, message: str) -> dict:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }


architecture_mcp_server = ArchitectureMCPServer()
