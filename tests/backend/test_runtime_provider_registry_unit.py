from types import SimpleNamespace

import pytest

import services.runtime.provider_registry as registry


def _mock_settings(monkeypatch):
    monkeypatch.setattr(
        registry,
        "settings",
        SimpleNamespace(codex_bin="codex", claude_bin="claude"),
    )


def test_list_runtime_providers_codex_only(monkeypatch):
    _mock_settings(monkeypatch)
    monkeypatch.setattr(
        registry.shutil,
        "which",
        lambda binary: "/usr/local/bin/codex" if binary == "codex" else None,
    )

    providers = registry.list_runtime_providers()
    assert providers[0].id == "codex" and providers[0].available is True
    assert providers[1].id == "claude" and providers[1].available is False


def test_list_runtime_providers_claude_only(monkeypatch):
    _mock_settings(monkeypatch)
    monkeypatch.setattr(
        registry.shutil,
        "which",
        lambda binary: "/usr/local/bin/claude" if binary == "claude" else None,
    )

    providers = registry.list_runtime_providers()
    assert providers[0].id == "codex" and providers[0].available is False
    assert providers[1].id == "claude" and providers[1].available is True


def test_list_runtime_providers_both(monkeypatch):
    _mock_settings(monkeypatch)
    monkeypatch.setattr(
        registry.shutil,
        "which",
        lambda binary: f"/usr/local/bin/{binary}",
    )

    providers = registry.list_runtime_providers()
    assert providers[0].available is True
    assert providers[1].available is True


def test_list_runtime_providers_neither(monkeypatch):
    _mock_settings(monkeypatch)
    monkeypatch.setattr(registry.shutil, "which", lambda _binary: None)

    providers = registry.list_runtime_providers()
    assert providers[0].available is False
    assert providers[1].available is False
    assert registry.first_available_provider_id() is None


def test_validate_provider_choice_rejects_unknown(monkeypatch):
    _mock_settings(monkeypatch)
    monkeypatch.setattr(registry.shutil, "which", lambda _binary: None)

    with pytest.raises(ValueError, match="Unknown runtime provider"):
        registry.validate_provider_choice("invalid-provider")


def test_validate_provider_choice_rejects_unavailable(monkeypatch):
    _mock_settings(monkeypatch)
    monkeypatch.setattr(registry.shutil, "which", lambda _binary: None)

    with pytest.raises(ValueError, match="unavailable"):
        registry.validate_provider_choice("codex")
