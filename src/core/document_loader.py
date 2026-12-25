"""
Document Loader
===============

Multi-format document loading with metadata extraction.

Supported formats:
- PDF (pypdf)
- DOCX (python-docx)
- HTML (BeautifulSoup)
- Markdown
- CSV
- JSON
- Plain text

Usage:
    loader = DocumentLoader()
    docs = loader.load("path/to/document.pdf")
    docs = loader.load_directory("path/to/docs/")
"""

import json
import csv
import hashlib
import re
from io import BytesIO, TextIOWrapper
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Dict, Any, Union, Iterable
from dataclasses import dataclass, field

from langchain_core.documents import Document


POSITION_FIELDS = ("page_number", "row_number", "item_index", "page")


def source_digest(metadata: Dict[str, Any]) -> Optional[str]:
    """Return a well-formed declared file digest, if present."""
    value = metadata.get("source_sha256")
    return value if isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) else None


def source_position(metadata: Dict[str, Any]) -> tuple[tuple[str, int], ...]:
    """Identify a loaded part of a document without renumbering skipped PDF pages."""
    return tuple(
        (name, value) for name in POSITION_FIELDS
        if type(value := metadata.get(name)) is int
        and value >= (0 if name in ("item_index", "page") else 1)
    )


@dataclass
class DocumentMetadata:
    """Metadata for loaded documents."""
    source: str
    file_type: str
    file_size: int
    created_at: Optional[str] = None
    modified_at: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)


class DocumentLoader:
    """
    Multi-format document loader with metadata extraction.

    Supports PDF, DOCX, HTML, Markdown, CSV, JSON, and plain text files.
    Automatically detects file type and uses appropriate loader.

    Example:
        loader = DocumentLoader()

        # Load single file
        docs = loader.load("document.pdf")

        # Load directory
        docs = loader.load_directory("docs/")

        # Load with custom metadata
        docs = loader.load("document.pdf", metadata={"category": "research"})
    """

    SUPPORTED_EXTENSIONS = {
        ".pdf": "pdf",
        ".docx": "docx",
        ".doc": "docx",
        ".html": "html",
        ".htm": "html",
        ".md": "markdown",
        ".markdown": "markdown",
        ".csv": "csv",
        ".json": "json",
        ".txt": "text",
        ".text": "text",
    }

    def __init__(self, encoding: str = "utf-8"):
        """
        Initialize document loader.

        Args:
            encoding: Default text encoding for text files
        """
        self.encoding = encoding

    def load(
        self,
        file_path: Union[str, Path],
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[Document]:
        """
        Load a single document.

        Args:
            file_path: Path to the document
            metadata: Additional metadata to attach

        Returns:
            List of Document objects

        Raises:
            FileNotFoundError: If file doesn't exist
            ValueError: If file type is not supported
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        self._get_file_type(file_path)
        stat = file_path.stat()
        resolved = str(file_path.resolve())
        file_metadata = {
            "source": resolved,
            "absolute_source": resolved,
            "created_at": self._format_timestamp(stat.st_ctime),
            "modified_at": self._format_timestamp(stat.st_mtime),
            **(metadata or {}),
            "source_mtime_ns": stat.st_mtime_ns,
        }
        # A second open by a parser can silently read a different revision.
        # Hash the exact bytes supplied to the parser, including a BOM or CRLF.
        content = file_path.read_bytes()
        docs = self.load_bytes(content, file_path.name, metadata=file_metadata)
        current = file_path.stat()
        if (len(content) != stat.st_size or stat.st_size != current.st_size
                or stat.st_mtime_ns != current.st_mtime_ns
                or stat.st_dev != current.st_dev or stat.st_ino != current.st_ino):
            raise ValueError("File changed during loading")
        return docs

    def load_bytes(
        self, content: bytes, filename: str, metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Document]:
        """Parse an immutable snapshot. The name selects a format and is never opened."""
        if not isinstance(content, bytes):
            raise TypeError("Expected immutable file bytes")
        name = Path(filename)
        file_type = self._get_file_type(name)
        digest = hashlib.sha256(content).hexdigest()
        if metadata and "source_sha256" in metadata and metadata["source_sha256"] != digest:
            raise ValueError("File digest differs from the expected source")
        file_metadata = {
            "file_name": name.name,
            **(metadata or {}),
            "file_type": file_type,
            "file_size": len(content),
            "file_extension": name.suffix.lower(),
            "source_sha256": digest,
        }

        # Load based on file type
        loader_map = {
            "pdf": self._load_pdf,
            "docx": self._load_docx,
            "html": self._load_html,
            "markdown": self._load_markdown,
            "csv": self._load_csv,
            "json": self._load_json,
            "text": self._load_text,
        }

        return loader_map[file_type](content, file_metadata)

    def load_directory(
        self,
        directory: Union[str, Path],
        glob_pattern: str = "**/*",
        metadata: Optional[Dict[str, Any]] = None,
        extensions: Optional[Iterable[str]] = None,
        exclude_dirs: Optional[Iterable[str]] = None,
        strict: bool = False,
    ) -> List[Document]:
        """
        Load all documents from a directory.

        Args:
            directory: Path to directory
            glob_pattern: Glob pattern for file matching
            metadata: Additional metadata to attach to all documents
            extensions: Optional file extensions to include (for example [".md"])
            exclude_dirs: Directory names to skip while scanning
            strict: Raise on the first load error instead of warning and continuing

        Returns:
            List of Document objects from all files
        """
        directory = Path(directory).resolve()

        if not directory.exists():
            raise FileNotFoundError(f"Directory not found: {directory}")

        all_docs = []
        allowed_extensions = None
        if extensions:
            allowed_extensions = {
                ext.lower() if str(ext).startswith(".") else f".{str(ext).lower()}"
                for ext in extensions
            }
        excluded = set(exclude_dirs or [])

        for file_path in sorted(directory.glob(glob_pattern)):
            if file_path.is_file():
                if any(part in excluded for part in file_path.parts):
                    continue

                file_ext = file_path.suffix.lower()
                if allowed_extensions and file_ext not in allowed_extensions:
                    continue

                if file_ext in self.SUPPORTED_EXTENSIONS:
                    try:
                        docs = self.load(file_path, metadata)
                        relative_source = file_path.relative_to(directory).as_posix()
                        for doc in docs:
                            doc.metadata["source_root"] = str(directory)
                            doc.metadata["relative_source"] = relative_source
                        all_docs.extend(docs)
                    except Exception as e:
                        if strict:
                            raise
                        print(f"Warning: Failed to load {file_path}: {e}")

        return all_docs

    def load_markdown_directory(
        self,
        directory: Union[str, Path],
        metadata: Optional[Dict[str, Any]] = None,
        strict: bool = False,
    ) -> List[Document]:
        """
        Load only Markdown files from a directory tree.

        This is intended for RAG knowledge folders where non-Markdown files
        should not accidentally enter the index.
        """
        return self.load_directory(
            directory=directory,
            glob_pattern="**/*",
            metadata=metadata,
            extensions=(".md", ".markdown"),
            exclude_dirs=(".git", ".venv", "__pycache__", ".pytest_cache"),
            strict=strict,
        )

    def _get_file_type(self, file_path: Path) -> str:
        """Detect file type from extension."""
        ext = file_path.suffix.lower()
        file_type = self.SUPPORTED_EXTENSIONS.get(ext)
        if not file_type:
            raise ValueError(
                f"Unsupported file extension: {ext}. "
                f"Supported: {list(self.SUPPORTED_EXTENSIONS.keys())}"
            )
        return file_type

    def _format_timestamp(self, timestamp: float) -> str:
        """Format a filesystem timestamp as UTC ISO 8601."""
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()

    def _load_pdf(self, content: bytes, metadata: Dict[str, Any]) -> List[Document]:
        """Load PDF document."""
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ImportError(
                "pypdf is required for PDF loading. "
                "Install it with: pip install pypdf"
            )

        reader = PdfReader(BytesIO(content))
        docs = []

        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text.strip():
                page_metadata = metadata.copy()
                page_metadata["page_number"] = i + 1
                page_metadata["total_pages"] = len(reader.pages)

                docs.append(Document(
                    page_content=text,
                    metadata=page_metadata
                ))

        return docs if docs else [Document(page_content="", metadata=metadata)]

    def _load_docx(self, content: bytes, metadata: Dict[str, Any]) -> List[Document]:
        """Load DOCX document."""
        try:
            from docx import Document as DocxDocument
        except ImportError:
            raise ImportError(
                "python-docx is required for DOCX loading. "
                "Install it with: pip install python-docx"
            )

        doc = DocxDocument(BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]

        if not paragraphs:
            return [Document(page_content="", metadata=metadata)]

        # Combine paragraphs with proper spacing
        full_text = "\n\n".join(paragraphs)

        return [Document(page_content=full_text, metadata=metadata)]

    def _load_html(self, content: bytes, metadata: Dict[str, Any]) -> List[Document]:
        """Load HTML document."""
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            raise ImportError(
                "beautifulsoup4 is required for HTML loading. "
                "Install it with: pip install beautifulsoup4"
            )

        with TextIOWrapper(BytesIO(content), encoding=self.encoding) as f:
            soup = BeautifulSoup(f.read(), "html.parser")

        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()

        # Get text
        text = soup.get_text(separator="\n", strip=True)

        # Extract title if available
        title = soup.find("title")
        if title:
            metadata["title"] = title.get_text(strip=True)

        return [Document(page_content=text, metadata=metadata)]

    def _load_markdown(self, raw: bytes, metadata: Dict[str, Any]) -> List[Document]:
        """Load Markdown document."""
        content = raw.decode(self.encoding).replace("\r\n", "\n").replace("\r", "\n")

        # Extract title from first heading
        lines = content.split("\n")
        for line in lines:
            if line.startswith("# "):
                metadata["title"] = line[2:].strip()
                break

        return [Document(page_content=content, metadata=metadata)]

    def _load_csv(self, content: bytes, metadata: Dict[str, Any]) -> List[Document]:
        """Load CSV document."""
        docs = []

        with TextIOWrapper(BytesIO(content), encoding=self.encoding) as f:
            reader = csv.DictReader(f)

            for i, row in enumerate(reader):
                # Convert row to text
                text_parts = [f"{key}: {value}" for key, value in row.items() if value]
                text = "\n".join(text_parts)

                row_metadata = metadata.copy()
                row_metadata["row_number"] = i + 1

                docs.append(Document(
                    page_content=text,
                    metadata=row_metadata
                ))

        return docs if docs else [Document(page_content="", metadata=metadata)]

    def _load_json(self, content: bytes, metadata: Dict[str, Any]) -> List[Document]:
        """Load JSON document."""
        with TextIOWrapper(BytesIO(content), encoding=self.encoding) as f:
            data = json.load(f)

        # Convert JSON to text representation
        if isinstance(data, list):
            docs = []
            for i, item in enumerate(data):
                text = json.dumps(item, indent=2, ensure_ascii=False)
                item_metadata = metadata.copy()
                item_metadata["item_index"] = i

                docs.append(Document(
                    page_content=text,
                    metadata=item_metadata
                ))
            return docs
        else:
            text = json.dumps(data, indent=2, ensure_ascii=False)
            return [Document(page_content=text, metadata=metadata)]

    def _load_text(self, raw: bytes, metadata: Dict[str, Any]) -> List[Document]:
        """Load plain text document."""
        with TextIOWrapper(BytesIO(raw), encoding=self.encoding) as f:
            content = f.read()

        return [Document(page_content=content, metadata=metadata)]
