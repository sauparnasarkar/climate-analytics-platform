"""Unit tests for get_llm()'s construction logic -- no network calls, always runs (unlike
test_llm_smoke.py's one real-network, ANTHROPIC_API_KEY-gated test). ChatOpenAI/ChatAnthropic's
constructors don't validate connectivity, so these just check the resulting object's own
attributes.
"""

import pytest

from agent.llm import DEFAULT_OLLAMA_MODEL, OLLAMA_REQUEST_TIMEOUT_SECONDS, get_llm


def test_ollama_provider_sets_request_timeout(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    llm = get_llm()
    assert llm.request_timeout == OLLAMA_REQUEST_TIMEOUT_SECONDS


def test_ollama_provider_disables_retries(monkeypatch):
    # max_retries=1 (or the ChatOpenAI/openai-SDK default of 2) silently doubles/triples the
    # timeout paragraph's own documented bound on a genuine stall, since a retry just queues
    # behind the still-stuck original request in Ollama's single inference slot rather than
    # actually helping -- reproduced live 2026-08-20 (see llm.py's own docstring): a real query
    # took elapsed=300.546s (2x OLLAMA_REQUEST_TIMEOUT_SECONDS) instead of the intended ~150s.
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    llm = get_llm()
    assert llm.max_retries == 0


def test_ollama_provider_defaults_to_llama3(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("LOCAL_LLM_MODEL", raising=False)
    llm = get_llm()
    assert llm.model_name == DEFAULT_OLLAMA_MODEL


def test_ollama_provider_respects_local_llm_model_override(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "qwen4-35b-a3b-ctx32k")
    llm = get_llm()
    assert llm.model_name == "qwen4-35b-a3b-ctx32k"


def test_reasoning_effort_is_opt_in(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_REASONING_EFFORT", "low")
    assert get_llm("muse-glimmer-1.5-ctx32k").reasoning_effort == "low"
    # Unset or empty sends nothing, so a model keeps its own default (and the deployed service,
    # which sets nothing, sends the same request as before for every model).
    for model in ("muse-glimmer-1.5-ctx32k", "qwen4-35b-a3b-ctx32k", "gpt-oss:20b-ctx32k"):
        monkeypatch.delenv("LOCAL_LLM_REASONING_EFFORT", raising=False)
        assert get_llm(model).reasoning_effort is None
        monkeypatch.setenv("LOCAL_LLM_REASONING_EFFORT", "")
        assert get_llm(model).reasoning_effort is None


def test_reasoning_effort_is_normalised(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_REASONING_EFFORT", " Medium ")
    assert get_llm("muse-glimmer-1.5-ctx32k").reasoning_effort == "medium"


@pytest.mark.parametrize(
    "model, effort",
    [
        ("muse-glimmer-1.5-ctx32k", "xhigh"),
        ("qwen4-35b-a3b-ctx32k", "none"),
        ("qwen4:35b-a3b", "high"),
        ("gpt-oss:20b-ctx32k", "medium"),
    ],
)
def test_reasoning_effort_reaches_each_supported_family(monkeypatch, model, effort):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_REASONING_EFFORT", effort)
    assert get_llm(model).reasoning_effort == effort


@pytest.mark.parametrize(
    "model, effort",
    [
        ("muse-glimmer-1.5-ctx32k", "mediun"),  # typo: Ollama would run it at the default, unlabelled
        ("muse-glimmer-1.5-ctx32k", "none"),
        ("gpt-oss:20b-ctx32k", "xhigh"),  # measured: runs as "high"
        ("gpt-oss:20b-ctx32k", "none"),  # measured: runs as "low"
    ],
)
def test_reasoning_effort_rejects_a_level_the_model_does_not_have(monkeypatch, model, effort):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_REASONING_EFFORT", effort)
    with pytest.raises(ValueError, match="Unknown LOCAL_LLM_REASONING_EFFORT"):
        get_llm(model)


def test_reasoning_effort_ignored_for_models_outside_the_table(monkeypatch):
    # Untested families (Qwen 3.x, ...) are not sent the setting, and a value that would be invalid
    # for a listed model does not raise for them.
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LOCAL_LLM_REASONING_EFFORT", "mediun")
    for model in ("qwen3.8-27b-ctx32k", "qwen3.6-35b-a3b-ctx32k", "llama3.1:8b"):
        assert get_llm(model).reasoning_effort is None
    monkeypatch.setenv("LOCAL_LLM_MODEL", "qwen3.8-27b-ctx32k")
    assert get_llm().reasoning_effort is None


def test_unknown_provider_raises(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "not-a-real-provider")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        get_llm()


def test_explicit_provider_kwarg_works_with_no_env_at_all(monkeypatch):
    # The admin-panel settings path (SPEC.md §14) calls get_llm() this way -- proves the
    # explicit kwarg is sufficient on its own, independent of LLM_PROVIDER being set.
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    llm = get_llm("qwen4-35b-a3b-ctx32k", provider="ollama")
    assert llm.model_name == "qwen4-35b-a3b-ctx32k"
    assert llm.request_timeout == OLLAMA_REQUEST_TIMEOUT_SECONDS


def test_production_sampling_is_temperature_zero_and_nothing_else(monkeypatch):
    """The Tier 2 battery also runs models at other sampling settings. It does that on its own copies of the model
    (`evals/run_tier2.py`), so what the deployed agent sends must stay exactly this."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("LOCAL_LLM_REASONING_EFFORT", raising=False)
    monkeypatch.delenv("LOCAL_LLM_MODEL", raising=False)
    sampling = {"temperature", "top_p", "top_k", "min_p", "presence_penalty", "frequency_penalty", "repeat_penalty", "seed", "extra_body", "reasoning_effort"}
    production = get_llm()
    sent = lambda m: {k: v for k, v in m._get_request_payload("hi").items() if k in sampling}  # noqa: E731
    assert sent(production) == {"temperature": 0.0}
    # the battery's model-sampling copy sends none, and making it leaves the production model alone
    assert sent(production.model_copy(update={"temperature": None})) == {}
    assert sent(production) == {"temperature": 0.0} and sent(get_llm()) == {"temperature": 0.0}
