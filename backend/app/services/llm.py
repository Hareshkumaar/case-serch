from functools import lru_cache
import json
import re
import time
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from langchain_xai import ChatXAI
from app.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GEMINI_THINKING_BUDGET,
    GROQ_API_KEY,
    GROQ_MODEL,
    XAI_API_KEY,
    XAI_MODEL,
)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def _resolve_groq_config() -> tuple[str, str] | None:
    """Return (api_key, model) when a Groq key is configured directly or via XAI_API_KEY."""
    if GROQ_API_KEY:
        return GROQ_API_KEY, GROQ_MODEL
    if XAI_API_KEY.startswith("gsk_"):
        # Avoid sending an xAI model name (e.g. grok-3-mini) to Groq's endpoint.
        model = GROQ_MODEL if not XAI_MODEL or XAI_MODEL.startswith("grok-") else XAI_MODEL
        return XAI_API_KEY, model
    return None


@lru_cache(maxsize=4)
def _cached_groq_client(model: str, api_key: str, max_retries: int):
    return ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=GROQ_BASE_URL,
        timeout=30,
        max_retries=max_retries,
        temperature=0.0,
    )


@lru_cache(maxsize=4)
def _cached_xai_client(model: str, api_key: str, max_retries: int):
    return ChatXAI(
        model=model,
        api_key=api_key,
        timeout=30,
        max_retries=max_retries,
        temperature=0.0,
    )


@lru_cache(maxsize=4)
def _cached_gemini_client(model: str, api_key: str, thinking_budget: int):
    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=api_key,
        timeout=30,
        max_retries=1,
        temperature=0.0,
        thinking_budget=thinking_budget,
    )


def _build_primary(max_retries: int = 1):
    """Build (or reuse cached) primary LLM client (Groq if gsk_/GROQ_API_KEY, else xAI Grok)."""
    groq_cfg = _resolve_groq_config()
    if groq_cfg:
        api_key, model = groq_cfg
        return "groq", _cached_groq_client(model, api_key, max_retries)
    if XAI_API_KEY:
        return "grok", _cached_xai_client(XAI_MODEL, XAI_API_KEY, max_retries)
    return None


def _build_gemini():
    if not GEMINI_API_KEY:
        return None
    return _cached_gemini_client(GEMINI_MODEL, GEMINI_API_KEY, GEMINI_THINKING_BUDGET)


def get_llm_with_fallbacks():
    """Export primary LLM (Groq/Grok) with Gemini automatic fallback."""
    primary = _build_primary(max_retries=0 if GEMINI_API_KEY else 1)
    gemini = _build_gemini()
    if primary and gemini:
        return primary[1].with_fallbacks([gemini])
    return (primary[1] if primary else None) or gemini


llm = get_llm_with_fallbacks()


def _extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(content)


def _parse_json_blob(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", cleaned)
        if m:
            return json.loads(m.group(0))
        raise


def _run_with_model_tracking(messages: list) -> tuple[str, str]:
    """Try primary LLM (Groq/Grok) first; automatically fall back to Gemini; retry once after 3s."""
    candidates: list[tuple[str, object]] = []
    gemini = _build_gemini()
    primary = _build_primary(max_retries=0 if gemini else 1)
    if primary:
        candidates.append(primary)
    if gemini:
        candidates.append(("gemini", gemini))

    if not candidates:
        raise RuntimeError("No AI keys configured. Set GROQ_API_KEY, XAI_API_KEY, or GEMINI_API_KEY in .env.")

    for attempt in range(2):
        for model_name, client in candidates:
            try:
                resp = client.invoke(messages)  # type: ignore[attr-defined]
                return _extract_text(resp.content), model_name
            except Exception:
                continue
        if attempt == 0:
            time.sleep(3)

    raise RuntimeError("AI models are currently busy. Please wait a moment and try again.")


def invoke_text(system_prompt: str, user_text: str) -> tuple[str, str]:
    msgs = [SystemMessage(content=system_prompt), HumanMessage(content=user_text)]
    return _run_with_model_tracking(msgs)


def invoke_json(system_prompt: str, user_text: str) -> tuple[dict, str]:
    """Run prompt expecting strict JSON, retrying once if JSON parsing fails."""
    last_err = ""
    for attempt in range(2):
        prompt = user_text if attempt == 0 else f"{user_text}\n\nReturn ONLY valid JSON. Previous error: {last_err}"
        text, model_used = invoke_text(system_prompt, prompt)
        try:
            return _parse_json_blob(text), model_used
        except Exception as exc:
            last_err = str(exc)
    raise ValueError(f"AI did not return valid JSON: {last_err}")
