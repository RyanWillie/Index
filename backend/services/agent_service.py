"""Architecture chat agent service with Anthropic streaming support."""
import json
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional

import anthropic

from config import settings
from database.graph_store import graph_store


class AgentService:
    """Architecture agent for proposing changes and answering questions."""

    def __init__(self) -> None:
        self._client: Optional[anthropic.AsyncAnthropic] = None

    @property
    def client(self) -> anthropic.AsyncAnthropic:
        """Lazily initialize Anthropic client."""
        if self._client is None:
            self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        return self._client

    def is_configured(self) -> bool:
        """Return True when Anthropic API key is configured."""
        return bool(settings.anthropic_api_key)

    async def process_message(
        self,
        project_id: str,
        message: str,
        history: List[Dict[str, str]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Process a single chat message with a non-streaming completion."""
        if not self.is_configured():
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")

        system_prompt = await self._build_system_prompt(project_id, context)
        messages = self._build_messages(history, message)

        response = await self.client.messages.create(
            model=settings.claude_model,
            max_tokens=settings.max_tokens,
            system=system_prompt,
            messages=messages,
        )

        response_text = self._extract_text(response.content)
        proposal = self._extract_proposal(response_text)

        usage = None
        if response.usage:
            usage = {
                "input_tokens": getattr(response.usage, "input_tokens", 0),
                "output_tokens": getattr(response.usage, "output_tokens", 0),
            }

        return {
            "message": response_text,
            "proposal": proposal,
            "usage": usage,
        }

    async def stream_message(
        self,
        project_id: str,
        message: str,
        history: List[Dict[str, str]],
        on_chunk: Callable[[str], Awaitable[None]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Stream a chat completion and return final parsed artifacts."""
        if not self.is_configured():
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")

        system_prompt = await self._build_system_prompt(project_id, context)
        messages = self._build_messages(history, message)

        chunks: List[str] = []
        final_message = None

        async with self.client.messages.stream(
            model=settings.claude_model,
            max_tokens=settings.max_tokens,
            system=system_prompt,
            messages=messages,
        ) as stream:
            async for text in stream.text_stream:
                chunks.append(text)
                await on_chunk(text)
            final_message = await stream.get_final_message()

        final_text = "".join(chunks)
        if not final_text and final_message is not None:
            final_text = self._extract_text(final_message.content)

        proposal = self._extract_proposal(final_text)

        usage = None
        if final_message and getattr(final_message, "usage", None):
            usage = {
                "input_tokens": getattr(final_message.usage, "input_tokens", 0),
                "output_tokens": getattr(final_message.usage, "output_tokens", 0),
            }

        return {
            "message": final_text,
            "proposal": proposal,
            "usage": usage,
        }

    async def _build_system_prompt(
        self, project_id: str, context: Optional[Dict[str, Any]]
    ) -> str:
        """Build architecture-aware system prompt with project context."""
        project = await graph_store.get_project(project_id)
        metadata = await graph_store.get_system_metadata(project_id)
        architecture = await graph_store.get_architectural_graph(project_id)

        subsystems = []
        layers = []
        patterns = []
        concerns = []
        if metadata:
            subsystems = [s.model_dump(mode="json") for s in metadata.subsystems]
            layers = [l.model_dump(mode="json") for l in metadata.layers]
            patterns = [p.model_dump(mode="json") for p in metadata.patterns]
            concerns = metadata.concerns

        nodes = [n.model_dump(mode="json") for n in architecture.get("nodes", [])]
        edges = [e.model_dump(mode="json") for e in architecture.get("edges", [])]

        architecture_context = {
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

        return (
            "You are a software architecture assistant for this indexed project.\n"
            "Use the provided architecture context to give concrete, implementation-aware guidance.\n"
            "Be concise, actionable, and accurate to the current system design.\n"
            "If you are proposing an architecture change, include a JSON proposal inside a fenced ```json block.\n"
            "The JSON proposal must match this shape:\n"
            "{\n"
            '  "feature_name": string,\n'
            '  "description": string,\n'
            '  "reasoning": string,\n'
            '  "affected_subsystems": string[],\n'
            '  "new_components": [{"name": string, "type": string, "file_path": string, "subsystem": string, "layer": string, "description": string, "implementation_notes"?: string}],\n'
            '  "modified_components": [{"component_id": string, "changes": string, "reasoning": string}],\n'
            '  "new_relationships": [{"source_name": string, "target_name": string, "type": string, "description": string}],\n'
            '  "data_flow_changes": [{"from_subsystem": string, "to_subsystem": string, "description": string, "data_type"?: string}],\n'
            '  "implementation_order": string[]\n'
            "}\n"
            "Do not invent components that conflict with obvious existing boundaries.\n\n"
            "Architecture Context (hidden, machine readable):\n"
            f"{json.dumps(architecture_context, ensure_ascii=True, default=str)}"
        )

    def _build_messages(
        self, history: List[Dict[str, str]], message: str
    ) -> List[Dict[str, str]]:
        """Build Anthropic message list from history plus current user prompt."""
        messages: List[Dict[str, str]] = []
        for item in history:
            role = item.get("role", "user")
            if role not in {"user", "assistant"}:
                continue
            content = item.get("content", "")
            if not content:
                continue
            messages.append({"role": role, "content": content})

        messages.append({"role": "user", "content": message})
        return messages

    def _extract_text(self, blocks: Any) -> str:
        """Extract plain text from Anthropic content blocks."""
        if isinstance(blocks, str):
            return blocks
        if not blocks:
            return ""

        parts: List[str] = []
        for block in blocks:
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
        return "".join(parts).strip()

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
        fenced_matches = re.findall(r"```json\s*(\{.*?\})\s*```", response_text, re.DOTALL)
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
        """Normalize proposal variants to the backend Proposal schema."""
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
                    "subsystem": str(comp.get("subsystem") or (affected_subsystems[0] if affected_subsystems else "General")),
                    "layer": str(comp.get("layer") or comp.get("architectural_layer") or "application"),
                    "description": str(comp.get("description") or comp.get("responsibility") or ""),
                    "implementation_notes": comp.get("implementation_notes"),
                }
            )

        modified_components: List[Dict[str, Any]] = []
        for comp in raw.get("modified_components", []) or []:
            if not isinstance(comp, dict):
                continue
            component_id = str(
                comp.get("component_id")
                or comp.get("component_name")
                or comp.get("name")
                or ""
            ).strip()
            if not component_id:
                continue

            changes_value = comp.get("changes", "")
            if isinstance(changes_value, list):
                changes_text = "; ".join(str(item) for item in changes_value if item)
            else:
                changes_text = str(changes_value)

            modified_components.append(
                {
                    "component_id": component_id,
                    "changes": changes_text or "Update component behavior",
                    "reasoning": str(comp.get("reasoning") or comp.get("rationale") or ""),
                }
            )

        new_relationships: List[Dict[str, Any]] = []
        for rel in raw.get("new_relationships", []) or []:
            if not isinstance(rel, dict):
                continue
            source_name = str(rel.get("source_name") or rel.get("source") or "").strip()
            target_name = str(rel.get("target_name") or rel.get("target") or "").strip()
            if not source_name or not target_name:
                continue

            new_relationships.append(
                {
                    "source_name": source_name,
                    "target_name": target_name,
                    "type": str(rel.get("type") or "uses"),
                    "description": str(
                        rel.get("description")
                        or rel.get("semantic_relationship")
                        or rel.get("data_flow")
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
            description = str(
                flow.get("description")
                or flow.get("modification")
                or flow.get("flow")
                or ""
            ).strip()

            if not description:
                continue
            if not from_subsystem:
                from_subsystem = "Unknown"
            if not to_subsystem:
                to_subsystem = "Unknown"

            item = {
                "from_subsystem": from_subsystem,
                "to_subsystem": to_subsystem,
                "description": description,
            }
            if flow.get("data_type"):
                item["data_type"] = str(flow["data_type"])
            data_flow_changes.append(item)

        implementation_order = self._to_str_list(raw.get("implementation_order"))

        proposal = {
            "feature_name": str(raw.get("feature_name") or raw.get("title") or "Architecture Update"),
            "description": str(raw.get("description") or ""),
            "reasoning": str(raw.get("reasoning") or raw.get("why") or ""),
            "affected_subsystems": affected_subsystems,
            "new_components": new_components,
            "modified_components": modified_components,
            "new_relationships": new_relationships,
            "data_flow_changes": data_flow_changes,
            "implementation_order": implementation_order,
        }

        return proposal

    def _to_str_list(self, value: Any) -> List[str]:
        """Convert value to a compact list of strings."""
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item) for item in value if str(item).strip()]
        return [str(value)] if str(value).strip() else []


agent_service = AgentService()
