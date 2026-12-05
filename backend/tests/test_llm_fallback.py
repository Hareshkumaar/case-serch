from types import SimpleNamespace
from app.services import llm


def test_gsk_key_uses_groq_and_avoids_grok_model(monkeypatch):
    monkeypatch.setattr(llm, "GROQ_API_KEY", "")
    monkeypatch.setattr(llm, "XAI_API_KEY", "gsk_test_key")
    monkeypatch.setattr(llm, "XAI_MODEL", "grok-3-mini")
    monkeypatch.setattr(llm, "GROQ_MODEL", "openai/gpt-oss-120b")

    built = llm._build_primary(max_retries=0)
    assert built is not None
    provider, client = built
    assert provider == "groq"
    assert client.model_name == "openai/gpt-oss-120b"
    assert client.openai_api_base == llm.GROQ_BASE_URL


def test_gemini_disables_thinking_by_default(monkeypatch):
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "AIza_test_key")
    monkeypatch.setattr(llm, "GEMINI_MODEL", "gemini-3.1-flash-lite-preview")
    monkeypatch.setattr(llm, "GEMINI_THINKING_BUDGET", 0)

    client = llm._build_gemini()
    assert client is not None
    assert client.thinking_budget == 0


def test_primary_rate_limit_falls_back_to_gemini(monkeypatch):
    class FailingPrimary:
        def invoke(self, _messages):
            raise RuntimeError("429 Too Many Requests")

    class WorkingGemini:
        def invoke(self, _messages):
            return SimpleNamespace(content='{"ok": true}')

    monkeypatch.setattr(llm, "_build_primary", lambda max_retries=0: ("groq", FailingPrimary()))
    monkeypatch.setattr(llm, "_build_gemini", lambda: WorkingGemini())

    data, model_used = llm.invoke_json("system", "user")
    assert data == {"ok": True}
    assert model_used == "gemini"
