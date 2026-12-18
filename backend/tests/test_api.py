import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
import docx
import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

# Ensure backend root is on sys.path and DATABASE_URL is defined before importing app
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_placeholder.db")

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models import User
from app.utils.rate_limit import rate_limiter


def build_minimal_pdf(pages_text: list[str]) -> bytes:
    """Construct a valid multi-page PDF with real extractable text streams for pypdf."""
    objects: list[bytes] = []

    # 1: Catalog, 2: Pages, 3: Helvetica Font
    page_obj_ids = []
    next_id = 4
    for _ in pages_text:
        page_obj_ids.append(next_id)
        next_id += 2  # page + content stream

    kids_refs = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{kids_refs}] /Count {len(pages_text)} >>\nendobj\n".encode()
    )
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )

    for idx, text in enumerate(pages_text):
        page_id = page_obj_ids[idx]
        stream_id = page_id + 1
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_data = f"BT\n/F1 12 Tf\n72 720 Td\n({escaped}) Tj\nET\n".encode()
        objects.append(
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>\nendobj\n".encode()
        )
        objects.append(
            f"{stream_id} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode()
            + stream_data
            + b"endstream\nendobj\n"
        )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def build_minimal_docx(sections: list[tuple[str, str]]) -> bytes:
    """Construct a real DOCX file in memory using python-docx."""
    document = docx.Document()
    for heading, body in sections:
        document.add_heading(heading, level=1)
        document.add_paragraph(body)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _keyword_vector(text: str, dim: int = 1536) -> list[float]:
    """Deterministic unit-norm test vector capturing semantic topic overlap."""
    lower = text.lower()
    vec = [0.0] * dim
    topics = [
        ("quantum", 0),
        ("encryption", 1),
        ("lattice", 2),
        ("fastapi", 3),
        ("postgres", 4),
        ("pgvector", 5),
        ("budget", 6),
        ("revenue", 7),
        ("roadmap", 8),
        ("onboarding", 9),
    ]
    for word, idx in topics:
        if word in lower:
            vec[idx] += 1.0
    if sum(vec) == 0.0:
        vec[10] = 1.0
    norm = sum(x * x for x in vec) ** 0.5
    return [x / norm for x in vec]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    test_db_path = tmp_path / "test_knowly.db"
    test_upload_dir = tmp_path / "uploads"

    test_upload_dir.mkdir(parents=True, exist_ok=True)

    test_engine = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False},
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    rate_limiter.reset()
    monkeypatch.setattr(settings, "upload_dir", str(test_upload_dir))
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_auth_per_min", 20)
    monkeypatch.setattr(settings, "rate_limit_ai_per_min", 30)
    monkeypatch.setattr(settings, "rate_limit_default_per_min", 120)
    monkeypatch.setattr("app.main.engine", test_engine)
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client, test_upload_dir, TestingSessionLocal, monkeypatch

    app.dependency_overrides.clear()
    rate_limiter.reset()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def _register_and_headers(
    test_client: TestClient,
    full_name: str = "Alice Researcher",
    email: str = "alice@example.com",
    password: str = "Password123",
) -> tuple[dict[str, str], dict]:
    res = test_client.post(
        "/api/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]


def _patch_ai_providers(monkeypatch):
    async def fake_embeddings(texts: list[str]) -> list[list[float]]:
        return [_keyword_vector(t) for t in texts]

    captured_calls: list[dict] = []

    async def fake_completion(messages, temperature=0.2, json_mode=False):
        captured_calls.append(
            {"messages": messages, "temperature": temperature, "json_mode": json_mode}
        )
        if json_mode:
            payload = {
                "summary_text": "Structured summary generated from document content.",
                "key_points": [
                    "Point 1: Covers core architecture.",
                    "Point 2: Defines key security controls.",
                ],
                "important_definitions": [
                    {
                        "term": "pgvector",
                        "definition": "PostgreSQL extension for vector similarity search.",
                    }
                ],
                "chapter_summaries": [
                    {
                        "chapter": "Section 1",
                        "summary": "Introduces the document goals and components.",
                    }
                ],
            }
            return json.dumps(payload), "test-llm-model"

        last_user = messages[-1]["content"]
        return (
            f"Based on your uploaded sources: {last_user[:80]} [cited from retrieved context].",
            "test-llm-model",
        )

    monkeypatch.setattr("app.services.document_processor.generate_embeddings", fake_embeddings)
    monkeypatch.setattr("app.services.rag_service.generate_embeddings", fake_embeddings)
    monkeypatch.setattr("app.services.rag_service.generate_chat_completion", fake_completion)
    monkeypatch.setattr("app.services.summarizer_service.generate_chat_completion", fake_completion)
    return captured_calls


# -------------------- Health & Swagger --------------------


def test_health_endpoint_connected_and_disconnected(client, monkeypatch):
    test_client, _, _, _ = client
    monkeypatch.setattr("app.routers.health.check_db_connection", lambda: (True, None))
    res = test_client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["database"] == "connected"

    monkeypatch.setattr(
        "app.routers.health.check_db_connection", lambda: (False, "OperationalError")
    )
    res_down = test_client.get("/api/health")
    assert res_down.status_code == 503
    assert res_down.json()["database"] == "disconnected"


def test_swagger_openapi_schema_and_cors(client):
    test_client, _, _, _ = client
    root_res = test_client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["docs"] == "/docs"

    docs_res = test_client.get("/docs")
    assert docs_res.status_code == 200

    schema_res = test_client.get("/openapi.json")
    assert schema_res.status_code == 200
    paths = schema_res.json()["paths"]
    for expected_path in (
        "/api/auth/register",
        "/api/documents/upload",
        "/api/chat",
        "/api/summaries",
        "/api/history/conversations",
        "/api/dashboard/overview",
        "/api/search",
    ):
        assert expected_path in paths

    for origin in (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://knowly-ai-fu4e.vercel.app",
    ):
        cors_res = test_client.options(
            "/api/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert cors_res.status_code == 200
        assert cors_res.headers.get("access-control-allow-origin") == origin
        assert cors_res.headers.get("access-control-allow-credentials") == "true"

    blocked_cors = test_client.options(
        "/api/auth/login",
        headers={
            "Origin": "https://disallowed.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert blocked_cors.status_code == 400
    assert "access-control-allow-origin" not in blocked_cors.headers


# -------------------- Authentication --------------------


def test_auth_lifecycle_and_security(client, monkeypatch):
    test_client, _, SessionLocal, _ = client
    from types import SimpleNamespace

    async def fake_agent_completion(**_kwargs):
        return SimpleNamespace(
            content="Authenticated agent result.",
            model="test-model",
            provider="test-provider",
            fallback_used=False,
        )

    monkeypatch.setattr(
        "app.services.agent_service.generate_chat_completion_with_metadata",
        fake_agent_completion,
    )

    headers, user = _register_and_headers(
        test_client, full_name="Jane Doe", email="Jane.Doe@example.com"
    )
    assert user["email"] == "jane.doe@example.com"

    with SessionLocal() as db:
        db_user = db.query(User).filter(User.email == "jane.doe@example.com").first()
        assert db_user is not None
        assert db_user.hashed_password != "Password123"
        assert db_user.hashed_password.startswith("$argon2")

    dup = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Jane Dup",
            "email": "JANE.DOE@EXAMPLE.COM",
            "password": "Password123",
        },
    )
    assert dup.status_code == 409

    bad_pw = test_client.post(
        "/api/auth/register",
        json={"full_name": "Jane", "email": "x@example.com", "password": "weak"},
    )
    assert bad_pw.status_code == 422
    assert bad_pw.json()["error_code"] == "VALIDATION_ERROR"

    login_ok = test_client.post(
        "/api/auth/login",
        json={"email": "jane.doe@example.com", "password": "Password123", "remember_me": True},
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["expires_in"] == settings.jwt_remember_expire_minutes * 60

    agent_payload = {
        "agent_type": "coding",
        "goal": "Create a secure rate limiter design",
    }
    assert test_client.post("/api/agents/run", json=agent_payload).status_code == 401

    login_token = login_ok.json()["access_token"]
    agent_headers = {"Authorization": f"Bearer {login_token}"}
    agent_res = test_client.post(
        "/api/agents/run",
        headers=agent_headers,
        json=agent_payload,
    )
    assert agent_res.status_code == 200, agent_res.text
    assert agent_res.json()["status"] == "completed"
    assert agent_res.json()["result_text"] == "Authenticated agent result."
    task_res = test_client.get(
        f"/api/agents/tasks/{agent_res.json()['id']}",
        headers=agent_headers,
    )
    assert task_res.status_code == 200
    assert task_res.json()["status"] == "completed"

    login_bad = test_client.post(
        "/api/auth/login",
        json={"email": "jane.doe@example.com", "password": "WrongPassword1"},
    )
    assert login_bad.status_code == 401

    expired_token = jwt.encode(
        {
            "sub": user["id"],
            "email": user["email"],
            "jti": "expired-jti",
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=1)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    exp_res = test_client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert exp_res.status_code == 401

    logout_res = test_client.post("/api/auth/logout", headers=headers)
    assert logout_res.status_code == 200
    assert test_client.get("/api/auth/me", headers=headers).status_code == 401


# -------------------- Document Processing & Ownership --------------------


def test_upload_process_pdf_docx_txt_and_delete(client):
    test_client, upload_dir, _, monkeypatch = client
    _patch_ai_providers(monkeypatch)
    headers, _ = _register_and_headers(test_client)

    # Unauthenticated access must fail
    assert test_client.get("/api/documents").status_code == 401

    # 1. Upload 2-page PDF
    pdf_bytes = build_minimal_pdf(
        [
            "Quantum encryption uses lattice mathematics for post-quantum security.",
            "Page two describes FastAPI and pgvector architecture.",
        ]
    )
    pdf_res = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("quantum_brief.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"category": "Security"},
    )
    assert pdf_res.status_code == 201, pdf_res.text
    pdf_doc = pdf_res.json()
    assert pdf_doc["file_type"] == "PDF"
    assert pdf_doc["page_count"] == 2
    assert pdf_doc["chunk_count"] >= 2
    assert pdf_doc["processing_status"] == "completed"
    assert (upload_dir / pdf_doc["stored_filename"]).exists()

    # Check extracted chunks & page numbers
    chunks_res = test_client.get(
        f"/api/documents/{pdf_doc['id']}/chunks", headers=headers
    )
    assert chunks_res.status_code == 200
    chunks = chunks_res.json()["chunks"]
    assert [c["page_number"] for c in chunks] == [1, 2]

    # 2. Upload DOCX
    docx_bytes = build_minimal_docx(
        [
            ("Architecture Overview", "Knowly AI uses PostgreSQL and pgvector storage."),
            ("Roadmap", "Q4 roadmap focuses on enterprise search."),
        ]
    )
    docx_res = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={
            "file": (
                "architecture.docx",
                io.BytesIO(docx_bytes),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_res.status_code == 201, docx_res.text
    assert docx_res.json()["processing_status"] == "completed"
    assert docx_res.json()["chunk_count"] >= 1

    # 3. Upload TXT
    txt_res = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                io.BytesIO(b"# Budget Notes\nAnnual revenue grew 40 percent."),
                "text/plain",
            )
        },
    )
    assert txt_res.status_code == 201
    txt_doc = txt_res.json()
    assert txt_doc["processing_status"] == "completed"

    # Filter by file_type and search
    only_pdf = test_client.get("/api/documents?file_type=PDF", headers=headers)
    assert only_pdf.status_code == 200
    assert only_pdf.json()["total"] == 1

    # Delete PDF and verify file + chunks removed
    del_res = test_client.delete(f"/api/documents/{pdf_doc['id']}", headers=headers)
    assert del_res.status_code == 200
    assert not (upload_dir / pdf_doc["stored_filename"]).exists()
    assert test_client.get(f"/api/documents/{pdf_doc['id']}", headers=headers).status_code == 404


def test_corrupted_and_unsupported_uploads_rejected(client):
    test_client, _, _, monkeypatch = client
    _patch_ai_providers(monkeypatch)
    headers, _ = _register_and_headers(test_client)

    bad_ext = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    empty_txt = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
    )
    assert empty_txt.status_code == 400

    corrupt_pdf = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("broken.pdf", io.BytesIO(b"%PDF-1.4\ncorrupted-bytes"), "application/pdf")},
    )
    assert corrupt_pdf.status_code == 400

    corrupt_docx = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={
            "file": (
                "broken.docx",
                io.BytesIO(b"PK\x03\x04not-a-valid-docx"),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert corrupt_docx.status_code == 400


# -------------------- RAG Chat & Grounding --------------------


def test_empty_conversations_are_saved_independently(client):
    test_client, _, _, _ = client
    headers, _ = _register_and_headers(test_client)

    first = test_client.post(
        "/api/history/conversations",
        headers=headers,
        json={"title": "Research thread"},
    )
    second = test_client.post(
        "/api/history/conversations",
        headers=headers,
        json={"title": "Planning thread"},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    first_id = first.json()["id"]
    second_id = second.json()["id"]
    assert first_id != second_id

    listed = test_client.get("/api/history/conversations", headers=headers)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()["conversations"]} >= {
        first_id,
        second_id,
    }

    first_detail = test_client.get(
        f"/api/history/conversations/{first_id}", headers=headers
    )
    assert first_detail.status_code == 200
    assert first_detail.json()["title"] == "Research thread"
    assert first_detail.json()["messages"] == []


def test_rag_chat_citations_followup_and_unavailable_info(client):
    test_client, _, _, monkeypatch = client
    llm_calls = _patch_ai_providers(monkeypatch)
    headers, _ = _register_and_headers(test_client)

    # Asking before any documents exist gives grounded unavailable response
    no_docs_chat = test_client.post(
        "/api/chat",
        headers=headers,
        json={"question": "What is quantum encryption?"},
    )
    assert no_docs_chat.status_code == 200
    assert no_docs_chat.json()["assistant_message"]["sources"] == []
    assert "could not find any processed document" in no_docs_chat.json()["assistant_message"]["content"].lower()

    # Upload 2-page PDF
    pdf_bytes = build_minimal_pdf(
        [
            "Quantum encryption relies on lattice cryptography.",
            "FastAPI and pgvector power document indexing.",
        ]
    )
    up = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("security_paper.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    doc_id = up.json()["id"]

    # Relevant question retrieves chunk with page citation
    chat_res = test_client.post(
        "/api/chat",
        headers=headers,
        json={"question": "How does quantum encryption work?", "document_id": doc_id},
    )
    assert chat_res.status_code == 200, chat_res.text
    body = chat_res.json()
    conv_id = body["conversation_id"]
    sources = body["assistant_message"]["sources"]
    assert len(sources) >= 1
    assert sources[0]["document_name"] == "security_paper.pdf"
    assert sources[0]["page_number"] == 1

    # Follow-up question in the same conversation passes previous turns as context
    followup_res = test_client.post(
        "/api/chat",
        headers=headers,
        json={
            "question": "Which database handles pgvector indexing?",
            "conversation_id": conv_id,
        },
    )
    assert followup_res.status_code == 200
    last_llm_messages = llm_calls[-1]["messages"]
    assert any(m["role"] == "user" and "quantum encryption" in m["content"].lower() for m in last_llm_messages)

    # Unrelated question in a NEW conversation (no history) must not hallucinate
    unrelated = test_client.post(
        "/api/chat",
        headers=headers,
        json={"question": "What is the recipe for chocolate cake?", "document_id": doc_id},
    )
    assert unrelated.status_code == 200
    assert unrelated.json()["assistant_message"]["sources"] == []
    assert "not found in your uploaded documents" in unrelated.json()["assistant_message"]["content"].lower()

    # Follow-up clarification inside existing conversation uses contextualized retrieval from prior turns
    clarify = test_client.post(
        "/api/chat",
        headers=headers,
        json={
            "question": "Can you rephrase your earlier answer briefly?",
            "conversation_id": conv_id,
        },
    )
    assert clarify.status_code == 200
    assert len(clarify.json()["assistant_message"]["sources"]) >= 1
    assert clarify.json()["conversation_id"] == conv_id

    # Reopen conversation via /api/history/conversations/{id} and verify all 6 messages persisted
    reopened = test_client.get(
        f"/api/history/conversations/{conv_id}", headers=headers
    )
    assert reopened.status_code == 200
    assert len(reopened.json()["messages"]) == 6

    # Regenerate last assistant response replaces trailing assistant message in-place
    regen = test_client.post(
        "/api/chat/regenerate",
        headers=headers,
        json={"conversation_id": conv_id},
    )
    assert regen.status_code == 200
    assert len(test_client.get(f"/api/history/conversations/{conv_id}", headers=headers).json()["messages"]) == 6

    # Clear conversation removes messages while keeping the thread
    cleared = test_client.post(
        f"/api/history/conversations/{conv_id}/clear", headers=headers
    )
    assert cleared.status_code == 200
    assert cleared.json()["messages"] == []


def test_conversation_memory_isolation_across_users(client):
    test_client, _, _, monkeypatch = client
    _patch_ai_providers(monkeypatch)

    headers_a, _ = _register_and_headers(test_client, "Alice", "alice_chat@example.com")
    headers_b, _ = _register_and_headers(test_client, "Bob", "bob_chat@example.com")

    up = test_client.post(
        "/api/documents/upload",
        headers=headers_a,
        files={"file": ("alice_notes.txt", io.BytesIO(b"FastAPI and pgvector architecture."), "text/plain")},
    )
    assert up.status_code == 201

    chat_a = test_client.post(
        "/api/chat",
        headers=headers_a,
        json={"question": "What does FastAPI do?"},
    )
    assert chat_a.status_code == 200
    conv_id = chat_a.json()["conversation_id"]

    # User B must be blocked from continuing, regenerating, or clearing User A's conversation
    assert (
        test_client.post(
            "/api/chat",
            headers=headers_b,
            json={"question": "Hijack?", "conversation_id": conv_id},
        ).status_code
        == 403
    )
    assert (
        test_client.post(
            "/api/chat/regenerate",
            headers=headers_b,
            json={"conversation_id": conv_id},
        ).status_code
        == 403
    )
    assert (
        test_client.post(
            f"/api/history/conversations/{conv_id}/clear",
            headers=headers_b,
        ).status_code
        == 403
    )


def test_ai_provider_unconfigured_returns_503(client):
    test_client, _, _, monkeypatch = client
    headers, _ = _register_and_headers(test_client)

    # Allow upload with patched embeddings first, then clear LLM key for chat/summary
    _patch_ai_providers(monkeypatch)
    up = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("doc.txt", io.BytesIO(b"FastAPI guide"), "text/plain")},
    )
    doc_id = up.json()["id"]

    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "ai_fallback_enabled", False)
    # Restore real generate_chat_completion so missing key is detected
    from app.services import ai_provider

    monkeypatch.setattr("app.services.rag_service.generate_chat_completion", ai_provider.generate_chat_completion)
    monkeypatch.setattr("app.services.summarizer_service.generate_chat_completion", ai_provider.generate_chat_completion)

    sum_res = test_client.post(
        "/api/summaries",
        headers=headers,
        json={"document_id": doc_id, "summary_type": "short"},
    )
    assert sum_res.status_code == 503


# -------------------- Summaries, History, Search, Dashboard, Isolation --------------------


def test_summaries_history_search_dashboard_and_user_isolation(client):
    test_client, _, _, monkeypatch = client
    _patch_ai_providers(monkeypatch)

    headers_a, _ = _register_and_headers(
        test_client, full_name="User A", email="usera@example.com"
    )
    headers_b, _ = _register_and_headers(
        test_client, full_name="User B", email="userb@example.com"
    )

    # User A uploads a document
    up = test_client.post(
        "/api/documents/upload",
        headers=headers_a,
        files={
            "file": (
                "roadmap_2026.txt",
                io.BytesIO(b"# Q4 Roadmap\nOnboarding and pgvector budget goals."),
                "text/plain",
            )
        },
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # User B cannot access, summarize, search, or delete User A's document
    assert test_client.get("/api/documents", headers=headers_b).json()["total"] == 0
    assert test_client.get(f"/api/documents/{doc_id}", headers=headers_b).status_code == 403
    assert test_client.delete(f"/api/documents/{doc_id}", headers=headers_b).status_code == 403
    assert (
        test_client.post(
            "/api/summaries",
            headers=headers_b,
            json={"document_id": doc_id, "summary_type": "short"},
        ).status_code
        == 403
    )

    # User A generates & caches summary, then regenerates
    sum_create = test_client.post(
        "/api/summaries",
        headers=headers_a,
        json={"document_id": doc_id, "summary_type": "detailed", "regenerate": False},
    )
    assert sum_create.status_code == 201
    s_body = sum_create.json()
    assert s_body["from_cache"] is False
    assert len(s_body["key_points"]) == 2
    assert len(s_body["important_definitions"]) == 1
    assert len(s_body["chapter_summaries"]) == 1

    sum_cached = test_client.post(
        "/api/summaries",
        headers=headers_a,
        json={"document_id": doc_id, "summary_type": "detailed", "regenerate": False},
    )
    assert sum_cached.json()["from_cache"] is True

    sum_regen = test_client.post(
        "/api/summaries",
        headers=headers_a,
        json={"document_id": doc_id, "summary_type": "detailed", "regenerate": True},
    )
    assert sum_regen.json()["from_cache"] is False

    # User A asks a chat question -> creates conversation & messages
    chat_res = test_client.post(
        "/api/chat",
        headers=headers_a,
        json={"question": "What are the onboarding goals?", "document_id": doc_id},
    )
    assert chat_res.status_code == 200
    conv_id = chat_res.json()["conversation_id"]

    # User B cannot read, rename, or delete User A's conversation
    assert test_client.get(f"/api/history/conversations/{conv_id}", headers=headers_b).status_code == 403
    assert (
        test_client.patch(
            f"/api/history/conversations/{conv_id}",
            headers=headers_b,
            json={"title": "Hijacked"},
        ).status_code
        == 403
    )
    assert test_client.delete(f"/api/history/conversations/{conv_id}", headers=headers_b).status_code == 403

    # User A renames & stars conversation
    rename_res = test_client.patch(
        f"/api/history/conversations/{conv_id}",
        headers=headers_a,
        json={"title": "Q4 Onboarding Discussion", "starred": True},
    )
    assert rename_res.status_code == 200
    assert rename_res.json()["title"] == "Q4 Onboarding Discussion"
    assert rename_res.json()["starred"] is True

    # Search by filename and content (User A sees hits, User B sees 0)
    search_a = test_client.get("/api/search?q=onboarding&file_type=TXT", headers=headers_a)
    assert search_a.status_code == 200
    assert search_a.json()["total"] >= 1
    assert test_client.get("/api/search?q=onboarding", headers=headers_b).json()["total"] == 0

    # Dashboard real DB analytics for User A vs User B
    dash_a = test_client.get("/api/dashboard/overview", headers=headers_a)
    assert dash_a.status_code == 200
    da = dash_a.json()
    assert da["total_documents"] == 1
    assert da["questions_asked"] == 1
    assert da["summaries_generated"] == 1
    assert da["storage_used_bytes"] > 0
    assert len(da["recent_documents"]) == 1
    assert len(da["recent_activity"]) >= 3

    act_res = test_client.get("/api/dashboard/activity?action_type=upload", headers=headers_a)
    assert act_res.status_code == 200
    assert act_res.json()["total"] >= 1

    status_res = test_client.get("/api/chat/status", headers=headers_a)
    assert status_res.status_code == 200
    assert "llm_configured" in status_res.json()
    assert "llm_api_key" not in status_res.json()

    dash_b = test_client.get("/api/dashboard/overview", headers=headers_b).json()
    assert dash_b["total_documents"] == 0
    assert dash_b["questions_asked"] == 0
    assert dash_b["summaries_generated"] == 0

    # Delete conversation and summary cleanly
    assert test_client.delete(f"/api/history/conversations/{conv_id}", headers=headers_a).status_code == 200
    assert test_client.delete(f"/api/summaries/{s_body['id']}", headers=headers_a).status_code == 200


def test_rate_limiting_returns_429(client, monkeypatch):
    test_client, _, _, _ = client
    monkeypatch.setattr(settings, "rate_limit_auth_per_min", 2)

    test_client.post("/api/auth/forgot-password", json={"email": "a@example.com"})
    test_client.post("/api/auth/forgot-password", json={"email": "b@example.com"})
    third = test_client.post("/api/auth/forgot-password", json={"email": "c@example.com"})
    assert third.status_code == 429
    assert "Retry-After" in third.headers


def test_alembic_upgrade_and_downgrade_migrations(tmp_path, monkeypatch):
    mig_db_path = tmp_path / "alembic_mig.db"
    db_url = f"sqlite:///{mig_db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    alembic_cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))

    alembic_command.upgrade(alembic_cfg, "head")
    mig_engine = create_engine(db_url)
    tables_after_upgrade = set(inspect(mig_engine).get_table_names())
    assert {
        "users",
        "revoked_tokens",
        "documents",
        "document_chunks",
        "conversations",
        "messages",
        "summaries",
        "activity_logs",
        "prompt_templates",
        "user_memories",
        "research_reports",
        "agent_tasks",
        "subscriptions",
        "token_usage_logs",
        "system_error_logs",
        "alembic_version",
    }.issubset(tables_after_upgrade)

    alembic_command.downgrade(alembic_cfg, "base")
    tables_after_downgrade = set(inspect(mig_engine).get_table_names())
    assert "users" not in tables_after_downgrade
    assert "documents" not in tables_after_downgrade
    assert "prompt_templates" not in tables_after_downgrade
    assert "agent_tasks" not in tables_after_downgrade
    mig_engine.dispose()


def test_upload_without_embedding_key_still_extracts_chunks(client):
    test_client, _, _, monkeypatch = client
    headers, _ = _register_and_headers(test_client)
    monkeypatch.setattr(settings, "embedding_api_key", "")
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "ai_fallback_enabled", False)

    up = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={
            "file": (
                "phase1_notes.txt",
                io.BytesIO(b"# Phase 1\nDatabase foundation works without external AI keys."),
                "text/plain",
            )
        },
    )
    assert up.status_code == 201, up.text
    doc = up.json()
    assert doc["processing_status"] == "completed"
    assert doc["chunk_count"] >= 1
    assert doc["word_count"] > 0

    chunks = test_client.get(f"/api/documents/{doc['id']}/chunks", headers=headers)
    assert chunks.status_code == 200
    assert "Database foundation" in chunks.json()["chunks"][0]["content"]


@pytest.mark.anyio
async def test_ai_provider_protocols_openai_gemini_ollama(monkeypatch):
    from app.services import ai_provider

    captured_requests: list[tuple[str, str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else {}
        captured_requests.append((request.method, str(request.url), body))
        url_str = str(request.url)

        if url_str.endswith("/embeddings"):
            return httpx.Response(
                200,
                json={"data": [{"index": 0, "embedding": [0.5, 0.25, 0.0]}]},
            )
        if url_str.endswith("/chat/completions"):
            return httpx.Response(
                200,
                json={
                    "model": "gpt-4o-mini",
                    "choices": [{"message": {"content": "OpenAI response"}}],
                },
            )
        if ":embedContent" in url_str:
            return httpx.Response(
                200,
                json={"embedding": {"values": [0.1, 0.2, 0.3]}},
            )
        if ":generateContent" in url_str:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": "Gemini response"}]}}
                    ]
                },
            )
        if url_str.endswith("/api/embed"):
            return httpx.Response(
                200,
                json={"embeddings": [[0.9, 0.1, 0.0]]},
            )
        if url_str.endswith("/api/chat"):
            return httpx.Response(
                200,
                json={"model": "llama3.1", "message": {"content": "Ollama response"}},
            )
        return httpx.Response(500, text="Unexpected URL")

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(ai_provider.httpx, "AsyncClient", patched_client)
    monkeypatch.setattr(settings, "embedding_dimensions", 4)

    # 1. OpenAI
    monkeypatch.setattr(settings, "embedding_provider", "openai")
    monkeypatch.setattr(settings, "embedding_api_key", "test-openai-key")
    monkeypatch.setattr(settings, "embedding_base_url", "https://api.openai.com/v1")
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_api_key", "test-openai-key")
    monkeypatch.setattr(settings, "llm_base_url", "https://api.openai.com/v1")

    emb_openai = await ai_provider.generate_embeddings(["hello"])
    assert len(emb_openai[0]) == 4
    ans_openai, model_openai = await ai_provider.generate_chat_completion(
        [{"role": "user", "content": "hi"}], json_mode=True
    )
    assert ans_openai == "OpenAI response"
    assert model_openai == "gpt-4o-mini"

    # 2. Gemini
    monkeypatch.setattr(settings, "embedding_provider", "gemini")
    monkeypatch.setattr(settings, "embedding_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "llm_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "llm_model", "gemini-2.5-flash")

    emb_gemini = await ai_provider.generate_embeddings(["hello"])
    assert len(emb_gemini[0]) == 4
    ans_gemini, model_gemini = await ai_provider.generate_chat_completion(
        [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
    )
    assert ans_gemini == "Gemini response"
    assert model_gemini == "gemini-2.5-flash"

    # 3. Ollama
    monkeypatch.setattr(settings, "embedding_provider", "ollama")
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "llm_model", "llama3.1")

    emb_ollama = await ai_provider.generate_embeddings(["hello"])
    assert len(emb_ollama[0]) == 4
    ans_ollama, model_ollama = await ai_provider.generate_chat_completion(
        [{"role": "user", "content": "hi"}]
    )
    assert ans_ollama == "Ollama response"
    assert model_ollama == "llama3.1"
    assert len(captured_requests) == 6


# -------------------- Phase 1 Enhanced AI Capabilities --------------------


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_line = "{}"
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        events.append((event_name, json.loads(data_line)))
    return events


def test_model_catalog_selection_fallback_and_streaming_chat(client):
    test_client, _, _, monkeypatch = client
    from app.services import ai_provider

    async def fake_embeddings(texts: list[str]) -> list[list[float]]:
        return [_keyword_vector(t) for t in texts]

    monkeypatch.setattr("app.services.document_processor.generate_embeddings", fake_embeddings)
    monkeypatch.setattr("app.services.rag_service.generate_embeddings", fake_embeddings)

    # Configure primary OpenAI + secondary Gemini key & fallback
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_model", "gpt-4o-mini")
    monkeypatch.setattr(settings, "llm_api_key", "sk-test-openai")
    monkeypatch.setattr(settings, "gemini_api_key", "AIza-test-gemini")
    monkeypatch.setattr(settings, "ai_fallback_enabled", True)
    monkeypatch.setattr(settings, "ai_fallback_provider", "gemini")
    monkeypatch.setattr(settings, "ai_fallback_model", "gemini-2.5-flash")

    headers, _ = _register_and_headers(test_client)
    up = test_client.post(
        "/api/documents/upload",
        headers=headers,
        files={
            "file": (
                "lattice_notes.txt",
                io.BytesIO(b"Post-quantum lattice encryption uses Ring-LWE keys."),
                "text/plain",
            )
        },
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # 1. Model catalog endpoint lists multiple providers & fallback config
    models_res = test_client.get("/api/chat/models", headers=headers)
    assert models_res.status_code == 200
    catalog = models_res.json()
    assert catalog["default_provider"] == "openai"
    assert catalog["default_model"] == "gpt-4o-mini"
    assert catalog["fallback_provider"] == "gemini"
    providers_present = {m["provider"] for m in catalog["models"]}
    assert {"openai", "gemini", "ollama"}.issubset(providers_present)

    # Invalid runtime model selection rejected cleanly
    bad_sel = test_client.post(
        "/api/chat",
        headers=headers,
        json={"question": "What is lattice?", "document_id": doc_id, "provider": "invalid_ai"},
    )
    assert bad_sel.status_code == 400

    # 2. Mock HTTP transport for OpenAI (returns 500 -> triggers Gemini fallback), Gemini, and SSE streaming
    def transport_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        body = json.loads(request.content.decode()) if request.content else {}

        # Simulate OpenAI outage on gpt-4o-mini so fallback mechanism activates
        if url.endswith("/chat/completions") and body.get("model") == "gpt-4o-mini" and not body.get("stream"):
            return httpx.Response(500, text="OpenAI temporary outage")

        if url.endswith("/chat/completions") and body.get("stream"):
            sse_body = (
                'data: {"choices":[{"delta":{"content":"Streamed "}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"answer [lattice_notes.txt, Page 1]."}}]}\n\n'
                "data: [DONE]\n\n"
            ).encode("utf-8")
            return httpx.Response(200, content=sse_body, headers={"Content-Type": "text/event-stream"})

        if url.endswith("/chat/completions"):
            return httpx.Response(
                200,
                json={
                    "model": body.get("model", "gpt-4o"),
                    "choices": [{"message": {"content": "OpenAI direct reply [lattice_notes.txt, Page 1]."}}],
                },
            )

        if ":streamGenerateContent" in url:
            sse_body = (
                'data: {"candidates":[{"content":{"parts":[{"text":"Gemini streamed "}]}}]}\n\n'
                'data: {"candidates":[{"content":{"parts":[{"text":"reply."}]}}]}\n\n'
            ).encode("utf-8")
            return httpx.Response(200, content=sse_body, headers={"Content-Type": "text/event-stream"})

        if ":generateContent" in url:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": "Gemini fallback answer [lattice_notes.txt, Page 1]."}]}}
                    ]
                },
            )
        return httpx.Response(500, text="Unhandled mock URL")

    real_async_client = httpx.AsyncClient
    transport = httpx.MockTransport(transport_handler)
    monkeypatch.setattr(
        ai_provider.httpx,
        "AsyncClient",
        lambda *args, **kwargs: real_async_client(*args, **{**kwargs, "transport": transport}),
    )

    # Primary gpt-4o-mini fails -> automatic fallback to gemini-2.5-flash succeeds
    fb_res = test_client.post(
        "/api/chat",
        headers=headers,
        json={"question": "Explain quantum lattice encryption", "document_id": doc_id},
    )
    assert fb_res.status_code == 200, fb_res.text
    fb_data = fb_res.json()
    assert fb_data["fallback_used"] is True
    assert fb_data["provider_used"] == "gemini"
    assert fb_data["assistant_message"]["model_used"] == "gemini-2.5-flash"
    conv_id = fb_data["conversation_id"]

    # Runtime model override + prompt preset regeneration
    regen_res = test_client.post(
        "/api/chat/regenerate",
        headers=headers,
        json={
            "conversation_id": conv_id,
            "provider": "openai",
            "model": "gpt-4o",
            "prompt_id": "concise_executive",
            "temperature": 0.1,
        },
    )
    assert regen_res.status_code == 200, regen_res.text
    regen_data = regen_res.json()
    assert regen_data["provider_used"] == "openai"
    assert regen_data["assistant_message"]["model_used"] == "gpt-4o"
    assert regen_data["prompt_used"] == "concise_executive"
    assert regen_data["fallback_used"] is False

    # 3. Streaming chat endpoint + SSE regeneration endpoint
    stream_res = test_client.post(
        "/api/chat/stream",
        headers=headers,
        json={
            "conversation_id": conv_id,
            "question": "Summarize lattice keys",
            "provider": "openai",
            "model": "gpt-4o",
        },
    )
    assert stream_res.status_code == 200
    events = _parse_sse_events(stream_res.text)
    event_names = [name for name, _ in events]
    assert "meta" in event_names and "delta" in event_names and "done" in event_names
    done_payload = dict(events)["done"]
    assert done_payload["assistant_message"]["content"] == "Streamed answer [lattice_notes.txt, Page 1]."
    assert done_payload["provider_used"] == "openai"

    regen_stream = test_client.post(
        "/api/chat/regenerate/stream",
        headers=headers,
        json={
            "conversation_id": conv_id,
            "provider": "gemini",
            "model": "gemini-2.5-flash",
        },
    )
    assert regen_stream.status_code == 200
    regen_events = dict(_parse_sse_events(regen_stream.text))
    assert regen_events["done"]["assistant_message"]["content"] == "Gemini streamed reply."
    assert regen_events["done"]["provider_used"] == "gemini"


def test_prompt_management_context_window_and_extractive_fallback(client):
    test_client, _, _, monkeypatch = client
    _patch_ai_providers(monkeypatch)

    headers_a, _ = _register_and_headers(test_client, full_name="Owner A", email="ownera@example.com")
    headers_b, _ = _register_and_headers(test_client, full_name="Other B", email="otherb@example.com")

    # 1. List built-in prompt presets
    list_res = test_client.get("/api/prompts", headers=headers_a)
    assert list_res.status_code == 200
    preset_ids = {p["id"] for p in list_res.json()["prompts"]}
    assert {"default_rag", "concise_executive", "deep_analyst", "study_tutor", "code_architect"}.issubset(preset_ids)

    # 2. Create, update, isolate, and apply custom prompt template
    create_res = test_client.post(
        "/api/prompts",
        headers=headers_a,
        json={
            "name": "Security Auditor",
            "description": "Checks controls strictly.",
            "system_prompt": "Always evaluate security controls and list risks explicitly.",
            "temperature": 0.1,
            "is_default": True,
        },
    )
    assert create_res.status_code == 201
    prompt_id = create_res.json()["id"]

    # Other user cannot update or delete Owner A's prompt template
    assert (
        test_client.patch(
            f"/api/prompts/{prompt_id}",
            headers=headers_b,
            json={"name": "Hijacked"},
        ).status_code
        == 403
    )
    assert test_client.delete(f"/api/prompts/{prompt_id}", headers=headers_b).status_code == 403

    # Upload doc & ask using custom prompt + multi-turn context window inspection
    up = test_client.post(
        "/api/documents/upload",
        headers=headers_a,
        files={
            "file": (
                "fastapi_security.txt",
                io.BytesIO(b"FastAPI uses Argon2 hashing and JWT Bearer tokens."),
                "text/plain",
            )
        },
    )
    doc_id = up.json()["id"]

    conv_id = None
    for idx in range(4):
        chat_res = test_client.post(
            "/api/chat",
            headers=headers_a,
            json={
                "question": f"Turn {idx}: tell me about fastapi security",
                "document_id": doc_id,
                "conversation_id": conv_id,
                "prompt_id": prompt_id,
            },
        )
        assert chat_res.status_code == 200
        assert chat_res.json()["prompt_used"] == "Security Auditor"
        conv_id = chat_res.json()["conversation_id"]

    # Inspect conversation context window with tight limit to trigger summary prefix & drop metrics
    ctx_res = test_client.get(
        f"/api/chat/conversations/{conv_id}/context?max_history_messages=2",
        headers=headers_a,
    )
    assert ctx_res.status_code == 200
    ctx_data = ctx_res.json()
    assert ctx_data["total_messages"] == 8
    assert ctx_data["included_messages"] == 2
    assert ctx_data["dropped_messages"] == 6
    assert ctx_data["has_summary_prefix"] is True
    assert ctx_data["estimated_tokens"] > 0

    # Delete custom prompt cleanly (cannot delete built-in preset)
    assert test_client.delete("/api/prompts/default_rag", headers=headers_a).status_code == 400
    del_res = test_client.delete(f"/api/prompts/{prompt_id}", headers=headers_a)
    assert del_res.status_code == 200 and del_res.json()["deleted"] is True

    # 3. Extractive local fallback when all external LLMs are unconfigured/unreachable
    from app.services import ai_provider

    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "ai_fallback_enabled", False)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr("app.services.rag_service.generate_chat_completion", ai_provider.generate_chat_completion)

    ext_res = test_client.post(
        "/api/chat",
        headers=headers_a,
        json={
            "question": "How does FastAPI hash passwords?",
            "document_id": doc_id,
            "allow_extractive_fallback": True,
        },
    )
    assert ext_res.status_code == 200, ext_res.text
    ext_data = ext_res.json()
    assert ext_data["fallback_used"] is True
    assert ext_data["provider_used"] == "local-extractive"
    assert "Argon2" in ext_data["assistant_message"]["content"]
    assert len(ext_data["assistant_message"]["sources"]) >= 1


def test_advanced_chat_folders_pin_edit_export_temporary(client):
    test_client, _, _, monkeypatch = client
    _patch_ai_providers(monkeypatch)

    headers_a, _ = _register_and_headers(test_client, full_name="Adv User", email="adv@example.com")
    headers_b, _ = _register_and_headers(test_client, full_name="Other User", email="other_adv@example.com")

    up = test_client.post(
        "/api/documents/upload",
        headers=headers_a,
        files={
            "file": (
                "roadmap_spec.txt",
                io.BytesIO(b"Q4 Roadmap focuses on pgvector search and streaming chat."),
                "text/plain",
            )
        },
    )
    doc_id = up.json()["id"]

    # 1. Multiple chat sessions with folders, categories, pin & star
    c1 = test_client.post(
        "/api/history/conversations",
        headers=headers_a,
        json={"title": "Unpinned Thread", "folder": "Work", "category": "Q&A"},
    ).json()["id"]
    c2 = test_client.post(
        "/api/history/conversations",
        headers=headers_a,
        json={
            "title": "Pinned Research",
            "document_id": doc_id,
            "pinned": True,
            "folder": "Research",
            "category": "Research",
        },
    ).json()["id"]

    # Star c2 via PATCH
    patch_c2 = test_client.patch(
        f"/api/history/conversations/{c2}",
        headers=headers_a,
        json={"starred": True},
    )
    assert patch_c2.status_code == 200
    assert patch_c2.json()["pinned"] is True
    assert patch_c2.json()["starred"] is True
    assert patch_c2.json()["folder"] == "Research"

    # Pinned conversation sorts first & filter parameters work
    list_all = test_client.get("/api/history/conversations", headers=headers_a).json()
    assert list_all["conversations"][0]["id"] == c2
    assert set(["Work", "Research"]).issubset(set(list_all["folders"]))

    pinned_only = test_client.get("/api/history/conversations?pinned=true&folder=Research", headers=headers_a).json()
    assert pinned_only["total"] == 1 and pinned_only["conversations"][0]["id"] == c2

    # 2. Send two turns into c1, then edit first user message with regenerate_after=True
    t1 = test_client.post(
        "/api/chat",
        headers=headers_a,
        json={"conversation_id": c1, "question": "Original first question on roadmap"},
    ).json()
    t2 = test_client.post(
        "/api/chat",
        headers=headers_a,
        json={"conversation_id": c1, "question": "Second follow-up question"},
    ).json()
    first_user_id = t1["user_message"]["id"]

    # Ownership check: other user cannot edit or export
    assert (
        test_client.patch(
            f"/api/history/conversations/{c1}/messages/{first_user_id}",
            headers=headers_b,
            json={"content": "Hack"},
        ).status_code
        == 403
    )
    assert test_client.get(f"/api/history/conversations/{c1}/export?format=txt", headers=headers_b).status_code == 403

    edit_res = test_client.patch(
        f"/api/history/conversations/{c1}/messages/{first_user_id}",
        headers=headers_a,
        json={
            "content": "Edited question about roadmap streaming",
            "regenerate_after": True,
        },
    )
    assert edit_res.status_code == 200, edit_res.text
    edit_data = edit_res.json()
    assert edit_data["edited_message"]["content"] == "Edited question about roadmap streaming"
    assert edit_data["edited_message"]["edited_at"] is not None
    assert edit_data["assistant_message"] is not None
    assert edit_data["truncated_count"] == 3  # original assistant 1 + turn 2 user + turn 2 assistant

    detail_after_edit = test_client.get(f"/api/history/conversations/{c1}", headers=headers_a).json()
    assert len(detail_after_edit["messages"]) == 2
    assert t2["user_message"]["id"] not in [m["id"] for m in detail_after_edit["messages"]]

    # 3. Export conversation as TXT and PDF
    txt_export = test_client.get(f"/api/history/conversations/{c1}/export?format=txt", headers=headers_a)
    assert txt_export.status_code == 200
    assert "text/plain" in txt_export.headers["content-type"]
    assert "Edited question about roadmap streaming" in txt_export.text

    pdf_export = test_client.get(f"/api/history/conversations/{c1}/export?format=pdf", headers=headers_a)
    assert pdf_export.status_code == 200
    assert pdf_export.headers["content-type"] == "application/pdf"
    assert pdf_export.content.startswith(b"%PDF-1.4")

    # 4. Temporary chat mode does not persist conversation or messages
    before_count = test_client.get("/api/history/conversations", headers=headers_a).json()["total"]
    temp_res = test_client.post(
        "/api/chat",
        headers=headers_a,
        json={
            "question": "What does the roadmap say?",
            "document_id": doc_id,
            "temporary": True,
            "temporary_history": [{"role": "user", "content": "Checking roadmap"}],
        },
    )
    assert temp_res.status_code == 200, temp_res.text
    temp_data = temp_res.json()
    assert temp_data["is_temporary"] is True
    assert temp_data["conversation_id"].startswith("temp-")

    after_count = test_client.get("/api/history/conversations", headers=headers_a).json()["total"]
    assert after_count == before_count


def _build_minimal_xlsx(sheets: list[tuple[str, list[list[object]]]]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    first = True
    for sheet_name, rows in sheets:
        if first:
            ws = wb.active
            ws.title = sheet_name
            first = False
        else:
            ws = wb.create_sheet(title=sheet_name)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_excel_csv_batch_upload_analysis_and_document_comparison(client):
    test_client, _, _, monkeypatch = client
    _patch_ai_providers(monkeypatch)

    headers_a, _ = _register_and_headers(test_client, full_name="Doc Analyst", email="docanalyst@example.com")
    headers_b, _ = _register_and_headers(test_client, full_name="Doc Intruder", email="docintruder@example.com")

    xlsx_bytes = _build_minimal_xlsx(
        [
            ("Revenue", [["Quarter", "Revenue", "Region"], ["Q1", 120000, "North"], ["Q2", 145000, "West"]]),
            ("Roadmap", [["Initiative", "Owner"], ["pgvector Search", "Platform Team"]]),
        ]
    )
    pdf_bytes = build_minimal_pdf(["Budget forecast highlights Q2 revenue growth and pgvector roadmap."])
    bad_xlsx = b"NOT_A_ZIP_EXCEL_FILE"

    # 1. Batch multiple document upload (mixed valid XLSX, PDF, CSV + 1 invalid file)
    batch_res = test_client.post(
        "/api/documents/upload-batch",
        headers=headers_a,
        files=[
            ("files", ("financials_2026.xlsx", io.BytesIO(xlsx_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("executive_brief.pdf", io.BytesIO(pdf_bytes), "application/pdf")),
            ("files", ("metrics.csv", io.BytesIO(b"Metric,Value\nAdoption,87%\nLatency,120ms\n"), "text/csv")),
            ("files", ("corrupted.xlsx", io.BytesIO(bad_xlsx), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
        data={"category": "Finance"},
    )
    assert batch_res.status_code == 201, batch_res.text
    batch_data = batch_res.json()
    assert batch_data["total_uploaded"] == 3
    assert batch_data["total_failed"] == 1
    assert batch_data["failed"][0]["filename"] == "corrupted.xlsx"

    uploaded_by_type = {d["file_type"]: d for d in batch_data["uploaded"]}
    xlsx_doc = uploaded_by_type["XLSX"]
    pdf_doc = uploaded_by_type["PDF"]
    assert xlsx_doc["page_count"] == 2
    assert xlsx_doc["processing_status"] == "completed"

    # 2. Filter documents & search by XLSX / CSV
    xlsx_list = test_client.get("/api/documents?file_type=XLSX", headers=headers_a).json()
    assert xlsx_list["total"] == 1 and xlsx_list["documents"][0]["id"] == xlsx_doc["id"]

    xlsx_search = test_client.get("/api/search?q=Revenue&file_type=XLSX", headers=headers_a).json()
    assert xlsx_search["total"] >= 1

    # 3. Document analysis endpoint returns detected sheets/sections & keywords
    analysis_res = test_client.get(f"/api/documents/{xlsx_doc['id']}/analysis", headers=headers_a)
    assert analysis_res.status_code == 200
    analysis = analysis_res.json()
    assert "Sheet: Revenue" in analysis["sections"]
    assert "Sheet: Roadmap" in analysis["sections"]
    assert analysis["word_count"] > 0
    assert len(analysis["top_keywords"]) > 0

    # 4. Ask grounded question scoped to Excel file (source citation includes sheet page_number)
    ask_xlsx = test_client.post(
        "/api/chat",
        headers=headers_a,
        json={"question": "What does Revenue show?", "document_id": xlsx_doc["id"]},
    )
    assert ask_xlsx.status_code == 200
    assert len(ask_xlsx.json()["assistant_message"]["sources"]) >= 1
    assert ask_xlsx.json()["assistant_message"]["sources"][0]["document_name"] == "financials_2026.xlsx"

    # 5. Multi-document comparison + ownership isolation (extractive fallback check when JSON not formatted)
    cmp_forbidden = test_client.post(
        "/api/documents/compare",
        headers=headers_b,
        json={"document_ids": [xlsx_doc["id"], pdf_doc["id"]]},
    )
    assert cmp_forbidden.status_code == 403

    from app.services import ai_provider

    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "ai_fallback_enabled", False)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(
        "app.services.comparison_service.generate_chat_completion_with_metadata",
        ai_provider.generate_chat_completion_with_metadata,
    )
    cmp_res = test_client.post(
        "/api/documents/compare",
        headers=headers_a,
        json={
            "document_ids": [xlsx_doc["id"], pdf_doc["id"]],
            "focus": "Revenue and roadmap alignment",
            "allow_extractive_fallback": True,
        },
    )
    assert cmp_res.status_code == 200, cmp_res.text
    cmp_data = cmp_res.json()
    assert len(cmp_data["documents"]) == 2
    assert len(cmp_data["similarities"]) >= 1
    assert len(cmp_data["differences"]) >= 2


def test_phases_4_through_10_complete_platform(client, tmp_path):
    """Verify Multimodal, Research, Productivity, Memory, Agents, Billing, Admin, and Backups."""
    import struct
    import zlib
    from app.config import settings
    from app.services import ai_provider, research_service

    def _png_bytes(w: int = 24, h: int = 24) -> bytes:
        raw = b"".join(b"\x00" + b"\x32\x78\xdc" * w for _ in range(h))

        def _chunk(tag: bytes, data: bytes) -> bytes:
            return (
                struct.pack(">I", len(data))
                + tag
                + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            )

        ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw))
            + _chunk(b"IEND", b"")
        )

    test_client, _, _, monkeypatch = client

    monkeypatch.setattr(settings, "admin_emails", "admin-p10@example.com")
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "ai_fallback_enabled", False)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(
        "app.services.multimodal_service.generate_chat_completion_with_metadata",
        ai_provider.generate_chat_completion_with_metadata,
    )

    # Register Admin user and Standard user
    admin_res = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Platform Admin",
            "email": "admin-p10@example.com",
            "password": "Password123!",
        },
    )
    assert admin_res.status_code == 201, admin_res.text
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['access_token']}"}
    assert admin_res.json()["user"]["is_admin"] is True

    member_res = test_client.post(
        "/api/auth/register",
        json={
            "full_name": "Standard User",
            "email": "member-p10@example.com",
            "password": "Password123!",
        },
    )
    assert member_res.status_code == 201, member_res.text
    member_headers = {"Authorization": f"Bearer {member_res.json()['access_token']}"}
    assert member_res.json()["user"]["is_admin"] is False

    # Phase 4: Multimodal AI (Image, Audio, Voice Chat, TTS, Video)
    img_res = test_client.post(
        "/api/multimodal/analyze-image",
        headers=member_headers,
        data={"question": "Describe colors and dimensions"},
        files={"file": ("sample.png", _png_bytes(), "image/png")},
    )
    assert img_res.status_code == 200, img_res.text
    assert img_res.json()["mode"] == "image_analysis"

    voice_res = test_client.post(
        "/api/multimodal/voice-chat",
        headers=member_headers,
        json={"message": "Summarize my workspace"},
    )
    assert voice_res.status_code == 200, voice_res.text
    assert voice_res.json()["mode"] == "voice_conversation"

    tts_res = test_client.post(
        "/api/multimodal/tts",
        headers=member_headers,
        json={"text": "Hello from Knowly AI voice synthesis.", "voice": "alloy"},
    )
    assert tts_res.status_code == 200, tts_res.text
    assert tts_res.headers["content-type"].startswith("audio/")
    assert len(tts_res.content) > 40

    wav_header = b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
    transcribe_res = test_client.post(
        "/api/multimodal/transcribe",
        headers=member_headers,
        files={"file": ("note.wav", wav_header, "audio/wav")},
    )
    assert transcribe_res.status_code == 200, transcribe_res.text
    assert transcribe_res.json()["mode"] == "audio_to_text"

    vid_res = test_client.post(
        "/api/multimodal/analyze-video",
        headers=member_headers,
        data={"question": "Summarize video details"},
        files={"file": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42", "video/mp4")},
    )
    assert vid_res.status_code == 200, vid_res.text
    assert vid_res.json()["mode"] == "video_understanding"

    # Phase 5: AI Research & Search (stub network fetchers for offline determinism)
    async def _fake_search(q, max_results=5):
        return [
            {
                "title": f"Verified Guide for {q}",
                "url": "https://example.org/guide",
                "snippet": "Authoritative factual overview.",
                "source_type": "web",
                "verified": True,
            }
        ]

    async def _fake_urls(urls):
        return [
            {
                "url": u,
                "domain": "example.org",
                "reachable": True,
                "status_code": 200,
                "verification": "verified",
                "title": "Example Guide",
                "excerpt": "Structured technical findings from the webpage.",
            }
            for u in urls
        ]

    monkeypatch.setattr(research_service, "search_web_sources", _fake_search)
    monkeypatch.setattr(research_service, "analyze_multiple_urls", _fake_urls)
    monkeypatch.setattr("app.routers.research.search_web_sources", _fake_search)
    monkeypatch.setattr("app.routers.research.analyze_multiple_urls", _fake_urls)
    monkeypatch.setattr(
        "app.services.research_service.generate_chat_completion_with_metadata",
        ai_provider.generate_chat_completion_with_metadata,
    )

    search_res = test_client.post(
        "/api/research/search",
        headers=member_headers,
        json={"query": "FastAPI pgvector architecture", "max_results": 3},
    )
    assert search_res.status_code == 200, search_res.text
    assert len(search_res.json()["web_results"]) == 1

    url_res = test_client.post(
        "/api/research/analyze-urls",
        headers=member_headers,
        json={"urls": ["https://example.org/guide"], "question": "Key findings?"},
    )
    assert url_res.status_code == 200, url_res.text
    assert url_res.json()["results"][0]["verification"] == "verified"

    report_res = test_client.post(
        "/api/research/report",
        headers=member_headers,
        json={"query": "FastAPI pgvector", "urls": ["https://example.org/guide"]},
    )
    assert report_res.status_code == 200, report_res.text
    report_id = report_res.json()["id"]

    hist_res = test_client.get("/api/research/history", headers=member_headers)
    assert hist_res.status_code == 200
    assert hist_res.json()["total"] == 1

    exp_res = test_client.get(
        f"/api/research/history/{report_id}/export?format=md",
        headers=member_headers,
    )
    assert exp_res.status_code == 200
    assert b"FastAPI pgvector" in exp_res.content

    # Phase 6: AI Productivity Tools
    for tool_name in ("coding", "email", "translator", "study"):
        prod_res = test_client.post(
            "/api/productivity/generate",
            headers=member_headers,
            json={"tool": tool_name, "prompt": "Explain binary search trees"},
        )
        assert prod_res.status_code == 200, prod_res.text
        assert prod_res.json()["tool"] == tool_name
        assert len(prod_res.json()["output"]) > 0

    # Phase 7: Personal AI Memory
    inst_res = test_client.put(
        "/api/memory/instructions",
        headers=member_headers,
        json={"custom_instructions": "Be concise and structured", "preferences": {"tone": "concise"}},
    )
    assert inst_res.status_code == 200, inst_res.text
    assert inst_res.json()["custom_instructions"] == "Be concise and structured"

    mem_create = test_client.post(
        "/api/memory",
        headers=member_headers,
        json={"category": "fact", "key": "Language", "content": "Uses Python and React"},
    )
    assert mem_create.status_code == 201, mem_create.text
    mem_id = mem_create.json()["id"]

    mem_patch = test_client.patch(
        f"/api/memory/{mem_id}",
        headers=member_headers,
        json={"enabled": False},
    )
    assert mem_patch.status_code == 200
    assert mem_patch.json()["enabled"] is False

    mem_clear = test_client.delete("/api/memory", headers=member_headers)
    assert mem_clear.status_code == 200
    assert mem_clear.json()["cleared"] is True

    # Phase 8: Advanced AI Agents
    agent_res = test_client.post(
        "/api/agents/run",
        headers=member_headers,
        json={"agent_type": "coding", "goal": "Design REST rate limiter architecture"},
    )
    assert agent_res.status_code == 200, agent_res.text
    agent_task_id = agent_res.json()["id"]
    assert agent_res.json()["status"] == "completed"
    assert len(agent_res.json()["steps_json"]) >= 2

    up_agent_pdf = test_client.post(
        "/api/documents/upload",
        headers=member_headers,
        files={
            "file": (
                "agent_guide.pdf",
                build_minimal_pdf(["AIM: Implement Binary Search Tree insertion and traversal."]),
                "application/pdf",
            )
        },
    )
    assert up_agent_pdf.status_code == 201, up_agent_pdf.text
    agent_doc_id = up_agent_pdf.json()["id"]

    document_agent_res = test_client.post(
        "/api/agents/run",
        headers={**member_headers, "Origin": "http://localhost:5173"},
        json={
            "agent_type": "document",
            "goal": "Summarize key findings in the selected PDF",
            "document_id": agent_doc_id,
        },
    )
    assert document_agent_res.status_code == 200, document_agent_res.text
    assert document_agent_res.headers.get("access-control-allow-origin") == "http://localhost:5173"
    document_agent_task_id = document_agent_res.json()["id"]
    assert document_agent_res.json()["status"] == "completed"
    assert "Binary Search Tree" in document_agent_res.json()["result_text"]

    # Retrieve saved agent task result
    fetched_task = test_client.get(
        f"/api/agents/tasks/{document_agent_task_id}",
        headers=member_headers,
    )
    assert fetched_task.status_code == 200
    assert fetched_task.json()["id"] == document_agent_task_id

    # Missing document_id returns 404 WITH CORS headers preserved
    missing_doc_agent = test_client.post(
        "/api/agents/run",
        headers={**member_headers, "Origin": "http://localhost:5173"},
        json={
            "agent_type": "document",
            "goal": "Analyze missing doc",
            "document_id": "non-existent-doc-id",
        },
    )
    assert missing_doc_agent.status_code == 404
    assert missing_doc_agent.headers.get("access-control-allow-origin") == "http://localhost:5173"

    # Unhandled 500 error still preserves Access-Control-Allow-Origin header
    def _raise_boom(*_args, **_kwargs):
        raise RuntimeError("Simulated internal error")

    monkeypatch.setattr("app.routers.agents.execute_agent_workflow", _raise_boom)
    with TestClient(app, raise_server_exceptions=False) as err_client:
        boom_res = err_client.post(
            "/api/agents/run",
            headers={**member_headers, "Origin": "http://localhost:5173"},
            json={"agent_type": "document", "goal": "Trigger simulated error"},
        )
        assert boom_res.status_code == 500
        assert boom_res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    agent_list = test_client.get("/api/agents/tasks", headers=member_headers)
    assert agent_list.status_code == 200
    assert agent_list.json()["total"] == 3

    del_agent = test_client.delete(f"/api/agents/tasks/{agent_task_id}", headers=member_headers)
    assert del_agent.status_code == 200
    del_document_agent = test_client.delete(
        f"/api/agents/tasks/{document_agent_task_id}",
        headers=member_headers,
    )
    assert del_document_agent.status_code == 200

    # Phase 9 & 10: Billing, Quotas, Admin RBAC, Monitoring & Backups
    plans_res = test_client.get("/api/billing/plans")
    assert plans_res.status_code == 200
    assert len(plans_res.json()) == 3

    checkout_res = test_client.post(
        "/api/billing/checkout",
        headers=member_headers,
        json={"plan_code": "pro"},
    )
    assert checkout_res.status_code == 200
    checkout_body = checkout_res.json()
    assert checkout_body["plan_code"] == "pro"
    assert checkout_body["subscription"]["plan_code"] == checkout_body["plan_code"]
    assert checkout_body["status"] == checkout_body["subscription"]["status"] == "active"

    forbidden_admin = test_client.get("/api/admin/overview", headers=member_headers)
    assert forbidden_admin.status_code == 403

    admin_ov = test_client.get("/api/admin/overview", headers=admin_headers)
    assert admin_ov.status_code == 200, admin_ov.text
    assert admin_ov.json()["total_users"] >= 2

    admin_mon = test_client.get("/api/admin/monitoring", headers=admin_headers)
    assert admin_mon.status_code == 200
    assert admin_mon.json()["status"] == "healthy"

    backup_res = test_client.post("/api/admin/backup", headers=admin_headers)
    assert backup_res.status_code == 200, backup_res.text
    assert backup_res.json()["backup_created"] is True
