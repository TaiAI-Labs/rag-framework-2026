"""Several knowledge bases: one collection each, shared models, access per API key (no models)."""

import importlib.util
import hashlib
import json
import secrets
import sys
import threading
from types import ModuleType
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from src.rag.knowledge_bases import KnowledgeBases
from tests.fakes import ScriptedChat, fake_embeddings_manager

HAS_QDRANT = importlib.util.find_spec("qdrant_client") and importlib.util.find_spec("langchain_qdrant")
PROVIDERS = ["faiss", pytest.param("qdrant", marks=pytest.mark.skipif(not HAS_QDRANT, reason="qdrant extra"))]

STORIES = {
    "thach_sanh.md": "# Thạch Sanh\n\nThạch Sanh sống dưới gốc đa, gia tài chỉ có một lưỡi búa của cha.",
    "tam_cam.md": "# Tấm Cám\n\nBụt bảo Tấm thả cá bống xuống giếng và gọi bống lên ăn cơm.",
}
POLICY = "# Quy chế nghỉ phép\n\nNhân viên được nghỉ phép mười hai ngày mỗi năm, báo trước ba ngày."


class WordOverlapReranker:
    def predict(self, pairs, **_kwargs):
        return [float(len(set(q.lower().split()) & set(t.lower().split()))) for q, t in pairs]


SETTINGS = dict(chunk_size=160, chunk_overlap=20, retrieval_k=2, use_document_cards=False)


def default_pipeline(monkeypatch, tmp_path, provider="faiss", **kwargs):
    monkeypatch.setattr("src.rag.advanced_rag.EmbeddingsManager", lambda **_: fake_embeddings_manager())
    from src.rag.advanced_rag import AdvancedRAG

    options = {"use_reranking": False, **kwargs}
    return AdvancedRAG(vector_store_provider=provider, persist_directory=str(tmp_path / "store"),
                       **{**SETTINGS, **options})


def factory(**shared):
    from src.rag.advanced_rag import AdvancedRAG

    return AdvancedRAG(**SETTINGS, use_reranking=shared.get("reranker") is not None, **shared)


def write(directory, files):
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (directory / name).write_text(text, encoding="utf-8")
    return directory


def files_found(rag, query):
    return {doc.metadata.get("file_name") for doc in rag.retrieve(query, k=5)}


@pytest.mark.parametrize("provider", PROVIDERS)
def test_each_knowledge_base_answers_from_its_own_documents(monkeypatch, tmp_path, provider):
    default = default_pipeline(monkeypatch, tmp_path, provider)
    default.add_documents(write(tmp_path / "stories", STORIES))
    kbs = KnowledgeBases(default, factory)

    hr = kbs.get("hr", create=True)
    hr.add_documents(write(tmp_path / "hr", {"nghi_phep.md": POLICY}))

    assert kbs.names() == ["default", "hr"]
    assert hr.vector_store.config.collection_name == "default--hr"
    assert files_found(hr, "nghỉ phép mấy ngày") == {"nghi_phep.md"}
    assert "nghi_phep.md" not in files_found(default, "nghỉ phép mấy ngày")
    assert files_found(hr, "Thạch Sanh búa") == {"nghi_phep.md"}  # the only document it has
    assert kbs.get("hr") is hr and kbs.get() is default and kbs.get("default") is default


@pytest.mark.parametrize("provider", PROVIDERS)
def test_knowledge_bases_share_models_and_the_store_client(monkeypatch, tmp_path, provider):
    reranker = WordOverlapReranker()
    default = default_pipeline(monkeypatch, tmp_path, provider, use_reranking=True,
                               reranker=reranker, reranker_model="fake")
    kbs = KnowledgeBases(default, factory)

    hr = kbs.get("hr", create=True)
    hr.add_documents(write(tmp_path / "hr", {"nghi_phep.md": POLICY}))

    assert hr.embeddings is default.embeddings and hr.llm is default.llm
    assert hr._retriever._reranker is reranker
    if provider == "qdrant":
        assert hr.vector_store._client_owner is default.vector_store


@pytest.mark.parametrize("provider", PROVIDERS)
def test_knowledge_bases_are_found_again_after_a_restart(monkeypatch, tmp_path, provider):
    default = default_pipeline(monkeypatch, tmp_path, provider)
    KnowledgeBases(default, factory).get("hr", create=True).add_documents(
        write(tmp_path / "hr", {"nghi_phep.md": POLICY}))
    default.vector_store.close()  # embedded Qdrant: one client per folder

    restarted = KnowledgeBases(default_pipeline(monkeypatch, tmp_path, provider), factory)

    assert restarted.names() == ["default", "hr"]
    hr = restarted.get("hr")
    assert hr.num_chunks > 0 and files_found(hr, "nghỉ phép") == {"nghi_phep.md"}


@pytest.mark.parametrize("provider", PROVIDERS)
def test_dropping_a_knowledge_base_removes_its_collections(monkeypatch, tmp_path, provider):
    from src.rag.advanced_rag import AdvancedRAG

    default = default_pipeline(monkeypatch, tmp_path, provider, use_document_cards=True)
    default.llm._llm = ScriptedChat(lambda prompt: "Tiêu đề: tài liệu")  # shared: it writes every card
    with_cards = {**SETTINGS, "use_document_cards": True, "use_reranking": False}
    kbs = KnowledgeBases(default, lambda **shared: AdvancedRAG(**with_cards, **shared))
    kbs.get("hr", create=True).add_documents(write(tmp_path / "hr", {"nghi_phep.md": POLICY}))
    kbs.get("sales", create=True).add_documents(write(tmp_path / "sales", {"gia.md": "# Bảng giá\n\nGiá mới."}))
    # FAISS lists its index files, Qdrant its collections: the same names either way.
    assert {"default--hr", "default--hr__cards"} <= set(default.vector_store.collection_names())

    assert kbs.drop("hr")

    assert kbs.names() == ["default", "sales"] and kbs.get("hr") is None
    assert not any(name.startswith("default--hr") for name in default.vector_store.collection_names())
    assert {"default--sales", "default--sales__cards"} <= set(default.vector_store.collection_names())
    assert kbs.get("sales").num_chunks > 0 and kbs.get("sales").num_cards == 1
    assert not kbs.drop("hr")
    with pytest.raises(ValueError):
        kbs.drop("default")
    # Reuse the name, then restart. No old chunks or cards may come back.
    replacement = kbs.get("hr", create=True)
    replacement.add_documents(write(tmp_path / "new-hr", {"new.md": "# Updated\n\nNew handbook."}))
    assert replacement.vector_store.count() == replacement.num_chunks == 1
    assert replacement._card_store.count() == replacement.num_cards == 1
    default.vector_store.close()
    restarted = KnowledgeBases(default_pipeline(monkeypatch, tmp_path, provider, use_document_cards=True),
                               lambda **shared: AdvancedRAG(**with_cards, **shared))
    try:
        assert files_found(restarted.get("hr"), "handbook") == {"new.md"}
        assert restarted.get("hr").num_cards == 1
        assert files_found(restarted.get("sales"), "giá") == {"gia.md"}
    finally:
        restarted.default.vector_store.close()


def test_unknown_names_are_not_created_by_reading_and_bad_names_are_refused(monkeypatch, tmp_path):
    kbs = KnowledgeBases(default_pipeline(monkeypatch, tmp_path), factory)

    assert kbs.get("hr") is None and kbs.names() == ["default"]
    for name in ("HR", "a__cards", "../x", "a b", "-x", "x" * 49):
        with pytest.raises(ValueError):
            kbs.get(name, create=True)


def test_the_reranker_is_loaded_once_for_every_knowledge_base(monkeypatch, tmp_path):
    loads = []

    class CrossEncoder:
        def __init__(self, name, device=None):
            loads.append(name)

        def predict(self, pairs, **_kwargs):
            return [0.0] * len(pairs)

    module = ModuleType("sentence_transformers")
    module.CrossEncoder = CrossEncoder
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    default = default_pipeline(monkeypatch, tmp_path, use_reranking=True, reranker_model="fake-reranker")
    kbs = KnowledgeBases(default, factory)

    for name in ("hr", "sales"):
        kbs.get(name, create=True).add_documents(write(tmp_path / name, {f"{name}.md": POLICY}))
    default.add_documents(write(tmp_path / "stories", STORIES))

    assert loads == ["fake-reranker"]


def test_kb_access_parsing():
    from src.api.app import _parse_kb_access

    assert _parse_kb_access(" key-a = hr, public ;key-b=*;; ") == {"key-a": {"hr", "public"}, "key-b": {"*"}}
    assert _parse_kb_access("") == {}


def client_for(rag, **options):
    from src.api.app import create_app
    from src.rag.advanced_rag import AdvancedRAG

    app = create_app(rag_type="naive", vector_store_provider="faiss", **options)
    app.state.rag = rag
    app.state.rag_type = "advanced"
    app.state.kb_factory = lambda **shared: AdvancedRAG(**SETTINGS, use_reranking=False, **shared)
    return TestClient(app)


def upload(client, kb=None, headers=None):
    return client.post(
        "/ingest?wait=true", files={"files": ("nghi_phep.md", POLICY.encode("utf-8"), "text/markdown")},
        data={"kb": kb} if kb else {}, headers=headers or {},
    )


def answered_from(response):
    assert response.status_code == 200, response.text
    return {source["metadata"]["file_name"] for source in response.json()["sources"]}


def test_api_keeps_knowledge_bases_apart(make_rag):
    rag, _ = make_rag()
    client = client_for(rag)
    question = {"question": "Nhân viên được nghỉ phép mấy ngày?"}

    assert upload(client, kb="hr").status_code == 200

    assert answered_from(client.post("/query", json={**question, "kb": "hr"})) == {"nghi_phep.md"}
    assert "nghi_phep.md" not in answered_from(client.post("/query", json=question))
    kbs = {kb["name"]: kb for kb in client.get("/kbs").json()["knowledge_bases"]}
    assert set(kbs) == {"default", "hr"} and kbs["hr"]["documents"] == 1
    assert [doc["file_name"] for doc in client.get("/documents", params={"kb": "hr"}).json()["documents"]] == [
        "nghi_phep.md"]
    assert client.post("/search", params={"query": "nghỉ phép", "kb": "hr"}).json()["count"] > 0
    chat = client.post("/chat", json={"message": "Nghỉ phép mấy ngày?", "kb": "hr"}).json()
    assert {c["metadata"]["file_name"] for c in chat["sources"]} == {"nghi_phep.md"}

    assert client.post("/query", json={**question, "kb": "khong-co"}).status_code == 404
    assert client.post("/query", json={**question, "kb": "Bad Name"}).status_code == 422
    assert client.delete("/kbs/default").status_code == 400
    assert client.delete("/kbs/hr").status_code == 200
    assert client.post("/query", json={**question, "kb": "hr"}).status_code == 404
    assert client.delete("/kbs/hr").status_code == 404


def test_api_keys_reach_only_their_knowledge_bases(make_rag):
    rag, _ = make_rag()
    client = client_for(
        rag, enable_auth=True, api_keys=["key-hr", "key-all", "key-other"],
        kb_access={"key-hr": {"hr"}, "key-all": {"*"}},
    )
    hr_only, everything, unlisted = ({"X-API-Key": key} for key in ("key-hr", "key-all", "key-other"))
    question = {"question": "Nghỉ phép mấy ngày?"}

    assert upload(client, kb="hr", headers=hr_only).status_code == 200
    assert upload(client, kb="sales", headers=hr_only).status_code == 404

    assert client.post("/query", json={**question, "kb": "hr"}, headers=hr_only).status_code == 200
    assert client.post("/query", json=question, headers=hr_only).status_code == 404  # default not listed
    assert client.post("/query", json={**question, "kb": "hr"}, headers=unlisted).status_code == 404
    assert client.post("/query", json=question, headers=unlisted).status_code == 200
    assert client.post("/query", json={**question, "kb": "hr"}, headers=everything).status_code == 200
    names = lambda headers: [kb["name"] for kb in client.get("/kbs", headers=headers).json()["knowledge_bases"]]  # noqa: E731
    assert names(hr_only) == ["hr"] and names(unlisted) == ["default"] and names(everything) == ["default", "hr"]
    assert client.delete("/kbs/hr", headers=unlisted).status_code == 404
    assert client.delete("/kbs/hr", headers=hr_only).status_code == 200


def test_production_journals_and_replay_are_scoped_to_the_original_kb(monkeypatch, tmp_path):
    from src.api.app import create_app

    monkeypatch.setattr("src.rag.advanced_rag.EmbeddingsManager", lambda **_: fake_embeddings_manager())
    key = secrets.token_urlsafe(32)
    state = tmp_path / "jobs.json"

    def open_client():
        app = create_app(
            production=True, enable_auth=True, api_keys=[key], job_state_path=str(state),
            vector_store_provider="qdrant", persist_directory=str(tmp_path / "store"),
            use_reranking=False, use_document_cards=False,
        )
        return TestClient(app, headers={"X-API-Key": key})

    with open_client() as client:
        assert client.post("/documents", json={"texts": ["Default text"]}).status_code == 200
        assert upload(client, kb="hr").status_code == 200
        assert upload(client, kb="sales").status_code == 200
        assert client.delete("/kbs/sales").status_code == 200
        assert upload(client, kb="sales").status_code == 200
        assert client.get("/ready").status_code == 200
        client.app.state.knowledge_bases.get("hr")._index_failed = True
        assert client.get("/ready").status_code == 503
        assert client.get("/documents?kb=hr").status_code == 503
        assert client.get("/documents?kb=sales").status_code == 200

    # Emulate a restart with a named job and a pre-KB job still in the spool.
    jobs = json.loads(state.read_text(encoding="utf-8"))
    assert [job["kb"] for job in jobs] == ["hr", "sales", "sales"]
    for index, filename in enumerate(("hr.md", "legacy.md")):
        job = jobs[index]
        if index == 1:
            del job["kb"]
            # Pre-KB jobs predate both the versioned spool and the manifest.
            del job["payload_manifest"]
            job["payload_dir"] = "rag-ingest-legacy"
        else:
            job["payload_manifest"]["sha256"] = {filename: hashlib.sha256(POLICY.encode()).hexdigest()}
        job.update(status="running", finished_at=None, files=[filename])
        spool = tmp_path / "ingest-spool" / job["payload_dir"]
        spool.mkdir()
        (spool / filename).write_bytes(POLICY.encode())
    state.write_text(json.dumps(jobs), encoding="utf-8")

    with open_client() as client:
        client.app.state.ingest_jobs.shutdown()
        assert client.get("/ready").status_code == 200
        assert all(job["status"] == "succeeded" for job in client.get("/ingest").json())
        for kb, expected in (("hr", {"nghi_phep.md", "hr.md"}),
                             ("sales", {"nghi_phep.md"}), ("default", {"legacy.md"})):
            response = client.get("/documents", params={"kb": kb})
            assert response.status_code == 200
            assert {doc["file_name"] for doc in response.json()["documents"] if doc["file_name"]} == expected
        assert not list((tmp_path / "ingest-spool").iterdir())


def test_ingest_jobs_and_media_respect_key_scope(make_rag):
    rag, _ = make_rag()
    client = client_for(
        rag, enable_auth=True, api_keys=["hr-key", "other"], kb_access={"hr-key": {"hr"}},
        ox_api_key="test",
    )
    hr = {"X-API-Key": "hr-key"}
    other = {"X-API-Key": "other"}
    job = upload(client, kb="hr", headers=hr).json()
    assert job["kb"] == "hr"
    assert client.get("/ingest", headers=other).json() == []
    assert client.get(f"/ingest/{job['job_id']}", headers=other).status_code == 404
    assert client.get(f"/ingest/{job['job_id']}", headers=hr).json()["files"] == ["nghi_phep.md"]

    named = client.app.state.knowledge_bases.get("hr")
    named.query_multimodal = Mock(return_value={"answer": "ok"})
    client.app.state.ox_llm.generate = Mock(return_value="ok")
    question = {"question": "Nghỉ phép?"}
    assert client.post("/ox/chat", json=question, headers=hr).status_code == 404
    result = client.post("/ox/chat", json={**question, "kb": "hr"}, headers=hr)
    assert answered_from(result) == {"nghi_phep.md"}
    for path in ("/query/multimodal", "/ox/analyze"):
        files = {"files": ("a.png", b"image", "image/png")}
        assert client.post(path, data=question, files=files, headers=hr).status_code == 404
        assert client.post(path, data={**question, "kb": "hr"}, files=files, headers=hr).status_code == 200
        body = {**question, "media": [{"type": "image", "url": "https://example.org/a.png"}]}
        assert client.post(path + "/url", json=body, headers=hr).status_code == 404
        assert client.post(path + "/url", json={**body, "kb": "hr"}, headers=hr).status_code == 200
    assert named.query_multimodal.call_count == 4


def test_cannot_drop_a_kb_with_pending_upload(make_rag, monkeypatch):
    rag, _ = make_rag()
    client = client_for(rag)
    assert upload(client, kb="hr").status_code == 200
    pipeline = client.app.state.knowledge_bases.get("hr")
    release = threading.Event()
    monkeypatch.setattr(pipeline, "add_files", lambda paths, **kwargs: int(release.wait(timeout=5)))
    try:
        response = client.post("/ingest", files={"files": ("x.md", b"x")}, data={"kb": "hr"})
        assert response.status_code == 202
        assert client.delete("/kbs/hr").status_code == 409
    finally:
        release.set()
        client.app.state.ingest_jobs.shutdown()
    assert client.delete("/kbs/hr").status_code == 200


def test_chat_history_keeps_its_kb_across_restarts_and_permission_changes(make_rag, tmp_path):
    from src.rag.conversation import ChatSessions

    rag, _ = make_rag()
    access = {"reader": {"default", "hr"}}
    headers = {"X-API-Key": "reader"}

    def open_client():
        return client_for(rag, enable_auth=True, api_keys=["reader"], kb_access=access,
                          chat_sessions=ChatSessions(directory=tmp_path / "sessions"))

    client = open_client()
    assert upload(client, kb="hr", headers=headers).status_code == 200
    response = client.post("/chat", json={"message": "Nghỉ phép?", "kb": "hr"}, headers=headers)
    session = response.json()["session_id"]
    followup = {"message": "Bao nhiêu ngày?", "session_id": session}
    assert answered_from(client.post("/chat", json=followup, headers=headers)) == {"nghi_phep.md"}
    for path in ("/chat", "/chat/stream"):
        assert client.post(path, json={**followup, "kb": "default"}, headers=headers).status_code == 404

    history = f"/chat/{session}"
    restarted = open_client()
    assert restarted.get(history, headers=headers).status_code == 200
    access["reader"] = {"default"}
    assert restarted.get(history, headers=headers).status_code == 404
    assert restarted.delete(history, headers=headers).status_code == 404
    assert restarted.post("/chat", json=followup, headers=headers).status_code == 404
