"""Cross-language relationship resolver.

Three resolution passes run after all language indexers complete:
1. API Call Resolution — maps TS fetch/axios calls to Python route handlers
2. WebSocket Event Resolution — maps emitted events to handled events
3. Type Contract Resolution — maps Pydantic models to TS interfaces
"""
import re
from typing import Dict, List, Set, Tuple

from database.graph_store import graph_store
from models.domain import Component, Relationship


def _normalize_url(url: str) -> str:
    """Normalize URL templates for comparison.

    Converts ${var}, {param}, :param to {_} for matching.
    """
    # Template literals: ${anything}
    url = re.sub(r'\$\{[^}]+\}', '{_}', url)
    # FastAPI/Flask path params: {anything}
    url = re.sub(r'\{[^}]+\}', '{_}', url)
    # Express-style params: :param
    url = re.sub(r':[a-zA-Z_]\w*', '{_}', url)
    # Strip trailing slashes for consistent matching
    return url.rstrip('/')


class CrossLanguageResolver:
    """Detects and creates cross-language relationships."""

    async def resolve(self, project_id: str) -> Dict[str, int]:
        """Run all resolution passes and return counts of created relationships.

        Args:
            project_id: Project ID

        Returns:
            Dict with counts per pass, e.g. {"api_call": 3, "ws_event": 2, "type_contract": 1}
        """
        components = await graph_store.get_all_components(project_id)
        existing_rels = await graph_store.get_all_relationships(project_id)
        existing_rel_ids: Set[str] = {r.id for r in existing_rels}

        counts = {}

        api_rels = await self._resolve_api_calls(project_id, components, existing_rel_ids)
        counts["api_call"] = len(api_rels)
        existing_rel_ids.update(r.id for r in api_rels)

        ws_rels = await self._resolve_ws_events(project_id, components, existing_rel_ids)
        counts["ws_event"] = len(ws_rels)
        existing_rel_ids.update(r.id for r in ws_rels)

        type_rels = await self._resolve_type_contracts(project_id, components, existing_rel_ids)
        counts["type_contract"] = len(type_rels)

        total = sum(counts.values())
        if total > 0:
            print(f"Cross-language resolver created {total} relationships: {counts}")

        return counts

    # ------------------------------------------------------------------
    # Pass 1: API Call Resolution
    # ------------------------------------------------------------------

    async def _resolve_api_calls(
        self,
        project_id: str,
        components: List[Component],
        existing_ids: Set[str],
    ) -> List[Relationship]:
        """Match TS api_calls metadata to Python route_path metadata."""
        created = []

        # Build route map: normalized_url -> (component, http_method)
        route_map: Dict[str, List[Tuple[Component, str]]] = {}
        for comp in components:
            route_path = comp.metadata.get("route_path")
            if route_path and comp.language == "python":
                http_method = comp.metadata.get("http_method", "GET")
                normalized = _normalize_url(route_path)
                route_map.setdefault(normalized, []).append((comp, http_method))

        if not route_map:
            return created

        # Find TS components with api_calls
        for comp in components:
            api_calls = comp.metadata.get("api_calls", [])
            if not api_calls or comp.language not in ("typescript", "javascript"):
                continue

            for call_info in api_calls:
                url = call_info.get("url", "")
                method = call_info.get("method", "GET")
                normalized = _normalize_url(url)

                matches = route_map.get(normalized, [])
                for handler, handler_method in matches:
                    # Prefer matching HTTP methods, but still create relationship if URL matches
                    rel_id = f"{comp.id}->api_call->{handler.id}"
                    if rel_id in existing_ids:
                        continue

                    rel = Relationship(
                        id=rel_id,
                        project_id=project_id,
                        source_id=comp.id,
                        target_id=handler.id,
                        type="api_call",
                        metadata={
                            "url": url,
                            "method": method,
                            "handler_method": handler_method,
                        },
                    )
                    await graph_store.create_relationship(rel)
                    created.append(rel)

        return created

    # ------------------------------------------------------------------
    # Pass 2: WebSocket Event Resolution
    # ------------------------------------------------------------------

    async def _resolve_ws_events(
        self,
        project_id: str,
        components: List[Component],
        existing_ids: Set[str],
    ) -> List[Relationship]:
        """Match Python ws_events_emitted to TS ws_events_handled."""
        created = []

        # Build emitter map: event_type -> [component]
        emitter_map: Dict[str, List[Component]] = {}
        for comp in components:
            events = comp.metadata.get("ws_events_emitted", [])
            for event in events:
                emitter_map.setdefault(event, []).append(comp)

        if not emitter_map:
            return created

        # Find TS components that handle these events
        for comp in components:
            handled = comp.metadata.get("ws_events_handled", [])
            if not handled or comp.language not in ("typescript", "javascript"):
                continue

            for event in handled:
                emitters = emitter_map.get(event, [])
                for emitter in emitters:
                    rel_id = f"{emitter.id}->ws_event->{comp.id}"
                    if rel_id in existing_ids:
                        continue

                    rel = Relationship(
                        id=rel_id,
                        project_id=project_id,
                        source_id=emitter.id,
                        target_id=comp.id,
                        type="ws_event",
                        metadata={"event_type": event},
                    )
                    await graph_store.create_relationship(rel)
                    created.append(rel)

        return created

    # ------------------------------------------------------------------
    # Pass 3: Type Contract Resolution
    # ------------------------------------------------------------------

    async def _resolve_type_contracts(
        self,
        project_id: str,
        components: List[Component],
        existing_ids: Set[str],
    ) -> List[Relationship]:
        """Match Python BaseModel classes to TS interfaces/type aliases by name and fields."""
        created = []

        # Find Python classes extending BaseModel
        python_models: List[Component] = []
        for comp in components:
            if comp.language == "python" and comp.type == "class":
                bases = comp.metadata.get("bases", [])
                if any("BaseModel" in (b or "") for b in bases):
                    python_models.append(comp)

        if not python_models:
            return created

        # Find TS interfaces and type aliases
        ts_types: List[Component] = []
        for comp in components:
            if comp.language in ("typescript", "javascript") and comp.type in ("interface", "type_alias"):
                ts_types.append(comp)

        if not ts_types:
            return created

        # Match by name similarity
        for py_model in python_models:
            py_name = py_model.name
            for ts_type in ts_types:
                ts_name = ts_type.name

                # Exact name match
                if py_name == ts_name:
                    rel = self._create_type_contract(
                        project_id, py_model, ts_type, "exact_name", existing_ids
                    )
                    if rel:
                        await graph_store.create_relationship(rel)
                        created.append(rel)
                    continue

                # Suffix match: ComponentResponse (Python) ↔ ComponentResponse (TS)
                # Also handles: ComponentCreate (Py) ↔ ComponentCreate (TS)
                if py_name.endswith(ts_name) or ts_name.endswith(py_name):
                    rel = self._create_type_contract(
                        project_id, py_model, ts_type, "suffix_match", existing_ids
                    )
                    if rel:
                        await graph_store.create_relationship(rel)
                        created.append(rel)
                    continue

                # Field overlap check (>70% overlap)
                py_fields = set(self._extract_python_model_fields(py_model))
                ts_fields = set(ts_type.metadata.get("fields", []))
                if py_fields and ts_fields:
                    overlap = len(py_fields & ts_fields)
                    total = max(len(py_fields), len(ts_fields))
                    if total > 0 and overlap / total > 0.7:
                        rel = self._create_type_contract(
                            project_id, py_model, ts_type, "field_overlap", existing_ids
                        )
                        if rel:
                            await graph_store.create_relationship(rel)
                            created.append(rel)

        return created

    def _create_type_contract(
        self,
        project_id: str,
        py_model: Component,
        ts_type: Component,
        match_type: str,
        existing_ids: Set[str],
    ) -> Relationship | None:
        """Create a type_contract relationship if it doesn't already exist."""
        rel_id = f"{py_model.id}->type_contract->{ts_type.id}"
        if rel_id in existing_ids:
            return None

        return Relationship(
            id=rel_id,
            project_id=project_id,
            source_id=py_model.id,
            target_id=ts_type.id,
            type="type_contract",
            metadata={"match_type": match_type},
        )

    @staticmethod
    def _extract_python_model_fields(comp: Component) -> List[str]:
        """Heuristic: extract field names from a Python model's code snippet.

        Looks for lines like: field_name: Type or field_name = ...
        """
        fields = []
        snippet = comp.code_snippet or ""
        for line in snippet.split("\n"):
            line = line.strip()
            # Skip class def line, docstrings, methods
            if line.startswith("class ") or line.startswith('"""') or line.startswith("def ") or line.startswith("#"):
                continue
            # Match: name: Type or name: Type = default
            match = re.match(r'^(\w+)\s*:', line)
            if match:
                fields.append(match.group(1))
        return fields


cross_language_resolver = CrossLanguageResolver()
