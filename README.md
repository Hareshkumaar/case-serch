---
title: CaseScreen
emoji: ⚖️
sdk: docker
app_port: 7860
---

# CaseScreen

Advocate case-screening assistant that turns manual intake and legal research into an explainable **Case Strength Indicator** report.

## Features
- **3-Screen Minimalist UI** (`frontend/index.html`, `styles.css`, `app.js`, `api.js`): Landing page (`#home`), Case Intake Form with PDF/TXT upload (`#case`), and Report (`#report`).
- **PDF & Text Extraction** (`PyMuPDF`): Extracts text from uploaded `.pdf` / `.txt` files, flags scanned PDFs (`ocr_needed`), and summarizes long documents (> 6,000 chars).
- **Primary + Fallback AI** (`LangChain`): Uses **Grok (`langchain-xai`)** as primary LLM with **Google Gemini Flash (`langchain-google-genai`)** automatic fallback and 3s retry.
- **Trusted Pakistani Legal Search** (`Tavily` primary → `DuckDuckGo` backup): Searches Supreme Court, LHC, IHC, SHC, PHC, BHC, and Pakistan Code, strictly verifying every URL came from search results.
- **Local Law Library & Plain-Python Scoring**: Deterministic law matching (`data/laws/*.json`), limitation period calculation (`services/limitation.py`), and repeatable 100-point rubric (`services/scoring.py`).
- **SQLite Caching** (`casescreen.db`): Caches search results and completed reports so identical cases return instantly.

## Setup & Run

```bash
cd /home/haresh/Downloads/Case-Research
cp .env.example .env
# Add XAI_API_KEY (optional), GEMINI_API_KEY, and TAVILY_API_KEY in .env

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

Open **http://localhost:8001** in your browser.

## Run Tests
```bash
cd backend
.venv/bin/pytest -v
```

> Decision support only. Not legal advice. Always verify laws and judgments before relying on them.
