"""Late chunking: chunk vectors pooled from their whole document's token vectors (no models)."""

import importlib.util
import re

import numpy as np
import pytest
from langchain_core.documents import Document

from src.core.late_chunking import LateChunker, pool_spans, token_windows
from tests.fakes import HashEmbeddings, fake_embeddings_manager

HAS_QDRANT = importlib.util.find_spec("qdrant_client") and importlib.util.find_spec("langchain_qdrant")
PROVIDERS = ["faiss", pytest.param("qdrant", marks=pytest.mark.skipif(not HAS_QDRANT, reason="qdrant extra"))]

STORY = (
    "# Thạch Sanh\n\nThạch Sanh sống một mình dưới gốc đa, cả gia tài chỉ có một lưỡi búa của cha. "
    "Hằng ngày chàng vào rừng đốn củi đổi gạo nuôi thân.\n\n"
    "Vùng ấy có một con chằn tinh hung dữ. Đêm ấy chàng dùng búa chặt đầu nó, xác hiện nguyên hình con trăn."
)


class WordTokens:
    """Tokens are words. A token's vector is its word's vector plus ``context`` times the window's mean."""

    def __init__(self, max_tokens=1000, context=1.0):
        self.max_tokens = max_tokens
        self.context = context
        self.windows = []
        self._words = HashEmbeddings()

    def tokenize(self, text):
        return [match.span() for match in re.finditer(r"\w+", text)]

    def encode_tokens(self, text, tokens):
        self.windows.append(tokens)
        spans = self.tokenize(text)[tokens[0]:tokens[1]]
        vectors = np.array([self._words.embed_query(text[start:end]) for start, end in spans])
        return vectors + self.context * vectors.mean(axis=0)


def cosine(a, b):
    a, b = np.asarray(a), np.asarray(b)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


@pytest.mark.parametrize("count,size,overlap", [(5, 8, 2), (8, 8, 2), (9, 8, 2), (100, 16, 4), (37, 10, 9), (50, 7, 0)])
def test_token_windows_keep_every_token_once(count, size, overlap):
    windows = token_windows(count, size, overlap)

    kept = [i for _, _, keep_start, keep_end in windows for i in range(keep_start, keep_end)]
    assert kept == list(range(count))
    assert all(end - start <= size and start <= keep_start <= keep_end <= end
               for start, end, keep_start, keep_end in windows)
    assert windows[-1][1] == count


@pytest.mark.parametrize("size", [0, -1, -100, True, 0.5])
def test_token_windows_require_a_positive_step(size):
    with pytest.raises(ValueError, match="positive integer"):
        token_windows(5, size, 2)


def test_small_and_odd_windows_partition_tokens_exactly_once():
    for count in range(33):
        for size in range(1, 13):
            for overlap in (-1, 0, 1, 3, size, 100):
                windows = token_windows(count, size, overlap)
                assert all(0 <= lo <= a <= b <= hi <= count and hi - lo <= size
                           for lo, hi, a, b in windows)
                assert [i for _, _, a, b in windows for i in range(a, b)] == list(range(count))


def test_pool_spans_averages_the_tokens_inside_each_span():
    vectors = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
    tokens = [(0, 3), (4, 7), (8, 11)]

    pooled = pool_spans(vectors, tokens, [(0, 7), (8, 11), (20, 30), (3, 4)], normalize=False)

    assert pooled[0] == [0.5, 0.5] and pooled[1] == [1.0, 1.0]
    assert pooled[2] is None and pooled[3] is None  # no token inside
    assert np.isclose(np.linalg.norm(pool_spans(vectors, tokens, [(0, 11)])[0]), 1.0)


def test_windows_give_the_same_vectors_when_tokens_ignore_context():
    spans = [(0, 40), (40, 120), (120, len(STORY))]
    whole = LateChunker(WordTokens(context=0.0)).embed_spans(STORY, spans)
    encoder = WordTokens(max_tokens=12, context=0.0)

    windowed = LateChunker(encoder, overlap_tokens=4).embed_spans(STORY, spans)

    assert len(encoder.windows) > 3
    assert np.allclose(whole, windowed)


@pytest.mark.parametrize("normalize", [False, True])
@pytest.mark.parametrize("size,overlap", [(1, 0), (5, 1), (8, 4), (64, 16)])
def test_window_pooling_matches_independent_means_with_reused_encoder_buffer(size, overlap, normalize):
    text = "abcdefghi" * 5
    offsets = [(i, min(i + 2, len(text))) if i % 7 else (i, i) for i in range(len(text))]
    spans = [(22, 26), (0, 1), (1, 40), (13, 27), (0, 45), (2, 4), (44, 45), (22, 26)]

    # The output depends on the window. Reusing a scratch buffer must not
    # replace the vectors of earlier windows while pooling later tokens.
    class Scratch:
        max_tokens = size
        buffer = np.empty((size, 17), dtype=np.float32)

        def tokenize(self, text):
            return offsets

        def encode_tokens(self, text, tokens):
            lo, hi = tokens
            self.buffer[:hi-lo] = np.random.default_rng(lo).standard_normal((hi-lo, 17))
            return self.buffer[:hi-lo]

    encoder = Scratch()
    rows = np.empty((len(offsets), 17), dtype=np.float32)
    for start, end, a, b in token_windows(len(offsets), size, overlap):
        rows[a:b] = encoder.encode_tokens(text, (start, end))[a-start:b-start]
    actual = LateChunker(encoder, overlap_tokens=overlap, normalize=normalize).embed_spans(text, spans)
    for (start, end), got in zip(spans, actual, strict=True):
        indices = [i for i, (a, b) in enumerate(offsets) if a < end and b > start and b > a]
        if not indices:
            assert got is None
            continue
        expected = rows[indices].mean(axis=0)
        if normalize:
            expected /= np.linalg.norm(expected)
        np.testing.assert_allclose(got, expected, rtol=1e-6, atol=1e-7)


def test_long_page_releases_token_matrices_between_windows():
    import weakref

    class Tracked(WordTokens):
        def __init__(self):
            super().__init__(max_tokens=8)
            self.live = []

        def encode_tokens(self, text, tokens):
            self.live[:] = [ref for ref in self.live if ref() is not None]
            assert len(self.live) <= 1
            block = super().encode_tokens(text, tokens)
            self.live.append(weakref.ref(block))
            return block

    encoder = Tracked()
    result = LateChunker(encoder, overlap_tokens=3).embed_spans(STORY, [(0, len(STORY))])
    assert len(encoder.windows) >= 5
    assert np.isclose(np.linalg.norm(result[0]), 1.0)
    assert not any(ref() is not None for ref in encoder.live)


@pytest.mark.parametrize("damage", ["nan", "infinite", "negative_offset", "past_end", "reverse_offset"])
def test_invalid_token_offsets_and_values_are_rejected(damage):
    class Invalid(WordTokens):
        def tokenize(self, text):
            tokens = super().tokenize(text)
            tokens[-1] = {"negative_offset": (-1, 4), "past_end": (1, len(text)+1),
                          "reverse_offset": (5, 2)}.get(damage, tokens[-1])
            return tokens

        def encode_tokens(self, text, tokens):
            vectors = super().encode_tokens(text, tokens)
            if damage in ("nan", "infinite"):
                vectors[0, 0] = float("nan" if damage == "nan" else "inf")
            return vectors

    with pytest.raises(ValueError):
        LateChunker(Invalid()).embed_spans(STORY, [(0, len(STORY))])


def test_a_chunk_that_never_names_the_hero_is_closer_to_him_when_read_in_its_story():
    words = HashEmbeddings()
    start = STORY.index("Đêm ấy")
    span = (start, len(STORY))
    assert "Thạch Sanh" not in STORY[start:]

    late = LateChunker(WordTokens()).embed_spans(STORY, [span])[0]
    alone = words.embed_query(STORY[start:])

    query = words.embed_query("Thạch Sanh")
    assert cosine(alone, query) == 0
    assert cosine(late, query) > 0.1


def test_max_tokens_never_exceeds_the_model_limit():
    assert LateChunker(WordTokens(max_tokens=50), max_tokens=8192).max_tokens == 50
    assert LateChunker(WordTokens(max_tokens=50), max_tokens=20).max_tokens == 20
    assert LateChunker(WordTokens(max_tokens=50), max_tokens=0).max_tokens == 50


@pytest.mark.parametrize("limit", [-1, -100, 0.5, True])
def test_invalid_window_options_fail_before_indexing(monkeypatch, tmp_path, limit):
    with pytest.raises(ValueError, match="max_tokens"):
        make_rag(monkeypatch, tmp_path, use_late_chunking=True, late_chunking_max_tokens=limit)
    with pytest.raises(ValueError, match="max_tokens"):
        LateChunker(WordTokens(), max_tokens=limit)


@pytest.mark.parametrize("limit", [0, -1])
def test_encoder_must_have_room_for_content_tokens(limit):
    with pytest.raises(ValueError, match="max_tokens"):
        LateChunker(WordTokens(max_tokens=limit))


@pytest.mark.parametrize("damage", ["extra", "missing", "flat", "empty_dimension"])
def test_bad_token_window_cannot_silently_shift_pooled_vectors(damage):
    class BrokenTokens(WordTokens):
        def encode_tokens(self, text, tokens):
            matrix = super().encode_tokens(text, tokens)
            if damage == "extra":
                return np.vstack([matrix[-1:], matrix])
            if damage == "missing":
                return matrix[:-1]
            if damage == "flat":
                return matrix[:, 0]
            return matrix[:, :0]

    with pytest.raises(ValueError, match="one vector per token"):
        LateChunker(BrokenTokens(max_tokens=12)).embed_spans(STORY, [(0, 20)])


@pytest.mark.parametrize("provider", PROVIDERS)
def test_vector_store_keeps_given_vectors(tmp_path, provider):
    from src.core.vector_store import VectorStoreManager

    manager = fake_embeddings_manager()
    store = VectorStoreManager(
        provider=provider, embeddings=manager, collection_name="late",
        persist_directory=str(tmp_path / provider),
    )
    docs = [Document(page_content="Tấm Cám", metadata={"n": 1}), Document(page_content="Sọ Dừa", metadata={"n": 2})]
    # Each text gets the other's vector: a search must follow the vectors, not the texts.
    vectors = [manager.embed_query("Sọ Dừa"), manager.embed_query("Tấm Cám")]

    store.add_documents(docs, ids=["a", "b"], vectors=vectors)
    assert store.similarity_search("Sọ Dừa", k=1)[0].page_content == "Tấm Cám"

    store.add_documents([Document(page_content="Tấm Cám", metadata={"n": 1})], ids=["a"],
                        vectors=[manager.embed_query("Thạch Sanh")])  # replaces "a"
    assert store.count() == 2
    assert store.similarity_search("Thạch Sanh", k=1)[0].metadata["n"] == 1

    with pytest.raises(ValueError):
        store.add_documents(docs, vectors=vectors[:1])


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("damage", [
    "short_ids", "long_ids", "empty_ids", "duplicate_ids", "width", "inconsistent",
    "nan", "infinity", "overflow", "empty_row", "nested", "string",
    "boolean_component", "boolean_id", "missing_id",
])
def test_invalid_vector_batch_preserves_existing_document(provider, damage):
    from src.core.vector_store import VectorStoreManager

    manager = fake_embeddings_manager(dim=8)
    store = VectorStoreManager(provider, manager, url=":memory:")
    try:
        original = Document(page_content="original")
        store.add_documents([original], ids=["0"])
        docs = [Document(page_content=f"replacement {i}") for i in range(65)]
        ids = [str(i) for i in range(len(docs))]
        vectors = [manager.embed_query(d.page_content) for d in docs]
        if damage == "short_ids":
            ids.pop()
        elif damage == "long_ids":
            ids.append("65")
        elif damage == "empty_ids":
            ids = []
        elif damage == "duplicate_ids":
            ids[-1] = ids[0]
        elif damage == "boolean_id":
            ids[-1] = True
        elif damage == "missing_id":
            ids[-1] = None
        elif damage == "boolean_component":
            vectors[-1][0] = True
        elif damage == "width":
            vectors = [row[:-1] for row in vectors]
        elif damage == "inconsistent":
            vectors[-1].pop()
        elif damage == "empty_row":
            vectors[-1] = []
        elif damage == "nested":
            vectors[-1] = [vectors[-1]]
        elif damage == "string":
            vectors[-1][0] = "1.0"
        else:
            vectors[-1][0] = {"nan": float("nan"), "infinity": float("inf"), "overflow": 1e100}[damage]
        with pytest.raises(ValueError):
            store.add_documents(docs, ids=ids, vectors=vectors)
        assert store.count() == 1
        assert [d.page_content for d in store.get_all_documents()] == ["original"]
    finally:
        store.close()


def test_qdrant_mapped_id_collisions_are_rejected_before_journaling(monkeypatch, tmp_path):
    from src.core.index_transaction import IndexJournal
    from src.core.vector_store import VectorStoreManager, qdrant_point_id

    store = VectorStoreManager("qdrant", fake_embeddings_manager(dim=8), url=":memory:")
    journal = IndexJournal(tmp_path / "journal.sqlite3", [store])
    try:
        journal.begin()
        monkeypatch.setattr(journal, "before_points",
                            lambda *args, **kwargs: pytest.fail("invalid batch entered the journal"))
        with pytest.raises(ValueError):
            store.add_documents([Document(page_content="A"), Document(page_content="B")],
                                ids=["a", qdrant_point_id("a")], vectors=[[1.0] * 8] * 2)
        with pytest.raises(ValueError):
            store.add_documents([Document(page_content="A")], ids=[2 ** 64], vectors=[[1.0] * 8])
        assert qdrant_point_id(2 ** 64 - 1) == 2 ** 64 - 1
        assert store.count() == 0
    finally:
        journal.recover()
        journal.close()
        store.close()


@pytest.mark.parametrize("provider", PROVIDERS)
def test_valid_precomputed_batch_crosses_boundary_without_reembedding(provider):
    from src.core.vector_store import VectorStoreManager

    manager = fake_embeddings_manager(dim=8)
    store = VectorStoreManager(provider, manager, url=":memory:")
    try:
        docs = [Document(page_content=f"row {i}") for i in range(65)]
        vectors = [manager.embed_query(d.page_content) for d in docs]
        if provider == "qdrant":
            _ = store.store  # LangChain may validate the collection dimension on first open.
        before = manager.embeddings.documents_embedded
        ids = store.add_documents(docs, vectors=vectors)
        assert len(set(ids)) == store.count() == 65
        assert manager.embeddings.documents_embedded == before
        assert {d.page_content for d in store.get_all_documents()} == {d.page_content for d in docs}
    finally:
        store.close()


def make_rag(monkeypatch, tmp_path, provider="faiss", encoder=None, **kwargs):
    monkeypatch.setattr("src.rag.advanced_rag.EmbeddingsManager", lambda **_: fake_embeddings_manager())
    if encoder is not None:
        monkeypatch.setattr(
            "src.rag.advanced_rag.late_chunker_for",
            lambda embeddings, max_tokens=None: LateChunker(encoder, max_tokens=max_tokens),
        )
    from src.rag.advanced_rag import AdvancedRAG

    return AdvancedRAG(
        vector_store_provider=provider,
        persist_directory=str(tmp_path / f"store_{provider}"),
        chunk_size=120,
        chunk_overlap=20,
        retrieval_k=2,
        use_hybrid=False,
        use_reranking=False,
        use_document_cards=False,
        **kwargs,
    )


def write_story(directory):
    directory.mkdir(exist_ok=True)
    (directory / "thach_sanh.md").write_text(STORY, encoding="utf-8")
    (directory / "tam_cam.md").write_text("# Tấm Cám\n\nBụt bảo Tấm thả cá bống xuống giếng.", encoding="utf-8")
    return directory


def axe_chunk_score(rag):
    """Similarity of the hero's name and the chunk where the axe falls (it never names him)."""
    hits = rag.vector_store.similarity_search_with_score("Thạch Sanh", k=rag.num_chunks)
    scores = [score for doc, score in hits if "chặt đầu nó" in doc.page_content and "Thạch Sanh" not in doc.page_content]
    assert scores, "the test story must have such a chunk"
    return scores[0]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_indexing_with_late_chunking_reads_each_document_once(monkeypatch, tmp_path, provider):
    encoder = WordTokens()
    late = make_rag(monkeypatch, tmp_path, provider, encoder=encoder, use_late_chunking=True)
    late.add_documents(write_story(tmp_path / "docs"))
    plain = make_rag(monkeypatch, tmp_path / "plain", provider)
    plain.add_documents(write_story(tmp_path / "docs"))

    assert len(encoder.windows) == 2  # one forward pass per document, not per chunk
    assert late.num_chunks == plain.num_chunks > 4
    # FAISS gives a distance (lower is closer), Qdrant a similarity (higher is closer).
    closer = (lambda a, b: a < b) if provider == "faiss" else (lambda a, b: a > b)
    assert closer(axe_chunk_score(late), axe_chunk_score(plain))


def test_every_chunk_span_is_its_text_in_the_document(monkeypatch, tmp_path):
    rag = make_rag(monkeypatch, tmp_path, encoder=WordTokens(), use_late_chunking=True)
    seen = []
    embed_spans = LateChunker.embed_spans

    def spy(self, text, spans):
        seen.extend(text[start:end] for start, end in spans)
        return embed_spans(self, text, spans)

    monkeypatch.setattr(LateChunker, "embed_spans", spy)
    rag.add_documents(write_story(tmp_path / "docs"))

    assert sorted(seen) == sorted(chunk.page_content for chunk in rag._chunks)


def test_chunks_not_found_in_their_document_are_embedded_alone(monkeypatch, tmp_path):
    rag = make_rag(monkeypatch, tmp_path, encoder=WordTokens(), use_late_chunking=True)
    page = Document(page_content=STORY, metadata={"source": "s.md", "file_name": "s.md"})
    found = Document(page_content=STORY[:30], metadata={**page.metadata, "start_index": 0})
    rewritten = Document(page_content="Ngữ cảnh: " + STORY[30:60], metadata={**page.metadata, "start_index": 30})
    unknown = Document(page_content=STORY[60:90], metadata={**page.metadata, "parent_id": "p", "start_index": 0})

    vectors = rag._late_chunk_vectors([page], [found, rewritten, unknown])

    words = rag.embeddings
    assert not np.allclose(vectors[0], words.embed_query(found.page_content))
    assert np.allclose(vectors[1], words.embed_query(rewritten.page_content))
    assert np.allclose(vectors[2], words.embed_query(unknown.page_content))


@pytest.mark.parametrize("damage", ["missing_context", "extra_context", "missing_own", "broadcast"])
def test_misaligned_encoder_output_never_reaches_the_index(monkeypatch, tmp_path, damage):
    rag = make_rag(monkeypatch, tmp_path, encoder=WordTokens(),
                   use_late_chunking=True, late_chunking_chunk_weight=0.5)
    if damage in {"missing_context", "extra_context"}:
        def misaligned(self, text, spans):
            return [] if damage == "missing_context" else [None] * (len(spans) + 1)
        monkeypatch.setattr(LateChunker, "embed_spans", misaligned)
    else:
        monkeypatch.setattr(rag.embeddings, "embed_documents",
                            lambda texts: [] if damage == "missing_own" else [[1.0]] * len(texts))
    with pytest.raises(ValueError):
        rag.add_documents(write_story(tmp_path / "docs"))
    assert rag.num_chunks == rag.vector_store.count() == 0


def test_every_page_of_a_document_is_read_in_its_own_context(monkeypatch, tmp_path):
    encoder = WordTokens()
    rag = make_rag(monkeypatch, tmp_path, encoder=encoder, use_late_chunking=True, late_chunking_chunk_weight=0.0)
    first = Document(page_content="Trang một nói về Tấm Cám.", metadata={"source": "s.pdf", "page_number": 1})
    second = Document(page_content=STORY, metadata={"source": "s.pdf", "page_number": 2})
    start = STORY.index("Đêm ấy")
    chunk = Document(page_content=STORY[start:], metadata={**second.metadata, "start_index": start})

    vectors = rag._late_chunk_vectors([first, second], [chunk])

    assert len(encoder.windows) == 1  # only the second page holds a chunk
    assert cosine(vectors[0], HashEmbeddings().embed_query("Thạch Sanh")) > 0.1


OPENING = "This introduction is shared."


def page_text(topic):
    # A separate first parent passage. Its metadata and text are identical
    # across the pages, while its embedding should depend on the full page.
    return OPENING + "\n\n" + " ".join([topic] * 30)


def opening_scores(rag):
    results = rag.vector_store.similarity_search_with_score("orchard", k=rag.num_chunks)
    return sorted((doc.metadata["chunk_index"], float(score)) for doc, score in results
                  if doc.page_content == OPENING)


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("metadata", [{}, {"source": "same.txt"}])
def test_identical_openings_keep_their_own_context(monkeypatch, tmp_path, provider, metadata):
    rag = make_rag(monkeypatch, tmp_path, provider, encoder=WordTokens(), use_late_chunking=True,
                   late_chunking_chunk_weight=0.0)
    try:
        rag.add_texts([page_text("harbor"), page_text("orchard")], [metadata, metadata])
        first, second = opening_scores(rag)
        assert first[0] < second[0]
        if provider == "faiss":
            assert first[1] > second[1] + 0.1
        else:
            assert second[1] > first[1] + 0.1
    finally:
        rag.vector_store.close()


@pytest.mark.parametrize("provider", PROVIDERS)
def test_changed_context_refreshes_an_unchanged_chunk(monkeypatch, tmp_path, provider):
    rag = make_rag(monkeypatch, tmp_path, provider, encoder=WordTokens(), use_late_chunking=True,
                   late_chunking_chunk_weight=0.0)
    try:
        metadata = {"source": "same.txt"}
        rag.add_texts([page_text("harbor")], [metadata])
        before = opening_scores(rag)
        opening = rag._chunks[0]
        rag._index_prepared([Document(page_content=page_text("orchard"), metadata=metadata)],
                            replaced=[metadata])
        after = opening_scores(rag)
        assert len(before) == len(after) == 1
        assert rag._chunks[0] == opening
        assert rag.vector_store.count() == rag.num_chunks
        if provider == "faiss":
            assert before[0][1] > after[0][1] + 0.1
        else:
            assert after[0][1] > before[0][1] + 0.1
    finally:
        rag.vector_store.close()


def test_unknown_page_and_invalid_offsets_use_only_the_chunk(monkeypatch, tmp_path):
    encoder = WordTokens()
    rag = make_rag(monkeypatch, tmp_path, encoder=encoder, use_late_chunking=True,
                   late_chunking_chunk_weight=0.0)
    docs = [Document(page_content=page_text(word)) for word in ("harbor", "orchard")]
    chunks = [Document(page_content=OPENING, metadata=meta) for meta in (
        {"start_index": 0}, {"start_index": -1}, {"start_index": True}, {"start_index": "0"},
        {"parent_id": "p", "parent_start_index": -1, "start_index": 1},
    )]
    result = rag._late_chunk_vectors(docs, chunks)
    assert not encoder.windows
    assert result == [rag.embeddings.embed_query(OPENING)] * len(chunks)
    with pytest.raises(ValueError, match="page index"):
        rag._late_chunk_vectors(docs, chunks, [0])
    with pytest.raises(ValueError, match="page index"):
        rag._late_chunk_vectors(docs, chunks, [-1] * len(chunks))


def test_chunk_weight_mixes_in_the_chunk_read_alone(monkeypatch, tmp_path):
    page = Document(page_content=STORY, metadata={"source": "s.md", "file_name": "s.md"})
    start = STORY.index("Đêm ấy")
    chunk = Document(page_content=STORY[start:], metadata={**page.metadata, "start_index": start})
    vectors = {}
    for weight in (0.0, 0.5, 1.0):
        rag = make_rag(monkeypatch, tmp_path / str(weight), encoder=WordTokens(),
                       use_late_chunking=True, late_chunking_chunk_weight=weight)
        vectors[weight] = rag._late_chunk_vectors([page], [chunk])[0]
    alone = rag.embeddings.embed_query(chunk.page_content)

    assert np.allclose(vectors[1.0], alone)
    assert np.isclose(np.linalg.norm(vectors[0.5]), 1.0)
    assert cosine(vectors[0.5], alone) > cosine(vectors[0.0], alone)
    assert cosine(vectors[0.5], vectors[0.0]) > cosine(alone, vectors[0.0])
    with pytest.raises(ValueError):
        make_rag(monkeypatch, tmp_path / "bad", use_late_chunking=True, late_chunking_chunk_weight=1.5)


def test_without_a_token_level_model_chunks_are_embedded_alone(monkeypatch, tmp_path, caplog):
    rag = make_rag(monkeypatch, tmp_path, use_late_chunking=True)  # hashed words: no model to read

    rag.add_documents(write_story(tmp_path / "docs"))

    assert rag.num_chunks > 4
    assert "Late chunking needs a local HuggingFace embedding model" in caplog.text


def test_late_chunking_follows_the_environment(monkeypatch):
    from src.utils.config import Config, pipeline_settings

    assert pipeline_settings(Config())["use_late_chunking"] is False
    monkeypatch.setenv("ENABLE_LATE_CHUNKING", "true")
    monkeypatch.setenv("LATE_CHUNKING_MAX_TOKENS", "512")
    monkeypatch.setenv("LATE_CHUNKING_CHUNK_WEIGHT", "0.7")
    settings = pipeline_settings(Config())
    assert settings["use_late_chunking"] is True
    assert settings["late_chunking_max_tokens"] == 512 and settings["late_chunking_chunk_weight"] == 0.7


def test_sentence_transformer_tokens_strip_special_tokens():
    torch = pytest.importorskip("torch")
    from src.core.late_chunking import SentenceTransformerTokens

    class Tokenizer:
        is_fast = True

        def __call__(self, text, add_special_tokens=True, return_offsets_mapping=False):
            spans = [match.span() for match in re.finditer(r"\w+", text)]
            ids = [10 + end - start for start, end in spans]
            if add_special_tokens:
                ids, spans = [0] + ids + [2], [(0, 0)] + spans + [(0, 0)]
            return {"input_ids": ids, **({"offset_mapping": spans} if return_offsets_mapping else {})}

    class Model:
        max_seq_length = 6
        device = "cpu"
        tokenizer = Tokenizer()

        def forward(self, features):
            ids = features["input_ids"][0].float()
            return {"token_embeddings": torch.stack([ids, torch.ones_like(ids)], dim=1)[None]}

    encoder = SentenceTransformerTokens(Model())
    text = "a bb ccc dddd eeeee"

    assert encoder.max_tokens == 4
    assert encoder.tokenize(text) == [(0, 1), (2, 4), (5, 8), (9, 13), (14, 19)]
    assert encoder.encode_tokens(text, (1, 4))[:, 0].tolist() == [12, 13, 14]
    vectors = LateChunker(encoder, overlap_tokens=2).embed_spans(text, [(0, 4), (14, 19)])
    assert len(vectors) == 2 and all(vector is not None for vector in vectors)

    class TruncatedModel(Model):
        def forward(self, features):
            # The remaining rows still fit the content slice, but the leading
            # special token is missing. Accepting this would shift all rows.
            batch = super().forward(features)["token_embeddings"]
            return {"token_embeddings": batch[:, 1:]}

    with pytest.raises(ValueError, match="including special tokens"):
        SentenceTransformerTokens(TruncatedModel()).encode_tokens(text, (1, 4))


def test_sentence_transformer_requires_an_offset_for_every_id():
    from src.core.late_chunking import SentenceTransformerTokens

    class Tokenizer:
        is_fast = True

        def __call__(self, text, add_special_tokens=True, return_offsets_mapping=False):
            if return_offsets_mapping:
                return {"input_ids": [7, 8], "offset_mapping": [(0, 1)]}
            return {"input_ids": [0, 7, 2] if add_special_tokens else [7]}

    class Model:
        max_seq_length = 6
        tokenizer = Tokenizer()

    with pytest.raises(ValueError, match="offset per token"):
        SentenceTransformerTokens(Model()).tokenize("a b")
