"""Multi-turn chat: follow-ups rewritten into standalone questions, sessions, /chat API (no models)."""

import json

import pytest
from fastapi.testclient import TestClient

from src.rag.conversation import ChatRAG, ChatSessions, Turn, condense_question
from tests.fakes import default_reply

STANDALONE = "Thạch Sanh giết chằn tinh bằng gì?"
FOLLOW_UP = "con no thi dung gi?"  # typed without diacritics, meaningless alone


def chat_reply(prompt):
    if "rewrite follow-up questions" in prompt:
        return f'"{STANDALONE}"\n'
    return default_reply(prompt)


def is_rewrite(prompt):
    return "rewrite follow-up questions" in prompt


def is_answer(prompt):
    return "Context / Ngữ cảnh" in prompt


class Recorder:
    def __init__(self, reply="Câu hỏi độc lập?", error=None):
        self.reply, self.error, self.prompts = reply, error, []

    def generate(self, prompt):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return self.reply


TURNS = [Turn(message="Thạch Sanh là ai?", question="Thạch Sanh là ai?", answer="Một chàng tiều phu [S1]. " * 40)]


def test_a_first_question_is_searched_as_written_without_an_llm_call():
    llm = Recorder()
    assert condense_question(llm, [], "Thạch Sanh là ai?") == "Thạch Sanh là ai?"
    assert llm.prompts == []


def test_a_follow_up_is_rewritten_from_the_last_turns():
    llm = Recorder(reply='  "Thạch Sanh dùng gì?"\nGiải thích thêm')
    older = [Turn(message=f"câu cũ {i}", question="q", answer="a") for i in range(5)]

    question = condense_question(llm, older + TURNS, "chàng dùng gì?", max_turns=2)

    assert question == "Thạch Sanh dùng gì?"  # first line, quotes stripped
    prompt = llm.prompts[0]
    assert "Thạch Sanh là ai?" in prompt and "câu cũ 4" in prompt and "câu cũ 3" not in prompt
    assert "chàng dùng gì?" in prompt and "…" in prompt  # long answers are cut


@pytest.mark.parametrize("llm", [Recorder(error=RuntimeError("down")), Recorder(reply=""), Recorder(reply="x" * 500)])
def test_a_failed_or_unusable_rewrite_keeps_the_message(llm):
    assert condense_question(llm, TURNS, "chàng dùng gì?") == "chàng dùng gì?"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def turn(n):
    return Turn(message=f"m{n}", question=f"q{n}", answer=f"a{n}")


def test_sessions_keep_the_last_turns_of_their_owner_only():
    sessions = ChatSessions(max_turns=2)
    for n in range(3):
        sessions.append("s1", turn(n), owner="alice")

    assert [t.message for t in sessions.get("s1", "alice")] == ["m1", "m2"]
    assert sessions.get("s1", "bob") is None and sessions.get("s1") is None
    assert not sessions.available("s1", "bob") and sessions.available("s2", "bob")
    with pytest.raises(PermissionError):
        sessions.append("s1", turn(9), owner="bob")
    assert not sessions.delete("s1", "bob")
    assert sessions.delete("s1", "alice") and sessions.get("s1", "alice") is None


def test_idle_sessions_expire_and_the_least_recently_used_leave_first():
    clock = Clock()
    sessions = ChatSessions(max_sessions=2, ttl_seconds=60, clock=clock)
    sessions.append("a", turn(1))
    sessions.append("b", turn(2))
    sessions.get("a")  # "b" is now the least recently used
    sessions.append("c", turn(3))
    assert sessions.get("b") is None and sessions.get("a") and sessions.get("c")

    clock.now += 61
    assert sessions.get("a") is None


def test_sessions_on_disk_survive_a_restart_until_they_expire(tmp_path):
    clock = Clock()
    ChatSessions(directory=tmp_path, clock=clock).append("s1", turn(1), owner="alice")
    stored = json.loads((tmp_path / "s1.json").read_text(encoding="utf-8"))
    assert stored["owner"] == "alice" and stored["turns"][0]["message"] == "m1"

    restarted = ChatSessions(directory=tmp_path, ttl_seconds=60, clock=clock)
    assert [t.message for t in restarted.get("s1", "alice")] == ["m1"]

    clock.now += 61
    assert ChatSessions(directory=tmp_path, ttl_seconds=60, clock=clock).get("s1", "alice") is None
    assert not (tmp_path / "s1.json").exists()


def test_session_ids_cannot_name_other_files(tmp_path):
    sessions = ChatSessions(directory=tmp_path)
    with pytest.raises(ValueError):
        sessions.append("../evil", turn(1))
    assert sessions.get("../evil") is None and not sessions.available("../evil")


def test_a_follow_up_is_searched_and_answered_as_a_standalone_question(make_rag):
    rag, llm = make_rag(reply=chat_reply)
    chat = ChatRAG(rag)

    first = chat.chat("Thạch Sanh là ai?")
    assert first["question"] == "Thạch Sanh là ai?"
    assert not any(is_rewrite(p) for p in llm.prompts)

    second = chat.chat(FOLLOW_UP, session_id=first["session_id"])

    assert second["session_id"] == first["session_id"] and second["question"] == STANDALONE
    rewrite = next(p for p in llm.prompts if is_rewrite(p))
    assert "Thạch Sanh là ai?" in rewrite and FOLLOW_UP in rewrite
    answer_prompt = [p for p in llm.prompts if is_answer(p)][-1]
    assert answer_prompt.endswith(STANDALONE) and "Previous conversation" not in answer_prompt
    # The rewrite restored the diacritics: no second rewrite for the search.
    assert not any("search query optimizer" in p for p in llm.prompts)
    history = chat.history(first["session_id"])
    assert [t["question"] for t in history] == ["Thạch Sanh là ai?", STANDALONE]
    assert history[1]["sources"]


def test_without_condensing_each_message_is_searched_as_written(make_rag):
    rag, llm = make_rag(reply=chat_reply)
    chat = ChatRAG(rag, condense=False)
    session = chat.chat("Thạch Sanh là ai?")["session_id"]

    assert chat.chat("Chàng dùng gì?", session_id=session)["question"] == "Chàng dùng gì?"
    assert not any(is_rewrite(p) for p in llm.prompts)


def test_conversational_rag_no_longer_pastes_the_history_into_the_query(make_rag):
    from src.core.memory import ConversationalRAG

    rag, llm = make_rag(reply=chat_reply)
    conversation = ConversationalRAG(rag)
    conversation.query("Thạch Sanh là ai?")
    conversation.query(FOLLOW_UP)

    answer_prompt = [p for p in llm.prompts if is_answer(p)][-1]
    assert answer_prompt.endswith(STANDALONE) and "Previous conversation" not in answer_prompt


def client_for(rag, **options):
    from src.api.app import create_app

    app = create_app(rag_type="naive", vector_store_provider="faiss", **options)
    app.state.rag = rag
    app.state.rag_type = "advanced"
    return TestClient(app)


def test_chat_api_keeps_a_conversation(make_rag):
    rag, _ = make_rag(reply=chat_reply)
    client = client_for(rag)

    first = client.post("/chat", json={"message": "Thạch Sanh là ai?"}).json()
    second = client.post("/chat", json={"message": FOLLOW_UP, "session_id": first["session_id"]}).json()

    assert second["session_id"] == first["session_id"] and second["question"] == STANDALONE
    assert second["citations"] and not second["abstained"]
    history = client.get(f"/chat/{first['session_id']}").json()
    assert [t["message"] for t in history["turns"]] == ["Thạch Sanh là ai?", FOLLOW_UP]

    assert client.delete(f"/chat/{first['session_id']}").status_code == 200
    assert client.get(f"/chat/{first['session_id']}").status_code == 404
    assert client.delete(f"/chat/{first['session_id']}").status_code == 404
    assert client.post("/chat", json={"message": "x", "session_id": "../bad"}).status_code == 422
    assert client.post("/chat", json={"message": ""}).status_code == 422


def test_chat_sessions_belong_to_the_api_key_that_started_them(make_rag):
    rag, _ = make_rag(reply=chat_reply)
    client = client_for(rag, enable_auth=True, api_keys=["key-a", "key-b"])
    alice, bob = {"X-API-Key": "key-a"}, {"Authorization": "Bearer key-b"}

    session = client.post("/chat", json={"message": "Thạch Sanh là ai?"}, headers=alice).json()["session_id"]

    assert client.get(f"/chat/{session}", headers=alice).status_code == 200
    assert client.get(f"/chat/{session}", headers=bob).status_code == 404
    assert client.post("/chat", json={"message": FOLLOW_UP, "session_id": session}, headers=bob).status_code == 404
    assert client.delete(f"/chat/{session}", headers=bob).status_code == 404
    assert client.post("/chat/stream", json={"message": "x", "session_id": session}, headers=bob).status_code == 404
    assert len(client.get(f"/chat/{session}", headers=alice).json()["turns"]) == 1


def test_chat_stream_sends_the_session_and_records_the_turn(make_rag):
    rag, _ = make_rag(reply=chat_reply)
    client = client_for(rag)
    session = client.post("/chat", json={"message": "Thạch Sanh là ai?"}).json()["session_id"]

    response = client.post("/chat/stream", json={"message": FOLLOW_UP, "session_id": session})

    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[0]["status"] == "sources" and events[0]["session_id"] == session
    assert events[0]["question"] == STANDALONE
    assert events[-1]["status"] == "done"
    answer = "".join(e["chunk"] for e in events if e["status"] == "generating")
    turns = client.get(f"/chat/{session}").json()["turns"]
    assert turns[-1]["message"] == FOLLOW_UP and turns[-1]["answer"] == answer


def test_chat_needs_the_advanced_pipeline():
    from src.api.app import create_app

    client = TestClient(create_app(rag_type="naive", vector_store_provider="faiss"))
    assert client.post("/chat", json={"message": "Tấm là ai?"}).status_code == 501
