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
