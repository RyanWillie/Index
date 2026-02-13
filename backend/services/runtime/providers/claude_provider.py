"""Claude Code CLI runtime provider."""
from __future__ import annotations

import json
from typing import List

from config import settings
from services.runtime.providers.base import (
    RuntimeExecutionRequest,
    RuntimeExecutionResult,
    RuntimeProvider,
)
from services.runtime.providers.utils import run_streaming_command


class ClaudeRuntimeProvider(RuntimeProvider):
    """Executes prompts through the `claude` CLI."""

    id = "claude"
    label = "Claude Code CLI"

    def _build_mcp_config(self, request: RuntimeExecutionRequest) -> str:
        assert request.mcp_url
        payload = {
            "mcpServers": {
                "architecture-runtime": {
                    "transport": "http",
                    "url": request.mcp_url,
                }
            }
        }
        return json.dumps(payload, ensure_ascii=True)

    def _build_command(self, request: RuntimeExecutionRequest, include_mcp: bool = True) -> List[str]:
        args: List[str] = [
            settings.claude_bin,
            "-p",
            "--output-format",
            "stream-json",
            "--include-partial-messages",
            "--permission-mode",
            "plan" if request.read_only else "default",
        ]

        if request.session_id:
            args.extend(["--session-id", request.session_id])

        if include_mcp and request.mcp_url:
            args.extend(["--mcp-config", self._build_mcp_config(request), "--strict-mcp-config"])

        args.append(request.prompt)
        return args

    async def execute(self, request: RuntimeExecutionRequest) -> RuntimeExecutionResult:
        cmd = self._build_command(request, include_mcp=True)
        message, stderr_text, return_code, discovered_session_id = await run_streaming_command(
            cmd=cmd,
            cwd=request.project_path,
            on_chunk=request.on_chunk,
        )

        # Retry without MCP bridge if MCP transport setup fails.
        if return_code != 0 and request.mcp_url:
            cmd = self._build_command(request, include_mcp=False)
            message, stderr_text, return_code, discovered_session_id = await run_streaming_command(
                cmd=cmd,
                cwd=request.project_path,
                on_chunk=request.on_chunk,
            )

        if return_code != 0:
            raise RuntimeError(
                "Claude runtime failed"
                + (f": {stderr_text}" if stderr_text else "")
            )

        return RuntimeExecutionResult(
            message=message,
            usage=None,
            session_id=discovered_session_id or request.session_id,
            raw_stdout=message,
            raw_stderr=stderr_text,
            return_code=return_code,
        )


claude_provider = ClaudeRuntimeProvider()
