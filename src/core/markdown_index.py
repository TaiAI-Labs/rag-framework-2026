"""
Markdown Folder Indexing
========================

Utilities for tracking Markdown knowledge folders by content hash.
"""

import hashlib
import json
import os
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from langchain_core.documents import Document


MARKDOWN_EXTENSIONS = {".md", ".markdown"}


@dataclass
class MarkdownRefreshResult:
    """Result of comparing a Markdown folder with its previous manifest."""

    directory: str
    manifest_path: str
    added: List[str] = field(default_factory=list)
    updated: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)
    unchanged: List[str] = field(default_factory=list)
    documents_loaded: int = 0
    chunks_indexed: int = 0
    rebuilt: bool = False

    @property
    def changed(self) -> bool:
        """Whether the folder content changed since the previous manifest."""
        return bool(self.added or self.updated or self.removed)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable result."""
        return {
            "directory": self.directory,
            "manifest_path": self.manifest_path,
            "added": self.added,
            "updated": self.updated,
            "removed": self.removed,
            "unchanged": self.unchanged,
            "changed": self.changed,
            "documents_loaded": self.documents_loaded,
            "chunks_indexed": self.chunks_indexed,
            "rebuilt": self.rebuilt,
        }


class MarkdownFolderIndexer:
    """
    Track Markdown folder state with a manifest and stable chunk IDs.

    The manifest lets a RAG pipeline detect changed source files before
    rebuilding an index, which avoids mixing old numeric facts with updated
    Markdown content.
    """

    def __init__(
        self,
        manifest_name: str = ".rag_markdown_manifest.json",
        extensions: Optional[Iterable[str]] = None,
    ):
        self.manifest_name = manifest_name
        self.extensions = {
            ext.lower() if ext.startswith(".") else f".{ext.lower()}"
            for ext in (extensions or MARKDOWN_EXTENSIONS)
        }

    def manifest_path(
        self,
        directory: Path,
        manifest_path: Optional[Path] = None,
    ) -> Path:
        """Resolve the manifest path for a Markdown folder."""
        if manifest_path:
            return Path(manifest_path).resolve()
        return (Path(directory).resolve() / self.manifest_name).resolve()

    def scan(self, directory: Path) -> Dict[str, Dict[str, Any]]:
        """Scan Markdown files and return relative-path keyed fingerprints."""
        directory = Path(directory).resolve()
        fingerprints: Dict[str, Dict[str, Any]] = {}
        excluded_dirs = {".git", ".venv", "__pycache__", ".pytest_cache"}

        # Path.rglob can suppress directory errors. An incomplete scan is
        # never evidence that all files below the missing path were removed.
        def fail(error):
            raise error

        for parent, dirs, files in os.walk(directory, onerror=fail):
            dirs[:] = [name for name in dirs if name not in excluded_dirs]
            for name in files:
                file_path = Path(parent) / name
                if file_path.suffix.lower() not in self.extensions:
                    continue
                info = file_path.stat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                rel_path = file_path.relative_to(directory).as_posix()
                fingerprints[rel_path] = {
                    "sha256": self._sha256_file(file_path),
                    "size": info.st_size,
                    "mtime_ns": info.st_mtime_ns,
                }
        return dict(sorted(fingerprints.items()))

    @staticmethod
    def validate_loaded(docs, manifest, names):
        """Only publish a refresh whose loaded Markdown matches its scan."""
        seen = set()
        for doc in docs:
            name = doc.metadata["relative_source"]
            if not doc.page_content.strip():
                raise ValueError(f"File has no indexable text: {name}")
            if (name in seen or name not in manifest
                    or doc.metadata.get("source_sha256") != manifest[name]["sha256"]):
                raise ValueError("Markdown source changed during refresh")
            seen.add(name)
        if seen != set(names):
            raise ValueError("Incomplete Markdown refresh")

    def compare(
        self,
        directory: Path,
        manifest_path: Optional[Path] = None,
    ) -> tuple[MarkdownRefreshResult, Dict[str, Dict[str, Any]]]:
        """Compare the current folder scan with the saved manifest."""
        directory = Path(directory).resolve()
        resolved_manifest = self.manifest_path(directory, manifest_path)
        previous = self.load_manifest(resolved_manifest)
        current = self.scan(directory)

        previous_files = previous.get("files", {})
        current_names = set(current)
        previous_names = set(previous_files)

        added = sorted(current_names - previous_names)
        removed = sorted(previous_names - current_names)
        updated = sorted(
            name
            for name in current_names & previous_names
            if current[name].get("sha256") != previous_files[name].get("sha256")
        )
        unchanged = sorted((current_names & previous_names) - set(updated))

        result = MarkdownRefreshResult(
            directory=str(directory),
            manifest_path=str(resolved_manifest),
            added=added,
            updated=updated,
            removed=removed,
            unchanged=unchanged,
        )
        return result, current

    def load_manifest(self, manifest_path: Path) -> Dict[str, Any]:
        """Load a manifest, returning an empty state when absent."""
        if not manifest_path.exists():
            return {"version": 1, "files": {}}

        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, dict):
            return {"version": 1, "files": {}}
        data.setdefault("version", 1)
        data.setdefault("files", {})
        return data

    def save_manifest(
        self,
        manifest_path: Path,
        files: Dict[str, Dict[str, Any]],
    ) -> None:
        """Persist a manifest for the current Markdown folder state."""
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "files": files,
        }
        fd, name = tempfile.mkstemp(dir=manifest_path.parent, prefix=".manifest-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False, sort_keys=True)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, manifest_path)
            if os.name != "nt":
                directory_fd = os.open(manifest_path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def assign_stable_chunk_ids(
        self, chunks: List[Document], *, existing_by_id: Optional[Mapping[str, Document]] = None
    ) -> List[str]:
        """Scope both identity and ordinal to the same source as replacement."""
        existing = existing_by_id or {}
        per_source_index = {}
        document_keys = {}
        chunk_ids = []

        for chunk in chunks:
            metadata = chunk.metadata or {}
            source_key = (
                metadata.get("relative_source")
                or metadata.get("source")
                or metadata.get("file_name")
                or "unknown"
            )
            source_key = str(source_key)
            root = metadata.get("source_root")
            scope = (root, source_key)
            chunk_index = per_source_index.get(scope, 0)
            per_source_index[scope] = chunk_index + 1

            source_hash = str(metadata.get("source_sha256") or "")
            content_hash = self._hash_text(chunk.page_content)
            start_index = metadata.get("start_index", "")
            suffix = f":{start_index}:{chunk_index}:{content_hash}"
            key = f"{source_key}:{source_hash}"
            if root is not None:
                version = (scope, source_hash)
                if version not in document_keys:
                    # Replay an existing v1 document in place only when its
                    # original first chunk belongs to this very same root.
                    old = existing.get(self._hash_text(key + suffix))
                    if old is None or old.metadata.get("source_root") != root:
                        key = json.dumps([root, source_key, source_hash], separators=(",", ":"))
                    document_keys[version] = key
                key = document_keys[version]
            document_id = self._hash_text(key)
            chunk_id = self._hash_text(key + suffix)
            previous = existing.get(chunk_id)
            if previous is not None and previous.metadata.get("source_root") != root:
                raise ValueError("Chunk ID belongs to another source root")

            metadata["document_id"] = document_id
            metadata["chunk_id"] = chunk_id
            metadata["chunk_index"] = chunk_index
            metadata["chunk_sha256"] = content_hash
            chunk.metadata = metadata
            chunk_ids.append(chunk_id)

        return chunk_ids

    def _sha256_file(self, file_path: Path) -> str:
        digest = hashlib.sha256()
        with open(file_path, "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    def _hash_text(self, value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()
