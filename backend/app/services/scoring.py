from typing import Literal
from app.schemas import Judgment, Limitation


def compute_case_score(
    evidence: list[str],
    limitation: Limitation,
    law_match_strength: str,
    similar_cases: list[Judgment],
) -> tuple[int, Literal["Strong", "Medium", "Weak"], Literal["Take", "Take with caution", "Decline"], dict]:
    """
    Plain-Python Case Strength Indicator rubric (max 100):
    - Evidence completeness: 30 pts (6 pts per each of 5 evidence items)
    - Limitation period: 20 pts (<=180d: 20, <=365d: 14, older: 6, expired: 0, unknown: 10)
    - Law clearly supports claim: 25 pts (strong: 24, partial: 15, unclear: 6)
    - Similar cases in favour: 25 pts (in_favour / 3 * 25)
    """
    # 1. Evidence completeness (0..30)
    unique_evidence = [e for e in dict.fromkeys(evidence) if e.strip()]
    evidence_pts = min(30, len(unique_evidence) * 6)

    # 2. Limitation period (0..20)
    if limitation.status == "expired":
        limitation_pts = 0
    elif limitation.days_passed is None:
        limitation_pts = 10
    elif limitation.days_passed <= 180:
        limitation_pts = 20
    elif limitation.days_passed <= 365:
        limitation_pts = 14
    else:
        limitation_pts = 6

    # 3. Law library match (0..25)
    if law_match_strength == "strong":
        law_pts = 24
    elif law_match_strength == "partial":
        law_pts = 15
    else:
        law_pts = 6

    # 4. Similar cases (0..25)
    in_favour = sum(1 for j in similar_cases if j.result == "in_favour")
    cases_pts = min(25, round((min(3, in_favour) / 3) * 25))

    total = max(0, min(100, evidence_pts + limitation_pts + law_pts + cases_pts))

    if total >= 70:
        label: Literal["Strong", "Medium", "Weak"] = "Strong"
        suggestion: Literal["Take", "Take with caution", "Decline"] = "Take"
    elif total >= 45:
        label = "Medium"
        suggestion = "Take with caution"
    else:
        label = "Weak"
        suggestion = "Decline"

    breakdown = {
        "evidence_pts": evidence_pts,
        "limitation_pts": limitation_pts,
        "law_pts": law_pts,
        "cases_pts": cases_pts,
    }
    return total, label, suggestion, breakdown
