"""Parse runtime architecture synthesis output and derive system metadata."""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Tuple

from database.connection import db
from models.domain import (
    ArchitecturalEdge,
    ArchitecturalNode,
    DataFlow,
    Layer,
    Pattern,
    Subsystem,
    SystemMetadata,
)


def parse_architecture_output(
    response_text: str,
    project_id: str,
) -> Tuple[List[ArchitecturalNode], List[ArchitecturalEdge]]:
    """Parse model JSON output into architectural nodes/edges."""
    if not response_text:
        raise ValueError("Empty architecture output")

    data = _extract_json_payload(response_text)

    raw_nodes = data.get("nodes", []) if isinstance(data, dict) else []
    raw_edges = data.get("edges", []) if isinstance(data, dict) else []

    node_name_to_id: Dict[str, str] = {}
    nodes: List[ArchitecturalNode] = []

    for raw_node in raw_nodes:
        if not isinstance(raw_node, dict):
            continue
        name = str(raw_node.get("name", "")).strip()
        if not name:
            continue

        node_id = f"arch_{uuid.uuid4().hex[:12]}"
        node_name_to_id[name] = node_id

        component_ids = _resolve_component_names(
            project_id, raw_node.get("component_names", []) or []
        )

        nodes.append(
            ArchitecturalNode(
                id=node_id,
                project_id=project_id,
                name=name,
                description=str(raw_node.get("description", "")),
                node_type=str(raw_node.get("node_type", "module_group")),
                component_ids=component_ids,
                metadata=raw_node.get("metadata", {}) or {},
            )
        )

    edges: List[ArchitecturalEdge] = []
    for raw_edge in raw_edges:
        if not isinstance(raw_edge, dict):
            continue
        source_name = str(raw_edge.get("source", "")).strip()
        target_name = str(raw_edge.get("target", "")).strip()
        source_id = node_name_to_id.get(source_name)
        target_id = node_name_to_id.get(target_name)
        if not source_id or not target_id:
            continue

        edges.append(
            ArchitecturalEdge(
                id=f"arch_edge_{uuid.uuid4().hex[:12]}",
                project_id=project_id,
                source_node_id=source_id,
                target_node_id=target_id,
                label=str(raw_edge.get("label", "relates to")),
                description=str(raw_edge.get("description", "")),
                metadata=raw_edge.get("metadata", {}) or {},
            )
        )

    return nodes, edges


def build_system_metadata(
    project_id: str,
    arch_nodes: List[ArchitecturalNode],
    arch_edges: List[ArchitecturalEdge],
) -> SystemMetadata:
    """Build legacy system metadata payload from architecture graph."""
    subsystems: List[Subsystem] = []
    layers: List[Layer] = []
    patterns_by_name: Dict[str, Pattern] = {}
    concerns: List[str] = []
    data_flows: List[DataFlow] = []

    node_by_id = {node.id: node for node in arch_nodes}
    next_layer_level = 0

    for node in arch_nodes:
        metadata = node.metadata or {}

        if node.node_type in {"subsystem", "service", "module_group"}:
            subsystems.append(
                Subsystem(
                    name=node.name,
                    responsibility=node.description,
                    components=node.component_ids,
                )
            )

        if node.node_type == "layer":
            raw_level = metadata.get("level")
            level = raw_level if isinstance(raw_level, int) else next_layer_level
            next_layer_level += 1
            layers.append(
                Layer(
                    name=node.name,
                    level=level,
                    components=node.component_ids,
                )
            )

        for concern in metadata.get("concerns", []):
            text = str(concern).strip()
            if text:
                concerns.append(text)

        for pattern_name in metadata.get("patterns", []):
            key = str(pattern_name).strip()
            if not key:
                continue
            if key not in patterns_by_name:
                patterns_by_name[key] = Pattern(
                    name=key,
                    description=f"Observed in {node.name}",
                    components=[node.name],
                )
            elif node.name not in patterns_by_name[key].components:
                patterns_by_name[key].components.append(node.name)

    for edge in arch_edges:
        source = node_by_id.get(edge.source_node_id)
        target = node_by_id.get(edge.target_node_id)
        if not source or not target:
            continue
        data_flows.append(
            DataFlow(
                from_subsystem=source.name,
                to_subsystem=target.name,
                description=edge.description,
                data_type=edge.label,
            )
        )

    deduped_concerns = list(dict.fromkeys(concerns))
    ordered_layers = sorted(layers, key=lambda item: item.level)

    return SystemMetadata(
        id=str(uuid.uuid4()),
        project_id=project_id,
        subsystems=subsystems,
        layers=ordered_layers,
        data_flows=data_flows,
        patterns=list(patterns_by_name.values()),
        concerns=deduped_concerns,
    )


def _extract_json_payload(response_text: str) -> Dict[str, Any]:
    text = response_text.strip()

    if "```json" in text:
        start = text.find("```json") + 7
        end = text.find("```", start)
        if end > start:
            text = text[start:end].strip()
    elif "```" in text:
        start = text.find("```") + 3
        end = text.find("```", start)
        if end > start:
            text = text[start:end].strip()

    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        payload = json.loads(text[start : end + 1])
        if isinstance(payload, dict):
            return payload

    raise ValueError("Failed to parse architecture JSON output")


def _resolve_component_names(project_id: str, names: List[str]) -> List[str]:
    """Resolve component names to IDs using exact then partial matching."""
    conn = db.connect()
    cursor = conn.cursor()
    resolved_ids: List[str] = []

    for raw_name in names:
        name = str(raw_name).strip()
        if not name:
            continue

        cursor.execute(
            "SELECT id FROM components WHERE project_id = ? AND name = ?",
            (project_id, name),
        )
        row = cursor.fetchone()
        if row:
            resolved_ids.append(str(row["id"]))
            continue

        cursor.execute(
            "SELECT id FROM components WHERE project_id = ? AND name LIKE ?",
            (project_id, f"%{name}%"),
        )
        rows = cursor.fetchall()
        for match in rows:
            component_id = str(match["id"])
            if component_id not in resolved_ids:
                resolved_ids.append(component_id)

    return resolved_ids
