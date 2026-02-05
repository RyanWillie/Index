"""Main FastAPI application."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database.connection import db
from api.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup: Initialize database
    db.initialize_schema()
    print(f"✓ Database initialized at {settings.db_path_resolved}")

    yield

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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
        log_level="info",
    )
