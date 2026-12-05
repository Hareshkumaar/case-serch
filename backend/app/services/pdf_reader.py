from concurrent.futures import ThreadPoolExecutor
import re
import pymupdf as fitz


def read_uploaded_file(content: bytes, filename: str) -> dict:
    """Extract clean text from PDF (PyMuPDF) or TXT. Flags scanned PDFs with ocr_needed."""
    ext = (filename or "").lower().rsplit(".", 1)[-1]
    if ext == "txt":
        text = content.decode("utf-8", errors="ignore")
        cleaned = re.sub(r"\s+", " ", text).strip()
        return {"text": cleaned, "ocr_needed": len(cleaned) < 20}

    if ext == "pdf":
        doc = fitz.open(stream=content, filetype="pdf")
        pages_text = []
        for page in doc:
            pages_text.append(page.get_text("text") or "")
        doc.close()
        raw = "\n".join(pages_text)
        cleaned = re.sub(r"[ \t]+", " ", raw)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return {"text": cleaned, "ocr_needed": len(cleaned) < 40}

    raise ValueError("Unsupported file type. Please upload a .pdf or .txt file.")


def chunk_text(text: str, size: int = 4000) -> list[str]:
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    return [cleaned[i : i + size] for i in range(0, len(cleaned), size)]


def summarize_long_text(text: str, max_chars: int = 6000) -> str:
    """When input exceeds 6000 chars, summarize chunks into concise legal facts."""
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned

    from app.services.llm import invoke_text

    chunks = chunk_text(cleaned, size=4500)[:4]

    def _summarize_chunk(args: tuple[int, str]) -> str:
        idx, ch = args
        res, _ = invoke_text(
            "Summarize this legal document excerpt in under 180 words, keeping only dates, sections, amounts, evidence, and key events. Never invent details.",
            f"Excerpt {idx}:\n{ch}",
        )
        return res

    with ThreadPoolExecutor(max_workers=min(4, len(chunks))) as pool:
        summaries = list(pool.map(_summarize_chunk, enumerate(chunks, 1)))
    return "\n\n".join(summaries)[:max_chars]
