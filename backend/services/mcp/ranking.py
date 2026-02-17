"""Ranking helpers for concise, relevance-focused architecture context."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Set

from models.domain import Component, Relationship


_LOW_SIGNAL_CLASSES = {"test", "generated", "vendor"}


def tokenize_query(query: str) -> Set[str]:
    """Tokenize a free-form query into lowercase terms."""
    return {
        token
        for token in re.split(r"[^a-zA-Z0-9_]+", (query or "").lower())
        if token
    }


def source_class(component: Component) -> str:
    """Return normalized source class for a component."""
    metadata = component.metadata or {}
    raw = str(metadata.get("source_class") or "production").strip().lower()
    return raw or "production"


def is_low_signal(source_kind: str) -> bool:
    """Return whether source class is generally noisy for architecture summaries."""
    return source_kind in _LOW_SIGNAL_CLASSES


def query_match_count(component: Component, terms: Set[str]) -> int:
    """Count how many query terms are present in component descriptors."""
    if not terms:
        return 0
    haystack = " ".join(
        [
            component.name.lower(),
            component.type.lower(),
            component.file_path.lower(),
            (component.subsystem or "").lower(),
            (component.layer or "").lower(),
        ]
    )
    return sum(1 for term in terms if term in haystack)


def component_degree_index(relationships: Iterable[Relationship]) -> Counter[str]:
    """Build undirected degree index over component IDs."""
    degree: Counter[str] = Counter()
    for relationship in relationships:
        degree[relationship.source_id] += 1
        degree[relationship.target_id] += 1
    return degree


def score_component(component: Component, degree: int, terms: Set[str]) -> Dict[str, Any]:
    """Score a component and provide short ranking reasons."""
    matches = query_match_count(component, terms)
    source_kind = source_class(component)

    score = 0.0
    reasons: List[str] = []

    if degree:
        score += min(degree, 40) * 0.35
        reasons.append(f"connected ({degree} links)")

    if matches:
        score += matches * 2.0
        reasons.append(f"query match ({matches})")

    if component.type in {"module", "class"}:
        score += 0.4

    if component.subsystem:
        score += 0.2
    if component.layer:
        score += 0.2

    if is_low_signal(source_kind) and not matches:
        score -= 3.0
        reasons.append(f"de-prioritized ({source_kind})")

    if not reasons:
        reasons.append("structural context")

    return {
        "score": round(score, 3),
        "query_matches": matches,
        "source_class": source_kind,
        "reasons": reasons,
    }


def include_by_scope(
    source_kind: str,
    scope: str,
    has_query_match: bool,
) -> bool:
    """Determine whether a component should be included for the requested scope."""
    normalized_scope = (scope or "default").strip().lower()

    if normalized_scope == "all":
        return True
    if normalized_scope == "production":
        return source_kind == "production"

    # default scope: suppress low-signal components unless query explicitly matches
    if is_low_signal(source_kind) and not has_query_match:
        return False
    return True

