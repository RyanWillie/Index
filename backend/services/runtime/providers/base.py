"""Base provider contracts for terminal-runtime execution."""
from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Awaitable, Callable, Dict, Optional


ChunkHandler = Callable[[str], Awaitable[None]]


@dataclass
class RuntimeExecutionRequest:
    """Input payload for a single runtime execution call."""

    project_id: str
    project_path: str
    prompt: str
    read_only: bool
    mcp_url: Optional[str] = None
    session_id: Optional[str] = None
    on_chunk: Optional[ChunkHandler] = None


@dataclass
class RuntimeExecutionResult:
    """Normalized runtime execution output."""

    message: str
    usage: Optional[Dict[str, int]] = None
    session_id: Optional[str] = None
    raw_stdout: str = ""
    raw_stderr: str = ""
    return_code: int = 0


class RuntimeProvider(abc.ABC):
    """Abstract terminal runtime provider."""

    id: str
    label: str

    @abc.abstractmethod
    async def execute(self, request: RuntimeExecutionRequest) -> RuntimeExecutionResult:
        """Run a prompt through the provider and stream chunks if available."""
        raise NotImplementedError
