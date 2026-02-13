"""Runtime provider registry for concrete CLI adapters."""
from services.runtime.providers.base import RuntimeProvider
from services.runtime.providers.codex_provider import codex_provider
from services.runtime.providers.claude_provider import claude_provider


PROVIDERS: dict[str, RuntimeProvider] = {
    codex_provider.id: codex_provider,
    claude_provider.id: claude_provider,
}
