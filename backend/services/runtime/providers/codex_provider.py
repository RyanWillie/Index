"""Codex CLI runtime provider."""
from __future__ import annotations

from typing import List

from config import settings
from services.runtime.providers.base import (
    RuntimeExecutionRequest,
    RuntimeExecutionResult,
    RuntimeProvider,
)
from services.runtime.providers.utils import run_streaming_command


class CodexRuntimeProvider(RuntimeProvider):
    """Executes prompts through the `codex` CLI."""

    id = "codex"
    label = "Codex CLI"

    def _base_args(self, request: RuntimeExecutionRequest) -> List[str]:
        args: List[str] = [settings.codex_bin, "-C", request.project_path]
        # Enforce read-only by default via config override.
        if request.read_only:
            args.extend(["-c", 'sandbox_mode="read-only"'])
        if request.mcp_url:
            args.extend([
                "-c",
                f'mcp_servers.architecture.url="{request.mcp_url}"',
                "-c",
                "mcp_servers.architecture.enabled=true",
            ])
        return args

    def _build_command(self, request: RuntimeExecutionRequest) -> List[str]:
        args = self._base_args(request)

        if request.session_id:
            # Resume when possible to preserve provider-native long context.
            args.extend(["exec", "resume", "--json", request.session_id, request.prompt])
            return args

        args.extend(["exec", "--json", request.prompt])
        return args

    async def execute(self, request: RuntimeExecutionRequest) -> RuntimeExecutionResult:
        cmd = self._build_command(request)
        message, stderr_text, return_code, discovered_session_id = await run_streaming_command(
            cmd=cmd,
            cwd=request.project_path,
            on_chunk=request.on_chunk,
        )

        # If resume fails for any reason, retry with a fresh exec call.
        if return_code != 0 and request.session_id:
            retry = RuntimeExecutionRequest(
                project_id=request.project_id,
                project_path=request.project_path,
                prompt=request.prompt,
                read_only=request.read_only,
                mcp_url=request.mcp_url,
                session_id=None,
                on_chunk=request.on_chunk,
            )
            cmd = self._build_command(retry)
            message, stderr_text, return_code, discovered_session_id = await run_streaming_command(
                cmd=cmd,
                cwd=request.project_path,
                on_chunk=request.on_chunk,
            )

        if return_code != 0:
            raise RuntimeError(
                "Codex runtime failed"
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


codex_provider = CodexRuntimeProvider()
