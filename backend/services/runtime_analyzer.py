"""Runtime-backed architecture analyzer used during indexing."""
from __future__ import annotations

from collections import Counter
from typing import Dict, List

from api.websocket import websocket_manager
from database.graph_store import graph_store
from models.domain import Component, Relationship
from services.runtime.architecture_parser import (
    build_system_metadata,
    parse_architecture_output,
)
from services.runtime.prompts import build_architecture_synthesis_prompt
from services.runtime.session_manager import runtime_session_manager


class RuntimeArchitectureAnalyzer:
    """Build architecture nodes/edges using terminal runtime sessions."""

    async def analyze(self, project_id: str) -> None:
        project = await graph_store.get_project(project_id)
        if not project:
            raise RuntimeError(f"Project not found: {project_id}")

        disabled_reason = await runtime_session_manager.get_chat_disabled_reason("indexed")
        if disabled_reason:
            raise RuntimeError(
                f"Architecture analysis unavailable: {disabled_reason}"
            )

        await websocket_manager.send_message(
            project_id,
            "indexing_progress",
            {
                "progress": 0.52,
                "phase": "architecture",
                "message": "Preparing architecture synthesis context...",
            },
        )

        structural_summary = await self._build_structural_summary(project_id)
        prompt = build_architecture_synthesis_prompt(
            structural_summary=structural_summary,
            project_context={
                "project_id": project.id,
                "project_name": project.name,
                "project_path": project.path,
            },
        )

        await websocket_manager.send_message(
            project_id,
            "indexing_progress",
            {
                "progress": 0.7,
                "phase": "architecture",
                "message": "Runtime is synthesizing architectural graph...",
            },
        )

        result = await runtime_session_manager.execute_prompt(
            project_id=project_id,
            prompt=prompt,
            on_chunk=None,
        )
        raw_output = result.get("message", "")

        nodes, edges = parse_architecture_output(raw_output, project_id)

        await graph_store.store_architectural_nodes(project_id, nodes)
        await graph_store.store_architectural_edges(project_id, edges)
        await graph_store.store_system_metadata(
            project_id,
            build_system_metadata(project_id, nodes, edges),
        )

        await websocket_manager.send_message(
            project_id,
            "indexing_progress",
            {
                "progress": 1.0,
                "phase": "architecture",
                "message": f"Architecture analysis complete ({len(nodes)} nodes, {len(edges)} edges)",
            },
        )

    async def _build_structural_summary(self, project_id: str) -> str:
        components = await graph_store.get_all_components(project_id)
        relationships = await graph_store.get_all_relationships(project_id)

        by_language = Counter((c.language or "unknown") for c in components)
        by_type = Counter(c.type for c in components)
        by_rel = Counter(r.type for r in relationships)

        lines: List[str] = []
        lines.append("## Component counts by language")
        for language, count in sorted(by_language.items()):
            lines.append(f"- {language}: {count}")
        lines.append("")

        lines.append("## Component counts by type")
        for comp_type, count in sorted(by_type.items()):
            lines.append(f"- {comp_type}: {count}")
        lines.append("")

        lines.append("## Relationship counts by type")
        for rel_type, count in sorted(by_rel.items()):
            lines.append(f"- {rel_type}: {count}")
        lines.append("")

        lines.append("## Representative modules")
        modules = [c for c in components if c.type == "module"]
        for module in sorted(modules, key=lambda c: c.file_path)[:250]:
            lines.append(f"- {module.file_path} ({module.name})")

        lines.append("")
        lines.append("## Cross-language relationships")
        for rel in relationships:
            if rel.type not in {"api_call", "ws_event", "type_contract"}:
                continue
            lines.append(f"- {rel.type}: {rel.source_id} -> {rel.target_id}")

        return "\n".join(lines)


runtime_architecture_analyzer = RuntimeArchitectureAnalyzer()
