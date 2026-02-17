"""MCP tools for architecture understanding and proposal/spec workflows."""
from __future__ import annotations

from collections import Counter, deque
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional
import uuid

from api.websocket import websocket_manager
from database.graph_store import graph_store
from models.domain import Component, Proposal
from services.mcp.context_pack import build_context_pack
from services.mcp.context import resolve_project
from services.mcp.ranking import (
    include_by_scope,
    query_match_count,
    source_class,
    tokenize_query,
)
from services.mcp.schemas import (
    ProposalApplySchema,
    ProposalPayloadSchema,
    SpecGenerateSchema,
    SpecGetSchema,
)
from services.proposal_validator import proposal_validator
from services.runtime.mcp_tools import mcp_tools as runtime_mcp_tools
from services.spec_generator import spec_generator


ToolRegistrar = Callable[[Callable[..., Any], str, str], None]


def _to_component_ref(component: Component) -> Dict[str, Any]:
    return {
        "id": component.id,
        "name": component.name,
        "type": component.type,
        "file_path": component.file_path,
        "language": component.language,
        "subsystem": component.subsystem,
        "layer": component.layer,
    }


async def _log_tool_error(
    tool_name: str,
    exc: Exception,
    project_id: Optional[str] = None,
) -> None:
    try:
        await graph_store.log_error(
            error_type=f"mcp_tool.{tool_name}",
            message=str(exc),
            project_id=project_id,
        )
    except Exception:
        # Never mask the original tool error.
        pass


async def _with_project(
    tool_name: str,
    project_id: Optional[str],
    handler: Callable[[str], Awaitable[Dict[str, Any]]],
) -> Dict[str, Any]:
    project_for_log = (project_id or "").strip() or None
    try:
        project = await resolve_project(project_id)
        project_for_log = project.id
        return await handler(project.id)
    except Exception as exc:
        await _log_tool_error(tool_name, exc, project_for_log)
        raise


def _detail_profile(detail_level: str) -> Dict[str, int]:
    level = (detail_level or "standard").strip().lower()
    profiles: Dict[str, Dict[str, int]] = {
        "quick": {
            "nodes": 24,
            "edges": 36,
            "modules": 30,
            "hubs": 12,
            "cross": 20,
        },
        "standard": {
            "nodes": 64,
            "edges": 96,
            "modules": 75,
            "hubs": 20,
            "cross": 40,
        },
        "deep": {
            "nodes": 140,
            "edges": 220,
            "modules": 150,
            "hubs": 30,
            "cross": 80,
        },
    }
    return profiles.get(level, profiles["standard"])


async def project_context(project_id: Optional[str] = None) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        return await runtime_mcp_tools.architecture_overview(project_id=pid)

    return await _with_project("project_context", project_id, _handler)


async def architecture_bootstrap(
    project_id: Optional[str] = None,
    detail_level: str = "standard",
    focus_query: str = "",
    scope: str = "default",
    max_items: int = 12,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        profile = _detail_profile(detail_level)
        bounded_items = max(3, min(max_items, 60))

        project = await graph_store.get_project(pid)
        if not project:
            raise ValueError(f"Project not found: {pid}")

        components = await graph_store.get_all_components(pid)
        relationships = await graph_store.get_all_relationships(pid)
        architecture = await graph_store.get_architectural_graph(pid)
        metadata = await graph_store.get_system_metadata(pid)

        by_language = Counter((c.language or "unknown") for c in components)
        by_type = Counter(c.type for c in components)
        by_subsystem = Counter((c.subsystem or "unspecified") for c in components)
        by_layer = Counter((c.layer or "unspecified") for c in components)

        context_pack = build_context_pack(
            components=components,
            relationships=relationships,
            focus_query=focus_query,
            scope=scope,
            max_items=bounded_items,
        )

        hubs = context_pack["hotspots"][: min(profile["hubs"], bounded_items)]

        focus_terms = tokenize_query(focus_query)
        module_candidates = []
        for component in components:
            if component.type != "module":
                continue
            query_matches = query_match_count(component, focus_terms)
            if not include_by_scope(
                source_class(component),
                scope=scope,
                has_query_match=query_matches > 0,
            ):
                continue
            module_candidates.append((query_matches, component.file_path))
        module_candidates.sort(key=lambda item: (-item[0], item[1]))
        module_paths = [item[1] for item in module_candidates]

        cross_boundary = context_pack["key_boundaries"][: min(profile["cross"], bounded_items)]

        nodes = architecture.get("nodes", [])
        edges = architecture.get("edges", [])
        node_limit = min(profile["nodes"], max(8, bounded_items * 4))
        edge_limit = min(profile["edges"], max(12, bounded_items * 6))

        if focus_terms:
            nodes = sorted(
                nodes,
                key=lambda node: sum(
                    1 for term in focus_terms
                    if term in f"{node.name} {node.description} {node.node_type}".lower()
                ),
                reverse=True,
            )

        selected_nodes = nodes[:node_limit]
        selected_node_ids = {node.id for node in selected_nodes}
        selected_edges_all = [
            edge
            for edge in edges
            if edge.source_node_id in selected_node_ids and edge.target_node_id in selected_node_ids
        ]
        selected_edges = selected_edges_all[:edge_limit]

        return {
            "project": {
                "id": project.id,
                "name": project.name,
                "path": project.path,
                "status": project.status,
            },
            "counts": {
                "components": len(components),
                "relationships": len(relationships),
                "architecture_nodes": len(nodes),
                "architecture_edges": len(edges),
                "subsystems": len(metadata.subsystems) if metadata else 0,
                "layers": len(metadata.layers) if metadata else 0,
            },
            "component_breakdown": {
                "by_language": dict(by_language.most_common(20)),
                "by_type": dict(by_type.most_common(25)),
                "by_subsystem": dict(by_subsystem.most_common(25)),
                "by_layer": dict(by_layer.most_common(25)),
            },
            "top_hubs": hubs,
            "representative_modules": module_paths[: min(profile["modules"], bounded_items * 4)],
            "cross_boundary_relationships": cross_boundary,
            "context_pack": context_pack,
            "architecture": {
                "nodes": [
                    node.model_dump(mode="json") for node in selected_nodes
                ],
                "edges": [
                    edge.model_dump(mode="json") for edge in selected_edges
                ],
                "truncated": len(nodes) > node_limit or len(selected_edges_all) > edge_limit,
            },
            "metadata": {
                "subsystems": [
                    subsystem.model_dump(mode="json")
                    for subsystem in ((metadata.subsystems if metadata else [])[:25])
                ],
                "layers": [
                    layer.model_dump(mode="json")
                    for layer in ((metadata.layers if metadata else [])[:25])
                ],
                "patterns": [
                    pattern.model_dump(mode="json")
                    for pattern in ((metadata.patterns if metadata else [])[:25])
                ],
                "concerns": list((metadata.concerns if metadata else [])[:40]),
            },
            "detail_level": (detail_level or "standard").strip().lower(),
            "scope": (scope or "default").strip().lower() or "default",
            "focus_query": (focus_query or "").strip(),
        }

    return await _with_project("architecture_bootstrap", project_id, _handler)


async def architecture_graph(
    project_id: Optional[str] = None,
    node_types: Optional[List[str]] = None,
    limit: int = 200,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        graph = await graph_store.get_architectural_graph(pid)
        requested_types = {node_type.strip() for node_type in (node_types or []) if node_type.strip()}

        nodes = graph.get("nodes", [])
        if requested_types:
            nodes = [node for node in nodes if node.node_type in requested_types]

        bounded_limit = max(1, min(limit, 500))
        limited_nodes = nodes[:bounded_limit]
        node_id_set = {node.id for node in limited_nodes}
        filtered_edges = [
            edge
            for edge in graph.get("edges", [])
            if edge.source_node_id in node_id_set and edge.target_node_id in node_id_set
        ]

        limited_edges = filtered_edges[:bounded_limit]
        return {
            "nodes": [node.model_dump(mode="json") for node in limited_nodes],
            "edges": [edge.model_dump(mode="json") for edge in limited_edges],
            "truncated": len(nodes) > bounded_limit or len(filtered_edges) > bounded_limit,
        }

    return await _with_project("architecture_graph", project_id, _handler)


async def architecture_search(
    query: str,
    project_id: Optional[str] = None,
    limit: int = 20,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        return await runtime_mcp_tools.architecture_search(
            project_id=pid,
            query=query,
            limit=limit,
        )

    return await _with_project("architecture_search", project_id, _handler)


async def component_lookup(
    name_or_id: str,
    project_id: Optional[str] = None,
    include_relationships: bool = True,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        payload = await runtime_mcp_tools.component_lookup(
            project_id=pid,
            name_or_id=name_or_id,
        )
        if include_relationships:
            return payload
        return {"component": payload.get("component")}

    return await _with_project("component_lookup", project_id, _handler)


async def relationship_neighbors(
    component_id: str,
    project_id: Optional[str] = None,
    depth: int = 1,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        return await runtime_mcp_tools.relationship_neighbors(
            project_id=pid,
            component_id=component_id,
            depth=depth,
        )

    return await _with_project("relationship_neighbors", project_id, _handler)


async def impact_analysis(
    targets: List[str],
    project_id: Optional[str] = None,
    depth: int = 1,
    direction: str = "both",
    limit: int = 250,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        if not targets:
            raise ValueError("targets must include at least one component id or name")

        bounded_depth = max(1, min(depth, 6))
        bounded_limit = max(10, min(limit, 1000))
        normalized_direction = (direction or "both").strip().lower()
        if normalized_direction not in {"up", "down", "both"}:
            raise ValueError("direction must be one of: up, down, both")

        resolved_roots: List[Component] = []
        seen_root_ids = set()

        for raw in targets:
            token = (raw or "").strip()
            if not token:
                continue

            component = await graph_store.get_component(token)
            if component and component.project_id != pid:
                component = None
            if not component:
                component = await graph_store.find_component_by_name(pid, token)
            if not component:
                component = await graph_store.find_component_by_name_suffix(pid, token)
            if not component:
                continue

            if component.id not in seen_root_ids:
                seen_root_ids.add(component.id)
                resolved_roots.append(component)

        if not resolved_roots:
            raise ValueError("No components matched targets")

        relationships = await graph_store.get_all_relationships(pid)
        components = await graph_store.get_all_components(pid)
        component_by_id = {component.id: component for component in components}

        outgoing: Dict[str, List[Any]] = {}
        incoming: Dict[str, List[Any]] = {}
        for relationship in relationships:
            outgoing.setdefault(relationship.source_id, []).append(relationship)
            incoming.setdefault(relationship.target_id, []).append(relationship)

        visited = set(root.id for root in resolved_roots)
        queue = deque((root.id, 0) for root in resolved_roots)
        selected_relationship_ids = set()

        while queue and len(visited) < bounded_limit:
            current_id, current_depth = queue.popleft()
            if current_depth >= bounded_depth:
                continue

            candidate_relationships: Iterable[Any] = []
            if normalized_direction in {"down", "both"}:
                candidate_relationships = list(candidate_relationships) + outgoing.get(current_id, [])
            if normalized_direction in {"up", "both"}:
                candidate_relationships = list(candidate_relationships) + incoming.get(current_id, [])

            for relationship in candidate_relationships:
                next_id = None
                if relationship.source_id == current_id:
                    next_id = relationship.target_id
                elif relationship.target_id == current_id:
                    next_id = relationship.source_id

                if not next_id:
                    continue

                selected_relationship_ids.add(relationship.id)
                if next_id not in visited:
                    visited.add(next_id)
                    queue.append((next_id, current_depth + 1))
                if len(visited) >= bounded_limit:
                    break

        impacted_components = [
            _to_component_ref(component_by_id[component_id])
            for component_id in visited
            if component_id in component_by_id
        ]
        impacted_components.sort(key=lambda item: (item.get("name") or "", item.get("id") or ""))

        impacted_relationships = [
            relationship.model_dump(mode="json")
            for relationship in relationships
            if relationship.id in selected_relationship_ids
        ]

        return {
            "targets": [_to_component_ref(component) for component in resolved_roots],
            "depth": bounded_depth,
            "direction": normalized_direction,
            "components": impacted_components,
            "relationships": impacted_relationships,
            "truncated": len(visited) >= bounded_limit,
        }

    return await _with_project("impact_analysis", project_id, _handler)


async def repo_read_file(
    path: str,
    project_id: Optional[str] = None,
    start_line: Optional[int] = None,
    end_line: Optional[int] = None,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        return await runtime_mcp_tools.repo_read_file(
            project_id=pid,
            path=path,
            start_line=start_line,
            end_line=end_line,
        )

    return await _with_project("repo_read_file", project_id, _handler)


async def repo_search(
    pattern: str,
    project_id: Optional[str] = None,
    globs: Optional[List[str]] = None,
    max_matches: int = 50,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        return await runtime_mcp_tools.repo_search(
            project_id=pid,
            pattern=pattern,
            globs=globs,
            max_matches=max_matches,
        )

    return await _with_project("repo_search", project_id, _handler)


async def proposal_history(
    project_id: Optional[str] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        return await runtime_mcp_tools.proposal_history(project_id=pid, limit=limit)

    return await _with_project("proposal_history", project_id, _handler)


async def spec_history(
    project_id: Optional[str] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        return await runtime_mcp_tools.spec_history(project_id=pid, limit=limit)

    return await _with_project("spec_history", project_id, _handler)


def _build_proposal(project_id: str, proposal_payload: Dict[str, Any]) -> Proposal:
    normalized_payload = ProposalPayloadSchema.model_validate(proposal_payload).model_dump(
        mode="python"
    )
    return Proposal(
        id=str(uuid.uuid4()),
        project_id=project_id,
        status="pending",
        **normalized_payload,
    )


async def proposal_validate(
    proposal: Dict[str, Any],
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        proposal_model = _build_proposal(pid, proposal)
        validation = await proposal_validator.validate_proposal(proposal_model)
        return {
            "proposal": proposal_model.model_dump(mode="json"),
            "validation": validation.model_dump(mode="json"),
            "ok": validation.valid,
        }

    return await _with_project("proposal_validate", project_id, _handler)


async def proposal_create(
    proposal: Dict[str, Any],
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        proposal_model = _build_proposal(pid, proposal)
        validation = await proposal_validator.validate_proposal(proposal_model)
        proposal_model.validation_result = validation.model_dump(mode="json")
        await graph_store.create_proposal(proposal_model)
        return {
            "proposal": proposal_model.model_dump(mode="json"),
            "validation": validation.model_dump(mode="json"),
        }

    return await _with_project("proposal_create", project_id, _handler)


async def proposal_apply(
    proposal_id: str,
    project_id: Optional[str] = None,
    snapshot_name: Optional[str] = None,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        normalized = ProposalApplySchema.model_validate(
            {
                "proposal_id": proposal_id,
                "snapshot_name": snapshot_name,
            }
        )
        proposal = await graph_store.get_proposal(proposal_id)
        if not proposal:
            raise ValueError(f"Proposal not found: {normalized.proposal_id}")
        if proposal.project_id != pid:
            raise ValueError(
                f"Proposal {normalized.proposal_id} belongs to project {proposal.project_id}, not {pid}"
            )

        await graph_store.create_snapshot(
            proposal.project_id,
            normalized.snapshot_name or "Before applying proposal",
            f"Auto-snapshot before applying proposal {normalized.proposal_id}",
        )
        await graph_store.apply_proposal(normalized.proposal_id)
        await websocket_manager.send_message(
            proposal.project_id,
            "proposal_applied",
            {"proposal_id": normalized.proposal_id},
        )

        updated = await graph_store.get_proposal(normalized.proposal_id)
        return {
            "message": "Proposal applied successfully",
            "proposal": updated.model_dump(mode="json") if updated else None,
        }

    return await _with_project("proposal_apply", project_id, _handler)


async def spec_generate(
    proposal_id: str,
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        normalized = SpecGenerateSchema.model_validate({"proposal_id": proposal_id})
        spec = await spec_generator.generate(pid, normalized.proposal_id)
        await graph_store.create_spec(spec)
        return {"spec": spec.model_dump(mode="json")}

    return await _with_project("spec_generate", project_id, _handler)


async def spec_get(
    spec_id: str,
    project_id: Optional[str] = None,
) -> Dict[str, Any]:
    async def _handler(pid: str) -> Dict[str, Any]:
        normalized = SpecGetSchema.model_validate({"spec_id": spec_id})
        spec = await graph_store.get_spec(normalized.spec_id)
        if not spec:
            raise ValueError(f"Spec not found: {normalized.spec_id}")
        if spec.project_id != pid:
            raise ValueError(
                f"Spec {normalized.spec_id} belongs to project {spec.project_id}, not {pid}"
            )
        return {"spec": spec.model_dump(mode="json")}

    return await _with_project("spec_get", project_id, _handler)


def register_tools(register_tool: ToolRegistrar) -> None:
    """Register MCP tool handlers with the provided registrar callback."""
    register_tool(project_context, "project_context", "Return current project architecture context.")
    register_tool(
        architecture_bootstrap,
        "architecture_bootstrap",
        "Return bounded architecture bootstrap context for fast reasoning.",
    )
    register_tool(
        architecture_graph,
        "architecture_graph",
        "Return architectural nodes/edges for the active project.",
    )
    register_tool(
        architecture_search,
        "architecture_search",
        "Search architecture nodes/edges/components by query.",
    )
    register_tool(
        component_lookup,
        "component_lookup",
        "Lookup component details by id or name.",
    )
    register_tool(
        relationship_neighbors,
        "relationship_neighbors",
        "Return relationship neighborhood around a component.",
    )
    register_tool(
        impact_analysis,
        "impact_analysis",
        "Analyze impacted components/relationships for selected targets.",
    )
    register_tool(repo_read_file, "repo_read_file", "Read a file from the project root.")
    register_tool(repo_search, "repo_search", "Search repository files by regex.")
    register_tool(
        proposal_history,
        "proposal_history",
        "List recent proposals for the active project.",
    )
    register_tool(spec_history, "spec_history", "List recent specs for the active project.")

    register_tool(
        proposal_validate,
        "proposal_validate",
        "Validate a proposal payload against proposal schema/rules.",
    )
    register_tool(proposal_create, "proposal_create", "Create and persist a proposal.")
    register_tool(
        proposal_apply,
        "proposal_apply",
        "Apply a proposal and create a pre-apply snapshot.",
    )
    register_tool(
        spec_generate,
        "spec_generate",
        "Generate and persist a spec for a proposal.",
    )
    register_tool(spec_get, "spec_get", "Fetch a spec by id.")
