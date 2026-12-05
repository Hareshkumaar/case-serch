from app.db import get_cached_report, make_input_hash, save_report
from app.schemas import CaseInput, Report
from app.services.compare import compare_case_and_advise
from app.services.facts import extract_case_facts
from app.services.fetcher import fetch_judgment_pages
from app.services.laws import match_laws
from app.services.limitation import check_limitation
from app.services.pdf_reader import summarize_long_text
from app.services.ranker import rank_top_judgments
from app.services.scoring import compute_case_score
from app.services.search import search_legal_judgments
from app.services.summarizer import summarize_judgments


def analyze_case(case_input: CaseInput) -> Report:
    """
    End-to-end CaseScreen pipeline:
    cache check -> long text chunking -> facts -> laws -> search -> fetch ->
    rank -> summarize -> limitation -> compare -> plain-Python score -> validate URLs -> save.
    """
    input_hash = make_input_hash(
        case_input.case_type,
        case_input.summary,
        case_input.incident_date,
        case_input.evidence,
    )
    cached = get_cached_report(input_hash)
    if cached:
        cached["cached"] = True
        return Report.model_validate(cached)

    # 1. Read & compress very long text (> 6000 chars)
    clean_text = summarize_long_text(case_input.summary)

    # 2. Extract structured facts + privacy-safe search queries (AI call 1)
    facts, model_used = extract_case_facts(case_input, clean_text)

    # 3. Match local Pakistani law library deterministically
    matched_laws, law_strength = match_laws(case_input.case_type, clean_text, facts)

    # 4. Search trusted legal domains (Tavily primary, DuckDuckGo backup)
    hits = search_legal_judgments(facts.search_queries)
    allowed_urls = {h["url"] for h in hits}

    # 5. Fetch & rank top 3 candidate pages
    pages = fetch_judgment_pages(hits)
    top_pages = rank_top_judgments(pages, facts, matched_laws, limit=3)

    # 6. Summarize top 3 judgments in one call with client context + enforce real search URLs (AI call 2)
    similar_cases, sum_model = summarize_judgments(top_pages, facts)
    if sum_model not in ("none", ""):
        model_used = sum_model

    # Double-check Rule 1: every output URL must exist in real search hits
    similar_cases = [j for j in similar_cases if j.url in allowed_urls][:3]

    # 7. Limitation check in plain Python (combine user keywords + AI-normalized category)
    limitation = check_limitation(
        case_input.incident_date or facts.incident_date,
        f"{case_input.case_type} {facts.case_type}".strip(),
    )

    # 8. 4-part G-Eval comparison with laws, limitation & judgments (AI call 3)
    comparison, cmp_model = compare_case_and_advise(facts, matched_laws, similar_cases, limitation)
    if cmp_model:
        model_used = cmp_model

    # 9. Compute Case Strength Indicator in plain Python (never by AI)
    score, label, suggestion, _ = compute_case_score(
        evidence=case_input.evidence,
        limitation=limitation,
        law_match_strength=law_strength,
        similar_cases=similar_cases,
    )

    summary_text = comparison.get("suggestion_reason") or (
        "; ".join(facts.key_facts[:3]) if facts.key_facts else clean_text[:280]
    )

    report = Report(
        score=score,
        label=label,
        suggestion=suggestion,
        detected_category=facts.case_type or case_input.case_type,
        client_role=facts.client_role,
        intake_clarity=facts.intake_clarity,
        structured_parts=facts.structured_parts,
        summary=summary_text,
        laws=matched_laws,
        limitation=limitation,
        strong_points=comparison["strong_points"] or ["Core case facts documented"],
        risks=comparison["risks"],
        missing_evidence=comparison["missing_evidence"],
        similar_cases=similar_cases,
        geval_parts=comparison.get("geval_parts", []),
        model_used=model_used,
        cached=False,
    )

    save_report(input_hash, case_input.case_type, report.model_dump())
    return report
