import re
from app.schemas import CaseFacts, LawItem

GENERIC_WORDS = {
    "the", "and", "for", "with", "from", "that", "this", "act", "section", "sections",
    "code", "order", "pakistan", "pakistani", "court", "high", "supreme", "law", "laws",
    "case", "cases", "under", "into", "their", "about", "which", "have", "has", "been",
    "being", "client", "company", "person", "relief", "complainant", "plaintiff",
    "petitioner", "accused", "defendant", "respondent", "unclear", "judgment", "appeal",
}


def rank_top_judgments(
    pages: list[dict],
    facts: CaseFacts,
    matched_laws: list[LawItem],
    limit: int = 3,
    min_score: int = 2,
) -> list[dict]:
    """Plain-Python ranker scoring similarity by substantive law/issue overlap, filtering weak matches."""
    issue_tokens = {
        tok
        for tok in re.findall(
            r"[a-z0-9-]{3,}",
            " ".join([facts.case_type, facts.relief_sought, *facts.legal_issues, *facts.key_facts]).lower(),
        )
        if tok not in GENERIC_WORDS
    }
    law_tokens = {
        tok
        for tok in re.findall(r"[a-z0-9-]{2,}", " ".join(f"{l.section} {l.act}" for l in matched_laws).lower())
        if tok not in GENERIC_WORDS and len(tok) >= 3
    }

    scored: list[tuple[int, int, dict]] = []
    for p in pages:
        blob = f"{p.get('title', '')} {p.get('snippet', '')} {p.get('text', '')[:1500]}".lower()
        law_hits = sum(1 for tok in law_tokens if tok in blob)
        issue_hits = sum(1 for tok in issue_tokens if tok in blob)
        substantive_hits = law_hits + issue_hits

        score = law_hits * 4 + issue_hits * 2
        # Prefer actual court judgment documents over statute-only pages and newsletters
        if any(tok in blob for tok in ("petition", "appeal", "writ", "judgment", "order sheet", "versus", " vs ")):
            score += 4
        if "short title" in blob and "commencement" in blob:
            score -= 8
        url_title = f"{p.get('url', '')} {p.get('title', '')}".lower()
        if any(tok in url_title for tok in ("fortnightly", "bulletin", "newsletter", "causelist", "cause_list", "bench update", "case law review", "lrc.shc.gov.pk")):
            score -= 30
        # Recency bonus (2020-2026)
        years = re.findall(r"\b(202[0-6])\b", blob)
        if years:
            score += 3 + (int(max(years)) - 2020)
        # Penalize empty pages
        if len(p.get("text", "")) < 80:
            score -= 5
        scored.append((score, substantive_hits, p))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    # Keep only pages that meet the minimum relevance threshold when substantive tokens exist
    if issue_tokens or law_tokens:
        filtered = [item for sc, hits, item in scored if sc >= min_score and hits >= 1]
    else:
        filtered = [item for sc, _, item in scored if sc >= min_score]
    return filtered[:limit]
