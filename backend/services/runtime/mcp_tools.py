"""Read-only architecture/repository tools exposed through internal MCP bridge."""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from database.graph_store import graph_store


_MAX_FILE_CHARS = 20000
_MAX_FILE_BYTES = 1_000_000
_MAX_SEARCH_MATCHES = 200
_SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
}


class MCPToolError(ValueError):
    """Raised for invalid or unsafe MCP tool requests."""


class MCPTools:
    """Read-only tools backing architecture-aware runtime sessions."""

    async def architecture_overview(self, project_id: str) -> Dict[str, Any]:
        project = await graph_store.get_project(project_id)
        if not project:
            raise MCPToolError("Project not found")

        components = await graph_store.get_all_components(project_id)
        relationships = await graph_store.get_all_relationships(project_id)
        architecture = await graph_store.get_architectural_graph(project_id)
        metadata = await graph_store.get_system_metadata(project_id)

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
                "architecture_nodes": len(architecture.get("nodes", [])),
                "architecture_edges": len(architecture.get("edges", [])),
                "subsystems": len(metadata.subsystems) if metadata else 0,
                "layers": len(metadata.layers) if metadata else 0,
            },
            "subsystems": [s.model_dump(mode="json") for s in (metadata.subsystems if metadata else [])],
            "layers": [l.model_dump(mode="json") for l in (metadata.layers if metadata else [])],
            "patterns": [p.model_dump(mode="json") for p in (metadata.patterns if metadata else [])],
            "concerns": list(metadata.concerns) if metadata else [],
        }

    async def architecture_search(
        self, project_id: str, query: str, limit: int = 20
    ) -> Dict[str, Any]:
        q = query.strip().lower()
        if not q:
            raise MCPToolError("query must not be empty")
        limit = max(1, min(limit, 200))

        architecture = await graph_store.get_architectural_graph(project_id)
        nodes = architecture.get("nodes", [])
        edges = architecture.get("edges", [])
        components = await graph_store.get_all_components(project_id)

        node_matches = []
        for node in nodes:
            hay = f"{node.name} {node.description} {node.node_type}".lower()
            if q in hay:
                node_matches.append(node.model_dump(mode="json"))

        edge_matches = []
        for edge in edges:
            hay = f"{edge.label} {edge.description}".lower()
            if q in hay:
                edge_matches.append(edge.model_dump(mode="json"))

        component_matches = []
        for comp in components:
            hay = f"{comp.name} {comp.type} {comp.file_path} {comp.subsystem or ''} {comp.layer or ''}".lower()
            if q in hay:
                component_matches.append(
                    {
                        "id": comp.id,
                        "name": comp.name,
                        "type": comp.type,
                        "file_path": comp.file_path,
                        "subsystem": comp.subsystem,
                        "layer": comp.layer,
                    }
                )

        return {
            "query": query,
            "nodes": node_matches[:limit],
            "edges": edge_matches[:limit],
            "components": component_matches[:limit],
        }

    async def component_lookup(self, project_id: str, name_or_id: str) -> Dict[str, Any]:
        key = name_or_id.strip()
        if not key:
            raise MCPToolError("name_or_id must not be empty")

        component = await graph_store.get_component(key)
        if component and component.project_id != project_id:
            component = None
        if not component:
            component = await graph_store.find_component_by_name(project_id, key)
        if not component:
            component = await graph_store.find_component_by_name_suffix(project_id, key)
        if not component:
            raise MCPToolError(f"Component not found: {name_or_id}")

        relationships = await graph_store.get_all_relationships(project_id, component.id)
        return {
            "component": component.model_dump(mode="json"),
            "relationships": [r.model_dump(mode="json") for r in relationships],
        }

    async def relationship_neighbors(
        self, project_id: str, component_id: str, depth: int = 1
    ) -> Dict[str, Any]:
        component = await graph_store.get_component(component_id)
        if not component or component.project_id != project_id:
            raise MCPToolError(f"Component not found: {component_id}")
        depth = max(1, min(depth, 4))

        relationships = await graph_store.get_all_relationships(project_id)
        by_source: Dict[str, List[Any]] = {}
        by_target: Dict[str, List[Any]] = {}
        for rel in relationships:
            by_source.setdefault(rel.source_id, []).append(rel)
            by_target.setdefault(rel.target_id, []).append(rel)

        visited = {component_id}
        frontier = {component_id}
        edge_ids = set()

        for _ in range(depth):
            next_frontier = set()
            for node_id in frontier:
                for rel in by_source.get(node_id, []):
                    edge_ids.add(rel.id)
                    if rel.target_id not in visited:
                        visited.add(rel.target_id)
                        next_frontier.add(rel.target_id)
                for rel in by_target.get(node_id, []):
                    edge_ids.add(rel.id)
                    if rel.source_id not in visited:
                        visited.add(rel.source_id)
                        next_frontier.add(rel.source_id)
            frontier = next_frontier
            if not frontier:
                break

        components = []
        for node_id in visited:
            comp = await graph_store.get_component(node_id)
            if comp and comp.project_id == project_id:
                components.append(comp.model_dump(mode="json"))

        selected_rels = [
            rel.model_dump(mode="json")
            for rel in relationships
            if rel.id in edge_ids
        ]

        return {
            "root_component_id": component_id,
            "depth": depth,
            "components": components,
            "relationships": selected_rels,
        }

    async def proposal_history(self, project_id: str, limit: int = 10) -> Dict[str, Any]:
        limit = max(1, min(limit, 50))
        proposals = await graph_store.list_proposals(project_id, limit=limit)
        return {
            "proposals": [p.model_dump(mode="json") for p in proposals],
            "count": len(proposals),
        }

    async def spec_history(self, project_id: str, limit: int = 10) -> Dict[str, Any]:
        limit = max(1, min(limit, 50))
        specs = await graph_store.list_specs(project_id)
        specs = specs[:limit]
        return {
            "specs": [s.model_dump(mode="json") for s in specs],
            "count": len(specs),
        }

    async def repo_read_file(
        self,
        project_id: str,
        path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> Dict[str, Any]:
        project_root = await self._resolve_project_root(project_id)
        file_path = self._resolve_project_file(project_root, path)
        if not file_path.exists() or not file_path.is_file():
            raise MCPToolError(f"File not found: {path}")
        if file_path.stat().st_size > _MAX_FILE_BYTES:
            raise MCPToolError(
                f"File too large to read safely (> {_MAX_FILE_BYTES} bytes): {path}"
            )

        text = file_path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()

        start = max(1, int(start_line or 1))
        end = int(end_line or len(lines))
        end = min(max(start, end), len(lines))

        selected = lines[start - 1 : end]
        output = "\n".join(selected)
        if len(output) > _MAX_FILE_CHARS:
            output = output[:_MAX_FILE_CHARS] + "\n... (truncated)"

        return {
            "path": str(file_path.relative_to(project_root)),
            "start_line": start,
            "end_line": end,
            "content": output,
        }

    async def repo_search(
        self,
        project_id: str,
        pattern: str,
        globs: Optional[List[str]] = None,
        max_matches: int = 50,
    ) -> Dict[str, Any]:
        project_root = await self._resolve_project_root(project_id)
        if not pattern.strip():
            raise MCPToolError("pattern must not be empty")

        max_matches = max(1, min(max_matches, _MAX_SEARCH_MATCHES))
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise MCPToolError(f"Invalid regex pattern: {exc}")
        include_globs = globs or ["**/*.py", "**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx", "**/*.md", "**/*.json"]

        matches: List[Dict[str, Any]] = []
        seen = set()
        for file_path in self._iter_candidate_files(project_root):
            rel = str(file_path.relative_to(project_root))
            if not any(fnmatch.fnmatch(rel, glob) for glob in include_globs):
                continue
            if rel in seen:
                continue
            seen.add(rel)
            if file_path.stat().st_size > _MAX_FILE_BYTES:
                continue

            try:
                content = file_path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue

            for line_no, line in enumerate(content.splitlines(), start=1):
                if regex.search(line):
                    matches.append(
                        {
                            "path": rel,
                            "line": line_no,
                            "snippet": line[:400],
                        }
                    )
                    if len(matches) >= max_matches:
                        return {
                            "pattern": pattern,
                            "matches": matches,
                            "truncated": True,
                        }

        return {
            "pattern": pattern,
            "matches": matches,
            "truncated": False,
        }

    async def _resolve_project_root(self, project_id: str) -> Path:
        project = await graph_store.get_project(project_id)
        if not project:
            raise MCPToolError("Project not found")
        return Path(project.path).expanduser().resolve()

    def _resolve_project_file(self, project_root: Path, raw_path: str) -> Path:
        path = (project_root / raw_path).resolve()
        if project_root != path and project_root not in path.parents:
            raise MCPToolError("Path escapes project root")
        return path

    def _iter_candidate_files(self, project_root: Path) -> Iterable[Path]:
        for path in project_root.rglob("*"):
            if not path.is_file():
                continue
            if any(part in _SKIP_DIRS for part in path.parts):
                continue
            yield path


mcp_tools = MCPTools()
