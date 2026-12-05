import json
from pathlib import Path
from fastapi import APIRouter, File, HTTPException, UploadFile
from app.schemas import CaseInput, Report
from app.services.pdf_reader import read_uploaded_file
from app.services.pipeline import analyze_case

router = APIRouter()
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_cases"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB maximum


@router.get("/health")
def health():
    from app.config import GEMINI_API_KEY, GROQ_API_KEY, TAVILY_API_KEY, XAI_API_KEY

    has_groq = bool(GROQ_API_KEY or XAI_API_KEY.startswith("gsk_"))
    return {
        "ok": True,
        "grok_configured": bool(GROQ_API_KEY or XAI_API_KEY),
        "groq_configured": has_groq,
        "gemini_configured": bool(GEMINI_API_KEY),
        "tavily_configured": bool(TAVILY_API_KEY),
    }


@router.get("/samples")
def list_samples():
    samples = []
    if SAMPLES_DIR.exists():
        for f in sorted(SAMPLES_DIR.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                samples.append({"id": f.stem, **data})
            except Exception:
                continue
    return {"samples": samples}


@router.post("/upload")
async def upload_case_file(file: UploadFile = File(...)):
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail="File too large (max 10 MB).")
        chunks.append(chunk)

    content = b"".join(chunks)
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    try:
        result = read_uploaded_file(content, file.filename or "document.pdf")
        return {"filename": file.filename, **result}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read file: {exc}")


@router.post("/analyze", response_model=Report)
def analyze_endpoint(case_input: CaseInput):
    try:
        return analyze_case(case_input)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}")
