"""MCP resources for quickly hydrating architecture context."""
from __future__ import annotations

from typing import Any, Callable, Dict

from services.mcp import tools as mcp_tools


ResourceRegistrar = Callable[[Callable[..., Any], str, str], None]


async def resource_overview() -> Dict[str, Any]:
    return await mcp_tools.project_context()


async def resource_architecture() -> Dict[str, Any]:
    return await mcp_tools.architecture_graph(limit=400)


async def resource_system_metadata() -> Dict[str, Any]:
    # Bootstrap includes system metadata plus component and architecture summaries.
    return await mcp_tools.architecture_bootstrap(detail_level="standard")


async def resource_hotspots() -> Dict[str, Any]:
    payload = await mcp_tools.architecture_bootstrap(
        detail_level="quick",
        scope="default",
        max_items=15,
    )
    return {
        "project": payload.get("project"),
        "summary": payload.get("context_pack", {}).get("summary", []),
        "hotspots": payload.get("context_pack", {}).get("hotspots", []),
    }


async def resource_boundaries() -> Dict[str, Any]:
    payload = await mcp_tools.architecture_bootstrap(
        detail_level="quick",
        scope="default",
        max_items=20,
    )
    return {
        "project": payload.get("project"),
        "summary": payload.get("context_pack", {}).get("summary", []),
        "key_boundaries": payload.get("context_pack", {}).get("key_boundaries", []),
    }


async def resource_context(focus_query: str) -> Dict[str, Any]:
    return await mcp_tools.architecture_bootstrap(
        detail_level="quick",
        focus_query=focus_query,
        scope="default",
        max_items=12,
    )


async def resource_recent_proposals() -> Dict[str, Any]:
    return await mcp_tools.proposal_history(limit=20)


async def resource_recent_specs() -> Dict[str, Any]:
    return await mcp_tools.spec_history(limit=20)


async def resource_file(path: str) -> Dict[str, Any]:
    return await mcp_tools.repo_read_file(path=path)


async def resource_component(name_or_id: str) -> Dict[str, Any]:
    return await mcp_tools.component_lookup(name_or_id=name_or_id)


def register_resources(register_resource: ResourceRegistrar) -> None:
    """Register MCP resources with the provided registrar callback."""
    register_resource(
        resource_overview,
        "index://project/current/overview",
        "Overview of the active project's architecture context.",
    )
    register_resource(
        resource_architecture,
        "index://project/current/architecture",
        "Architectural nodes and edges for the active project.",
    )
    register_resource(
        resource_system_metadata,
        "index://project/current/system-metadata",
        "System metadata and bounded architecture bootstrap context.",
    )
    register_resource(
        resource_hotspots,
        "index://project/current/hotspots",
        "Top architecture hotspots for the active project.",
    )
    register_resource(
        resource_boundaries,
        "index://project/current/boundaries",
        "Most important cross-boundary relationships in the active project.",
    )
    register_resource(
        resource_context,
        "index://project/current/context/{focus_query}",
        "Query-focused concise architecture context for the active project.",
    )
    register_resource(
        resource_recent_proposals,
        "index://project/current/proposals/recent",
        "Recent proposals for the active project.",
    )
    register_resource(
        resource_recent_specs,
        "index://project/current/specs/recent",
        "Recent specs for the active project.",
    )
    register_resource(
        resource_file,
        "index://project/current/file/{path}",
        "Read file content from the active project root.",
    )
    register_resource(
        resource_component,
        "index://project/current/component/{name_or_id}",
        "Component lookup for the active project.",
    )
