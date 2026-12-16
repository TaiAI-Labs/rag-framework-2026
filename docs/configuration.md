# Configuration Guide

## Overview

The Ultimate RAG Framework uses a centralized configuration system that supports:
- Environment variables
- .env files
- Default values
- Programmatic configuration

## Environment Variables

### LLM Configuration

```bash
# OpenAI
OPENAI_API_KEY=your_openai_api_key_here

# Anthropic
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# Default LLM settings
DEFAULT_LLM_PROVIDER=openai
DEFAULT_LLM_MODEL=gpt-4o-mini
DEFAULT_TEMPERATURE=0.7
```

`DEFAULT_LLM_MODEL` and `DEFAULT_EMBEDDING_MODEL` are optional. When unset,
the model is chosen per provider from one table in `src/utils/config.py`
(`DEFAULT_LLM_MODELS` / `DEFAULT_EMBEDDING_MODELS`): `gpt-4o-mini` for OpenAI,
`claude-opus-5-5` for Anthropic, `llama3` for Ollama, and `BAAI/bge-m3`
for HuggingFace embeddings. Pipelines (`NaiveRAG`, `AdvancedRAG`, ...) use the
same table when `llm_model` / `embedding_model` are not passed.

### Ox Alpha via OpenRouter

Ox Alpha uses OpenRouter's OpenAI-compatible endpoint and a dedicated key so it
does not interfere with the default RAG model or optional OpenAI embeddings:

```bash
OPENROUTER_API_KEY=sk-or-v1-your-openrouter-key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OX_MODEL=stealth/ox-alpha
OX_TEMPERATURE=1.0

MAX_UPLOAD_SIZE_MB=25
MAX_MULTIMODAL_FILES=4
MAX_MULTIMODAL_TOTAL_SIZE_MB=50
```

`MAX_UPLOAD_SIZE_MB` applies per file. The dedicated routes are `GET /ox/status`,
`POST /ox/chat`, `POST /ox/analyze`, and `POST /ox/analyze/url`. For large videos,
prefer the URL route; the RAG API validates the URL but leaves fetching to the
multimodal provider. Uploaded media and prompts leave this API process and are
subject to the selected provider's retention and privacy policy.

### Embedding Configuration

```bash
# Default embedding settings
DEFAULT_EMBEDDING_PROVIDER=huggingface
DEFAULT_EMBEDDING_MODEL=BAAI/bge-m3
# Device for local embedding models (cpu, cuda, mps; default: cuda when available).
# On a 4 GB GPU bge-m3 and the reranker do not fit together: put embeddings on cpu.
# EMBEDDING_DEVICE=cpu

# Cross-encoder the API reranks with (ENABLE_RERANKING=true)
DEFAULT_RERANKER_MODEL=AITeamVN/Vietnamese_Reranker
```

### Vector Store Configuration

```bash
# Default vector store: qdrant (default) or faiss
DEFAULT_VECTOR_STORE=qdrant
DEFAULT_COLLECTION_NAME=default
# Embedded Qdrant (no server) and saved FAISS indexes live here
PERSIST_DIRECTORY=data/vector_store

# Qdrant server: set only when one is running (docker-compose uses http://qdrant:6333)
# QDRANT_URL=http://localhost:6333
# QDRANT_API_KEY=your_qdrant_api_key_here

# Weaviate (production)
WEAVIATE_URL=http://localhost:8080
WEAVIATE_API_KEY=your_weaviate_api_key_here
```

### RAG Configuration

```bash
# Text splitting
CHUNK_SIZE=500
CHUNK_OVERLAP=50

# Retrieval
RETRIEVAL_K=5

# Features
ENABLE_HYBRID_SEARCH=true
RAG_BM25_ENGINE=legacy
ENABLE_RERANKING=true
ENABLE_PARENT_CONTEXT=true   # return parent chunks (about 2x context, much better recall)
ENABLE_DOCUMENT_CARDS=true  # one LLM card per document at ingest, for questions across documents
ENABLE_GRAPH=false          # knowledge graph + community reports at ingest (GraphRAG, "graph" extra)
ENABLE_LATE_CHUNKING=false  # chunk vectors read within the whole document (local models; index again after changing)
# LATE_CHUNKING_MAX_TOKENS=512     # tokens read at once (0: the model's limit)
# LATE_CHUNKING_CHUNK_WEIGHT=0.7   # share of each chunk read alone (0: pure late chunking)
```

Set `LATE_CHUNKING_MAX_TOKENS` to a positive integer or use `0` for the
encoder's limit. Negative limits are rejected before indexing. The encoder
must have space for at least one content token after special tokens and must
return one finite vector of the same dimension per token in every window.
Pooling keeps a running sum and count per chunk. Each overlap contributes
once. Token offsets and the encoder input IDs still scale with page length.

Each input page keeps its own context even if another page has the same
source, offset and passage. Page positions are local to the indexing call
and stay out of stored metadata. A rewritten passage without a matching
offset is embedded on its own. Reindexing with late chunking recomputes
and writes vectors for unchanged passages too, because neighboring text
can change their meaning. Reindex the full source after changing settings.

When providing vectors to `VectorStoreManager.add_documents`, pass exactly one
finite vector per document. Each vector must fit float32 and match the index
dimension. Boolean values are invalid as vector components or IDs. Omit `ids`
for generated IDs or supply one distinct ID per document. Use string IDs for
portability. Qdrant uses nonnegative integers as uint64 point IDs and maps
negative integers like their string representation. It checks
uniqueness after conversion to point IDs. The manager checks the
whole vector batch before sending the first 64 points or deleting FAISS entries.
Precomputed Qdrant writes read the collection schema to check its dimension.
These checks cover malformed inputs. Use the Qdrant transaction journal for
recovery from an interrupted network write.

### BM25 engine

`RAG_BM25_ENGINE` accepts `legacy` (default), `postings`, `compact`, `compact_prefix`
and the experimental `packed` option. Set it before startup. Each knowledge base builds
its own indexes for accented and folded queries when hybrid search is enabled.
The packed engine reuses unchanged text frequencies on refresh and rebuilds both
posting buffers. Existing readers keep their previous buffers.

The packed builder rejects a channel if its estimated payload, offsets, cursor and
denominator exceed 256 MiB. Python objects, temporary arrays, the other channel and
previous generations use additional memory. Test on an isolated copy with journaling
enabled before changing a deployment. To revert, restore the previous setting and
restart. BM25 indexes are rebuilt from stored chunks at startup.

### Knowledge bases

```bash
# Requests take "kb" (JSON field, form field for /ingest, query parameter for
# /search and GET /documents). Each knowledge base is a collection of its own:
# "<DEFAULT_COLLECTION_NAME>--<kb>"; the default one is DEFAULT_COLLECTION_NAME.
# They share the embedding model, reranker, LLM and Qdrant client. Writing to a
# new name creates it; GET /kbs lists them, DELETE /kbs/{name} drops one.
# Access per API key (with ENABLE_API_AUTH); a key not listed reaches "default" only:
# KB_ACCESS=key-hr=hr;key-admin=*
```

### Chat sessions

```bash
# POST /chat keeps one history per session_id. Each follow-up is rewritten by the
# LLM into a standalone question from the last turns (one call per follow-up), then
# answered like /query. Sessions live in memory unless CHAT_SESSIONS_DIR is set
# (one JSON file each); with ENABLE_API_AUTH only the key that started a session
# can read or continue it.
# CHAT_SESSIONS_DIR=data/chat_sessions
CHAT_MAX_SESSIONS=1000     # sessions kept in memory (least recently used leave first)
CHAT_SESSION_TTL=86400     # seconds a session may stay unused
CHAT_HISTORY_TURNS=3       # turns the rewrite of a follow-up reads
```

### Caching

```bash
ENABLE_CACHE=true
CACHE_TTL=3600
REDIS_URL=redis://localhost:6379
```

### Logging

```bash
LOG_LEVEL=INFO
LANGCHAIN_VERBOSE=false
```

## .env File

Create a `.env` file in the project root:

```bash
# Copy the example
cp .env.example .env

# Edit with your values
OPENAI_API_KEY=sk-...
DEFAULT_LLM_MODEL=gpt-4o
CHUNK_SIZE=500
```

`.env` is loaded first, then `.env.local` (git-ignored) overrides it for local
secrets. Set `RAG_DISABLE_DOTENV=1` to skip both files; the test suite does
this in `tests/conftest.py` so real credentials never reach tests.

## Programmatic Configuration

### Using Config Class

```python
from src.utils.config import Config

# Load configuration
config = Config()

# Get values
api_key = config.get("OPENAI_API_KEY")
chunk_size = config.get_int("CHUNK_SIZE", default=500)
enable_hybrid = config.get_bool("ENABLE_HYBRID_SEARCH", default=True)

# Get configuration groups
llm_config = config.get_llm_config()
embedding_config = config.get_embedding_config()
rag_config = config.get_rag_config()
```

### Direct Initialization

```python
from src.rag import NaiveRAG

# Initialize with specific configuration
rag = NaiveRAG(
    llm_provider="openai",
    llm_model="gpt-4o",
    llm_api_key="sk-...",
    embedding_provider="huggingface",
    embedding_model="sentence-transformers/all-MiniLM-L6-v2",
    vector_store_provider="faiss",
    chunk_size=500,
    chunk_overlap=50,
    retrieval_k=5,
)
```

## Configuration Options

### LLM Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `llm_provider` | str | "openai" | LLM provider |
| `llm_model` | str | "gpt-4o-mini" | Model name |
| `llm_api_key` | str | None | API key |
| `temperature` | float | 0.7 | Generation temperature |
| `max_tokens` | int | None | Max tokens to generate |
| `streaming` | bool | False | Enable streaming |

### Embedding Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `embedding_provider` | str | "huggingface" | Embedding provider |
| `embedding_model` | str | "BAAI/bge-m3" | Model name |
| `batch_size` | int | 32 | Batch size for embedding |

### Vector Store Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `vector_store_provider` | str | "faiss" | Vector store backend |
| `collection_name` | str | "default" | Collection name |
| `persist_directory` | str | None | Persistence directory |

### RAG Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `chunk_size` | int | 500 | Chunk size for splitting |
| `chunk_overlap` | int | 50 | Overlap between chunks |
| `retrieval_k` | int | 5 | Documents to retrieve |
| `use_hybrid` | bool | False | Enable hybrid search |
| `use_reranking` | bool | False | Enable re-ranking |

## Provider-Specific Configuration

### OpenAI

```python
from src.core.llm import LLMManager

llm = LLMManager(
    provider="openai",
    model="gpt-4o",  # or gpt-4o-mini, gpt-4-turbo, gpt-3.5-turbo
    api_key="sk-...",
    temperature=0.7,
)
```

### Anthropic

```python
llm = LLMManager(
    provider="anthropic",
    model="claude-opus-5-5",  # or claude-sonnet-5-5, claude-haiku-4-5
    api_key="sk-ant-...",
)
```

Current Claude models (Opus 4.7 and later, Sonnet 5 and later) reject
`temperature`/`top_p`/`top_k`; `LLMManager` sends `temperature` only to models
that accept it (Claude Haiku 4.5, Sonnet 4.x, Opus 4.6 and older).

### Local (Ollama)

```python
llm = LLMManager(
    provider="ollama",
    model="llama3",  # or mistral, phi3, etc.
    temperature=0.7,
)
```

### HuggingFace Embeddings

```python
from src.core.embeddings import EmbeddingsManager

embeddings = EmbeddingsManager(
    provider="huggingface",
    model_name="sentence-transformers/all-MiniLM-L6-v2",  # 384 dimensions
    # or "sentence-transformers/all-mpnet-base-v2"  # 768 dimensions
    device="cuda",  # or "cpu", "mps"
)
```

### OpenAI Embeddings

```python
embeddings = EmbeddingsManager(
    provider="openai",
    model_name="text-embedding-3-small",  # or text-embedding-3-large
    api_key="sk-...",
)
```

## Advanced Configuration

### Custom System Prompt

```python
rag = NaiveRAG(
    system_prompt="""You are a helpful AI assistant.

Context:
{context}

Question: {question}

Answer based ONLY on the context above."""
)
```

### Custom Chunking Strategy

```python
from src.core.text_splitter import TextSplitter

splitter = TextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    separators=["\n\n", "\n", ". ", " ", ""],
    keep_separator=True,
)
```

### Production Configuration

```python
from src.rag import AdvancedRAG

rag = AdvancedRAG(
    llm_provider="openai",
    llm_model="gpt-4o",
    embedding_provider="huggingface",
    vector_store_provider="qdrant",  # Production vector store
    chunk_size=500,
    chunk_overlap=50,
    retrieval_k=5,
    use_hybrid=True,
    use_reranking=True,
)
```

## Best Practices

1. **Never commit API keys**: Use .env files or environment variables
2. **Use appropriate models**: Balance cost and quality
3. **Tune chunk size**: 200-500 tokens for most use cases
4. **Enable caching**: Reduce API calls and latency
5. **Monitor usage**: Track API costs and performance
6. **Test configurations**: Validate settings before production
