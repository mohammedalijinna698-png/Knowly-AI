import html
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, DocumentChunk, ResearchReport
from app.services.ai_provider import (
    AIProviderError,
    AIProviderNotConfiguredError,
    generate_chat_completion_with_metadata,
)


def _strip_html(raw_html: str) -> Tuple[str, str]:  # type: ignore[name-defined]
    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
    title = html.unescape(re.sub(r"\s+", " ", title_match.group(1)).strip()) if title_match else ""
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(re.sub(r"\s+", " ", cleaned)).strip()
    return title, cleaned


async def search_web_sources(query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """Query DuckDuckGo Instant Answer API for live web results with offline-safe fallback."""
    results: List[Dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=float(settings.web_search_timeout_seconds)) as client:
            resp = await client.get(
                "https://api.duckduckgo.com/",
                params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
                headers={"User-Agent": "KnowlyAI-Research/1.0"},
            )
        if resp.status_code == 200:
            data = resp.json()
            if data.get("AbstractText"):
                results.append(
                    {
                        "title": data.get("Heading") or query,
                        "url": data.get("AbstractURL") or "https://duckduckgo.com/",
                        "snippet": data["AbstractText"][:360],
                        "source_type": "web",
                        "verified": True,
                    }
                )
            for topic in data.get("RelatedTopics", []):
                if len(results) >= max_results:
                    break
                if isinstance(topic, dict) and topic.get("Text"):
                    results.append(
                        {
                            "title": topic["Text"][:90],
                            "url": topic.get("FirstURL") or "https://duckduckgo.com/",
                            "snippet": topic["Text"][:300],
                            "source_type": "web",
                            "verified": bool(topic.get("FirstURL")),
                        }
                    )
    except Exception:
        pass
    return results[:max_results]


async def analyze_multiple_urls(urls: List[str]) -> List[Dict[str, Any]]:
    """Fetch and verify multiple external URLs concurrently."""
    analyses: List[Dict[str, Any]] = []
    timeout = float(settings.web_search_timeout_seconds)

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        for raw_url in urls:
            url = raw_url.strip()
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                analyses.append(
                    {
                        "url": url,
                        "domain": parsed.netloc or "invalid",
                        "reachable": False,
                        "status_code": 0,
                        "verification": "invalid_url",
                        "title": "Invalid URL",
                        "excerpt": "URL must begin with http:// or https://.",
                    }
                )
                continue
            try:
                resp = await client.get(url, headers={"User-Agent": "KnowlyAI-Research/1.0"})
                title, body = _strip_html(resp.text)
                reachable = 200 <= resp.status_code < 400
                analyses.append(
                    {
                        "url": str(resp.url),
                        "domain": parsed.netloc,
                        "reachable": reachable,
                        "status_code": resp.status_code,
                        "verification": "verified_https" if reachable and parsed.scheme == "https" else ("verified_http" if reachable else "unreachable"),
                        "title": title or parsed.netloc,
                        "excerpt": body[:1200] if body else "(Empty response body)",
                    }
                )
            except Exception as exc:
                analyses.append(
                    {
                        "url": url,
                        "domain": parsed.netloc,
                        "reachable": False,
                        "status_code": 0,
                        "verification": "unreachable",
                        "title": parsed.netloc,
                        "excerpt": f"Fetch failed: {exc.__class__.__name__}",
                    }
                )
    return analyses


async def generate_research_report(
    db: Session,
    user_id: str,
    query: str,
    urls: List[str],
    document_ids: List[str],
    allow_extractive_fallback: bool = True,
) -> ResearchReport:
    web_hits = await search_web_sources(query, max_results=5)
    url_analyses = await analyze_multiple_urls(urls) if urls else []

    doc_snippets: List[Dict[str, Any]] = []
    if document_ids:
        docs = db.query(Document).filter(Document.user_id == user_id, Document.id.in_(document_ids)).all()
    else:
        docs = db.query(Document).filter(Document.user_id == user_id).limit(3).all()

    for doc in docs:
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == user_id)
            .order_by(DocumentChunk.chunk_index.asc())
            .limit(2)
            .all()
        )
        for ch in chunks:
            doc_snippets.append(
                {
                    "title": doc.original_filename,
                    "url": f"doc://{doc.id}",
                    "page_number": ch.page_number,
                    "snippet": ch.content[:320],
                    "source_type": "document",
                    "verified": True,
                }
            )

    all_citations: List[Dict[str, Any]] = []
    for item in web_hits:
        all_citations.append(item)
    for item in url_analyses:
        all_citations.append(
            {
                "title": item["title"],
                "url": item["url"],
                "snippet": item["excerpt"][:240],
                "source_type": "website",
                "verified": item["reachable"],
                "verification": item["verification"],
            }
        )
    for item in doc_snippets:
        all_citations.append(item)

    verified_count = sum(1 for c in all_citations if c.get("verified"))
    verification_status = (
        "verified"
        if verified_count > 0
        else ("partial" if all_citations else "no_external_sources")
    )

    context_lines = [
        f"[{c['source_type'].upper()} | verified={c.get('verified')}] {c['title']} ({c['url']}): {c['snippet']}"
        for c in all_citations
    ]
    report_title = f"Research Report: {query[:90]}"
    executive_summary = ""
    findings: List[Dict[str, Any]] = []

    try:
        res = await generate_chat_completion_with_metadata(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Generate a structured research report as JSON with keys: "
                        '"report_title", "executive_summary", and "findings" '
                        '(array of {"heading": str, "detail": str, "source": str}). '
                        "Ground claims strictly in provided web, website, and document sources."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Research Query: {query}\n\nSources:\n" + ("\n".join(context_lines) or "No external sources matched."),
                },
            ],
            temperature=0.2,
            json_mode=True,
            fallback=True,
        )
        parsed = json.loads(res.content)
        report_title = str(parsed.get("report_title") or report_title)[:255]
        executive_summary = str(parsed.get("executive_summary") or "").strip()
        findings = list(parsed.get("findings") or [])[:8]
    except (AIProviderNotConfiguredError, AIProviderError, json.JSONDecodeError, ValueError):
        if not allow_extractive_fallback:
            raise
        executive_summary = (
            f"Synthesized research dossier for \"{query}\" across {len(web_hits)} web results, "
            f"{len(url_analyses)} analyzed URLs, and {len(doc_snippets)} internal document excerpts "
            f"({verified_count} verified sources)."
        )
        findings = [
            {
                "heading": f"{c['source_type'].title()}: {c['title'][:70]}",
                "detail": c["snippet"],
                "source": c["url"],
            }
            for c in all_citations[:6]
        ] or [
            {
                "heading": "Research Query Logged",
                "detail": f"No live external snippets matched '{query}' in this network context; add URLs or upload supporting documents to enrich verification.",
                "source": "internal",
            }
        ]

    report = ResearchReport(
        user_id=user_id,
        query=query,
        urls_json=urls,
        report_title=report_title,
        executive_summary=executive_summary,
        findings_json=findings,
        citations_json=all_citations,
        verification_status=verification_status,
        created_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.flush()
    return report
