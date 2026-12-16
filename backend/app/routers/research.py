from typing import Any, Dict, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Document, DocumentChunk, ResearchReport, User
from app.schemas import (
    ResearchHistoryResponse,
    ResearchReportOut,
    ResearchReportRequest,
    WebSearchRequest,
    WebsiteAnalyzeRequest,
)
from app.services.activity_service import record_activity
from app.services.export_service import _escape_pdf_text, sanitize_export_filename
from app.services.research_service import (
    analyze_multiple_urls,
    generate_research_report,
    search_web_sources,
)
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/research", tags=["AI Research & Search"])

research_rate_limit = rate_limit("research", lambda: settings.rate_limit_ai_per_min)


def _report_to_markdown(report: ResearchReport) -> str:
    lines = [
        f"# {report.report_title}",
        "",
        f"- **Query:** {report.query}",
        f"- **Verification Status:** {report.verification_status}",
        f"- **Created:** {report.created_at.isoformat() if report.created_at else ''}",
        "",
        "## Executive Summary",
        report.executive_summary,
        "",
        "## Key Findings",
    ]
    for item in report.findings_json or []:
        lines.append(f"### {item.get('heading', 'Finding')}")
        lines.append(item.get("detail", ""))
        if item.get("source"):
            lines.append(f"*Source:* {item['source']}")
        lines.append("")
    if report.citations_json:
        lines.append("## Sources & Verification")
        for cit in report.citations_json:
            badge = "Verified" if cit.get("verified") else "Unverified"
            lines.append(f"- [{badge}] **{cit.get('title', 'Source')}** — {cit.get('url', '')}")
    return "\n".join(lines)


@router.post(
    "/search",
    summary="Real-time web search combined with internal document search",
    dependencies=[Depends(research_rate_limit)],
)
async def web_and_knowledge_search(
    payload: WebSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    web_results = await search_web_sources(payload.query, max_results=payload.max_results)
    doc_results = []
    if payload.include_documents:
        pattern = f"%{payload.query.strip()}%"
        rows = (
            db.query(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(
                DocumentChunk.user_id == current_user.id,
                DocumentChunk.content.ilike(pattern) | Document.original_filename.ilike(pattern),
            )
            .limit(payload.max_results)
            .all()
        )
        for ch, doc in rows:
            doc_results.append(
                {
                    "title": f"{doc.original_filename} (Page {ch.page_number or 1})",
                    "url": f"doc://{doc.id}",
                    "snippet": ch.content[:240],
                    "source_type": "document",
                    "verified": True,
                }
            )
    return {
        "query": payload.query,
        "web_results": web_results,
        "document_results": doc_results,
        "total": len(web_results) + len(doc_results),
    }


@router.post(
    "/analyze-urls",
    summary="Fetch, verify, and analyze multiple websites simultaneously",
    dependencies=[Depends(research_rate_limit)],
)
async def analyze_urls_endpoint(
    payload: WebsiteAnalyzeRequest,
    _current_user: User = Depends(get_current_user),
):
    analyses = await analyze_multiple_urls(payload.urls)
    verified_count = sum(1 for a in analyses if a["reachable"])
    return {
        "total": len(analyses),
        "verified_count": verified_count,
        "results": analyses,
    }


@router.post(
    "/report",
    response_model=ResearchReportOut,
    summary="Generate and save a cited, source-verified research report",
    dependencies=[Depends(research_rate_limit)],
)
async def create_research_report(
    payload: ResearchReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = await generate_research_report(
        db=db,
        user_id=current_user.id,
        query=payload.query,
        urls=payload.urls,
        document_ids=payload.document_ids,
        allow_extractive_fallback=payload.allow_extractive_fallback,
    )
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="research",
        title=f"Generated research report: {report.report_title[:80]}",
        metadata={"report_id": report.id},
    )
    db.commit()
    db.refresh(report)
    return report


@router.get(
    "/history",
    response_model=ResearchHistoryResponse,
    summary="List saved research reports for the authenticated user",
)
def list_research_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reports = (
        db.query(ResearchReport)
        .filter(ResearchReport.user_id == current_user.id)
        .order_by(desc(ResearchReport.created_at))
        .all()
    )
    return ResearchHistoryResponse(total=len(reports), reports=reports)


@router.get(
    "/history/{report_id}/export",
    summary="Export a saved research report automatically as PDF, TXT, or Markdown",
)
def export_research_report(
    report_id: str,
    format: Literal["pdf", "txt", "md"] = Query(default="md"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")
    if report.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")

    md = _report_to_markdown(report)
    filename = sanitize_export_filename(report.report_title, format)
    if format == "pdf":
        import textwrap

        lines = []
        for raw_line in md.splitlines():
            lines.extend(textwrap.wrap(raw_line, width=88) or [""])
        page_lines = lines[:48]
        cmds = ["BT", "/F1 10 Tf", "14 TL", "48 752 Td"]
        for i, line in enumerate(page_lines):
            cmds.append(f"{'' if i == 0 else 'T* '}({_escape_pdf_text(line)}) Tj")
        cmds.append("ET")
        stream = "\n".join(cmds).encode("latin-1", errors="replace")
        objs = [
            b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
            b"2 0 obj\n<< /Type /Pages /Kids [4 0 R] /Count 1 >>\nendobj\n",
            b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
            b"4 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>\nendobj\n",
            f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream\nendobj\n",
        ]
        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objs:
            offsets.append(len(pdf))
            pdf.extend(obj)
        xref = len(pdf)
        pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
        for off in offsets[1:]:
            pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        pdf.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
        return Response(
            content=bytes(pdf),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8" if format == "md" else "text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/history/{report_id}", summary="Delete a saved research report")
def delete_research_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")
    if report.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
    db.delete(report)
    db.commit()
    return {"deleted": True, "id": report_id}
