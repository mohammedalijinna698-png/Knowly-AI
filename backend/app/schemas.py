from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    database: str
    database_backend: str = "sqlite"
    detail: Optional[str] = None
    timestamp: datetime


class AIProviderStatusResponse(BaseModel):
    llm_provider: str
    llm_model: str
    llm_configured: bool
    embedding_provider: str
    embedding_model: str
    embedding_configured: bool
    fallback_enabled: bool = True
    fallback_provider: Optional[str] = None
    fallback_model: Optional[str] = None
    allow_runtime_model_selection: bool = True


class AIModelOption(BaseModel):
    id: str
    provider: str
    model: str
    label: str
    description: str
    configured: bool
    is_default: bool = False
    supports_streaming: bool = True


class AIModelCatalogResponse(BaseModel):
    allow_runtime_selection: bool
    default_provider: str
    default_model: str
    fallback_enabled: bool
    fallback_provider: Optional[str] = None
    fallback_model: Optional[str] = None
    models: List[AIModelOption] = Field(default_factory=list)


# -------------------- Authentication --------------------


class UserRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        if not any(ch.isalpha() for ch in value) or not any(
            ch.isdigit() for ch in value
        ):
            raise ValueError(
                "Password must include at least one letter and one number."
            )
        return value


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: EmailStr
    role: str
    is_admin: bool = False
    plan_tier: str = "free"
    custom_instructions: Optional[str] = None
    preferences_json: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class LogoutResponse(BaseModel):
    logged_out: bool
    message: str


class UserProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    role: Optional[str] = Field(default=None, max_length=80)

    @field_validator("full_name")
    @classmethod
    def clean_updated_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("role")
    @classmethod
    def clean_updated_role(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or "Knowledge Member"


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    accepted: bool
    message: str


# -------------------- Documents & Chunks --------------------


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: Optional[str] = None
    original_filename: str
    stored_filename: str
    file_type: str
    mime_type: str
    size_bytes: int
    category: str
    page_count: Optional[int] = None
    word_count: int = 0
    chunk_count: int = 0
    processing_status: str = "pending"
    processing_error: Optional[str] = None
    uploaded_at: datetime
    processed_at: Optional[datetime] = None


class DocumentListResponse(BaseModel):
    total: int
    documents: List[DocumentOut]


class DocumentChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    chunk_index: int
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    content: str
    token_estimate: int
    created_at: datetime


class DocumentChunkListResponse(BaseModel):
    document_id: str
    total: int
    chunks: List[DocumentChunkOut]


class DeleteDocumentResponse(BaseModel):
    deleted: bool
    id: str
    message: str


class BatchUploadError(BaseModel):
    filename: str
    detail: str


class BatchUploadResponse(BaseModel):
    total_uploaded: int
    total_failed: int
    uploaded: List[DocumentOut] = Field(default_factory=list)
    failed: List[BatchUploadError] = Field(default_factory=list)


class DocumentAnalysisResponse(BaseModel):
    document_id: str
    filename: str
    file_type: str
    category: str
    size_bytes: int
    page_count: Optional[int] = None
    word_count: int = 0
    chunk_count: int = 0
    estimated_tokens: int = 0
    sections: List[str] = Field(default_factory=list)
    top_keywords: List[str] = Field(default_factory=list)
    preview_snippets: List[DocumentChunkOut] = Field(default_factory=list)


class DocumentCompareRequest(BaseModel):
    document_ids: List[str] = Field(..., min_length=2, max_length=5)
    focus: Optional[str] = Field(default=None, max_length=400)
    allow_extractive_fallback: bool = True


class DocumentCompareResponse(BaseModel):
    documents: List[DocumentOut] = Field(default_factory=list)
    comparison_summary: str
    similarities: List[str] = Field(default_factory=list)
    differences: List[str] = Field(default_factory=list)
    key_insights: List[str] = Field(default_factory=list)
    citations: List["SourceCitation"] = Field(default_factory=list)
    model_used: Optional[str] = None
    fallback_used: bool = False


# -------------------- AI Chat & RAG --------------------


class SourceCitation(BaseModel):
    document_id: str
    document_name: str
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    chunk_id: str
    snippet: str
    score: float


class ChatAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    document_id: Optional[str] = None
    provider: Optional[str] = Field(default=None, max_length=40)
    model: Optional[str] = Field(default=None, max_length=120)
    prompt_id: Optional[str] = Field(default=None, max_length=80)
    system_prompt: Optional[str] = Field(default=None, max_length=3000)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=1.5)
    max_history_messages: Optional[int] = Field(default=None, ge=0, le=100)
    use_fallback: bool = True
    allow_extractive_fallback: bool = False
    temporary: bool = False
    temporary_history: List[Dict[str, str]] = Field(default_factory=list)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question cannot be empty.")
        return cleaned


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    sources: List[SourceCitation] = Field(default_factory=list)
    model_used: Optional[str] = None
    edited_at: Optional[datetime] = None
    created_at: datetime


class ChatAskResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    document_id: Optional[str] = None
    user_message: MessageOut
    assistant_message: MessageOut
    provider_used: Optional[str] = None
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    prompt_used: Optional[str] = None
    context_tokens_estimate: int = 0
    is_temporary: bool = False


class ChatRegenerateRequest(BaseModel):
    conversation_id: str
    provider: Optional[str] = Field(default=None, max_length=40)
    model: Optional[str] = Field(default=None, max_length=120)
    prompt_id: Optional[str] = Field(default=None, max_length=80)
    system_prompt: Optional[str] = Field(default=None, max_length=3000)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=1.5)
    max_history_messages: Optional[int] = Field(default=None, ge=0, le=100)
    use_fallback: bool = True
    allow_extractive_fallback: bool = False
    temporary: bool = False
    temporary_history: List[Dict[str, str]] = Field(default_factory=list)


class ChatRegenerateResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    document_id: Optional[str] = None
    assistant_message: MessageOut
    provider_used: Optional[str] = None
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    prompt_used: Optional[str] = None
    context_tokens_estimate: int = 0


class ConversationContextResponse(BaseModel):
    conversation_id: str
    title: str
    document_id: Optional[str] = None
    total_messages: int
    included_messages: int
    dropped_messages: int
    estimated_tokens: int
    max_history_messages: int
    max_context_chars: int
    has_summary_prefix: bool = False


# -------------------- Prompt Management --------------------


class PromptTemplateCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=300)
    system_prompt: str = Field(..., min_length=5, max_length=4000)
    temperature: float = Field(default=0.2, ge=0.0, le=1.5)
    is_default: bool = False

    @field_validator("name", "system_prompt")
    @classmethod
    def clean_prompt_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class PromptTemplateUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=300)
    system_prompt: Optional[str] = Field(default=None, min_length=5, max_length=4000)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=1.5)
    is_default: Optional[bool] = None


class PromptTemplateOut(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    system_prompt: str
    temperature: float
    is_builtin: bool = False
    is_default: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PromptTemplateListResponse(BaseModel):
    total: int
    prompts: List[PromptTemplateOut] = Field(default_factory=list)


class PromptTemplateDeleteResponse(BaseModel):
    deleted: bool
    id: str
    message: str


# -------------------- AI Summarizer --------------------


class SummaryGenerateRequest(BaseModel):
    document_id: str
    summary_type: Literal["short", "medium", "detailed"] = "medium"
    regenerate: bool = False


class DefinitionItem(BaseModel):
    term: str
    definition: str


class ChapterSummaryItem(BaseModel):
    chapter: str
    summary: str


class SummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    document_name: Optional[str] = None
    summary_type: str
    summary_text: str
    key_points: List[str] = Field(default_factory=list)
    important_definitions: List[DefinitionItem] = Field(default_factory=list)
    chapter_summaries: List[ChapterSummaryItem] = Field(default_factory=list)
    model_used: Optional[str] = None
    from_cache: bool = False
    created_at: datetime
    updated_at: datetime


class SummaryListResponse(BaseModel):
    total: int
    summaries: List[SummaryOut]


class DeleteSummaryResponse(BaseModel):
    deleted: bool
    id: str
    message: str


# -------------------- Chat History --------------------


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    document_id: Optional[str] = None
    pinned: bool = False
    folder: Optional[str] = Field(default=None, max_length=80)
    category: str = Field(default="General", max_length=60)


class ConversationUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    starred: Optional[bool] = None
    pinned: Optional[bool] = None
    folder: Optional[str] = Field(default=None, max_length=80)
    category: Optional[str] = Field(default=None, max_length=60)
    document_id: Optional[str] = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Conversation title cannot be empty.")
        return cleaned

    @field_validator("folder")
    @classmethod
    def clean_folder(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or "General"


class ConversationSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    document_id: Optional[str] = None
    document_name: Optional[str] = None
    starred: bool
    pinned: bool = False
    folder: Optional[str] = None
    category: str = "General"
    message_count: int = 0
    last_message_preview: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    total: int
    conversations: List[ConversationSummaryOut]
    folders: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)


class ConversationDetailResponse(BaseModel):
    id: str
    title: str
    document_id: Optional[str] = None
    document_name: Optional[str] = None
    starred: bool
    pinned: bool = False
    folder: Optional[str] = None
    category: str = "General"
    created_at: datetime
    updated_at: datetime
    messages: List[MessageOut] = Field(default_factory=list)


class MessageUpdateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)
    regenerate_after: bool = False
    provider: Optional[str] = Field(default=None, max_length=40)
    model: Optional[str] = Field(default=None, max_length=120)
    prompt_id: Optional[str] = Field(default=None, max_length=80)
    system_prompt: Optional[str] = Field(default=None, max_length=3000)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=1.5)
    allow_extractive_fallback: bool = False

    @field_validator("content")
    @classmethod
    def clean_message_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message content cannot be empty.")
        return cleaned


class MessageEditResponse(BaseModel):
    conversation_id: str
    edited_message: MessageOut
    assistant_message: Optional[MessageOut] = None
    truncated_count: int = 0
    provider_used: Optional[str] = None
    fallback_used: bool = False


class DeleteConversationResponse(BaseModel):
    deleted: bool
    id: str
    message: str


# -------------------- Dashboard Analytics --------------------


class ActivityLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    action_type: str
    title: str
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime


class ActivityListResponse(BaseModel):
    total: int
    activities: List[ActivityLogOut] = Field(default_factory=list)


class DashboardOverviewResponse(BaseModel):
    total_documents: int
    questions_asked: int
    summaries_generated: int
    storage_used_bytes: int
    recent_documents: List[DocumentOut] = Field(default_factory=list)
    recent_activity: List[ActivityLogOut] = Field(default_factory=list)


# -------------------- Search --------------------


class SearchHit(BaseModel):
    document_id: str
    document_name: str
    file_type: str
    uploaded_at: datetime
    match_type: Literal["filename", "content", "semantic"]
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    chunk_id: Optional[str] = None
    snippet: str
    score: float


class SearchResponse(BaseModel):
    query: str
    mode: str
    total: int
    results: List[SearchHit]


# -------------------- Errors --------------------


class ErrorResponse(BaseModel):
    detail: str
    error_code: str


# -------------------- Phase 4: Multimodal AI --------------------


class MultimodalResponse(BaseModel):
    mode: str
    answer: str
    media_info: Dict[str, Any] = Field(default_factory=dict)
    document_sources: List[SourceCitation] = Field(default_factory=list)
    model_used: Optional[str] = None
    fallback_used: bool = False


class VoiceChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    document_id: Optional[str] = None
    history: List[Dict[str, str]] = Field(default_factory=list)
    allow_extractive_fallback: bool = True


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    voice: str = Field(default="alloy", max_length=40)


# -------------------- Phase 5: AI Research & Search --------------------


class WebSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    max_results: int = Field(default=5, ge=1, le=12)
    include_documents: bool = True


class WebsiteAnalyzeRequest(BaseModel):
    urls: List[str] = Field(..., min_length=1, max_length=6)
    question: Optional[str] = Field(default=None, max_length=1000)


class ResearchReportRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    urls: List[str] = Field(default_factory=list, max_length=6)
    document_ids: List[str] = Field(default_factory=list, max_length=5)
    allow_extractive_fallback: bool = True


class ResearchReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    query: str
    urls_json: List[str] = Field(default_factory=list)
    report_title: str
    executive_summary: str
    findings_json: List[Dict[str, Any]] = Field(default_factory=list)
    citations_json: List[Dict[str, Any]] = Field(default_factory=list)
    verification_status: str
    created_at: datetime


class ResearchHistoryResponse(BaseModel):
    total: int
    reports: List[ResearchReportOut] = Field(default_factory=list)


# -------------------- Phase 6: AI Productivity Tools --------------------


class ProductivityRequest(BaseModel):
    tool: Literal[
        "coding",
        "writing",
        "email",
        "presentation",
        "notes",
        "translator",
        "grammar",
        "study",
    ]
    prompt: str = Field(..., min_length=1, max_length=8000)
    target_language: Optional[str] = Field(default=None, max_length=60)
    tone: Optional[str] = Field(default=None, max_length=60)
    programming_language: Optional[str] = Field(default=None, max_length=60)
    document_id: Optional[str] = None
    allow_extractive_fallback: bool = True


class ProductivityResponse(BaseModel):
    tool: str
    output: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    model_used: Optional[str] = None
    fallback_used: bool = False


# -------------------- Phase 7: Personal AI Memory --------------------


class MemoryCreateRequest(BaseModel):
    category: Literal["preference", "knowledge", "instruction", "fact"] = "knowledge"
    key: str = Field(..., min_length=1, max_length=120)
    content: str = Field(..., min_length=1, max_length=2000)
    enabled: bool = True


class MemoryUpdateRequest(BaseModel):
    category: Optional[Literal["preference", "knowledge", "instruction", "fact"]] = None
    key: Optional[str] = Field(default=None, min_length=1, max_length=120)
    content: Optional[str] = Field(default=None, min_length=1, max_length=2000)
    enabled: Optional[bool] = None


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    category: str
    key: str
    content: str
    enabled: bool
    created_at: datetime
    updated_at: datetime


class MemoryInstructionsRequest(BaseModel):
    custom_instructions: Optional[str] = Field(default=None, max_length=4000)
    preferences: Optional[Dict[str, Any]] = None


class MemoryStateResponse(BaseModel):
    custom_instructions: Optional[str] = None
    preferences: Dict[str, Any] = Field(default_factory=dict)
    total: int
    memories: List[MemoryOut] = Field(default_factory=list)


# -------------------- Phase 8: Advanced AI Agents --------------------


class AgentRunRequest(BaseModel):
    agent_type: Literal["research", "coding", "document", "workflow"] = "research"
    goal: str = Field(..., min_length=3, max_length=4000)
    document_id: Optional[str] = None
    run_in_background: bool = False
    allow_extractive_fallback: bool = True


class AgentTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_type: str
    goal: str
    status: str
    steps_json: List[Dict[str, Any]] = Field(default_factory=list)
    result_text: str
    created_at: datetime
    completed_at: Optional[datetime] = None


class AgentTaskListResponse(BaseModel):
    total: int
    tasks: List[AgentTaskOut] = Field(default_factory=list)


# -------------------- Phase 9: Admin & Business --------------------


class PlanOptionOut(BaseModel):
    plan_code: str
    name: str
    price_monthly_usd: float
    daily_token_quota: int
    features: List[str] = Field(default_factory=list)


class SubscriptionOut(BaseModel):
    plan_code: str
    status: str
    monthly_token_quota: int
    tokens_used_today: int
    remaining_tokens: int
    updated_at: datetime


class CheckoutRequest(BaseModel):
    plan_code: Literal["free", "pro", "enterprise"]


class AdminUserUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    is_admin: Optional[bool] = None
    plan_tier: Optional[Literal["free", "pro", "enterprise"]] = None
