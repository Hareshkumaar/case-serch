from functools import lru_cache
import json
from pathlib import Path
from app.schemas import CaseFacts, GEvalPart, Judgment, LawItem, Limitation
from app.services.llm import invoke_json

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "compare.txt"


@lru_cache(maxsize=1)
def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")

FIXED_PARTS = (
    ("part_1_facts", "Part 1: Core Facts & Cause of Action"),
    ("part_2_evidence", "Part 2: Evidence & Proof Completeness"),
    ("part_3_law", "Part 3: Statutory Law & Jurisdiction"),
    ("part_4_precedent_limitation", "Part 4: Limitation & Precedent Alignment"),
)


def _normalize_geval_parts(raw_parts) -> list[GEvalPart]:
    by_key: dict[str, dict] = {}
    if isinstance(raw_parts, list):
        for item in raw_parts:
            if isinstance(item, dict) and item.get("part"):
                by_key[str(item["part"]).strip()] = item

    normalized: list[GEvalPart] = []
    for key, default_title in FIXED_PARTS:
        item = by_key.get(key, {})
        try:
            score = max(1, min(5, int(item.get("score", 3))))
        except (TypeError, ValueError):
            score = 3
        level = str(item.get("level") or f"Level {score}").strip()[:40]
        reason = str(item.get("reason") or "Evaluated from the submitted case record.").strip()[:240]
        normalized.append(
            GEvalPart(part=key, title=default_title, score=score, level=level, reason=reason)
        )
    return normalized


def compare_case_and_advise(
    facts: CaseFacts,
    laws: list[LawItem],
    judgments: list[Judgment],
    limitation: Limitation | None = None,
) -> tuple[dict, str]:
    """Compare case facts against matched laws, limitation & 3 judgments using 4-part G-Eval Prompt C."""
    system_prompt = _load_prompt()
    payload = {
        "case_facts": facts.model_dump(),
        "matched_laws": [l.model_dump() for l in laws],
        "limitation": limitation.model_dump() if limitation else {"status": "unknown", "note": "Not provided"},
        "similar_judgments": [j.model_dump() for j in judgments],
    }
    raw, model_used = invoke_json(system_prompt, json.dumps(payload, ensure_ascii=False))

    def _str_list(key: str) -> list[str]:
        val = raw.get(key) if isinstance(raw, dict) else []
        if not isinstance(val, list):
            return []
        return [str(x).strip() for x in val if str(x).strip()]

    risks = _str_list("risks")
    if not risks:
        risks = ["Verify original documents, limitation dates, and cited judgments before filing."]

    geval_parts = _normalize_geval_parts(raw.get("geval_parts") if isinstance(raw, dict) else None)

    return {
        "geval_parts": geval_parts,
        "strong_points": _str_list("strong_points"),
        "risks": risks,
        "missing_evidence": _str_list("missing_evidence") or facts.evidence_missing,
        "suggestion_reason": str(raw.get("suggestion_reason") or "").strip(),
    }, model_used
