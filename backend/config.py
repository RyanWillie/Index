"""Application configuration management."""
import os
from pathlib import Path
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Always load backend/.env regardless of process working directory.
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")


class Settings(BaseSettings):
    """Application settings."""

    # Database
    database_path: str = os.getenv("DATABASE_PATH", "~/.arch/global.db")

    # Server
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))

    # CORS - don't parse from env, just use defaults
    @property
    def cors_origins(self) -> list[str]:
        """Get CORS origins."""
        return [
            "http://localhost:*",
            "https://localhost:*",
            "http://127.0.0.1:*",
        ]

    # Terminal runtime orchestration
    runtime_default_provider: str = os.getenv("RUNTIME_DEFAULT_PROVIDER", "")
    runtime_read_only: bool = os.getenv("RUNTIME_READ_ONLY", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    runtime_session_idle_minutes: int = int(
        os.getenv("RUNTIME_SESSION_IDLE_MINUTES", "30")
    )
    codex_bin: str = os.getenv("CODEX_BIN", "codex")
    claude_bin: str = os.getenv("CLAUDE_BIN", "claude")
    runtime_persona_path: str = os.getenv(
        "RUNTIME_PERSONA_PATH", "backend/prompts/architecture_persona.md"
    )

    @property
    def db_path_resolved(self) -> Path:
        """Get resolved database path."""
        return Path(self.database_path).expanduser()

    @property
    def runtime_persona_resolved(self) -> Path:
        """Resolve persona path from repo root when relative."""
        path = Path(self.runtime_persona_path)
        if path.is_absolute():
            return path
        repo_root = Path(__file__).resolve().parent.parent
        return (repo_root / path).resolve()

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",  # Ignore extra env variables
    }


settings = Settings()
