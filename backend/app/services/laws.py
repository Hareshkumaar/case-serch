from functools import lru_cache
import json
from pathlib import Path
from app.schemas import CaseFacts, LawItem

LAWS_DIR = Path(__file__).resolve().parent.parent / "data" / "laws"


@lru_cache(maxsize=1)
def load_law_library() -> list[dict]:
    entries: list[dict] = []
    if not LAWS_DIR.exists():
        return entries
    for file in sorted(LAWS_DIR.glob("*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(data, list):
                entries.extend(data)
        except Exception:
            continue
    return entries


def match_laws(case_type: str, summary: str, facts: CaseFacts | None = None) -> tuple[list[LawItem], str]:
    """Deterministically match case text & extracted issues against our local law library."""
    library = load_law_library()
    blob_parts = [case_type or "", summary or ""]
    if facts:
        blob_parts.extend(facts.legal_issues)
        blob_parts.extend(facts.key_facts)
    blob = " ".join(blob_parts).lower()

    scored: list[tuple[int, dict]] = []
    for entry in library:
        kws = [k.lower() for k in entry.get("keywords", [])]
        hits = sum(1 for k in kws if k in blob)
        if hits > 0:
            scored.append((hits, entry))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:4]

    if not top:
        return [], "unclear"

    best_hits = top[0][0]
    match_strength = "strong" if best_hits >= 3 or len(top) >= 2 else "partial"

    items = [
        LawItem(
            act=e["act"],
            section=e["section"],
            note=f"{e['title']} — {e['short_text']} (Checked {e.get('last_checked', '2026-12-01')})",
        )
        for _, e in top
    ]
    return items, match_strength
