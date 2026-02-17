"""Build compact, evidence-rich architecture context packs."""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List

from models.domain import Component, Relationship
from services.mcp.ranking import (
    component_degree_index,
    include_by_scope,
    query_match_count,
    score_component,
    source_class,
    tokenize_query,
)


def _component_ref(component: Component) -> Dict[str, Any]:
    return {
        "id": component.id,
        "name": component.name,
        "type": component.type,
        "file_path": component.file_path,
        "language": component.language,
        "subsystem": component.subsystem,
        "layer": component.layer,
        "source_class": source_class(component),
    }


def _rank_hotspots(
    components: Iterable[Component],
    relationships: Iterable[Relationship],
    focus_query: str,
    scope: str,
    max_items: int,
) -> List[Dict[str, Any]]:
    terms = tokenize_query(focus_query)
    degree_index = component_degree_index(relationships)

    ranked: List[Dict[str, Any]] = []
    for component in components:
        component_score = score_component(
            component,
            degree=degree_index.get(component.id, 0),
            terms=terms,
        )
        if not include_by_scope(
            component_score["source_class"],
            scope=scope,
            has_query_match=component_score["query_matches"] > 0,
        ):
            continue

        ranked.append(
            {
                **_component_ref(component),
                "degree": degree_index.get(component.id, 0),
                "score": component_score["score"],
                "rank_reason": component_score["reasons"][:2],
                "query_matches": component_score["query_matches"],
            }
        )

    ranked.sort(
        key=lambda item: (
            float(item.get("score") or 0.0),
            int(item.get("degree") or 0),
            str(item.get("name") or ""),
        ),
        reverse=True,
    )
    return ranked[:max_items]


def _rank_boundaries(
    components: Dict[str, Component],
    relationships: Iterable[Relationship],
    focus_query: str,
    scope: str,
    max_items: int,
) -> List[Dict[str, Any]]:
    terms = tokenize_query(focus_query)
    boundaries: List[Dict[str, Any]] = []

    for relationship in relationships:
        source = components.get(relationship.source_id)
        target = components.get(relationship.target_id)
        if not source or not target:
            continue

        source_kind = source_class(source)
        target_kind = source_class(target)
        source_match = query_match_count(source, terms) > 0
        target_match = query_match_count(target, terms) > 0
        if not include_by_scope(source_kind, scope, source_match):
            continue
        if not include_by_scope(target_kind, scope, target_match):
            continue

        subsystem_cross = (source.subsystem or "") != (target.subsystem or "")
        layer_cross = (source.layer or "") != (target.layer or "")
        language_cross = (source.language or "") != (target.language or "")
        if not subsystem_cross and not layer_cross and not language_cross:
            continue

        score = 0.0
        reasons: List[str] = []
        if subsystem_cross:
            score += 2.0
            reasons.append("cross-subsystem")
        if layer_cross:
            score += 1.5
            reasons.append("cross-layer")
        if language_cross:
            score += 1.25
            reasons.append("cross-language")
        if source_match or target_match:
            score += 1.5
            reasons.append("query-relevant")

        boundaries.append(
            {
                "type": relationship.type,
                "score": round(score, 3),
                "rank_reason": reasons[:2],
                "source": _component_ref(source),
                "target": _component_ref(target),
                "subsystem_cross": subsystem_cross,
                "layer_cross": layer_cross,
                "language_cross": language_cross,
            }
        )

    boundaries.sort(
        key=lambda item: (
            float(item.get("score") or 0.0),
            str(item.get("type") or ""),
        ),
        reverse=True,
    )
    return boundaries[:max_items]


def _critical_paths(
    components: Dict[str, Component],
    relationships: Iterable[Relationship],
    hotspots: List[Dict[str, Any]],
    max_items: int,
) -> List[Dict[str, Any]]:
    by_component: Dict[str, List[Relationship]] = {}
    for relationship in relationships:
        by_component.setdefault(relationship.source_id, []).append(relationship)
        by_component.setdefault(relationship.target_id, []).append(relationship)

    paths: List[Dict[str, Any]] = []
    seen = set()
    for hotspot in hotspots[: min(6, len(hotspots))]:
        hotspot_id = str(hotspot.get("id") or "")
        for relationship in by_component.get(hotspot_id, []):
            source = components.get(relationship.source_id)
            target = components.get(relationship.target_id)
            if not source or not target:
                continue

            edge_key = (relationship.source_id, relationship.target_id, relationship.type)
            if edge_key in seen:
                continue
            seen.add(edge_key)

            paths.append(
                {
                    "relationship_type": relationship.type,
                    "from": _component_ref(source),
                    "to": _component_ref(target),
                }
            )
            if len(paths) >= max_items:
                return paths
    return paths


def _build_summary(
    components: Iterable[Component],
    relationships: Iterable[Relationship],
    hotspots: List[Dict[str, Any]],
    boundaries: List[Dict[str, Any]],
    focus_query: str,
) -> List[str]:
    component_list = list(components)
    relationship_list = list(relationships)
    by_language = Counter((component.language or "unknown") for component in component_list)
    dominant_languages = ", ".join(
        f"{language}:{count}" for language, count in by_language.most_common(3)
    )
    top_hotspots = ", ".join(
        str(item.get("name") or "")
        for item in hotspots[:3]
        if item.get("name")
    )

    lines = [
        f"{len(component_list)} components and {len(relationship_list)} relationships indexed.",
        f"Dominant languages: {dominant_languages or 'unknown'}.",
        f"{len(boundaries)} key cross-boundary relationships highlighted.",
    ]
    if top_hotspots:
        lines.append(f"Top hotspots: {top_hotspots}.")
    if (focus_query or "").strip():
        lines.append(f"Context prioritized for query: '{focus_query.strip()}'.")
    return lines


def build_context_pack(
    components: List[Component],
    relationships: List[Relationship],
    focus_query: str = "",
    scope: str = "default",
    max_items: int = 12,
) -> Dict[str, Any]:
    """Build compact context sections for architecture MCP responses."""
    bounded_max = max(3, min(max_items, 40))
    component_by_id = {component.id: component for component in components}

    hotspots = _rank_hotspots(
        components=components,
        relationships=relationships,
        focus_query=focus_query,
        scope=scope,
        max_items=bounded_max,
    )
    boundaries = _rank_boundaries(
        components=component_by_id,
        relationships=relationships,
        focus_query=focus_query,
        scope=scope,
        max_items=bounded_max,
    )
    critical_paths = _critical_paths(
        components=component_by_id,
        relationships=relationships,
        hotspots=hotspots,
        max_items=bounded_max,
    )

    evidence: List[Dict[str, Any]] = []
    seen = set()
    for hotspot in hotspots:
        file_path = str(hotspot.get("file_path") or "")
        component_id = str(hotspot.get("id") or "")
        key = (component_id, file_path)
        if key in seen:
            continue
        seen.add(key)
        evidence.append(
            {
                "component_id": component_id,
                "file_path": file_path,
                "why": hotspot.get("rank_reason") or [],
            }
        )
        if len(evidence) >= bounded_max:
            break

    summary = _build_summary(
        components=components,
        relationships=relationships,
        hotspots=hotspots,
        boundaries=boundaries,
        focus_query=focus_query,
    )

    return {
        "focus_query": (focus_query or "").strip(),
        "scope": (scope or "default").strip().lower() or "default",
        "summary": summary,
        "hotspots": hotspots,
        "key_boundaries": boundaries,
        "critical_paths": critical_paths,
        "evidence": evidence,
    }

