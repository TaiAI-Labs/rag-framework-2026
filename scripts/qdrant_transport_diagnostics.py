"""Isolated Qdrant transport diagnostics. No retries or new request deadlines."""
from contextlib import contextmanager
from importlib.metadata import version
import os
from unittest.mock import patch

URL = "http://127.0.0.1:6333"
# Qdrant client 1.20.0 already uses (None, 0) on 127.0.0.1. Keep the
# historical (100, 0) control and vary idle reuse alone in the third arm.
LIMITS = {"no_keepalive": (100, 0), "retain": (None, 100)}
MODES = ("default", *LIMITS, "connection_close")


def transport_mode():
    mode = os.environ.get("RAG_BENCHMARK_QDRANT_TRANSPORT", "default")
    if mode not in MODES:
        raise ValueError("Invalid benchmark transport")
    return mode


def transport_metadata():
    mode = transport_mode()
    overrides = None
    if mode in LIMITS:
        capacity, idle = LIMITS[mode]
        overrides = {"max_connections": capacity, "max_keepalive_connections": idle}
    return {"mode": mode, "limits_override": overrides,
            **({"connection_override": "close"} if mode == "connection_close" else {}),
            "qdrant_client": version("qdrant-client"),
            "httpx": version("httpx"), "httpcore": version("httpcore"),
            "langchain_qdrant": version("langchain-qdrant")}


def error_summary(exc):
    """Retain the underlying OS error without logging queries or exception text."""
    chain = []
    seen = set()
    current = exc
    while current is not None and id(current) not in seen and len(chain) < 8:
        seen.add(id(current))
        row = {"exception": type(current).__name__[:64]}
        if isinstance(current, OSError):
            for name in ("errno", "winerror"):
                value = getattr(current, name, None)
                if type(value) is int:
                    row[name] = value
        chain.append(row)
        current = current.__cause__ or current.__context__
    return {"exception": chain[0]["exception"],
            "cause": chain[1]["exception"] if len(chain) > 1 else "NoneType",
            "chain": chain}


@contextmanager
def benchmark_transport():
    mode = transport_mode()
    if mode == "default":
        yield
        return
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RAG_LOAD_TEST_ISOLATED") != "1"
            or os.environ.get("QDRANT_API_KEY") or os.environ.get("QDRANT_URL")):
        raise RuntimeError("Transport experiment requires credential-free isolated CI")
    from httpx import Limits
    from qdrant_client import QdrantClient
    from src.core.vector_store import VectorStoreManager

    original = VectorStoreManager._qdrant_client

    def experimental_client(manager):
        if manager.config.url != URL or manager.config.api_key:
            raise ValueError("Transport experiment requires the isolated service")
        if manager._client_owner is not None or manager._client_access.client is not None:
            return original(manager)
        if mode == "connection_close":
            # Prevent HTTP/1.1 reuse at the protocol boundary. No pool, timeout
            # or retry override, including on the initial corpus upload.
            return QdrantClient(url=URL, headers={"Connection": "close"})
        capacity, idle = LIMITS[mode]
        return QdrantClient(url=URL, limits=Limits(max_connections=capacity,
                                                   max_keepalive_connections=idle))

    with patch.object(VectorStoreManager, "_qdrant_client", experimental_client):
        yield
