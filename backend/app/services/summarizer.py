from functools import lru_cache
import json
from pathlib import Path
from app.schemas import CaseFacts, Judgment
from app.services.llm import invoke_json

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "summarize.txt"


@lru_cache(maxsize=1)
def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _slice_judgment_text(text: str, max_chars: int = 3200) -> str:
    clean = (text or "").strip()
    if len(clean) <= max_chars:
        return clean
    half = (max_chars - 7) // 2
    return f"{clean[:half]} [...] {clean[-half:]}"


def summarize_judgments(top_pages: list[dict], facts: CaseFacts | None = None) -> tuple[list[Judgment], str]:
    """Summarize up to 3 fetched judgments with client-side G-Eval outcome classification."""
    if not top_pages:
        return [], "none"

    allowed_by_url = {p["url"]: p for p in top_pages}
    client_case = (
        {
            "case_type": facts.case_type,
            "parties": facts.parties,
            "legal_issues": facts.legal_issues,
            "key_facts": facts.key_facts[:5],
        }
        if facts
        else {"case_type": "Unknown", "parties": [], "legal_issues": [], "key_facts": []}
    )
    payload = {
        "client_case": client_case,
        "judgments": [
            {
                "url": p["url"],
                "title": p.get("title", ""),
                "text": _slice_judgment_text(p.get("text") or ""),
            }
            for p in top_pages[:3]
        ],
    }

    system_prompt = _load_prompt()
    raw, model_used = invoke_json(system_prompt, json.dumps(payload, ensure_ascii=False))

    items = raw.get("judgments") if isinstance(raw, dict) else []
    if not isinstance(items, list):
        items = []

    verified: list[Judgment] = []
    used_urls: set[str] = set()
    dropped_urls: set[str] = set()

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        url = (item.get("url") or "").strip()
        # Enforce Rule 1: never allow LLM-invented URLs
        if url not in allowed_by_url:
            if idx < len(top_pages) and top_pages[idx]["url"] not in used_urls and top_pages[idx]["url"] not in dropped_urls:
                url = top_pages[idx]["url"]
            else:
                continue
        if url in used_urls or url in dropped_urls:
            continue

        # Drop off-topic judgments/bulletins explicitly flagged by G-Eval Step 1
        if item.get("relevant") is False:
            dropped_urls.add(url)
            continue

        used_urls.add(url)

        res_val = str(item.get("result") or "unclear").strip().lower()
        if res_val not in ("in_favour", "against", "unclear"):
            res_val = "unclear"

        verified.append(
            Judgment(
                title=str(item.get("title") or allowed_by_url[url].get("title") or "Judgment").strip()[:140],
                court=str(item.get("court") or "Pakistani Court").strip()[:80],
                year=str(item.get("year") or "").strip()[:10],
                result=res_val,  # type: ignore[arg-type]
                summary=str(item.get("summary") or item.get("facts") or "Summary unavailable.").strip()[:400],
                url=url,
            )
        )

    # Ensure any remaining relevant top pages missing from LLM response are still represented with real URLs
    for p in top_pages[:3]:
        if len(verified) >= 3:
            break
        if p["url"] not in used_urls and p["url"] not in dropped_urls:
            verified.append(
                Judgment(
                    title=(p.get("title") or "Legal Reference")[:140],
                    court="Trusted Legal Source",
                    year="",
                    result="unclear",
                    summary=(p.get("snippet") or p.get("text") or "See source link.")[:260],
                    url=p["url"],
                )
            )

    return verified[:3], model_used
