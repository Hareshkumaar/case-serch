from concurrent.futures import ThreadPoolExecutor
import hashlib
import re
import requests
from bs4 import BeautifulSoup
from app.config import TAVILY_API_KEY
from app.db import get_search_cache, set_search_cache

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"


def _head_tail(text: str, max_chars: int = 4500) -> str:
    """Keep both start (facts/parties) and end (final order/decision) of long judgment texts."""
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    half = (max_chars - 7) // 2
    return f"{cleaned[:half]} [...] {cleaned[-half:]}"


def _clean_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header"]):
        tag.decompose()
    return _head_tail(soup.get_text(" ", strip=True), 4500)


def _fetch_single(hit: dict) -> dict:
    url = hit["url"]
    cache_key = "page_v3:" + hashlib.sha256(url.encode("utf-8")).hexdigest()
    cached = get_search_cache(cache_key)
    if isinstance(cached, dict) and cached.get("text"):
        return {**hit, "text": cached["text"]}

    text = hit.get("raw_content") or ""

    # Try direct HTTP + BeautifulSoup
    if len(text) < 200:
        try:
            resp = requests.get(url, timeout=6.0, headers={"User-Agent": USER_AGENT})
            if resp.status_code < 400 and resp.text:
                ctype = resp.headers.get("content-type", "").lower()
                if "pdf" in ctype or url.lower().endswith(".pdf"):
                    try:
                        import io
                        from pypdf import PdfReader

                        reader = PdfReader(io.BytesIO(resp.content))
                        pages = reader.pages
                        if len(pages) <= 4:
                            raw_pdf = " ".join((p.extract_text() or "") for p in pages)
                        else:
                            head_pdf = " ".join((p.extract_text() or "") for p in pages[:2])
                            tail_pdf = " ".join((p.extract_text() or "") for p in pages[-2:])
                            raw_pdf = f"{head_pdf} [...] {tail_pdf}"
                        text = _head_tail(raw_pdf, 4500)
                    except Exception:
                        pass
                else:
                    text = _clean_html(resp.text)
        except Exception:
            pass

    if len(text) < 120:
        text = f"{hit.get('title', '')}. {hit.get('snippet', '')}".strip()

    text = _head_tail(text, 4500)
    if text:
        set_search_cache(cache_key, {"text": text})
    return {**hit, "text": text}


def fetch_judgment_pages(hits: list[dict]) -> list[dict]:
    """Fetch and clean text for candidate hits, skipping network calls for cached URLs."""
    if not hits:
        return []

    candidates = hits[:6]
    results_by_url: dict[str, dict] = {}
    uncached: list[dict] = []

    for h in candidates:
        cache_key = "page_v3:" + hashlib.sha256(h["url"].encode("utf-8")).hexdigest()
        cached = get_search_cache(cache_key)
        if isinstance(cached, dict) and cached.get("text"):
            results_by_url[h["url"]] = {**h, "text": cached["text"]}
        else:
            uncached.append(dict(h))

    if uncached:
        # Batch Tavily extract only for uncached URLs lacking raw_content
        need_extract = [h for h in uncached if not h.get("raw_content")]
        if TAVILY_API_KEY and need_extract:
            try:
                from tavily import TavilyClient

                client = TavilyClient(api_key=TAVILY_API_KEY)
                urls_to_extract = [h["url"] for h in need_extract[:4]]
                ext = client.extract(urls=urls_to_extract)
                by_url = {r.get("url"): r.get("raw_content", "") for r in (ext.get("results") or [])}
                for h in uncached:
                    if by_url.get(h["url"]):
                        h["raw_content"] = _head_tail(by_url[h["url"]], 4500)
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=min(4, len(uncached))) as pool:
            for fetched in pool.map(_fetch_single, uncached):
                results_by_url[fetched["url"]] = fetched

    return [results_by_url[h["url"]] for h in candidates if h["url"] in results_by_url]
