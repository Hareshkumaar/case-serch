from functools import lru_cache
from pathlib import Path
from app.schemas import CaseFacts, CaseInput
from app.services.llm import invoke_json

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "facts.txt"


@lru_cache(maxsize=1)
def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _build_structured_queries(case_input: CaseInput, facts: CaseFacts) -> list[str]:
    """Ensure 2-3 judgment-focused search queries derived from the 5 structured parts."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for q in facts.search_queries:
        q_norm = " ".join(str(q).split()).strip()
        if not q_norm or q_norm.lower() in seen:
            continue
        seen.add(q_norm.lower())
        if not any(w in q_norm.lower() for w in ("judgment", "order", "appeal", "writ", "petition", "court")):
            q_norm = f"{q_norm} Pakistan court judgment"
        cleaned.append(q_norm)

    if len(cleaned) < 2:
        issue = facts.legal_issues[0] if facts.legal_issues else case_input.case_type
        relief = facts.relief_sought or "relief"
        fallbacks = [
            f"{issue} Pakistan High Court judgment",
            f"{case_input.case_type} {relief} Supreme Court Pakistan judgment",
            f"{issue} evidence proof Pakistan court order",
        ]
        for fb in fallbacks:
            fb_norm = " ".join(fb.split()).strip()
            if fb_norm.lower() not in seen:
                seen.add(fb_norm.lower())
                cleaned.append(fb_norm)
            if len(cleaned) >= 3:
                break

    return cleaned[:3]


def extract_case_facts(case_input: CaseInput, clean_text: str) -> tuple[CaseFacts, str]:
    """Break category keywords + separate description into 5 G-Eval parts and build search queries."""
    system_prompt = _load_prompt()
    user_payload = (
        f"Case Category / Keywords (user input): {case_input.case_type}\n"
        f"Incident Date: {case_input.incident_date or 'Unknown'}\n"
        f"Evidence Ticked by Advocate: {', '.join(case_input.evidence) if case_input.evidence else 'None'}\n\n"
        f"Separate Case Description:\n{clean_text}"
    )

    last_err = ""
    for attempt in range(2):
        text = user_payload if attempt == 0 else f"{user_payload}\n\nFix validation error: {last_err}"
        raw_dict, model_used = invoke_json(system_prompt, text)
        try:
            facts = CaseFacts.model_validate(raw_dict)
            facts.search_queries = _build_structured_queries(case_input, facts)
            return facts, model_used
        except Exception as exc:
            last_err = str(exc)

    raise ValueError(f"Could not extract valid case facts: {last_err}")
