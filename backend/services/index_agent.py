"""Index Agent - LangGraph-powered architectural analysis with Explore Agents.

Replaces the old semantic_analyzer.py. Uses LangGraph for provider-agnostic
orchestration and the Anthropic SDK directly for Explore Agent calls.
"""
import asyncio
import json
import logging
import os
import socket
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict
from urllib.parse import urlparse

import anthropic
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, StateGraph

from api.websocket import websocket_manager
from config import settings
from database.graph_store import graph_store
from models.domain import (
    ArchitecturalEdge,
    ArchitecturalNode,
    Component,
    DataFlow,
    Layer,
    Pattern,
    Subsystem,
    SystemMetadata,
)


# ---------------------------------------------------------------------------
# Langfuse v3 (optional — singleton pattern)
# ---------------------------------------------------------------------------

_langfuse_initialized = False
_langfuse_warning_flags = {"init": False, "client": False, "callback": False}
logger = logging.getLogger(__name__)


def _warn_langfuse_once(flag_key: str, message: str) -> None:
    """Emit a one-time warning for a Langfuse integration failure."""
    if _langfuse_warning_flags.get(flag_key):
        return
    _langfuse_warning_flags[flag_key] = True
    logger.warning("Langfuse tracing disabled: %s", message)


def _init_langfuse() -> bool:
    """Initialize the Langfuse singleton once. Returns True if available."""
    global _langfuse_initialized
    if _langfuse_initialized:
        return True
    if not settings.langfuse_enabled:
        return False
    if not _is_langfuse_host_reachable(settings.langfuse_base_url):
        _warn_langfuse_once(
            "init",
            (
                "configured Langfuse host is unreachable "
                f"({settings.langfuse_base_url}); tracing disabled."
            ),
        )
        return False
    try:
        from langfuse import Langfuse
        Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_base_url,
        )
        _langfuse_initialized = True
        return True
    except ImportError as exc:
        _warn_langfuse_once(
            "init",
            f"python package 'langfuse' is not installed ({exc}). Install dependencies in backend/.venv.",
        )
        return False
    except Exception as exc:
        _warn_langfuse_once("init", f"failed to initialize Langfuse client ({exc}).")
        return False


def _is_langfuse_host_reachable(base_url: str) -> bool:
    """Check whether the configured Langfuse host is reachable.

    This prevents repeated OTLP exporter connection errors when a local
    Langfuse host is configured but not running.
    """
    try:
        parsed = urlparse(base_url)
        if not parsed.hostname:
            return False
        if parsed.port is not None:
            port = parsed.port
        elif parsed.scheme == "https":
            port = 443
        else:
            port = 80

        with socket.create_connection((parsed.hostname, port), timeout=0.5):
            return True
    except OSError:
        return False


def _get_langfuse():
    """Get the Langfuse singleton client. Returns None if disabled."""
    if not _init_langfuse():
        return None
    try:
        from langfuse import get_client
        return get_client()
    except Exception as exc:
        _warn_langfuse_once("client", f"failed to retrieve Langfuse client ({exc}).")
        return None


def _get_langfuse_callback():
    """Get Langfuse callback handler for LangChain (v3 — no args needed)."""
    if not _init_langfuse():
        return None
    try:
        from langfuse.langchain import CallbackHandler
        return CallbackHandler()
    except Exception as exc:
        _warn_langfuse_once("callback", f"failed to create Langfuse callback handler ({exc}).")
        return None


# ---------------------------------------------------------------------------
# Activity logging helper
# ---------------------------------------------------------------------------

async def _send_activity(project_id: str, activity_type: str, detail: dict) -> None:
    """Send an agent activity event over WebSocket.

    Args:
        project_id: Project ID
        activity_type: One of 'analyze', 'explore_start', 'explore_result', 'synthesize', 'complete', 'error'
        detail: Event-specific data
    """
    await websocket_manager.send_message(
        project_id,
        "agent_activity",
        {
            "timestamp": time.time(),
            "activity_type": activity_type,
            **detail,
        },
    )


# ---------------------------------------------------------------------------
# LangGraph State
# ---------------------------------------------------------------------------

class IndexAgentState(TypedDict):
    """State for the Index Agent LangGraph."""

    project_id: str
    project_path: str
    structural_summary: str
    exploration_results: list[dict]
    messages: list  # LangChain message objects for the LLM conversation
    pending_explore_requests: list[dict]  # explore calls requested by the LLM
    architectural_nodes: list[dict]
    architectural_edges: list[dict]
    iteration: int
    status: str  # 'analyzing' | 'exploring' | 'synthesizing' | 'done'


# ---------------------------------------------------------------------------
# Explore Agent (Direct Anthropic SDK)
# ---------------------------------------------------------------------------

_CODE_FENCE_MAP = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".md": "markdown",
    ".html": "html",
    ".css": "css",
    ".sql": "sql",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cc": "cpp",
    ".hh": "cpp",
    ".cxx": "cpp",
    ".hxx": "cpp",
    ".h": "cpp",
}


def _detect_code_fence_language(file_path: str) -> str:
    """Detect the code fence language hint from a file extension."""
    for ext, lang in _CODE_FENCE_MAP.items():
        if file_path.endswith(ext):
            return lang
    return ""


class ExploreAgent:
    """Reads specific code files and answers questions about them.

    Uses the Anthropic SDK directly for fast, focused single-turn calls.
    """

    def __init__(self):
        """Initialize with Anthropic async client."""
        self._client: Optional[anthropic.AsyncAnthropic] = None
        self._semaphore = asyncio.Semaphore(5)  # max 5 concurrent explores

    @property
    def client(self) -> anthropic.AsyncAnthropic:
        """Lazy-init the Anthropic client."""
        if self._client is None:
            self._client = anthropic.AsyncAnthropic(
                api_key=settings.anthropic_api_key
            )
        return self._client

    async def explore(
        self, file_paths: list[str], question: str, project_path: str
    ) -> str:
        """Read files from disk and answer a question about them.

        Args:
            file_paths: Relative file paths to read
            question: Question to answer about the code
            project_path: Absolute path to the project root

        Returns:
            LLM's answer about the code
        """
        async with self._semaphore:
            code_context = self._read_files(file_paths, project_path)

            if not code_context.strip():
                return "No readable code found at the specified paths."

            # Check if any actual code was read (not just "file not found" markers)
            if "```" not in code_context:
                return "No readable code found at the specified paths."

            prompt_content = (
                "You are a code analyst. Read the following code and answer the question.\n\n"
                f"## Code\n\n{code_context}\n\n"
                f"## Question\n\n{question}\n\n"
                "Be concise and focus on architectural insights: responsibilities, "
                "patterns, dependencies, and data flows."
            )

            # Langfuse v3: generation span auto-nests under the current trace context
            langfuse = _get_langfuse()
            if langfuse:
                with langfuse.start_as_current_observation(
                    as_type="generation",
                    name="explore_code",
                    model=settings.explore_model,
                    input={"file_paths": file_paths, "question": question},
                    metadata={"file_count": len(file_paths), "context_length": len(code_context)},
                ) as gen:
                    try:
                        response = await self.client.messages.create(
                            model=settings.explore_model,
                            max_tokens=settings.explore_max_tokens,
                            messages=[{"role": "user", "content": prompt_content}],
                        )
                        result = response.content[0].text
                        gen.update(
                            output=result,
                            usage={"input": response.usage.input_tokens, "output": response.usage.output_tokens},
                        )
                        return result
                    except Exception as e:
                        gen.update(output=f"Error: {e}", level="ERROR")
                        return f"Error exploring code: {e}"
            else:
                try:
                    response = await self.client.messages.create(
                        model=settings.explore_model,
                        max_tokens=settings.explore_max_tokens,
                        messages=[{"role": "user", "content": prompt_content}],
                    )
                    return response.content[0].text
                except Exception as e:
                    return f"Error exploring code: {e}"

    def _read_files(self, file_paths: list[str], project_path: str) -> str:
        """Read file contents from disk.

        Args:
            file_paths: Relative file paths
            project_path: Project root path

        Returns:
            Formatted code context string
        """
        sections = []
        root = Path(project_path)

        for rel_path in file_paths:
            full_path = root / rel_path
            if not full_path.exists() or not full_path.is_file():
                sections.append(f"### {rel_path}\n(file not found)\n")
                continue

            try:
                content = full_path.read_text(encoding="utf-8")
                # Cap individual files at 8000 chars to stay within token limits
                if len(content) > 8000:
                    content = content[:8000] + "\n... (truncated)"
                # Auto-detect language from file extension
                lang_hint = _detect_code_fence_language(rel_path)
                sections.append(f"### {rel_path}\n```{lang_hint}\n{content}\n```\n")
            except Exception:
                sections.append(f"### {rel_path}\n(could not read file)\n")

        return "\n".join(sections)


# Global explore agent instance
explore_agent = ExploreAgent()


# ---------------------------------------------------------------------------
# LLM Factory
# ---------------------------------------------------------------------------

def _get_index_llm():
    """Get the LLM for the Index Agent based on config.

    Returns a LangChain chat model bound with the explore_code tool.
    """
    if settings.index_agent_provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.index_agent_model,
            api_key=settings.openai_api_key,
            max_tokens=settings.analysis_max_tokens,
        )
    else:  # default: anthropic
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=settings.index_agent_model,
            api_key=settings.anthropic_api_key,
            max_tokens=settings.analysis_max_tokens,
        )


# ---------------------------------------------------------------------------
# Tool definitions for the Index Agent
# ---------------------------------------------------------------------------

EXPLORE_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "explore_code",
        "description": (
            "Read specific source code files and get an analysis of what they do. "
            "Use this to understand the responsibilities, patterns, and relationships "
            "in parts of the codebase you need more detail on."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "file_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of relative file paths to read (e.g. ['services/auth.py', 'models/user.py'])",
                },
                "question": {
                    "type": "string",
                    "description": "What you want to understand about these files",
                },
            },
            "required": ["file_paths", "question"],
        },
    },
}


# ---------------------------------------------------------------------------
# LangGraph Node Functions
# ---------------------------------------------------------------------------

async def analyze_node(state: IndexAgentState) -> dict:
    """LLM reviews the structural summary and exploration results.

    Decides whether to explore more code or declare understanding complete.
    """
    project_id = state["project_id"]
    iteration = state["iteration"]

    await websocket_manager.send_message(
        project_id,
        "indexing_progress",
        {
            "progress": 0.5 + (iteration * 0.04),  # 50% - 90% spread
            "phase": "architecture",
            "message": f"Index Agent analyzing structure (iteration {iteration + 1})...",
        },
    )

    await _send_activity(project_id, "analyze", {
        "iteration": iteration + 1,
        "message": f"Analyzing codebase structure (iteration {iteration + 1})",
        "has_prior_explorations": len(state.get("exploration_results", [])) > 0,
    })

    llm = _get_index_llm()

    # Build messages for the LLM
    messages = state.get("messages", [])

    if not messages:
        # First iteration - provide the full context
        system_msg = SystemMessage(content=_build_system_prompt())
        human_msg = HumanMessage(content=_build_analysis_prompt(state))
        messages = [system_msg, human_msg]
    # else: messages already contain the ongoing conversation with tool results

    # Bind the explore tool to the LLM
    llm_with_tools = llm.bind_tools(
        [
            {
                "name": "explore_code",
                "description": EXPLORE_TOOL_SCHEMA["function"]["description"],
                "parameters": EXPLORE_TOOL_SCHEMA["function"]["parameters"],
            }
        ]
    )

    response = await llm_with_tools.ainvoke(messages)

    # Append the AI response to the conversation
    updated_messages = messages + [response]

    # Check if the LLM wants to use tools
    tool_calls = getattr(response, "tool_calls", None) or []

    if tool_calls and iteration < 10:
        # LLM wants to explore more code
        pending_requests = []
        for tc in tool_calls:
            pending_requests.append(
                {
                    "id": tc["id"] if isinstance(tc, dict) else tc.get("id", str(uuid.uuid4())),
                    "file_paths": tc["args"]["file_paths"] if isinstance(tc, dict) else tc.get("args", {}).get("file_paths", []),
                    "question": tc["args"]["question"] if isinstance(tc, dict) else tc.get("args", {}).get("question", ""),
                }
            )

        await _send_activity(project_id, "explore_start", {
            "iteration": iteration + 1,
            "message": f"Exploring {len(pending_requests)} code area(s)",
            "requests": [
                {"files": r["file_paths"], "question": r["question"]}
                for r in pending_requests
            ],
        })

        return {
            "messages": updated_messages,
            "pending_explore_requests": pending_requests,
            "iteration": iteration + 1,
            "status": "exploring",
        }
    else:
        reason = "LLM satisfied with understanding" if not tool_calls else "Reached iteration limit (10)"
        await _send_activity(project_id, "analyze", {
            "iteration": iteration + 1,
            "message": f"Analysis complete — {reason}",
        })

        # LLM is done exploring (or we hit the iteration cap)
        return {
            "messages": updated_messages,
            "pending_explore_requests": [],
            "iteration": iteration + 1,
            "status": "synthesizing",
        }


async def explore_node(state: IndexAgentState) -> dict:
    """Execute pending explore requests concurrently via the Explore Agent."""
    project_id = state["project_id"]
    project_path = state["project_path"]
    pending = state.get("pending_explore_requests", [])

    if not pending:
        return {"status": "analyzing", "pending_explore_requests": []}

    # Progress update
    file_summary = ", ".join(
        req["file_paths"][0] if req["file_paths"] else "?" for req in pending[:3]
    )
    await websocket_manager.send_message(
        project_id,
        "indexing_progress",
        {
            "progress": 0.5 + (state["iteration"] * 0.04),
            "phase": "architecture",
            "message": f"Exploring code: {file_summary}...",
        },
    )

    # Run explore agents concurrently
    tasks = [
        explore_agent.explore(req["file_paths"], req["question"], project_path)
        for req in pending
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Build tool result messages to feed back into the conversation
    tool_messages = []
    exploration_results = list(state.get("exploration_results", []))

    for req, result in zip(pending, results):
        result_text = str(result) if isinstance(result, Exception) else result
        tool_messages.append(
            ToolMessage(
                content=result_text,
                tool_call_id=req["id"],
            )
        )
        exploration_results.append(
            {
                "file_paths": req["file_paths"],
                "question": req["question"],
                "answer": result_text,
            }
        )

        # Send per-exploration result activity
        summary = result_text[:200] + "..." if len(result_text) > 200 else result_text
        await _send_activity(project_id, "explore_result", {
            "files": req["file_paths"],
            "question": req["question"],
            "summary": summary,
            "is_error": isinstance(result, Exception),
        })

    updated_messages = list(state.get("messages", [])) + tool_messages

    return {
        "messages": updated_messages,
        "exploration_results": exploration_results,
        "pending_explore_requests": [],
        "status": "analyzing",
    }


async def synthesize_node(state: IndexAgentState) -> dict:
    """Ask the LLM to produce the final architectural nodes and edges."""
    project_id = state["project_id"]

    await websocket_manager.send_message(
        project_id,
        "indexing_progress",
        {
            "progress": 0.9,
            "phase": "architecture",
            "message": "Building architectural view...",
        },
    )

    await _send_activity(project_id, "synthesize", {
        "message": "Synthesizing architectural view from explorations",
        "total_explorations": len(state.get("exploration_results", [])),
        "total_iterations": state.get("iteration", 0),
    })

    llm = _get_index_llm()

    synthesis_prompt = HumanMessage(content=_build_synthesis_prompt(state))
    messages = list(state.get("messages", [])) + [synthesis_prompt]

    response = await llm.ainvoke(messages)
    response_text = response.content if isinstance(response.content, str) else str(response.content)

    # Parse the JSON output
    arch_nodes, arch_edges = _parse_architecture_output(response_text, state)

    await _send_activity(project_id, "complete", {
        "message": f"Architecture complete: {len(arch_nodes)} nodes, {len(arch_edges)} edges",
        "node_names": [n["name"] for n in arch_nodes],
        "edge_count": len(arch_edges),
    })

    return {
        "architectural_nodes": arch_nodes,
        "architectural_edges": arch_edges,
        "status": "done",
    }


# ---------------------------------------------------------------------------
# Routing logic
# ---------------------------------------------------------------------------

def route_after_analyze(state: IndexAgentState) -> str:
    """Route after the analyze node based on status."""
    if state.get("status") == "exploring":
        return "explore"
    return "synthesize"


# ---------------------------------------------------------------------------
# Build the LangGraph
# ---------------------------------------------------------------------------

def build_index_agent_graph() -> StateGraph:
    """Build and compile the Index Agent LangGraph."""
    graph = StateGraph(IndexAgentState)

    # Add nodes
    graph.add_node("analyze", analyze_node)
    graph.add_node("explore", explore_node)
    graph.add_node("synthesize", synthesize_node)

    # Set entry point
    graph.set_entry_point("analyze")

    # Add edges
    graph.add_conditional_edges(
        "analyze",
        route_after_analyze,
        {"explore": "explore", "synthesize": "synthesize"},
    )
    graph.add_edge("explore", "analyze")
    graph.add_edge("synthesize", END)

    return graph.compile()


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def _build_system_prompt() -> str:
    """Build the system prompt for the Index Agent."""
    return """You are an expert software architect analyzing a codebase to produce a high-level architectural view.

This codebase may include Python, TypeScript, JavaScript, and C++ code. Pay attention to how frontend and backend communicate via REST API calls, WebSocket events, and shared data contracts (Pydantic models ↔ TypeScript interfaces). For C++ components, pay attention to namespaces, class hierarchies, template patterns, and header/implementation file splits.

Your goal is to identify the major architectural building blocks of this system and how they relate to each other. Think in terms of:
- Services and subsystems (e.g., "Authentication Service", "Payment Processing")
- Architectural layers (e.g., "API Layer", "Business Logic", "Data Access")
- Module groups that form cohesive units
- Frontend/backend boundaries and cross-language communication patterns

You have access to the `explore_code` tool to read actual source code when you need more detail about specific files or directories. This works for Python, TypeScript, JavaScript, JSX/TSX, and C++ files.

Strategy:
1. Review the structural summary to get an overview (note the language breakdown and cross-language relationships)
2. Use explore_code to read key files that seem important or unclear
3. Build your understanding of the architecture iteratively
4. When you have a clear picture, stop exploring and say "ARCHITECTURE COMPLETE"

Do NOT try to represent every single file as its own node. Group related code into meaningful architectural concepts that a developer would recognize. Architectural nodes CAN span languages (e.g., "Project Indexing" might include both a Python backend service and the React UI that displays indexing progress). Aim for 4-12 architectural nodes for a typical project."""


def _build_analysis_prompt(state: IndexAgentState) -> str:
    """Build the initial analysis prompt with structural summary."""
    return f"""Analyze this codebase to identify its high-level architecture.

## Structural Summary

{state['structural_summary']}

Review this structure and decide:
1. Do you have enough information to identify the major architectural blocks?
2. Or do you need to explore specific files to understand their roles better?

If you need more detail, use the explore_code tool. If you have enough understanding, respond with "ARCHITECTURE COMPLETE" and I'll ask you to produce the final output."""


def _build_synthesis_prompt(state: IndexAgentState) -> str:
    """Build the synthesis prompt for final output."""
    return """Based on your analysis, produce the final architectural view as JSON.

Output ONLY valid JSON in this exact format (no markdown code blocks, no preamble):
{
  "nodes": [
    {
      "name": "Human-readable name",
      "description": "What this architectural block does",
      "node_type": "subsystem|service|layer|module_group",
      "component_names": ["module.name", "other.module", "ClassName"],
      "metadata": {
        "patterns": ["pattern names if any"],
        "concerns": ["any concerns"],
        "entry_points": ["key entry points"]
      }
    }
  ],
  "edges": [
    {
      "source": "Source Node Name",
      "target": "Target Node Name",
      "label": "depends on|calls|sends data to|etc",
      "description": "Semantic explanation of the relationship"
    }
  ]
}

Rules:
- Each node should group related components into a meaningful architectural concept
- Nodes CAN span languages (e.g., a "Project Indexing" node can include both Python services and React components)
- component_names should reference actual module/class names from the structural summary
- Every component should belong to exactly one node
- Edges should represent real architectural dependencies, not just import statements
- Include cross-language relationships (API calls, WebSocket events, type contracts) as edges where relevant
- Aim for 4-12 nodes depending on project complexity
- Node names should be clear and descriptive (e.g., "API Layer" not "api")"""


# ---------------------------------------------------------------------------
# Output parsing
# ---------------------------------------------------------------------------

def _parse_architecture_output(
    response_text: str, state: IndexAgentState
) -> tuple[list[dict], list[dict]]:
    """Parse the LLM's JSON output into architectural nodes and edges.

    Args:
        response_text: Raw LLM response
        state: Current agent state

    Returns:
        Tuple of (nodes_dicts, edges_dicts)
    """
    project_id = state["project_id"]

    # Try to extract JSON
    json_str = response_text.strip()

    # Handle markdown code blocks
    if "```json" in json_str:
        start = json_str.find("```json") + 7
        end = json_str.find("```", start)
        json_str = json_str[start:end].strip()
    elif "```" in json_str:
        start = json_str.find("```") + 3
        end = json_str.find("```", start)
        json_str = json_str[start:end].strip()

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError:
        # Fallback: try to find JSON object in the text
        brace_start = json_str.find("{")
        brace_end = json_str.rfind("}") + 1
        if brace_start >= 0 and brace_end > brace_start:
            try:
                data = json.loads(json_str[brace_start:brace_end])
            except json.JSONDecodeError:
                print(f"Failed to parse architecture JSON output")
                return [], []
        else:
            print(f"No JSON found in architecture output")
            return [], []

    # Convert to our format
    nodes = []
    node_name_to_id = {}

    for raw_node in data.get("nodes", []):
        node_id = f"arch_{uuid.uuid4().hex[:12]}"
        name = raw_node.get("name", "Unknown")
        node_name_to_id[name] = node_id

        # Resolve component_names to component IDs
        component_ids = _resolve_component_names(
            project_id, raw_node.get("component_names", [])
        )

        nodes.append(
            {
                "id": node_id,
                "project_id": project_id,
                "name": name,
                "description": raw_node.get("description", ""),
                "node_type": raw_node.get("node_type", "module_group"),
                "component_ids": component_ids,
                "metadata": raw_node.get("metadata", {}),
            }
        )

    edges = []
    for raw_edge in data.get("edges", []):
        source_name = raw_edge.get("source", "")
        target_name = raw_edge.get("target", "")
        source_id = node_name_to_id.get(source_name)
        target_id = node_name_to_id.get(target_name)

        if source_id and target_id:
            edges.append(
                {
                    "id": f"arch_edge_{uuid.uuid4().hex[:12]}",
                    "project_id": project_id,
                    "source_node_id": source_id,
                    "target_node_id": target_id,
                    "label": raw_edge.get("label", "relates to"),
                    "description": raw_edge.get("description", ""),
                    "metadata": {},
                }
            )

    return nodes, edges


def _resolve_component_names(project_id: str, names: list[str]) -> list[str]:
    """Resolve component names to their IDs by querying the database.

    Uses synchronous DB access since this runs in the agent's event loop.

    Args:
        project_id: Project ID
        names: List of component names to resolve

    Returns:
        List of resolved component IDs
    """
    from database.connection import db

    conn = db.connect()
    cursor = conn.cursor()
    resolved_ids = []

    for name in names:
        # Try exact match first
        cursor.execute(
            "SELECT id FROM components WHERE project_id = ? AND name = ?",
            (project_id, name),
        )
        row = cursor.fetchone()
        if row:
            resolved_ids.append(row["id"])
            continue

        # Try partial match (e.g., "auth" matches "services.auth")
        cursor.execute(
            "SELECT id FROM components WHERE project_id = ? AND name LIKE ?",
            (project_id, f"%{name}%"),
        )
        rows = cursor.fetchall()
        for r in rows:
            resolved_ids.append(r["id"])

    return resolved_ids


# ---------------------------------------------------------------------------
# Structural Summary Builder
# ---------------------------------------------------------------------------

async def _build_structural_summary(project_id: str) -> str:
    """Build a concise structural summary of the indexed codebase.

    Groups components by language and includes cross-language relationships.

    Args:
        project_id: Project ID

    Returns:
        Formatted summary string
    """
    components = await graph_store.get_all_components(project_id)
    relationships = await graph_store.get_all_relationships(project_id)

    # Group components by language, then by type
    by_language: dict[str, list[Component]] = {}
    for comp in components:
        lang = comp.language or "unknown"
        by_language.setdefault(lang, []).append(comp)

    modules = [c for c in components if c.type == "module"]
    classes = [c for c in components if c.type == "class"]
    structs = [c for c in components if c.type == "struct"]
    functions = [c for c in components if c.type == "function"]
    namespaces = [c for c in components if c.type == "namespace"]
    react_components = [c for c in components if c.type == "component"]
    hooks = [c for c in components if c.type == "hook"]
    interfaces = [c for c in components if c.type == "interface"]
    type_aliases = [c for c in components if c.type == "type_alias"]
    enums = [c for c in components if c.type == "enum"]

    # Build module tree with their children
    module_children: dict[str, list[Component]] = {}
    for comp in components:
        if comp.type in ("class", "struct", "function", "method", "component", "hook", "interface", "type_alias", "enum", "namespace"):
            parts = comp.id.split("::")
            if len(parts) >= 2:
                module_id = "::".join(parts[:2])
                if module_id not in module_children:
                    module_children[module_id] = []
                module_children[module_id].append(comp)

    # Relationship summaries
    imports = [r for r in relationships if r.type == "imports"]
    calls = [r for r in relationships if r.type == "calls"]
    inherits = [r for r in relationships if r.type == "inherits"]
    api_calls = [r for r in relationships if r.type == "api_call"]
    ws_events = [r for r in relationships if r.type == "ws_event"]
    type_contracts = [r for r in relationships if r.type == "type_contract"]

    lines = []

    # Language breakdown
    lang_counts = {lang: len(comps) for lang, comps in by_language.items()}
    lines.append(f"## Language breakdown: {', '.join(f'{lang}: {count} components' for lang, count in sorted(lang_counts.items()))}")
    lines.append("")

    # Component type counts
    counts = []
    counts.append(f"{len(modules)} modules")
    counts.append(f"{len(classes)} classes")
    if structs:
        counts.append(f"{len(structs)} structs")
    counts.append(f"{len(functions)} functions")
    if namespaces:
        counts.append(f"{len(namespaces)} namespaces")
    if react_components:
        counts.append(f"{len(react_components)} React components")
    if hooks:
        counts.append(f"{len(hooks)} hooks")
    if interfaces:
        counts.append(f"{len(interfaces)} interfaces")
    if type_aliases:
        counts.append(f"{len(type_aliases)} type aliases")
    if enums:
        counts.append(f"{len(enums)} enums")
    lines.append(f"Total: {', '.join(counts)}")

    # Relationship counts
    rel_counts = [f"{len(imports)} imports"]
    if calls:
        rel_counts.append(f"{len(calls)} call edges")
    if inherits:
        rel_counts.append(f"{len(inherits)} inheritance edges")
    if api_calls:
        rel_counts.append(f"{len(api_calls)} API call links")
    if ws_events:
        rel_counts.append(f"{len(ws_events)} WebSocket event links")
    if type_contracts:
        rel_counts.append(f"{len(type_contracts)} type contracts")
    lines.append(f"Relationships: {', '.join(rel_counts)}")
    lines.append("")

    # Group modules by language for clearer presentation
    for lang in sorted(by_language.keys()):
        lang_modules = [m for m in modules if (m.language or "unknown") == lang]
        if not lang_modules:
            continue

        lines.append(f"## {lang.title()} modules and their contents:")
        lines.append("")

        for module in sorted(lang_modules, key=lambda m: m.file_path):
            children = module_children.get(module.id, [])
            child_summary = []
            for child in children:
                if child.type == "class":
                    methods = child.metadata.get("methods", [])
                    bases = child.metadata.get("bases", [])
                    base_str = f" (extends {', '.join(str(b) for b in bases)})" if bases else ""
                    method_str = f" [{len(methods)} methods]" if methods else ""
                    template_str = " <template>" if child.metadata.get("is_template") else ""
                    child_summary.append(f"    class {child.name}{base_str}{method_str}{template_str}")
                elif child.type == "struct":
                    methods = child.metadata.get("methods", [])
                    bases = child.metadata.get("bases", [])
                    base_str = f" (extends {', '.join(str(b) for b in bases)})" if bases else ""
                    method_str = f" [{len(methods)} methods]" if methods else ""
                    template_str = " <template>" if child.metadata.get("is_template") else ""
                    child_summary.append(f"    struct {child.name}{base_str}{method_str}{template_str}")
                elif child.type == "namespace":
                    child_summary.append(f"    namespace {child.name}")
                elif child.type == "function":
                    async_str = "async " if child.metadata.get("is_async") else ""
                    child_summary.append(f"    {async_str}def {child.name}()")
                elif child.type == "component":
                    hooks_used = child.metadata.get("hooks_used", [])
                    hook_str = f" [hooks: {', '.join(hooks_used)}]" if hooks_used else ""
                    child_summary.append(f"    <Component> {child.name}{hook_str}")
                elif child.type == "hook":
                    child_summary.append(f"    hook {child.name}()")
                elif child.type == "interface":
                    fields = child.metadata.get("fields", [])
                    child_summary.append(f"    interface {child.name} [{len(fields)} fields]")
                elif child.type == "type_alias":
                    child_summary.append(f"    type {child.name}")
                elif child.type == "enum":
                    members = child.metadata.get("members", [])
                    child_summary.append(f"    enum {child.name} [{len(members)} members]")

            lines.append(f"  {module.file_path} ({module.name})")
            for cs in child_summary:
                lines.append(cs)

        lines.append("")

    # Cross-language relationships
    comp_lookup = {c.id: c for c in components}

    if api_calls:
        lines.append("## Cross-language: API call links (frontend → backend):")
        lines.append("")
        for rel in api_calls:
            source = comp_lookup.get(rel.source_id)
            target = comp_lookup.get(rel.target_id)
            if source and target:
                url = rel.metadata.get("url", "?")
                lines.append(f"  {source.name} → {target.name} ({url})")
        lines.append("")

    if ws_events:
        lines.append("## Cross-language: WebSocket event links (backend → frontend):")
        lines.append("")
        for rel in ws_events:
            source = comp_lookup.get(rel.source_id)
            target = comp_lookup.get(rel.target_id)
            if source and target:
                event = rel.metadata.get("event_type", "?")
                lines.append(f"  {source.name} → {target.name} (event: {event})")
        lines.append("")

    if type_contracts:
        lines.append("## Cross-language: Type contracts (Python model ↔ TS interface):")
        lines.append("")
        for rel in type_contracts:
            source = comp_lookup.get(rel.source_id)
            target = comp_lookup.get(rel.target_id)
            if source and target:
                lines.append(f"  {source.name} ↔ {target.name}")
        lines.append("")

    # Import graph
    lines.append("## Import graph:")
    lines.append("")
    for imp in imports:
        source = comp_lookup.get(imp.source_id)
        target = comp_lookup.get(imp.target_id)
        if source and target:
            lines.append(f"  {source.name} -> {target.name}")
    lines.append("")

    # Call graph
    if calls:
        lines.append("## Call graph:")
        lines.append("")
        for rel in calls:
            source = comp_lookup.get(rel.source_id)
            target = comp_lookup.get(rel.target_id)
            if source and target:
                lines.append(f"  {source.name} -> {target.name}")
        lines.append("")

    # Inheritance
    if inherits:
        lines.append("## Inheritance:")
        lines.append("")
        for rel in inherits:
            source = comp_lookup.get(rel.source_id)
            target = comp_lookup.get(rel.target_id)
            if source and target:
                lines.append(f"  {source.name} extends {target.name}")
        lines.append("")

    lines.append("## File listing (for explore_code tool):")
    lines.append("")
    for module in sorted(modules, key=lambda m: m.file_path):
        lines.append(f"  {module.file_path}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

class IndexAgent:
    """Orchestrates architectural analysis using LangGraph."""

    async def analyze(self, project_id: str) -> None:
        """Run the Index Agent to produce architectural nodes and edges.

        Args:
            project_id: Project ID to analyze
        """
        langfuse = _get_langfuse()

        try:
            print(f"Starting Index Agent analysis for project {project_id}")

            # Check if we have an API key
            has_anthropic = bool(settings.anthropic_api_key)
            has_openai = bool(settings.openai_api_key)

            if settings.index_agent_provider == "openai" and not has_openai:
                print("No OpenAI API key configured, skipping architecture analysis")
                await self._skip_analysis(project_id, "No OpenAI API key configured")
                return

            if settings.index_agent_provider == "anthropic" and not has_anthropic:
                print("No Anthropic API key configured, skipping architecture analysis")
                await self._skip_analysis(project_id, "No Anthropic API key configured")
                return

            # Get the project path
            project = await graph_store.get_project(project_id)
            if not project:
                print(f"Project {project_id} not found")
                return

            # Build structural summary
            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {
                    "progress": 0.5,
                    "phase": "architecture",
                    "message": "Building structural summary...",
                },
            )

            structural_summary = await _build_structural_summary(project_id)

            # Build and run the LangGraph
            compiled_graph = build_index_agent_graph()

            initial_state: IndexAgentState = {
                "project_id": project_id,
                "project_path": project.path,
                "structural_summary": structural_summary,
                "exploration_results": [],
                "messages": [],
                "pending_explore_requests": [],
                "architectural_nodes": [],
                "architectural_edges": [],
                "iteration": 0,
                "status": "analyzing",
            }

            # Langfuse v3: use context manager so all nested operations
            # (LangGraph callbacks + ExploreAgent generations) auto-nest
            if langfuse:
                with langfuse.start_as_current_observation(
                    as_type="span",
                    name="index-agent-analysis",
                    metadata={"project_id": project_id},
                ) as root_span:
                    final_state = await self._run_graph(
                        compiled_graph, initial_state, project_id
                    )
                    arch_nodes, arch_edges = await self._store_results(
                        final_state, project_id
                    )
                    root_span.update(output={
                        "nodes": len(arch_nodes),
                        "edges": len(arch_edges),
                        "iterations": final_state.get("iteration", 0),
                        "explorations": len(final_state.get("exploration_results", [])),
                    })
            else:
                final_state = await self._run_graph(
                    compiled_graph, initial_state, project_id
                )
                arch_nodes, arch_edges = await self._store_results(
                    final_state, project_id
                )

            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {
                    "progress": 1.0,
                    "phase": "architecture",
                    "message": f"Architecture analysis complete ({len(arch_nodes)} nodes, {len(arch_edges)} edges)",
                },
            )

            iterations = final_state.get("iteration", 0)
            explorations = len(final_state.get("exploration_results", []))
            print(
                f"Index Agent complete for project {project_id}: "
                f"{len(arch_nodes)} nodes, {len(arch_edges)} edges, "
                f"{iterations} iterations, {explorations} explorations"
            )

        except Exception as e:
            print(f"Error in Index Agent for project {project_id}: {e}")
            import traceback
            traceback.print_exc()
            await graph_store.log_error(
                "index_agent", str(e), project_id=project_id
            )
            await websocket_manager.send_message(
                project_id,
                "indexing_progress",
                {
                    "progress": 1.0,
                    "phase": "architecture",
                    "message": f"Architecture analysis failed: {str(e)}",
                },
            )
            await _send_activity(project_id, "error", {"message": str(e)})

        finally:
            if langfuse:
                langfuse.flush()

    async def _run_graph(self, compiled_graph, initial_state, project_id):
        """Run the LangGraph with optional Langfuse callback."""
        invoke_config = {}
        lf_callback = _get_langfuse_callback()
        if lf_callback:
            invoke_config["callbacks"] = [lf_callback]

        return await compiled_graph.ainvoke(initial_state, config=invoke_config)

    async def _store_results(self, final_state, project_id):
        """Store architectural nodes and edges from the final state."""
        arch_nodes = [
            ArchitecturalNode(**n)
            for n in final_state.get("architectural_nodes", [])
        ]
        arch_edges = [
            ArchitecturalEdge(**e)
            for e in final_state.get("architectural_edges", [])
        ]

        await graph_store.store_architectural_nodes(project_id, arch_nodes)
        await graph_store.store_architectural_edges(project_id, arch_edges)
        await graph_store.store_system_metadata(
            project_id,
            self._build_system_metadata(project_id, arch_nodes, arch_edges),
        )

        return arch_nodes, arch_edges

    def _build_system_metadata(
        self,
        project_id: str,
        arch_nodes: list[ArchitecturalNode],
        arch_edges: list[ArchitecturalEdge],
    ) -> SystemMetadata:
        """Build SystemMetadata from architectural nodes/edges.

        The legacy side panel still reads `system_metadata`, so we synthesize it
        from Index Agent outputs to keep UI metadata populated.
        """
        subsystems: list[Subsystem] = []
        layers: list[Layer] = []
        patterns_by_name: dict[str, Pattern] = {}
        concerns: list[str] = []
        data_flows: list[DataFlow] = []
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
                concern_text = str(concern).strip()
                if concern_text:
                    concerns.append(concern_text)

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
        ordered_layers = sorted(layers, key=lambda layer: layer.level)

        return SystemMetadata(
            id=str(uuid.uuid4()),
            project_id=project_id,
            subsystems=subsystems,
            layers=ordered_layers,
            data_flows=data_flows,
            patterns=list(patterns_by_name.values()),
            concerns=deduped_concerns,
        )

    async def _skip_analysis(self, project_id: str, reason: str) -> None:
        """Send skip notification via WebSocket."""
        await websocket_manager.send_message(
            project_id,
            "indexing_progress",
            {
                "progress": 1.0,
                "phase": "architecture",
                "message": f"Skipped architecture analysis ({reason})",
            },
        )


# Global instance
index_agent = IndexAgent()
