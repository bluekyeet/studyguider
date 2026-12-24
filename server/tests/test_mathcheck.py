import json

import pytest

import mathcheck
from mathcheck import arithmetic_problems


def test_the_wrong_sum_the_lesson_reviewer_let_through_is_caught():
    # From a real generated lesson's multiple-choice explanation: 10101110 in binary is 128 + 32 + 8 + 4 + 2, and the 8 is missing.
    text = r"B: 174 is correct because $128 + 0 + 32 + 0 + 4 + 2 + 0 = 174$. *"
    found = arithmetic_problems(text)
    assert found == [{"claim": "128 + 0 + 32 + 0 + 4 + 2 + 0 = 174", "computed": 166.0, "stated": 174.0}]
    assert "comes to 166, not 174" in mathcheck.issues(text)[0]
    assert arithmetic_problems("128 + 32 + 4 + 2 = 174") and not arithmetic_problems("128 + 32 + 8 + 4 + 2 = 174")


@pytest.mark.parametrize("text", [
    r"$F = \frac{mv^2}{r} = \frac{1200 \times 15^2}{50} = 5400\text{ N}$",
    r"$q = 400 \times 4.18 \times 16.2 = 27086.4\text{ J} \approx 27.1\text{ kJ}$",
    r"$400 \times 4.18 \times 16.2 = 27100$ J",                   # stated to three significant figures
    r"$v = \sqrt{2 \times 9.8 \times 5} = 9.9\text{ m s}^{-1}$",
    r"$2^{10} = 1024$ and 2³ = 8",
    r"Mean = (2 + 4 + 4 + 5 + 7 + 8) / 6 = 30 / 6 = 5 kg",
    "P = 1/36 and 6/36 = 1/6",
    "Break-even when 40q = 1000 + 15q, so 25q = 1000 and q = 40.",
    "The year 2019 = Test 1; Q1 = 3 marks; x = 5; pH = 14 - 4.5 = 9.5",
    "12 / 7 = 1.71 and 7 / 3 = 2.33",
    r"Area $= 3.0 \times 4.0 = 12.0$ m.",
    "2.5 km = 2500 m and 350 mL = 0.35 L",
    "momentum: 2.0 × 3.0 = 3.0 v, so v = 2.0 m/s",                # "3.0 v" is algebra, not the number 3.0
    r"$1500 	imes 1000 = 1.5$ megapixels",                        # the scale is in the unit
    r"$3x + 4 - 4 = 15$, which simplifies to $3x = 15$",          # algebra: the 4 - 4 belongs to 3x + 4 - 4
    r"Solve $x^2 - 9 = 0$ and $2x^{2} + 3 = 11$",
    r"From $x = 0$ to $1$: $-1 - 0 = -1$, and $-1 - (-3) = -1 + 3 = 2$",   # a leading minus is the number's sign
    "$$4 \\times 3x = 12x$$\n$$4 \\times 2 = 8$$",                 # the x ending one line is not a times before the next
    r"$f''(\sqrt{6}) = \frac{2}{(\sqrt{6})^3} - \frac{24}{(\sqrt{6})^5} \approx -0.136$",   # f'' applied to sqrt 6
    "f(2) = 2^2 + 1 = 5",
    r"$$12.0^2 = 0^2 + 2\alpha(45.0)$$",                            # 2 times alpha, not the number 2
    "$$m = \\frac{(0.199)^2 \\times 2.46}{4\\pi^2}$$\nSubstituting these values yields $m = 0.00247 \\, \\text{kg}$.",
    r"$$\text{Time} = \frac{23.6^\circ}{360^\circ} \times 0.199 = 0.0130 \, \text{s}$$ and $\omega = 2\pi(5.00) = 31.4$",
    r"$$T = 2\pi\sqrt{\frac{0.350}{18.5}} = 2\pi\sqrt{0.018919} = 2\pi(0.13755) = 0.864 \, \text{s}$$",
    r"$$\omega = \sqrt{\frac{18.5}{0.350}} = \sqrt{52.857} = 7.27 \, \text{rad s}^{-1}$$",   # 52.857 is rounded
])
def test_correct_working_and_things_that_are_not_sums_pass(text):
    assert arithmetic_problems(text) == []


@pytest.mark.parametrize("text, computed", [
    ("Total = 2 + 2 = 5 marks", 4),
    ("Step 1: 2 + 2 = 5", 4),
    ("The change is -1 - 0 = 1", -1),
    (r"$\frac{1200 \times 15^2}{50} = 4500$", 5400),
    (r"$\sqrt{2 \times 9.8 \times 5} = 7.0$", 9.8995),
    ("2.5 km = 250 m", 2500),
    ("v = 3.0 × 4 = 13", 12),
    ("The ratio is 27,086 / 2 = 13,000", 13543),
    (r"$\sqrt{\frac{18.5}{0.350}} = \sqrt{62.857}$", 7.2703),      # a wrong rounded step is still caught
    (r"$$\omega = \frac{2\pi}{0.199} = 3.16 \, \text{rad s}^{-1}$$", 31.574),
    ("$$m = \\frac{(0.199)^2 \\times 2.46}{4\\pi^2}$$\nSubstituting these values yields $m = 0.0246 \\, \\text{kg}$.", 0.002468),
])
def test_wrong_working_is_found(text, computed):
    found = arithmetic_problems(text)
    assert found and abs(found[0]["computed"] - computed) < 0.01, found


def test_a_wrong_derivative_is_found():
    # Round 20: the "derivative" written was the function itself, and the second derivative was really the first.
    lesson = ("Find the stationary point of $f(x) = e^{-2x}(4 - 4x)$.\n"
              "$$f'(x) = e^{-2x}(4 - 4x)$$\n"
              "$$f''(x) = e^{-2x}(8x - 12)$$\n")
    found = mathcheck.derivative_problems(lesson)
    assert [p["claim"] for p in found] == ["f'(x) = e^{-2x}(4 - 4x)", "f''(x) = e^{-2x}(8x - 12)"]
    assert "not the derivative" in mathcheck.issues(lesson)[0]
    # A sign slipped inside one step of the product rule.
    slip = ("Differentiate $f'(x) = e^{-2x} - 2x e^{-2x}$:\n"
            "$f''(x) = -2e^{-2x} - [2e^{-2x} + (-2x)(-2e^{-2x})] = e^{-2x}(4x - 4)$.")
    assert [p["claim"] for p in mathcheck.derivative_problems(slip)] == ["f''(x) = -2e^{-2x} - [2e^{-2x} + (-2x)(-2e^{-2x})]"]
    given = r"Given $\frac{dy}{dx} = e^{-3x}(6 - 3x)$ and $\frac{d^2y}{dx^2} = e^{-3x}(9x - 27)$, find the stationary point."
    assert mathcheck.derivative_problems(given)


@pytest.mark.parametrize("text", [
    "$f(x) = x^{-1} - 2x^{-3}$\n$$f'(x) = -1x^{-2} - 2(-3x^{-4}) = -x^{-2} + 6x^{-4} = -\\frac{1}{x^2} + \\frac{6}{x^4}$$\n"
    "$$f''(x) = 2x^{-3} - 24x^{-5} = \\frac{2}{x^3} - \\frac{24}{x^5}$$\nSet $f'(x) = 0$.",
    r"For $f(x) = x e^{-2x}$: $f'(x) = u'v + uv' = 1(e^{-2x}) + x(-2e^{-2x}) = e^{-2x}(1 - 2x)$.",
    r"$y = (2x + 1)^4$ so $\frac{dy}{dx} = 4(2x + 1)^3 \times 2 = 8(2x + 1)^3$ and $y = \sqrt{x} = x^{\frac{1}{2}}$, $\frac{dy}{dx} = \frac{1}{2}x^{-\frac{1}{2}}$",
    r"$f(x) = \ln x + \sin(2x)$, so $f'(x) = \frac{1}{x} + 2\cos(2x)$",
    # Each numbered question has its own function.
    "1. What is the derivative of $f(x) = 4x^3 - 2x^{-2}$?\n3. What is $f''(x)$ if $f'(x) = 6x^{-2} - 12x^{-4}$?",
    # A common mistake is shown wrong on purpose.
    "$f(x) = x^3$\n## Common Mistakes\n- Writing $f'(x) = 3x^3$.",
    "$f(x) = x^3$. A mistake is to write $f'(x) = x^2$.",
    r"$f(x) = ax^2 + bx$, so $f'(x) = 2ax + b$",                       # other letters: not checked
])
def test_right_derivatives_and_things_that_are_not_derivatives_pass(text):
    assert mathcheck.derivative_problems(text) == []


def test_a_wrong_factorisation_is_found():
    # Round 20's differentiation lesson: x^2(6 - x^2) is x^2 times -x^2 + 6 rearranged, not -x^2 + 6.
    text = "$$-x^2 + 6 = 0$$\nFactorise the expression by taking out $x^2$:\n$$x^2(6 - x^2) = 0$$"
    assert "not the same expression" in arithmetic_problems(text)[0]["message"]
    assert mathcheck.factor_problems(r"Factorise $x^2 + 5x + 6 = 0$ to get $(x + 1)(x + 6) = 0$.")
    # Round 27's day 2 named the cubic before the word and the factorisation after it.
    assert mathcheck.factor_problems(r"Find the roots of the cubic equation $3x^3 - 5x^2 - 14x - 5 = 0$ given that "
                                     r"one factorisation starts with $(3x - 1)(x^2 - 2x - 8) = 0$.")


@pytest.mark.parametrize("text", [
    "$$x^2 - 5x + 6 = 0$$\nFactorise:\n$$(x - 2)(x - 3) = 0$$",
    r"Factorise $x^2 + 5x + 6 = 0$ to get $(x + 2)(x + 3) = 0$.",
    "$$2x^2 - 8 = 0$$\nTake out the common factor 2: $2(x - 2)(x + 2) = 0$",
    "$$-x^2 + 6 = 0$$\nFactorise as a difference of squares: $(\\sqrt{6} - x)(\\sqrt{6} + x) = 0$",
    # The zero-product step after factorising is not a factorisation.
    "Factorise: $(x - 2)(x + 7) = 0$\nSo $x - 2 = 0$ or $x + 7 = 0$.",
    "$$x^2 + x - 12 = 0$$\nFactorise $x^2 + 5x + 6 = 0$:\n$$(x + 2)(x + 3) = 0$$",
    r"Find the roots of $x^3 - 7x - 6 = 0$ given that one factorisation starts with $(x + 1)(x^2 - x - 6) = 0$.",
])
def test_right_factorisations_pass(text):
    assert mathcheck.factor_problems(text) == []


def test_a_quantity_given_with_both_signs_is_found():
    # Round 20's mechanics lesson wrote the loop-top reaction force and then the crest form two lines later.
    text = ("### Top of a loop\n$$F_c = F_R + F_g$$\nRearranging gives:\n$$F_R = F_c - F_g$$\n"
            "At the top the reaction force is reduced ($F_R = F_g - F_c$). A track can only push and not pull.\n")
    assert [p["claim"] for p in arithmetic_problems(text)] == ["F_R = F_g - F_c"]
    compared = ("### Summary\nAt the top of a loop $F_R = F_c - F_g$.\nOver a crest, $F_R = F_g - F_c$.\n"
                "### Common mistakes\n$v = u - a$\nWrong: $v = a - u$.\n"
                "### Bottom\n$F_R = F_c - F_g$\n### Crest\n$F_R = F_g - F_c$\n")
    assert mathcheck.sign_problems(compared) == []
    # Round 21's lesson gave each case its own labelled bullet.
    bullets = ("- **Over the crest of a hill**: the net inward force is:\n  $$F_c = F_g - F_R$$\n"
               "- **Through a dip in the road**: the road pushes up:\n  $$F_c = F_R - F_g$$\n")
    assert mathcheck.sign_problems(bullets) == []


def test_a_wrong_simplification_is_found():
    # Round 20's l2algebra lesson cancelled (3x + 5) from a fraction that had no such factor.
    text = ("### Worked Example 1\nSimplify the expression $\\frac{3x^2 - 14x - 5}{x(5 + 3x)}$.\n"
            "- Step 1: $(3x + 1)(x - 5)$\n- Step 2: or simplify as far as possible: for $\\frac{(3x + 5)^2}{x(5 + 3x)}$, cancel.\n"
            "Final Answer: $\\frac{3x + 5}{x}$")
    assert "not equal" in arithmetic_problems(text)[0]["message"]
    right = ("### Worked Example 2\nSimplify $\\frac{(3x + 5)^2}{x(5 + 3x)}$.\nFinal Answer: $\\frac{3x + 5}{x}$\n"
             "### Your Turn 1\nSimplify $\\frac{x^2 - 9}{x^2 - x - 6}$ completely.\nFinal answer: $\\frac{x + 3}{x + 2}$")
    assert mathcheck.simplify_problems(right) == []
    # A final answer under another heading answers another question.
    assert mathcheck.simplify_problems("Simplify $\\frac{x^2 - 4}{x - 2}$.\n### Worked Example 3\nFinal Answer: $x - 2$") == []


def test_a_wrong_hei_mahi_answer_is_found():
    # Round 20's day 4 algebra answered "Expand $-3(5x - 4)$" with -12x + 12.
    text = ("## Hei Mahi\n1. Expand the algebraic expression $-3(5x - 4)$, giving the final simplified expression.\n"
            "2. Simplify $(3x^3)^3$ fully.\n3. Solve $4x - 5 = 11$.\n4. Factorise $x^2 - 9$.\n\n## Hei Mahi answers\n"
            "1. $-12x + 12$: multiplying $-3$ by $5x$ gives $-15x$.\n2. $27x^9$: cubing the coefficient.\n3. $x = 4$\n"
            "4. $(x - 3)(x + 3)$\n")
    assert [p["claim"] for p in arithmetic_problems(text)] == ["-12x + 12"]
    assert "Hei Mahi 1" in arithmetic_problems(text)[0]["message"]
    assert mathcheck.quiz_problems(text.replace("-12x + 12", "-15x + 12")) == []


def test_a_typed_answer_is_checked_against_the_function_in_the_question():
    # Round 20: both were marked correct.
    question = "Find the stationary points of $f(x) = x^4 - 8x^2 + 5$."
    found = mathcheck.answer_problems(question, "f(x) = x^4 - 8x^2 + 5\nf'(x) = 4x^3 - 8x\nSet 4x^3 - 8x = 0. Factor out 4x: 4x(x^2 - 2) = 0.\nf''(x) = 12x^2 - 8")
    assert len(found) == 2 and "f'(x) = 4x^3 - 8x" in found[0]
    assert mathcheck.answer_problems(r"Differentiate $f(x) = 6x^4 - \frac{3}{x} + 2\sqrt[3]{x}$.",
                                     "Index form: $f(x) = 6x^4 - 3x^{-1} + 2x^{\\frac{1}{3}}$\n"
                                     r"Final answer: $f'(x) = 24x^3 - 3x^{-2} + \frac{2}{3}x^{-\frac{2}{3}}$")
    assert mathcheck.answer_problems(question, "f'(x) = 4x^3 - 16x\nSo 4x = 0, giving x = 0, or x^2 - 4 = 0, giving x = plus or minus 2.\nf''(x) = 12x^2 - 16") == []


@pytest.mark.parametrize("answer", [
    "Check: x x x = x^2, x x 5 + 3 x x = 8x, 3 x 5 = 15.",                               # the comma keeps 8x and 3 apart
    "Fc = mv^2/r = 0.150 x (1.80)^2 / 0.600 = 0.150 x 3.24 / 0.600 = 0.81 N.",          # x before a bracket is times
    "0 = 144 - 3.00 theta",                                                              # theta is a symbol, not a unit
    "I first wrote 4^3 = 12 because I multiplied 4 by 3, but 4^3 = 64.",                 # a slip the learner corrects
])
def test_right_typed_working_is_not_flagged(answer):
    assert mathcheck.answer_problems("", answer) == []


def test_nothing_unsafe_is_ever_evaluated():
    assert mathcheck.evaluate("__import__('os').system('echo hi')") is None
    assert mathcheck.evaluate("9 ** 9 ** 9") is None
    assert mathcheck.evaluate("1 / 0") is None
    assert arithmetic_problems("open('x') + 1 = 2") == []


def test_a_lesson_with_wrong_arithmetic_is_sent_back_and_flagged_if_it_stays_wrong(monkeypatch):
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    monkeypatch.setattr(lesson_quality, "teaching_structure_issues", lambda text: [])
    lesson = "### Worked example\nConvert 10101110: $128 + 32 + 4 + 2 = 174$."
    calls = []

    def model(name, messages, task="general"):
        calls.append(task)
        if task == "lesson-review":
            return json.dumps({"pass": True, "issues": []})          # the reviewing model passes it, as it did for real
        assert "comes to 166, not 174" in messages[1]["content"]       # the rewrite is told exactly what is wrong
        return "### Worked example\nConvert 10101110: $128 + 32 + 8 + 4 + 2 = 174$."

    fixed, _, status = lesson_quality.review_and_revise(lesson, {}, model)
    assert status == "passed" and "8 + 4" in fixed and calls == ["lesson-review", "lesson-revise", "lesson-review"]

    stubborn = lambda name, messages, task="general": json.dumps({"pass": True, "issues": []}) if task == "lesson-review" else lesson
    assert lesson_quality.review_and_revise(lesson, {}, stubborn)[2] == "flagged"


def test_revision_pack_questions_with_wrong_worked_answers_are_dropped():
    import revision
    section = {"concept": "Binary", "why": "", "teaching": "Add the place values: $128 + 32 = 160$.",
               "questions": [{"question": "Convert 10101110 to decimal.", "expected_answer": "128 + 32 + 4 + 2 = 174"},
                             {"question": "Convert 110 to decimal.", "expected_answer": "4 + 2 = 6"},
                             {"question": "Convert 111 to decimal.", "expected_answer": "4 + 2 + 1 = 7"}]}
    kept = [q for q in section["questions"] if not arithmetic_problems(q["expected_answer"])]
    assert [q["question"] for q in kept] == ["Convert 110 to decimal.", "Convert 111 to decimal."]
    assert hasattr(revision, "mathcheck")


def test_an_import_corrects_ai_written_working_once_and_marks_what_stays_wrong():
    import exam_import
    form = exam_import.choice.normalise_form({"options": [{"key": "A", "text": "166"}, {"key": "B", "text": "174"}]})
    key = {"correct": ["B"], "explanations": {"B": "128 + 32 + 4 + 2 = 174."}, "partial": False, "source": "ai"}
    question = {"number": "4", "stem": "", "text": "What is 10101110 in decimal?", "parts": []}
    written = {"guide": "", "key": dict(key), "marks": 1, "source": "ai", "note": ""}
    guide = {"guide": "Model answer: 25 x 4 = 1000, so q = 40.", "key": None, "marks": 2, "source": "ai", "note": ""}
    todo = [(question, "", question["text"], form, written), ({**question, "number": "5"}, "", "Find q.", None, guide)]
    asked = []

    def model(name, messages, task="general", timeout=120):
        asked.append(json.loads(messages[1]["content"]))
        # It fixes the explanation but not the written guide.
        return json.dumps({"guides": [{"id": 0, "explanations": {"B": "128 + 32 + 8 + 4 + 2 = 174."}},
                                      {"id": 1, "guide": "Model answer: 25 x 4 = 1000, so q = 40."}]})

    exam_import._correct_arithmetic(model, todo, {"calls": 0})
    assert len(asked) == 1 and asked[0]["items"][0]["arithmetic_errors"]           # one call for every wrong item
    assert written["key"]["explanations"]["B"] == "128 + 32 + 8 + 4 + 2 = 174." and not written["note"]
    assert guide["guide"].startswith(mathcheck.WARNING) and "arithmetic error" in guide["note"]
    # Nothing wrong: no call at all.
    exam_import._correct_arithmetic(lambda *a, **k: pytest.fail("no call when the arithmetic is right"), todo[:1], {"calls": 0})


def test_a_practice_rubric_still_wrong_after_correction_carries_a_warning():
    rubric = "Worked answer: 128 + 32 + 4 + 2 = 174"
    assert mathcheck.warning(arithmetic_problems(rubric)).startswith("Check the arithmetic: The working states")
    assert mathcheck.warning([]) == ""


def test_a_choice_key_note_reaches_the_feedback():
    import choice
    form = choice.normalise_form({"options": [{"text": "166"}, {"text": "174"}]})
    key = {"correct": ["B"], "explanations": {}, "source": "ai", "note": "Check the arithmetic: ..."}
    result = choice.mark(form, key, "Choice: B")
    assert result["key_note"] == "Check the arithmetic: ..." and "Check the arithmetic" in choice.feedback(result)


def test_a_chain_step_that_changes_the_value_is_found():
    # Round 20: the learner divided -1/t^2 by 6t^2 and got -1/(6t^2), and the marker called it correct.
    found = mathcheck.chain_problems(r"Step 4: $\frac{d^2y}{dx^2} = \frac{-\frac{1}{t^2}}{6t^2} = -\frac{1}{6t^2}$.")
    assert len(found) == 1 and "same t" in found[0]["message"]
    assert mathcheck.chain_problems(mathcheck.typed_maths("Divide: d2y/dx2 = (-1/t^2)/(6t^2) = -1/(6t^2)"))
    assert mathcheck.chain_problems(r"$f'(x) = 3x^2 - 12 = 3(x - 4)(x + 4)$")
    assert mathcheck.answer_problems("Find the second derivative.", r"$\frac{d^2y}{dx^2} = \frac{-1/t^2}{6t^2} = -\frac{1}{6t^2}$")


@pytest.mark.parametrize("text", [
    r"$\frac{d^2y}{dx^2} = \frac{-\frac{1}{t^2}}{6t^2} = -\frac{1}{6t^4}$",
    r"$\frac{dy}{dx} = \frac{4t}{3t^2} = \frac{4}{3t}$",
    r"$f'(x) = 3x^2 - 12 = 3(x - 2)(x + 2)$",
    r"$2x + 3 = x + 5$",                                  # an equation being solved has no name before it
    r"$y = 2(3)^2 + 1 = 19$",
    r"$v = \omega r = 3r$",                               # two letters
    r"A common mistake is $y = (x + 1)^2 = x^2 + 1$.",
])
def test_right_chains_and_equations_pass(text):
    assert mathcheck.chain_problems(text) == []


def test_a_wrong_expansion_is_found():
    # Round 21's learner wrote -x(p - 1) = -px - x, was marked correct, and the next day's recap carried it.
    for text in ["Expand: $-x(p - 1) = -px - x$", "Expanding, $(x+2)(x+3) = x^2 + 6x + 6$", "Expand $(a+b)^2 = a^2 + b^2$"]:
        assert any("expands" in problem["message"] for problem in mathcheck.expand_problems(text)), text


@pytest.mark.parametrize("text", ["Expand: $-x(p-1) = -px + x$", "Expand $(a+b)^2 = a^2+2ab+b^2$",
                                  "Expand and solve $2(x + 3) = x + 10$", "Expand $(x+2)(x+3) = x^2 + 5x + 6$",
                                  "A common mistake is to expand $(a+b)^2 = a^2 + b^2$."])
def test_right_expansions_pass(text):
    assert mathcheck.expand_problems(text) == []


def test_a_subscript_is_not_a_value():
    # Round 22's graphs lesson: "$x_1 = 3 + 2.449 = 5.449$" was read as 1 = 3 + 2.449.
    assert arithmetic_problems("$x_1 = 3 + 2.449 = 5.449$ and $x_2 = 3 - 2.449 = 0.551$") == []
    assert arithmetic_problems("$x_1 = 3 + 2.449 = 5.5$")


def test_a_numbered_label_before_a_chain_is_not_a_value():
    # Round 22's programming lesson: "Surcharge for region 1 = 30 + 10 = 40" was read as 1 = 30 + 10.
    assert arithmetic_problems("// Base freight = 10 * 3 = 30; Surcharge for region 1 = 30 + 10 = 40") == []
    assert arithmetic_problems("Surcharge for region 1 = 30 + 10 = 45")
    assert arithmetic_problems("The total is 41 = 30 + 10.")


def test_a_number_against_a_bracket_multiplies_it():
    # Round 22's differentiation answer "f(-2) = 2(-8) - 24(-2) + 7 = -57" went unchecked.
    assert arithmetic_problems("f(-2) = 2(-8) - 24(-2) + 7 = -57")
    assert arithmetic_problems("f(-2) = 2(-8) - 24(-2) + 7 = 39") == []
    assert arithmetic_problems("196 - 4(3)(5) = 196 - 60 = 136") == []
    assert arithmetic_problems("f(2) = 9") == []


def test_a_solution_that_does_not_solve_the_equation_before_it_is_found():
    # Round 23's learner went from "-3 = 5x" to "x = 3/5" and was marked correct.
    found = mathcheck.answer_problems("Solve $2^{3(x-1)} = 16^{2x}$.", "Step 4: Subtract 3x from both sides: -3 = 5x.\n"
                                      "Step 5: Divide by 5: x = 3/5.\nFinal answer: x = 3/5.")
    assert found == ["The working solves $-3 = 5x$ as $x = 3/5$, but that equation gives $x = -0.6$."]
    for answer in ["-3 = 5x, so x = -3/5", "5x = -3\nx = -0.6", "2x - 1 = 0, so x = 1/2\nx + 3 = 0, so x = -3\nCheck x = 1/2: it works.",
                   "x^2 = 9, so x = 3 or x = -3", "3x + 1 = 7\nTry x = 5: no.\nx = 2", "4x = 9, so x ≈ 2.25\nx = 2.3"]:
        assert mathcheck.answer_problems("", answer) == [], answer


def test_a_power_that_changes_a_term_is_found():
    # Round 23's learner wrote "(4W)^2 = 4W^2" and got the area 16r^2/5 for 16r^2/17.
    assert [p["claim"] for p in mathcheck.power_problems("$(4W)^2 = 4W^2$")] == ["(4W)^2 = 4W^2"]
    assert mathcheck.answer_problems("", "Substitute L = 4W. I wrote (4W)^2 = 4W^2, so 4W^2 + W^2 = 4r^2.")
    for text in ["$(4W)^2 = 16W^2$", "$3x^2 = 12x$", "$(4W)^2 + W^2 = 4r^2$", "$x^{-1} = \frac{1}{x}$", "$2x = 6$",
                 "A common mistake is $(4W)^2 = 4W^2$.", "$(R1 - R) / (R R1) = 1/R2$"]:
        assert mathcheck.power_problems(text) == [], text
    # A list bullet is not a minus sign.
    assert mathcheck.answer_problems("", "- -3/x = -3x^-1.\n- 6 sqrt(x) = 6x^(1/2).") == []


def test_a_value_worked_as_another_is_checked_and_a_slip_put_right_later_is_not():
    # Round 23's learner wrote "I worked (-2)^2 as -4 here" and carried it on; another wrote "y = 3(5) - 1 = 15" and then
    # "I went back and saw 3(5) - 1 = 15 - 1 = 14".
    assert mathcheck.answer_problems("", "I worked (-2)^2 as -4 here, so 11 = -4 - 2a + b.") == [
        "The working states (-2)^2 = -4, but that comes to 4, not -4."]
    assert mathcheck.answer_problems("", "I worked (-2)^2 as 4 here.") == []
    assert mathcheck.answer_problems("", "When x = 5, y = 3(5) - 1 = 15.\nI went back and saw 3(5) - 1 = 15 - 1 = 14.") == []
    assert mathcheck.answer_problems("", "When x = 5, y = 3(5) - 1 = 15.")


def test_a_term_that_changes_when_it_is_moved_across_is_found():
    # Round 24's learner cross-multiplied, then moved +3p - 12 across as -3p - 12, and was marked correct.
    working = ("Step 1: Cross-multiply. (x^2 - 2x)(p + 4) = (5x + 3)(p - 4).\nStep 2: Left side: px^2 + 4x^2 - 2px - 8x.\n"
               "Step 4: Move the right side to the left: px^2 + 4x^2 - 2px - 8x - 5px + 20x - 3p - 12 = 0.")
    found = mathcheck.answer_problems("", working)
    assert len(found) == 1 and "a term changed when it was moved across" in found[0]
    assert mathcheck.answer_problems("", working.replace("- 3p - 12 = 0", "- 3p + 12 = 0")) == []
    assert mathcheck.rearrange_problems(r"Move everything to one side: $x^2 + 5x = 6 \implies x^2 + 5x + 6 = 0$.")
    for text in [r"Rearrange into standard form: $3x^2 = 10x - 8$ so $3x^2 - 10x + 8 = 0$.",
                 r"Move everything to one side: $x^2 + 5x = 6 \implies x^2 + 5x - 6 = 0$.",
                 r"Divide by 2 and move terms: $2x^2 - 4x = 6$, so $x^2 - 2x - 3 = 0$.",
                 r"Collect terms: $7x + 12 = 3 - 2x$ gives $9x + 9 = 0$.",
                 r"A common mistake: $x^2 + 5x = 6$ moved as $x^2 + 5x + 6 = 0$."]:
        assert mathcheck.rearrange_problems(text) == [], text


def test_a_step_that_changes_the_root_of_a_linear_equation_is_found():
    # Round 24's learner took "3x - 2 = 4" to "3x = 2" and "x = 2/3", and was marked correct.
    found = mathcheck.answer_problems("", "The exponents are equal: 3x - 2 = 4.\nTake 2 away from 4 to both sides: 3x = 2.\n"
                                      "Divide by 3: x = 2/3.")
    assert found == ["The working takes $3x - 2 = 4$ to $3x = 2$, but the first gives $x = 2$ and the second $x = 0.666667$."]
    for answer in ["3x - 2 = 4\n3x = 6\nx = 2", "2x + 1 = 0\nx - 3 = 0\n2x = -1", "5 = 3x - 4\n3x = 9\nx = 3",
                   "x - 3 = 0, so x = 3\n2x + 1 = 0\n2x = -1\nx = -1/2"]:
        assert mathcheck.answer_problems("", answer) == [], answer


def test_like_terms_combined_wrongly_in_prose_are_found():
    # Round 25's marker wrote that the learner "combined $-4kx$ and $-3kx$ as $-7kx$ instead of $-6kx$".
    found = mathcheck.combine_problems("You combined $-4kx$ and $-3kx$ as $-7kx$ instead of $-6kx$.")
    assert [p["message"] for p in found] == ["$-4kx$ and $-3kx$ combine to $-7kx$, not $-6kx$."]
    assert mathcheck.combine_problems("You combined $-4kx$ and $-3kx$ as $-6kx$ instead of $-7kx$.") == []
    found = mathcheck.combine_problems("From $-4kx + 12x - 3kx - 9x$, collecting them correctly gives $-6kx + 3x$.")
    assert len(found) == 1 and "not equal" in found[0]["message"]
    assert mathcheck.combine_problems("From $-4kx + 12x - 3kx - 9x$, collecting them gives $-7kx + 3x$.") == []


def test_a_quotient_of_rounded_inputs_may_keep_the_unrounded_value():
    # Round 25's learner wrote 1.4771 / 0.6990 = 2.1133 (ln 30 / ln 5) and 9.81 x 0.4040 = 3.964; both are within the rounding.
    assert mathcheck.arithmetic_problems("$1.4771 / 0.6990 = 2.1133$") == []
    assert mathcheck.arithmetic_problems(r"$9.81 \times 0.4040 = 3.964$") == []
    assert mathcheck.arithmetic_problems(r"$2.5 \times 3.2 = 8.5$") != []


def test_a_root_power_and_a_numbered_name_are_not_errors():
    # Round 26: (81x^8/x^2)^{-0.5} = 1/(9x^3) holds for positive x, which is where index laws for root powers apply.
    text = ("Simplify the expression $\left(\frac{81x^8}{x^2}\right)^{-0.5}$ completely.\n"
            "Final answer: $\frac{1}{9x^3}$")
    assert mathcheck.simplify_problems(text) == []
    assert mathcheck.simplify_problems("Simplify $(4x^2)^{0.5}$.\nFinal answer: $4x$") != []
    # Round 26's "G m1 m2 = (6.67 x 10^-11)(1.50 x 10^9)": the 2 is part of the name m2.
    assert mathcheck.arithmetic_problems("G m1 m2 = (6.67 x 10^-11)(1.50 x 10^9) = 0.10005 N m^2.") == []
    assert mathcheck.arithmetic_problems("so 3 x 4 = 13") != []


def test_a_sum_said_in_words_is_checked():
    # Round 26's graphs feedback: "$-5 - 1$ evaluates to $-4$".
    assert arithmetic_problems("Here, $-5 - 1$ evaluates to $-4$.")[0]["computed"] == -6
    assert arithmetic_problems("Here, $-5 + 1$ comes to $-4$.") == []


def test_a_product_with_a_negative_second_number_is_checked():
    # Round 26's learner wrote "-3 × -7 = -21" and one marking in two called it correct.
    for wrong in ("-3 × -7 = -21", "-3 x -7 = -21", "$-3 \\times -7 = -21$", "-6 / -3 = -2", "-5 x -1/2 = -5/2"):
        assert mathcheck.answer_problems("Expand $-3(4x - 7)$.", wrong), wrong
    for right in ("-3 × -7 = 21", "-3 x -7 = 21", "3 × -7 = -21", "5x -3 = 2", "-5 x -1/2 = 5/2", "2 - -3 = 5"):
        assert mathcheck.answer_problems("Expand $-3(4x - 7)$.", right) == [], right


def test_a_wrong_sum_shown_as_a_common_mistake_is_not_an_issue_but_its_correction_is_checked():
    shown = "- **Mistake:** Forgetting signs, such as writing $-6 \\times -3 = -18$. **Correction:** Remember that $-6 \\times -3 = %s$."
    assert mathcheck.issues(shown % "+18") == []
    assert mathcheck.issues(shown % "-12")
    assert mathcheck.issues("**Step 2:** Multiply: $-6 \\times -3 = -18$.")


def test_a_full_stop_after_a_number_ends_the_sum():
    assert mathcheck.answer_problems("", "C truncates towards zero so this is -491. -491 + 32 = -459. The assert is true.") == []
    assert mathcheck.answer_problems("", "1. -3 + 5 = 2") == []
    assert len(mathcheck.answer_problems("", "so this is -491. -491 + 32 = -450.")) == 1
    assert len(mathcheck.answer_problems("", "It is 2.5 + 1.5 = 5.")) == 1


def test_typed_standard_form_and_unrounded_carrying_are_not_errors():
    # Round 29 marked two right mechanics answers down because this check told the marker these were wrong.
    for right in ("F = 5.983 x 10^18 / 4.624 x 10^13 = 1.29 x 10^5 N (3 s.f.)", "T = 6.68 - 5.89 = 0.796 N",
                  "8.4 / 2 x 10^3 = 4200", "2.35 + 1.24 = 3.594"):
        assert mathcheck.answer_problems("", right) == [], right
    for wrong in ("F = 5.983 x 10^18 / 4.624 x 10^13 = 1.92 x 10^5 N", "T = 6.68 - 5.89 = 0.696 N", "T = 6.68 - 5.89 = 0.89 N",
                  "6.68 - 5.89 = 0.78", "260 - 80 = 170"):
        assert mathcheck.answer_problems("", wrong), wrong


def test_numbers_multiplied_out_beside_a_letter_are_checked():
    # Round 29's day 3 answer key.
    key = "4. $24x - 6$: differentiating $f'(x) = 12x^2 - 12x + 5$ a second time gives $12(2)x - 12(1) + 0 = %s$."
    assert mathcheck.issues(key % "24x - 6")
    assert mathcheck.issues(key % "24x - 12") == []
    for fine in ("$3(2)x = 5x + 4$", "$3(2)x = 12$", "$2(3)x + 1 = 6x + 1$", "**Mistake:** writing $12(2)x - 12(1) = 24x - 6$"):
        assert mathcheck.substitution_problems(fine) == [], fine


def test_a_sign_changed_between_a_derivative_and_solving_it_is_found():
    from mathcheck import answer_problems
    q = "Find the stationary points of $f(x) = x^{-1} + 9x^{-3}$ for $x > 0$."
    found = answer_problems(q, "f'(x) = -x^-2 - 27x^-4\nSet to zero: -x^-2 + 27x^-4 = 0")
    assert any("a sign changed" in f for f in found)
    assert not answer_problems(q, "f'(x) = -x^-2 - 27x^-4\nSet to zero: -x^-2 - 27x^-4 = 0")
    assert not answer_problems("Find where $y = x^3 - 12x$ is flat.", "dy/dx = 3x^2 - 12\nso 3x^2 - 12 = 0, giving x = 2 or x = -2")
    assert not answer_problems("Find where $y = 12x - x^3$ is flat.", "dy/dx = 12 - 3x^2\nmultiply by -1: -12 + 3x^2 = 0")


def test_a_bracket_worked_out_wrongly_from_step_to_step_is_found():
    from mathcheck import answer_problems
    found = answer_problems("", "f(2.5) = e^(-5)(6 - 3 x 2.5) = e^(-5)(6 - 5.5) = 0.5e^(-5)")
    assert any("comes to -1.5" in f for f in found)
    assert not answer_problems("", "f(2.5) = e^(-5)(6 - 3 x 2.5) = e^(-5)(6 - 7.5) = -1.5e^(-5)")
    assert not answer_problems("", "A = 2(3 + 4) = 2(7) = 14")


def test_a_sum_quoted_from_the_learners_question_is_not_an_error():
    from mathcheck import issues
    assert not issues("You asked whether $-4 \\times -5$ equals $-20$ or $+20$. It equals $+20$.")
    assert issues("You asked why. Here $-4 \\times -5 = -20$.")


def test_a_derivative_named_dy_dx_is_checked_against_f_of_x():
    from mathcheck import answer_problems
    q = "Find the derivative of $f(x) = \\frac{x^2 - 4}{2x + 1}$."
    assert answer_problems(q, "So dy/dx = (2x^2 + 2x - 4)/(2x + 1)^2.")
    assert not answer_problems(q, "So dy/dx = (2x^2 + 2x + 8)/(2x + 1)^2.")


def test_a_slip_the_learner_puts_right_and_a_line_labelled_wrong_are_not_errors():
    # Round 31 marked a right answer Incorrect for its first sentence, and flagged a lesson for its own "Wrong:" line.
    assert mathcheck.answer_problems("", "First I wrote (3t)^2 = 3t^2, but the 3 has to be squared as well, so (3t)^2 = 9t^2.") == []
    assert mathcheck.answer_problems("", "I squared it: (3t)^2 = 3t^2, so x = 3t^2 - 1.")
    line = "* **%s** Assuming a negative exponent gives a negative number, such as writing $16^{-0.5} = -0.25$.\n  **Correction:** $16^{-0.5} = %s$."
    assert mathcheck.issues(line % ("Wrong:", "0.25")) == []
    assert mathcheck.issues(line % ("Wrong:", "0.5")) and mathcheck.issues(line % ("Remember:", "0.25"))


def test_a_gradient_that_keeps_its_sign_is_not_a_minimum():
    wrong = ("Because the first derivative does not change sign (it does not go from positive to negative or vice versa), $t = 0$ is a "
             "local minimum rather than a stationary point of inflection.")
    assert "inflection" in mathcheck.issues(wrong)[0]
    assert mathcheck.issues(r"For a stationary point of inflection, we require $\frac{dy}{dx} = 0$ and $\frac{d^2y}{dx^2} = 0$ with a change in sign of $\frac{dy}{dx}$.")
    # The tutor, asked about it: one reply in six.
    assert mathcheck.issues(r"Because $\frac{dy}{dx}$ is positive on both sides of zero, the curve flattens out but continues rising upwards, forming a local minimum.")
    assert not mathcheck.issues(r"Because $\frac{dy}{dx}$ is positive on both sides of zero, this is not a local minimum.")
    assert mathcheck.issues("For a stationary point of inflection, the first derivative must be zero and it must change sign.")
    for right in ("For a stationary point of inflection the first derivative must not change sign.",
                  "At a point of inflection the first derivative must be zero and the second derivative must change sign.",
                  "Since $f'(x)$ does not change sign, the point is not a local maximum or minimum.",
                  "Since the derivative does not change sign, $(1, 1)$ is a stationary point of inflection, not a local minimum.",
                  "The gradient changes sign from negative to positive, so it is a local minimum.",
                  "If the gradient does not change sign there is no maximum."):
        assert mathcheck.issues(right) == [], right


def test_the_value_an_equation_is_said_to_give_is_solved():
    assert "a = -1" in mathcheck.issues("simplifies to $-2.5 - 2.5a = 0$, leading correctly to $a = 1$.")[0]
    for right in ("$-2.5 - 2.5a = 0$, leading to $a = -1$.", "$x^2 = 9$, so $x = 3$.", "$3x = 1$, so $x = 0.33$.",
                  "$2x + y = 5$, so $x = 1$ when $y = 3$.", "$2x + 1 = 0$ gives $x = -\\frac{1}{2}$."):
        assert mathcheck.issues(right) == [], right


def test_a_sum_that_goes_on_into_a_letter_is_an_equation():
    # Round 32's marker was told 0 = 36.0 + 1.50 was wrong for a learner who wrote 1.50 vB, and told the learner about it.
    for text in ("0 = 36.0 + 1.50 vB", "11 = 3(-2)^2 + m(-2) + n", "11 = 12 - 2m + n"):
        assert not arithmetic_problems(text), text
    assert arithmetic_problems("39 = 36.0 + 1.50") and arithmetic_problems("5 + 3 = 9 m") and arithmetic_problems("9 = 5 + 3 kJ")


def test_a_slip_the_learner_reworks_is_not_an_error_but_a_doubt_alone_is():
    slip = "b^2 - 4ac = 11^2 - 4(4)(-3) = 121 - 48 = 73\nHmm, that is not a square, so I must have the sign wrong. Rechecking.\n"
    assert not mathcheck.answer_problems("Solve it.", slip + "121 + 48 = 169, and sqrt(169) = 13")
    assert mathcheck.answer_problems("Solve it.", slip + "I will use sqrt(73) = 8.54")
    assert mathcheck.answer_problems("Solve it.", slip.split("\n")[0] + "\n121 + 48 = 169")


def test_an_index_worked_out_wrongly_is_found():
    assert "comes to -0.333333" in mathcheck.describe(arithmetic_problems(
        r"$4 \times \frac{2}{3}x^{\frac{2}{3} - 1} = \frac{8}{3}x^{-\frac{2}{3}}$"))[0]
    for text in (r"$\frac{2}{3}x^{\frac{2}{3} - 1} = \frac{2}{3}x^{-\frac{1}{3}}$", r"$x^{6-2} = x^4$", r"$x^{n-1} = x^{2}$",
                 r"$x^{3-1} + 2 = x^3$", "Mistake: $x^{3-1} = x^{3}$"):
        assert not arithmetic_problems(text), text


def test_the_last_of_six_figures_can_carry_an_earlier_rounding():
    assert not arithmetic_problems("45 / 2.71682 = 16.5636")
    assert arithmetic_problems("45 / 2.71682 = 16.5736") and arithmetic_problems("7 / 3 = 2.35")
    assert arithmetic_problems("Add the two numbers. $2 + 2 = 5$ is the total.")


def test_a_typed_divisor_is_read_either_way():
    # Round 33: this working is right, and the check overrode the marker's Correct.
    answer = ("First parametric derivative: dy/dx = (dy/dt)/(dx/dt) = 12t^2 / 2t = 6t. Divide by dx/dt: d^2y/dx^2 = 6 / 2t = 3/t.")
    assert mathcheck.chain_problems(mathcheck.typed_maths(answer)) == []
    assert mathcheck.chain_problems(mathcheck.typed_maths("y = 1/2x^2 = 0.5x^2")) == []
    # Wrong whichever way it is read.
    assert mathcheck.chain_problems(mathcheck.typed_maths("dy/dx = 8t / 6t^2 = 4t/3"))
    assert mathcheck.chain_problems(r"$y = \frac{12x^2}{2x} = 5x$")


def test_a_first_try_put_right_is_no_error_but_one_carried_on_is():
    question = "Revenue is $R = 15x$ and cost is $C = 3x^2 + 12$. Find the break-even points."
    first = "I set revenue equal to cost: 15x = 3x^2 + 12.\nMy first try: moving terms, I got 3x^2 - 15x - 12 = 0"
    assert any("a term changed" in p for p in mathcheck.answer_problems(question, first))
    fixed = first + ", but the roots came out messy, so I rechecked the signs. Everything on one side is 3x^2 - 15x + 12 = 0."
    assert mathcheck.answer_problems(question, fixed) == []


def test_plain_numbers_added_wrongly_and_points_off_the_curve():
    question = "Solve the simultaneous equations $y = x^2 - 5x + 6$ and $y = x - 1$, finding where the curve and line intersect."
    answer = ("I moved the -1 across, so x^2 - 6x + 6 + 1 = 0, which I wrote as x^2 - 6x + 5 = 0. So (x - 1)(x - 5) = 0. "
              "Final answer: the points are (1, 0) and (5, 4).")
    found = " ".join(mathcheck.answer_problems(question, answer))
    assert "added wrongly" in found and "$(1, 0)$ does not fit" in found
    assert mathcheck.collect_problems("$x^2 - 6x + 6 + 1 = 0$ so $x^2 - 6x + 7 = 0$") == []
    right = "Solve the simultaneous equations $2x + y = 7$ and $x - y = 2$."
    assert mathcheck.answer_problems(right, "Adding gives 3x = 9. Final answer: the point (3, 1).") == []
    assert mathcheck.point_problems(right, "Final answer: the point (3, 2).")


def test_a_junit_test_that_cannot_run():
    whole = ("import org.junit.jupiter.api.Test;\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n"
             "class FeeTest {\n    @Test\n    void fee() {\n        assertEquals(10, new Fee().of(1));\n    }\n}")
    assert mathcheck.code_problems(whole) == []
    assert "never imports it" in mathcheck.code_problems(whole.replace("import org.junit.jupiter.api.Test;\n", ""))[0]["message"]
    assert "never runs it" in mathcheck.code_problems(whole.replace("    @Test\n", ""))[0]["message"]
    assert mathcheck.code_problems(whole.replace("api.Test;", "api.*;")) == []
    assert mathcheck.code_problems("@Test\nvoid fee() { assertEquals(10, fee(1)); }") == []


def test_the_definition_of_a_logarithm():
    assert "should be $b^c = a$" in mathcheck.describe(mathcheck.log_problems(r"$\log_b(a) = c \iff b^c = c$"))[0]
    for right in (r"$\log_b(a) = c \iff b^c = a$", r"$\log_b A = c \iff b^c = A$", r"$\log_b(y) = x \iff b^x = y$"):
        assert mathcheck.log_problems(right) == []


def test_an_amount_scaled_by_the_wrong_power():
    question = "Daily profit $P$ (in hundreds of dollars) from advertising spend $x$ (in thousands of dollars) is $P = -2x^2 + 16x - 24$. Find the maximum profit in dollars."
    working = "So x = 4, which is $4,000. $P = -2(4)^2 + 16(4) - 24 = 64 - 32 - 24 = 8$. "
    assert "8 x 100 = 800 dollars" in mathcheck.scale_problems(question, working + "The maximum profit is 8 x $1,000 = $8,000.")[0]["message"]
    assert mathcheck.scale_problems(question, working + "The maximum profit is 8 x $100 = $800.") == []
    assert mathcheck.scale_problems(question, working + "The maximum profit is 8 hundred dollars.") == []


def test_a_derivative_of_any_function_name():
    import mathcheck
    ask = r"Find the exact first derivative $p'(x)$ of the function $p(x) = (2x^2 + 1)e^{4x}$ using the product rule."
    wrong = "Product rule: p'(x) = 4x e^(4x) + (2x^2 + 1)(4e^(4x)). Factor out e^(4x): p'(x) = e^(4x)(8x^2 + 4x + 1)."
    assert any("not the derivative" in p for p in mathcheck.answer_problems(ask, wrong))
    assert mathcheck.answer_problems(ask, wrong.replace("4x + 1)", "4x + 4)")) == []


def test_an_expansion_put_in_words():
    import mathcheck
    said = r"you would get $(3x^2 - 1)(1) - (6x)(x - 2)$, which expands to $-3x^2 + 12x %s 1$."
    assert mathcheck.said_problems(said % "+") and mathcheck.arithmetic_problems(said % "+")
    assert mathcheck.said_problems(said % "-") == []


def test_decay_does_not_speed_up():
    import mathcheck
    ask = "Summarise the three relationships."
    assert mathcheck.answer_problems(ask, "Exponential: the graph grows or decays faster and faster.")
    assert mathcheck.answer_problems(ask, "It grows faster and faster, or decays more and more slowly.") == []
    assert mathcheck.answer_problems(ask, "It grows or decays faster and faster (or more and more slowly).") == []


def test_a_quiz_answer_with_a_wrong_step_to_the_right_root():
    quiz = "## Hei Mahi\n1. Solve the linear equation $2x - 5 = 9$.\n\n## Hei Mahi answers\n1. $x = 7$: adding $5$ to both sides gives $2x = %s$, and dividing by $2$ gives $x = 7$.\n"
    assert "2x = 18" in mathcheck.quiz_problems(quiz % 18)[0]["message"]
    assert mathcheck.quiz_problems(quiz % 14) == []
    assert mathcheck.quiz_problems((quiz % 14).replace("$x = 7$: adding", "$x = 2$: adding"))


def test_sums_said_in_words_are_read_whole():
    for right in ("4x^{1/3} gives 4 times 1/3 = 4/3, and", "so 3 times 1/8 = 3/8.", "6 times 16 = 96", "1/3 of 4/5 = 4/15", "half of 3/4 = 3/8",
                  "12 divided by 5 = 2.4", "9 times (-2) = -18", "7 minus 10 = -3", "20 plus 1/2 = 20.5"):
        assert arithmetic_problems(right) == [], right
    for wrong in ("4 times 1/3 = 5/3", "9 times (-2) = 18", "7 minus 10 = 3", "the value of 3 + 4 = 8"):
        assert arithmetic_problems(wrong), wrong


def test_a_root_that_is_not_the_whole_number_said():
    for wrong in (r"giving $\frac{1}{16^{1/5}} = \frac{1}{2}$.", r"$\frac{1}{16^{\frac{1}{5}}} = \frac{1}{2}$", r"$16^{1/5} = 2$", r"$16^{0.2} = 2$"):
        assert arithmetic_problems(wrong), wrong
    for right in (r"$\frac{1}{16^{1/4}} = \frac{1}{2}$", r"$32^{\frac{1}{5}} = 2$", r"$16^{0.2} \approx 1.74$", r"$16^{0.2} = 1.74$", r"$2^{5.3219} = 40$", r"$8^{\frac{2}{3}} = 4$", r"$\frac{1}{4^{\frac{3}{2}}} = \frac{1}{8}$"):
        assert arithmetic_problems(right) == [], right
