"""Legacy compatibility wrapper for architecture analysis.

This module now delegates architecture synthesis to the runtime-backed analyzer.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from database.graph_store import graph_store
from services.runtime.architecture_parser import parse_architecture_output
from services.runtime_analyzer import runtime_architecture_analyzer


class ExploreAgent:
    """Compatibility helper used by unit tests."""

    def _read_files(self, file_paths: list[str], project_path: str) -> str:
        sections: List[str] = []
        root = Path(project_path)

        for rel_path in file_paths:
            full_path = root / rel_path
            if not full_path.exists() or not full_path.is_file():
                sections.append(f"### {rel_path}\n(file not found)\n")
                continue

            try:
                content = full_path.read_text(encoding="utf-8")
                if len(content) > 8000:
                    content = content[:8000] + "\n... (truncated)"
                sections.append(f"### {rel_path}\n```\n{content}\n```\n")
            except Exception:
                sections.append(f"### {rel_path}\n(could not read file)\n")

        return "\n".join(sections)

    async def explore(self, file_paths: list[str], question: str, project_path: str) -> str:
        code_context = self._read_files(file_paths, project_path)
        if "```" not in code_context:
            return "No readable code found at the specified paths."

        return (
            "Runtime-driven exploration is active. "
            f"Read {len(file_paths)} file(s) for question: {question}"
        )


def build_index_agent_graph():
    """Compatibility shim for historical tests."""
    return object()


def route_after_analyze(state: dict) -> str:
    """Compatibility routing helper."""
    if state.get("status") == "exploring":
        return "explore"
    return "synthesize"


async def _build_structural_summary(project_id: str) -> str:
    """Compatibility summary builder."""
    components = await graph_store.get_all_components(project_id)
    relationships = await graph_store.get_all_relationships(project_id)

    modules = [c for c in components if c.type == "module"]
    classes = [c for c in components if c.type == "class"]
    imports = [r for r in relationships if r.type == "imports"]

    lines: List[str] = []
    lines.append(f"Total: {len(modules)} modules, {len(classes)} classes")
    lines.append("")
    lines.append("## Modules")
    for module in sorted(modules, key=lambda c: c.file_path):
        lines.append(f"  {module.file_path}")
    lines.append("")
    lines.append("## Import graph:")
    for rel in imports:
        lines.append(f"  {rel.source_id} -> {rel.target_id}")
    lines.append("")
    lines.append("## File listing")
    for module in sorted(modules, key=lambda c: c.file_path):
        lines.append(f"  {module.file_path}")

    return "\n".join(lines)


def _parse_architecture_output(response_text: str, state: Dict[str, Any]):
    """Compatibility wrapper around runtime architecture parser."""
    project_id = state["project_id"]
    nodes, edges = parse_architecture_output(response_text, project_id)
    return [node.model_dump(mode="json") for node in nodes], [
        edge.model_dump(mode="json") for edge in edges
    ]


class IndexAgent:
    """Legacy entrypoint that now delegates to runtime analyzer."""

    async def analyze(self, project_id: str) -> None:
        await runtime_architecture_analyzer.analyze(project_id)


explore_agent = ExploreAgent()
index_agent = IndexAgent()
