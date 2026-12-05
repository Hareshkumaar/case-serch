import json
from pathlib import Path
import pytest
from app.config import GEMINI_API_KEY, GROQ_API_KEY, XAI_API_KEY
from app.schemas import CaseInput
from app.services.pipeline import analyze_case

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "app" / "data" / "sample_cases"


@pytest.mark.skipif(not (GROQ_API_KEY or XAI_API_KEY or GEMINI_API_KEY), reason="Requires GROQ_API_KEY, XAI_API_KEY, or GEMINI_API_KEY in .env")
@pytest.mark.parametrize("sample_file", sorted(SAMPLES_DIR.glob("*.json")))
def test_pipeline_runs_sample_case(sample_file: Path):
    data = json.loads(sample_file.read_text(encoding="utf-8"))
    report = analyze_case(CaseInput(**data))

    assert 0 <= report.score <= 100
    assert report.label in ("Strong", "Medium", "Weak")
    expected_label = "Strong" if report.score >= 70 else "Medium" if report.score >= 45 else "Weak"
    assert report.label == expected_label
    assert len(report.similar_cases) <= 3
    for j in report.similar_cases:
        assert j.url.startswith(("http://", "https://"))
    assert report.disclaimer
