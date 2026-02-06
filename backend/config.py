"""Application configuration management."""
import os
from pathlib import Path
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Always load backend/.env regardless of process working directory.
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")


class Settings(BaseSettings):
    """Application settings."""

    # API Keys
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")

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

    # Claude API (for chat agent)
    claude_model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 4096

    # Index Agent (LangGraph orchestrator) - configurable provider
    index_agent_provider: str = os.getenv("INDEX_AGENT_PROVIDER", "anthropic")  # "anthropic" or "openai"
    index_agent_model: str = os.getenv("INDEX_AGENT_MODEL", "claude-sonnet-4-20250514")
    analysis_max_tokens: int = int(os.getenv("ANALYSIS_MAX_TOKENS", "8192"))

    # Explore Agent (Anthropic SDK direct)
    explore_model: str = os.getenv("EXPLORE_MODEL", "claude-sonnet-4-20250514")
    explore_max_tokens: int = int(os.getenv("EXPLORE_MAX_TOKENS", "2048"))

    # Langfuse (optional - leave empty to disable)
    langfuse_public_key: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    langfuse_secret_key: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    langfuse_base_url: str = os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    @property
    def langfuse_enabled(self) -> bool:
        """Check if Langfuse is configured."""
        return bool(self.langfuse_public_key and self.langfuse_secret_key)

    @property
    def db_path_resolved(self) -> Path:
        """Get resolved database path."""
        return Path(self.database_path).expanduser()

    model_config = {
        "env_file": ".env",
        "case_sensitive": False,
        "extra": "ignore",  # Ignore extra env variables
    }


settings = Settings()
