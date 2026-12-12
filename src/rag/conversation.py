"""
Multi-turn chat over a RAG pipeline
===================================

A follow-up such as "còn người anh thì sao?" means nothing to a search index.
Each turn after the first is rewritten by the LLM into a standalone question
from the last few turns (one LLM call per follow-up, none for a first
question), and that question goes through the usual pipeline: the same
retrieval, reranking, document cards, citations and answer prompt as a
single query, so what was measured there still holds. The history is not
pasted into the search query (a long query buries the question) nor into
the answer prompt (facts come from the retrieved context only).

Sessions live in memory: idle ones expire, the least recently used go first
when there are too many. With a folder they are also kept on disk, one JSON
file each, and survive restarts. A session can belong to an owner (the API
uses a hash of the caller's key): others cannot read, extend or delete it.

Usage:
    chat = ChatRAG(rag)
    first = chat.chat("Cây khế kể về ai?")
    follow_up = chat.chat("Kết cục của người anh ra sao?", session_id=first["session_id"])
    follow_up["question"]  # the standalone question that was searched and answered
"""

import json
import logging
import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from src.monitoring.tracing import step
from src.rag.knowledge_bases import DEFAULT_KB, valid_name

logger = logging.getLogger(__name__)

CONDENSE_PROMPT = """You rewrite follow-up questions for a document search / Bạn viết lại câu hỏi nối tiếp để tìm tài liệu.
Rewrite the last question so that it can be understood without the conversation: replace
pronouns and references ("he", "that story", "người đó", "truyện ấy") with what they refer to.
Keep the language of the question and write Vietnamese with its diacritics. If the question
is already self-contained, return it unchanged. Do not answer it.
Viết lại câu hỏi cuối để hiểu được mà không cần đọc hội thoại; giữ ngôn ngữ của câu hỏi,
viết tiếng Việt có dấu; câu hỏi đã đủ nghĩa thì giữ nguyên; không trả lời câu hỏi.

Conversation / Hội thoại:
{history}

Last question / Câu hỏi cuối: {question}

Return ONLY the rewritten question / Chỉ trả về câu hỏi đã viết lại."""

# Previous answers are cut in the rewrite prompt: their gist is enough to resolve references.
MAX_ANSWER_CHARS = 400
SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


@dataclass
class Turn:
    """One exchange of a chat session."""
    message: str  # what the user wrote
    question: str  # the standalone question searched and answered
    answer: str
    sources: List[str] = field(default_factory=list)  # sources the answer cites
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))


def format_history(turns: List[Turn], max_turns: int = 3) -> str:
    """The last turns as text for the rewrite prompt, long answers cut."""
    lines = []
    for turn in turns[-max_turns:] if max_turns > 0 else []:
        answer = turn.answer.strip()
        if len(answer) > MAX_ANSWER_CHARS:
            answer = answer[:MAX_ANSWER_CHARS].rstrip() + "…"
        lines.append(f"User / Người dùng: {turn.message.strip()}\nAssistant / Trợ lý: {answer}")
    return "\n\n".join(lines)


def _first_line(reply: str) -> str:
    line = next((line.strip() for line in (reply or "").splitlines() if line.strip()), "")
    return line.strip("\"'`“”‘’ ").strip()


def condense_question(llm: Any, turns: List[Turn], message: str, max_turns: int = 3) -> str:
    """
    The message as a standalone question, from the last ``max_turns`` turns.

    No history: the message itself, without an LLM call. A failed call or an
    unusable reply (empty, much longer than the message) also keeps the
    message: the turn is answered as if it opened the conversation.
    """
    if not turns or max_turns <= 0:
        return message
    prompt = CONDENSE_PROMPT.format(history=format_history(turns, max_turns), question=message.strip())
    with step("condense", input=message) as s:
        try:
            question = _first_line(llm.generate(prompt))
        except Exception as e:
            logger.warning(f"Rewriting the follow-up question failed, searching it as written: {e}")
            return message
        s.update(output=question)
    if not question or len(question) > max(300, 4 * len(message)):
        logger.warning(f"Unusable rewritten question, searching the message as written: {question[:80]!r}")
        return message
    return question


@dataclass
class _Session:
    owner: Optional[str]
    updated: float
    turns: List[Turn]
    kb: str = DEFAULT_KB


class ChatSessions:
    """Chat histories by session id, in memory and optionally on disk."""

    def __init__(
        self,
        directory: Optional[Union[str, Path]] = None,
        max_sessions: int = 1000,
        ttl_seconds: float = 86400,
        max_turns: int = 50,
        clock: Callable[[], float] = time.time,
    ):
        """
        Args:
            directory: Keep each session in ``<directory>/<id>.json`` as well
                (None: memory only, gone on restart)
            max_sessions: Sessions kept in memory; the least recently used
                leave first (from disk too only when they expire)
            ttl_seconds: A session unused this long is forgotten
            max_turns: Turns kept per session (the oldest go first)
            clock: Time source (tests)
        """
        self.directory = Path(directory) if directory else None
        if self.directory:
            self.directory.mkdir(parents=True, exist_ok=True)
        self.max_sessions = max(1, max_sessions)
        self.ttl_seconds = ttl_seconds
        self.max_turns = max(1, max_turns)
        self._clock = clock
        self._sessions: "OrderedDict[str, _Session]" = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex

    @staticmethod
    def valid_id(session_id: str) -> bool:
        return bool(SESSION_ID.match(session_id or ""))

    def _path(self, session_id: str) -> Optional[Path]:
        return self.directory / f"{session_id}.json" if self.directory else None

    def _expired(self, session: _Session) -> bool:
        return self.ttl_seconds > 0 and self._clock() - session.updated > self.ttl_seconds

    def _load(self, session_id: str) -> Optional[_Session]:
        """The live session (memory, then disk); expired ones are dropped. Call under the lock."""
        if not self.valid_id(session_id):
            return None
        session = self._sessions.get(session_id)
        path = self._path(session_id)
        if session is None and path is not None and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                session = _Session(
                    owner=data.get("owner"),
                    kb=data.get("kb", DEFAULT_KB),
                    updated=float(data["updated"]),
                    turns=[Turn(**turn) for turn in data.get("turns", [])],
                )
            except Exception as e:
                logger.warning(f"Unreadable chat session {session_id}: {e}")
                return None
            self._remember(session_id, session)
        if session is not None and self._expired(session):
            self._forget(session_id)
            return None
        if session is not None:
            self._sessions.move_to_end(session_id)
        return session

    def _remember(self, session_id: str, session: _Session) -> None:
        self._sessions[session_id] = session
        self._sessions.move_to_end(session_id)
        while len(self._sessions) > self.max_sessions:
            self._sessions.popitem(last=False)

    def _forget(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
        path = self._path(session_id)
        if path is not None:
            path.unlink(missing_ok=True)

    def knowledge_base(self, session_id: str, owner: Optional[str]) -> Optional[str]:
        """Return the stored destination only to the session owner."""
        with self._lock:
            session = self._load(session_id)
            if session is None or session.owner != owner or not valid_name(session.kb):
                return None
            return session.kb

    def available(self, session_id: str, owner: Optional[str] = None, *, kb: str = DEFAULT_KB) -> bool:
        """Whether ``owner`` may use this id: a new id, or a live session of theirs."""
        if not self.valid_id(session_id):
            return False
        with self._lock:
            session = self._load(session_id)
        return session is None or (session.owner == owner and session.kb == kb)

    def get(self, session_id: str, owner: Optional[str] = None, *,
            kb: str = DEFAULT_KB) -> Optional[List[Turn]]:
        """The turns of a live session of ``owner``; None for an unknown, expired or other's session."""
        with self._lock:
            session = self._load(session_id)
            if session is None or session.owner != owner or session.kb != kb:
                return None
            return list(session.turns)

    def append(self, session_id: str, turn: Turn, owner: Optional[str] = None, *,
               kb: str = DEFAULT_KB) -> None:
        """Add a turn, starting the session when it is new."""
        if not self.valid_id(session_id):
            raise ValueError(f"Invalid session id: {session_id!r}")
        with self._lock:
            session = self._load(session_id)
            if session is None:
                session = _Session(owner=owner, kb=kb, updated=self._clock(), turns=[])
                self._remember(session_id, session)
            elif session.owner != owner or session.kb != kb:
                raise PermissionError(f"Session {session_id} belongs to someone else")
            session.turns = (session.turns + [turn])[-self.max_turns:]
            session.updated = self._clock()
            self._save(session_id, session)

    def delete(self, session_id: str, owner: Optional[str] = None, *, kb: str = DEFAULT_KB) -> bool:
        """Forget a session of ``owner``; False when there is none."""
        with self._lock:
            session = self._load(session_id)
            if session is None or session.owner != owner or session.kb != kb:
                return False
            self._forget(session_id)
            return True

    def _save(self, session_id: str, session: _Session) -> None:
        path = self._path(session_id)
        if path is None:
            return
        data = {"owner": session.owner, "kb": session.kb, "updated": session.updated,
                "turns": [asdict(t) for t in session.turns]}
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)


class ChatRAG:
    """Chat sessions over an AdvancedRAG pipeline."""

    def __init__(self, rag: Any, sessions: Optional[ChatSessions] = None,
                 history_turns: int = 3, condense: bool = True, *, kb: str = DEFAULT_KB):
        """
        Args:
            rag: The pipeline (``query_detailed``, ``prepare``, ``llm``)
            sessions: Where histories are kept (default: memory only)
            history_turns: Turns the rewrite of a follow-up reads
            kb: Knowledge base that owns the session history
            condense: Rewrite follow-ups into standalone questions (one LLM
                call per follow-up); off, each message is searched as written
        """
        self.rag = rag
        self.sessions = sessions or ChatSessions()
        self.history_turns = history_turns
        self.condense = condense
        self.kb = kb

    def _begin(self, message: str, session_id: Optional[str], owner: Optional[str]) -> Tuple[str, List[Turn], str]:
        """Session id, its turns and the standalone question of ``message``."""
        if session_id is None:
            session_id, turns = self.sessions.new_id(), []
        elif not self.sessions.available(session_id, owner, kb=self.kb):
            raise PermissionError(f"Unknown session: {session_id}")
        else:
            turns = self.sessions.get(session_id, owner, kb=self.kb) or []
        question = (
            condense_question(self.rag.llm, turns, message, self.history_turns) if self.condense else message
        )
        return session_id, turns, question

    @staticmethod
    def _options(turns: List[Turn], condensed: bool, options: Dict[str, Any]) -> Dict[str, Any]:
        # A rewritten question already has its diacritics: no second rewrite for the search.
        if turns and condensed and options.get("transform_query") is None:
            options = {**options, "transform_query": False}
        return options

    def chat(self, message: str, session_id: Optional[str] = None, owner: Optional[str] = None,
             **options: Any) -> Dict[str, Any]:
        """
        Answer one message of a conversation.

        Args:
            message: What the user wrote
            session_id: The conversation to continue (None starts one)
            owner: Who the session belongs to (None: anyone)
            **options: Passed to ``query_detailed`` (k, filter, ...)

        Returns:
            ``query_detailed``'s result plus ``session_id`` and ``question``
            (the standalone question searched and answered)

        Raises:
            PermissionError: the session belongs to another owner
        """
        session_id, turns, question = self._begin(message, session_id, owner)
        result = self.rag.query_detailed(question, **self._options(turns, self.condense, options))
        self.record(session_id, message, question, result["answer"], result.get("citations") or [], owner)
        return {**result, "session_id": session_id, "question": question}

    def prepare(self, message: str, session_id: Optional[str] = None, owner: Optional[str] = None,
                **options: Any):
        """
        For streaming: ``(session_id, question, prepared)``.

        Generate with ``rag.stream_prepared(prepared)``, then ``record()`` the turn.
        """
        session_id, turns, question = self._begin(message, session_id, owner)
        prepared = self.rag.prepare(question, **self._options(turns, self.condense, options))
        return session_id, question, prepared

    def record(self, session_id: str, message: str, question: str, answer: str,
               citations: List[Dict[str, Any]], owner: Optional[str] = None) -> None:
        sources = list(dict.fromkeys(str(c.get("source")) for c in citations if c.get("source")))
        turn = Turn(message=message, question=question, answer=answer, sources=sources)
        self.sessions.append(session_id, turn, owner, kb=self.kb)

    def history(self, session_id: str, owner: Optional[str] = None) -> Optional[List[Dict[str, Any]]]:
        turns = self.sessions.get(session_id, owner, kb=self.kb)
        return None if turns is None else [asdict(turn) for turn in turns]
