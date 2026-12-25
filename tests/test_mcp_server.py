"""MCP server: the knowledge base as tools, through a real MCP client in memory (no models)."""

import asyncio
import threading
from contextlib import asynccontextmanager

import pytest

pytest.importorskip("mcp")

from src.mcp_server import create_server  # noqa: E402
from src.rag.advanced_rag import _join_passages  # noqa: E402
from tests.test_document_cards import STORIES, card_calls, card_reply, make_rag, write_corpus  # noqa: E402

# Long enough for several parent passages (chunk_size=160) that overlap.
LONG_STORY = (
    "# Sọ Dừa\n\n"
    "Ngày xưa có hai vợ chồng nghèo đi ở cho nhà phú ông. Người vợ uống nước trong cái sọ dừa rồi "
    "có mang, sinh ra một đứa bé không chân không tay, tròn như quả dừa. Bà mẹ đặt tên con là Sọ Dừa.\n\n"
    "Sọ Dừa xin mẹ cho đến chăn bò nhà phú ông. Cậu chăn bò rất giỏi, con nào con nấy bụng no căng. "
    "Ba cô con gái phú ông thay phiên nhau mang cơm cho cậu. Cô út hiền lành, đối xử tử tế với Sọ Dừa.\n\n"
    "Sọ Dừa đem đủ sính lễ đến hỏi cô út. Trong ngày cưới, cậu hiện nguyên hình là một chàng trai khôi ngô, "
    "về sau đỗ trạng nguyên và đi sứ. Hai cô chị ghen tức, đẩy cô em xuống biển, nhưng cô út thoát nạn."
)

SO_DUA_CARD = "Tiêu đề: Sọ Dừa\nMô-típ, chủ đề: người mang lốt xấu xí; cô út hiền lành được đền đáp"


def reply(prompt):
    if "document card for a search index" in prompt and "Tài liệu: so_dua.md" in prompt:
        return SO_DUA_CARD
    return card_reply(prompt)


@asynccontextmanager
async def connect(server):
    """A client session on the server, with mcp 2.x or 1.x."""
    try:
        from mcp import Client
    except ImportError:  # mcp 1.x
        from mcp.shared.memory import create_connected_server_and_client_session

        async with create_connected_server_and_client_session(server._mcp_server) as session:
            yield session
        return
    async with Client(server) as client:
        yield client


def run(server, calls):
    """Make tool calls in one session: ``[(name, arguments), ...]`` -> result dicts (camelCase keys)."""
    async def session():
        async with connect(server) as client:
            results = []
            for name, arguments in calls:
                result = await client.call_tool(name, arguments)
                results.append(result.model_dump(by_alias=True))
            return results

    return asyncio.run(session())


def call(server, name, arguments=None):
    return run(server, [(name, arguments or {})])[0]


def tool_names(server):
    async def names():
        async with connect(server) as client:
            return sorted(tool.name for tool in (await client.list_tools()).tools)

    return asyncio.run(names())


def error_text(result):
    assert result["isError"], result
    return result["content"][0]["text"]


@pytest.fixture
def served(monkeypatch, tmp_path):
    """A server over an indexed corpus of three stories, with the chat model that wrote the cards."""
    rag, chat = make_rag(monkeypatch, tmp_path, reply=reply, retrieval_k=2)
    rag.add_documents(write_corpus(tmp_path / "docs", {**STORIES, "so_dua.md": LONG_STORY}))
    return create_server(rag), rag, chat


def test_the_agent_can_only_read_unless_writes_are_allowed(served, monkeypatch, tmp_path):
    server, rag, _ = served
    assert tool_names(server) == ["list_documents", "read_document", "search"]
    assert tool_names(create_server(rag, allow_write=True)) == [
        "add_documents", "delete_documents", "list_documents", "read_document", "search",
    ]


def test_read_document_rejects_a_blocked_index_even_for_a_cached_passage(served):
    server, rag, _ = served
    params = {"document": "so_dua.md", "offset": 100, "max_chars": 100}
    page = call(server, "read_document", params)["structuredContent"]["text"]
    assert len(page) == 100
    rag._index_failed = True
    result = call(server, "read_document", params)
    assert "check recovery" in error_text(result)
    assert page not in str(result)
    assert not result.get("structuredContent")


def test_recovery_errors_are_consistent_across_mcp_tools(tmp_path):
    from src.core.index_transaction import IndexRecoveryRequired

    def unavailable():
        raise IndexRecoveryRequired("unavailable collection private-collection-name")

    (tmp_path / "note.txt").write_text("a note", encoding="utf-8")
    server = create_server(factory=unavailable, warm_up=False, allow_write=True, ingest_root=str(tmp_path))
    results = run(server, [
        ("search", {"query": "a note"}),
        ("list_documents", {}),
        ("read_document", {"document": "note.txt"}),
        ("add_documents", {"paths": ["note.txt"]}),
        ("delete_documents", {"filter": {"file_name": "note.txt"}}),
    ])
    for result in results:
        assert "check recovery" in error_text(result)
        assert "private-collection-name" not in str(result)
        assert not result.get("structuredContent")


def test_search_ranks_passages_and_adds_cards_without_calling_the_llm(served):
    server, _, chat = served
    calls_before = len(chat.prompts)

    result = call(server, "search", {"query": "kẻ tham lam bị trừng phạt", "k": 1})

    hits = result["structuredContent"]["hits"]
    assert [hit["source_id"] for hit in hits] == ["S1", "S2"]
    assert hits[0]["kind"] == "passage"
    assert hits[1]["kind"] == "document_card" and hits[1]["file_name"] == "cay_khe.md"
    assert all(hit["score"] is not None and hit["text"] for hit in hits)
    assert len(chat.prompts) == calls_before


def test_search_follows_filters_and_the_default_k(served):
    server, _, _ = served

    result = call(server, "search", {"query": "Sọ Dừa chăn bò", "filter": {"file_name": "so_dua.md"}})

    hits = result["structuredContent"]["hits"]
    passages = [hit for hit in hits if hit["kind"] == "passage"]
    assert len(passages) == 2  # retrieval_k
    assert {hit["file_name"] for hit in hits} == {"so_dua.md"}


def test_search_rejects_bad_arguments(served):
    server, _, _ = served
    assert call(server, "search", {"query": ""})["isError"]
    assert call(server, "search", {"query": "Tấm", "k": 99})["isError"]


def test_list_documents_gives_counts_and_cards_on_request(served):
    server, _, _ = served

    plain, with_cards = run(server, [("list_documents", {}), ("list_documents", {"include_cards": True})])

    listing = plain["structuredContent"]
    assert [doc["file_name"] for doc in listing["documents"]] == ["cay_khe.md", "so_dua.md", "thach_sanh.md"]
    assert listing["cards"] == 3 and listing["chunks"] > 3
    assert all(doc["has_card"] and doc["card"] is None for doc in listing["documents"])
    cards = {doc["file_name"]: doc["card"] for doc in with_cards["structuredContent"]["documents"]}
    assert "kẻ tham lam bị trừng phạt" in cards["cay_khe.md"]
    assert cards["so_dua.md"] == SO_DUA_CARD


def test_read_document_rebuilds_the_text_from_overlapping_passages(served):
    server, rag, _ = served
    assert len({chunk.metadata["parent_id"] for chunk in rag._chunks
                if chunk.metadata["file_name"] == "so_dua.md"}) > 3

    page = call(server, "read_document", {"document": "so_dua.md", "max_chars": 50000})

    found = page["structuredContent"]
    assert found["file_name"] == "so_dua.md" and found["next_offset"] is None
    assert found["text"] == LONG_STORY


def test_read_document_pages_through_long_texts(served):
    server, _, _ = served
    first, second = run(server, [
        ("read_document", {"document": "so_dua.md", "max_chars": 300}),
        ("read_document", {"document": "so_dua.md", "offset": 300, "max_chars": 300}),
    ])
    first, second = first["structuredContent"], second["structuredContent"]
    assert len(first["text"]) == 300 and first["next_offset"] == 300
    assert first["total_chars"] == second["total_chars"]
    assert LONG_STORY.startswith(first["text"])


def test_page_version_cannot_silently_switch_to_a_replacement(served, tmp_path):
    server, rag, _ = served
    path = tmp_path / "new.txt"
    path.write_text(LONG_STORY, encoding="utf-8")
    rag.add_files({path.name: path})
    args = {"document": path.name, "max_chars": 100}
    first = call(server, "read_document", args)["structuredContent"]
    args.update(offset=first["next_offset"], expected_version=first["version"])
    assert call(server, "read_document", args)["structuredContent"]["text"] == LONG_STORY[100:200]
    path.write_text(LONG_STORY + " Kết thúc.", encoding="utf-8")
    rag.add_files({path.name: path})
    result = call(server, "read_document", args)
    assert "version changed" in error_text(result)
    assert not result.get("structuredContent")
    assert call(server, "read_document", {"document": path.name})["structuredContent"]["version"] != first["version"]


def test_read_document_bounds_and_clips_positions(served, tmp_path):
    from src.mcp_server import MAX_PAGE_POSITIONS

    server, rag, _ = served
    path = tmp_path / "books.csv"
    size = MAX_PAGE_POSITIONS + 2
    path.write_text("Tên\n" + "Sách\n" * size, encoding="utf-8")
    rag.add_files({path.name: path})
    args = {"document": path.name}
    first = call(server, "read_document", args)["structuredContent"]
    assert len(first["positions"]) == MAX_PAGE_POSITIONS
    second = call(server, "read_document", {
        **args, "offset": first["next_offset"], "expected_version": first["version"],
    })["structuredContent"]
    text = first["text"] + second["text"]
    assert second["next_offset"] is None and first["next_offset"] == len(first["text"])
    assert text == "\n\n".join(["Tên: Sách"] * size)
    for n, span in enumerate(first["positions"] + second["positions"], 1):
        assert span["position"] == {"row_number": n}
        assert text[span["start"]:span["end"]] == "Tên: Sách"
    clipped = call(server, "read_document", {**args, "offset": 2, "max_chars": 100})["structuredContent"]
    assert clipped["positions"][0]["start"] == 2
    assert clipped["positions"][-1]["end"] == 102
    hits = call(server, "search", {"query": "Sách", "filter": {"row_number": 2}})["structuredContent"]["hits"]
    assert hits and all(h["position"] == {"row_number": 2} for h in hits)
    assert all(h["source_sha256"] == first["source_sha256"] for h in hits)


def test_read_document_by_source_and_unknown_or_ambiguous_names(served, tmp_path):
    server, rag, _ = served
    source = next(doc["source"] for doc in rag.list_documents() if doc["file_name"] == "thach_sanh.md")
    assert "Lý Thông" in call(server, "read_document", {"document": source})["structuredContent"]["text"]

    assert "list_documents" in error_text(call(server, "read_document", {"document": "khong_co.md"}))

    other = tmp_path / "other"
    other.mkdir()
    (other / "thach_sanh.md").write_text("# Thạch Sanh\n\nMột bản khác của truyện.", encoding="utf-8")
    rag.add_documents(other)
    assert "give one source" in error_text(call(server, "read_document", {"document": "thach_sanh.md"}))


def test_search_on_an_empty_knowledge_base_says_so(monkeypatch, tmp_path):
    rag, _ = make_rag(monkeypatch, tmp_path)
    assert "empty" in error_text(call(create_server(rag), "search", {"query": "Tấm Cám"}))


def test_add_and_delete_documents_within_the_ingest_root(served, tmp_path):
    _, rag, chat = served
    root = tmp_path / "inbox"
    (root / "more").mkdir(parents=True)
    (root / "more" / "cay_tre.md").write_text(
        "# Cây tre trăm đốt\n\nAnh Khoai đọc câu thần chú khắc nhập, khắc xuất.", encoding="utf-8",
    )
    (root / "notes.bin").write_bytes(b"\x00")
    (tmp_path / "secret.md").write_text("# Không được đọc", encoding="utf-8")
    server = create_server(rag, allow_write=True, ingest_root=str(root))
    cards_written = len(card_calls(chat))

    added, outside, unsupported = run(server, [
        ("add_documents", {"paths": ["more"]}),
        ("add_documents", {"paths": [str(tmp_path / "secret.md")]}),
        ("add_documents", {"paths": ["notes.bin"]}),
    ])

    assert added["structuredContent"] == {"files": ["more/cay_tre.md"], "chunks": added["structuredContent"]["chunks"]}
    assert "outside the ingest root" in error_text(outside)
    assert "unsupported" in error_text(unsupported)
    hits = call(server, "search", {"query": "khắc nhập khắc xuất", "k": 1})["structuredContent"]["hits"]
    assert hits[0]["file_name"] == "more/cay_tre.md"
    assert len(card_calls(chat)) == cards_written + 1  # the pipeline's LLM wrote the new card

    removed, again = run(server, [
        ("delete_documents", {"filter": {"file_name": "more/cay_tre.md"}}),
        ("delete_documents", {"filter": {"file_name": "more/cay_tre.md"}}),
    ])
    assert removed["structuredContent"]["removed_chunks"] > 0
    assert "No document matches" in error_text(again)


def test_partial_record_delete_is_refused_without_changing_the_mcp_page(served):
    _, rag, _ = served
    server = create_server(rag, allow_write=True)
    name = "so_dua.md"
    chunks = [c for c in rag._chunks if c.metadata["file_name"] == name]
    assert len(chunks) > 1
    before, result, after = run(server, [
        ("read_document", {"document": name}),
        ("delete_documents", {"filter": {"chunk_id": chunks[0].metadata["chunk_id"]}}),
        ("read_document", {"document": name}),
    ])
    assert "complete files" in error_text(result)
    assert before["structuredContent"]["version"] == after["structuredContent"]["version"]


def test_the_pipeline_is_built_once_on_first_use(monkeypatch, tmp_path):
    rag, _ = make_rag(monkeypatch, tmp_path)
    rag.add_documents(write_corpus(tmp_path / "docs"))
    builds = []
    gate = threading.Event()

    def factory():
        builds.append(1)
        gate.wait(5)
        return rag

    server = create_server(factory=factory, warm_up=False)
    assert builds == []  # nothing loads before a tool needs it

    def search():
        return call(server, "search", {"query": "Thạch Sanh"})

    threads = [threading.Thread(target=search) for _ in range(3)]
    for thread in threads:
        thread.start()
    gate.set()
    for thread in threads:
        thread.join(10)
    assert builds == [1]


def test_create_server_needs_a_pipeline_or_a_factory():
    with pytest.raises(ValueError):
        create_server()


def test_join_passages_places_passages_by_offset():
    text = "Tấm đi chăn trâu.\n\nCám ở nhà. Bụt hiện lên hỏi Tấm"
    # "lên" is shorter than MIN_PASSAGE_OVERLAP: only the offsets show it is shared.
    passages = [(0, "Tấm đi chăn trâu."), (19, "Cám ở nhà"), (28, ". Bụt hiện lên"), (39, "lên hỏi Tấm")]
    assert _join_passages(passages, 20) == text
    # A page starts again at offset 0.
    assert _join_passages([(0, "Trang một."), (0, "Trang hai.")], 20) == "Trang một.\n\nTrang hai."


def test_join_passages_without_offsets_drops_the_splitter_overlap():
    old_index = [(None, "Thạch Sanh chặt đầu chằn tinh"), (None, "đầu chằn tinh hiện nguyên hình")]
    assert _join_passages(old_index, 20) == "Thạch Sanh chặt đầu chằn tinh hiện nguyên hình"
    # Less shared text than MIN_PASSAGE_OVERLAP is not an overlap.
    assert _join_passages([(None, "Hết truyện."), (None, ". Truyện mới")], 20) == "Hết truyện.\n\n. Truyện mới"
    assert _join_passages([], 20) == ""


def test_pipeline_settings_follow_the_environment(monkeypatch):
    from src.utils.config import Config, pipeline_settings

    monkeypatch.setenv("DEFAULT_VECTOR_STORE", "qdrant")
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    monkeypatch.setenv("ENABLE_GRAPH", "true")
    monkeypatch.setenv("RETRIEVAL_K", "7")

    settings = pipeline_settings(Config())

    assert settings["vector_store_url"] == "http://qdrant:6333"
    assert settings["use_graph"] is True and settings["retrieval_k"] == 7
    monkeypatch.setenv("DEFAULT_VECTOR_STORE", "faiss")
    assert "vector_store_url" not in pipeline_settings(Config())
