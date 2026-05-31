from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


class DocumentCategory(str, Enum):
    SOP = "sop"
    MANUAL = "manual"
    POLICY = "policy"
    REPORT = "report"
    MAINTENANCE = "maintenance"
    TRAINING = "training"
    OTHER = "other"


class UserRole(str, Enum):
    TRAINEE = "trainee"
    ENGINEER = "engineer"
    MANAGER = "manager"
    TECHNICAL = "technical"
    ADMIN = "admin"


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    display_name: str


class DocumentUploadMeta(BaseModel):
    title: str | None = None
    category: DocumentCategory = DocumentCategory.OTHER
    department: str | None = None
    tags: str | None = None


class DocumentInfo(BaseModel):
    id: str
    filename: str
    title: str
    category: DocumentCategory
    department: str | None
    tags: list[str]
    page_count: int | None
    chunk_count: int
    file_size_bytes: int
    uploaded_at: datetime
    status: str


class Citation(BaseModel):
    document_id: str
    document_title: str
    filename: str
    page: int | None
    chunk_index: int
    excerpt: str
    relevance_score: float


class ChatMessage(BaseModel):
    role: str
    content: str


class LanguagePreference(str, Enum):
    AUTO = "auto"
    ENGLISH = "english"
    HINGLISH = "hinglish"


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = None
    document_ids: list[str] | None = None
    category: DocumentCategory | None = None
    language: LanguagePreference = LanguagePreference.AUTO
    input_mode: str = "text"


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    conversation_id: str
    grounded: bool
    model_used: str
    original_query: str
    detected_language: str
    response_language: str
    search_query: str
    answer_english: str | None = None


class TranscribeResponse(BaseModel):
    text: str
    detected_language: str
    duration_seconds: float | None = None


class DocumentInsights(BaseModel):
    document_id: str
    title: str
    suggested_questions: list[str]
    key_topics: list[str]
    key_takeaways: list[str]


class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_at: str | None = None
    message_count: int = 0


class AnalyticsDashboard(BaseModel):
    total_text_queries: int
    total_voice_queries: int
    english_queries: int
    hinglish_queries: int
    total_queries: int
    most_asked_questions: list[dict]
    most_accessed_documents: list[dict]
    recent_questions: list[dict]


class HealthResponse(BaseModel):
    status: str
    app_name: str
    documents_indexed: int
    chunks_indexed: int
    llm_available: bool
