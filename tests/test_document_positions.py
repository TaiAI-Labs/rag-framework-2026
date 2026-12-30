"""A repeated passage at a different source position is separate evidence."""
import hashlib
import json
import os
import uuid

import pytest
from langchain_core.documents import Document

from src.rag.advanced_rag import AdvancedRAG
from src.rag.document_cards import card_document
from tests.test_index_recovery_restart import pipeline


def _write_source(path):
    if path.suffix == ".pdf":
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        writer = PdfWriter()
        font = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }))
        for text in ("First page", "Repeated evidence", "", "Repeated evidence"):
            page = writer.add_blank_page(width=612, height=792)
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
            })
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 20 700 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
        writer.write(str(path))
        return "First page\n\nRepeated evidence\n\nRepeated evidence"
    if path.suffix == ".json":
        path.write_text(json.dumps(["Một", "Một", "Hai"]), encoding="utf-8")
        return '"Một"\n\n"Một"\n\n"Hai"'
    path.write_text("Tên\nSen\nSen\nMận\n", encoding="utf-8")
    return "Tên: Sen\n\nTên: Sen\n\nTên: Mận"


@pytest.mark.parametrize("server", [False, pytest.param(True, marks=pytest.mark.skipif(
    not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service"))])
@pytest.mark.parametrize("extension,field,positions", [
    ("pdf", "page_number", [1, 2, 4]),
    ("csv", "row_number", [1, 2, 3]),
    ("json", "item_index", [0, 1, 2]),
])
def test_repeated_positions_survive_hybrid_search_and_restart(
    monkeypatch, tmp_path, extension, field, positions, server,
):
    path = tmp_path / ("source." + extension)
    expected = _write_source(path)
    opts = dict(collection_name="positions_" + uuid.uuid4().hex, use_hybrid=True,
                use_parent_context=True, use_reranking=False)
    if server:
        opts["vector_store_url"] = os.environ["QDRANT_TEST_URL"]
    rag = pipeline(monkeypatch, tmp_path, **opts)
    try:
        rag.add_files({path.name: path})
        before = sorted(chunk.metadata["chunk_id"] for chunk in rag._chunks)
        assert len(set(before)) == 3
        rag.close_transaction_journal()
        rag.vector_store.close()
        rag = pipeline(monkeypatch, tmp_path, **opts)
        doc = rag.document_text(path.name)
        assert doc["text"] == expected
        assert doc["source_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert [span["position"] for span in doc["positions"]] == [{field: n} for n in positions]
        assert [doc["text"][s["start"]:s["end"]] for s in doc["positions"]] == expected.split("\n\n")
        assert len({chunk.metadata["parent_id"] for chunk in rag._chunks}) == 3
        hits = rag.retrieve("Repeated Sen Một", k=5)
        assert sorted(doc.metadata[field] for doc in hits) == positions
        context = rag._build_context(hits)
        assert all(f"{field}={n}" in context for n in positions)
        assert len(rag.retrieve("Repeated", k=5, filter={field: positions[0]})) == 1
        rag.add_files({path.name: path})
        assert sorted(chunk.metadata["chunk_id"] for chunk in rag._chunks) == before
        assert rag.vector_store.count() == 3
        assert rag.document_text(path.name)["text"] == expected
    finally:
        rag.close_transaction_journal()
        try:
            if server:
                rag.vector_store.drop()
        finally:
            rag.vector_store.close()


@pytest.mark.parametrize("position", ["page", "page_number", "row_number", "item_index"])
def test_existing_parent_ids_do_not_hide_other_pages(position):
    # Historical parent IDs did not always include the loader's page or row.
    def child(n):
        return Document(page_content="trích", metadata={
            "source": "doc", position: n, "parent_id": "old-id", "parent_text": "trích đoạn",
        })

    parents = AdvancedRAG._expand_to_parents([child(2), child(1), child(2)])
    assert [d.metadata[position] for d in parents] == [2, 1]


def test_boundary_text_on_different_pages_is_not_a_splitter_overlap(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path)
    try:
        # Include a legacy collision, with no need to rewrite stored points.
        contents = ["Đầu trang và câu lặp lại", "câu lặp lại ở trang sau", "câu lặp lại ở trang sau"]
        rag._chunks = [Document(page_content=text, metadata={
            "source": "a.pdf", "page_number": i + 1, "chunk_index": i,
            "parent_start_index": 0, "parent_id": "a" if i == 0 else "b", "parent_text": text,
        }) for i, text in enumerate(contents)][::-1]
        assert rag.document_text("a.pdf")["text"] == "\n\n".join(contents)
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


@pytest.mark.parametrize("position", ["page_number", "row_number", "item_index"])
def test_document_card_has_no_first_record_location(position):
    pages = [Document(page_content="entry", metadata={"source": "doc", position: n}) for n in (1, 2)]
    card = card_document(pages, "whole document")
    assert card.metadata["source"] == "doc"
    assert position not in card.metadata


def test_reader_refuses_to_splice_revisions(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path)
    try:
        rag.add_texts(["first", "second"], metadatas=[
            {"source": "book", "source_sha256": c * 64} for c in "af"
        ])
        with pytest.raises(ValueError, match="Multiple indexed revisions"):
            rag.document_text("book")
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_positional_filter_never_uses_an_old_whole_document_card(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    try:
        rag._cards = {"legacy": object()}
        monkeypatch.setattr(rag._card_store, "similarity_search", lambda *a, **kw: pytest.fail("card lookup"))
        assert rag._extra_candidates("query", {"row_number": 1}) == []
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_fusion_keeps_distinct_source_occurrences_even_without_stable_ids():
    from src.core.retriever import RetrieverManager

    retriever = RetrieverManager(vector_store=None, use_hybrid=False, use_reranking=False)

    def key(suffix="", **loc):
        return retriever._document_key(Document(
            page_content="a" * 500 + suffix, metadata={"source": "s", "start_index": 0, **loc},
        ))

    assert key(item_index=0) == key(item_index=0, relevance_score=0.5)
    assert len({key(), key("b"), key(page_number=1), key(row_number=1),
                key(item_index=0), key(parent_start_index=5)}) == 6
    assert key(chunk_id="old", row_number=1) != key(chunk_id="old", row_number=2)
