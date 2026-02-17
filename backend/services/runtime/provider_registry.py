"""Runtime provider discovery and selection."""
from __future__ import annotations

from dataclasses import dataclass
import shutil
from typing import List, Optional

from config import settings


@dataclass
class RuntimeProviderInfo:
    """Describes a terminal runtime provider and local availability."""

    id: str
    label: str
    binary: str
    available: bool
    binary_path: Optional[str] = None
    reason: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "available": self.available,
            "binary_path": self.binary_path,
            "reason": self.reason,
        }


def _detect_provider(provider_id: str, label: str, binary: str) -> RuntimeProviderInfo:
    resolved = shutil.which(binary)
    if resolved:
        return RuntimeProviderInfo(
            id=provider_id,
            label=label,
            binary=binary,
            available=True,
            binary_path=resolved,
        )
    return RuntimeProviderInfo(
        id=provider_id,
        label=label,
        binary=binary,
        available=False,
        reason=f"{binary} is not installed or not on PATH",
    )


def list_runtime_providers() -> List[RuntimeProviderInfo]:
    """Return known providers in deterministic order."""
    return [
        _detect_provider("codex", "Codex CLI", settings.codex_bin),
        _detect_provider("claude", "Claude Code CLI", settings.claude_bin),
    ]


def get_provider(provider_id: str) -> Optional[RuntimeProviderInfo]:
    """Get provider by ID."""
    for provider in list_runtime_providers():
        if provider.id == provider_id:
            return provider
    return None


def first_available_provider_id() -> Optional[str]:
    """Return first available provider, if any."""
    for provider in list_runtime_providers():
        if provider.available:
            return provider.id
    return None


def validate_provider_choice(provider_id: str) -> RuntimeProviderInfo:
    """Validate a provider choice and raise ValueError for invalid choices."""
    provider = get_provider(provider_id)
    if not provider:
        raise ValueError(f"Unknown runtime provider: {provider_id}")
    if not provider.available:
        reason = provider.reason or "provider unavailable"
        raise ValueError(f"Runtime provider '{provider_id}' is unavailable: {reason}")
    return provider
