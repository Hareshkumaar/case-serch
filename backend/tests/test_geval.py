import json
from app.config import TRUSTED_JUDGMENT_DOMAINS
from app.schemas import CaseFacts, CaseInput, Judgment, LawItem, Limitation
from app.services import compare, facts as facts_svc, fetcher, ranker, summarizer


def test_head_tail_preserves_decision_at_end():
    start = "IN THE LAHORE HIGH COURT. Petitioner seeks relief. " * 60
    end = " FINAL ORDER: For the reasons recorded above, the writ petition is ALLOWED."
    combined = fetcher._head_tail(start + end, max_chars=500)
    assert len(combined) <= 500
    assert "IN THE LAHORE HIGH COURT" in combined
    assert "writ petition is ALLOWED" in combined


def test_trusted_judgment_domains_exclude_statutes():
    assert "pakistancode.gov.pk" not in TRUSTED_JUDGMENT_DOMAINS
    assert "supremecourt.gov.pk" in TRUSTED_JUDGMENT_DOMAINS


def test_summarizer_passes_client_case_context(monkeypatch):
    captured = {}

    def fake_invoke_json(_sys, user_text):
        captured["payload"] = json.loads(user_text)
        return {
            "judgments": [
                {
                    "url": "https://lhc.gov.pk/j1",
                    "title": "Case A",
                    "court": "Lahore High Court",
                    "year": "2024",
                    "result": "in_favour",
                    "summary": "Petition allowed for complainant.",
                }
            ]
        }, "groq"

    monkeypatch.setattr(summarizer, "invoke_json", fake_invoke_json)
    facts = CaseFacts(
        case_type="Cheque dishonour (489-F PPC)",
        parties=["Complainant"],
        legal_issues=["489-F PPC"],
        key_facts=["Cheque bounced"],
    )
    pages = [{"url": "https://lhc.gov.pk/j1", "title": "Case A", "text": "Petition allowed."}]
    judgments, model = summarizer.summarize_judgments(pages, facts)
    assert model == "groq"
    assert captured["payload"]["client_case"]["case_type"] == "Cheque dishonour (489-F PPC)"
    assert judgments[0].result == "in_favour"


def test_compare_returns_four_fixed_geval_parts(monkeypatch):
    def fake_invoke_json(_sys, user_text):
        payload = json.loads(user_text)
        assert "limitation" in payload
        return {
            "geval_parts": [
                {"part": "part_1_facts", "score": 4, "level": "Level 4", "reason": "Clear facts."},
                {"part": "part_2_evidence", "score": 3, "level": "Level 3", "reason": "Cheque present."},
                {"part": "part_3_law", "score": 5, "level": "Level 5", "reason": "489-F PPC applies."},
                {"part": "part_4_precedent_limitation", "score": 4, "level": "Level 4", "reason": "Within limit."},
            ],
            "strong_points": ["Cheque & memo available"],
            "risks": ["Verify notice delivery"],
            "missing_evidence": [],
            "suggestion_reason": "Strong factual and statutory match.",
        }, "groq"

    monkeypatch.setattr(compare, "invoke_json", fake_invoke_json)
    out, model = compare.compare_case_and_advise(
        facts=CaseFacts(case_type="489-F PPC"),
        laws=[LawItem(act="PPC", section="489-F", note="Cheque dishonour")],
        judgments=[Judgment(title="A", url="https://lhc.gov.pk/1", summary="Allowed", result="in_favour")],
        limitation=Limitation(days_passed=30, status="within_limit", note="Within limit"),
    )
    assert model == "groq"
    parts = out["geval_parts"]
    assert [p.part for p in parts] == [
        "part_1_facts",
        "part_2_evidence",
        "part_3_law",
        "part_4_precedent_limitation",
    ]
    assert [p.score for p in parts] == [4, 3, 5, 4]



def test_unclear_input_builds_structured_judgment_queries(monkeypatch):
    def fake_invoke_json(_sys, _user):
        return {
            "case_type": "Cybercrime / Data Theft",
            "client_role": "Complainant",
            "relief_sought": "FIA cybercrime inquiry and civil injunction",
            "intake_clarity": 2,
            "structured_parts": [
                "Part 1: Complainant alleging WhatsApp hack and client data theft.",
                "Part 2: FIA Cybercrime / Civil Court relief.",
                "Part 3: Missing exact dates and forensic logs.",
                "Part 4: Missing technical logs and employment agreement.",
                "Part 5: PECA 2016 unauthorized access and breach of contract.",
            ],
            "parties": ["Complainant", "Ex-employee"],
            "key_facts": ["WhatsApp account hacked", "Client data taken by ex-employee"],
            "evidence_present": [],
            "evidence_missing": ["Forensic logs", "Employment contract"],
            "legal_issues": ["PECA 2016 unauthorized access", "Breach of confidentiality"],
            "search_queries": ["PECA 2016 unauthorized access data theft"],
        }, "groq"

    monkeypatch.setattr(facts_svc, "invoke_json", fake_invoke_json)
    ci = CaseInput(case_type="whatsapp hack", summary="my whatsapp hacked ex worker stole data")
    parsed, _ = facts_svc.extract_case_facts(ci, ci.summary)
    assert parsed.intake_clarity == 2
    assert len(parsed.structured_parts) == 5
    assert len(parsed.search_queries) >= 2
    assert all(any(w in q.lower() for w in ("judgment", "order", "court")) for q in parsed.search_queries)


def test_ranker_prefers_judgments_over_statutes():
    facts = CaseFacts(case_type="PECA 2016", relief_sought="quashing", legal_issues=["PECA 2016"])
    statute = {"url": "https://ex/1", "title": "PECA 2016", "snippet": "Short title and commencement of Act, 2016", "text": "Short title, extent and commencement..."}
    judgment = {"url": "https://ex/2", "title": "Writ Petition 123", "snippet": "High Court judgment order", "text": "Writ petition allowed against respondent under PECA 2016."}
    ranked = ranker.rank_top_judgments([statute, judgment], facts, [], limit=2)
    assert ranked[0]["url"] == "https://ex/2"



def test_custom_keyword_category_matches_special_laws_and_limitation():
    from app.services.laws import match_laws
    from app.services.limitation import check_limitation

    laws, strength = match_laws(
        "whatsapp hack",
        "ex worker hacked company whatsapp and leaked client data",
        CaseFacts(case_type="Cybercrime / PECA", legal_issues=["PECA 2016 unauthorized access"]),
    )
    assert laws
    assert any("PECA" in l.act for l in laws)
    assert strength in ("partial", "strong")

    lim = check_limitation("2026-10-01", "whatsapp hack")
    assert "PECA 2016" in lim.note



def test_ranker_drops_weak_unrelated_pages():
    facts = CaseFacts(case_type="Cybercrime PECA", relief_sought="FIR", legal_issues=["PECA 2016 unauthorized access"])
    relevant = {"url": "https://ex/peca", "title": "PECA 2016 Order", "snippet": "High Court", "text": "Writ petition under PECA 2016 unauthorized access allowed."}
    unrelated = {"url": "https://ex/tax", "title": "Income Tax Appeal", "snippet": "Tax", "text": "Customs duty and sales tax assessment appeal dismissed."}
    ranked = ranker.rank_top_judgments([relevant, unrelated], facts, [], limit=3)
    assert [r["url"] for r in ranked] == ["https://ex/peca"]


def test_summarizer_drops_off_topic_hits(monkeypatch):
    def fake_invoke_json(_sys, _user):
        return {
            "judgments": [
                {
                    "url": "https://ihc.gov.pk/peca",
                    "relevant": True,
                    "title": "PECA Judgment",
                    "court": "IHC",
                    "year": "2024",
                    "result": "in_favour",
                    "summary": "PECA petition allowed.",
                },
                {
                    "url": "https://phc.gov.pk/terrorism",
                    "relevant": False,
                    "title": "Terrorism Appeal",
                    "court": "PHC",
                    "year": "2016",
                    "result": "unclear",
                    "summary": "Unrelated terrorism appeal.",
                },
            ]
        }, "groq"

    monkeypatch.setattr(summarizer, "invoke_json", fake_invoke_json)
    pages = [
        {"url": "https://ihc.gov.pk/peca", "title": "PECA Judgment", "text": "PECA 2016 order."},
        {"url": "https://phc.gov.pk/terrorism", "title": "Terrorism Appeal", "text": "ATA appeal."},
    ]
    judgments, _ = summarizer.summarize_judgments(pages, CaseFacts(case_type="PECA 2016"))
    assert [j.url for j in judgments] == ["https://ihc.gov.pk/peca"]



def test_upload_enforces_10mb_max():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.routes.analyze import MAX_UPLOAD_BYTES

    assert MAX_UPLOAD_BYTES == 10 * 1024 * 1024
    client = TestClient(app)

    # Empty file rejected
    r_empty = client.post("/upload", files={"file": ("empty.txt", b"", "text/plain")})
    assert r_empty.status_code == 400

    # Exactly 10 MB allowed
    r_ok = client.post("/upload", files={"file": ("exact10mb.txt", b"a" * MAX_UPLOAD_BYTES, "text/plain")})
    assert r_ok.status_code == 200
    assert len(r_ok.json()["text"]) == MAX_UPLOAD_BYTES

    # Over 10 MB rejected
    r_big = client.post("/upload", files={"file": ("over10mb.pdf", b"a" * (MAX_UPLOAD_BYTES + 1), "application/pdf")})
    assert r_big.status_code == 400
    assert "10 MB" in r_big.json()["detail"]
