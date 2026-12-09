"""Unit tests for settings.py's persisted-choice store and resolution precedence -- no
network calls, always runs. `AGENT_ADMIN_STORE_PATH` is monkeypatched to a tmp_path file in
every test so nothing here ever touches a real machine path.
"""

from __future__ import annotations

import pytest

from agent import settings
from agent.llm import DEFAULT_OLLAMA_MODEL


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_ADMIN_STORE_PATH", str(tmp_path / "llm_choice.json"))
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("AGENT_LLM_MODEL", raising=False)
    monkeypatch.delenv("LOCAL_LLM_MODEL", raising=False)


def test_read_stored_choice_missing_file_returns_none():
    assert settings.read_stored_choice() is None


def test_read_stored_choice_malformed_json_returns_none(tmp_path, monkeypatch):
    path = tmp_path / "llm_choice.json"
    path.write_text("not json")
    monkeypatch.setenv("AGENT_ADMIN_STORE_PATH", str(path))
    assert settings.read_stored_choice() is None


def test_read_stored_choice_off_allowlist_returns_none(tmp_path, monkeypatch):
    path = tmp_path / "llm_choice.json"
    path.write_text('{"provider": "ollama", "model": "llama3.1:8b", "updated_at": "2026-01-01T00:00:00+00:00"}')
    monkeypatch.setenv("AGENT_ADMIN_STORE_PATH", str(path))
    assert settings.read_stored_choice() is None


def test_write_then_read_round_trips():
    choice = settings.LlmChoice(provider="ollama", model="qwen4-35b-a3b-ctx32k", updated_at=settings.now_iso())
    settings.write_stored_choice(choice)
    read_back = settings.read_stored_choice()
    assert read_back is not None
    assert read_back.provider == "ollama"
    assert read_back.model == "qwen4-35b-a3b-ctx32k"


def test_resolve_prefers_stored_choice_over_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    choice = settings.LlmChoice(provider="ollama", model="qwen4-35b-a3b-ctx32k", updated_at=settings.now_iso())
    settings.write_stored_choice(choice)

    resolved = settings.resolve_active_choice()
    assert resolved.id == "ollama-qwen4-35b-a3b-ctx32k"


def test_resolve_falls_back_to_env_when_store_absent(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "qwen4-35b-a3b-ctx32k")

    resolved = settings.resolve_active_choice()
    assert resolved.id == "ollama-qwen4-35b-a3b-ctx32k"


def test_resolve_accepts_gpt_oss_from_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "gpt-oss:20b-ctx32k")

    resolved = settings.resolve_active_choice()
    assert resolved.id == "ollama-gpt-oss-20b-ctx32k"


def test_allow_list_is_sonnet_qwen_and_gpt_oss_only():
    assert [c.id for c in settings.ALLOWED_CHOICES] == ["anthropic-sonnet", "ollama-qwen4-35b-a3b-ctx32k", "ollama-gpt-oss-20b-ctx32k"]
    assert settings.choice_by_id("ollama-qwen14b-ctx32k") is None  # the removed trial entry is no longer selectable
    assert settings.choice_by_id("ollama-qwen14b-ctx8k") is None  # replaced by Qwen 3.8 27B (2026-11-10)
    assert settings.choice_by_id("ollama-qwen3.8-27b-ctx32k") is None  # replaced by Qwen 4 35B-A3B (2026-12-09)


def test_resolve_falls_back_to_code_default_when_nothing_set():
    resolved = settings.resolve_active_choice()
    assert resolved is settings.DEFAULT_CHOICE
    assert resolved.id == "anthropic-sonnet"


def test_resolve_ignores_off_allowlist_env_and_falls_back_to_default(monkeypatch):
    # A model that is not on the admin allow-list (SPEC.md §14.2) must fall through to the
    # code default, not error.
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "llama3.1:8b")

    resolved = settings.resolve_active_choice()
    assert resolved is settings.DEFAULT_CHOICE


def test_ollama_default_model_is_allow_listed(monkeypatch):
    # llm.py's DEFAULT_OLLAMA_MODEL must be one of the allow-listed choices, so an `ollama`
    # provider with no LOCAL_LLM_MODEL resolves to it instead of silently falling back to Sonnet.
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("LOCAL_LLM_MODEL", raising=False)
    monkeypatch.setenv("AGENT_ADMIN_STORE_PATH", "/nonexistent/llm_choice.json")

    resolved = settings.resolve_active_choice()
    assert resolved.provider == "ollama"
    assert resolved.model == DEFAULT_OLLAMA_MODEL


def test_choice_by_id_known_and_unknown():
    assert settings.choice_by_id("anthropic-sonnet") is not None
    assert settings.choice_by_id("not-a-real-id") is None
