"""
MCP server: the knowledge base as tools for AI agents
=====================================================

Claude Code, Claude Desktop or any other MCP client searches the index and
reads documents through tools, then writes the answer itself: the server never
calls an LLM to search (the model that calls RAG answers, as in the
benchmark). It builds the same pipeline as the API from the environment
(``.env``, see ``pipeline_settings``), so both serve one index.

Tools:
    search            passages ranked by hybrid search and the reranker, with
                      document cards and graph context when they rank in the top k
    list_documents    what the index holds, optionally with each document's card
    read_document     the indexed text of one document, page by page
    add_documents     index local files (only with --allow-write)
    delete_documents  remove documents by metadata (only with --allow-write)

Run over stdio, as Claude Code starts it (from the repository folder):
    claude mcp add rag -- py -m src.mcp_server
Over HTTP:
    py -m src.mcp_server --transport streamable-http --port 8001

Needs the ``mcp`` extra. Stop the API before serving the same index,
including with a Qdrant server. Both owners must use the same journal.
"""

import argparse
import hashlib
import json
import logging
import sys
import threading
from contextlib import ExitStack, asynccontextmanager, contextmanager
from functools import wraps
from pathlib import Path
from typing import Annotated, Any, Callable, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    MCP_V1 = False
except ImportError:  # mcp 1.x, e.g. beside packages that pin it
    from mcp.server.fastmcp import FastMCP as MCPServer
    from mcp.server.fastmcp.exceptions import ToolError
    MCP_V1 = True
from mcp.types import ToolAnnotations

from src.core.document_loader import source_digest, source_position
from src.core.index_transaction import IndexRecoveryRequired

logger = logging.getLogger(__name__)

MAX_SEARCH_K = 20
DEFAULT_PAGE_CHARS = 8000
MAX_PAGE_CHARS = 50000
MAX_PAGE_POSITIONS = 128
# Documents added through the server are named by their path under the ingest root.
SOURCE_ROOT = "local"

INSTRUCTIONS = """\
Search a document knowledge base. The tools return passages, you write the answer.
- Start with `search`. Write queries in the documents' language; Vietnamese queries need their \
diacritics ("Tấm Cám", not "tam cam"): a query without them finds less.
- A question about one detail usually needs one search. For a question across documents \
(which stories..., motifs, comparisons), search several phrasings, or read every document card \
with `list_documents(include_cards=true)` and then search inside the documents that fit with \
filter {"file_name": ...}.
- `read_document` gives the indexed text. Pass its version as expected_version with each next_offset.
- Cite page_number for PDFs, row_number for CSV, or zero-based item_index for JSON when available.
- Answer only from what the tools returned and name the documents you used; say so when they \
do not contain the answer."""

READ_ONLY = ToolAnnotations.model_validate({"readOnlyHint": True, "openWorldHint": False})
WRITES = ToolAnnotations.model_validate(
    {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
)
DELETES = ToolAnnotations.model_validate(
    {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False}
)


class Hit(BaseModel):
    """One source of a search, labelled like the context the RAG pipeline gives its LLM."""
    source_id: str = Field(description="S1, S2... in rank order")
    kind: Literal["passage", "document_card", "community_report", "knowledge_graph"] = Field(
        description="passage: text of a document; document_card: summary of a whole document; "
                    "community_report / knowledge_graph: what the entity graph knows across documents",
    )
    source: Optional[str] = None
    file_name: Optional[str] = None
    source_sha256: Optional[str] = None
    position: Dict[str, int] = Field(default_factory=dict, description="Location within the source, when known")
    score: Optional[float] = Field(default=None, description="Reranker score (higher is more relevant)")
    documents: Optional[List[str]] = Field(
        default=None, description="Documents a report or graph context is drawn from",
    )
    text: str


class SearchResult(BaseModel):
    query: str
    hits: List[Hit]


class DocumentInfo(BaseModel):
    source: Optional[str] = Field(default=None, description="Identifies the document (read_document, filters)")
    file_name: Optional[str] = None
    chunks: int = Field(description="Search chunks the document was split into")
    has_card: bool
    card: Optional[str] = Field(default=None, description="The document card, with include_cards")


class KnowledgeBase(BaseModel):
    documents: List[DocumentInfo]
    chunks: int
    cards: int
    graph_entities: int
    community_reports: int


class SourceSpan(BaseModel):
    """[start, end) in the whole reconstructed text, clipped to this response."""
    start: int
    end: int
    position: Dict[str, int]


class DocumentPage(BaseModel):
    source: Optional[str] = None
    file_name: Optional[str] = None
    source_sha256: Optional[str] = None
    version: str = Field(description="Token binding source, indexed text and positions across pages")
    positions: List[SourceSpan]
    offset: int
    next_offset: Optional[int] = Field(description="Offset of the next page; null on the last page")
    total_chars: int
    text: str


class AddResult(BaseModel):
    files: List[str] = Field(description="Names the files are indexed under (file_name filter)")
    chunks: int


class DeleteResult(BaseModel):
    removed_chunks: int


def _kind(metadata: Dict[str, Any]) -> str:
    if metadata.get("document_card"):
        return "document_card"
    if metadata.get("community_report"):
        return "community_report"
    if metadata.get("graph_context"):
        return "knowledge_graph"
    return "passage"


def _hit(index: int, doc) -> Hit:
    metadata = doc.metadata or {}
    score = metadata.get("relevance_score")
    documents = metadata.get("documents")
    kind = _kind(metadata)
    return Hit(
        source_id=f"S{index}",
        kind=kind,
        source=metadata.get("source"),
        file_name=metadata.get("file_name"),
        source_sha256=source_digest(metadata) if kind == "passage" else None,
        position=dict(source_position(metadata)) if kind == "passage" else {},
        score=round(float(score), 4) if score is not None else None,
        documents=[str(name) for name in documents] if isinstance(documents, (list, tuple)) else None,
        text=doc.page_content,
    )


class Pipeline:
    """The RAG pipeline, built once on first use: loading the models takes a while."""

    def __init__(self, factory: Callable[[], Any]):
        self._factory = factory
        self._rag = None
        self._lock = threading.Lock()

    def get(self):
        if self._rag is None:
            with self._lock:
                if self._rag is None:
                    self._rag = self._factory()
        return self._rag

    def warm_up(self) -> None:
        """Build the pipeline in the background, so the first tool call does not wait for it."""
        def build():
            try:
                self.get()
            except Exception:
                logger.exception("Loading the RAG pipeline failed; the next tool call tries again")

        threading.Thread(target=build, name="rag-warm-up", daemon=True).start()


def _files_under(paths: List[str], root: Path) -> Dict[str, Path]:
    """``{name: path}`` for the files and folders given, named by their path under ``root``."""
    from src.core.document_loader import DocumentLoader

    files: Dict[str, Path] = {}
    for given in paths:
        path = Path(given)
        path = (path if path.is_absolute() else root / path).resolve()
        if not path.is_relative_to(root):
            raise ToolError(f"{given} is outside the ingest root {root}")
        if not path.exists():
            raise ToolError(f"{given} does not exist")
        if path.is_file():
            if path.suffix.lower() not in DocumentLoader.SUPPORTED_EXTENSIONS:
                raise ToolError(
                    f"{given}: unsupported file type, supported: {sorted(DocumentLoader.SUPPORTED_EXTENSIONS)}"
                )
            found = [path]
        else:
            # A link inside the folder may lead out of the root: skip it.
            found = sorted(
                file for file in path.rglob("*")
                if file.is_file() and file.suffix.lower() in DocumentLoader.SUPPORTED_EXTENSIONS
                and file.resolve().is_relative_to(root)
            )
        for file in found:
            files[file.relative_to(root).as_posix()] = file
    if not files:
        raise ToolError("No supported files found")
    return files


def _index_tool(fn):
    """Give MCP clients one actionable error without exposing journal details."""
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except IndexRecoveryRequired:
            raise ToolError("Index unavailable. Ask the operator to check recovery and restart.") from None

    return run


def create_server(
    rag: Any = None,
    factory: Optional[Callable[[], Any]] = None,
    allow_write: bool = False,
    ingest_root: Optional[str] = None,
    warm_up: bool = True,
    **settings: Any,
) -> MCPServer:
    """
    MCP server over an AdvancedRAG pipeline.

    Args:
        rag: The pipeline to serve
        factory: Builds the pipeline on first use instead (with ``warm_up``,
            as soon as the server starts)
        allow_write: Also offer add_documents and delete_documents
        ingest_root: Folder add_documents may read from (default: the
            current folder); relative paths are taken from it
        warm_up: Build the pipeline when the server starts, not on the first call
        **settings: Passed to the MCP server (with mcp 1.x: host, port...)
    """
    if (rag is None) == (factory is None):
        raise ValueError("give either rag or factory")
    pipeline = Pipeline(factory or (lambda: rag))
    root = Path(ingest_root or ".").resolve()

    @asynccontextmanager
    async def lifespan(_server):
        # Started here, after the stdio transport has taken stdout over.
        if warm_up and factory is not None:
            pipeline.warm_up()
        yield {}

    server = MCPServer(name="rag", instructions=INSTRUCTIONS, lifespan=lifespan, **settings)

    def indexed():
        rag = pipeline.get()
        if not rag.num_chunks:
            raise ToolError("The knowledge base is empty: no document has been indexed")
        return rag

    @server.tool(annotations=READ_ONLY)
    @_index_tool
    def search(
        query: Annotated[str, Field(min_length=1, description="What to look for, in the documents' language")],
        k: Annotated[Optional[int], Field(
            ge=1, le=MAX_SEARCH_K, description="Passages to return (default: the pipeline's RETRIEVAL_K)",
        )] = None,
        filter: Annotated[Optional[Dict[str, Any]], Field(
            description='Metadata filter, e.g. {"file_name": "tam_cam.md"}; a list value matches any of its items',
        )] = None,
    ) -> SearchResult:
        """Search the knowledge base: hybrid search (BM25 + embeddings) reranked by a cross-encoder.

        Returns the k best passages; document cards (summaries of whole
        documents) and knowledge-graph context are added when they outrank a
        passage. No LLM is called: read the hits and answer yourself.
        """
        docs = indexed().retrieve(query, k=k, filter=filter or None)
        return SearchResult(query=query, hits=[_hit(i, doc) for i, doc in enumerate(docs, 1)])

    @server.tool(annotations=READ_ONLY)
    @_index_tool
    def list_documents(
        include_cards: Annotated[bool, Field(
            description="Add each document's card: a summary with characters, events and motifs",
        )] = False,
    ) -> KnowledgeBase:
        """List the indexed documents and the size of the index."""
        rag = pipeline.get()
        return KnowledgeBase(
            documents=[DocumentInfo(**entry) for entry in rag.list_documents(include_cards=include_cards)],
            chunks=rag.num_chunks,
            cards=rag.num_cards,
            graph_entities=rag.num_entities,
            community_reports=rag.num_communities,
        )

    @server.tool(annotations=READ_ONLY)
    @_index_tool
    def read_document(
        document: Annotated[str, Field(
            min_length=1, description="Its source (from list_documents or a search hit), or its file name",
        )],
        offset: Annotated[int, Field(ge=0, description="Character to start from (next_offset of the previous page)")] = 0,
        max_chars: Annotated[int, Field(ge=100, le=MAX_PAGE_CHARS, description="Page length")] = DEFAULT_PAGE_CHARS,
        expected_version: Annotated[Optional[str], Field(
            pattern=r"^[0-9a-f]{64}$", description="Version from the previous page. Rejects changes between calls.",
        )] = None,
    ) -> DocumentPage:
        """Read indexed text. Position ranges use absolute character offsets and exclude the end."""
        try:
            found = pipeline.get().document_text(document)
        except ValueError as e:
            raise ToolError(str(e)) from e
        if found is None:
            raise ToolError(f"No document {document!r}; list_documents shows what is indexed")
        text = found["text"]
        # Bind the page to its source and position map, including equal text
        # with different page breaks. No server-side session state is needed.
        version = hashlib.sha256(json.dumps(
            found, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        if expected_version is not None and version != expected_version:
            raise ToolError("Document version changed. Restart reading from offset 0.")
        end = min(len(text), offset + max_chars)
        positions = []
        for span in found.get("positions", ()):
            if span["start"] >= end:
                break
            if span["end"] <= offset:
                continue
            if len(positions) == MAX_PAGE_POSITIONS:
                end = span["start"]
                break
            positions.append(SourceSpan(start=max(offset, span["start"]), end=min(end, span["end"]),
                                        position=span["position"]))
        return DocumentPage(
            source=found["source"],
            file_name=found["file_name"],
            source_sha256=found.get("source_sha256"),
            version=version,
            positions=positions,
            offset=offset,
            next_offset=end if end < len(text) else None,
            total_chars=len(text),
            text=text[offset:end],
        )

    if not allow_write:
        return server

    @server.tool(annotations=WRITES)
    @_index_tool
    def add_documents(
        paths: Annotated[List[str], Field(
            min_length=1, description="Files or folders under the server's ingest root (relative paths start there)",
        )],
    ) -> AddResult:
        """Index local files (folders: every supported file in them).

        A file indexed again replaces its old version. With document cards on,
        the pipeline's own LLM writes one card per new or changed document.
        """
        files = _files_under(paths, root)
        chunks = pipeline.get().add_files(files, source_root=SOURCE_ROOT)
        return AddResult(files=sorted(files), chunks=chunks)

    @server.tool(annotations=DELETES)
    @_index_tool
    def delete_documents(
        filter: Annotated[Dict[str, Any], Field(
            min_length=1, description='Which documents, e.g. {"file_name": "tam_cam.md"}; a list value matches any item',
        )],
    ) -> DeleteResult:
        """Remove complete files, pages, rows or JSON items. Invalidate summaries of affected files."""
        from src.rag.advanced_rag import IncompleteRecordDeletion

        try:
            removed = pipeline.get().delete_documents(filter)
        except IncompleteRecordDeletion as exc:
            raise ToolError(str(exc)) from exc
        if not removed:
            raise ToolError(f"No document matches {filter}")
        return DeleteResult(removed_chunks=removed)

    return server


@contextmanager
def _cli_factory(settings, kb, allow_write):
    """Own the CLI resources across client sessions, including background warm-up."""
    from src.rag import AdvancedRAG
    from src.rag.knowledge_bases import KnowledgeBases

    guard = threading.Lock()
    closed = False
    with ExitStack() as lifetime:
        def build():
            with guard, ExitStack() as opening:
                if closed:
                    raise IndexRecoveryRequired("MCP server stopped")
                owner = AdvancedRAG(**settings)
                opening.callback(owner.vector_store.close)
                opening.callback(owner.close_transaction_journal)
                rag = owner
                if kb != "default":
                    kbs = KnowledgeBases(owner, lambda **shared: AdvancedRAG(**{**settings, **shared}))
                    opening.callback(kbs.close_journals)
                    rag = kbs.get(kb, create=allow_write)
                    if rag is None:
                        raise ValueError(f"Unknown knowledge base {kb!r}")
                lifetime.enter_context(opening.pop_all())
                logger.info(f"Knowledge base {kb!r} ready: {rag.num_documents} documents, {rag.num_chunks} chunks")
                return rag

        try:
            yield build
        finally:
            # Wait for any in-flight load. A later warm-up cannot reacquire a lease.
            with guard:
                closed = True


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Serve the RAG knowledge base over MCP")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1", help="streamable-http only")
    parser.add_argument("--port", type=int, default=8001, help="streamable-http only")
    parser.add_argument("--env-file", help="Settings file (default: .env in the current folder)")
    parser.add_argument(
        "--allow-write", action="store_true",
        help="Offer add_documents and delete_documents (off: the agent can only read)",
    )
    parser.add_argument("--ingest-root", default=".", help="Folder add_documents may read from")
    parser.add_argument(
        "--kb", default="default",
        help="Knowledge base to serve (see src/rag/knowledge_bases.py); with --allow-write a new name creates it",
    )
    parser.add_argument(
        "--lazy", action="store_true",
        help="Load the models on the first tool call instead of when the server starts",
    )
    args = parser.parse_args(argv)

    # stdout carries the protocol over stdio: logs go to stderr.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)

    from src.utils.config import Config, pipeline_settings, resolve_index_journal_path

    config = Config(args.env_file)
    settings = pipeline_settings(config)
    production = config.get_bool("RAG_PRODUCTION", default=False)
    settings.update(
        transaction_journal_path=resolve_index_journal_path(
            config.get("INDEX_JOURNAL_PATH"), config.get("INGEST_JOB_STATE_PATH"), production,
        ),
        recover_on_open=args.allow_write,
        strict_restore=production,
        secure_generation=production,
    )

    http = {"host": args.host, "port": args.port} if args.transport != "stdio" else {}
    # Import torch before stdio starts on Windows. Models still load in the background.
    with _cli_factory(settings, args.kb, args.allow_write) as build:
        server = create_server(
            factory=build,
            allow_write=args.allow_write,
            ingest_root=args.ingest_root,
            warm_up=not args.lazy,
            **(http if MCP_V1 else {}),
        )
        if MCP_V1 or not http:
            server.run(args.transport)
        else:
            server.run(args.transport, **http)


if __name__ == "__main__":
    main()
