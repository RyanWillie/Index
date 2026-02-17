"""Main FastAPI application."""
from contextlib import asynccontextmanager
from typing import Any, Awaitable, Callable, Dict

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database.connection import db
from api.routes import router
from services.mcp.server import (
    get_mcp_asgi_app,
    get_mcp_status,
    start_mcp_session_manager,
    stop_mcp_session_manager,
)


ASGIApp = Callable[[Dict[str, Any], Callable[[], Awaitable[Dict[str, Any]]], Callable[[Dict[str, Any]], Awaitable[None]]], Awaitable[None]]


def _normalize_mcp_trailing_slash(app: ASGIApp) -> ASGIApp:
    """Rewrite `/mcp/` requests to `/mcp` for strict MCP clients.

    Some streamable HTTP clients do not follow POST redirects and fail when the
    redirect response has no `content-type` header. FastMCP registers `/mcp`
    and Starlette would otherwise emit a 307 for `/mcp/`.
    """

    async def _wrapped(scope, receive, send):
        if scope.get("type") == "http" and scope.get("path") == "/mcp/":
            scope = dict(scope)
            scope["path"] = "/mcp"
            scope["raw_path"] = b"/mcp"
        await app(scope, receive, send)

    return _wrapped


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup: Initialize database
    db.initialize_schema()
    print(f"✓ Database initialized at {settings.db_path_resolved}")

    try:
        await start_mcp_session_manager()
    except Exception as exc:
        print(f"⚠ MCP session manager startup failed: {exc}")

    yield

    try:
        await stop_mcp_session_manager()
    except Exception as exc:
        print(f"⚠ MCP session manager shutdown failed: {exc}")

    # Shutdown: Close database
    db.close()
    print("✓ Database connection closed")


# Create FastAPI app
app = FastAPI(
    title="Architecture Design Tool API",
    description="Backend API for visualizing and designing codebase architecture",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS for Electron app
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for local development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router)

# Mount FastMCP Streamable HTTP app at /mcp when available.
_mcp_app = get_mcp_asgi_app()
if _mcp_app is not None:
    # FastMCP streamable_http_app includes its own `/mcp` route.
    # Mount at root so `/mcp` is reachable without double-prefixing.
    app.mount("/", _normalize_mcp_trailing_slash(_mcp_app))
else:
    @app.post("/mcp")
    async def mcp_unavailable_fallback():
        status = get_mcp_status()
        raise HTTPException(
            status_code=503,
            detail=(
                "FastMCP is unavailable. Install the `mcp` package with FastMCP support."
                + (f" Import error: {status['import_error']}" if status["import_error"] else "")
                + (f" Mount error: {status['asgi_error']}" if status["asgi_error"] else "")
            ),
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
        log_level="info",
    )
