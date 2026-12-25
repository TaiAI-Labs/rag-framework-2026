"""Stable identities for two roots containing byte-identical files."""
from hashlib import sha256
import os
import uuid

from langchain_core.documents import Document
import pytest

from src.core.markdown_index import MarkdownFolderIndexer
from tests.test_index_recovery_restart import pipeline


def _identity(rag, root):
    return {c.metadata["chunk_id"] for c in rag._chunks if c.metadata["source_root"] == root}


@pytest.mark.parametrize("server", [False, pytest.param(True, marks=pytest.mark.skipif(
    not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service"))])
def test_same_name_and_bytes_do_not_replace_another_root(monkeypatch, tmp_path, server):
    opts = dict(collection_name="roots_" + uuid.uuid4().hex, use_hybrid=True,
                use_reranking=False, use_document_cards=True)
    if server:
        opts["vector_store_url"] = os.environ["QDRANT_TEST_URL"]
    rag = pipeline(monkeypatch, tmp_path, **opts)
    path = tmp_path / "edition.txt"
    path.write_text("Cùng văn bản, hai nguồn độc lập. " * 15, encoding="utf-8")
    files = {"book.txt": path}
    try:
        rag.add_files(files, source_root="local")
        first = _identity(rag, "local")
        rag.add_files(files, source_root="upload")
        second = _identity(rag, "upload")
        assert len(first) == len(second) > 1 and first.isdisjoint(second)
        assert _identity(rag, "local") == first
        assert rag.num_chunks == rag.vector_store.count() == len(first | second)
        assert rag.num_cards == 2
        rag.close_transaction_journal()
        rag.vector_store.close()
        rag = pipeline(monkeypatch, tmp_path, **opts)
        assert rag.num_documents == 2 and rag.num_cards == 2
        with pytest.raises(ValueError, match="give one source"):
            rag.document_text("book.txt")
        for root in ("local", "upload"):
            docs = rag.retrieve("độc lập", filter={"source_root": root})
            assert {d.metadata["source"] for d in docs} == {root + "/book.txt"}
        path.write_text("Chỉ cập nhật bản tải lên", encoding="utf-8")
        rag.add_files(files, source_root="upload")
        assert rag.document_text("upload/book.txt")["text"] == "Chỉ cập nhật bản tải lên"
        assert _identity(rag, "local") == first
        assert rag.delete_documents({"source_root": "upload"}) == 1
        assert _identity(rag, "local") == first
        assert rag.vector_store.count() == len(first)
        assert rag.num_cards == 1
        assert rag.document_text("book.txt")["source"] == "local/book.txt"
    finally:
        rag.close_transaction_journal()
        try:
            if server:
                rag.vector_store.drop()
                rag._card_store.drop()
        finally:
            rag.vector_store.close()


def test_scoped_indexes_are_independent_of_import_order_and_batching():
    def load(roots):
        docs = [Document(page_content="text", metadata={"source_root": root,
                         "relative_source": "book/a.md", "source_sha256": "f" * 64})
                for root in roots]
        MarkdownFolderIndexer().assign_stable_chunk_ids(docs)
        return {doc.metadata["source_root"]: (doc.metadata["document_id"], doc.metadata["chunk_id"],
                                              doc.metadata["chunk_index"]) for doc in docs}

    one, two = load(["one"]), load(["two"])
    assert one["one"][0] != two["two"][0]
    assert one["one"][1] != two["two"][1]
    assert one | two == load(["one", "two"]) == load(["two", "one"])


def test_identical_directories_can_be_refreshed_and_removed_separately(monkeypatch, tmp_path):
    owner = pipeline(monkeypatch, tmp_path)
    try:
        left, right = tmp_path / "left", tmp_path / "right"
        for root in (left, right):
            root.mkdir()
            (root / "same.md").write_text("Sách giống nhau", encoding="utf-8")
            owner.refresh_markdown_directory(root, manifest_path=root / "manifest.json")
        expected = _identity(owner, str(left))
        assert expected and _identity(owner, str(right)).isdisjoint(expected)
        (right / "same.md").unlink()
        owner.refresh_markdown_directory(right, manifest_path=right / "manifest.json")
        assert owner.vector_store.count() == owner.num_chunks == 1
        assert _identity(owner, str(left)) == expected
        assert owner.document_text("same.md")["source"] == str(left / "same.md")
    finally:
        owner.close_transaction_journal()
        owner.vector_store.close()


def test_unscoped_ids_retain_their_existing_format():
    chunk = Document(page_content="text", metadata={"source": "book/a.txt", "start_index": 0})
    MarkdownFolderIndexer().assign_stable_chunk_ids([chunk])
    content = sha256(b"text").hexdigest()
    assert chunk.metadata["document_id"] == sha256(b"book/a.txt:").hexdigest()
    assert chunk.metadata["chunk_id"] == sha256(f"book/a.txt::0:0:{content}".encode()).hexdigest()


def test_restored_legacy_file_retains_its_ids_only_in_the_original_root(monkeypatch, tmp_path):
    assign = MarkdownFolderIndexer.assign_stable_chunk_ids

    def legacy(self, chunks, **kwargs):
        roots = [chunk.metadata.pop("source_root") for chunk in chunks]
        ids = assign(self, chunks)
        for chunk, root in zip(chunks, roots):
            chunk.metadata["source_root"] = root
        return ids

    path = tmp_path / "orig.txt"
    path.write_text("Nhiều đoạn văn giống nhau " * 30, encoding="utf-8")
    files = {"book.txt": path}
    rag = pipeline(monkeypatch, tmp_path)
    try:
        with monkeypatch.context() as before:
            before.setattr(MarkdownFolderIndexer, "assign_stable_chunk_ids", legacy)
            rag.add_files(files, source_root="one")
        original = _identity(rag, "one")
        original_doc = rag._chunks[0].metadata["document_id"]
        assert len(original) > 1
        rag.close_transaction_journal()
        rag.vector_store.close()
        rag = pipeline(monkeypatch, tmp_path)
        rag.add_files(files, source_root="two")
        fresh = _identity(rag, "two")
        assert len(fresh) == len(original) and fresh.isdisjoint(original)
        rag.add_files(files, source_root="one")
        assert _identity(rag, "one") == original
        assert _identity(rag, "two") == fresh
        assert rag.vector_store.count() == len(original | fresh)
        for chunk in rag._chunks:
            assert (chunk.metadata["document_id"] == original_doc) == (
                chunk.metadata["source_root"] == "one")
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_unscoped_replay_cannot_steal_a_legacy_scoped_point():
    indexer = MarkdownFolderIndexer()
    old = Document(page_content="same", metadata={"relative_source": "book.md"})
    cid, = indexer.assign_stable_chunk_ids([old])
    old.metadata["source_root"] = "one"
    incoming = Document(page_content="same", metadata={"source": "book.md"})
    with pytest.raises(ValueError, match="another source root"):
        indexer.assign_stable_chunk_ids([incoming], existing_by_id={cid: old})


def test_delimiters_do_not_change_the_boundary_between_root_and_relative_name():
    docs = [Document(page_content="same", metadata={"source_root": root, "relative_source": rel})
            for root, rel in (("a:b", "c"), ("a", "b:c"))]
    assert len(set(MarkdownFolderIndexer().assign_stable_chunk_ids(docs))) == 2
    assert len({d.metadata["document_id"] for d in docs}) == 2
