"""The independent accuracy pass over lessons and tutor replies."""
import contextvars
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

import accuracy
from explain import explain_router, tidy_reply
from lesson_quality import _final_repair, _is_programming, _tidy, lesson_problems, review_and_revise, teaching_depth_issues
from test_explain import FakeDB

LESSON = """## Learning goal
Find and classify the stationary points of functions with negative powers.

## Hei Mahi
1. State the concavity of a curve at a point where the second derivative is negative.

## Hei Mahi answers
1. Local maximum: a negative second derivative means the curve bends down like an upside-down U.

## Stationary points
A stationary point is where the gradient of the curve is zero, so solve the derivative equal to zero for x.

### Worked Example 1: Classifying a stationary point
Find the stationary point of $x + \\frac{16}{x}$ for x above zero, then say what kind it is.

## Common mistakes
Writing the derivative of $x^{-1}$ as $x^{-2}$, which drops the minus sign in front of the whole term.

### Your Turn 1
Find the stationary point of $f(x) = x - \\frac{16}{x}$ for $x > 0$ and classify it with the second derivative.
"""


def reply_json(**found):
    return json.dumps(found)


def test_each_section_gets_its_own_check_and_the_quiz_goes_with_its_answers():
    parts = {heading: (system, content) for heading, system, content in accuracy.sections(LESSON)}
    assert parts["Your Turn 1"][0] is accuracy.TURN
    assert parts["Worked Example 1: Classifying a stationary point"][0] is accuracy.WORKED
    assert parts["Hei Mahi answers"][0] is accuracy.QUIZ and "State the concavity" in parts["Hei Mahi answers"][1]["quiz"]
    assert parts["Stationary points"][0] is accuracy.STATEMENTS
    # Common mistakes quotes wrong lines on purpose, so it goes whole and only its corrections are tested.
    assert parts["Common mistakes"][0] is accuracy.MISTAKES
    assert not {"Learning goal", "Hei Mahi"} & set(parts)


def test_a_failed_check_is_a_fault_even_when_the_rest_is_right():
    def model(name, messages, task):
        if messages[0]["content"] == accuracy.TURN:
            return reply_json(solution="...", checks=[{"check": "algebra", "passed": True}, {"check": "f'(x) = 0 for x > 0", "passed": False}],
                              problem="There is no stationary point.")
        if messages[0]["content"] == accuracy.STATEMENTS:
            return reply_json(statements=[{"said": "a", "test": "b", "true": False, "correct": "c"}])
        return reply_json(checks=[{"check": "steps", "passed": True}], problem="")
    found = accuracy.lesson_faults(LESSON, model)
    assert [(h, firm) for h, _, firm in found] == [("Stationary points", False), ("Your Turn 1", True)]
    assert "no stationary point" in found[1][1] and "x > 0" in found[1][1]


def test_unchanged_sections_are_not_paid_for_twice_and_threads_keep_the_account():
    account, calls = contextvars.ContextVar("account", default="none"), []
    account.set("u7")

    def model(name, messages, task):
        calls.append(account.get())
        return reply_json(checks=[])
    seen = {}
    accuracy.lesson_faults(LESSON, model, seen)
    first = len(calls)
    accuracy.lesson_faults(LESSON.replace("x - \\frac", "x + \\frac"), model, seen)
    assert first == 6 and len(calls) == 7      # the quiz is worked once without its answers and set(calls) == {"u7"}


def test_a_check_that_cannot_run_or_be_read_finds_nothing():
    def broken(*args, **kwargs):
        raise OSError("gateway down")
    assert accuracy.lesson_faults(LESSON, broken) == []
    assert accuracy.lesson_faults(LESSON, lambda *a, **k: "not json") == []


def test_latex_that_is_not_a_json_escape_is_still_read():
    reply = '{"checks": [{"check": "\\pi r^2 with \\omega", "passed": false}], "problem": ""}'
    assert "\\pi r^2" in accuracy._ask(lambda *a, **k: reply, "s", {})[0]


TURNS = "".join(f"### Your Turn {n}\nQuestion {n} asks for the area of shape {n}.\n\n" for n in range(1, 5)) + \
    "### Your Turn 5\nWithout looking back, write the key ideas.\n"


def test_a_your_turn_with_no_answer_is_dropped_when_the_repair_does_not_mend_it():
    faults = lambda text: [("Your Turn 2", "It has no answer.", True)] if "shape 2" in text else []
    lesson, repairs, _ = _final_repair(TURNS, True, set(), lambda *a, **k: "", (), (), faults)
    assert "shape 2" not in lesson and "shape 3" in lesson
    assert any("dropped Your Turn 2" in r for r in repairs)


def test_a_mended_section_is_kept_and_a_doubt_about_prose_never_flags():
    faults = lambda text: [("Your Turn 2", "It has no answer.", True)] if "shape 2" in text else [("Areas", "Doubtful.", False)]
    lesson, repairs, _ = _final_repair(TURNS, True, set(), lambda *a, **k: "### Your Turn 2\nQuestion 2 asks for the area of square 2.", (), (), faults)
    assert "square 2" in lesson and repairs == ["rewrote Your Turn 2"]


def test_the_reviser_is_told_what_the_check_found():
    asked = []

    def model(name, messages, task):
        if task == "lesson-revise":
            asked.append(json.loads(messages[1]["content"]))
            return LESSON
        return json.dumps({"pass": True, "issues": []})
    review_and_revise(LESSON, [], model, faults=lambda text: [("Your Turn 1", "There is no stationary point.", True)])
    assert any("no stationary point" in i for i in asked[0]["issues"])


def tutor(replies, **stream):
    app, sent = FastAPI(), []

    def model(name, messages, task="general", **kw):
        sent.append((task, messages))
        return replies[task].pop(0)
    app.include_router(explain_router(FakeDB, lambda: None, model, stream.get("stream")))
    return TestClient(app), sent


WRONG = "Exponential decay curves like an upside-down bowl."
FOUND = reply_json(statements=[{"said": WRONG, "test": "y'' > 0", "true": False, "correct": "It is concave up."}])


def test_a_false_reply_is_written_again():
    client, sent = tutor({"explain": [WRONG, "It is concave up."], "accuracy-check": [FOUND]})
    assert client.post("/lessons/1/explain", json={"question": "Which way?"}).json()["explanation"] == "It is concave up."
    assert "It is concave up" in sent[-1][1][-1]["content"]


def test_a_right_reply_is_not_written_again():
    client, sent = tutor({"explain": ["It is concave up."], "accuracy-check": [reply_json(statements=[])]})
    assert client.post("/lessons/1/explain", json={"question": "Which way?"}).json()["explanation"] == "It is concave up."
    assert [task for task, _ in sent] == ["explain", "accuracy-check"]


def test_a_streamed_reply_is_replaced_and_an_older_app_is_shown_the_correction():
    def stream(model, messages, task):
        yield f"data: {json.dumps({'text': WRONG})}\n\n"
    for query, key in (("?stream=1&replace=1", "replace"), ("?stream=1", "text")):
        client, _ = tutor({"explain": ["It is concave up."], "accuracy-check": [FOUND]}, stream=stream)
        body = client.post("/lessons/1/explain" + query, json={"question": "Which way?"}).text
        events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
        assert events[0] == {"text": WRONG} and events[-1] == {"done": True}
        assert "It is concave up." in events[1][key] and ("Corrected after checking" in events[1][key]) == (key == "text")


def test_a_reply_drops_the_words_of_its_prompt():
    uuid = "11b9daf2-855b-4c62-892c-fdd14f8d1082"
    assert tidy_reply("Yes, an error in the lesson draft. Use a tab (resource draft, p. 1).") == "Yes, an error in the lesson. Use a tab."
    assert tidy_reply(f"The sum is zero (evidence ID: {uuid}, pages 1–2).") == f"The sum is zero ({uuid}, pages 1–2)."


def test_one_backtick_does_not_turn_a_maths_lesson_into_programs():
    maths = "### Worked Example 1: Index laws\n" + "Simplify $x^2 \\times x^3$ to $x^5$. " * 10 + "The student wrote `x*x`.\n### Your Turn 1\nTry $y^2$.\n"
    code = "### Worked Example 1: Asserts\nCall `assert()` and `main()` to test `total`.\n### Your Turn 1\nTry it.\n"
    assert not _is_programming(maths) and _is_programming(code)
    assert not [i for i in teaching_depth_issues(maths) if "fenced block" in i]
    assert [i for i in teaching_depth_issues(code) if "fenced block" in i]


def test_a_given_value_of_g_is_not_a_repeated_problem():
    text = "### Worked Example 1\nUsing $g = 9.81\\text{ m s}^{-2}$, solve $3x^2 - 7x = 12$.\n"
    assert lesson_problems(text) == {"3x^2-7x=12"}


def test_a_doubled_heading_is_shown_once():
    assert _tidy("### Your Turn 1\n\n### Your Turn 1\nTrace it.\n\n### Your Turn 2\nFix it.") == "### Your Turn 1\nTrace it.\n\n### Your Turn 2\nFix it."


def test_the_opening_and_the_text_after_the_quiz_are_read_in_batches():
    # Round 29's day 4 differentiation gave f''(1) = -0.541 for f'(x) = 4 - 4x before its first heading.
    opening = "You asked about a zero second derivative. For example, if $f'(x) = 4 - 4x$ then $f''(1) = -0.541$, which confirms a maximum.\n\n"
    after = "\n\nYou asked why the sign changes. " + " ".join(f"Multiplying {n} by minus one gives its negative." for n in range(45)) + "\n\n"
    lesson = opening + LESSON.replace("upside-down U.\n", "upside-down U." + after)
    found = accuracy.sections(lesson)
    assert found[0][1] is accuracy.STATEMENTS and "-0.541" in json.dumps(found[0][2])
    quiz = next(content["quiz"] for heading, _, content in found if heading == "Hei Mahi answers")
    assert "upside-down U." in quiz and "You asked" not in quiz
    batches = [content["statements"] for heading, _, content in found if heading == "the text after the Hei Mahi answers"]
    assert len(batches) == 3 and sum(map(len, batches)) == 46 and max(map(len, batches)) <= accuracy.BATCH


def test_code_proves_a_shown_failure_and_a_surd_question():
    example = "### Worked Example 3: A failing test\n```c\nassert(fare(11) == 27);\n```\nIt prints:\nAssertion failed: (fare(11) == %s), function main, file t.c, line 12."
    assert accuracy.proved_faults({"worked_example": example % 30})
    assert accuracy.proved_faults({"worked_example": example % 27}) == []
    turn = "Solve $x^2 - 6x + %s = 0$ with the quadratic formula, leaving your answer in exact surd form."
    assert "4 is a square" in accuracy.proved_faults({"question": turn % 8})[0]
    assert accuracy.proved_faults({"question": turn % 7}) == []
    assert accuracy.proved_faults({"question": "Solve $x^2 - 6x + 8 = 0$. Use surds where needed."}) == []
    # A proved fault is firm, so the last repair mends it or drops the Your Turn.
    found = accuracy.lesson_faults("### Your Turn 1\n" + turn % 8, lambda *a, **k: json.dumps({"checks": [], "problem": ""}))
    assert [firm for _, _, firm in found] == [True]


def test_a_factorising_question_whose_quadratic_has_no_factors_is_a_fault():
    # Round 30's Your Turn: legs x and x + 5, hypotenuse x + 7, "factorise to solve"; the checker passed what it derived.
    question = "### Your Turn 1\nA triangle has legs $x$ and $x + 5$ and hypotenuse $x + 7$. Form a quadratic and factorise it to find x."
    model = lambda *a, **k: json.dumps({"solution": "So $x^2 - 4x - 24 = 0$.", "checks": [{"check": "sides", "passed": True}], "problem": ""})
    assert "does not factorise" in accuracy._ask(model, accuracy.TURN, {"question": question})[0]
    good = lambda *a, **k: json.dumps({"solution": "So $x^2 - 4x - 12 = 0$.", "checks": [], "problem": ""})
    assert accuracy._ask(good, accuracy.TURN, {"question": question}) == []
    assert accuracy._ask(model, accuracy.TURN, {"question": "### Your Turn 1\nUse the quadratic formula to find x."}) == []


def test_the_quiz_is_worked_without_its_answers_first():
    sent = []

    def model(name, messages, task):
        sent.append(messages)
        return "1. twelve" if messages[0]["content"] == accuracy.SOLVE else json.dumps({"checks": [], "problem": ""})
    accuracy._ask(model, accuracy.QUIZ, {"quiz": "## Hei Mahi\n1. What is 3 x 4?\n\n## Hei Mahi answers\n1. SECRET"})
    assert "SECRET" not in sent[0][1]["content"] and "1. twelve" in sent[1][1]["content"]


def test_a_parameter_that_leaves_no_real_roots_is_a_fault():
    question = "### Your Turn 3\nFind $m$ for $(m + 3)x^2 + (6 - 2m)x + (m - 1) = 0$ given its roots are equal in magnitude and opposite in sign."
    said = lambda text: lambda *a, **k: json.dumps({"solution": text, "checks": [], "problem": ""})
    assert "no real roots" in accuracy._ask(said("m = 3, so $6x^2 + 2 = 0$."), accuracy.TURN, {"question": question})[0]
    assert accuracy._ask(said("m = 3, so $6x^2 - 2 = 0$."), accuracy.TURN, {"question": question}) == []


def test_a_false_factor_is_proved_in_code():
    # Round 31's quiz: the factor is 2x - 3. The checker passed the rewrite that kept it.
    quiz = ("## Hei Mahi\n1. What is 3 x 4?\n2. Find the fully factorised form of the cubic expression $2x^3 - 5x^2 - x + 6$ given that $(%s)$ is a factor.\n"
            "\n## Hei Mahi answers\n1. 12\n2. $(2x - 3)(x - 2)(x + 1)$: equating coefficients.")
    found = accuracy.proved_faults({"quiz": quiz % "2x - 1"})
    assert found and found[0].startswith("Hei Mahi 2:") and "4.5" in found[0]
    assert accuracy.proved_faults({"quiz": quiz % "2x - 3"}) == accuracy.proved_faults({"quiz": quiz % "x + 1"}) == []
    assert accuracy.proved_faults({"question": "Find k given that $(x - 2)$ is a factor of $x^3 + kx + 4$."}) == []


def test_every_wrong_quiz_answer_is_reported():
    model = lambda *a, **k: json.dumps({"checks": [{"check": "2, wrong", "passed": False}, {"check": "3, wrong", "passed": False}], "problem": "Two are wrong."})
    assert [f for _, f, _ in accuracy.lesson_faults("## Hei Mahi\n1. A?\n\n## Hei Mahi answers\n1. a", model)] == [
        "Two are wrong. Failed check: 2, wrong", "Failed check: 3, wrong"]


def test_a_correction_the_passage_already_makes_is_not_a_fault_and_recall_is_not_solved():
    said = {"statements": [{"said": "$\\frac{1}{2} - 1 = -\\frac{1}{2}$.", "test": "", "true": False, "correct": "$-\\frac{1}{2}$"}]}
    assert accuracy._ask(lambda *a, **k: json.dumps(said), accuracy.STATEMENTS, {}) == []
    recall = "### Your Turn 4\nWithout looking back at your notes, write down the key ideas of this lesson, each with one example of your own."
    assert accuracy.sections(recall) == []


def test_a_root_that_does_not_come_out_is_a_fault_of_the_question():
    from accuracy import proved_faults
    ask = "Simplify the expression $\\left(\\frac{%sx^7}{2x^3}\\right)^{%s}$ completely."
    assert "root of order 5 of 16" in proved_faults({"question": ask % (32, "-0.2")})[0]
    for fine in ((64, "-0.2"), (32, "-0.25"), (32, "-\\frac{3}{4}"), (16, "-0.5")):
        assert proved_faults({"question": ask % fine}) == []
    assert proved_faults({"worked_example": ask % (162, "-0.25")}) == [] and proved_faults({"worked_example": ask % (6, "-0.25")})
    assert proved_faults({"question": "Simplify $\\left(64w^{12}\\right)^{-\\frac{1}{4}}$."})
