"""Prompt builders for runtime-backed architecture reasoning."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Dict, List, Optional

from config import settings


_PROPOSAL_SCHEMA_TEXT = """{
  "feature_name": string,
  "description": string,
  "reasoning": string,
  "affected_subsystems": string[],
  "new_components": [{"name": string, "type": string, "file_path": string, "subsystem": string, "layer": string, "description": string, "implementation_notes"?: string}],
  "modified_components": [{"component_id": string, "changes": string, "reasoning": string}],
  "new_relationships": [{"source_name": string, "target_name": string, "type": string, "description": string}],
  "data_flow_changes": [{"from_subsystem": string, "to_subsystem": string, "description": string, "data_type"?: string}],
  "implementation_order": string[]
}"""


@lru_cache(maxsize=1)
def load_persona() -> str:
    """Load persona text from configured prompt file."""
    path = settings.runtime_persona_resolved
    try:
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        return (
            "You are a software architecture assistant. Be precise, repository-grounded, "
            "and implementation-focused."
        )


def _render_history(history: List[Dict[str, str]]) -> str:
    lines: List[str] = []
    for item in history:
        role = str(item.get("role", "user")).strip().lower()
        if role not in {"user", "assistant"}:
            continue
        content = str(item.get("content", "")).strip()
        if not content:
            continue
        lines.append(f"[{role}] {content}")
    return "\n".join(lines)


def build_chat_prompt(
    user_message: str,
    history: List[Dict[str, str]],
    architecture_context: Dict[str, Any],
    context: Optional[Dict[str, Any]] = None,
) -> str:
    """Build runtime prompt for architecture chat."""
    persona = load_persona()
    history_text = _render_history(history)

    return (
        f"# Persona\n{persona}\n\n"
        "# Runtime Instructions\n"
        "- Use architecture context and MCP tools when useful.\n"
        "- Keep guidance concrete and implementation-aware.\n"
        "- If proposing architecture changes, include a JSON proposal in a fenced ```json block.\n"
        f"- Proposal JSON schema:\n{_PROPOSAL_SCHEMA_TEXT}\n\n"
        "# Project Context (JSON)\n"
        f"{json.dumps(architecture_context, ensure_ascii=True, default=str)}\n\n"
        "# Selected UI Focus (JSON)\n"
        f"{json.dumps(context or {}, ensure_ascii=True, default=str)}\n\n"
        "# Conversation History\n"
        f"{history_text if history_text else '(none)'}\n\n"
        "# User Message\n"
        f"{user_message.strip()}\n"
    )


def build_architecture_synthesis_prompt(
    structural_summary: str,
    project_context: Dict[str, Any],
) -> str:
    """Build prompt for index-time architectural synthesis."""
    persona = load_persona()
    return (
        f"# Persona\n{persona}\n\n"
        "# Objective\n"
        "Produce a high-level architecture graph for this project.\n"
        "Use MCP tools to improve precision where needed.\n\n"
        "# Project Context (JSON)\n"
        f"{json.dumps(project_context, ensure_ascii=True, default=str)}\n\n"
        "# Structural Summary\n"
        f"{structural_summary}\n\n"
        "# Output Contract\n"
        "Return ONLY valid JSON (no markdown) in this exact shape:\n"
        "{\n"
        '  "nodes": [\n'
        "    {\n"
        '      "name": "Human-readable name",\n'
        '      "description": "What this architectural block does",\n'
        '      "node_type": "subsystem|service|layer|module_group",\n'
        '      "component_names": ["module.name", "ClassName"],\n'
        '      "metadata": {\n'
        '        "patterns": ["pattern names if any"],\n'
        '        "concerns": ["any concerns"],\n'
        '        "entry_points": ["key entry points"]\n'
        "      }\n"
        "    }\n"
        "  ],\n"
        '  "edges": [\n'
        "    {\n"
        '      "source": "Source Node Name",\n'
        '      "target": "Target Node Name",\n'
        '      "label": "depends on|calls|sends data to|etc",\n'
        '      "description": "Semantic explanation"\n'
        "    }\n"
        "  ]\n"
        "}\n"
    )
