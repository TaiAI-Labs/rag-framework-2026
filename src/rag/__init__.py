"""
RAG Pipelines
=============

Multiple RAG implementation patterns for different use cases.

Supported patterns:
- NaiveRAG: Basic vector search + LLM generation
- AdvancedRAG: Hybrid search with re-ranking
- AgenticRAG: Agent-based retrieval with LangGraph
- GraphRAG: Knowledge graph integration
- AdaptiveRAG: Intelligent routing based on query complexity
- CrossStoryRAG: Story-level motif, moral, and character analysis
- ChatRAG: Multi-turn chat sessions over AdvancedRAG
- KnowledgeBases: Several named knowledge bases over one set of models
"""

from src.rag.naive_rag import NaiveRAG
from src.rag.advanced_rag import AdvancedRAG
from src.rag.agentic_rag import AgenticRAG
from src.rag.graph_rag import GraphRAG
from src.rag.adaptive_rag import AdaptiveRAG
from src.rag.cross_story_rag import CrossStoryRAG, StoryRecord
from src.rag.conversation import ChatRAG, ChatSessions
from src.rag.knowledge_bases import KnowledgeBases

__all__ = [
    "NaiveRAG",
    "AdvancedRAG",
    "AgenticRAG",
    "GraphRAG",
    "AdaptiveRAG",
    "CrossStoryRAG",
    "StoryRecord",
    "ChatRAG",
    "ChatSessions",
    "KnowledgeBases",
]
