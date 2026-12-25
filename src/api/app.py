"""
FastAPI Application
===================

RESTful API for RAG system with real-time SSE streaming, rate limiting, and Langfuse tracing.

Endpoints:
- POST /query - Query the RAG system
- POST /query/stream - Stream query response via SSE
- POST /query/multimodal - Query with uploaded images/videos
- POST /query/multimodal/url - Query with image/video URLs
- GET /ox/status - Check dedicated Ox Alpha configuration
- POST /ox/chat - Query Ox Alpha with optional RAG context
- POST /ox/analyze - Analyze uploaded images/videos with Ox Alpha
- POST /ox/analyze/url - Analyze image/video URLs with Ox Alpha
- POST /documents - Add documents
- GET /documents - List documents
- POST /ingest - Upload files; indexed by a background job
- GET /ingest/{job_id} - Ingestion job status
- GET /ingest - Recent ingestion jobs
- POST /search - Search documents
- GET /health - Health check
- GET /ready - Readiness check

Usage:
    uvicorn src.api.app:app --host 0.0.0.0 --port 8000
"""

from contextlib import aclosing, asynccontextmanager
from typing import List, Optional, Dict, Any, Literal
from pathlib import Path
from urllib.parse import urlsplit
import base64
import hashlib
import json
import logging
import hmac
import os
import sys
import shutil
import tempfile
import threading
import asyncio

# Keep Windows console output UTF-8 without replacing streams owned by pytest,
# notebooks, IDEs, or ASGI process managers.
if sys.platform == "win32":
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.isatty() and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
        except (AttributeError, OSError, ValueError):
            pass

from fastapi import Body, FastAPI, HTTPException, UploadFile, File, Form, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from src import __version__
from src.core.llm import LLMManager
from src.rag import NaiveRAG, AdvancedRAG
from src.rag.advanced_rag import IncompleteRecordDeletion
from src.api.jobs import IngestJobs, QueueFull, valid_upload_digests
from src.api.body_limit import BodyLimitMiddleware
from src.rag.conversation import ChatRAG, ChatSessions
from src.rag.knowledge_bases import DEFAULT_KB, KnowledgeBases
from src.rag.security import EVIDENCE_POLICY
from src.auth import RateLimiter
from src.core.document_loader import DocumentLoader
from src.monitoring import LangfuseTracer
from src.utils.config import Config, pipeline_settings, resolve_index_journal_path

logger = logging.getLogger(__name__)

IMAGE_CONTENT_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
}
VIDEO_CONTENT_TYPES = {
    "video/mp4",
    "video/mpeg",
    "video/mov",
    "video/webm",
}
MEDIA_CONTENT_TYPE_ALIASES = {
    "image/jpg": "image/jpeg",
    "video/quicktime": "video/mov",
}
MEDIA_EXTENSION_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".mpeg": "video/mpeg",
    ".mpg": "video/mpeg",
    ".mov": "video/mov",
    ".webm": "video/webm",
}


def _split_csv(value: Optional[str]) -> List[str]:
    """Split comma-separated config values."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _extract_api_key(request: Request) -> Optional[str]:
    """Read API key from X-API-Key or Bearer Authorization header."""
    api_key = request.headers.get("x-api-key")
    if api_key:
        return api_key.strip()

    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()

    return None


KB_PATTERN = r"^[a-z0-9][a-z0-9-]{0,47}$"


def _parse_kb_access(value: Optional[str]) -> Dict[str, set]:
    """``"key-a=hr,public;key-b=*"`` -> ``{"key-a": {"hr", "public"}, "key-b": {"*"}}``."""
    access: Dict[str, set] = {}
    for entry in (value or "").split(";"):
        key, _, names = entry.partition("=")
        if key.strip():
            access[key.strip()] = {name.strip() for name in names.split(",") if name.strip()}
    return access


def _safe_upload_name(filename: Optional[str]) -> str:
    """Return a safe local filename for an uploaded file."""
    safe_name = Path((filename or "upload").replace("\\", "/")).name
    safe_name = safe_name.replace("\x00", "").strip()
    return safe_name if safe_name not in {"", ".", ".."} else "upload"


def _normalize_media_content_type(
    filename: Optional[str],
    content_type: Optional[str],
) -> tuple[str, str]:
    """Return provider media kind and normalized MIME type for an upload."""
    normalized = (content_type or "").split(";", 1)[0].strip().casefold()
    normalized = MEDIA_CONTENT_TYPE_ALIASES.get(normalized, normalized)

    if not normalized or normalized == "application/octet-stream":
        normalized = MEDIA_EXTENSION_TYPES.get(
            Path(filename or "").suffix.casefold(),
            "",
        )

    if normalized in IMAGE_CONTENT_TYPES:
        return "image", normalized
    if normalized in VIDEO_CONTENT_TYPES:
        return "video", normalized
    raise HTTPException(
        status_code=415,
        detail=(
            f"Unsupported media type for '{_safe_upload_name(filename)}': "
            f"{content_type or 'unknown'}"
        ),
    )


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an upload incrementally and reject it as soon as it exceeds the limit."""
    chunks = []
    total = 0
    while True:
        chunk = await upload.read(min(1024 * 1024, max_bytes + 1))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File '{_safe_upload_name(upload.filename)}' exceeds upload limit",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _validate_remote_media_url(url: str) -> str:
    """Accept only remote HTTP(S) media references; the API never fetches them."""
    value = url.strip()
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail="Media URLs must use http:// or https://",
        )
    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=400,
            detail="Media URLs must not contain embedded credentials",
        )
    return value


async def _iterate_in_thread(iterable):
    """Consume a blocking iterator (LLM token stream) without blocking the event loop.

    Each item is fetched in a worker thread. When the consumer stops early
    (client disconnected), the iterator is closed so the provider stream ends.
    """
    iterator = iter(iterable)
    done = object()
    try:
        while True:
            item = await asyncio.to_thread(next, iterator, done)
            if item is done:
                return
            yield item
    finally:
        close = getattr(iterator, "close", None)
        if close is not None:
            await asyncio.to_thread(close)


def _sse(payload: Dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


# ============================================================================
# Pydantic Models
# ============================================================================

class QueryRequest(BaseModel):
    """Request model for query endpoint.

    Unset options follow the pipeline's configuration, which the fairy-tale
    benchmark tuned (stage 3): forcing them costs extra LLM calls.
    """
    question: str = Field(..., min_length=1, max_length=16000, description="Question to ask")
    k: Optional[int] = Field(
        default=None, ge=1, le=50,
        description="Number of passages given to the LLM (default: RETRIEVAL_K)",
    )
    transform_query: Optional[bool] = Field(
        default=None,
        description="Rewrite the query before retrieval (default: only queries typed without diacritics)",
    )
    grade_documents: Optional[bool] = Field(
        default=None,
        description="Grade passage relevance with one LLM call (default: the pipeline's grading setting)",
    )
    filter: Optional[Dict[str, Any]] = Field(
        default=None,
        description='Metadata filter, e.g. {"file_name": "tam_cam.md"}; a list value matches any of its items',
    )
    kb: Optional[str] = Field(
        default=None, pattern=KB_PATTERN,
        description="Knowledge base (default: the default one)",
    )


class ChatRequest(BaseModel):
    """One message of a conversation."""
    message: str = Field(..., min_length=1, description="What the user writes")
    session_id: Optional[str] = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$",
        description="Conversation to continue (from a previous reply); none starts one",
    )
    k: Optional[int] = Field(
        default=None, ge=1, le=50,
        description="Number of passages given to the LLM (default: RETRIEVAL_K)",
    )
    grade_documents: Optional[bool] = Field(
        default=None,
        description="Grade passage relevance with one LLM call (default: the pipeline's grading setting)",
    )
    filter: Optional[Dict[str, Any]] = Field(
        default=None,
        description='Metadata filter, e.g. {"file_name": "tam_cam.md"}; a list value matches any of its items',
    )
    kb: Optional[str] = Field(
        default=None, pattern=KB_PATTERN,
        description="Knowledge base (default: the current session's knowledge base or default)",
    )


class ChatResponse(BaseModel):
    """Answer to one message of a conversation."""
    session_id: str = Field(..., description="Send it with the next message to continue")
    question: str = Field(..., description="The standalone question searched and answered")
    answer: str
    sources: List[Dict[str, Any]] = Field(default=[], description="Source documents")
    citations: List[Dict[str, Any]] = Field(default=[], description="Sources the answer cites")
    abstained: bool = Field(default=False, description="True when the context had no answer")


class QueryResponse(BaseModel):
    """Response model for query endpoint."""
    answer: str = Field(..., description="Generated answer")
    sources: List[Dict[str, Any]] = Field(default=[], description="Source documents")
    citations: List[Dict[str, Any]] = Field(default=[], description="Citation-ready source documents")
    transformed_query: Optional[str] = Field(default=None, description="Transformed query")
    abstained: bool = Field(default=False, description="True when the context had no answer")


class MediaURLItem(BaseModel):
    """Remote image/video reference for a multimodal query."""
    type: Literal["image", "video"]
    url: str = Field(
        ...,
        min_length=1,
        max_length=8192,
        description="Public HTTP(S) media URL",
    )


class MultimodalURLRequest(BaseModel):
    """Multimodal query using provider-accessible media URLs."""
    kb: Optional[str] = Field(default=None, pattern=KB_PATTERN)
    question: str = Field(..., min_length=1, max_length=16000, description="Question about the media")
    media: List[MediaURLItem] = Field(..., min_length=1, description="Image/video URLs")
    k: int = Field(default=5, ge=1, le=50, description="Retrieved document count")
    use_retrieval: bool = Field(default=True, description="Enrich with indexed documents")


class OxChatRequest(BaseModel):
    """Text query handled explicitly by Ox Alpha."""
    kb: Optional[str] = Field(default=None, pattern=KB_PATTERN)
    question: str = Field(..., min_length=1, max_length=16000, description="Question for Ox AI")
    k: int = Field(default=5, ge=1, le=50, description="Retrieved document count")
    use_retrieval: bool = Field(default=True, description="Enrich with indexed documents")


class OxQueryResponse(BaseModel):
    """Ox answer plus optional RAG citations."""
    answer: str
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    model: Optional[str] = None


class MultimodalQueryResponse(OxQueryResponse):
    """Ox/RAG answer plus non-sensitive media metadata."""
    media: List[Dict[str, Any]] = Field(default_factory=list)


class DocumentRequest(BaseModel):
    """Request model for adding documents."""
    texts: List[str] = Field(..., min_length=1, max_length=100, description="List of text documents")
    metadatas: Optional[List[Dict[str, Any]]] = Field(default=None, description="Metadata for each document")
    kb: Optional[str] = Field(
        default=None, pattern=KB_PATTERN,
        description="Knowledge base to add to (created when new)",
    )


class DocumentResponse(BaseModel):
    """Response model for document operations."""
    status: str = Field(..., description="Operation status")
    message: str = Field(..., description="Status message")
    count: Optional[int] = Field(default=None, description="Number of documents processed")


class DeleteDocumentsRequest(BaseModel):
    """Which documents to remove from the knowledge base."""
    filter: Dict[str, Any] = Field(
        ..., min_length=1,
        description='Metadata filter, e.g. {"file_name": "tam_cam.md"}; a list value matches any of its items',
    )
    kb: Optional[str] = Field(
        default=None, pattern=KB_PATTERN,
        description="Knowledge base (default: the default one)",
    )


class IngestJob(BaseModel):
    """A background ingestion job."""
    job_id: str
    kb: str = DEFAULT_KB
    status: Literal["queued", "running", "succeeded", "failed"]
    files: List[str] = Field(default_factory=list, description="Names the files are indexed under")
    chunks: Optional[int] = Field(default=None, description="Chunks indexed, once succeeded")
    error: Optional[str] = None
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


class HealthResponse(BaseModel):
    """Response model for health check."""
    status: str = Field(..., description="Service status")
    version: str = Field(..., description="API version")
    rag_type: str = Field(..., description="RAG type being used")
    num_documents: int = Field(..., description="Number of documents in knowledge base")
    tracing_enabled: bool = Field(default=False, description="Whether Langfuse tracing is active")


class SearchResult(BaseModel):
    """Model for search result."""
    content: str = Field(..., description="Document content")
    metadata: Dict[str, Any] = Field(default={}, description="Document metadata")
    score: Optional[float] = Field(default=None, description="Relevance score")


# ============================================================================
# Application Factory
# ============================================================================

def create_app(
    rag_type: str = "advanced",
    llm_provider: str = "openai",
    llm_model: Optional[str] = None,
    embedding_provider: str = "huggingface",
    embedding_model: Optional[str] = None,
    vector_store_provider: Optional[str] = None,
    collection_name: Optional[str] = None,
    **kwargs
) -> FastAPI:
    """
    Create FastAPI application.

    Args:
        rag_type: Type of RAG ('naive' or 'advanced')
        llm_provider: LLM provider
        llm_model: LLM model name
        embedding_provider: Embedding provider
        embedding_model: Embedding model name
        vector_store_provider: Vector store backend
        collection_name: Vector store collection/index name
        **kwargs: Additional arguments

    Returns:
        FastAPI application
    """
    config = Config()
    production = kwargs.pop("production", config.get_bool("RAG_PRODUCTION", default=False))
    ox_api_key = kwargs.pop(
        "ox_api_key",
        config.get("OPENROUTER_API_KEY") or None,
    )
    ox_base_url = kwargs.pop(
        "ox_base_url",
        config.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
    )
    ox_model = kwargs.pop(
        "ox_model",
        config.get("OX_MODEL", "stealth/ox-alpha"),
    )
    ox_temperature = float(kwargs.pop(
        "ox_temperature",
        config.get_float("OX_TEMPERATURE", default=1.0),
    ))
    cors_origins = kwargs.pop(
        "cors_allow_origins",
        os.getenv("CORS_ORIGINS") or config.get("CORS_ALLOW_ORIGINS", ""),
    )
    if isinstance(cors_origins, str):
        cors_origins = _split_csv(cors_origins) or [
            "http://localhost:3000",
            "http://localhost:7860",
            "http://localhost:8000",
        ]

    enable_auth = kwargs.pop(
        "enable_auth",
        config.get_bool("ENABLE_API_AUTH", default=False),
    )
    api_keys = kwargs.pop("api_keys", None)
    if api_keys is None:
        api_keys = _split_csv(config.get("API_KEYS", ""))
    # Legacy API_KEYS remain full-access keys. Scoped keys have least privilege.
    scoped_keys = {
        "admin": api_keys,
        "read": kwargs.pop("read_keys", _split_csv(config.get("API_READ_KEYS", ""))),
        "write": kwargs.pop("write_keys", _split_csv(config.get("API_WRITE_KEYS", ""))),
    }
    all_keys = [key for keys in scoped_keys.values() for key in keys]
    if len(all_keys) != len(set(all_keys)):
        raise ValueError("API keys must be unique across roles")
    if production:
        if not enable_auth or not all_keys:
            raise ValueError("Production requires enabled authentication and explicit API keys")
        if any(len(key) < 32 or key.startswith("rag_change_me")
               or key.startswith("rag_local_dev") for key in all_keys):
            raise ValueError("Production API keys must be non-placeholder secrets of at least 32 characters")
        if "*" in cors_origins:
            raise ValueError("Production requires explicit CORS origins")
    key_roles = {
        hashlib.sha256(key.encode()).digest(): role
        for role, keys in scoped_keys.items() for key in keys
    }

    def error_detail(exc):
        return "Internal server error" if production else str(exc)


    rate_limit = int(kwargs.pop(
        "rate_limit",
        config.get_int("API_RATE_LIMIT", default=100),
    ))
    rate_limit_window = int(kwargs.pop(
        "rate_limit_window",
        config.get_int("API_RATE_LIMIT_WINDOW", default=60),
    ))
    max_upload_size_mb = max(1, int(kwargs.pop(
        "max_upload_size_mb",
        config.get_int("MAX_UPLOAD_SIZE_MB", default=25),
    )))
    max_upload_size_bytes = max_upload_size_mb * 1024 * 1024
    max_ingest_files = max(1, int(kwargs.pop(
        "max_ingest_files", config.get_int("MAX_INGEST_FILES", default=10))))
    max_ingest_bytes = max(1, config.get_int("MAX_INGEST_TOTAL_SIZE_MB", default=50)) * 1024 * 1024
    max_body_bytes = max(1, config.get_int("MAX_REQUEST_BODY_MB", default=64)) * 1024 * 1024
    job_limit = max(1, int(kwargs.pop("max_pending_jobs", config.get_int("MAX_PENDING_JOBS", default=16))))
    job_state_path = kwargs.pop("job_state_path", config.get("INGEST_JOB_STATE_PATH") or None)
    if production and not job_state_path:
        raise ValueError("Production requires INGEST_JOB_STATE_PATH")
    if production and not scoped_keys["admin"]:
        raise ValueError("Production requires an admin key")
    journal_path = resolve_index_journal_path(
        kwargs.pop("transaction_journal_path", config.get("INDEX_JOURNAL_PATH")),
        job_state_path, production,
    )

    max_multimodal_files = max(1, int(kwargs.pop(
        "max_multimodal_files",
        config.get_int("MAX_MULTIMODAL_FILES", default=4),
    )))
    max_multimodal_total_size_mb = max(1, int(kwargs.pop(
        "max_multimodal_total_size_mb",
        config.get_int("MAX_MULTIMODAL_TOTAL_SIZE_MB", default=50),
    )))
    max_multimodal_total_size_bytes = max_multimodal_total_size_mb * 1024 * 1024
    chat_sessions = kwargs.pop("chat_sessions", None) or ChatSessions(
        directory=config.get("CHAT_SESSIONS_DIR") or None,
        max_sessions=config.get_int("CHAT_MAX_SESSIONS", default=1000),
        ttl_seconds=config.get_int("CHAT_SESSION_TTL", default=86400),
    )
    chat_history_turns = int(kwargs.pop(
        "chat_history_turns", config.get_int("CHAT_HISTORY_TURNS", default=3),
    ))
    # Which knowledge bases each API key may use; unset: every key, every one.
    kb_access = kwargs.pop("kb_access", None)
    if kb_access is None:
        kb_access = _parse_kb_access(config.get("KB_ACCESS", ""))
    vector_store_provider = vector_store_provider or kwargs.pop(
        "vector_store_provider",
        config.get("DEFAULT_VECTOR_STORE", "faiss"),
    )
    collection_name = collection_name or kwargs.pop(
        "collection_name",
        config.get("DEFAULT_COLLECTION_NAME", "default"),
    )
    persist_directory = kwargs.pop(
        "persist_directory",
        config.get("PERSIST_DIRECTORY"),
    )
    vector_store_url = kwargs.pop("vector_store_url", None)
    vector_store_api_key = kwargs.pop("vector_store_api_key", None)
    if vector_store_provider == "qdrant":
        vector_store_url = vector_store_url or config.get("QDRANT_URL") or None
        vector_store_api_key = (
            vector_store_api_key or config.get("QDRANT_API_KEY") or None
        )

    rate_limiter = RateLimiter(
        max_requests=rate_limit,
        window_seconds=rate_limit_window,
    )
    public_paths = {
        "/health", "/ready", "/ox/status", "/docs", "/redoc", "/openapi.json"
    }

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            await asyncio.to_thread(app.state.ingest_jobs.shutdown)
            if app.state.knowledge_bases is not None:
                app.state.knowledge_bases.close_journals()
            if rag_type == "advanced":
                rag.close_transaction_journal()
                rag.vector_store.close()

    app = FastAPI(
        lifespan=lifespan,
        title="Ultimate RAG API",
        description="RESTful API for Retrieval-Augmented Generation with Streaming & Tracing",
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(BodyLimitMiddleware, max_bytes=max_body_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=cors_origins != ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Initialize Langfuse Tracer
    # External tracing includes prompts, retrieved content and model outputs.
    # Explicit opt-in is required in production; local behavior is unchanged.
    tracer = LangfuseTracer(enabled=False if production and not config.get_bool(
        "ALLOW_EXTERNAL_TRACING", default=False) else None)

    @app.middleware("http")
    async def api_guard(request: Request, call_next):
        """Optional API-key auth plus sliding-window rate limiting."""
        path = request.url.path
        if path in public_paths and (not production or path in {"/health", "/ready"}):
            return await call_next(request)
        length = request.headers.get("content-length")
        if length is not None:
            try:
                size = int(length)
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
            if size < 0 or size > max_body_bytes:
                return JSONResponse(status_code=413, content={"detail": "Request body exceeds limit"})

        identity = request.client.host if request.client else "anonymous"
        # Chat sessions belong to the key that started them; without auth, to anyone.
        request.state.owner = None
        request.state.kbs = None  # knowledge bases the caller may use (None: all)

        if enable_auth:
            api_key = _extract_api_key(request)
            digest = hashlib.sha256((api_key or "").encode()).digest()
            role = next((role for key, role in key_roles.items()
                         if hmac.compare_digest(key, digest)), None)
            if role is None:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Missing or invalid API key"},
                )
            # A read key can query and inspect, not mutate. Deletion is admin-only.
            write = request.method == "POST" and path in {"/documents", "/ingest"}
            destructive = request.method == "DELETE"
            if (destructive and role != "admin") or (write and role == "read"):
                return JSONResponse(status_code=403, content={"detail": "Insufficient permissions"})
            identity = digest.hex()
            request.state.owner = digest.hex()[:32]
            # With KB_ACCESS, a key not listed reaches the default knowledge base only.
            if kb_access:
                request.state.kbs = kb_access.get(api_key, {DEFAULT_KB})

        if getattr(app.state.rag, "index_recovery_required", False) is True:
            return JSONResponse(status_code=503, content={"detail": "Index recovery required"})
        if app.state.ingest_jobs.recovery_blocked and not (
            request.method == "GET" and (path == "/ingest" or path.startswith("/ingest/"))
        ):
            return JSONResponse(status_code=503, content={"detail": "Ingestion recovery required"})
        if not rate_limiter.is_allowed(identity):
            reset_in = rate_limiter.get_reset_time(identity)
            headers = {}
            if reset_in is not None:
                headers["Retry-After"] = str(max(1, int(reset_in)))
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers=headers,
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(rate_limit)
        response.headers["X-RateLimit-Remaining"] = str(
            rate_limiter.get_remaining(identity)
        )
        return response

    # Reject unsupported values instead of silently running the wrong pipeline.
    if rag_type not in {"advanced", "naive"}:
        raise ValueError("Unsupported API RAG pipeline")
    if production and (vector_store_provider != "qdrant" or rag_type != "advanced"):
        raise ValueError("Production API requires Advanced RAG and Qdrant")
    if production and vector_store_url and (not vector_store_api_key or len(vector_store_api_key) < 32):
        raise ValueError("Production remote Qdrant requires a strong API key")
    if production and vector_store_url == ":memory:":
        raise ValueError("Production cannot use an in-memory Qdrant index")
    if production and kwargs.get("use_web_search"):
        raise ValueError("Production web fallback requires a separate security review")
    # Initialize RAG
    rag_settings = dict(
        llm_provider=llm_provider,
        llm_model=llm_model,
        embedding_provider=embedding_provider,
        embedding_model=embedding_model,
        vector_store_provider=vector_store_provider,
        collection_name=collection_name,
        persist_directory=persist_directory,
        vector_store_url=vector_store_url,
        vector_store_api_key=vector_store_api_key,
        **kwargs,
    )
    if rag_type == "advanced":
        rag_settings.update(
            strict_restore=production,
            transaction_journal_path=journal_path,
            secure_generation=production,
        )
        rag = AdvancedRAG(**rag_settings)
    else:
        rag = NaiveRAG(**rag_settings)

    # Store RAG instance and tracer
    app.state.rag = rag
    app.state.rag_type = rag_type
    app.state.tracer = tracer
    app.state.ox_llm = LLMManager(
        provider="openai",
        model=ox_model,
        api_key=ox_api_key,
        base_url=ox_base_url,
        temperature=ox_temperature,
    )
    app.state.ox_configured = bool(ox_api_key)
    app.state.chat_sessions = chat_sessions
    app.state.kb_factory = lambda **shared: AdvancedRAG(**{**rag_settings, **shared})
    app.state.knowledge_bases = None
    # Serialize registry creation and job admission with collection deletion.
    kb_lock = threading.RLock()

    def knowledge_bases() -> KnowledgeBases:
        with kb_lock:
            kbs = app.state.knowledge_bases
            if kbs is None or kbs.default is not app.state.rag:
                kbs = app.state.knowledge_bases = KnowledgeBases(
                    app.state.rag, lambda **shared: app.state.kb_factory(**shared),
                )
            return kbs

    spool_root = None
    if job_state_path and rag_type == "advanced":
        spool_root = Path(job_state_path).resolve().parent / "ingest-spool"
        spool_root.mkdir(mode=0o700, parents=True, exist_ok=True)

    # Versioned directory names distinguish a damaged new record from a
    # legacy upload that never had a digest manifest.
    spool_prefix = "rag-ingest-v2-"

    def recover_upload(job):
        name = job["payload_dir"]
        if not spool_root or not name.startswith("rag-ingest-") or Path(name).name != name:
            raise ValueError("Invalid recovery directory")
        directory = spool_root / name
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Recovery directory unavailable")
        names = job["files"]
        if (not isinstance(names, list) or not names or len(names) != len(set(names))
                or set(names) != {p.name for p in directory.iterdir()}):
            raise ValueError("Recovery file inventory differs from the job")
        digests = None
        if name.startswith(spool_prefix) or "payload_manifest" in job:
            manifest = job.get("payload_manifest")
            if (not isinstance(manifest, dict) or set(manifest) != {"kb", "sha256"}
                    or manifest["kb"] != job["kb"] or not valid_upload_digests(names, manifest["sha256"])):
                raise ValueError("Invalid upload manifest")
            digests = manifest["sha256"]
        paths = {}
        for filename in names:
            if _safe_upload_name(filename) != filename:
                raise ValueError("Invalid recovery filename")
            path = directory / filename
            if path.is_symlink() or not path.is_file():
                raise ValueError("Recovery file unavailable")
            paths[filename] = path

        def replay():
            target = knowledge_bases().get(job["kb"], create=True)
            return target.add_files(paths, expected_sha256=digests)

        return replay, lambda: shutil.rmtree(directory, ignore_errors=True)

    app.state.ingest_jobs = IngestJobs(
        max_jobs=config.get_int("INGEST_JOBS_KEPT", default=100),
        max_pending=job_limit, state_path=job_state_path, expose_errors=not production,
        recover=recover_upload if spool_root else None,
    )

    # ========================================================================
    # Endpoints
    # ========================================================================

    def may_use(http: Request, name: str) -> bool:
        allowed = getattr(http.state, "kbs", None)
        return allowed is None or "*" in allowed or name in allowed

    def pipeline_for(http: Request, kb: Optional[str], create: bool = False):
        """The pipeline of a knowledge base the caller may use; 404 otherwise."""
        name = kb or DEFAULT_KB
        if not may_use(http, name):
            raise HTTPException(status_code=404, detail=f"Unknown knowledge base: {name}")
        if name == DEFAULT_KB:
            return app.state.rag
        if app.state.rag_type != "advanced":
            raise HTTPException(status_code=501, detail="Knowledge bases need the advanced pipeline")
        try:
            rag = knowledge_bases().get(name, create=create)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        if rag is None:
            raise HTTPException(status_code=404, detail=f"Unknown knowledge base: {name}")
        if rag.index_recovery_required:
            raise HTTPException(status_code=503, detail="Index recovery required")
        return rag

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    async def health_check():
        """Health check endpoint."""
        return HealthResponse(
            status="healthy",
            version=__version__,
            rag_type=app.state.rag_type,
            num_documents=app.state.rag.num_documents,
            tracing_enabled=app.state.tracer.enabled,
        )

    @app.get("/ready", tags=["Health"])
    async def readiness_check():
        """Readiness check for container orchestration."""
        vector_config = getattr(app.state.rag.vector_store, "config", None)
        vector_provider = getattr(vector_config, "provider", "unknown")
        checks = {
            "rag_initialized": app.state.rag is not None,
            "vector_store_provider": vector_provider,
        }

        kbs = app.state.knowledge_bases
        if (getattr(app.state.rag, "index_recovery_required", False) is True
                or (kbs is not None and kbs.recovery_required)):
            return JSONResponse(status_code=503, content={
                "status": "not_ready", "checks": {"index_recovery": "required"},
            })
        if app.state.ingest_jobs.recovery_blocked:
            return JSONResponse(status_code=503, content={
                "status": "not_ready", "checks": {"ingestion_recovery": "required"},
            })
        if vector_provider == "qdrant":
            try:
                # Same client the RAG uses: server, embedded on-disk or in-memory.
                health = app.state.rag.vector_store.health()
                checks["qdrant"] = "ready"
                checks["qdrant_points"] = health.get("points")
            except Exception as e:
                checks["qdrant"] = "unavailable"
                return JSONResponse(
                    status_code=503,
                    content={
                        "status": "not_ready",
                        "checks": checks,
                        "detail": error_detail(e),
                    },
                )

        return {"status": "ready", "checks": checks}

    @app.get("/ox/status", tags=["Ox AI"])
    async def ox_status():
        """Report local Ox configuration without calling or exposing credentials."""
        return {
            "status": "configured" if app.state.ox_configured else "not_configured",
            "configured": app.state.ox_configured,
            "provider": "openrouter",
            "model": app.state.ox_llm.config.model,
            "modalities": ["text", "image", "video"],
        }

    @app.post("/query", response_model=QueryResponse, tags=["RAG"])
    def query_rag(request: QueryRequest, http: Request):
        """
        Query the RAG system synchronously.
        """
        rag = pipeline_for(http, request.kb)
        trace_input = {"question": request.question, "k": request.k, "filter": request.filter, "kb": request.kb}
        with app.state.tracer.trace("query", input=trace_input) as trace:
            try:
                if app.state.rag_type == "advanced":
                    result = rag.query_detailed(
                        question=request.question,
                        k=request.k,
                        transform_query=request.transform_query,
                        grade_documents=request.grade_documents,
                        filter=request.filter,
                    )
                    res = QueryResponse(
                        answer=result["answer"],
                        sources=result["relevant_docs"],
                        citations=result.get("citations", result["relevant_docs"]),
                        transformed_query=result.get("transformed_query"),
                        abstained=bool(result.get("abstained")),
                    )
                else:
                    result = rag.query_with_sources(
                        question=request.question,
                        k=request.k,
                        filter=request.filter,
                    )
                    citations = [
                        {
                            "source_id": f"S{i}",
                            "source": source.get("metadata", {}).get("source", f"Document {i}"),
                            **source,
                        }
                        for i, source in enumerate(result["sources"], 1)
                    ]
                    res = QueryResponse(
                        answer=result["answer"],
                        sources=result["sources"],
                        citations=citations,
                    )

                trace.update(output=res.answer)
                return res
            except Exception as e:
                logger.error("Query failed (%s)", type(e).__name__)
                trace.update(output=f"error: {type(e).__name__}")
                raise HTTPException(status_code=500, detail=error_detail(e))

    @app.post("/query/stream", tags=["RAG"])
    async def query_rag_stream(request: QueryRequest, http: Request):
        """
        Stream the answer with Server-Sent Events.

        Events, each ``data: {json}``:
        - ``{"status": "sources", "sources": [...], "transformed_query", "abstained"}``:
          the passages of the prompt, labelled [S1], [S2]... as the answer cites them
        - ``{"status": "generating", "chunk": "..."}``: answer tokens
        - ``{"status": "done", "citations": [...], "invalid_citations": [...]}``:
          the sources the answer cites ([S#]); every source when it cites none
        - ``{"status": "error", "detail": "..."}``

        Retrieval runs once, in a worker thread, with the same options as /query;
        tokens are read in worker threads too, so the event loop never blocks.
        """
        trace_input = {"question": request.question, "k": request.k, "filter": request.filter, "kb": request.kb}
        rag = pipeline_for(http, request.kb)

        async def sse_event_generator():
            # Opened inside the generator: steps run in worker threads during
            # the stream (retrieval, the LLM call) nest under this trace.
            with app.state.tracer.trace("query_stream", input=trace_input) as trace:
                # aclosing: a client that goes away closes the token stream at once.
                async with aclosing(stream_events(trace)) as events:
                    async for event in events:
                        yield event

        async def stream_events(trace):
            try:
                if app.state.rag_type == "advanced":
                    prepared = await asyncio.to_thread(
                        rag.prepare,
                        request.question,
                        k=request.k,
                        transform_query=request.transform_query,
                        grade_documents=request.grade_documents,
                        filter=request.filter,
                    )
                    sources = rag.sources_for(prepared)
                    yield _sse({
                        "status": "sources",
                        "sources": sources,
                        "transformed_query": None if prepared.cache_hit else prepared.search_query,
                        "abstained": prepared.abstained,
                    })
                    parts = []
                    async for token in _iterate_in_thread(rag.stream_prepared(prepared)):
                        parts.append(token)
                        yield _sse({"status": "generating", "chunk": token})
                    answer = "".join(parts)
                    citations, invalid = rag.cited_sources(answer, sources)
                else:
                    # No token streaming here: one retrieval, the whole answer at once.
                    result = await asyncio.to_thread(
                        rag.query_with_sources, request.question, k=request.k, filter=request.filter,
                    )
                    sources = result["sources"]
                    yield _sse({"status": "sources", "sources": sources})
                    answer = result["answer"]
                    yield _sse({"status": "generating", "chunk": answer})
                    citations, invalid = sources, []

                yield _sse({"status": "done", "citations": citations, "invalid_citations": invalid})
                trace.update(output=answer)
            except Exception as e:
                logger.error("Streaming error (%s)", type(e).__name__)
                yield _sse({"status": "error", "detail": error_detail(e)})
                trace.update(output=f"error: {type(e).__name__}")

        return StreamingResponse(sse_event_generator(), media_type="text/event-stream")

    def chat_for(request: Request, body: ChatRequest) -> tuple:
        """The chat over a knowledge base's pipeline, and who the caller's sessions belong to."""
        if app.state.rag_type != "advanced":
            raise HTTPException(status_code=501, detail="Chat needs the advanced pipeline")
        owner = request.state.owner
        sessions = app.state.chat_sessions
        kb = body.kb
        if body.session_id:
            kb = kb or sessions.knowledge_base(body.session_id, owner)
            if not sessions.available(body.session_id, owner, kb=kb or DEFAULT_KB):
                raise HTTPException(status_code=404, detail="Unknown session")
        kb = kb or DEFAULT_KB
        chat = ChatRAG(pipeline_for(request, kb), sessions, history_turns=chat_history_turns, kb=kb)
        return chat, owner

    @app.post("/chat", response_model=ChatResponse, tags=["Chat"])
    def chat_message(body: ChatRequest, request: Request):
        """
        Answer one message of a conversation.

        Without ``session_id`` a new conversation starts; send the returned
        ``session_id`` with the next message. A follow-up is rewritten into a
        standalone question from the last turns (one more LLM call), which is
        then answered like /query. Sessions expire after CHAT_SESSION_TTL
        seconds unused; with API keys on, only the key that started a session
        can use it.
        """
        chat, owner = chat_for(request, body)
        trace_input = {"message": body.message, "session_id": body.session_id, "filter": body.filter, "kb": chat.kb}
        with app.state.tracer.trace("chat", input=trace_input) as trace:
            try:
                result = chat.chat(
                    body.message, session_id=body.session_id, owner=owner,
                    k=body.k, grade_documents=body.grade_documents, filter=body.filter,
                )
            except PermissionError:
                raise HTTPException(status_code=404, detail="Unknown session")
            except Exception as e:
                logger.error("Chat failed (%s)", type(e).__name__)
                trace.update(output=f"error: {type(e).__name__}")
                raise HTTPException(status_code=500, detail=error_detail(e))
            trace.update(output=result["answer"])
        return ChatResponse(
            session_id=result["session_id"],
            question=result["question"],
            answer=result["answer"],
            sources=result["relevant_docs"],
            citations=result.get("citations", result["relevant_docs"]),
            abstained=bool(result.get("abstained")),
        )

    @app.post("/chat/stream", tags=["Chat"])
    async def chat_stream(body: ChatRequest, request: Request):
        """
        Stream the answer to one message of a conversation (Server-Sent Events).

        Events as for /query/stream; the first (``"status": "sources"``) also
        carries ``session_id`` and ``question``. The turn joins the session
        once the answer is complete.
        """
        chat, owner = chat_for(request, body)
        rag = chat.rag

        async def events():
            try:
                session_id, question, prepared = await asyncio.to_thread(
                    chat.prepare, body.message, body.session_id, owner,
                    k=body.k, grade_documents=body.grade_documents, filter=body.filter,
                )
                sources = rag.sources_for(prepared)
                yield _sse({
                    "status": "sources", "session_id": session_id, "question": question,
                    "sources": sources, "abstained": prepared.abstained,
                })
                parts = []
                async for token in _iterate_in_thread(rag.stream_prepared(prepared)):
                    parts.append(token)
                    yield _sse({"status": "generating", "chunk": token})
                answer = "".join(parts)
                citations, invalid = rag.cited_sources(answer, sources)
                await asyncio.to_thread(chat.record, session_id, body.message, question, answer, citations, owner)
                yield _sse({"status": "done", "citations": citations, "invalid_citations": invalid})
            except Exception as e:
                logger.error("Chat streaming error (%s)", type(e).__name__)
                yield _sse({"status": "error", "detail": error_detail(e)})

        return StreamingResponse(events(), media_type="text/event-stream")

    @app.get("/chat/{session_id}", tags=["Chat"])
    def chat_history(session_id: str, request: Request):
        """The turns of a conversation: message, standalone question, answer, cited sources."""
        owner = getattr(request.state, "owner", None)
        kb = app.state.chat_sessions.knowledge_base(session_id, owner)
        if kb is None or not may_use(request, kb):
            raise HTTPException(status_code=404, detail="Unknown session")
        turns = ChatRAG(None, app.state.chat_sessions, kb=kb).history(session_id, owner)
        if turns is None:
            raise HTTPException(status_code=404, detail="Unknown session")
        return {"session_id": session_id, "turns": turns}

    @app.delete("/chat/{session_id}", tags=["Chat"])
    def chat_delete(session_id: str, request: Request):
        """Forget a conversation."""
        owner = getattr(request.state, "owner", None)
        kb = app.state.chat_sessions.knowledge_base(session_id, owner)
        if kb is None or not may_use(request, kb) or not app.state.chat_sessions.delete(session_id, owner, kb=kb):
            raise HTTPException(status_code=404, detail="Unknown session")
        return {"status": "deleted", "session_id": session_id}

    def require_ox_configuration() -> None:
        """Fail before provider access when the dedicated Ox key is absent."""
        if not app.state.ox_configured:
            raise HTTPException(
                status_code=503,
                detail="Ox AI is not configured. Set OPENROUTER_API_KEY.",
            )

    def format_retrieved_documents(docs) -> tuple[str, List[Dict[str, Any]]]:
        """Build citation-ready context shared by the dedicated Ox text route."""
        context_parts = []
        sources = []
        for index, doc in enumerate(docs, 1):
            metadata = doc.metadata or {}
            source = (
                metadata.get("source")
                or metadata.get("file_name")
                or metadata.get("url")
                or f"Document {index}"
            )
            context_parts.append(f"[S{index}] Source: {source}\n{doc.page_content}")
            sources.append({
                "source_id": f"S{index}",
                "source": source,
                "content": (
                    doc.page_content[:300] + "..."
                    if len(doc.page_content) > 300
                    else doc.page_content
                ),
                "metadata": metadata,
            })
        return "\n\n".join(context_parts), sources

    async def prepare_multimodal_uploads(
        files: List[UploadFile],
    ) -> tuple[List[Dict[str, str]], List[Dict[str, Any]]]:
        """Validate uploads and turn them into provider-compatible data URLs."""
        if not files:
            raise HTTPException(status_code=400, detail="At least one media file is required")
        if len(files) > max_multimodal_files:
            raise HTTPException(
                status_code=413,
                detail=f"At most {max_multimodal_files} media files are allowed",
            )

        media = []
        media_metadata = []
        total_size = 0
        for upload in files:
            media_type, content_type = _normalize_media_content_type(
                upload.filename,
                upload.content_type,
            )
            content = await _read_upload_limited(upload, max_upload_size_bytes)
            if not content:
                raise HTTPException(
                    status_code=400,
                    detail=f"File '{_safe_upload_name(upload.filename)}' is empty",
                )

            total_size += len(content)
            if total_size > max_multimodal_total_size_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=(
                        "Combined media size exceeds "
                        f"{max_multimodal_total_size_mb} MB limit"
                    ),
                )

            encoded = base64.b64encode(content).decode("ascii")
            media.append({
                "type": media_type,
                "url": f"data:{content_type};base64,{encoded}",
            })
            media_metadata.append({
                "name": _safe_upload_name(upload.filename),
                "type": media_type,
                "content_type": content_type,
                "size_bytes": len(content),
                "source": "upload",
            })
        return media, media_metadata

    def prepare_multimodal_urls(
        request: MultimodalURLRequest,
    ) -> tuple[List[Dict[str, str]], List[Dict[str, Any]]]:
        """Validate remote references without fetching them on this server."""
        if production:
            # Provider-side fetching and redirects are outside our egress controls.
            raise HTTPException(status_code=403, detail="Remote media URLs disabled in production; upload media instead")
        if len(request.media) > max_multimodal_files:
            raise HTTPException(
                status_code=413,
                detail=f"At most {max_multimodal_files} media URLs are allowed",
            )
        media = [
            {"type": item.type, "url": _validate_remote_media_url(item.url)}
            for item in request.media
        ]
        metadata = [{"type": item.type, "source": "url"} for item in request.media]
        return media, metadata

    async def execute_multimodal_query(
        rag,
        question: str,
        media: List[Dict[str, str]],
        media_metadata: List[Dict[str, Any]],
        k: int,
        use_retrieval: bool,
        llm: Optional[LLMManager] = None,
        trace_name: str = "query_rag_multimodal",
    ) -> MultimodalQueryResponse:
        """Run the shared multimodal RAG path without logging media payloads."""
        question = question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="Question cannot be empty")
        if not hasattr(rag, "query_multimodal"):
            raise HTTPException(
                status_code=501,
                detail="The configured RAG pipeline does not support multimodal queries",
            )

        trace = app.state.tracer.start_trace(
            name=trace_name,
            input_data={
                "question": question,
                "media_count": len(media),
                "use_retrieval": use_retrieval,
            },
        )
        try:
            query_kwargs = {
                "question": question,
                "media": media,
                "k": k,
                "use_retrieval": use_retrieval,
            }
            if llm is not None:
                query_kwargs["llm"] = llm
            result = await asyncio.to_thread(
                rag.query_multimodal,
                **query_kwargs,
            )
            response = MultimodalQueryResponse(
                answer=result["answer"],
                sources=result.get("sources", []),
                citations=result.get("citations", result.get("sources", [])),
                media=media_metadata,
                model=result.get("model"),
            )
            app.state.tracer.end_trace(trace, output=response.answer)
            return response
        except HTTPException:
            raise
        except Exception as e:
            error_name = type(e).__name__
            logger.error("Multimodal provider request failed (%s)", error_name)
            app.state.tracer.end_trace(trace, output=f"Provider error: {error_name}")
            raise HTTPException(
                status_code=502,
                detail=f"Multimodal provider request failed ({error_name})",
            )

    @app.post(
        "/query/multimodal",
        response_model=MultimodalQueryResponse,
        tags=["Multimodal"],
    )
    async def query_multimodal_upload(
        http: Request,
        question: str = Form(..., min_length=1),
        kb: Optional[str] = Form(default=None, pattern=KB_PATTERN),
        files: List[UploadFile] = File(...),
        k: int = Form(default=5, ge=1, le=50),
        use_retrieval: bool = Form(default=True),
    ):
        """Analyze uploaded images/videos and optionally enrich with RAG context."""
        try:
            rag = pipeline_for(http, kb)
            media, media_metadata = await prepare_multimodal_uploads(files)
            return await execute_multimodal_query(
                rag,
                question.strip(),
                media,
                media_metadata,
                k,
                use_retrieval,
            )
        finally:
            for upload in files:
                try:
                    await upload.close()
                except Exception:
                    pass

    @app.post(
        "/query/multimodal/url",
        response_model=MultimodalQueryResponse,
        tags=["Multimodal"],
    )
    async def query_multimodal_url(request: MultimodalURLRequest, http: Request):
        """Analyze public image/video URLs without downloading them in this API."""
        media, media_metadata = prepare_multimodal_urls(request)
        return await execute_multimodal_query(
            pipeline_for(http, request.kb),
            request.question.strip(),
            media,
            media_metadata,
            request.k,
            request.use_retrieval,
        )

    @app.post("/ox/chat", response_model=OxQueryResponse, tags=["Ox AI"])
    async def ox_chat(request: OxChatRequest, http: Request):
        """Ask Ox Alpha a text question, optionally grounded in this RAG index."""
        require_ox_configuration()
        rag = pipeline_for(http, request.kb)
        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="Question cannot be empty")

        trace = app.state.tracer.start_trace(
            name="ox_chat",
            input_data={
                "question": question,
                "use_retrieval": request.use_retrieval,
            },
        )
        try:
            docs = []
            if request.use_retrieval and rag.num_chunks:
                docs = await asyncio.to_thread(
                    rag.retrieve,
                    question,
                    k=request.k,
                )
            context, sources = format_retrieved_documents(docs)
            prompt = (
                "Answer the user's question accurately. "
                "Use the RAG context when it is relevant and cite its source IDs "
                "such as [S1]. Do not invent citations.\n\n"
                f"RAG context:\n{context or '(no retrieved context)'}\n\n"
                f"User question:\n{question}"
            )
            options = {"system_prompt": EVIDENCE_POLICY} if production else {}
            answer = await asyncio.to_thread(app.state.ox_llm.generate, prompt, **options)
            response = OxQueryResponse(
                answer=answer,
                sources=sources,
                citations=sources,
                model=app.state.ox_llm.config.model,
            )
            app.state.tracer.end_trace(trace, output=response.answer)
            return response
        except HTTPException:
            raise
        except Exception as e:
            error_name = type(e).__name__
            logger.error("Ox provider request failed (%s)", error_name)
            app.state.tracer.end_trace(trace, output=f"Provider error: {error_name}")
            raise HTTPException(
                status_code=502,
                detail=f"Ox provider request failed ({error_name})",
            )

    @app.post(
        "/ox/analyze",
        response_model=MultimodalQueryResponse,
        tags=["Ox AI"],
    )
    async def ox_analyze_upload(
        http: Request,
        question: str = Form(..., min_length=1),
        kb: Optional[str] = Form(default=None, pattern=KB_PATTERN),
        files: List[UploadFile] = File(...),
        k: int = Form(default=5, ge=1, le=50),
        use_retrieval: bool = Form(default=True),
    ):
        """Analyze uploaded images/videos with Ox Alpha and optional RAG context."""
        require_ox_configuration()
        try:
            rag = pipeline_for(http, kb)
            media, media_metadata = await prepare_multimodal_uploads(files)
            return await execute_multimodal_query(
                rag,
                question.strip(),
                media,
                media_metadata,
                k,
                use_retrieval,
                llm=app.state.ox_llm,
                trace_name="ox_analyze_upload",
            )
        finally:
            for upload in files:
                try:
                    await upload.close()
                except Exception:
                    pass

    @app.post(
        "/ox/analyze/url",
        response_model=MultimodalQueryResponse,
        tags=["Ox AI"],
    )
    async def ox_analyze_url(request: MultimodalURLRequest, http: Request):
        """Analyze public image/video URLs with Ox Alpha and optional RAG context."""
        require_ox_configuration()
        media, media_metadata = prepare_multimodal_urls(request)
        return await execute_multimodal_query(
            pipeline_for(http, request.kb),
            request.question.strip(),
            media,
            media_metadata,
            request.k,
            request.use_retrieval,
            llm=app.state.ox_llm,
            trace_name="ox_analyze_url",
        )

    @app.post("/documents", response_model=DocumentResponse, tags=["Documents"])
    def add_documents(request: DocumentRequest, http: Request):
        """Add text documents to a knowledge base (a new name creates it)."""
        if sum(len(text.encode("utf-8")) for text in request.texts) > max_ingest_bytes:
            raise HTTPException(status_code=413, detail="Text documents exceed total size limit")
        if request.metadatas is not None and len(request.metadatas) != len(request.texts):
            raise HTTPException(status_code=422, detail="Metadata count must equal text count")
        rag = pipeline_for(http, request.kb, create=True)
        try:
            num_chunks = rag.add_texts(
                texts=request.texts,
                metadatas=request.metadatas,
            )
            return DocumentResponse(
                status="success",
                message=f"Added {num_chunks} chunks from {len(request.texts)} documents",
                count=num_chunks,
            )
        except Exception as e:
            logger.error("Add documents failed (%s)", type(e).__name__)
            raise HTTPException(status_code=500, detail=error_detail(e))

    @app.get("/documents", tags=["Documents"])
    def list_documents(
        http: Request,
        kb: Optional[str] = Query(default=None, pattern=KB_PATTERN, description="Knowledge base"),
    ):
        """
        The indexed documents of a knowledge base: counts, and one entry per
        document (source, file name, chunks, whether it has a card) with the
        advanced pipeline.
        """
        rag = pipeline_for(http, kb)
        listing = {"num_documents": rag.num_documents, "num_chunks": rag.num_chunks}
        if hasattr(rag, "list_documents"):
            listing["documents"] = rag.list_documents()
        return listing

    @app.delete("/documents", response_model=DocumentResponse, tags=["Documents"])
    def delete_documents(request: DeleteDocumentsRequest, http: Request):
        """
        Remove the documents a metadata filter matches, with their cards and
        graph entries. An uploaded file is ``{"file_name": "<name>"}``.
        """
        rag = pipeline_for(http, request.kb)
        if not hasattr(rag, "delete_documents"):
            raise HTTPException(status_code=501, detail="This pipeline cannot delete documents")
        try:
            removed = rag.delete_documents(request.filter)
        except IncompleteRecordDeletion as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        except Exception as e:
            logger.error("Delete documents failed (%s)", type(e).__name__)
            raise HTTPException(status_code=500, detail=error_detail(e))
        if not removed:
            raise HTTPException(status_code=404, detail="No indexed document matches the filter")
        return DocumentResponse(
            status="success",
            message=f"Removed {removed} chunks",
            count=removed,
        )

    @app.post("/ingest", response_model=IngestJob, status_code=202, tags=["Documents"])
    async def ingest_files(
        response: Response,
        http: Request,
        files: List[UploadFile] = File(...),
        kb: Optional[str] = Form(
            default=None, pattern=KB_PATTERN,
            description="Knowledge base to add to (created when new; default: the default one)",
        ),
        wait: bool = Query(
            default=False,
            description="Wait until the files are indexed (200) instead of returning the queued job (202)",
        ),
    ):
        """
        Upload files; a background job loads (OCR included), embeds and indexes them.

        Each file is indexed under its name: its source is ``upload/<name>`` and
        ``{"file_name": "<name>"}`` filters on it. Uploading a name again
        replaces the earlier version. Poll ``GET /ingest/{job_id}`` for the
        outcome; queries keep working while a job runs.
        """
        if not may_use(http, kb or DEFAULT_KB):
            raise HTTPException(status_code=404, detail=f"Unknown knowledge base: {kb}")
        if len(files) > max_ingest_files:
            raise HTTPException(status_code=413, detail="Too many ingestion files")
        names = [_safe_upload_name(file.filename) for file in files]
        if len(set(names)) != len(names):
            raise HTTPException(status_code=400, detail="Duplicate file names in one upload")
        unsupported = [
            name for name in names
            if Path(name).suffix.lower() not in DocumentLoader.SUPPORTED_EXTENSIONS
        ]
        if unsupported:
            raise HTTPException(
                status_code=415,
                detail=f"Unsupported file type: {', '.join(unsupported)}",
            )

        upload_dir = Path(tempfile.mkdtemp(prefix=spool_prefix, dir=spool_root))
        try:
            paths = {}
            digests = {}
            total = 0
            for file, name in zip(files, names):
                content = await _read_upload_limited(file, min(max_upload_size_bytes, max_ingest_bytes - total))
                total += len(content)
                if not content:
                    raise HTTPException(status_code=400, detail="Empty ingestion file")
                path = upload_dir / name
                try:
                    handle = path.open("xb")
                except FileExistsError:
                    raise HTTPException(status_code=400, detail="Duplicate file names in one upload") from None
                with handle:
                    handle.write(content)
                    if spool_root:
                        handle.flush()
                        os.fsync(handle.fileno())
                paths[name] = path
                digests[name] = hashlib.sha256(content).hexdigest()
        except BaseException:
            shutil.rmtree(upload_dir, ignore_errors=True)
            raise
        finally:
            for file in files:
                try:
                    await file.close()
                except Exception:
                    pass

        jobs = app.state.ingest_jobs
        try:
            with kb_lock:
                rag = pipeline_for(http, kb, create=True)

                def work():
                    if app.state.rag_type == "advanced":
                        return rag.add_files(paths, expected_sha256=digests)
                    return rag.add_documents([str(path) for path in paths.values()])

                job, future = jobs.submit(
                    work, names, cleanup=lambda: shutil.rmtree(upload_dir, ignore_errors=True),
                    payload_dir=upload_dir.name if spool_root else None,
                    payload_sha256=digests if spool_root else None,
                    kb=kb or DEFAULT_KB,
                )
        except QueueFull:
            shutil.rmtree(upload_dir, ignore_errors=True)
            raise HTTPException(status_code=429, detail="Ingestion queue full")
        except Exception:
            shutil.rmtree(upload_dir, ignore_errors=True)
            raise
        if not wait:
            response.headers["Location"] = f"/ingest/{job['job_id']}"
            return job

        # A disconnected wait=true client must not cancel accepted queued work.
        job = await asyncio.shield(asyncio.wrap_future(future))
        if job["status"] == "failed":
            raise HTTPException(status_code=500, detail=job["error"])
        response.status_code = 200
        return job

    @app.get("/ingest/{job_id}", response_model=IngestJob, tags=["Documents"])
    async def ingest_job_status(job_id: str, http: Request):
        """Status of an ingestion job."""
        job = app.state.ingest_jobs.get(job_id)
        if job is None or not may_use(http, job["kb"]):
            raise HTTPException(status_code=404, detail="Unknown ingestion job")
        return job

    @app.get("/ingest", response_model=List[IngestJob], tags=["Documents"])
    async def list_ingest_jobs(http: Request):
        """Recent ingestion jobs, newest first."""
        return [job for job in app.state.ingest_jobs.list() if may_use(http, job["kb"])]

    @app.get("/kbs", tags=["Knowledge bases"])
    def list_knowledge_bases(http: Request):
        """The knowledge bases the caller may use, with their counts."""
        if app.state.rag_type != "advanced":
            if not may_use(http, DEFAULT_KB):
                return {"knowledge_bases": []}
            rag = app.state.rag
            return {"knowledge_bases": [
                {"name": DEFAULT_KB, "documents": rag.num_documents, "chunks": rag.num_chunks},
            ]}
        kbs = knowledge_bases()
        return {"knowledge_bases": [kbs.stats(name) for name in kbs.names() if may_use(http, name)]}

    @app.delete("/kbs/{name}", tags=["Knowledge bases"])
    def drop_knowledge_base(name: str, http: Request):
        """Delete a knowledge base with all its documents (not the default one)."""
        if name == DEFAULT_KB:
            raise HTTPException(
                status_code=400,
                detail="The default knowledge base cannot be dropped; DELETE /documents empties it",
            )
        if not may_use(http, name) or app.state.rag_type != "advanced":
            raise HTTPException(status_code=404, detail=f"Unknown knowledge base: {name}")
        try:
            with kb_lock:
                if any(job["kb"] == name and not job.get("finished_at")
                       for job in app.state.ingest_jobs.list()):
                    raise HTTPException(status_code=409, detail="Ingestion in progress")
                dropped = knowledge_bases().drop(name)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        if not dropped:
            raise HTTPException(status_code=404, detail=f"Unknown knowledge base: {name}")
        return {"status": "dropped", "name": name}

    @app.post("/search", tags=["RAG"])
    def search_documents(
        http: Request,
        query: str = Query(..., description="Search query"),
        kb: Optional[str] = Query(default=None, pattern=KB_PATTERN, description="Knowledge base"),
        k: int = Query(default=5, ge=1, le=50, description="Number of results"),
        filter: Optional[Dict[str, Any]] = Body(
            default=None, embed=True,
            description='Optional JSON body {"filter": {...}}: metadata filter',
        ),
    ):
        """Search for relevant documents without generating an answer."""
        rag = pipeline_for(http, kb)
        try:
            docs = rag.retrieve(query, k=k, filter=filter)
            results = [
                SearchResult(content=doc.page_content, metadata=doc.metadata)
                for doc in docs
            ]
            return {"results": results, "count": len(results)}
        except Exception as e:
            logger.error("Search failed (%s)", type(e).__name__)
            raise HTTPException(status_code=500, detail=error_detail(e))

    return app


# Default application instance for uvicorn
app = create_app(rag_type="advanced", **pipeline_settings(Config()))
