from concurrent.futures import ThreadPoolExecutor
import hashlib
import time
from app.config import TAVILY_API_KEY, TRUSTED_JUDGMENT_DOMAINS
from app.db import get_search_cache, set_search_cache

NON_JUDGMENT_URL_TOKENS = (
    "lrc.shc.gov.pk",
    "fortnightly",
    "bulletin",
    "newsletter",
    "causelist",
    "cause_list",
    "bench_update",
)


def _is_bulletin_hit(h: dict) -> bool:
    blob = f"{h.get('url', '')} {h.get('title', '')}".lower()
    return any(tok in blob for tok in NON_JUDGMENT_URL_TOKENS)


def _normalize_hits(raw_hits: list[dict]) -> list[dict]:
    seen: set[str] = set()
    clean: list[dict] = []
    for h in raw_hits:
        url = (h.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in seen:
            continue
        seen.add(url)
        clean.append(
            {
                "url": url,
                "title": (h.get("title") or url).strip(),
                "snippet": (h.get("snippet") or "").strip(),
                "raw_content": (h.get("raw_content") or "").strip(),
            }
        )
    non_bulletins = [h for h in clean if not _is_bulletin_hit(h)]
    return non_bulletins if non_bulletins else clean


def search_legal_judgments(queries: list[str]) -> list[dict]:
    """Search trusted Pakistani court domains in parallel (Tavily primary, DuckDuckGo backup)."""
    clean_queries = [q.strip() for q in queries if q and q.strip()][:3]
    if not clean_queries:
        return []

    cache_key = "search_v3:" + hashlib.sha256("|".join(clean_queries).encode("utf-8")).hexdigest()
    cached = get_search_cache(cache_key)
    if isinstance(cached, list) and cached:
        return cached

    hits: list[dict] = []

    # 1. Primary: Parallel Tavily Search scoped to TRUSTED_JUDGMENT_DOMAINS
    if TAVILY_API_KEY:
        try:
            from tavily import TavilyClient

            def _run_tavily(q: str) -> list[dict]:
                client = TavilyClient(api_key=TAVILY_API_KEY)
                resp = client.search(
                    query=q,
                    search_depth="basic",
                    max_results=4,
                    include_domains=TRUSTED_JUDGMENT_DOMAINS,
                )
                return [
                    {
                        "url": r.get("url", ""),
                        "title": r.get("title", ""),
                        "snippet": r.get("content", ""),
                        "raw_content": r.get("raw_content", ""),
                    }
                    for r in (resp.get("results") or [])
                ]

            with ThreadPoolExecutor(max_workers=len(clean_queries)) as pool:
                for batch in pool.map(_run_tavily, clean_queries):
                    hits.extend(batch)
        except Exception:
            pass

    hits = _normalize_hits(hits)

    # 2. Backup: DuckDuckGo with site: filters if Tavily returned fewer than 3 results
    if len(hits) < 3:
        try:
            from duckduckgo_search import DDGS

            site_clause = " OR ".join(f"site:{d}" for d in TRUSTED_JUDGMENT_DOMAINS[:5])
            with DDGS() as ddgs:
                for q in clean_queries:
                    time.sleep(0.35)
                    try:
                        for r in ddgs.text(f"{q} ({site_clause})", max_results=4):
                            hits.append(
                                {
                                    "url": r.get("href", ""),
                                    "title": r.get("title", ""),
                                    "snippet": r.get("body", ""),
                                }
                            )
                    except Exception:
                        continue

                # If strict site: filter still yields <3, query Pakistan court judgment broadly on DDG
                hits = _normalize_hits(hits)
                if len(hits) < 3:
                    time.sleep(0.35)
                    try:
                        for r in ddgs.text(f"{clean_queries[0]} Pakistan High Court Supreme Court judgment", max_results=5):
                            hits.append(
                                {
                                    "url": r.get("href", ""),
                                    "title": r.get("title", ""),
                                    "snippet": r.get("body", ""),
                                }
                            )
                    except Exception:
                        pass
        except Exception:
            pass

    final_hits = _normalize_hits(hits)
    if final_hits:
        set_search_cache(cache_key, final_hits)
    return final_hits
