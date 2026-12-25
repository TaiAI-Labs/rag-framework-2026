"""Replacement and deletion must keep passages and whole-document data in sync."""
import json
import os
import uuid

import pytest

from tests.test_graph_index import STORIES, make_rag
from tests.test_index_recovery_restart import counts, pipeline
from tests.test_index_transaction import assert_snapshot, snapshot


@pytest.mark.parametrize("name,empty", [
    ("data.json", "[]"), ("note.txt", " \n\t"), ("data.csv", "column\n"),
])
def test_empty_replacement_preserves_entire_batch(monkeypatch, tmp_path, name, empty):
    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    try:
        first = tmp_path / "first.txt"
        second = tmp_path / name
        files = {first.name: first, name: second}
        first.write_text("old first", encoding="utf-8")
        second.write_text('["old"]' if name.endswith(".json") else "column\nold", encoding="utf-8")
        rag.add_files(files)
        before = rag.list_documents(include_cards=True)
        first.write_text("new first", encoding="utf-8")
        second.write_text(empty, encoding="utf-8")
        with pytest.raises(ValueError, match="no indexable text"):
            rag.add_files(files)
        assert rag.list_documents(include_cards=True) == before
        assert rag.document_text(first.name)["text"] == "old first"
        assert "old" in rag.document_text(name)["text"]
        assert rag.vector_store.count() == rag.num_chunks == 2
        assert rag._card_store.count() == rag.num_cards == 2
        assert counts(tmp_path) == (0, 0)
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_incomplete_split_cannot_overwrite_other_positions(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path)
    try:
        path = tmp_path / "table.csv"
        path.write_text("col\nfirst\nlast", encoding="utf-8")
        rag.add_files({path.name: path})
        original = rag.document_text(path.name)
        split = rag.text_splitter.split_documents
        monkeypatch.setattr(rag.text_splitter, "split_documents",
                            lambda docs: [c for c in split(docs) if c.metadata["row_number"] != 2])
        path.write_text("col\nnew\nmissing", encoding="utf-8")
        with pytest.raises(ValueError, match="no indexable text"):
            rag.add_files({path.name: path})
        assert rag.document_text(path.name) == original
        assert rag.vector_store.count() == rag.num_chunks == 2
        assert counts(tmp_path) == (0, 0)
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_empty_markdown_update_preserves_manifest_and_previous_text(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    try:
        folder = tmp_path / "notes"
        folder.mkdir()
        path, manifest = folder / "doc.md", tmp_path / "manifest.json"
        path.write_text("Previous text", encoding="utf-8")
        rag.refresh_markdown_directory(folder, manifest_path=manifest)
        original = manifest.read_bytes()
        path.write_text("  \n", encoding="utf-8")
        for force in (False, True):
            with pytest.raises(ValueError, match="no indexable text"):
                rag.refresh_markdown_directory(folder, manifest_path=manifest, force=force)
            assert manifest.read_bytes() == original
            assert rag.document_text(path.name)["text"] == "Previous text"
            assert rag.num_cards == rag.num_chunks == 1
        path.unlink()
        rag.refresh_markdown_directory(folder, manifest_path=manifest)
        assert rag.num_cards == rag.num_chunks == 0
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


@pytest.mark.parametrize("fault", ["missing-root", "partial-load", "changed-after-scan"])
def test_incomplete_markdown_refresh_preserves_previous_snapshot(monkeypatch, tmp_path, fault):
    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    try:
        folder, manifest = tmp_path / "docs", tmp_path / "manifest.json"
        folder.mkdir()
        path = folder / "book.md"
        path.write_text("Original", encoding="utf-8")
        rag.refresh_markdown_directory(folder, manifest_path=manifest)
        previous = manifest.read_bytes()
        path.write_text("Revision", encoding="utf-8")
        if fault == "missing-root":
            folder.rename(tmp_path / "offline")
        elif fault == "partial-load":
            monkeypatch.setattr(rag.document_loader, "load", lambda *a, **kw: [])
        else:
            load = rag.document_loader.load

            def changed(*args, **kwargs):
                path.write_text("Another revision", encoding="utf-8")
                return load(*args, **kwargs)

            monkeypatch.setattr(rag.document_loader, "load", changed)
        with pytest.raises((OSError, ValueError)):
            rag.refresh_markdown_directory(folder, manifest_path=manifest)
        assert manifest.read_bytes() == previous
        assert rag.document_text(path.name)["text"] == "Original"
        assert rag.num_cards == rag.vector_store.count() == 1
        assert counts(tmp_path) == (0, 0)
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


@pytest.mark.parametrize("manifest_state", ["missing", "ahead"])
def test_refresh_reconciles_manifest_with_index(monkeypatch, tmp_path, manifest_state):
    from src.core.markdown_index import MarkdownFolderIndexer

    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    try:
        folder, manifest = tmp_path / "docs", tmp_path / "manifest.json"
        folder.mkdir()
        path = folder / "book.md"
        path.write_text("Original", encoding="utf-8")
        rag.refresh_markdown_directory(folder, manifest_path=manifest)
        path.write_text("Replacement", encoding="utf-8")
        if manifest_state == "missing":
            manifest.unlink()
        else:
            indexer = MarkdownFolderIndexer()
            indexer.save_manifest(manifest, indexer.scan(folder))
        rag.refresh_markdown_directory(folder, manifest_path=manifest)
        assert rag.document_text(path.name)["text"] == "Replacement"
        assert rag.num_cards == rag.num_documents == rag.num_chunks == rag.vector_store.count() == 1
        assert not rag.refresh_markdown_directory(folder, manifest_path=manifest)["rebuilt"]
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_forced_markdown_refresh_leaves_other_formats_in_same_root(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    try:
        folder = tmp_path / "docs"
        folder.mkdir()
        (folder / "note.md").write_text("Old", encoding="utf-8")
        (folder / "data.csv").write_text("name\na\nb", encoding="utf-8")
        rag.add_documents(folder)
        original = rag.document_text("data.csv")
        (folder / "note.md").write_text("New", encoding="utf-8")
        rag.refresh_markdown_directory(folder, force=True)
        assert rag.document_text("data.csv") == original
        assert rag.document_text("note.md")["text"] == "New"
        assert rag.num_cards == 2
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_legacy_row_deletion_invalidates_only_its_own_root(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    try:
        path = tmp_path / "table.csv"
        path.write_text("name\na\nb", encoding="utf-8")
        for root in ("local", "upload"):
            rag.add_files({path.name: path}, source_root=root)
        # A pre-upgrade index records its source but no derivative key.
        for c in rag._chunks:
            c.metadata.pop("document_key", None)
        assert rag.delete_documents({"source_root": "local", "row_number": 1}) == 1
        assert rag.document_text("local/table.csv")["text"] == "name: b"
        assert rag.document_text("upload/table.csv")["text"] == "name: a\n\nname: b"
        assert rag.num_cards == 1
        assert rag._card_store.get_all_documents()[0].metadata["source_root"] == "upload"
        assert rag.vector_store.count() == 3
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


@pytest.mark.parametrize("server", [False, pytest.param(True, marks=pytest.mark.skipif(
    not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service"))])
def test_record_deletion_invalidates_whole_document_data(monkeypatch, tmp_path, server):
    options = dict(provider="qdrant", use_document_cards=True, collection_name="records_" + uuid.uuid4().hex,
                   transaction_journal_path=str(tmp_path / "undo.sqlite3"))
    if server:
        options["vector_store_url"] = os.environ["QDRANT_TEST_URL"]
    path = tmp_path / "book.json"
    path.write_text(json.dumps([STORIES["tam_cam.md"], "Remaining text"]), encoding="utf-8")
    other = tmp_path / "other.md"
    other.write_text(STORIES["con_rong.md"], encoding="utf-8")
    rag, _ = make_rag(monkeypatch, tmp_path, **options)
    try:
        rag.add_files({path.name: path, other.name: other})
        assert rag.num_cards == 2 and len(rag._graph.documents) == 2
        before = snapshot(rag)
        # A metadata field present on a summary alone must never delete that summary.
        assert rag.delete_documents({"document_card": True}) == 0
        assert_snapshot(snapshot(rag), before)
        selector = {"source": "upload/book.json", "item_index": 0}
        with monkeypatch.context() as patch:
            delete = rag._graph.entity_store.delete

            def fail_after_delete(*args, **kwargs):
                delete(*args, **kwargs)
                raise RuntimeError("injected profile failure")

            patch.setattr(rag._graph.entity_store, "delete", fail_after_delete)
            with pytest.raises(RuntimeError, match="injected profile failure"):
                rag.delete_documents(selector)
        assert_snapshot(snapshot(rag), before)
        assert counts(tmp_path) == (0, 0)
        assert rag.delete_documents(selector) > 0

        def check():
            assert rag.document_text(path.name)["text"] == '"Remaining text"'
            assert rag._card_store.count() == rag.num_cards == 1
            assert set(rag._graph.documents) == {"upload/other.md"}
            assert all("upload/book.json" not in r.metadata["community_documents"]
                       for r in rag._graph.reports.values())
            assert {r["file_name"]: r["has_card"] for r in rag.list_documents()} == {
                path.name: False, other.name: True}

        check()
        rag.close_transaction_journal()
        rag.vector_store.close()
        rag, _ = make_rag(monkeypatch, tmp_path, **options)
        check()
        rag.add_files({path.name: path})
        assert rag.num_cards == len(rag._graph.documents) == 2
        assert rag.delete_documents({"item_index": [0, 1]}) > 0
        assert rag.document_text(path.name) is None
        assert rag.num_cards == len(rag._graph.documents) == 1
    finally:
        rag.close_transaction_journal()
        try:
            if server:
                for store in (rag.vector_store, rag._card_store, rag._graph.entity_store, rag._graph.report_store):
                    store.drop()
        finally:
            rag.vector_store.close()
