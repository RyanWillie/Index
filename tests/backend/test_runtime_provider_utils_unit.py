import asyncio
import os
import sys

from services.runtime.providers.utils import extract_text_chunks, run_streaming_command


def test_extract_text_chunks_preserves_order_and_duplicates():
    payload = {
        "delta": {"text": "Hello "},
        "content": [{"text": "Hello "}, {"text": "world"}],
        "message": "!",
    }

    assert extract_text_chunks(payload) == ["Hello ", "Hello ", "world", "!"]


def test_run_streaming_command_parses_json_and_plain_lines():
    seen_chunks: list[str] = []

    async def on_chunk(chunk: str) -> None:
        seen_chunks.append(chunk)

    cmd = [
        sys.executable,
        "-c",
        (
            'import sys; '
            'sys.stdout.write(\'{"delta":{"text":"Hello "},"session_id":"123e4567-e89b-12d3-a456-426614174000"}\\n\'); '
            'sys.stdout.write(\'{"delta":{"text":"world"}}\\n\'); '
            'sys.stdout.write("!\\n"); '
            "sys.stdout.flush()"
        ),
    ]

    message, stderr_text, return_code, session_id = asyncio.run(
        run_streaming_command(cmd=cmd, cwd=os.getcwd(), on_chunk=on_chunk)
    )

    assert return_code == 0
    assert stderr_text == ""
    assert session_id == "123e4567-e89b-12d3-a456-426614174000"
    assert message == "Hello world!"
    assert seen_chunks == ["Hello ", "world", "!\n"]


def test_run_streaming_command_preserves_plain_text_spacing():
    cmd = [
        sys.executable,
        "-c",
        'import sys; sys.stdout.write("ctrl+t to hide tasks\\nTry \\"fix typecheck errors\\"\\n"); sys.stdout.flush()',
    ]

    message, stderr_text, return_code, session_id = asyncio.run(
        run_streaming_command(cmd=cmd, cwd=os.getcwd(), on_chunk=None)
    )

    assert return_code == 0
    assert stderr_text == ""
    assert session_id is None
    assert message == 'ctrl+t to hide tasks\nTry "fix typecheck errors"'
