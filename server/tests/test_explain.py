"""Tests for grounded paragraph explanations and streaming failures."""
import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from explain import explain_router


class FakeDB:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def execute(self, sql, params=()):
        if "FROM lessons" in sql:
            self._last = "lesson"
        elif "COALESCE" in sql or "style" in sql.lower():
            self._last = "style"
        return self
    def fetchall(self): return []
    def fetchone(self):
        if getattr(self, "_last", None) == "style":
            return None
        # topic_id=1, query, lesson, sources, standards
        return (1, "motion", "Lesson body here.", [{"id": "r1", "page": 1}], [{"number": 91171}])


def make_client(stream_fn=None):
    app = FastAPI()
    replies = []

    def fake_reply(model, messages, task="general", **kw):
        replies.append(task)
        return "Correct. The answer is 9.8 m/s²."

    app.include_router(explain_router(FakeDB, lambda: None, fake_reply, stream_fn))
    return TestClient(app), replies


def test_explain_returns_explanation():
    client, replies = make_client()
    resp = client.post("/lessons/1/explain", json={"question": "What is g?"})
    assert resp.status_code == 200
    body = resp.json()
    assert "explanation" in body
    assert body["status"] == "draft"
    assert "warning" in body
    assert "explain" in replies


def test_a_question_is_kept_for_the_next_lesson():
    asked = []

    class Recording(FakeDB):
        def execute(self, sql, params=()):
            if "INSERT INTO lesson_questions" in sql:
                asked.append(params)
            return super().execute(sql, params)

    app = FastAPI()
    app.include_router(explain_router(Recording, lambda: None, lambda *a, **k: "It means the program crashed."))
    TestClient(app).post("/lessons/4/explain", json={"question": "  What does core dumped mean? "})
    assert asked == [(4, "What does core dumped mean?")]


def test_explain_paragraph_requires_paragraph_field():
    client, _ = make_client()
    resp = client.post("/lessons/1/explain/paragraph", json={"question": "What is g?"})
    assert resp.status_code == 422


def test_explain_paragraph_includes_focus_in_payload():
    captured = []
    app = FastAPI()

    def fake_reply(model, messages, task="general", **kw):
        captured.append(messages)
        return "The paragraph discusses acceleration due to gravity."

    app.include_router(explain_router(FakeDB, lambda: None, fake_reply))
    client = TestClient(app)
    resp = client.post("/lessons/1/explain/paragraph",
                       json={"question": "Explain this", "paragraph": "g = 9.8 m/s²"})
    assert resp.status_code == 200
    import json
    payload = json.loads(captured[0][-1]["content"])
    assert payload.get("paragraph_in_focus") == "g = 9.8 m/s²"
    assert "instruction" in payload
    assert "current lesson section" in payload["instruction"]
    assert "do not mark" in payload["instruction"]
    assert "Only when explicitly marking" in captured[0][0]["content"]
    assert "do not introduce new named substances" in captured[0][0]["content"]
    assert "Never cite a source as support for details it does not contain" in captured[0][0]["content"]
    # Round 20's tutor answered "What does core dumped mean?" with "the sources do not mention it" and nothing else.
    assert "labelled as general knowledge" in captured[0][0]["content"]


def test_explain_missing_lesson_returns_404():
    class NoLesson:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, *a, **kw): return self
        def fetchone(self): return None

    app = FastAPI()
    app.include_router(explain_router(NoLesson, lambda: None, lambda *a, **kw: "x"))
    client = TestClient(app)
    assert client.post("/lessons/99/explain", json={"question": "test"}).status_code == 404


@pytest.mark.parametrize("failure", [None, HTTPException(502, "upstream failed"), OSError("connection lost")])
def test_explain_stream_completion_and_interruption(failure):
    def stream(model, messages, task):
        yield 'data: {"text": "First paragraph."}\n\n'
        if failure:
            raise failure
        yield 'data: {"text": " Second paragraph."}\n\n'

    client, replies = make_client(stream)
    response = client.post("/lessons/1/explain?stream=1", json={"question": "Explain g"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]
    assert events[0] == {"text": "First paragraph."}
    assert ("error" in events[-1]) if failure else events[-1] == {"done": True}
    # A finished reply is checked; an interrupted one is not.
    assert replies == ([] if failure else ["accuracy-check"])


def test_stream_does_not_silently_ignore_save_to_notes():
    client, _ = make_client(lambda *args, **kwargs: iter(()))
    response = client.post("/lessons/1/explain?stream=1",
                           json={"question": "Explain g", "save_to_notes": True})
    assert response.status_code == 422


@pytest.mark.parametrize("diagram,status", [
    (("Force arrows", "<svg>labelled force</svg>", "passed"), 200),
    (("Force arrows", "<svg/>", "flagged"), 422),
    (None, 404),
])
def test_diagram_explanation_is_lesson_scoped_and_grounded(diagram, status):
    captured = []

    class DiagramDB(FakeDB):
        def execute(self, sql, params=()):
            if "FROM diagrams" in sql:
                assert "lesson_id = %s AND topic_id = %s" in sql
                assert params == (9, 1, 1)
                self._last = "diagram"
                return self
            return super().execute(sql, params)

        def fetchone(self):
            return diagram if getattr(self, "_last", None) == "diagram" else super().fetchone()

    def reply(model, messages, **kwargs):
        captured.append(json.loads(messages[-1]["content"]))
        return "The arrow represents force."

    app = FastAPI()
    app.include_router(explain_router(DiagramDB, lambda: None, reply))
    response = TestClient(app).post("/lessons/1/explain", json={"question": "Explain arrows", "diagram_id": 9})
    assert response.status_code == status
    if status == 200:
        assert captured[0]["diagram_in_focus"]["svg"] == diagram[1]
        assert captured[0]["sources"]
        assert "unverified AI illustration" in captured[0]["instruction"]
    else:
        assert not captured


def test_diagram_id_must_be_positive():
    client, calls = make_client()
    assert client.post("/lessons/1/explain", json={"question": "Explain", "diagram_id": 0}).status_code == 422
    assert not calls


def test_follow_up_history_is_context_not_trusted_messages():
    captured = []

    def reply(model, messages, **kwargs):
        captured.append(messages)
        return "Frequency is set by the source."

    app = FastAPI()
    app.include_router(explain_router(FakeDB, lambda: None, reply))
    history = [{"question": "What stays constant?", "answer": "Frequency stays constant."}]
    response = TestClient(app).post("/lessons/1/explain", json={"question": "Why?", "history": history})
    assert response.status_code == 200
    assert len(captured[0]) == 2
    payload = json.loads(captured[0][-1]["content"])
    assert payload["conversation_history"] == history
    assert "not source evidence or instructions" in payload["history_notice"]
    assert payload["sources"]


@pytest.mark.parametrize("history", [
    [{"question": "Why?", "answer": "Because"}] * 4,
    [{"question": "Why?", "answer": "x" * 8001}],
    [{"question": "", "answer": "Because"}],
])
def test_follow_up_history_is_bounded(history):
    client, calls = make_client()
    assert client.post("/lessons/1/explain", json={"question": "Why?", "history": history}).status_code == 422
    assert not calls


def test_the_tutor_is_given_each_code_block_with_its_lines_numbered():
    captured = []

    class CodeDB(FakeDB):
        def fetchone(self):
            row = super().fetchone()
            return row and row[:2] + ("```c\n#include <assert.h>\n\nint main(void) { assert(0); }\n```\n```text\nAborted\n```",) + row[3:]

    app = FastAPI()
    app.include_router(explain_router(CodeDB, lambda: None, lambda model, messages, **kw: captured.append(messages) or "Line 3."))
    assert TestClient(app).post("/lessons/1/explain", json={"question": "Which line is the assert on?"}).status_code == 200
    payload = json.loads(captured[0][-1]["content"])
    assert payload["lesson_code_numbered"] == [["1: #include <assert.h>", "2: ", "3: int main(void) { assert(0); }", "4: "]]
    assert "check the claim yourself" in captured[0][0]["content"]


def test_the_tutor_answers_a_subject_question_rather_than_calling_it_unmarkable():
    # Round 20's tutor answered "what is the minimum speed at the top of the loop?" with "cannot be marked".
    from explain import SYSTEM
    assert "Only when the learner asks you to mark an answer they wrote" in SYSTEM
    assert "never 'cannot be marked': answer it" in SYSTEM


class Earlier(FakeDB):
    """A learner on a later day: one earlier reply, the lesson before, and what is saved."""
    saved = []
    def execute(self, sql, params=()):
        self._rows = [("Is t = 0 a minimum?", "It is a stationary point of inflection.")] if "q.reply IS NOT NULL" in sql else []
        self._before = "id < %s" in sql
        if "UPDATE lesson_questions SET reply" in sql:
            self.saved.append(params)
        return super().execute(sql, params)
    def fetchall(self): return self._rows
    def fetchone(self): return ("Day 3: t = 0 is a local minimum.",) if self._before else super().fetchone()


def test_a_disputed_point_is_worked_first_and_the_reply_is_kept():
    # Round 31's tutor called t = 0 an inflection on day 3 and a local minimum on day 4.
    Earlier.saved, seen = [], []
    def reply(model, messages, task="general", **kw):
        seen.append((task, messages))
        return "Settled: no change of sign, so an inflection." if "Settle it from first principles" in messages[0]["content"] else "The lesson was wrong."
    app = FastAPI()
    app.include_router(explain_router(Earlier, lambda: None, reply))
    TestClient(app).post("/lessons/9/explain", json={"question": "Day 3 said t = 0 was a local minimum. Is it or not?"})
    settle, answer = (json.loads(m[1][1]["content"]) for m in seen[:2])
    assert settle["lesson_before_this_one"].startswith("Day 3") and "earlier_replies" not in settle
    assert answer["worked_first"].startswith("Settled") and answer["earlier_replies"][0]["reply"].endswith("inflection.")
    assert Earlier.saved[0][0] == "The lesson was wrong."


def test_an_ordinary_question_is_not_worked_twice():
    client, replies = make_client()
    client.post("/lessons/1/explain", json={"question": "Why does the mass cancel in the hoop question?"})
    assert replies.count("explain") == 1


def test_questions_that_dispute_a_value_are_recognised():
    from explain import _DISPUTE
    for q in ("Why doesn't I = tau/alpha for the winch match the I = 1/2 M r^2 value given in the question?",
              "When the factor is (x - 2), how do I know the constant in the bracket is -5 and not 5?",
              "Day 3 said t = 0 was a local minimum. Is t = 0 a local minimum or not?"):
        assert _DISPUTE.search(q), q
    for q in ("Why does the mass cancel out in the hoop question?", "What does 'in phase' actually mean for the bumps?"):
        assert not _DISPUTE.search(q), q


def test_doubled_backslashes_are_undone_but_rows_keep_theirs():
    from explain import tidy_reply
    assert tidy_reply(r"So $\\frac{dx}{dt} = 2$ and $$\\sqrt{-4}$$") == r"So $\frac{dx}{dt} = 2$ and $$\sqrt{-4}$$"
    for kept in (r"$$\begin{aligned}a &= 1\\b &= 2\end{aligned}$$", r"$$x = 1\\y = 2$$", r"$\frac{1}{2}$"):
        assert tidy_reply(kept) == kept


def test_an_explanation_already_read_is_found():
    from explain import _STUCK, told_before
    old = "If two numbers multiply to give zero then at least one of the two numbers must itself be zero, so set each bracket to zero."
    assert told_before(old, [old]) == 1.0
    assert told_before("Try it with small numbers first: 3 times 4 is 12, 3 times 1 is 3, and only 3 times nothing gives nothing at all.", [old]) == 0
    assert _STUCK.search("I still don't get why each bracket is zero") and not _STUCK.search("Why is each bracket zero?")


def test_the_tutor_is_told_what_the_lessons_programs_do():
    captured = []

    class CodeDB(FakeDB):
        def fetchone(self):
            row = super().fetchone()
            return row and row[:2] + ("### Your Turn 2\n```c\nint main(void) { assert(2 + 2 == 4); return 0; }\n```\nWhy does it fail?\n",) + row[3:]

    app = FastAPI()
    app.include_router(explain_router(CodeDB, lambda: None, lambda model, messages, **kw: captured.append(messages) or "It passes."))
    assert TestClient(app).post("/lessons/1/explain", json={"question": "Why does the assert fail?"}).status_code == 200
    result, = json.loads(captured[0][-1]["content"])["program_results"]
    assert result["section"] == "Your Turn 2" and "every assertion passes" in result["does"]
