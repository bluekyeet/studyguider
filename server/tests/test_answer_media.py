"""Drawings in answers: stored per account, served back, and sent to the marker as an image beside the text."""
import io
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

import answer_media
from answer_media import composite, for_marker, media_router, model_mark, refs


def png(colour="white", size=(80, 50)):
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format="PNG")
    return out.getvalue()


class Result:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.row


class Images:
    """answer_images in memory, keyed by content hash as the real table is."""
    def __init__(self):
        self.rows = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, sql, params=()):
        if sql.lstrip().startswith("INSERT INTO answer_images"):
            digest, data, drawing = params
            existing = next((i for i, row in self.rows.items() if row[0] == digest), None)
            image_id = existing or len(self.rows) + 1
            self.rows[image_id] = (digest, data, json.loads(drawing))
            return Result((image_id,))
        if "SELECT image FROM answer_images" in sql:
            row = self.rows.get(params[0])
            return Result((row[1],) if row else None)
        if "SELECT drawing FROM answer_images" in sql:
            row = self.rows.get(params[0])
            return Result((row[2],) if row else None)
        if "WHERE id = ANY" in sql:
            return Result([(i, self.rows[i][1]) for i in params[0] if i in self.rows])
        if "FROM lessons l" in sql:
            return Result(("## Your Turn 1\nSketch y = x^2.", [{"page": 1, "content": "Parabolas"}], "Mathematics"))
        raise AssertionError(sql)


def client(db, model_reply=None, vision=None, solution="", second=""):
    """The marker's own solution, asked for before marking, is `solution` and the second marker's reply is `second` (none by
    default, so the first marking stands); every other call goes to model_reply."""
    own = {"lesson-answer-solve": lambda: solution, "lesson-answer-second": second if callable(second) else lambda: second}
    marker = model_reply and (lambda model, messages, task: own[task]() if task in own else model_reply(model, messages, task))
    app = FastAPI()
    app.include_router(media_router(lambda: db, lambda: None, marker, vision))
    return TestClient(app)


def test_a_drawing_is_stored_once_and_served_back_with_its_strokes():
    db = Images()
    api = client(db)
    strokes = {"kind": "drawing", "items": [{"t": "line", "p": [[1, 2], [3, 4]]}]}
    first = api.post("/answer-images", files={"image": ("d.png", png(), "image/png")}, data={"drawing": json.dumps(strokes)})
    again = api.post("/answer-images", files={"image": ("d.png", png(), "image/png")}, data={"drawing": json.dumps(strokes)})
    assert first.status_code == 201 and first.json() == again.json() == {"id": 1, "url": "/answer-images/1"}
    shown = api.get("/answer-images/1")
    assert shown.headers["content-type"] == "image/png" and shown.content == png()
    assert api.get("/answer-images/1/drawing").json() == strokes
    assert api.get("/answer-images/9").status_code == 404


def test_uploads_must_be_png_with_object_strokes():
    api = client(Images())
    jpeg = io.BytesIO(); Image.new("RGB", (10, 10)).save(jpeg, format="JPEG")
    assert api.post("/answer-images", files={"image": ("d.jpg", jpeg.getvalue(), "image/jpeg")}).status_code == 422
    assert api.post("/answer-images", files={"image": ("d.png", png(), "image/png")}, data={"drawing": "[1]"}).status_code == 422
    assert api.post("/answer-images", files={"image": ("d.png", b"x" * (answer_media.MAX_IMAGE_BYTES + 1), "image/png")}).status_code == 413


def test_the_marker_reads_panels_in_place_of_image_links():
    answer = '| a | b |\n| --- | --- |\n| 1 | 2 |\n\n![Drawing 1](/answer-images/4)\n\n![Graph 2](/answer-images/7)\nGraph 2: x-axis "t"'
    assert refs(answer) == [("Drawing 1", 4), ("Graph 2", 7)]
    marked = for_marker(answer)
    assert "[Drawing 1: see image panel 1]" in marked and "[Graph 2: see image panel 2]" in marked
    assert "| 1 | 2 |" in marked and "/answer-images/" not in marked
    # Only this app's own image links count; an outside picture stays text.
    assert refs("![x](https://example.com/a.png)") == []


def test_drawings_are_stacked_into_one_captioned_image():
    sheet = Image.open(io.BytesIO(composite([("Drawing 1", png("red")), ("Graph 2", png("blue", (300, 200)))])))
    assert sheet.format == "PNG" and sheet.height > 50 + 200
    assert composite([]) is None and composite([("Drawing 1", b"not an image")]) is None


def test_an_answer_with_a_drawing_goes_to_the_vision_model_and_one_without_does_not():
    calls = []
    reply = lambda model, messages, task: calls.append(("text", task)) or "text reply"
    vision = lambda model, prompt, image, task: calls.append(("vision", task, prompt, image)) or "vision reply"
    messages = [{"role": "system", "content": "Mark it."}, {"role": "user", "content": '{"answer": "x"}'}]
    assert model_mark(reply, vision, "education", messages, "review-mark", None) == "text reply"
    assert model_mark(reply, vision, "education", messages, "review-mark", b"png") == "vision reply"
    assert calls[1][2] == 'Mark it.\n\n{"answer": "x"}' and calls[1][3] == b"png"


def test_a_lesson_answer_with_a_graph_is_checked_with_its_image():
    db = Images()
    db.rows[3] = ("h", png(), {})
    seen = {}

    def vision(model, prompt, image, task):
        if task == "lesson-answer-second":      # the second marker sees the drawing too
            seen.update(second=(model, image))
            return ""
        seen.update(prompt=prompt, image=image, task=task)
        return "Partly correct: the intercepts are right."
    api = client(db, model_reply=lambda *a, **k: "no image", vision=vision)
    result = api.post("/lessons/1/check", json={"question": "Sketch y = x^2.", "answer": "![Graph 1](/answer-images/3)\nGraph 1: x-axis"}).json()
    assert result["feedback"] == "Partly correct: the intercepts are right."
    assert seen["task"] == "lesson-answer-check" and "[Graph 1: see image panel 1]" in seen["prompt"]
    assert answer_media.GUIDANCE[:40] in seen["prompt"]
    # A doubt the learner writes in their answer is answered, not passed over as a complete answer.
    assert "answer that doubt directly" in seen["prompt"]
    # Round 20's mechanics marker gave "F_R = F_c - F_g (or F_g - F_c depending on direction)" for the top of a loop.
    assert "never 'or the other, depending on direction'" in seen["prompt"]
    assert Image.open(io.BytesIO(seen["image"])).format == "PNG" and seen["second"] == ("education-reviewer", seen["image"])


def test_a_lesson_answer_with_a_wrong_derivative_reaches_the_marker_with_the_error():
    seen = {}
    api = client(Images(), model_reply=lambda model, messages, task: seen.update(prompt=messages[1]["content"]) or "Incorrect.")
    api.post("/lessons/1/check", json={"question": "Differentiate $f(x) = x^4 - 8x^2 + 5$.", "answer": "f'(x) = 4x^3 - 8x"})
    assert "4x^3 - 8x, but that is not the derivative" in json.loads(seen["prompt"])["errors_found_by_code"][0]
    api.post("/lessons/1/check", json={"question": "Differentiate $f(x) = x^4 - 8x^2 + 5$.", "answer": "f'(x) = 4x^3 - 16x"})
    assert "errors_found_by_code" not in json.loads(seen["prompt"])
    # A marker that calls it correct anyway is asked again, and one that still does is overruled.
    asks = []
    stubborn = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or "**Correct.** Well done.")
    feedback = stubborn.post("/lessons/1/check", json={"question": "Differentiate $f(x) = x^4 - 8x^2 + 5$.",
                                                       "answer": "f'(x) = 4x^3 - 8x"}).json()["feedback"]
    assert len(asks) == 2 and "not the derivative" in asks[1][-1]["content"]
    assert feedback.startswith("**Partly correct.**") and "4x^3 - 8x" in feedback
    fixed = client(Images(), model_reply=lambda model, messages, task: "Incorrect: 8x should be 16x." if len(messages) > 2 else "Correct.")
    assert fixed.post("/lessons/1/check", json={"question": "Differentiate $f(x) = x^4 - 8x^2 + 5$.",
                                                "answer": "f'(x) = 4x^3 - 8x"}).json()["feedback"] == "Incorrect: 8x should be 16x."


def test_answer_forms_for_lesson_wording():
    forms = client(Images()).post("/answer-forms", json={"question": "Sketch the graph of y = x^2 on the axes."}).json()["answer_forms"]
    assert [f["kind"] for f in forms] == ["graph", "text"]


def test_drawing_references_are_found_when_a_json_writer_escapes_the_slashes():
    escaped = '{"parts":{"(a)":"![Drawing 1](\/answer-images\/42)","(b)":"![Graph 1](\/answer-images\/43)"}}'
    assert answer_media.refs(escaped) == [("Drawing 1", 42), ("Graph 1", 43)]
    assert "answer-images" not in answer_media.for_marker(escaped)


def test_a_your_turn_that_builds_on_another_is_marked_with_the_learners_earlier_answer():
    lesson = ("### Worked Example 4: Equal and opposite roots\n$(k+2)x^2 - (6k+4)x + (3k-6) = 0$\n\n"
              "### Your Turn 2\nSolve $\frac{x^2 - 3x}{3x - 2} = \frac{k - 1}{k + 1}$ as a quadratic.\n\n"
              "### Your Turn 3\nBuilding on Your Turn 2, if the roots are equal and opposite, find $k$.\n")

    class Chained(Images):
        def execute(self, sql, params=()):
            if "FROM lessons l" in sql:
                return Result((lesson, [], "Mathematics"))
            if "FROM lesson_answers" in sql:
                assert params == (7,)
                return Result([("Solve $\frac{x^2 - 3x}{3x - 2} = \frac{k - 1}{k + 1}$ as a quadratic.",
                                "$(k+1)x^2 - 6kx + (2k-2) = 0$", "Correct.")])
            return super().execute(sql, params)

    seen = {}
    api = client(Chained(), model_reply=lambda model, messages, task: seen.update(messages=messages) or "Correct.")
    api.post("/lessons/7/check", json={"question": "Building on Your Turn 2, if the roots are equal and opposite, find $k$.",
                                       "answer": "$-6k = 0$ so $k = 0$"})
    payload = json.loads(seen["messages"][1]["content"])
    assert payload["builds_on"] == [{"your_turn": 2, "question": "Solve $\frac{x^2 - 3x}{3x - 2} = \frac{k - 1}{k + 1}$ as a quadratic.",
                                     "learner_answer": "$(k+1)x^2 - 6kx + (2k-2) = 0$", "feedback_given": "Correct."}]
    assert "never a worked example's numbers" in seen["messages"][0]["content"]
    # A question that names no earlier Your Turn does not look up the saved answers.
    api.post("/lessons/7/check", json={"question": "Solve $x^2 = 4$.", "answer": "x = 2 or -2"})
    assert "builds_on" not in json.loads(seen["messages"][1]["content"])


def test_a_correct_verdict_over_a_named_error_is_asked_again():
    # Round 20's marker began "Correct" and then said the learner's -1/(6t^2) should be -1/(6t^4).
    from answer_media import named_fault
    first = ("**Correct**.\n\n**What is right:**\n- Step 1 is right.\n\n**What is missing or wrong:**\n- In Step 4, $t^2 \times t^2 = "
             "t^4$, so it should be $-\frac{1}{6t^4}$.\n\n**Next step:**\nProceed to Your Turn 2.")
    assert "should be" in named_fault(first) and "Proceed" not in named_fault(first)
    assert named_fault("Correct.\n\nWhat is right:\nAll.\n\nWhat is missing or wrong:\nNothing is missing or wrong.\n\nNext step:\nGo on.") == ""
    assert named_fault("Correct. Well done.") == ""
    asks = []
    replies = iter([first, "**Partly correct.** Step 4 should give $-\frac{1}{6t^4}$.", "**Partly correct.** Step 4 gives $t^4$."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies))
    feedback = api.post("/lessons/1/check", json={"question": "Find $\frac{d^2y}{dx^2}$ for $x = 2t^3$, $y = 3t^2$.",
                                                  "answer": "It is 1/t."}).json()["feedback"]
    assert len(asks) == 3 and "begins Correct" in asks[1][-1]["content"] and feedback.startswith("**Partly correct.**")
    # Feedback that says nothing is wrong is not asked again.
    asks.clear()
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or "Correct.\n\nWhat is missing or wrong:\nNothing.")
    api.post("/lessons/1/check", json={"question": "Find $\frac{d^2y}{dx^2}$.", "answer": "It is 1/t."})
    assert len(asks) == 1


def test_feedback_that_reworks_its_verdict_or_faults_an_answer_unchecked_is_asked_again():
    # Round 21's marker called a correct 20.8 m Incorrect and then wrote "Wait, let's re-evaluate ... this answer is Correct".
    from answer_media import draft_feedback, verdict
    assert verdict("**Incorrect**\n\nThe height is wrong.") == "incorrect"
    assert verdict("Partially correct. Most steps are right.") == "partly correct"
    assert verdict("Well done.") == ""
    assert "re-evaluate" in draft_feedback("**Incorrect.** 24 sin 60 is 20.8. Wait, let's re-evaluate the height.")
    assert draft_feedback("**Incorrect.** The working is right, so this answer is **Correct**.") == "this answer is **Correct"
    assert draft_feedback("**Correct.** Every step is right. Nothing is missing or wrong.") == ""
    assert draft_feedback("**Incorrect.** The answer is incorrect because 6r^2/5 should be 3r^2/5.") == ""
    # Round 24's rewrite told the learner about the marker's own earlier pass.
    assert "previous review" in draft_feedback("**Correct.** Nothing is missing or wrong. The previous review miscalculated it.")
    assert draft_feedback("**Correct.** You used the previous Your Turn's result well.") == ""
    asks = []
    replies = iter(["**Incorrect.** Wait, let's re-evaluate: 20.8 m is right.", "**Correct.** 20.8 m is right."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies))
    feedback = api.post("/lessons/1/check", json={"question": "Find the height.", "answer": "20.8 m"}).json()["feedback"]
    assert feedback == "**Correct.** 20.8 m is right." and len(asks) == 2
    assert "re-evaluate" in asks[1][-1]["content"] and "quote the learner's own words" in asks[1][-1]["content"]
    # An unchecked Incorrect is asked again once; a Correct is not.
    asks.clear()
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or "**Incorrect.** You used L = 2W.")
    api.post("/lessons/1/check", json={"question": "Find the area.", "answer": "$A = 6r^2/5$"})
    assert len(asks) == 2 and "Your feedback works" not in asks[1][-1]["content"]
    asks.clear()
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or "**Correct.** Well done.")
    api.post("/lessons/1/check", json={"question": "Find the area.", "answer": "$A = 6r^2/5$"})
    assert len(asks) == 1
    assert "correct ideas from earlier lessons in it are not an error" in asks[0][0]["content"]
    # A re-ask cannot turn an error code found into a Correct.
    replies = iter(["**Partly correct.** Wait, let's re-evaluate.", "**Correct.** Well done."])
    api = client(Images(), model_reply=lambda model, messages, task: next(replies))
    feedback = api.post("/lessons/1/check", json={"question": "Differentiate $f(x) = x^4 - 8x^2 + 5$.",
                                                  "answer": "f'(x) = 4x^3 - 8x"}).json()["feedback"]
    assert feedback.startswith("**Partly correct.** Checking your working found an error")


def test_correct_feedback_with_false_arithmetic_of_its_own_is_asked_again():
    # Round 22's marker called "196 - 4(3)(5) = 136" for c = -5 correct, writing "196 + 60 = 136" in its own feedback.
    asks = []
    replies = iter(["**Correct.** The discriminant is $196 + 60 = 136$.", "**Partly correct.** With $c = -5$ it is $196 + 60 = 256$.",
                    "**Partly correct.** With $c = -5$, $-4ac = +60$, so it is $256$."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies))
    feedback = api.post("/lessons/1/check", json={"question": "Find the discriminant of $3x^2 - 14x - 5 = 0$.",
                                                  "answer": "196 - 4(3)(5) = 196 - 60 = 136"}).json()["feedback"]
    assert len(asks) == 3 and "136 is false: it comes to 256" in asks[1][-1]["content"]
    assert feedback.startswith("**Partly correct.**")
    # Round 25: an algebra slip has a message and no computed value, and formatting it failed with a 500.
    asks = []
    replies = iter(["**Correct.** Expanding gives $2(x+3) = 2x + 3$."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies, "**Partly correct.** Redo it."))
    response = api.post("/lessons/1/check", json={"question": "Expand $2(x+3)$.", "answer": "2x + 6"})
    assert response.status_code == 200 and any("they are not equal" in ask[-1]["content"] for ask in asks)


def test_a_draft_left_in_is_asked_again_and_a_correct_over_a_named_fault_is_not_kept():
    # Round 23's marker began Correct over "What is wrong:" with "Wait, let us recompute strictly" in it, and another wrote
    # "Wait—let us recompute Step 4".
    from answer_media import draft_feedback, named_fault
    assert "recompute" in draft_feedback("**Correct.** Wait—let us recompute Step 4: $-3 = 5x$ gives $x = -3/5$.")
    assert "recompute" in draft_feedback("**Correct.** Wait, let us recompute strictly.")
    assert "(4W)^2" in named_fault("**Correct.**\n\n**What is wrong:**\n- $(4W)^2$ is $16W^2$, not $4W^2$.\n\n**Next step:** Go on.")
    assert named_fault("Correct.\n\nWhat is missing:\nThere is nothing missing.") == ""
    asks = []
    replies = iter(["**Incorrect.** Wait, let us recompute strictly.", "**Correct.** Wait, let us recompute strictly. It holds.",
                    "**Correct.**\n\nWhat is wrong:\nStep 2 gives $4W^2$ for $(4W)^2$.\n\nNext step:\nRedo it."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies))
    feedback = api.post("/lessons/1/check", json={"question": "Find the area.", "answer": "Area = 16r^2/17"}).json()["feedback"]
    assert len(asks) == 3 and "still works the marking out again" in asks[2][-1]["content"]
    assert feedback.startswith("**Partly correct.** What is wrong:")


def test_final_values_are_read_from_the_end_of_a_solution():
    from answer_media import final_values, same_values
    assert final_values("3x - 2 = 4\n3x = 6\nFinal answer: $x = 2$") == {"x": [2]}
    assert final_values("Step 1\n$3x = 2$\nso $x = \\frac{2}{3}$") == {"x": [2 / 3]}
    assert final_values("x^2 = 4\nx = 2 or x = -2") == {"x": [2, -2]}
    assert final_values("So x = 2 and y = 3.") == {"x": [2], "y": [3]}
    assert final_values("v = 12 m/s") == {"v": [12]}
    assert final_values("y = 2x + 1") == {} and final_values("Final answer: cannot be answered as set") == {}
    assert same_values({"x": [2]}, {"x": [0.667]}) == {"x": False}
    assert same_values({"x": [2 / 3]}, {"x": [0.667]}) == {"x": True}
    assert same_values({"x": [2, -2]}, {"x": [2]}) == {"x": False} and same_values({"x": [2]}, {"y": [2]}) == {}


def test_the_marker_solves_the_question_first_and_a_correct_over_a_different_answer_is_asked_again():
    # Round 24's graphs Your Turn 1, "3x - 2 = 4 -> 3x = 2 -> x = 2/3", was called Correct.
    asks, solves = [], []

    def reply(model, messages, task):
        if task == "lesson-answer-solve":
            solves.append(messages)
            return "$3x = 6$\nFinal answer: $x = 2$"
        if task == "lesson-answer-second":
            return ""
        asks.append(messages)
        return "**Correct.** Every step is right." if len(asks) == 1 else "**Partly correct.** $3x - 2 = 4$ gives $3x = 6$."
    app = FastAPI()
    app.include_router(media_router(Images, lambda: None, reply))
    feedback = TestClient(app).post("/lessons/1/check", json={"question": "Solve $3x - 2 = 4$.", "answer": "3x = 2\nx = 2/3"}).json()["feedback"]
    assert len(solves) == 1 and "answer" not in json.loads(solves[0][1]["content"])
    assert json.loads(asks[0][1]["content"])["marker_solution"].endswith("$x = 2$")
    assert "worked before you saw the answer" in asks[0][0]["content"]
    assert len(asks) == 2 and "$x = 2$" in asks[1][-1]["content"] and "$x = 0.666667$" in asks[1][-1]["content"]
    assert feedback.startswith("**Partly correct.**")
    # An answer that agrees with the marker's own solution is not asked again for being called Correct, and an Incorrect over
    # it is asked again with the agreement.
    asks.clear()
    client(Images(), model_reply=lambda m, messages, t: asks.append(messages) or "**Correct.** Well done.", solution="Final answer: x = 2"
           ).post("/lessons/1/check", json={"question": "Solve $3x - 2 = 4$.", "answer": "3x = 6\nx = 2"})
    assert len(asks) == 1
    client(Images(), model_reply=lambda m, messages, t: asks.append(messages) or "**Incorrect.** Step 1 is wrong.", solution="Final answer: x = 2"
           ).post("/lessons/1/check", json={"question": "Solve $3x - 2 = 4$.", "answer": "3x = 6\nx = 2"})
    assert len(asks) == 3 and "same result as the learner ($x = 2$)" in asks[2][-1]["content"]
    # A question the marker cannot answer as set is not compared, and a failed solve still marks.
    asks.clear()
    client(Images(), model_reply=lambda m, messages, t: asks.append(messages) or "**Correct.**",
           solution="x = 3\nFinal answer: cannot be answered as set, because nothing cancels").post(
        "/lessons/1/check", json={"question": "Simplify it.", "answer": "x = 1"})
    assert len(asks) == 1

    def failing(model, messages, task):
        if task == "lesson-answer-solve":
            raise RuntimeError("gateway")
        return "**Correct.**"
    app = FastAPI()
    app.include_router(media_router(Images, lambda: None, failing))
    assert TestClient(app).post("/lessons/1/check", json={"question": "Solve it.", "answer": "x = 1"}).json()["feedback"] == "**Correct.**"


def test_the_marker_is_told_a_slip_carried_on_is_still_an_error():
    # Round 23's learner wrote "I worked (-2)^2 as -4 here", carried the -4 to a = -4, and was praised for correcting it.
    seen = {}
    api = client(Images(), model_reply=lambda model, messages, task: seen.update(messages=messages) or "**Partly correct.** $(-2)^2 = 4$.")
    api.post("/lessons/1/check", json={"question": "Find a and b.", "answer": "I worked (-2)^2 as -4 here, so 11 = -4 - 2a + b."})
    payload = json.loads(seen["messages"][1]["content"])
    assert "a slip the learner points out is still an error" in seen["messages"][0]["content"].lower()
    assert any("(-2)^2 = -4" in error for error in payload["errors_found_by_code"])


def test_round_25_marking_slips_are_asked_again_or_regraded():
    from answer_media import draft_feedback
    # Graphs day 3: Partly correct over "There is no error in the learner's answer", and a "marker solution" typo told to the learner.
    assert "no error" in draft_feedback("**Partly correct.**\n\nWhat is missing or wrong: There is no error in the learner's answer.")
    assert "marker solution" in draft_feedback("**Correct.** The marker solution text has a typo, but your answer is right.")
    assert draft_feedback("**Correct.** There is no error in your working.") == ""
    # L2algebra day 1: the marker said the learner's right -4kx - 3kx = -7kx should be -6kx.
    asks = []
    replies = iter(["**Incorrect.**\n\nWhat is wrong: you combined $-4kx$ and $-3kx$ as $-7kx$ instead of $-6kx$, so $k = 1/2$.",
                    "**Correct.** $-7kx$ is right, so $k = 3/7$."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies, "**Correct.** Fine."))
    feedback = api.post("/lessons/1/check", json={"question": "Find k.", "answer": "b = -7k + 3 = 0, so k = 3/7"}).json()["feedback"]
    assert any("combine to $-7kx$, not $-6kx$" in ask[-1]["content"] for ask in asks) and feedback.startswith("**Correct.**")
    # Mechanics day 2: final answers that agree with the marker's own, called Incorrect for rounding on the way, are not Incorrect.
    asks.clear()
    feedback = client(Images(), model_reply=lambda m, messages, t: asks.append(messages) or "**Incorrect.** 3.964 should be 3.96324.",
                      solution="Final answer: r = 1823").post(
        "/lessons/1/check", json={"question": "Find r.", "answer": "r = 7225 / 3.964 = 1822.9\nr = 1823"}).json()["feedback"]
    assert "rounding on the way is not one" in asks[-1][-1]["content"] and feedback.startswith("**Partly correct.** 3.964")
    assert "never incorrect" in asks[0][0]["content"] and "direction of every stated dependence" in asks[0][0]["content"]


def found(learner="", correct="", solution=""):
    """A second marker's reply: one statement found false, or none."""
    statement = {"learner": learner, "test": "worked out", "true": False, "correct": correct} if learner else {"learner": "a", "true": True}
    return json.dumps({"solution": solution, "statements": [statement], "missing": []})


def test_a_recall_answer_called_correct_is_checked_against_the_lesson_and_leaked_notes_are_drafts():
    # Round 26's marker passed "Assertions are on by default in Java", and another ended on "internal marker notes".
    from answer_media import draft_feedback
    assert "internal marker notes" in draft_feedback("**Correct.** (Note: The value in internal marker notes was for x.)")
    asks, false = [], found("Assertions are on by default", "They need -ea.")
    replies = iter(["**Correct.** Nothing is missing or wrong.",
                    "**Partly correct.** You wrote \"Assertions are on by default\", but they need `-ea`."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies, "**Partly correct.** They need `-ea`."),
                 second=false)
    feedback = api.post("/lessons/1/check", json={"question": "Without looking back, write the key ideas of this lesson.",
                                                  "answer": "TDD is red, green, refactor. Assertions are on by default."}).json()["feedback"]
    assert len(asks) == 2 and "Assertions are on by default" in asks[1][-1]["content"]
    assert feedback.startswith("**Partly correct.** You wrote")
    # A right recall answer stays Correct with no more asked.
    asks = []
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or "**Correct.** Nothing is missing or wrong.",
                 second=found())
    feedback = api.post("/lessons/1/check", json={"question": "Without looking back, write the key ideas of this lesson.",
                                                  "answer": "TDD is red, green, refactor."}).json()["feedback"]
    assert len(asks) == 1 and feedback.startswith("**Correct.**")


def test_feedback_with_its_own_slip_is_asked_again_whatever_its_verdict():
    # Round 26's graphs feedback was rightly Incorrect but said "$-5 - 1$ evaluates to $-4$".
    asks = []
    replies = iter(["**Incorrect.** Here $-5 - 1$ evaluates to $-4$, so $c = -4$.", "**Incorrect.** Here $-5 + 1 = -4$, so $c = -4$."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies, "**Incorrect.** Here $-5 + 1 = -4$, so $c = -4$."))
    feedback = api.post("/lessons/1/check", json={"question": "Find c.", "answer": "c = -6"}).json()["feedback"]
    assert "-5 - 1 = -4 is false" in asks[1][-1]["content"] and "$-5 + 1 = -4$" in feedback


def test_an_explanation_called_correct_is_checked_and_feedback_about_the_learner_is_asked_again():
    # Round 27's graphs passed "Below 5 GB Company B is cheaper" for C = 5g + 10 against C = 2g + 25.
    from answer_media import draft_feedback
    asks, false = [], found("Below 5 GB Company B is cheaper", "Company A is: 5(1) + 10 < 2(1) + 25.")
    question = {"question": "Solve, then explain what the intersection point represents.",
                "answer": "g = 5. Below 5 GB Company B is cheaper."}
    replies = iter(["**Correct.** Nothing is missing or wrong.", "**Partly correct.** Company A is cheaper below 5 GB."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append((model, messages)) or next(replies), second=false)
    feedback = api.post("/lessons/1/check", json=question).json()["feedback"]
    assert asks[1][0] == "education-reviewer" and "Below 5 GB Company B is cheaper" in asks[1][1][-1]["content"]
    assert feedback == "**Partly correct.** Company A is cheaper below 5 GB."
    # A marker that keeps Correct over a statement found false twice is overruled, in the learner's own words.
    api = client(Images(), model_reply=lambda model, messages, task: "**Correct.** Every step is right.", second=false)
    feedback = api.post("/lessons/1/check", json=question).json()["feedback"]
    assert feedback.startswith("**Partly correct.**") and 'you wrote "Below 5 GB Company B is cheaper"' in feedback and "Company A is" in feedback
    # Words the learner never wrote are not held against them, and an unreadable second marking changes nothing.
    for second in (found("Company B is always cheaper", "It is not."), "not JSON", json.dumps({"statements": []})):
        api = client(Images(), model_reply=lambda model, messages, task: "**Correct.** Every step is right.", second=second)
        assert api.post("/lessons/1/check", json=question).json()["feedback"] == "**Correct.** Every step is right."
    # Round 27's mechanics feedback was the marker's check of itself.
    assert "Your feedback notes" in draft_feedback("**Correct.** Your feedback notes that the learner's steps match.")
    assert "in the prompt" in draft_feedback("**Correct.** The reference to -210.25 in the prompt is the term.")
    assert draft_feedback("**Correct.** Your steps match, and your direction is right.") == ""


def test_a_second_marker_raises_a_mark_only_when_the_final_values_match():
    def mark(question, answer, second, solution, settled="**Correct.** Every step is right."):
        asks = []

        def reply(model, messages, task):
            asks.append(messages)
            return settled if "second marker" in messages[-1]["content"] else "**Partly correct.** Something is wrong."
        api = client(Images(), model_reply=reply, second=second, solution=solution)
        return api.post("/lessons/1/check", json={"question": question, "answer": answer}).json()["feedback"], asks
    # Round 27's marker called the right roots partly correct because the question's hint was wrong.
    question = ("Find all roots by fully factorising $4x^3 - 12x^2 - 40x = 0$ given that one factorisation starts with "
                "$(2x + 1)(x^2 - 3x - 10) = 0$.")
    answer = "Fully factorised: $4x(x - 5)(x + 2) = 0$\nFinal answer: $x = 0, 5, -2$"
    feedback, asks = mark(question, answer, found(solution="Final answer: x = 0, 5, -2"), "Final answer: $x = 0, 5, -2$")
    payload = json.loads(asks[0][1]["content"])
    assert feedback.startswith("**Correct.**") and "errors_found_by_code" not in payload
    assert "(2x + 1)(x^2 - 3x - 10) = 0" in payload["question_errors"][0]
    # While being built, the second marker passed "3x - 4 = 0 so 3x = -4" and a wrong root was raised to Correct.
    feedback, _ = mark("Solve $3x^2 - 10x + 8 = 0$.", "x = 2 or x = -4/3", found(solution="Final answer: x = 2 or x = 4/3"),
                       "Final answer: x = 2 or x = 4/3")
    assert feedback.startswith("**Partly correct.**")
    # A recall answer has no final values; another Your Turn's gap was held against one.
    feedback, _ = mark("Without looking back, write down the key ideas.", "Subtract the indices.", found(), "")
    assert feedback.startswith("**Correct.**")
    # A right final value does not clear a slip on the way.
    feedback, _ = mark("Find the minimum.", "f(2) = 8/6\nx = 2", found(solution="Final answer: x = 2"), "Final answer: x = 2")
    assert feedback.startswith("**Partly correct.**")


def test_each_sentence_of_an_answer_is_given_to_the_second_marker():
    from answer_media import statements
    assert statements("TDD: Red, Green. Assertions are on by default in Java, so they run.\n\nx = 1.5 m. It is right.") == [
        "TDD: Red, Green.", "Assertions are on by default in Java, so they run.", "x = 1.5 m.", "It is right."]


def test_a_sentence_ending_in_a_number_is_a_statement_of_its_own():
    # Round 29's "a is the starting value when t = 0. Differences and ratios: ..." was tested as one, and passed.
    from answer_media import statements
    assert statements("In it a is the starting value when t = 0. Differences come next. It is 24. Then stop.") == [
        "In it a is the starting value when t = 0.", "Differences come next.", "It is 24.", "Then stop."]
    assert statements("1. Divide by 2\n2. Add 3") == ["1. Divide by 2", "2. Add 3"]


def test_one_slip_the_code_found_in_a_right_method_is_partly_correct_and_escapes_are_undone():
    # Round 31's algebra Your Turn 4, and the "$5x^{\\\\frac{1}{3}}$" in its differentiation feedback.
    said = ("Incorrect.\n\n**What is right:** Multiplying the powers gives $x^{\\\\cdot 12}$, as it should.\n\n**What is missing or wrong:** "
            "$3^3 = 27$, not 9.\n\n**Next step:** Work $3^3$ again.")
    ask = lambda reply, answer: client(Images(), model_reply=lambda *a, **k: reply).post(
        "/lessons/1/check", json={"question": "Simplify $(3x^4)^3$.", "answer": answer}).json()["feedback"]
    got = ask(said, "x^(4 x 3) = x^12.\n3^3 = 3 x 3 = 9.\nSo 9x^12.")
    assert got.startswith("**Partly correct.**") and "$x^{\\cdot 12}$" in got
    nothing = said.replace("Multiplying the powers gives $x^{\\\\cdot 12}$, as it should.", "Nothing in the method is right here.")
    assert ask(nothing, "3^3 = 3 x 3 = 9.").startswith("Incorrect")


def test_a_learner_who_says_the_numbers_clash_is_answered():
    seen = []
    def reply(model, messages, task):
        seen.append(messages[1]["content"])
        return "Correct. Well done."
    api = client(Images(), model_reply=reply)
    api.post("/lessons/1/check", json={"question": "Find I.", "answer": "I = 0.00668, but I could not make the two numbers agree."})
    api.post("/lessons/1/check", json={"question": "Find I.", "answer": "I = 0.00242, which agrees with the formula."})
    assert "learner_doubt" in seen[0] and "learner_doubt" not in seen[-1]


def test_the_learner_never_reads_about_the_apps_own_checks():
    from answer_media import draft_feedback, without_leaks
    note = "(The automated note about $36.0 + 1.50$ was a false alarm caused by missing $v_B$.)"
    assert draft_feedback("**Correct.** Nothing is wrong. " + note)
    assert without_leaks("**Correct.** Nothing is wrong. " + note + "\nNote: the automated code check flagged 3(-2)^2 as 12.") == "**Correct.** Nothing is wrong."
    kept = "**Correct.** Check your code before you run it. Your check of $x = 2$ (a good habit) works."
    assert without_leaks(kept) == kept and not draft_feedback(kept)


def test_a_correct_over_a_part_left_out_is_looked_at_again():
    # Round 32's programming answer never mentioned debugging under a time limit, and the feedback praised it for that.
    second = json.dumps({"solution": "", "statements": [{"learner": "Trace it", "true": True}], "missing": ["how to debug under a time limit"]})
    asks, replies = [], iter(["**Correct.** You covered it all.", "**Partly correct.** You do not say what to do when time is short."])
    api = client(Images(), model_reply=lambda model, messages, task: asks.append(messages) or next(replies), second=second)
    question = {"question": "Explain how to debug under a time limit.", "answer": "Trace it with a debugger."}
    assert api.post("/lessons/1/check", json=question).json()["feedback"].startswith("**Partly correct.** You do not say")
    assert "how to debug under a time limit" in asks[1][-1]["content"]
    # The marker may find the part in other words, and Correct stands unless the second marker misses it twice.
    seconds = iter([second, found()])
    correct = lambda model, messages, task: "**Correct.** You covered it all."
    api = client(Images(), model_reply=correct, second=lambda: next(seconds))
    assert api.post("/lessons/1/check", json=question).json()["feedback"].startswith("**Correct.**")
    api = client(Images(), model_reply=correct, second=second)
    assert "does not say it: how to debug under a time limit" in api.post("/lessons/1/check", json=question).json()["feedback"]
    # A part no words are quoted for is missing; the app's own recall question names no parts.
    quoted = json.dumps({"statements": [{"learner": "Trace it", "true": True}], "asked": [{"part": "a time limit", "answered_by": ""}]})
    api = client(Images(), model_reply=correct, second=quoted)
    assert "a time limit" in api.post("/lessons/1/check", json=question).json()["feedback"]
    recall = {**question, "question": "Write each rule or method you met, when to use it, and one mistake."}
    assert api.post("/lessons/1/check", json=recall).json()["feedback"].startswith("**Correct.**")


def test_a_slip_put_right_in_the_working_does_not_lower_the_mark():
    asks = []

    def reply(model, messages, task):
        asks.append(messages[-1]["content"])
        return "**Correct.** You put the sign right." if "a slip put right" in asks[-1].lower() else "**Partly correct.** Your first line was wrong."
    api = client(Images(), model_reply=reply, solution="Final answer: x = 13", second=found("121 - 48 = 73", "169", "Final answer: x = 13"))
    answer = "11^2 - 4(4)(-3) = 121 - 48 = 73\nHmm, the sign is wrong. Rechecking: 121 + 48 = 169\nFinal answer: x = 13"
    assert api.post("/lessons/1/check", json={"question": "Find x.", "answer": answer}).json()["feedback"].startswith("**Correct.**")


def test_a_correction_that_repeats_the_learner_is_no_fault():
    answer = ("In a vertical circle the tension is greatest at the bottom, because weight adds to the centripetal force at the top "
              "and opposes it at the bottom. L = I w stays constant.")
    feedback = ('**Partly correct**\n\nYou wrote that "...weight adds to the centripetal force at the top and opposes it at the bottom." '
                "This is the wrong way round.\n\n**Next step:** Correct your explanation so that weight adds to the centripetal force at the "
                "top and opposes it at the bottom.")
    assert answer_media.empty_correction(feedback, answer)
    other = feedback.replace("so that weight adds to the centripetal force at the top and opposes it at the bottom",
                             "so that weight opposes the centripetal force at the top and adds to it at the bottom")
    assert answer_media.empty_correction(other, answer) == ""
    assert not answer_media.same_statement("increasing the spring constant makes the period longer", "increasing the spring constant makes the period shorter")


def test_an_overruled_correct_shows_one_verdict():
    text = answer_media.overruled(["2 + 2 = 5 is false: it comes to 4."], "**Correct.** \n\nEverything in your method is right.")
    assert text.startswith("**Partly correct.**") and "**Correct" not in text and "Everything in your method" in text


def test_a_right_step_done_another_way_is_no_fault():
    asks = []

    def reply(model, messages, task):
        asks.append(messages[-1]["content"])
        return "**Correct.** Well done." if "another way than the lesson" in asks[-1] else (
            "**Partly correct**\n\nWhile this numerically evaluates to 6r^2/5, rationalising introduced an unnecessary step.")
    api = client(Images(), model_reply=reply)
    question = {"question": "Find the area in terms of r.", "answer": "Area = 30r^2/25 = 6r^2/5"}
    assert api.post("/lessons/1/check", json=question).json()["feedback"].startswith("**Correct.**")


def test_one_slip_in_a_right_method_is_partly_correct():
    text = ("**Incorrect**\n\n**What is right:**\nYour index rewrite and your differentiation using the power rule ($15x^2 - x^{-3/2}$) are both "
            "completely correct.\n\n**What is wrong:**\nYour evaluation of $4^{3/2}$ is incorrect: it is 8, not 6.\n\n**Next step:** Redo it.")
    assert answer_media.one_slip(text).startswith("**Partly correct**")
    two = text.replace("Your evaluation of", "- The rule is misquoted.\n- Your evaluation of")
    assert answer_media.one_slip(two) == two
    other = text.replace("Your evaluation of", "You used the wrong method. Your evaluation of")
    assert answer_media.one_slip(other) == other


def test_symbols_the_question_defines_are_not_missing():
    question = "Rearrange $v^2 = u^2 + 2as$ for $a$. Define symbols and SI units where needed: $v$ = final velocity ($\\text{m s}^{-1}$)."
    assert answer_media.given_already(question, ["Defining symbols and SI units", "The final formula for a"]) == ["The final formula for a"]
    assert answer_media.given_already("Rearrange the formula and define each symbol.", ["Defining each symbol"]) == ["Defining each symbol"]


def test_a_faulted_line_is_not_praised_too():
    text = ('Partly correct.\n\nWhat is right: Your expansion of $(2x)^2$ as $4x^2$, your movement of the $-3$ ("Move the -3 across: $4x^2 - 3 = 7y$"), '
            'and your division by $7$.\n\nWhat is wrong: In your line "Move the -3 across: $4x^2 - 3 = 7y$", the sign should change.\n\nNext step: Redo it.')
    out = answer_media.without_faulted_praise(text)
    assert out.count("Move the -3 across") == 1 and "as $4x^2$, and your division by $7$." in out and "What is wrong: In your line" in out
    assert answer_media.without_faulted_praise(text.replace("What is wrong: In your line \"Move the -3 across", "What is wrong: In your line \"Then the rest")) != out


def test_a_wrong_question_is_not_the_learners_fault():
    asks = []

    def reply(model, messages, task):
        asks.append(messages[-1]["content"])
        return "**Correct.** The question has a mistake: its assertion passes." if "the question itself is wrong" in asks[-1] else (
            "**Partly correct**\n\n**What is right:** your trace.\n\n**What is missing or wrong:** The question's premise that the assertion fails is incorrect.")
    api = client(Images(), model_reply=reply)
    question = {"question": "Explain why the assertion fails.", "answer": "My trace gives 14, so it passes and I found no bug."}
    assert api.post("/lessons/1/check", json=question).json()["feedback"].startswith("**Correct.**")
    assert not answer_media._QUESTION_WRONG.search("Your answer to the question is incorrect. The question asks for the claim to be tested.")


def test_a_failure_that_does_not_happen_is_settled_in_code():
    api = client(Images(), model_reply=lambda model, messages, task: "**Partly correct**\n\nYou must still say how to change the loop.")
    question = {"question": "```c\nint main() { assert(2 + 2 == 4); return 0; }\n```\nExplain why the assertion fails.",
                "answer": "2 + 2 is 4, so the assertion passes and there is no bug."}
    assert api.post("/lessons/1/check", json=question).json()["feedback"].startswith("**Correct.** You are right, and the question has a mistake")
    question["answer"] = "It fails because 2 + 2 is 5."
    assert api.post("/lessons/1/check", json=question).json()["feedback"].startswith("**Partly correct")
