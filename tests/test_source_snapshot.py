"""Every source fingerprint must describe the bytes the parser actually saw."""
import hashlib
from io import BytesIO
import os

from docx import Document as WordDocument
from pypdf import PdfWriter
import pytest

from src.core.document_loader import DocumentLoader
from src.core.knowledge_ingestion import extract_catalog_documents
from tests.test_index_recovery_restart import counts, pipeline


def sample(extension):
    if extension == "docx":
        doc = WordDocument()
        doc.add_paragraph("Bản gốc")
        buf = BytesIO()
        doc.save(buf)
        return buf.getvalue()
    if extension == "pdf":
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        buf = BytesIO()
        writer.write(buf)
        return buf.getvalue()
    return {"txt": "Bản gốc\r\nDòng hai", "md": "# Bản gốc\r\nDòng hai",
            "csv": 'col\r\n"Bản gốc\r\nDòng hai"\r\n', "json": '["Bản gốc","Dòng hai"]',
            "html": "<p>Bản gốc</p>"}[extension].encode()


FORMATS = ["txt", "csv", "json", "html", "md", "docx", "pdf"]


@pytest.mark.parametrize("extension", FORMATS)
def test_changed_source_is_refused_during_parsing(monkeypatch, tmp_path, extension):
    path = tmp_path / ("original." + extension)
    path.write_bytes(sample(extension))
    loader = DocumentLoader()
    method = "_load_" + loader.SUPPORTED_EXTENSIONS[path.suffix]
    parse = getattr(loader, method)

    def change(*args):
        docs = parse(*args)
        path.write_bytes(b"another revision")
        return docs

    monkeypatch.setattr(loader, method, change)
    with pytest.raises(ValueError, match="changed during loading"):
        loader.load(path)


@pytest.mark.parametrize("extension", FORMATS)
def test_expected_digest_guards_every_format(tmp_path, extension):
    content = sample(extension)
    path = tmp_path / ("example." + extension)
    path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    loader = DocumentLoader()
    with pytest.raises(ValueError, match="digest|changed during loading"):
        loader.load(path, metadata={"source_sha256": "0" * 64})
    metadata = {"source_sha256": digest, "source": "upload/original", "tag": "test"}
    docs = loader.load(path, metadata=metadata)
    assert docs and all(doc.metadata["source_sha256"] == digest and
                        doc.metadata["file_size"] == len(content) and
                        doc.metadata["source"] == "upload/original" and
                        doc.metadata["tag"] == "test" for doc in docs)
    assert "file_size" not in metadata
    if extension in {"txt", "csv", "md"}:
        assert "Bản gốc\nDòng hai" in docs[0].page_content
    if extension == "json":
        assert [d.metadata["item_index"] for d in docs] == [0, 1]


@pytest.mark.parametrize("extension", ["txt", "csv", "json", "html", "md"])
def test_parser_cannot_read_a_transient_replacement(monkeypatch, tmp_path, extension):
    path = tmp_path / ("snapshot." + extension)
    data = sample(extension)
    path.write_bytes(data)
    before = path.stat()
    loader = DocumentLoader()
    method = "_load_" + loader.SUPPORTED_EXTENSIONS[path.suffix]
    parse = getattr(loader, method)

    def swap(*args):
        path.write_bytes(data.replace("Bản gốc".encode(), b"temporary"))
        try:
            return parse(*args)
        finally:
            path.write_bytes(data)
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))

    monkeypatch.setattr(loader, method, swap)
    docs = loader.load(path)
    assert "Bản gốc" in docs[0].page_content
    assert docs[0].metadata["source_sha256"] == hashlib.sha256(data).hexdigest()


def test_snapshot_requires_bytes_and_retains_docx_limits(monkeypatch):
    loader = DocumentLoader()
    with pytest.raises(TypeError, match="immutable"):
        loader.load_bytes(bytearray(b"text"), "a.txt")
    with pytest.raises(ValueError, match="Unsupported"):
        loader.load_bytes(b"not a document", "a.unknown")
    doc = loader.load_bytes(b"abc", "a.txt", metadata={"file_size": 99})[0]
    assert doc.metadata["file_size"] == 3
    assert "absolute_source" not in doc.metadata
    monkeypatch.setattr("src.core.knowledge_ingestion.MAX_DOCX_UNCOMPRESSED", 1)
    with pytest.raises(ValueError, match="expansion limit"):
        extract_catalog_documents("a.docx", sample("docx"))


def test_changed_file_keeps_previous_batch(monkeypatch, tmp_path):
    rag = pipeline(monkeypatch, tmp_path, use_document_cards=True)
    files = {name: tmp_path / name for name in ("one.txt", "two.csv")}
    try:
        for path in files.values():
            path.write_bytes(b"column\nfirst")
        rag.add_files(files)
        prior = [rag.document_text(name) for name in files]
        cards = rag.list_documents(include_cards=True)
        for path in files.values():
            path.write_bytes(b"column\nsecond")
        parse = rag.document_loader._load_csv

        def change(*args):
            files["two.csv"].write_bytes(b"column\nchanged while loading")
            return parse(*args)

        monkeypatch.setattr(rag.document_loader, "_load_csv", change)
        with pytest.raises(ValueError, match="changed during loading"):
            rag.add_files(files)
        assert prior == [rag.document_text(name) for name in files]
        assert cards == rag.list_documents(include_cards=True)
        assert rag.vector_store.count() == rag.num_chunks == 2
        assert rag._card_store.count() == rag.num_cards == 2
        assert counts(tmp_path) == (0, 0)
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


def test_catalog_uses_immutable_bytes_without_staging_another_copy(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Catalog extraction staged another copy of the source")

    data = {ext: sample(ext) for ext in ("docx", "json", "html", "csv")}
    monkeypatch.setattr("tempfile.TemporaryDirectory", unexpected)
    for ext, content in data.items():
        docs = extract_catalog_documents("folder/doc." + ext, content)
        assert "Bản gốc" in docs[0].page_content
        assert all("source" not in doc.metadata for doc in docs)
