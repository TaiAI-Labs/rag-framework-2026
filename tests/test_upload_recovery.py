"""Durable ingestion must replay the accepted files in order, including after failure."""
from hashlib import sha256
import json
import secrets

from fastapi.testclient import TestClient
import pytest

from src.api.app import create_app
from src.api.jobs import IngestJobs
from tests.fakes import fake_embeddings_manager


@pytest.fixture
def durable(monkeypatch, tmp_path):
    monkeypatch.setattr("src.rag.advanced_rag.EmbeddingsManager", lambda **_: fake_embeddings_manager())
    key = secrets.token_urlsafe(32)
    state = tmp_path / "jobs.json"

    def start():
        app = create_app(
            production=True, enable_auth=True, api_keys=[key], job_state_path=str(state),
            vector_store_provider="qdrant", persist_directory=str(tmp_path / "store"),
            use_reranking=False, use_document_cards=False,
        )
        return TestClient(app, headers={"X-API-Key": key})

    return start, state


def upload(client, data, kb="hr"):
    return client.post("/ingest?wait=true", data={"kb": kb},
                       files=[("files", (name, content)) for name, content in data.items()])


def staged(state, job, payload):
    job.update(status="running", started_at=None, finished_at=None, chunks=None)
    folder = state.parent / "ingest-spool" / job["payload_dir"]
    folder.mkdir()
    for name, data in payload.items():
        (folder / name).write_bytes(data)
    return folder


def test_queued_bytes_are_checked_before_indexing(durable, monkeypatch):
    start, state = durable
    with start() as client:
        assert upload(client, {"a.txt": b"previous", "b.csv": b"col\nold"}).status_code == 200
        rag = client.app.state.knowledge_bases.get("hr")
        load = rag.document_loader.load

        def drift(path, *args, **kwargs):
            if path.name == "b.csv":
                path.write_bytes(b"col\nbad")  # Same length as the accepted body
            return load(path, *args, **kwargs)

        monkeypatch.setattr(rag.document_loader, "load", drift)
        incoming = {"a.txt": b"updated", "b.csv": b"col\nnew"}
        failed = upload(client, incoming)
        assert failed.status_code == 500
        assert failed.json()["detail"] == "Ingestion failed"
        assert rag.document_text("a.txt")["text"] == "previous"
        assert rag.document_text("b.csv")["text"] == "col: old"
        assert not list((state.parent / "ingest-spool").iterdir())
        assert client.get("/ready").status_code == 200
        result = client.get("/ingest").json()[0]
        assert result["status"] == "failed" and "payload_manifest" not in result
        assert sha256(b"updated").hexdigest() not in json.dumps(result)


def test_recovery_rejects_swapped_files_until_restored(durable):
    start, state = durable
    files = {"one.txt": b"first", "two.txt": b"other"}
    with start() as client:
        assert upload(client, files).status_code == 200
    jobs = json.loads(state.read_bytes())
    directory = staged(state, jobs[0], dict(zip(files, reversed(files.values()))))
    state.write_text(json.dumps(jobs), encoding="utf-8")
    with start() as client:
        client.app.state.ingest_jobs.shutdown()
        assert client.get("/ready").status_code == 503
        assert client.get("/documents?kb=hr").status_code == 503
        job = client.get("/ingest").json()[0]
        assert job["status"] == "failed" and job["error"] == "Ingestion failed"
        assert "payload_manifest" not in job
        assert (directory / "two.txt").read_bytes() == files["one.txt"]
        assert client.app.state.knowledge_bases.get("hr").document_text("one.txt")["text"] == "first"
    manifest = json.loads(state.read_bytes())[0]["payload_manifest"]
    assert manifest == {"kb": "hr", "sha256": {k: sha256(v).hexdigest() for k, v in files.items()}}
    for name, data in files.items():
        (directory / name).write_bytes(data)
    with start() as client:
        client.app.state.ingest_jobs.shutdown()
        assert client.get("/ready").status_code == 200
        assert client.get("/ingest").json()[0]["status"] == "succeeded"
        assert client.app.state.knowledge_bases.get("hr").num_chunks == 2
        assert not directory.exists()


@pytest.mark.parametrize("fault", ["manifest", "destination", "renamed", "duplicate", "extra", "digest"])
def test_interrupted_job_cannot_be_silently_reinterpreted(durable, fault):
    start, state = durable
    files = {"report.txt": b"accepted text"}
    with start() as client:
        assert upload(client, files).status_code == 200
    jobs = json.loads(state.read_bytes())
    job = jobs[0]
    folder = staged(state, job, files)
    if fault == "manifest":
        job.pop("payload_manifest", None)
    elif fault == "digest":
        job["payload_manifest"]["sha256"]["report.txt"] = None
    elif fault == "destination":
        del job["kb"]
    elif fault == "renamed":
        (folder / "report.txt").rename(folder / "other.txt")
        job["files"] = ["other.txt"]
    elif fault == "duplicate":
        job["files"].append("report.txt")
    else:
        (folder / "additional.txt").write_bytes(b"unexpected")
    state.write_text(json.dumps(jobs), encoding="utf-8")
    with start() as client:
        client.app.state.ingest_jobs.shutdown()
        assert client.get("/ready").status_code == 503
        assert client.get("/ingest").json()[0]["status"] == "failed"
        assert client.app.state.rag.num_chunks == 0
        assert folder.is_dir() and list(folder.iterdir())


@pytest.mark.parametrize("stage", ["prepare", "work"])
def test_failed_recovery_preserves_order_within_each_knowledge_base(tmp_path, stage):
    # A newer upload must not run first and then be overwritten on the next restart.
    path = tmp_path / "jobs.json"
    path.write_text(json.dumps([
        {"kb": kb, "job_id": name, "status": "running", "payload_dir": name, "files": ["a.md"]}
        for kb, name in (("hr", "old"), ("sales", "independent"), ("hr", "new"))
    ]), encoding="utf-8")
    calls, cleaned = [], []
    repaired = False

    def recover(job):
        name = job["job_id"]
        if name in cleaned:
            # Completed jobs can be inspected after a crash between commit
            # and cleanup. The first restart already removed this folder.
            raise FileNotFoundError(name)

        def verify(phase):
            if name == "old" and not repaired and phase == stage:
                raise ValueError("staged file unavailable")

        def work():
            verify("work")
            calls.append(name)
            return 1

        verify("prepare")
        return work, lambda: cleaned.append(name)

    jobs = IngestJobs(state_path=str(path), recover=recover)
    jobs.shutdown()
    assert jobs.recovery_blocked
    assert jobs.get("old")["status"] == "failed"
    assert jobs.get("new")["status"] == "failed"
    assert calls == cleaned == ["independent"]
    repaired = True
    jobs = IngestJobs(state_path=str(path), recover=recover)
    jobs.shutdown()
    assert not jobs.recovery_blocked
    assert calls == cleaned == ["independent", "old", "new"]
    assert all(j["status"] == "succeeded" for j in jobs.list())


@pytest.mark.parametrize("damage", ["missing", "null", "string", "nested", "destination"])
def test_damaged_inventory_is_inspectable_without_exposing_unverified_names(durable, damage):
    start, state = durable
    files = {"private.txt": b"accepted"}
    with start() as client:
        assert upload(client, files).status_code == 200
    job, = json.loads(state.read_bytes())
    folder = staged(state, job, files)
    if damage == "destination":
        job["kb"] = "sales"
    elif damage == "missing":
        del job["files"]
    else:
        job["files"] = {"null": None, "string": "private.txt", "nested": [["private.txt"]]}[damage]
    state.write_text(json.dumps([job]), encoding="utf-8")
    with start() as client:
        client.app.state.ingest_jobs.shutdown()
        assert client.get("/ready").status_code == 503
        listing = client.get("/ingest")
        detail = client.get("/ingest/" + job["job_id"])
        assert listing.status_code == detail.status_code == 200
        assert listing.json() == [detail.json()]
        assert detail.json()["status"] == "failed" and detail.json()["files"] == []
        assert "private.txt" not in listing.text
    saved, = json.loads(state.read_bytes())
    for key in ("files", "kb", "payload_manifest"):
        assert (key in saved) == (key in job) and saved.get(key) == job.get(key)
    assert (folder / "private.txt").read_bytes() == files["private.txt"]


def test_queue_snapshots_do_not_expose_or_modify_the_manifest(tmp_path):
    state = tmp_path / "jobs.json"
    jobs = IngestJobs(state_path=str(state))
    digest = sha256(b"data").hexdigest()
    try:
        with pytest.raises(ValueError, match="manifest"):
            jobs.submit(lambda: 0, ["a.txt"], payload_dir="rag-ingest-v2-missing")
        for invalid in ({}, {"b.txt": digest}, {"a.txt": True}, {"a.txt": "x" * 64}):
            with pytest.raises(ValueError, match="manifest"):
                jobs.submit(lambda: 0, ["a.txt"], payload_dir="staged", payload_sha256=invalid)
        hashes = {"a.txt": digest}
        job, future = jobs.submit(lambda: 1, ["a.txt"], payload_dir="staged", payload_sha256=hashes)
        hashes.clear()
        for item in (job, future.result(timeout=5), jobs.get(job["job_id"]), jobs.list()[0]):
            assert "payload_manifest" not in item
            item["files"].clear()
        assert jobs.get(job["job_id"])["files"] == ["a.txt"]
        saved, = json.loads(state.read_bytes())
        assert saved["payload_manifest"] == {"kb": "default", "sha256": {"a.txt": digest}}
    finally:
        jobs.shutdown()


def test_incomplete_or_conflicting_digests_do_not_replace_a_source(durable, tmp_path):
    start, _ = durable
    with start() as client:
        assert upload(client, {"a.txt": b"previous"}).status_code == 200
        rag = client.app.state.knowledge_bases.get("hr")
        source = tmp_path / "a.txt"
        source.write_bytes(b"new")
        with pytest.raises(ValueError, match="every file"):
            rag.add_files({"a.txt": source}, expected_sha256={})
        with pytest.raises(ValueError, match="Conflicting"):
            rag.add_files({"a.txt": source}, expected_sha256={"a.txt": sha256(b"new").hexdigest()},
                          metadata={"source_sha256": sha256(b"previous").hexdigest()})
        assert rag.document_text("a.txt")["text"] == "previous"


@pytest.mark.parametrize("damage", ["content", "destination"])
def test_repaired_older_upload_cannot_overwrite_a_later_revision(durable, damage):
    start, state = durable
    with start() as client:
        for data in (b"old", b"new", b"initial"):
            assert upload(client, {"a.txt": data}).status_code == 200
    jobs = json.loads(state.read_bytes())
    first = staged(state, jobs[0], {"a.txt": b"bad" if damage == "content" else b"old"})
    if damage == "destination":
        del jobs[0]["kb"]
    second = staged(state, jobs[1], {"a.txt": b"new"})
    # These are the only jobs pending after an interruption.
    state.write_text(json.dumps(jobs[:2]), encoding="utf-8")
    with start() as client:
        client.app.state.ingest_jobs.shutdown()
        assert client.get("/ready").status_code == 503
        assert [j["status"] for j in client.get("/ingest").json()] == ["failed", "failed"]
        if damage == "content":
            assert client.app.state.knowledge_bases.get("hr").document_text("a.txt")["text"] == "initial"
        assert (second / "a.txt").read_bytes() == b"new"
    (first / "a.txt").write_bytes(b"old")
    pending = json.loads(state.read_bytes())
    pending[0]["kb"] = "hr"
    state.write_text(json.dumps(pending), encoding="utf-8")
    with start() as client:
        client.app.state.ingest_jobs.shutdown()
        assert client.get("/ready").status_code == 200
        assert [j["status"] for j in client.get("/ingest").json()] == ["succeeded", "succeeded"]
        rag = client.app.state.knowledge_bases.get("hr")
        assert rag.document_text("a.txt")["text"] == "new"
        assert rag.vector_store.count() == rag.num_chunks == 1
        assert not first.exists() and not second.exists()


@pytest.mark.parametrize("duplicate", ["job_id", "payload_dir"])
def test_duplicate_ownership_stops_before_completed_job_cleanup(tmp_path, duplicate):
    state = tmp_path / "jobs.json"
    records = [{"job_id": "first", "status": "succeeded", "payload_dir": "done", "files": ["a.md"]},
               {"job_id": "next", "status": "queued", "payload_dir": "pending", "files": ["a.md"]}]
    records[1][duplicate] = records[0][duplicate]
    original = json.dumps(records)
    state.write_text(original, encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate ingestion"):
        IngestJobs(state_path=str(state), recover=lambda job: pytest.fail("Premature recovery"))
    assert state.read_text(encoding="utf-8") == original
