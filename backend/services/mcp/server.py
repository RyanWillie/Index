"""FastMCP server bootstrap and registration."""
from __future__ import annotations
from typing import Any, Callable, Optional, get_type_hints

from services.mcp.prompts import register_prompts
from services.mcp.resources import register_resources
from services.mcp.tools import register_tools

try:
    from mcp.server.fastmcp import FastMCP
except Exception as exc:  # pragma: no cover - environment dependent import
    FastMCP = None  # type: ignore[assignment]
    MCP_IMPORT_ERROR: Optional[str] = str(exc)
else:
    MCP_IMPORT_ERROR = None


_MCP_SERVER: Any = None
_MCP_ASGI_APP: Any = None
_MCP_ASGI_ERROR: Optional[str] = None
_MCP_SESSION_RUN_CONTEXT: Any = None


def is_fastmcp_available() -> bool:
    """Return whether FastMCP import succeeded."""
    return FastMCP is not None


def _materialize_annotations(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Resolve postponed string annotations for FastMCP introspection.

    FastMCP currently calls ``issubclass()`` on raw function annotations while
    probing for ``Context`` parameters. With ``from __future__ import annotations``,
    annotations are strings and this raises ``TypeError``.
    """
    try:
        hints = get_type_hints(fn, globalns=getattr(fn, "__globals__", {}))
    except Exception:
        return fn

    if hints:
        fn.__annotations__ = hints
    return fn


def _register_tool_compat(mcp: Any, fn: Callable[..., Any], name: str, description: str) -> None:
    normalized_fn = _materialize_annotations(fn)

    if hasattr(mcp, "tool"):
        factory = getattr(mcp, "tool")
        attempts = [
            ((), {"name": name, "description": description}),
            ((), {"name": name}),
            ((name,), {"description": description}),
            ((name,), {}),
            ((), {}),
        ]
        last_exc: Optional[Exception] = None
        for args, kwargs in attempts:
            try:
                decorator = factory(*args, **kwargs)
                decorator(normalized_fn)
                return
            except TypeError as exc:
                last_exc = exc
        if last_exc:
            raise last_exc

    if hasattr(mcp, "add_tool"):
        add_tool = getattr(mcp, "add_tool")
        add_tool(normalized_fn, name=name, description=description)
        return

    raise RuntimeError("FastMCP instance does not expose a supported tool registration API")


def _register_resource_compat(mcp: Any, fn: Callable[..., Any], uri: str, description: str) -> None:
    normalized_fn = _materialize_annotations(fn)

    if hasattr(mcp, "resource"):
        factory = getattr(mcp, "resource")
        attempts = [
            ((uri,), {"description": description}),
            ((uri,), {}),
            ((), {"uri": uri, "description": description}),
            ((), {"uri": uri}),
        ]
        last_exc: Optional[Exception] = None
        for args, kwargs in attempts:
            try:
                decorator = factory(*args, **kwargs)
                decorator(normalized_fn)
                return
            except TypeError as exc:
                last_exc = exc
        if last_exc:
            raise last_exc

    if hasattr(mcp, "add_resource"):
        add_resource = getattr(mcp, "add_resource")
        add_resource(uri, normalized_fn, description=description)
        return

    raise RuntimeError("FastMCP instance does not expose a supported resource registration API")


def _register_prompt_compat(mcp: Any, fn: Callable[..., Any], name: str, description: str) -> None:
    normalized_fn = _materialize_annotations(fn)

    if hasattr(mcp, "prompt"):
        factory = getattr(mcp, "prompt")
        attempts = [
            ((), {"name": name, "description": description}),
            ((), {"name": name}),
            ((name,), {"description": description}),
            ((name,), {}),
            ((), {}),
        ]
        last_exc: Optional[Exception] = None
        for args, kwargs in attempts:
            try:
                decorator = factory(*args, **kwargs)
                decorator(normalized_fn)
                return
            except TypeError as exc:
                last_exc = exc
        if last_exc:
            raise last_exc

    if hasattr(mcp, "add_prompt"):
        add_prompt = getattr(mcp, "add_prompt")
        add_prompt(normalized_fn, name=name, description=description)
        return

    raise RuntimeError("FastMCP instance does not expose a supported prompt registration API")


def _build_server() -> Any:
    if FastMCP is None:
        raise RuntimeError(
            f"FastMCP is unavailable: {MCP_IMPORT_ERROR or 'mcp package missing'}"
        )

    server = FastMCP("Index Architecture MCP")

    register_tools(
        lambda fn, name, description: _register_tool_compat(server, fn, name, description)
    )
    register_resources(
        lambda fn, uri, description: _register_resource_compat(server, fn, uri, description)
    )
    register_prompts(
        lambda fn, name, description: _register_prompt_compat(server, fn, name, description)
    )

    return server


def get_mcp_server() -> Any:
    """Return singleton FastMCP server instance."""
    global _MCP_SERVER

    if _MCP_SERVER is None:
        _MCP_SERVER = _build_server()

    return _MCP_SERVER


def _looks_like_asgi(app: Any) -> bool:
    return callable(app)


def _resolve_asgi_app(server: Any) -> Any:
    candidates = [
        "streamable_http_app",
        "http_app",
        "asgi_app",
        "app",
    ]

    for attr in candidates:
        value = getattr(server, attr, None)
        if value is None:
            continue

        # Property-style ASGI app.
        if _looks_like_asgi(value) and attr == "app":
            return value

        if callable(value):
            attempts = [
                ((), {}),
                (("streamable-http",), {}),
                ((), {"transport": "streamable-http"}),
            ]
            for args, kwargs in attempts:
                try:
                    resolved = value(*args, **kwargs)
                except TypeError:
                    continue
                if _looks_like_asgi(resolved):
                    return resolved

    raise RuntimeError(
        "Unable to derive ASGI app from FastMCP server; expected streamable_http_app/http_app/asgi_app"
    )


def get_mcp_asgi_app() -> Any:
    """Return mounted ASGI app for FastMCP streamable HTTP transport.

    Returns ``None`` when the ``mcp`` package is not installed.
    """
    global _MCP_ASGI_APP
    global _MCP_ASGI_ERROR

    if not is_fastmcp_available():
        _MCP_ASGI_ERROR = MCP_IMPORT_ERROR or "mcp package is unavailable"
        return None

    if _MCP_ASGI_APP is None:
        try:
            _MCP_ASGI_APP = _resolve_asgi_app(get_mcp_server())
            _MCP_ASGI_ERROR = None
        except Exception as exc:
            _MCP_ASGI_ERROR = str(exc)
            return None

    return _MCP_ASGI_APP


async def start_mcp_session_manager() -> None:
    """Start FastMCP streamable HTTP session manager for mounted ASGI use."""
    global _MCP_SESSION_RUN_CONTEXT
    global _MCP_ASGI_ERROR

    if _MCP_SESSION_RUN_CONTEXT is not None:
        return

    app = get_mcp_asgi_app()
    if app is None:
        return

    try:
        session_manager = get_mcp_server().session_manager
        _MCP_SESSION_RUN_CONTEXT = session_manager.run()
        await _MCP_SESSION_RUN_CONTEXT.__aenter__()
        _MCP_ASGI_ERROR = None
    except Exception as exc:
        _MCP_SESSION_RUN_CONTEXT = None
        _MCP_ASGI_ERROR = str(exc)
        raise


async def stop_mcp_session_manager() -> None:
    """Stop FastMCP streamable HTTP session manager."""
    global _MCP_SESSION_RUN_CONTEXT

    context = _MCP_SESSION_RUN_CONTEXT
    _MCP_SESSION_RUN_CONTEXT = None
    if context is None:
        return

    await context.__aexit__(None, None, None)


def get_mcp_status() -> dict:
    """Return current MCP server status for diagnostics/UI."""
    app = get_mcp_asgi_app()
    return {
        "fastmcp_available": is_fastmcp_available(),
        "server_initialized": _MCP_SERVER is not None,
        "asgi_app_ready": app is not None,
        "session_manager_running": _MCP_SESSION_RUN_CONTEXT is not None,
        "import_error": MCP_IMPORT_ERROR,
        "asgi_error": _MCP_ASGI_ERROR,
    }
