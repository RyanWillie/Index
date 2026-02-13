"""Architecture chat service backed by terminal runtime sessions."""
from __future__ import annotations

import re
import json
from typing import Any, Awaitable, Callable, Dict, List, Optional

from database.graph_store import graph_store
from services.runtime.prompts import build_chat_prompt
from services.runtime.session_manager import runtime_session_manager


class AgentService:
    """Architecture assistant for proposing changes and answering questions."""

    def is_configured(self) -> bool:
        """Return True when at least one runtime provider is installed."""
        # Provider selection validation is enforced at request time.
        return True

    async def process_message(
        self,
        project_id: str,
        message: str,
        history: List[Dict[str, str]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Process a single non-streaming chat message."""
        collected: List[str] = []

        async def collect(chunk: str) -> None:
            collected.append(chunk)

        result = await self.stream_message(
            project_id=project_id,
            message=message,
            history=history,
            on_chunk=collect,
            context=context,
        )

        # If streaming provider didn't emit chunk callbacks, keep final output.
        if not collected and result.get("message"):
            collected.append(str(result["message"]))

        return result

    async def stream_message(
        self,
        project_id: str,
        message: str,
        history: List[Dict[str, str]],
        on_chunk: Callable[[str], Awaitable[None]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Stream a chat completion using selected terminal runtime provider."""
        architecture_context = await self._build_architecture_context(project_id, context)
        prompt = build_chat_prompt(
            user_message=message,
            history=history,
            architecture_context=architecture_context,
            context=context,
        )

        result = await runtime_session_manager.execute_prompt(
            project_id=project_id,
            prompt=prompt,
            on_chunk=on_chunk,
        )

        final_text = str(result.get("message") or "").strip()
        proposal = self._extract_proposal(final_text)

        return {
            "message": final_text,
            "proposal": proposal,
            "usage": result.get("usage"),
        }

    async def _build_architecture_context(
        self,
        project_id: str,
        context: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        project = await graph_store.get_project(project_id)
        metadata = await graph_store.get_system_metadata(project_id)
        architecture = await graph_store.get_architectural_graph(project_id)

        subsystems = [s.model_dump(mode="json") for s in (metadata.subsystems if metadata else [])]
        layers = [l.model_dump(mode="json") for l in (metadata.layers if metadata else [])]
        patterns = [p.model_dump(mode="json") for p in (metadata.patterns if metadata else [])]
        concerns = list(metadata.concerns) if metadata else []

        nodes = [n.model_dump(mode="json") for n in architecture.get("nodes", [])]
        edges = [e.model_dump(mode="json") for e in architecture.get("edges", [])]

        return {
            "project": {
                "id": project_id,
                "name": project.name if project else project_id,
                "path": project.path if project else "",
            },
            "subsystems": subsystems,
            "layers": layers,
            "patterns": patterns,
            "concerns": concerns,
            "architecture_nodes": nodes,
            "architecture_edges": edges,
            "selected_focus": context or {},
        }

    def _extract_proposal(self, response_text: str) -> Optional[Dict[str, Any]]:
        """Extract and normalize a proposal JSON object from response text."""
        raw = self._extract_json_object(response_text)
        if not raw:
            return None
        return self._normalize_proposal(raw)

    def _extract_json_object(self, response_text: str) -> Optional[Dict[str, Any]]:
        """Extract first valid JSON object from fenced block or raw text."""
        if not response_text:
            return None

        candidates: List[str] = []
        fenced_matches = re.findall(
            r"```json\s*(\{.*?\})\s*```", response_text, re.DOTALL
        )
        candidates.extend(fenced_matches)

        if not candidates:
            start = response_text.find("{")
            end = response_text.rfind("}")
            if start != -1 and end != -1 and end > start:
                candidates.append(response_text[start : end + 1])

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed

        return None

    def _normalize_proposal(self, raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Normalize proposal variants to backend Proposal schema."""
        if not raw:
            return None

        affected_subsystems = self._to_str_list(
            raw.get("affected_subsystems") or raw.get("subsystems")
        )

        new_components: List[Dict[str, Any]] = []
        for comp in raw.get("new_components", []) or []:
            if not isinstance(comp, dict):
                continue
            name = str(comp.get("name", "")).strip()
            if not name:
                continue

            new_components.append(
                {
                    "name": name,
                    "type": str(comp.get("type") or "component"),
                    "file_path": str(comp.get("file_path") or comp.get("path") or ""),
                    "subsystem": str(
                        comp.get("subsystem")
                        or (affected_subsystems[0] if affected_subsystems else "General")
                    ),
                    "layer": str(
                        comp.get("layer")
                        or comp.get("architectural_layer")
                        or "application"
                    ),
                    "description": str(
                        comp.get("description") or comp.get("responsibility") or ""
                    ),
                    "implementation_notes": comp.get("implementation_notes"),
                }
            )

        modified_components: List[Dict[str, Any]] = []
        for comp in raw.get("modified_components", []) or []:
            if not isinstance(comp, dict):
                continue
            component_id = str(comp.get("component_id", "")).strip()
            if not component_id:
                continue
            modified_components.append(
                {
                    "component_id": component_id,
                    "changes": str(comp.get("changes") or ""),
                    "reasoning": str(comp.get("reasoning") or ""),
                }
            )

        new_relationships: List[Dict[str, Any]] = []
        for rel in raw.get("new_relationships", []) or []:
            if not isinstance(rel, dict):
                continue
            source = str(rel.get("source_name") or rel.get("source") or "").strip()
            target = str(rel.get("target_name") or rel.get("target") or "").strip()
            if not source or not target:
                continue
            new_relationships.append(
                {
                    "source_name": source,
                    "target_name": target,
                    "type": str(rel.get("type") or "depends_on"),
                    "description": str(
                        rel.get("description")
                        or rel.get("semantic_relationship")
                        or ""
                    ),
                }
            )

        data_flow_changes: List[Dict[str, Any]] = []
        for flow in raw.get("data_flow_changes", []) or []:
            if not isinstance(flow, dict):
                continue
            from_subsystem = str(flow.get("from_subsystem") or "").strip()
            to_subsystem = str(flow.get("to_subsystem") or "").strip()
            description = str(flow.get("description") or "").strip()
            if not from_subsystem or not to_subsystem:
                continue
            data_flow_changes.append(
                {
                    "from_subsystem": from_subsystem,
                    "to_subsystem": to_subsystem,
                    "description": description,
                    "data_type": flow.get("data_type"),
                }
            )

        proposal = {
            "feature_name": str(
                raw.get("feature_name") or raw.get("name") or raw.get("title") or "Untitled Change"
            ),
            "description": str(raw.get("description") or ""),
            "reasoning": str(raw.get("reasoning") or raw.get("rationale") or ""),
            "affected_subsystems": affected_subsystems,
            "new_components": new_components,
            "modified_components": modified_components,
            "new_relationships": new_relationships,
            "data_flow_changes": data_flow_changes,
            "implementation_order": self._to_str_list(raw.get("implementation_order")),
        }

        if not proposal["feature_name"].strip():
            return None

        return proposal

    def _to_str_list(self, value: Any) -> List[str]:
        """Normalize unknown list-like values to List[str]."""
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            text = value.strip()
            return [text] if text else []
        return [str(value).strip()]


agent_service = AgentService()
