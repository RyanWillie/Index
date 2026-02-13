"""Shared subprocess and stream parsing helpers for runtime providers."""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple


ChunkHandler = Callable[[str], Awaitable[None]]

_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def maybe_extract_session_id(obj: Any) -> Optional[str]:
    """Extract a probable session UUID from provider JSON output."""
    if isinstance(obj, dict):
        for key in ("session_id", "sessionId", "conversation_id", "conversationId", "id"):
            value = obj.get(key)
            if isinstance(value, str) and _UUID_RE.search(value):
                return value
        for value in obj.values():
            extracted = maybe_extract_session_id(value)
            if extracted:
                return extracted
    elif isinstance(obj, list):
        for value in obj:
            extracted = maybe_extract_session_id(value)
            if extracted:
                return extracted
    return None


def extract_text_chunks(obj: Any) -> List[str]:
    """Extract likely text chunks from JSON event objects."""
    chunks: List[str] = []

    if isinstance(obj, str):
        if obj:
            chunks.append(obj)
        return chunks

    if isinstance(obj, list):
        for value in obj:
            chunks.extend(extract_text_chunks(value))
        return chunks

    if not isinstance(obj, dict):
        return chunks

    delta = obj.get("delta")
    if isinstance(delta, str):
        chunks.append(delta)
    elif isinstance(delta, dict):
        delta_text = delta.get("text")
        if isinstance(delta_text, str):
            chunks.append(delta_text)
        for nested_key in ("content", "message"):
            nested_value = delta.get(nested_key)
            if isinstance(nested_value, (dict, list, str)):
                chunks.extend(extract_text_chunks(nested_value))

    for key in ("text", "output_text", "completion"):
        value = obj.get(key)
        if isinstance(value, str):
            chunks.append(value)

    content = obj.get("content")
    if isinstance(content, str):
        chunks.append(content)
    elif isinstance(content, (dict, list)):
        chunks.extend(extract_text_chunks(content))

    message = obj.get("message")
    if isinstance(message, str):
        chunks.append(message)
    elif isinstance(message, (dict, list)):
        chunks.extend(extract_text_chunks(message))

    # Preserve order and duplicates because repeated chunks can be meaningful.
    return [chunk for chunk in chunks if isinstance(chunk, str) and chunk]


async def run_streaming_command(
    cmd: List[str],
    cwd: str,
    on_chunk: Optional[ChunkHandler],
) -> Tuple[str, str, int, Optional[str]]:
    """Run command, parse streamed json/text lines, and return aggregated output."""
    process = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    stdout_lines: List[str] = []
    stderr_lines: List[str] = []
    chunks: List[str] = []
    discovered_session_id: Optional[str] = None

    async def read_stdout() -> None:
        nonlocal discovered_session_id
        assert process.stdout is not None
        while True:
            line = await process.stdout.readline()
            if not line:
                break
            raw = line.decode("utf-8", errors="replace")
            text = raw.rstrip("\r\n")
            stdout_lines.append(text)

            parsed: Optional[Any] = None
            stripped = text.strip()
            if stripped.startswith("{") or stripped.startswith("["):
                try:
                    parsed_obj = json.loads(stripped)
                    parsed = parsed_obj if isinstance(parsed_obj, (dict, list)) else None
                except Exception:
                    parsed = None

            if parsed is not None:
                if not discovered_session_id:
                    discovered_session_id = maybe_extract_session_id(parsed)
                extracted = extract_text_chunks(parsed)
                for chunk in extracted:
                    chunks.append(chunk)
                    if on_chunk:
                        await on_chunk(chunk)
            else:
                if raw:
                    chunks.append(raw)
                    if on_chunk:
                        await on_chunk(raw)

    async def read_stderr() -> None:
        assert process.stderr is not None
        while True:
            line = await process.stderr.readline()
            if not line:
                break
            text = line.decode("utf-8", errors="replace").rstrip("\r\n")
            stderr_lines.append(text)

    await asyncio.gather(read_stdout(), read_stderr())
    return_code = await process.wait()

    message = "".join(chunks)
    if not message:
        message = "\n".join(stdout_lines)

    return message.rstrip(), "\n".join(stderr_lines), return_code, discovered_session_id
