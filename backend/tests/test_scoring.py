from app.schemas import Judgment, Limitation
from app.services.scoring import compute_case_score


def test_strong_case_score():
    lim = Limitation(days_passed=45, status="within_limit", note="Within limit")
    cases = [
        Judgment(title="A v State", court="LHC", year="2024", result="in_favour", summary="Allowed", url="https://lhc.gov.pk/1"),
        Judgment(title="B v State", court="SCP", year="2023", result="in_favour", summary="Allowed", url="https://supremecourt.gov.pk/2"),
        Judgment(title="C v State", court="SHC", year="2022", result="against", summary="Dismissed", url="https://shc.gov.pk/3"),
    ]
    score, label, suggestion, bd = compute_case_score(
        evidence=["Main document or proof", "Official record (FIR, bank, medical)", "Written agreement or invoice", "Legal notice sent", "Witnesses"],
        limitation=lim,
        law_match_strength="strong",
        similar_cases=cases,
    )
    assert score == 30 + 20 + 24 + 17
    assert label == "Strong"
    assert suggestion == "Take"
    assert bd["evidence_pts"] == 30


def test_weak_case_drops_when_evidence_missing_and_expired():
    lim = Limitation(days_passed=1400, status="expired", note="Expired")
    score, label, suggestion, _ = compute_case_score(
        evidence=["Witnesses"],
        limitation=lim,
        law_match_strength="unclear",
        similar_cases=[],
    )
    assert score == 6 + 0 + 6 + 0
    assert label == "Weak"
    assert suggestion == "Decline"
