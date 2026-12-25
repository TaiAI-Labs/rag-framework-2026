"""The standalone MCP process must participate in Qdrant ownership."""
from contextlib import closing
import os
import sqlite3
import uuid

from langchain_core.documents import Document
import pytest

pytest.importorskip("mcp")
pytest.importorskip("qdrant_client")
pytest.importorskip("langchain_qdrant")

from src import mcp_server  # noqa: E402
from tests.test_graph_index import make_rag  # noqa: E402
from tests.test_mcp_server import call, error_text  # noqa: E402


def configure(monkeypatch, tmp_path, *, production=False, server=False):
    journal = tmp_path / ("index-journal.sqlite3" if production else "custom.sqlite3")
    name = "mcp_" + uuid.uuid4().hex
    url = os.environ["QDRANT_TEST_URL"] if server else ""
    env = dict(DEFAULT_VECTOR_STORE="qdrant", DEFAULT_COLLECTION_NAME=name,
               QDRANT_URL=url, PERSIST_DIRECTORY=str(tmp_path / "store_qdrant"),
               ENABLE_DOCUMENT_CARDS="false", ENABLE_GRAPH="false", ENABLE_RERANKING="false")
    if production:
        env.update(RAG_PRODUCTION="true", INGEST_JOB_STATE_PATH=str(tmp_path / "jobs.json"))
    else:
        env.update(INDEX_JOURNAL_PATH=str(journal))
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    def open_index():
        return make_rag(monkeypatch, tmp_path, provider="qdrant", use_graph=False,
                        collection_name=name, vector_store_url=url or None,
                        transaction_journal_path=str(journal))[0]

    return journal, open_index


def serve(monkeypatch, *argv, tool="list_documents", args=None):
    results = []

    def run(server, *a, **kw):
        results.append(call(server, tool, args))

    monkeypatch.setattr(mcp_server.MCPServer, "run", run)
    mcp_server.main(["--lazy", *argv])
    return results[0]


def counts(journal):
    with closing(sqlite3.connect(journal)) as db:
        return tuple(db.execute("SELECT count(*) FROM " + table).fetchone()[0]
                     for table in ("tx", "undo"))


@pytest.mark.parametrize("production", [False, True])
def test_pending_transaction_hidden_from_read_only_mcp(monkeypatch, tmp_path, production):
    journal, open_index = configure(monkeypatch, tmp_path, production=production)
    owner = open_index()
    try:
        owner._journal.begin()
        owner.vector_store.add_documents(
            [Document(page_content="pending", metadata={"source": "draft", "chunk_id": "pending"})],
            ids=["pending"])
    finally:
        # Simulate a process exit after writing and before committing.
        owner._journal._lease.close()
        owner.vector_store.close()
    assert counts(journal) == (1, 1)

    result = serve(monkeypatch, tool="read_document", args={"document": "draft"})
    assert "Index unavailable" in error_text(result)
    assert str(tmp_path) not in error_text(result)
    assert counts(journal) == (1, 1)
    assert serve(monkeypatch, "--allow-write")["structuredContent"]["chunks"] == 0
    assert counts(journal) == (0, 0)
    assert serve(monkeypatch)["structuredContent"]["chunks"] == 0
    # Both modes shut down cleanly even when the caller retains the result.
    reopened = open_index()
    reopened.close_transaction_journal()
    reopened.vector_store.close()


@pytest.mark.skipif(not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")
def test_second_mcp_owner_never_reads_a_live_qdrant_write(monkeypatch, tmp_path):
    _, open_index = configure(monkeypatch, tmp_path, server=True)
    owner = open_index()
    try:
        owner._journal.begin()
        owner.vector_store.add_documents([Document(page_content="pending",
                                         metadata={"source": "draft"})], ids=["pending"])
        for args in ([], ["--allow-write"]):
            result = serve(monkeypatch, *args)
            assert "Index unavailable" in error_text(result)
            assert str(tmp_path) not in error_text(result)
            assert owner._journal.active and owner.vector_store.count() == 1
    finally:
        if owner._journal.active:
            owner._journal.recover()
        owner.close_transaction_journal()
        owner.vector_store.drop()
        owner.vector_store.close()


def test_named_mcp_journals_released_on_shutdown_and_unknown_kb(monkeypatch, tmp_path):
    journal, open_index = configure(monkeypatch, tmp_path)
    owner = open_index()
    owner.close_transaction_journal()
    owner.vector_store.close()
    child = journal.with_name(journal.name + ".kb-history.sqlite3")
    assert serve(monkeypatch, "--kb", "history")["isError"]
    assert not child.exists()
    assert serve(monkeypatch, "--kb", "history", "--allow-write")["structuredContent"]["chunks"] == 0
    assert child.exists()
    assert serve(monkeypatch, "--kb", "history")["structuredContent"]["chunks"] == 0
    with closing(sqlite3.connect(child)) as db:
        db.execute("INSERT INTO tx VALUES ('interrupted')")
        db.commit()
    assert "Index unavailable" in error_text(serve(monkeypatch, "--kb", "history"))
    assert counts(child) == (1, 0)
    reopened = open_index()
    reopened.close_transaction_journal()
    reopened.vector_store.close()


def test_orphaned_undo_refuses_both_modes_and_preserves_evidence(monkeypatch, tmp_path):
    journal, open_index = configure(monkeypatch, tmp_path)
    owner = open_index()
    owner.close_transaction_journal()
    owner.vector_store.close()
    with closing(sqlite3.connect(journal)) as db:
        db.execute("INSERT INTO undo (data) VALUES ('orphan')")
        db.commit()
    for args in ([], ["--allow-write"]):
        assert "Index unavailable" in error_text(serve(monkeypatch, *args))
        assert counts(journal) == (0, 1)


def test_delayed_warm_up_cannot_acquire_leases_after_shutdown():
    from src.core.index_transaction import IndexRecoveryRequired

    with mcp_server._cli_factory({}, "default", False) as build:
        pass
    with pytest.raises(IndexRecoveryRequired):
        build()


def test_production_cli_cannot_bypass_missing_journal_configuration(monkeypatch):
    monkeypatch.setenv("RAG_PRODUCTION", "true")
    with pytest.raises(ValueError, match="INGEST_JOB_STATE_PATH"):
        mcp_server.main(["--lazy"])
