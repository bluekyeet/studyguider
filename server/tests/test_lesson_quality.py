import json

import pytest

from lesson_quality import review_and_revise, repeat_issues, collapse_citations, collapse_general_knowledge, GENERAL_NOTE, contamination_issues, practice_issues, draft_text_issues, formula_issues, grade_label_issues, strip_grade_tags, strip_contamination, strip_heading_numbers, teaching_depth_issues, teaching_structure_issues


def practice_sections(count=3):
    return "\n".join(f"### Your Turn {i}\nExplain what frequency measures." for i in range(1, count)) + \
        f"\n### Your Turn {count}\nWithout looking back, write the key ideas of this lesson."


# A programming Your Turn that gives code to trace.
TRACE = "Trace this program:\n```c\nint z = 1;\n```"


def synthetic_lesson(explanation="Frequency is the number of cycles per second."):
    return "# Learning goal\nExplain frequency.\n## Explanation\n" + explanation + "\n## Worked example\nEight cycles in twenty seconds means 0.4 cycles per second.\n" + practice_sections()


@pytest.mark.parametrize("count", [3, 4, 5])
def test_practice_page_structure(count):
    assert not teaching_structure_issues("# Learning goal\nUnderstand waves.\n" + practice_sections(count))


@pytest.mark.parametrize("text", [
    "Draft", practice_sections(2), practice_sections(6),
    practice_sections().replace("### Your Turn 2", "## Your Turn 2"),
    practice_sections().replace("### Your Turn 2", "### Your Turn 1"),
    practice_sections().replace("### Your Turn 2", "### Your Turn 4"),
    practice_sections().replace("### Your Turn 2", "### Your Turn 2: Waves"),
    practice_sections().replace("### Your Turn 2\nExplain what frequency measures.", "### Your Turn 2\n---"),
    practice_sections().replace("### Your Turn 2\n", "### Your Turn 2\n## Other section\n"),
    "```markdown\n" + practice_sections() + "\n```",
    "~~~~markdown\n" + practice_sections() + "\n~~~~",
    practice_sections().replace("###", "####"),
])
def test_malformed_practice_page_structure(text):
    assert teaching_structure_issues(text)


def test_worked_example_headed_as_a_your_turn_is_moved_up():
    text = practice_sections().replace("### Your Turn 1\n", "### Your Turn 1 Worked Example\nSolve it.\n### Your Turn 1\n")
    assert teaching_structure_issues(text) == [
        "Rename '### Your Turn 1 Worked Example' and every heading like it to '### Worked Example N: <skill>' and move them up "
        "with the other worked examples, before Common mistakes; a heading starting 'Your Turn' is a practice page."]


def test_structural_check_does_not_claim_semantic_validation():
    # Intentional ceiling: meaning/solutions still require independent review.
    assert not teaching_structure_issues(practice_sections().replace("Explain what frequency measures.", "Answer: 42."))


def test_code_fence_does_not_supply_a_question_body():
    text = practice_sections().replace("### Your Turn 2\nExplain what frequency measures.",
                                      "### Your Turn 2\n```\nNot a question\n``` ")
    assert any("empty" in issue for issue in teaching_structure_issues(text))


def test_rejected_lesson_is_rewritten_then_rechecked():
    corrected = synthetic_lesson()
    replies = iter([json.dumps({"pass": False, "issues": ["Wrong unit"]}), corrected, json.dumps({"pass": True, "issues": []})])
    calls = []
    def reply(model, messages, task):
        calls.append(task)
        return next(replies)
    lesson, review, status = review_and_revise(synthetic_lesson("Frequency is measured in metres."), {}, reply)
    assert lesson == corrected and status == "passed"
    assert calls == ["lesson-review", "lesson-revise", "lesson-review"]


@pytest.mark.parametrize("draft", [
    "Draft", synthetic_lesson().replace("### Your Turn 2", "## Your Turn 2"),
    synthetic_lesson().replace("### Your Turn 2\nExplain what frequency measures.", "### Your Turn 2\n"),
])
def test_structure_failure_overrides_approval_and_stays_flagged(draft):
    calls = []

    def reply(model, messages, task):
        calls.append(task)
        return '{"pass":true,"issues":[]}' if task == "lesson-review" else draft

    lesson, review, status = review_and_revise(draft, {}, reply)
    assert lesson == draft and status == "flagged"
    assert json.loads(review)["pass"] is False
    assert all(issue in json.loads(review)["issues"] for issue in teaching_structure_issues(draft))
    assert calls == ["lesson-review", "lesson-revise", "lesson-review", "lesson-revise", "lesson-review"]


def test_structure_failure_can_be_rewritten_and_promoted():
    corrected = synthetic_lesson()

    def reply(model, messages, task):
        if task == "lesson-review":
            return '{"pass":true,"issues":[]}'
        assert "3–5 Your Turn sections" in messages[-1]["content"]
        return corrected

    lesson, review, status = review_and_revise("Draft", {}, reply)
    assert (lesson, json.loads(review), status) == (corrected, {"pass": True, "issues": []}, "passed")


HEI_MAHI = "## Learning goal\nMultiply small numbers.\n## Hei Mahi\n1. What is 3 times 4?\n## Hei Mahi answers\n1. 12.\n"


def test_thin_or_example_free_teaching_is_asked_to_expand():
    assert len(teaching_depth_issues(HEI_MAHI + synthetic_lesson())) == 1
    no_example = HEI_MAHI + "## Explanation\nSolve $2x = 6$.\n" + "word " * 1000 + "\n" + practice_sections()
    assert any("Worked Example" in issue for issue in teaching_depth_issues(no_example))
    inline_code = HEI_MAHI + "## Explanation\nCall `assert(x > 0)`.\n" + "word " * 1000 + "\n" + practice_sections()
    assert any("Worked Example" in issue for issue in teaching_depth_issues(inline_code))
    output_only = (HEI_MAHI + "## Explanation\nCall `assert(x > 0)`.\n### Worked Example 1\n```text\nrun 6 times\n```\n"
                   "### Worked Example 2\n```text\nrun 5 times\n```\n" + "word " * 1000 + "\n" + practice_sections())
    assert any("fenced block" in issue for issue in teaching_depth_issues(output_only))
    assert not teaching_depth_issues(output_only.replace("```text", "```c\nint main(void) { assert(x > 0); }\n```\nIt stops with `Assertion failed: x > 0`.\n```text")
                                     .replace("Explain what frequency measures.", TRACE))
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1: Solving\n$2x = 6$ so $x = 3$.\n"
            "### Worked Example 2: Negatives\n$-2x = 6$ so $x = -3$.\n" + practice_sections())
    assert not teaching_depth_issues(full)
    # One worked example is not enough for a lesson with methods; a missing Hei Mahi is asked for.
    one = full.replace("### Worked Example 2: Negatives", "Also,")
    assert any("one more" in issue for issue in teaching_depth_issues(one))
    assert any("Hei Mahi" in issue for issue in teaching_depth_issues(full.replace(HEI_MAHI, "")))
    assert any("Learning goal" in issue for issue in teaching_depth_issues(full.replace("## Learning goal\nMultiply small numbers.\n", "")))
    assert not teaching_depth_issues(full.replace("## Learning goal", "## 1) Learning Goals"))
    # Round 21's day 4 mechanics went from the Hei Mahi answers straight into Worked Example 1.
    untaught = full.replace("## Explanation\n", "")
    assert [issue for issue in teaching_depth_issues(untaught) if "own heading" in issue]
    # Words in the practice sections do not count as teaching.
    assert teaching_depth_issues("## Explanation\nShort.\n### Your Turn 1\n" + "word " * 1000)


def test_lesson_recap_gives_the_next_lesson_its_headings_and_summary():
    from lessons import lesson_recap
    recap = lesson_recap(HEI_MAHI + "## Factorising\nText.\n### Your Turn 1\nQ.\n## Summary\nFactor pairs add to b.")
    assert recap.startswith("Sections: Factorising; Summary") and recap.endswith("Factor pairs add to b.")
    assert "Hei Mahi" not in recap and "Your Turn" not in recap


def test_hei_mahi_answers_do_not_point_at_other_lessons():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\n$x = 3$.\n### Worked Example 2\n$x = 4$.\n"
            + practice_sections())
    assert not teaching_depth_issues(full)
    assert any("Hei Mahi answers" in issue for issue in teaching_depth_issues(full.replace("1. 12.", "1. 12, as in the previous lesson.")))
    # Round 7 pointed at outline sections the lesson did not have.
    assert teaching_depth_issues(full.replace("1. 12.", "1. 12: taught in the Expanding Brackets section."))
    assert not teaching_depth_issues(full.replace("1. 12.", "1. 12: three groups of four make twelve."))


def test_each_your_turn_has_a_worked_twin():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\n$x = 3$.\n### Worked Example 2\n$x = 4$.\n"
            + practice_sections(4))
    assert any("3 needed, 2 written" in issue for issue in teaching_depth_issues(full))
    assert not teaching_depth_issues(full.replace("### Your Turn 1", "### Worked Example 3\n$x = 5$.\n### Your Turn 1"))


def test_a_worked_example_repeated_or_left_unsolved_is_sent_back():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1: Ball\n$h = -5t^2 + 20t$ peaks at 20 m.\n"
            "### Worked Example 2: Stone\nFor $h = -5t^2 + 20t$, solve for $t$ when $h = 0$.\nFinal answer: $t = 4$ s.\n"
            + practice_sections())
    assert any("works $h=-5t^2+20t$ again" in issue for issue in teaching_depth_issues(full))
    fresh = full.replace("For $h = -5t^2 + 20t$", "For $h = -5t^2 + 30t$")
    assert not teaching_depth_issues(fresh)
    # Round 20 found k and never reached x.
    assert any("solve for $t$" in issue for issue in teaching_depth_issues(fresh.replace("$t = 4$ s", "it simplifies when $k = 3$")))
    # A step that says "solve for" is working, not the question, and a step two examples share is not a repeat.
    stepped = full.replace("peaks at 20 m.", "peaks at 20 m.\nStep 1: Solve for $t$ in $h = -5t^2 + 30t$.\nFinal answer: 45 m.")
    assert not teaching_depth_issues(stepped.replace("For $h = -5t^2 + 20t$", "For $h = -5t^2 + 30t$"))


def test_an_assert_is_shown_in_a_program_that_runs():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\n```c\nassert(x > 0);\n```\n"
            "It stops with `Assertion failed: x > 0`.\n### Worked Example 2\n```c\nint y = 4;\n```\n" + practice_sections().replace("Explain what frequency measures.", TRACE))
    assert any("complete program" in issue for issue in teaching_depth_issues(full))
    runnable = full.replace("assert(x > 0);", "#include <assert.h>\nint main(void) { int x = 0; assert(x > 0); }")
    assert not teaching_depth_issues(runnable)
    assert not teaching_depth_issues(full.replace("```c", "```python"))


def test_programming_examples_show_code_and_lessons_skip_marking_vocabulary():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\n```python\nprint(1)\n```\n"
            "### Worked Example 2\nThe loop stops one short.\n" + practice_sections(3))
    assert any("'Worked Example 2'" in issue for issue in teaching_depth_issues(full))
    fixed = full.replace("stops one short.", "stops one short.\n```python\nfor i in range(3):\n    print(i)\n```")
    assert any("trace, fix or extend" in issue for issue in teaching_depth_issues(fixed))
    assert not teaching_depth_issues(fixed.replace("Explain what frequency measures.", "Trace:\n```python\nprint(2)\n```"))
    meta = full.replace("### Worked Example 2", "## Relational Thinking\nLink ideas.\n### Worked Example 2")
    assert any("'Relational Thinking'" in issue for issue in teaching_depth_issues(meta))
    depth = full.replace("### Your Turn 1\n", "### Your Turn 1\nExplain at an intermediate depth.\n")
    assert any("'intermediate depth'" in issue for issue in teaching_depth_issues(depth))


def test_a_program_from_an_earlier_lesson_or_the_worked_example_is_sent_back():
    loop = "```cpp\n#include <iostream>\nint main() {\n    int count = {n};\n    for (int i = 0; i <= count; i++) {\n        std::cout << \"run \" << i << \"\\n\";\n    }\n}\n```\n"
    test = "```cpp\n#include <cassert>\nint add(int a, int b) { return a + b; }\nint main() {\n    assert(add(2, 3) == 5);\n    return 0;\n}\n```\n"
    today = (HEI_MAHI + "## Explanation\nLoops.\n### Worked Example 1\n" + test + "### Your Turn 1\nFix this loop:\n"
             + loop.replace("{n}", "4").replace("count", "limit") + "### Your Turn 2\nWithout looking back, write the key ideas.\n")
    yesterday = "### Your Turn 1\nFix this loop:\n" + loop.replace("{n}", "3") + "```text\nrun 0\n```\n"
    assert any(i.startswith("The program in Your Turn 1 is an earlier lesson's") for i in repeat_issues(today, [yesterday]))
    assert [i[:42] for i in repeat_issues(today, [test])] == ["The program in Worked Example 1 is an earl"]
    assert not any("program" in i for i in practice_issues(today))
    copied = today.replace("### Your Turn 2\n", "### Your Turn 2\n" + test + "### Your Turn 3\n", 1)
    assert any(i.startswith("Your Turn 2's program is a worked example's") for i in practice_issues(copied))
    # Round 20: every copy is named, and so is one asked for in words by the worked example's call.
    both = copied.replace("### Your Turn 1\nFix this loop:\n", "### Your Turn 1\nWrite `add`, then call `add(2, 3)` in main.\n", 1)
    assert sum(i.endswith("for the learner to work on.") for i in practice_issues(both)) == 2
    assert not any("program" in i for i in practice_issues(both.replace("`add(2, 3)`", "`add(7, 1)`").replace(test, "Explain it.\n")))


def test_outputs_match_code_and_your_turns_do_not_copy_examples():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\nSolve $2x^2 - 7x + 3 = 0$ using $v = u + at$.\n"
            "### Worked Example 2\nSolve $x + 4 = 9$.\n" + practice_sections(3))
    assert not teaching_depth_issues(full)
    assert not practice_issues(full)
    assert not practice_issues(full.replace("Explain what frequency", "Use $v = u + at$ to explain what frequency"))
    copied = full.replace("### Your Turn 2\n", "### Your Turn 2\nSolve $2x^2 - 7x + 3 = 0$.\n")
    assert any("Your Turn 2 repeats a worked example's $2x^2 - 7x + 3 = 0$" in issue for issue in practice_issues(copied))
    # An inequality is a problem too, and a cubic with only its constant changed is worked the same way.
    inequality = full.replace("Solve $x + 4 = 9$.", "Solve $2x^2 - 7x + 5 < 0$.").replace(
        "### Your Turn 2\n", "### Your Turn 2\nSolve $2x^2 - 7x + 5 < 0$.\n")
    assert any("Your Turn 2 repeats" in issue for issue in practice_issues(inequality))
    cubic = full.replace("Solve $x + 4 = 9$.", "Classify $f(x) = x^3 - 3x^2 - 9x + 1$.")
    assert any("Your Turn 2 repeats" in issue for issue in practice_issues(
        cubic.replace("### Your Turn 2\n", "### Your Turn 2\nClassify $f(x) = x^3 - 3x^2 - 9x + 5$.\n")))
    assert not practice_issues(cubic.replace("### Your Turn 2\n", "### Your Turn 2\nClassify $f(x) = x^3 - 6x^2 + 9x + 5$.\n"))
    assert not practice_issues(full.replace("### Your Turn 2\n", "### Your Turn 2\nSolve $x + 4 = 7$.\n"))
    energy = full.replace("Solve $x + 4 = 9$.", "Make $v$ the subject of $E = \\frac{1}{2}mv^2$.").replace(
        "### Your Turn 2\n", "### Your Turn 2\nMake $m$ the subject of $E = \\frac{1}{2}mv^2$.\n")
    assert not practice_issues(energy)
    # Short maths such as money, $\$90$, still pairs its dollars up rightly; a list of values is not a problem.
    money = full.replace("Solve $x + 4 = 9$.", "Club A charges $\\$90$ plus $\\$15$ a week ($y = 15x + 90$).").replace(
        "### Your Turn 2\n", "### Your Turn 2\nClub A charges $\\$90$ plus $\\$15$ a week ($y = 15x + 90$).\n")
    assert any("Your Turn 2 repeats a worked example's $y = 15x + 90$" in issue for issue in practice_issues(money))
    listed = full.replace("Solve $x + 4 = 9$.", "Use $t = 0, 1, 2, 3$.").replace("### Your Turn 2\n", "### Your Turn 2\nUse $t = 0, 1, 2, 3$.\n")
    assert not practice_issues(listed)
    # A problem in the same words is a copy even when its maths has one number; another ratio is new practice.
    rect = "A rectangle is inscribed in a semicircle of radius $r$ so that its length is three times its width ($L = 3W$). Find its area.\n"
    restated = lambda turn: full.replace("Solve $x + 4 = 9$.\n", rect + "* Step 1: Use Pythagoras.\n").replace(
        "### Your Turn 2\n", "### Your Turn 2\n" + turn)
    assert any("Your Turn 2 sets a worked example's problem again" in issue
               for issue in practice_issues(restated(rect.replace(" in ", " inside "))))
    assert not practice_issues(restated(rect.replace("three", "four").replace("3W", "4W")))
    # The same parabola and points in other words is a copy too; the general quadratic, shared, is not.
    parabola = "Find $a$ and $c$ for $y = ax^2 - 4x + c$ through $(1, 1)$ and $(3, 5)$, using $y = ax^2 + bx + c$.\n"
    same = full.replace("Solve $x + 4 = 9$.\n", parabola).replace("### Your Turn 2\n", "### Your Turn 2\nA parabola "
        "$y = ax^2 - 4x + c$ passes through $(1, 1)$ and $(3, 5)$. Find its equation.\n")
    assert any("Your Turn 2 sets a worked example's problem again ($(1,1)$, $(3,5)$, $y=ax^2-4x+c$)" in issue
               for issue in practice_issues(same))
    assert not practice_issues(same.replace("$(3, 5)$. Find", "$(2, 7)$. Find").replace("- 4x", "+ 6x", 2)
                               .replace("$y = ax^2 + 6x + c$ through", "$y = ax^2 - 4x + c$ through"))
    # A worked example's problem, a general formula rearranged for one letter, set again with more asked of it.
    volume = full.replace("Solve $x + 4 = 9$.\n", "To rearrange, isolate the square first.\n* **Problem**: Rearrange "
        "the formula $V = \\pi r^2 h$ to make $r$ the subject, where $V$ is volume.\n")
    assert any("Your Turn 2 sets a worked example's problem again in the same words" in issue for issue in practice_issues(
        volume.replace("### Your Turn 2\n", "### Your Turn 2\nRearrange the formula $V = \\pi r^2 h$ to make $r$ the "
                       "subject, showing each step and why the $\\pm$ sign is needed.\n")))
    assert not practice_issues(volume.replace("### Your Turn 2\n", "### Your Turn 2\nRearrange the formula "
                                              "$S = 4\\pi r^2$ to make $r$ the subject.\n"))
    inside =full.replace("### Your Turn 2\n", "### Your Turn 2\n**Worked Example for Your Turn 2:**\nSolve $x + 1 = 2$.\n")
    assert any("Your Turn 2 contains a worked example" in issue for issue in practice_issues(inside))
    template = full.replace("### Your Turn 1\n", "### Worked Example for Your Turn 1\nStep 1: add.\n### Your Turn 1\n", 1)
    assert any("'Worked Example for Your Turn 1' gives" in issue for issue in practice_issues(template))
    question = "A shop sells pens for three dollars each and books for eight dollars each; find what five pens and two books cost.\n"
    twice = full.replace("### Your Turn 1\n", "### Your Turn 1\n" + question, 1).replace("### Your Turn 2\n", "### Your Turn 2\n" + question, 1)
    assert any("Your Turn 2 is Your Turn 1 again" in issue for issue in practice_issues(twice))
    assert not any("again;" in issue for issue in practice_issues(full))
    # Every repeat is named, not only the first pair.
    thrice = full.replace("### Your Turn 3\n", "### Your Turn 3\n" + question + "### Your Turn 4\n" + question
                          + "### Your Turn 5\n").replace("### Your Turn 1\n", "### Your Turn 1\n" + question, 1)
    assert [i for i in practice_issues(thrice) if "again;" in i] == [
        "Your Turn 3 is Your Turn 1 again; set a different problem that practises another part of the lesson.",
        "Your Turn 4 is Your Turn 1 again; set a different problem that practises another part of the lesson."]
    # A problem an earlier lesson worked or set is sent back; a general formula is meant to be reused.
    yesterday = "### Your Turn 3\nSolve $2x^2 - 7x + 3 = 0$ and use $v = u + at$.\n"
    assert any("$2x^2-7x+3=0$ in Worked Example 1 was" in issue for issue in repeat_issues(full, [yesterday]))
    assert not repeat_issues(full, ["### Worked Example 1\nSolve $x^2 + 9x + 20 = 0$ using $v = u + at$.\n"])
    assert not repeat_issues(full)
    # The Hei Mahi is checked too.
    hei = full.replace("What is 3 times 4?", "Solve $y^2 - 5y + 6 = 0$.")
    assert any("$y^2-5y+6=0$ in Hei Mahi was" in issue for issue in repeat_issues(hei, ["### Your Turn 2\nSolve $y^2 - 5y + 6 = 0$.\n"]))
    asked = full.replace("What is 3 times 4?", "What is debug code used for?")
    assert any('"what is debug code used for"' in issue for issue in repeat_issues(asked, [asked]))
    assert not any("Hei Mahi question" in issue for issue in repeat_issues(asked, [asked.replace("debug code", "a unit test")]))
    # The same kinds of problem with new numbers teach nothing new; one revisited case is allowed.
    day1 = "### Worked Example 1\nSolve $x^2 + 7x + 10 = 0$.\n### Worked Example 2\nSolve $3x + 4 = 19$.\n"
    day2 = "### Worked Example 1\nSolve $x^2 + 9x + 20 = 0$.\n### Your Turn 1\nSolve $5x + 7 = 22$.\n"
    assert any("Worked Example 1 ($x^2+9x+20=0$, like $x^2+7x+10=0$)" in i for i in repeat_issues(day2, [day1]))
    assert not repeat_issues(day2.replace("5x + 7", "5x - 7"), [day1])
    # A step of the working is not a problem.
    step = "### Worked Example 1\nSo $x - 3 = 0 \\implies x = 3$.\n"
    assert not repeat_issues(step, [step])
    sum_ = step.replace("x - 3 = 0 \\implies x = 3", "4x - 3 = 0 \\implies x = 3")
    assert repeat_issues(sum_, [sum_])
    # An ask about the newest lesson's Your Turn may bring its case back, one case for each ask.
    day3 = "### Your Turn 1\nSolve $x^2 + 7x + 10 = 0$.\n### Your Turn 2\nSolve $3x + 4 = 19$.\n"
    assert repeat_issues(day2, [day3, day1])
    assert not repeat_issues(day2, [day3, day1], ["How do I factorise when c is not 10?"])
    assert repeat_issues(day2, [day1, day3], ["How do I factorise when c is not 10?"])
    both = day2 + "### Your Turn 2\nSolve $x^2 + 5x + 6 = 0$.\n### Your Turn 3\nSolve $2x + 1 = 9$.\n"
    assert repeat_issues(both, [day3], ["How do I factorise when c is not 10?"])
    assert not repeat_issues(both, [day3], ["How do I factorise?", "Why subtract 4 first?"])
    assert not repeat_issues(day2, [], ["How do I factorise?"])
    # A given measurement is data, not a case, and a unit is not a variable.
    masses = ("### Worked Example 1\nA cart of mass $m = 2.45\\,\\text{kg}$ moves.\n"
              "### Your Turn 1\nA bob of mass $12.5\\,\\text{kg}$ swings.\n")
    assert not repeat_issues(masses, [masses.replace("2.45", "0.120").replace("12.5", "3.50")])
    speeds = ("### Worked Example 1\nA car moves at $v = 1.42\\,\\text{ms}^{-1}$.\n"
              "### Your Turn 1\nA cart moves at $v = 10.5\\,\\text{m}\\,\\text{s}^{-1}$.\n")
    assert not repeat_issues(speeds, [speeds.replace("1.42", "1.566").replace("10.5", "9.50")])
    # A course taught in one language keeps to it.
    c_day = "### Worked Example 1\n```c\nprintf(\"%d\", 1);\n```\n"
    java_day = "### Worked Example 1\n```java\nSystem.out.println(1);\n```\n"
    assert any("taught this course in C," in issue for issue in repeat_issues(java_day, [c_day]))
    assert not any("taught this course" in issue for issue in repeat_issues(c_day, [c_day]))
    assert not any("taught this course" in issue for issue in repeat_issues(java_day, [c_day, java_day]))
    assumed = full.replace("## Explanation\n", "## Explanation\nThis lesson assumes you already know loops.\n")
    assert any("builds on" in issue for issue in teaching_depth_issues(assumed))
    headings = "This lesson builds on Sections: Worked Example 1: Loops, recapped below.\n" + full
    assert any("not as section" in issue for issue in teaching_depth_issues(headings))
    recap = "This lesson builds on loops and printing values, recapped below.\n- A loop repeats its body, printing each value it reaches.\n"
    assert not teaching_depth_issues(recap + full)
    # "Recapped below" with no recap after it, as in round 20's algebra lesson.
    assert any("no recap follows" in issue for issue in teaching_depth_issues(recap.split("\n")[0] + "\n" + full))
    proves = full.replace("## Explanation\n", "## Explanation\nIf the graph is linear, it proves that the frequency remains constant.\n")
    assert any("frequency is constant" in issue for issue in teaching_depth_issues(proves))
    silent = full.replace("Solve $x + 4 = 9$.", "```cpp\nfor (int i = 0; i < 3; i++) {\n    // runs\n}\n```\nOutput:\n```text\nrun 1\n```")
    assert any("exactly what the code" in issue for issue in teaching_depth_issues(silent))
    printed = silent.replace("// runs", 'std::cout << "run " << i;')
    assert not any("exactly what the code" in issue for issue in teaching_depth_issues(printed))
    mixed = printed.replace("### Worked Example 2", "```java\nassert x > 0;\n```\n### Worked Example 2")
    assert any("mix cpp, java" in issue for issue in teaching_depth_issues(mixed))
    assert not any("mix" in issue for issue in teaching_depth_issues(printed.replace("```cpp", "```c++")))


def test_grade_labels_are_stripped_or_flagged_after_the_learning_goal():
    assert strip_grade_tags("Explain why (Merit/Excellence).\nFind x [Achieved].") == "Explain why.\nFind x."
    goal = "# Learning goal\nWork towards Merit in 91027.\n" + HEI_MAHI
    assert not grade_label_issues(goal + "## Explanation\nAn excellent answer links cause and effect.")
    assert grade_label_issues(goal + "### Worked Example 3: Model Answer for Excellence\nText.")


def test_your_turn_without_a_worked_example_is_sent_back():
    calls = []

    def reply(model, messages, task):
        calls.append(task)
        if task == "lesson-review":
            return ('{"pass":true,"issues":[],"coverage":[{"your_turn":1,"worked_example":"Worked Example 1","steps_not_shown":[]},'
                    '{"your_turn":2,"worked_example":null},{"your_turn":3,"worked_example":"Worked Example 2",'
                    '"steps_not_shown":"finding the split"}]}' if len(calls) == 1 else '{"pass":true,"issues":[]}')
        issues = [i for i in json.loads(messages[-1]["content"])["issues"] if i.startswith("Your Turn")]
        assert [i[:39] for i in issues] == ["Your Turn 2 needs steps no worked examp", "Your Turn 3 needs steps no worked examp"]
        assert "(finding the split)" in issues[1]
        return synthetic_lesson()

    lesson, review, status = review_and_revise(synthetic_lesson(), {}, reply)
    assert status == "passed" and calls == ["lesson-review", "lesson-revise", "lesson-review"]


def test_a_rewrite_that_cuts_the_teaching_is_sent_back_once():
    calls = []
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\nx is 3.\n### Worked Example 2\nx is 4.\n"
            + practice_sections(3))

    def reply(model, messages, task):
        calls.append(task)
        if task == "lesson-review":
            return '{"pass":true,"issues":[]}' if len(calls) > 1 else '{"pass":false,"issues":["Fix a fact."]}'
        if len(calls) == 4:
            assert any("2 worked examples" in issue for issue in json.loads(messages[-1]["content"])["issues"])
        return full.replace("### Worked Example 2", "Also,")

    lesson, review, status = review_and_revise(full, {}, reply)
    assert calls == ["lesson-review", "lesson-revise"] * 2 + ["lesson-review"] and status == "passed"


def test_beginner_blockers_are_sent_back_on_the_first_two_reviews_only():
    calls = []

    def reply(model, messages, task):
        calls.append(task)
        if task == "lesson-review":
            return '{"pass":true,"issues":[],"beginner_blockers":["\'zero-product rule\' is never explained"]}'
        issues = json.loads(messages[-1]["content"])["issues"]
        assert "A beginner would get stuck here; explain it in the lesson: 'zero-product rule' is never explained" in issues
        return synthetic_lesson()

    lesson, review, status = review_and_revise(synthetic_lesson(), {}, reply)
    assert status == "passed" and calls == ["lesson-review", "lesson-revise"] * 2 + ["lesson-review"]


def test_untaught_goal_skills_are_sent_back_on_the_first_two_reviews_only():
    calls = []

    def reply(model, messages, task):
        calls.append(task)
        if task == "lesson-review":
            return '{"pass":true,"issues":[],"untaught":["solving linear equations"]}'
        issues = json.loads(messages[-1]["content"])["issues"]
        assert any(issue.endswith("take it out: solving linear equations") for issue in issues)
        return synthetic_lesson()

    lesson, review, status = review_and_revise(synthetic_lesson(), {}, reply)
    assert status == "passed" and calls == ["lesson-review", "lesson-revise"] * 2 + ["lesson-review"]


def test_doubled_heading_marks_are_tidied():
    assert strip_contamination("### ### Worked Example 1\n## # Summary\n#hashtag") == "### Worked Example 1\n## Summary\n#hashtag"
    assert strip_contamination("Step 2: ___\\n* Check: $x \\neq 1$\n```c\nprintf(\"\\n\");\n```") == \
        "Step 2: ___\n* Check: $x \\neq 1$\n```c\nprintf(\"\\n\");\n```"


def test_repeated_citations_keep_the_last_in_each_section():
    a, b = "[11111111-2222-3333-4444-555555555555, p. 1]", "(aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee)"
    text = f"## One\nFirst {a}. Second {a}. Third {b}.\n```c\nx = 1; {a}\n```\nLast {a}.\n## Two\nOnly {a}."
    assert collapse_citations(text) == f"## One\nFirst. Second. Third {b}.\n```c\nx = 1; {a}\n```\nLast {a}.\n## Two\nOnly {a}."


def test_asserts_show_a_failure_and_named_test_frameworks_are_shown():
    program = "```cpp\n#include <cassert>\nint main() { assert(1 + 1 == 2); }\n```\n"
    issues = teaching_depth_issues("## Asserts\nJUnit is used in Java.\n" + program)
    assert any(i.startswith("Show what a failing assert") for i in issues)
    assert any(i.startswith("The lesson names JUnit") for i in issues)
    issues = teaching_depth_issues("## Asserts\n" + program + "It prints `Assertion failed: (1 + 1 == 3)`.\n")
    assert not any("assert" in i or "names" in i for i in issues)


def test_citations_wrapped_in_round_brackets_are_unwrapped():
    a, c = "[11111111-2222-3333-4444-555555555555, p. 1]", "[99999999-2222-3333-4444-555555555555, p. 2]"
    assert collapse_citations(f"## One\nFirst ({a}; {c}). Then ({a}).") == f"## One\nFirst {c}. Then {a}."


@pytest.mark.parametrize("text, flagged", [
    ("Its vertex is at (0,3)—wait, let's be precise: it is (0,0).", True),
    ("x = 4. Actually, that's wrong, x = 5.", True),
    ("Wait for the kettle to boil. Correction: the wrong answer was 3.", False),
    ("*(Note: A negative time does not make sense here. Let us re-examine the equations.)*\n**Corrected Step 3:**", True),
    ("Check by substituting back in: let's check x = 3.", False),
    ("Wait, let us recheck the step carefully.", True),
    ("Let us rewrite this worked example cleanly with $0, 6, 8, 6, 0$.", True),
    ("*(Note: Let us instead use values that factorise cleanly for practice.)*", True),
    ("*(Let us use $y = 2x - 2$ and $y = x^2 - 4x + 4$.)*", True),
    ("Let us use the formula $x = -\\frac{b}{2a}$ to find the line of symmetry.", False),
    ("*(Note: Alternatively, examine the second fraction's numerator first.)* Let us look at the standard NCEA form.", True),
    ("$3t(3)$ becomes $9t$ (or working from the standard evidence form), let us expand carefully: $3t + 3t - 15$.", True),
    ("*(Note: It is completely fine if you do not know the answers yet!)*", False),
    ("we reject $x = -\\sqrt{6}$ (though both roots are valid algebraically). Let us also examine the general approach.", True),
    ("$\\omega = 31.57$ (or using standard exam values, $\\omega = 31.2$).", True),
    ("starts at $10.0$, or let us examine a flywheel spinning backwards. To keep it straightforward and distinct from "
     "prior lessons, consider $\\omega_i = -40.0$.", True),
    ("Let us examine a flywheel spinning backwards.", False),
    ("rearranging to $F_R = F_c + F_g$ if we consider forces, or more accurately, $F_R + F_g = F_c$.", True),
    ("If the radius is not given directly but we solve via energy, use $\\omega = 12.1$.", True),
    ("The radius is given in centimetres, so convert it to metres first.", False),
])
def test_second_thoughts_left_in_the_text_are_flagged(text, flagged):
    assert bool(draft_text_issues(text)) is flagged



@pytest.mark.parametrize("maths, formula", [
    ("x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}", True),
    ("m=\\frac{y_2-y_1}{x_2-x_1}", True),
    ("s = ut + \\frac{1}{2}at^2", True),
    ("I = \\frac{2}{5}mr^2", True),
    ("K = \\frac{1}{2}mv^2 = \\frac{1}{2} \\times 4 \\times 9", False),
    ("v = u + at = 0 + 3 \\times 4", False),
    ("3x^2 + 5x - 2 = 0", False),
    ("y = 15x + 60", False),
    ("\\frac{15a^6}{10a^4}", False),
])
def test_a_general_formula_is_not_a_problem(maths, formula):
    from lesson_quality import _general_formula
    assert _general_formula(maths) is formula


def test_reusing_a_formula_is_not_a_repeat_or_a_copy():
    day1 = ("### Worked Example 1\nUse $m=\\frac{y_2-y_1}{x_2-x_1}$ on $(1, 2)$ and $(3, 8)$.\n"
            "### Worked Example 2\nSolve with $x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$ for $2x^2 + 5x - 3 = 0$.\n")
    day2 = ("### Worked Example 1\nWith $x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$, solve $3x^2 - 7x + 1 = 0$.\n"
            "### Your Turn 1\nUse $m=\\frac{y_2-y_1}{x_2-x_1}$ for $(-4, 5)$ and $(2, -7)$.\n"
            "### Your Turn 2\nUse $x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$ to solve $5x^2 + 2x - 6 = 0$.\n"
            "### Your Turn 3\nWrite down the key ideas.\n")
    assert repeat_issues(day2, [day1]) == []
    assert practice_issues(day2) == []


def test_putting_numbers_into_a_formula_is_not_a_repeat():
    day1 = "### Worked Example 1\nFind the weight.\n$F_g = mg = 1200 \\times 9.81 = 11772\\,\\text{N}$\n"
    day2 = "### Worked Example 1\nFind the weight.\n$F_g=mg=950\\times9.81=9319.5\\,\\text{N}$\n"
    assert repeat_issues(day2, [day1]) == []
    # A letter beside a number is still a kind of problem, powers and all.
    growth = ("### Worked Example 1\nSolve $P=6\\times4^t$ when $P=96$.\n"
              "### Worked Example 2\nSolve $3x^2-5x+2=0$.\n")
    assert repeat_issues(growth, [growth.replace("6\\times", "5\\times").replace("-5x", "-7x")])


def test_the_prompts_numbering_is_removed_from_headings():
    assert strip_heading_numbers("## 1) Learning goal\nStep 1) add 3.\n### 12) Summary") == "## Learning goal\nStep 1) add 3.\n### Summary"


def test_depth_is_asked_for_once_and_never_flags_a_short_lesson():
    calls = []

    def reply(model, messages, task):
        calls.append(task)
        if task == "lesson-revise":
            assert "under 900 words" in messages[-1]["content"]
        return '{"pass":true,"issues":[]}' if task == "lesson-review" else synthetic_lesson()

    lesson, review, status = review_and_revise(synthetic_lesson(), {}, reply)
    assert status == "passed" and calls == ["lesson-review", "lesson-revise", "lesson-review"]


def test_provider_failure_preserves_draft_without_passing():
    def fail(*args, **kwargs): raise RuntimeError("Unavailable")
    assert review_and_revise("Keep my work", {}, fail) == ("Keep my work", None, "unavailable")


def test_coding_boilerplate_cannot_pass_even_if_reviewer_approves():
    bad = '```rust\n// minimalist core\n```\nskipped: [tests], add when [bugs appear].\nponytail: none.'
    assert contamination_issues(bad)
    assert not contamination_issues("Carbon atoms form covalent bonds. Calculate the charge in C.")
    def reply(model, messages, task):
        return json.dumps({"pass": True, "issues": []}) if task == "lesson-review" else bad
    lesson, review, status = review_and_revise(bad, {}, reply)
    # The boilerplate is stripped rather than kept, and what is left is not a lesson.
    assert status == "flagged" and not contamination_issues(lesson)


@pytest.mark.parametrize("text", [
    r"Frequency $f = \frac{8}{20} = 0.40\text{ Hz}$.",
    r"$$\ce{H2 + O2 -> H2O}$$ and $x_{1}^{2}$.",
    r"Escaped braces $\{x\}$; escaped dollar $\text{\$5}$.",
    "Ordinary science prose, no formulas.",
    'Code prints money: `cout << "$"` and\n```cpp\ncout << "$" << amount;\n```',
])
def test_valid_formula_structure(text):
    assert not formula_issues(text)


@pytest.mark.parametrize("text", [
    r"$\frac{8}{20$", r"$x} + {y$", "$x", "$$x$", "$ $",
    r"\(f = 0.4\)", r"\[x\]",
    # Round 20's day 4 l2algebra lined up its elimination outside any $$.
    "Align them:\n  \\begin{align*}\n  2 - a + b &= -5 \\\\\n  \\end{align*}", r"Half of $x$ is \frac{x}{2}.",
])
def test_invalid_formula_structure(text):
    assert formula_issues(text)


def test_formula_failure_overrides_reviewer_and_requests_rewrite():
    def reply(model, messages, task):
        if task == "lesson-review":
            return json.dumps({"pass": True, "issues": []})
        assert "Unbalanced braces" in messages[-1]["content"]
        return synthetic_lesson(r"Frequency $f = \frac{8}{20}$")

    lesson, review, status = review_and_revise(synthetic_lesson(r"Frequency $f = \frac{8}{20$"), {}, reply)
    assert status == "passed"
    assert not formula_issues(lesson)


def test_the_rewrite_is_told_every_problem_earlier_lessons_used(monkeypatch):
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])  # KaTeX needs node, which a test run may lack
    earlier = ["### Your Turn 1\nSolve $x^2 + 9x + 20 = 0$.\n### Worked Example 1\nSolve $x^2 + 7x + 10 = 0$.\n"]
    sent = []

    def reply(model, messages, task):
        if task == "lesson-review":
            return json.dumps({"pass": True, "issues": []})
        sent.append(json.loads(messages[-1]["content"]))
        assert "problems_already_used" in messages[0]["content"]
        # A course whose material is all taught keeps the rewrite on skills no earlier lesson worked.
        assert messages[0]["content"].endswith(" Earlier lessons already worked these: Factorising.")
        return synthetic_lesson()

    draft = synthetic_lesson().replace("### Your Turn 2\n", "### Your Turn 2\nSolve $x^2 + 9x + 20 = 0$.\n")
    lesson, review, status = review_and_revise(draft, {}, reply, earlier=earlier,
                                               beyond="Earlier lessons already worked these: Factorising.")
    assert status == "passed" and sent[0]["problems_already_used"] == ["x^2+7x+10=0", "x^2+9x+20=0"]
    assert any("in Your Turn 2 was already worked" in issue and "already used $x^2+9x+20=0$, $x^2+7x+10=0$." in issue
               for issue in sent[0]["issues"])


def test_a_lesson_that_leaves_the_learners_question_unanswered_is_sent_back(monkeypatch):
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    sent = []

    def reply(model, messages, task):
        if task == "lesson-review":
            assert "unanswered" in messages[0]["content"]
            # Round 20's day 4 reviewer read an ask's "Your Turn 2" as the new lesson's, and flagged same-method practice.
            assert "is the last lesson's, not this one's" in messages[0]["content"]
            assert "do not flag it for being like that example" in messages[0]["content"]
            unanswered = [] if sent else ["Which normal force formula is right at the top of a loop?"]
            return json.dumps({"pass": True, "issues": [], "unanswered": unanswered})
        sent.append(json.loads(messages[-1]["content"]))
        return synthetic_lesson()

    question = "Which normal force formula is right at the top of a loop?"
    lesson, review, status = review_and_revise(synthetic_lesson(), {}, reply, questions=[question])
    assert status == "passed" and sent[0]["learner_questions"] == [question]
    assert any("does not answer it" in issue and "top of a loop" in issue for issue in sent[0]["issues"])


def test_the_reviewer_checks_a_heading_against_its_section(monkeypatch):
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    prompts = []

    def reply(model, messages, task):
        prompts.append(messages[0]["content"])
        return json.dumps({"pass": True, "issues": []})

    review_and_revise(synthetic_lesson(), {}, reply)
    assert "heading that names a function, method or case its section never uses" in prompts[0]


def test_persistently_broken_formula_stays_flagged():
    broken = r"$\frac{8}{20$"

    def reply(model, messages, task):
        return json.dumps({"pass": True, "issues": []}) if task == "lesson-review" else broken

    lesson, review, status = review_and_revise(broken, {}, reply)
    assert lesson == broken and status == "flagged"
    assert "Unbalanced braces" in review


@pytest.mark.parametrize("formula", [r"$\frac{1}$", r"$\unknowncommand{x}$", r"$\sqrt[$"])
def test_katex_rejects_commands_beyond_brace_checks(formula):
    assert any("LaTeX rendering error" in issue for issue in formula_issues(formula))


def test_unavailable_formula_validator_never_passes_lesson(monkeypatch):
    def unavailable(*args, **kwargs):
        raise OSError("node unavailable")
    monkeypatch.setattr("lesson_quality.subprocess.run", unavailable)
    lesson, review, status = review_and_revise("Frequency $f=1/T$", {},
        lambda *args, **kwargs: '{"pass":true,"issues":[]}')
    assert status == "unavailable"


def test_git_boilerplate_inside_a_lesson_is_caught_and_removed():
    leaked = "## Overview\n`git status` → skipped: [no repo context provided], add when [working within a version-controlled codebase].\nAlkanes are saturated."
    assert contamination_issues(leaked)
    assert strip_contamination(leaked) == "## Overview\nAlkanes are saturated."
    assert not contamination_issues(strip_contamination(leaked))
    assert not contamination_issues("Skipped steps lose marks. Check the status of the reaction.")
    fenced = "```text\ngit status\n```"
    assert strip_contamination(fenced) == fenced


def test_a_prompt_line_copied_into_the_lesson_is_removed():
    leaked = ("1) Learning goal, tied to the outcomes or standards in learning_topic.outcomes, in plain words; teach everything "
              "it promises.\n\nThe learning goal of this lesson is to find a parabola's vertex.")
    assert strip_contamination(leaked) == "The learning goal of this lesson is to find a parabola's vertex."
    assert not contamination_issues("Learning outcomes: the learner's answers show the earlier lesson's method.")
    # The course's outcome label above a Your Turn is not part of the question.
    assert strip_contamination("### Your Turn 1\nLearning outcome: LO1\n\nExplain a unit test.") == "### Your Turn 1\n\nExplain a unit test."
    assert strip_contamination("**Learning outcomes:** LO2 and LO3\nText.") == "Text."
    assert not contamination_issues("Learning outcome: LO1 is about testing small programs.")


def test_harness_note_set_as_code_is_caught_and_removed():
    leaked = "## Overview\n`ponytail: using direct in-memory generation for the lesson output as requested by the NCEA tutoring context.`\nA force changes motion."
    assert contamination_issues(leaked)
    assert strip_contamination(leaked) == "## Overview\nA force changes motion."
    assert not contamination_issues("The ponytail: a hairstyle, not physics.")


def test_code_block_opening_the_lesson_is_removed_but_code_examples_stay():
    opened = '```python\ndef check():\n    assert 19 - 4 == 15\n```\n\n# Algebra\nSolve it.'
    assert strip_contamination(opened) == "# Algebra\nSolve it."
    example = '# Debugging\nAdd a print:\n```c\nprintf("%d", i);\n```\nIt shows i.'
    assert strip_contamination(example) == example and not contamination_issues(example)
    noted = "# Debugging\n```python\n# ponytail: static text\n```\nText."
    assert strip_contamination(noted) == "# Debugging\nText."


def test_group_heading_above_the_practice_is_dropped():
    grouped = "# Waves\n## Your Turn Questions\n" + practice_sections()
    assert strip_contamination(grouped) == "# Waves\n" + practice_sections()
    assert not teaching_structure_issues(strip_contamination(grouped))
    # A numbered section at the wrong level is still the writer's to fix.
    wrong = practice_sections().replace("### Your Turn 2", "## Your Turn 2")
    assert strip_contamination(wrong) == wrong


def test_the_prompts_explanation_chunks_label_is_not_left_as_a_heading():
    lesson = "## Hei Mahi answers\n1. 4\n## Explanation chunks\n### Prerequisite Recaps\nA loop repeats.\n"
    assert strip_contamination(lesson) == "## Hei Mahi answers\n1. 4\n### Prerequisite Recaps\nA loop repeats.\n"
    # Prose that mentions the words is kept.
    assert strip_contamination("Read it in explanation chunks.") == "Read it in explanation chunks."


def test_doubled_backslashes_in_maths_are_undone_but_not_in_code():
    escaped = "Simplify $\\\\frac{14a^4}{6a^6}$ and $$3 \\\\times 4 = 12$$.\n```cpp\nstd::cout << \"C:\\\\Users\";\n```"
    assert strip_contamination(escaped) == "Simplify $\\frac{14a^4}{6a^6}$ and $$3 \\times 4 = 12$$.\n```cpp\nstd::cout << \"C:\\\\Users\";\n```"
    # A line break before a single letter in an aligned block is LaTeX, not an escape.
    assert strip_contamination("$a = 1 \\\\ b = 2$") == "$a = 1 \\\\ b = 2$"


def test_a_literal_line_break_in_prose_is_undone_but_not_in_inline_code():
    assert strip_contamination("Done.\\n---") == "Done.\n---"
    inline = 'For example, `printf("%d\\n", i);` prints 1.'
    assert strip_contamination(inline) == inline


def test_a_line_of_only_a_full_stop_or_bold_marks_is_dropped():
    assert strip_contamination("$$x = 2$$\n.\n\n```\nok\n```\n**\nNext.") == "$$x = 2$$\n\n```\nok\n```\nNext."
    # Code keeps its lines.
    assert strip_contamination("```\n.\n```") == "```\n.\n```"


def test_the_last_your_turn_must_be_free_recall():
    ending_on_a_question = practice_sections(3).replace("Without looking back, write the key ideas of this lesson.", "Solve $x + 2 = 5$.")
    assert any("free-recall" in issue for issue in teaching_structure_issues(ending_on_a_question))
    assert not teaching_structure_issues(practice_sections(4))


def test_an_assert_failure_names_the_line_the_assert_is_on():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\nSolve $2x^2 - 7x + 3 = 0$.\n"
            "### Worked Example 2\nSolve $x + 4 = 9$.\n" + practice_sections(3))
    program = ("```c\n#include <assert.h>\n#include <stdio.h>\n\nint get_element(int index) {\n    assert(index >= 0);\n"
               "    return index;\n}\nint main(void) { return get_element(-1); }\n```\nIt prints:\n```text\n{}\n```\n")
    wrong = full.replace("Solve $x + 4 = 9$.", "```c\nint a = 1;\nprintf(\"%d\", a);\n```\nThen:\n\n"
                         + program.replace("{}", "Assertion failed: (index >= 0), file main.c, line 6"))
    assert any("line 6" in issue and "line 5" in issue for issue in teaching_depth_issues(wrong))
    right = full.replace("Solve $x + 4 = 9$.", program.replace("{}", "Assertion failed: (index >= 0), file main.c, line 5"))
    assert not any("assert failed on line" in issue for issue in teaching_depth_issues(right))
    glibc = full.replace("Solve $x + 4 = 9$.", program.replace("{}", "main: main.c:7: get_element: Assertion `index >= 0' failed."))
    assert any("line 7" in issue for issue in teaching_depth_issues(glibc))


def test_sliding_without_slipping_is_sent_back():
    full = (HEI_MAHI + "## Explanation\n" + "word " * 1000 + "\n### Worked Example 1\nSolve $2x^2 - 7x + 3 = 0$.\n"
            "### Worked Example 2\nSolve $x + 4 = 9$.\n" + practice_sections(3))
    slides = full.replace("Solve $x + 4 = 9$.", "A block slides down the ramp without slipping, so $mgh = \frac{1}{2}mv^2$.")
    assert any("rolls" in issue for issue in teaching_depth_issues(slides))
    assert not teaching_depth_issues(full.replace("Solve $x + 4 = 9$.", "A ball rolls down without slipping. A block slides "
                                                  "without rotating."))


def test_general_knowledge_tags_become_one_note_per_section():
    # Round 20's programming lesson tagged four sentences in one section "(general knowledge)".
    text = ("## Compile\nIt makes `a.out` (general knowledge). It may say `Aborted` (General knowledge).\n"
            "```c\n// (general knowledge)\n```\n## Two\nPlain.")
    out = collapse_general_knowledge(text)
    assert out.count(GENERAL_NOTE) == 1 and "`a.out`." in out and "// (general knowledge)" in out and out.endswith("## Two\nPlain.")
    assert collapse_general_knowledge("## One\nNo tags.") == "## One\nNo tags."
    led = collapse_general_knowledge("## One\nIt flips (general knowledge: consider $4 < 8$).\nYou asked about units. General knowledge: when it is scaled, multiply.\n"
                                     "**General knowledge:** for any quadratic, look at $a$.\nThis needs general knowledge: ask.")
    assert led == ("## One\nIt flips (consider $4 < 8$).\nYou asked about units. When it is scaled, multiply.\nFor any quadratic, look at $a$.\n"
                   "This needs general knowledge: ask.\n\n" + GENERAL_NOTE + "\n\n")



def test_sections_are_renumbered_in_order_and_a_dropped_your_turn_closes_the_gap():
    # Round 21's day 4 algebra numbered its worked examples 1, 4, 2 down the page.
    from lesson_quality import drop_your_turns, renumber_sections
    lesson = ("### Worked Example 1: A\nOne.\n### Worked Example 4: B\nLike Worked Example 1.\n### Worked Example 2: C\nTwo.\n"
              "### Your Turn 1\nQ1\n### Your Turn 2\nUse Worked Example 4.\n### Your Turn 3\nQ3\n")
    renumbered = renumber_sections(lesson)
    assert "### Worked Example 2: B\nLike Worked Example 1." in renumbered and "### Worked Example 3: C" in renumbered
    assert "Use Worked Example 2." in renumbered and renumber_sections(renumbered) == renumbered
    dropped = drop_your_turns(renumbered, {2})
    assert "Use Worked Example" not in dropped and "### Your Turn 2\nQ3" in dropped and "Your Turn 3" not in dropped


def test_the_last_repair_drops_a_repeated_your_turn_and_any_past_five(monkeypatch):
    # Round 22's day 3 programming kept seven Your Turns, two of them an earlier lesson's programs.
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    lesson = (HEI_MAHI + "## Explanation\nSolve.\n### Worked Example 1\nSolve $2x^2 - 7x + 3 = 0$.\n"
              + "\n".join(f"### Your Turn {i}\nQuestion {i}." for i in range(1, 7))
              + "\n### Your Turn 7\nWithout looking back, write the key ideas of this lesson.\n## Summary\nDone.\n")
    lesson = lesson.replace("Question 2.", "Solve $2x^2 - 7x + 3 = 0$.")
    fixed, repairs, _ = lesson_quality._final_repair(lesson, True, set(), None, (), ())
    assert [line for line in fixed.splitlines() if line.startswith("### Your Turn")] == [f"### Your Turn {i}" for i in range(1, 6)]
    assert fixed.count("Solve $2x^2 - 7x + 3 = 0$.") == 1 and "Question 6." not in fixed
    assert "### Your Turn 5\nWithout looking back" in fixed and repairs == ["dropped Your Turn 2, 6, which repeated a problem, had wrong maths or went past five"]
    # An earlier lesson's program goes too.
    program = "```c\n#include <stdio.h>\nint main(void) {\n    for (int i = 0; i < 3; i++) printf(\"%d\\n\", i);\n    return 0;\n}\n```\n"
    traced = lesson.replace("Question 3.", "Trace:\n" + program)
    earlier = "### Your Turn 1\nTrace:\n" + program.replace("3", "4")
    assert "dropped Your Turn 2, 3" in lesson_quality._final_repair(traced, True, set(), None, [earlier], ())[1][0]
    # Five Your Turns with no repeat are left as they are.
    five = HEI_MAHI + practice_sections(5)
    assert lesson_quality._final_repair(five, True, set(), None, (), ())[:2] == (five, [])


def test_a_search_scaffold_word_before_a_worked_step_is_dropped():
    text = "Step 1\nSearch: $16 \div 1 = 16$, and $n^6 \div n^3 = n^3$.\n- **Search:** Numerator is $5y$.\n```python\nsearch: int = 1\n```\nSearch engines rank pages."
    assert strip_contamination(text) == "Step 1\n$16 \div 1 = 16$, and $n^6 \div n^3 = n^3$.\n- Numerator is $5y$.\n```python\nsearch: int = 1\n```\nSearch engines rank pages."


def test_a_citation_id_in_maths_is_unwrapped():
    # Round 26's algebra wrote "($ab07bf51-…$, p. 1)" and the app showed "($$, p. 1)".
    a = "11111111-2222-3333-4444-555555555555"
    assert collapse_citations(f"## One\nFirst (${a}$, p. 1). Then (${a}$, p. 1).") == f"## One\nFirst. Then ({a}, p. 1)."
    # Round 27's l2algebra wrote "(Resource: …, p. 2)" and the app showed "(Resource: , p. 2)".
    assert collapse_citations(f"## One\nFirst (Resource: {a}, p. 2). Then (Source ID: `{a}`, p. 2).") == f"## One\nFirst. Then ({a}, p. 2)."


def test_prompt_words_about_the_learner_question_are_sent_back_or_dropped():
    # Round 26's day 3 algebra: "Let us answer the learner question about ..." and an aside "(answering the student question ...)".
    from lesson_quality import _tidy
    assert draft_text_issues("Let us answer the learner question about how to keep track of negative signs.")
    assert not draft_text_issues("You asked how to keep track of negative signs.")
    tidied = _tidy("## One\nLet us solve these (answering the student question about whether a root needs $\pm$: yes):\n")
    assert tidied == "## One\nLet us solve these:\n"


def test_the_last_repair_drops_a_your_turn_named_by_its_repeated_problem(monkeypatch):
    # Round 26's "$3x^2-10x+8=0$ in Your Turn 2 was already worked" did not begin with the Your Turn, so it stayed.
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    earlier = "### Worked Example 1\nSolve $3x^2 - 10x + 8 = 0$.\n"
    lesson = (HEI_MAHI + "## Explanation\nSolve.\n### Worked Example 1\nSolve $2x^2 - 7x + 3 = 0$.\n"
              + "\n".join(f"### Your Turn {i}\nQuestion {i}." for i in range(1, 5))
              + "\n### Your Turn 5\nWithout looking back, write the key ideas of this lesson.\n## Summary\nDone.\n")
    lesson = lesson.replace("Question 2.", "Solve $3x^2 - 10x + 8 = 0$.")
    fixed, repairs, _ = lesson_quality._final_repair(lesson, True, set(), None, [earlier], ())
    assert "10x + 8" not in fixed and repairs == ["dropped Your Turn 2, which repeated a problem, had wrong maths or went past five"]


def test_the_last_repair_gives_a_repeated_worked_example_new_numbers(monkeypatch):
    # Round 26's day 3 algebra shipped day 2's quadratic as a worked example.
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    earlier = "### Your Turn 1\nSolve $3x^2 - 10x + 8 = 0$.\n"
    lesson = (HEI_MAHI + "## Explanation\nSolve.\n### Worked Example 1\nSolve $3x^2 - 10x + 8 = 0$.\n" + practice_sections(3))
    fixed, repairs, _ = lesson_quality._final_repair(lesson, True, set(), lambda *a, **k: "### Worked Example 1\nSolve $5x^2 - 11x + 2 = 0$.", [earlier], ())
    assert "5x^2 - 11x + 2 = 0" in fixed and repairs == ["rewrote Worked Example 1"]


def test_a_problem_set_again_without_left_and_right_is_a_repeat():
    # Round 27's day 2 set $(8x^6)^{-\frac{1}{3}}$ after day 1's $\left(8x^6\right)^{-\frac{1}{3}}$.
    earlier = "### Your Turn 2\nSimplify $\\left(8x^6\\right)^{-\\frac{1}{3}}$.\n"
    lesson = "### Your Turn 2\nEvaluate $(8x^6)^{-\\frac{1}{3}}$.\n"
    assert repeat_issues(lesson, [earlier])


def test_the_last_repair_drops_a_your_turn_that_gives_a_wrong_factorisation(monkeypatch):
    # Round 27's day 2 Your Turn 3 gave $(2x + 1)(x^2 - 3x - 10)$ as the start of factorising $4x^3 - 12x^2 - 40x$.
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    lesson = (HEI_MAHI + "## Explanation\nSolve.\n### Worked Example 1\nSolve $2x^2 - 7x + 3 = 0$.\n"
              + "\n".join(f"### Your Turn {i}\nQuestion {i}." for i in range(1, 5))
              + "\n### Your Turn 5\nWithout looking back, write the key ideas of this lesson.\n## Summary\nDone.\n")
    lesson = lesson.replace("Question 3.", "Solve by fully factorising $4x^3 - 12x^2 - 40x = 0$ given that one "
                                           "factorisation starts with $(2x + 1)(x^2 - 3x - 10) = 0$.")
    fixed, repairs, _ = lesson_quality._final_repair(lesson, True, set(), lambda *a, **k: lesson, [], ())
    assert "40x" not in fixed and "dropped Your Turn 3" in repairs[-1]


RECALL_TURN = "\n### Your Turn 4\nWithout looking back, write the key ideas of this lesson.\n## Summary\nDone.\n"


def plain_lesson(examples, turns=3):
    return (HEI_MAHI + "## Explanation\nSolve.\n" + "".join(f"### Worked Example {i}: Case {i}\n{body}\n" for i, body in enumerate(examples, 1))
            + "\n".join(f"### Your Turn {i}\nQuestion {i}." for i in range(1, turns + 1)) + RECALL_TURN)


def test_an_unreadable_verdict_is_asked_for_again_and_a_dropped_call_is_retried():
    # Round 30's day 4 differentiation went out unreviewed because one reply could not be read.
    replies = iter([RuntimeError("dropped"), "not json", '{"pass": true, "issues": []}', synthetic_lesson(), '{"pass": true, "issues": []}'])

    def model(name, messages, task):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply
    assert review_and_revise(synthetic_lesson(), {}, model)[2] == "passed"


def test_a_verdict_quoting_latex_or_wrapped_in_words_is_read():
    from lesson_quality import _read_verdict
    assert _read_verdict('Here it is:\n{"pass": false, "issues": ["\\sqrt{12} and \\(x\\) are wrong"]}')["issues"] == ["\\sqrt{12} and \\(x\\) are wrong"]


def test_a_failed_review_still_takes_out_what_is_known_to_be_wrong():
    def model(name, messages, task):
        raise RuntimeError("down")
    lesson, review, status = review_and_revise(plain_lesson(["Add.", "Take away.", "Divide."]), {}, model,
                                               faults=lambda t: [("Your Turn 2", "No answer.", True)] if "Question 2." in t else [])
    assert status == "unavailable" and "Question 2." not in lesson and "Question 3." in lesson


def test_an_example_still_wrong_after_its_rewrite_is_taken_out(monkeypatch):
    # Round 30's day 3 mechanics: "Wait, looking at the numbers ..." went out in a worked example.
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    lesson = plain_lesson(["Add.", "Take away. Wait, let me recalculate.", "Divide."])
    fixed, repairs, _ = lesson_quality._final_repair(lesson, True, set(), lambda *a, **k: "no use", (), ())
    assert "Wait" not in fixed and "### Worked Example 2: Case 3" in fixed and any("still wrong" in r for r in repairs)
    # The rewrite is kept when it mends the section, and nothing else changes.
    mended = "### Worked Example 2: Case 2\nTake away, carefully."
    fixed, repairs, _ = lesson_quality._final_repair(lesson, True, set(), lambda *a, **k: mended, (), ())
    assert fixed == lesson.replace("Take away. Wait, let me recalculate.\n", "Take away, carefully.\n\n") and repairs == ["rewrote Worked Example 2: Case 2"]


def test_a_quiz_question_whose_answer_stays_wrong_is_dropped():
    from lesson_quality import _drop_quiz_item
    quiz = ("## Hei Mahi\n1. A?\n2. B?\n3. C?\n4. D?\n\n## Hei Mahi answers\n1. a\n2. b: $2x$\n3. c\n4. d\n\nYou asked why.\n\n## Next\nText.\n")
    assert _drop_quiz_item(quiz, 2) == ("## Hei Mahi\n1. A?\n2. C?\n3. D?\n\n## Hei Mahi answers\n1. a\n2. c\n3. d\n\nYou asked why.\n\n## Next\nText.\n")
    assert "You asked why." in _drop_quiz_item(quiz, 4) and "4." not in _drop_quiz_item(quiz, 4)
    short = quiz.replace("4. D?\n", "").replace("4. d\n", "")
    assert _drop_quiz_item(short, 2) == short


def test_a_missing_free_recall_question_is_added(monkeypatch):
    import lesson_quality
    monkeypatch.setattr(lesson_quality, "formula_issues", lambda text: [])
    lesson = plain_lesson(["Add.", "Divide."]).replace(RECALL_TURN, "\n## Summary\nDone.\n")
    fixed, repairs, _ = lesson_quality._final_repair(lesson, True, set(), None, (), ())
    assert "### Your Turn 4\nWithout looking back" in fixed and fixed.index("Your Turn 4") < fixed.index("## Summary")
    assert repairs == ["added the free-recall Your Turn"]


def test_a_your_turn_on_a_worked_examples_function_is_a_copy():
    # Round 30's day 2 differentiation passed with $f(x) = x^3 - 3x$ worked and then set.
    lesson = plain_lesson(["Find the stationary points of $f(x) = x^3 - 3x$."]).replace("Question 2.", "Find the stationary points of $f(x) = x^3 - 3x$.")
    assert any(i.startswith("Your Turn 2 repeats") for i in practice_issues(lesson))
    assert not practice_issues(lesson.replace("$f(x) = x^3 - 3x$.\n### Your Turn 3", "$f(x) = x^3 - 27x$.\n### Your Turn 3"))


def test_double_escaped_money_is_mended():
    from lesson_quality import _tidy
    assert _tidy("## One\nA fee of $\\\\$40$ plus $\\\\$15$ a day.") == "## One\nA fee of $\\$40$ plus $\\$15$ a day."


# Round 31's copies, which its review passed: (worked example, Your Turn).
COPIES = {
    'flywheel': ('A solid uniform disc used as a flywheel has mass $M = 0.400 \\, \\text{kg}$ and radius $r = 0.110 \\, \\text{m}$ (rotational inertia $I = \\frac{1}{2}Mr^2 = 0.5 \\times 0.400 \\times 0.110^2 = 0.00242 \\, \\text{kg m}^2$). A light cup and hanging mass of total mass $m = 0.0460 \\, \\text{kg}$ are attached to the string wrapped around this flywheel. The cup and ball start from rest, fall through a distance of $0.750 \\, \\text{m}$, and accelerate downwards at a constant rate of $a = 1.83 \\, \\text{m s}^{-2}$. Given that the angular acceleration of the flywheel is $\\alpha = 16.6 \\, \\text{rad s}^{-2}$, calculate the rotational inertia of the flywheel. Begin your answer by calculating the force causing the flywheel to accelerate (the tension in the string).\n\nStep 1: Calculate the tension force $T$ in the string using $T = m(g - a)$.\n$$\\text{Search: } T = 0.0460 \\times (9.81 - 1.83) = 0.0460 \\times 7.',
        'A solid disc flywheel of mass $M = 0.400 \\, \\text{kg}$ and radius $r = 0.110 \\, \\text{m}$ ($I = \\frac{1}{2}Mr^2 = 0.00242 \\, \\text{kg m}^2$) has a light cup and attached mass of $m = 0.0460 \\, \\text{kg}$ wound around it. The system is released from rest and accelerates downwards, producing an angular acceleration of $\\alpha = 16.6 \\, \\text{rad s}^{-2}$ in the flywheel while the mass accelerates downwards at $a = 1.83 \\, \\text{m s}^{-2}$. Calculate the tension force in the string, the torque exerted on the flywheel, and the rotational inertia of the flywheel. A complete response must include the tension equation $T = m(g - a)$, the torque equation $\\tau = Tr$, the rotational inertia formula $I = \\frac{\\tau}{\\alpha}$, step-by-step working, and final numerical values with correct SI units.'),
    'crate': ("A crate has a mass of $m = 85.0 \\, \\text{kg}$ on Earth. Explain whether its mass and weight would change if it were transported to the Moon, and calculate its weight on the Moon given that the Moon's gravitational field strength is $g_{\\text{moon}} = 1.62 \\, \\text{N kg}^{-1}$.\n\n1. Identify the given values: mass $m = 85.0 \\, \\text{kg}$, Earth gravitational field strength $g = 9.81 \\, \\text{N kg}^{-1}$, and Moon gravitational field strength $g_{\\text{moon}} = 1.62 \\, \\text{N kg}^{-1}$.\n2. Apply the definition of mass: Mass is the quantity of matter in an object and is the same on Earth, on the Moon, or in outer space. Therefore, the mass remains $85.0 \\, \\text{kg}$.\n3. Apply the definition of weight: Weight is the force exerted on a mass by surrounding masses and depends on the gravitational environment. Therefore, the weight will change.\n4. State the formula for weight: $W = mg$.\n5.",
        "Calculate the weight of a crate with a mass of $m = 85.0 \\, \\text{kg}$ resting on the Earth's surface, and explain whether its mass and weight would change if it were transported to the Moon. Include relevant formulas, substituted values, units, and a full justification in your answer.\n\nRelevant formulae: $W = mg$, where $W$ is weight ($\\text{N}$), $m$ is mass ($\\text{kg}$), and $g = 9.81 \\, \\text{N kg}^{-1}$ is the acceleration due to gravity."),
    'pendulum': ('Rearrange the formula $T = 2\\pi \\sqrt{\\frac{l}{g}}$ to make $l$ the subject.\nStep 1: Divide both sides by $2\\pi$ to isolate the square root term: $\\frac{T}{2\\pi} = \\sqrt{\\frac{l}{g}}$.\nStep 2: Square both sides to eliminate the square root: $\\left(\\frac{T}{2\\pi}\\right)^2 = \\frac{l}{g}$, which expands to $\\frac{T^2}{4\\pi^2} = \\frac{l}{g}$.\nStep 3: Multiply both sides by $g$ to isolate $l$: $l = \\frac{gT^2}{4\\pi^2}$.\nFinal answer: $l = \\frac{gT^2}{4\\pi^2}$',
        'Rearranging the formula $T = 2\\pi \\sqrt{\\frac{l}{g}}$ to make $l$ the subject, showing each inverse operation step clearly in order. State the final rearranged formula for $l$.\nRelevant formulae:\n$T = 2\\pi \\sqrt{\\frac{l}{g}}$\nwhere $T$ = period ($s$), $l$ = length ($m$), and $g$ = acceleration due to gravity ($m s^{-2}$).'),
    'cubic': ("Find the coordinates and nature of the stationary point of the curve given by $f(x) = x^3 - 6x^2 + 9x + 2$.\n\n**Step 1: Find the first derivative $f'(x)$.**\n$$f'(x) = 3x^2 - 12x + 9$$\n\n**Step 2: Set $f'(x) = 0$ to find critical values.**\n$$3x^2 - 12x + 9 = 0$$\nDivide by 3:\n$$x^2 - 4x + 3 = 0$$\nFactorise:\n$$(x - 1)(x - 3) = 0$$\nSolving gives:\n$$x = 1 \\quad \\text{and} \\quad x = 3$$\n\n**Step 3: Find the second derivative $f''(x)$.**\n$$f''(x) = 6x - 12$$\n\n**Step 4: Evaluate the second derivative at each critical value.**\n- For $x = 1$:\n  $$f''(1) = 6(1) - 12 = -6$$\n  Since $-6 < 0$, $x = 1$ is a **local maximum**.\n- For $x = 3$:\n  $$f''(3) = 6(3) - 12 = 6$$\n  Since $6 > 0$, $x = 3$ is a **local minimum**.\n\n**Step 5: Find corresponding $y$-coordinates.",
        "Consider the curve given by $f(x) = x^3 - 6x^2 + 9x - 4$. Find all values of $x$ where stationary points occur, and use the second derivative test to classify each stationary point as a local maximum or a local minimum. A full answer includes the first derivative equation set to zero, all critical $x$-values, the second derivative expression, and the evaluated second derivative at each critical point with its classification.\nRelevant formulae: $\\frac{d}{dx}(ax^n) = anx^{n-1}$, $f''(x) = \\frac{d}{dx}[f'(x)]$"),
}


def with_problem(example, turn):
    return plain_lesson([example]).replace("Question 1.", turn)


def test_a_copied_problem_is_found_whatever_was_reworded():
    for name, (example, turn) in COPIES.items():
        assert any(i.startswith("Your Turn 1 ") for i in practice_issues(with_problem(example, turn))), name
    # New values, another letter or another curve is the practice a Your Turn should be.
    example, turn = COPIES["flywheel"]
    fresh = turn.replace("0.400", "0.650").replace("0.110", "0.140").replace("0.0460", "0.0720").replace("1.83", "1.52").replace("16.6", "10.9").replace("0.00242", "0.00637")
    assert not practice_issues(with_problem(example, fresh))
    example, turn = COPIES["pendulum"]
    assert not practice_issues(with_problem(example, turn.replace("make $l$ the", "make $g$ the")))
    example, turn = COPIES["cubic"]
    assert not practice_issues(with_problem(example, turn.replace("6x^2 + 9x", "9x^2 + 24x")))
    # Round 28 used h = 0.001 for a new function at a new point.
    assert not practice_issues(with_problem("Verify the derivative of $f(x) = 2x^3$ at $x = 2$ using a small increment $h = 0.001$.",
                                            "Verify the derivative of $f(x) = x^2$ at $x = 4$ using a small increment $h = 0.001$."))


JAVA = """import java.util.Arrays;
public class %s {
    public static int divide(int a, int b) {
        try { return a / b; } catch (ArithmeticException e) { return 0; }
    }
    public static void main(String[] args) { System.out.println(divide(10, 2)); }
}"""


def test_a_program_copied_from_an_example_after_the_first_your_turn_is_found():
    lesson = plain_lesson(["Add."])
    lesson = lesson.replace("Question 2.", "What does this print?\n```java\n" + JAVA.split("\n", 1)[1] % "SafeDivision" + "\n```")
    lesson = lesson.replace("### Your Turn 2", "### Worked Example 2: Dividing\n```java\n" + JAVA % "SafeDivisionWorked" + "\n```\n### Your Turn 2")
    assert any(i.startswith("Your Turn 2's program") for i in practice_issues(lesson))
    # The same shape with a sum for a product is another program.
    assert not any(i.startswith("Your Turn 2's program") for i in practice_issues(lesson.replace("a / b; } catch (ArithmeticException e) { return 0; }\n    }\n    public static void main(String[] args) { System.out.println(divide(10, 2)); }\n}\n```\n### Your Turn 2", "a * b + a - b * 7; } finally { int done = a; }\n    }\n    public static void main(String[] args) { System.out.println(divide(3, 9)); }\n}\n```\n### Your Turn 2")))


def test_leftover_search_labels_and_stray_stars_go():
    from lesson_quality import _tidy
    assert _tidy(r"$$\text{Search: } T = 0.0460 \times 7.98$$") == r"$$T = 0.0460 \times 7.98$$"
    assert _tidy("Output: 3\n\n**\n\n**Next** step.\n") == "Output: 3\n\n\n**Next** step.\n"


def flagged_model(second):
    def model(name, messages, task):
        if "still there, after it was corrected" in messages[0]["content"]:
            return second
        return '{"pass": false, "issues": ["Your Turn 1 gives its answer away."]}' if task == "lesson-review" else messages[1]["content"] and synthetic_lesson()
    return model


def test_a_flag_is_cleared_only_when_a_second_look_finds_the_faults_gone():
    # Four of round 31's eight flags were for faults already mended or for taste.
    gone = '{"faults": [{"fault": 1, "now": "gone", "test": "", "still_wrong": false}]}'
    assert review_and_revise(synthetic_lesson(), {}, flagged_model(gone))[2] == "passed"
    for second in (gone.replace("false", "true"), '{"faults": []}', "no json"):
        assert review_and_revise(synthetic_lesson(), {}, flagged_model(second))[2] == "flagged"


def test_a_quiz_question_an_earlier_lesson_set_is_named_by_number():
    from lesson_quality import _quiz_numbers
    quiz = "## Hei Mahi\n1. Add 2 and 3.\n2. Solve $5x^2 - 13x - 6 = 0$.\n\n## Hei Mahi answers\n1. 5\n2. 3\n"
    issues = [i for i in repeat_issues(quiz, [quiz.split("\n\n")[0].replace("## Hei Mahi", "### Your Turn 1")]) if "in Hei Mahi" in i]
    assert issues and _quiz_numbers(quiz, issues) == {2}


C_PROGRAM = "```c\n#include <assert.h>\n\nint main() {\n    int target = 3;\n    assert(target == 4);\n    return 0;\n}\n```\n"


def test_line_numbers_are_set_to_the_line_the_code_is_on():
    # Round 32 had one wrong in every programming lesson, though each was sent back for it.
    from lesson_quality import fix_line_numbers
    trace = C_PROGRAM + "- Line 3: `int target = 3;` sets it.\n- Line 4: The assert runs.\n- Line 5: `return 0;` ends it.\n"
    fixed = fix_line_numbers(trace)
    assert "Line 4: `int target" in fixed and "Line 5: The assert" in fixed and "Line 6: `return 0" in fixed and fix_line_numbers(fixed) == fixed
    for message in ("Assertion failed: (target == 4), function main, file main.c, line 9.", "assertion failed: target == 4, file main.c, line 9",
                    "a.out: main.c:9: main: Assertion `target == 4' failed."):
        fixed = fix_line_numbers(C_PROGRAM + f"\n```text\n{message}\n```\nIt failed on line 9.\n")
        assert "9" not in fixed.split("```text")[1] and "It failed on line 5." in fixed
    # A fragment has no line 1, and a heading ends what is about the program.
    fragment = "```c\nint main() {\n    assert(a == 1);\n}\n```\n```text\nAssertion failed: (a == 1), function main, file main.c, line 9.\n```\n"
    assert fix_line_numbers(fragment) == fragment
    after = C_PROGRAM + "\n### Next\nLine 2: `return 0;` and Line 3: `int target = 3;`\n"
    assert fix_line_numbers(after) == after


def test_leftovers_solved_formulae_and_exponential_words_are_tidied():
    from lesson_quality import _tidy
    assert _tidy("Use the power rule [1].\n\nThe point is $(1, 2)$ [1]\n\nTake `a[1]` or $x [1]$.") == "Use the power rule.\n\nThe point is $(1, 2)$\n\nTake `a[1]` or $x [1]$."
    assert _tidy("**Search for values:** Sketch it.") == "Sketch it."
    assert "rounding" not in _tidy("$T = 0.633$ s (general knowledge for rounding)")
    turn = "### Your Turn 1\nSolve $4x - 7 = 17$.\nRelevant formulae: \n$4x - 7 = 17 \\implies 4x = 24 \\implies x = 6$.\n\n### Your Turn 2\nWhy?\n"
    assert _tidy(turn) == "### Your Turn 1\nSolve $4x - 7 = 17$.\n\n### Your Turn 2\nWhy?\n"
    rule = "### Your Turn 1\nSolve $(x - 1)(x + 2) = 0$.\nRelevant formulae: $AB = 0 \\implies A = 0$\n"
    assert _tidy(rule) == rule
    assert _tidy("An exponential curve increases or decreases at an accelerating rate.") == \
        "An exponential curve increases faster and faster, or decreases more and more slowly."
    assert "accelerating" in _tidy("The car's speed increases or decreases at an accelerating rate.")


def test_an_earlier_lesson_is_blamed_only_for_what_it_says():
    from lesson_quality import drop_false_blame
    blame = "The last lesson said $(x + 4)^2$ moves the graph 4 units to the right. That was wrong: it moves left."
    fixed = drop_false_blame(blame, ["$(x - 3)^2$ moves the graph 3 units to the right."])
    assert fixed == "It is easy to think that $(x + 4)^2$ moves the graph 4 units to the right. That is not right: it moves left."
    assert drop_false_blame(blame, ["Here $(x + 4)^2$ moves the graph 4 units to the right."]) == blame


def test_a_question_a_lesson_explained_is_answered():
    from lesson_quality import already_answered
    question = "Why is -5 times -2 positive and not negative? I keep getting the sign wrong."
    answer = ("You asked why $-5 \\times -2$ is positive. A negative times a negative is positive because taking the opposite twice brings you back: "
              "$-5 \\times 0 = 0$ needs $-10 + 10$, so the sign must be positive.")
    assert already_answered(question, ["# Lesson\n\n" + answer])
    assert not already_answered(question, ["Expand $-5(3x - 2)$ by multiplying each term by the number outside the bracket, one at a time."])
    assert not already_answered(question, [question])


def test_a_formula_rearranged_again_and_a_quiz_question_worked_again_are_named():
    from lesson_quality import _quiz_numbers
    old = "### Worked Example 4: Rearranging\nRearrange the formula $v^2 = u^2 + 2as$ to make $u$ the subject.\n"
    assert any("an earlier lesson already did" in i for i in repeat_issues(old.replace("4", "3"), [old]))
    assert not repeat_issues(old.replace("$u$", "$s$"), [old])
    lesson = ("## Hei Mahi\n1. Add 2 and 3.\n2. Evaluate $v = u + at$ when $u = 3$, $a = 4$, and $t = 5$.\n\n## Hei Mahi answers\n1. 5\n2. 23\n\n"
              "### Worked Example 1: Substituting\nFind $v$ from $v = u + at$ when $u = 3$, $a = 4$ and $t = 5$.\n- Step 1: Put them in.\n")
    issues = [i for i in practice_issues(lesson) if "worked again" in i]
    assert issues and _quiz_numbers(lesson, issues) == {2}
    assert not [i for i in practice_issues(lesson.replace("$t = 5$.\n-", "$t = 6$.\n-")) if "worked again" in i]


def test_a_mended_example_may_change_its_title_and_a_dropped_one_leaves_the_goal():
    from lesson_quality import _mend_sections, _trim_goal
    lesson = "### Worked Example 1: Stock levels\nWork out 2 + 2 by adding the two numbers. $2 + 2 = 5$ is the total here.\n\n### Next\nMore.\n"
    new = "### Worked Example 1: Adding\nWork out 2 + 2 by adding the two numbers. $2 + 2 = 4$ is the total here."
    mended, names = _mend_sections(lesson, (), (), lambda t: [], [], lambda *a, **k: new)
    assert mended.startswith(new) and names == ["Worked Example 1: Adding"]
    goal = "## Learning goal\n- Draw lines.\n- Draw power functions.\n\n## Hei Mahi\n1. Why?\n"
    cut = "## Learning goal\n- Draw lines."
    assert _trim_goal(goal, ["Power functions"], lambda *a, **k: cut) == cut + "\n\n## Hei Mahi\n1. Why?\n"
    assert _trim_goal(goal, ["Power functions"], lambda *a, **k: "No change.") == goal


def test_the_courses_own_labels_are_dropped():
    from lesson_quality import drop_labels
    assert "LO1" not in drop_labels("Write the method. Practises outcome LO1.")
    assert "Learner question" not in drop_labels('Subtract 1 [Learner question: "why subtract 1?"] from the power.')
    code = '```java\nString s = "a \\"b\\"";\n```'
    assert drop_labels(code) == code


def test_only_what_was_asked_is_said_to_be_asked():
    from lesson_quality import drop_false_asked
    text = "You asked how logarithmic properties work when splitting $\\log_b 75$. Logarithms undo powers."
    asked = ["Why is the quarter circle area divided by 4?", "Does a negative sign in front of b matter?"]
    assert drop_false_asked(text, asked) == "Logarithms undo powers."
    for kept in ("You asked whether a negative sign in front of b affects substitution. It does.",
                 "You asked why the area has $\\frac{1}{4}$ in it. A quarter is one part of four."):
        assert drop_false_asked(kept, asked) == kept
    words = "You asked why $-6 \\times -3$ is $18$. Two negatives cancel."
    assert drop_false_asked(words, ["Why is negative six times negative three plus eighteen?"]) == words


def test_a_quadratic_that_does_not_factorise_needs_the_formula():
    from lesson_quality import unsolvable_issues
    lesson = "### Your Turn 3\nSolve $y = x^2 - 5x + 6$ and $y = x - 1$ by substitution, finding where they intersect.\n"
    assert len(unsolvable_issues(lesson)) == 1
    assert unsolvable_issues(lesson.replace("x - 1", "x + 1")) == []
    assert unsolvable_issues(lesson, ["Use the quadratic formula."]) == []
    assert unsolvable_issues(lesson, ["$x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$"]) == []


def test_an_expression_with_no_equals_sign_is_a_copy_too():
    lesson = ("## Hei Mahi\n1. Expand $3(x - 2)$.\n\n## Expanding\n### Worked Example 1: One bracket\nExpand $3(x - 2)$.\n$3x - 6$\n\n"
              "### Worked Example 2: A negative\nExpand $-4(2x - 5)$.\n$-8x + 20$\n\n### Your Turn 1\nExpand $-4(2x - 5)$.\n\n"
              "### Your Turn 2\nWrite the key ideas from memory.\n")
    found = " ".join(practice_issues(lesson))
    assert "Your Turn 1 sets a worked example's problem again" in found and "Hei Mahi question" in found
    fresh = lesson.replace("### Your Turn 1\nExpand $-4(2x - 5)$", "### Your Turn 1\nExpand $-3(4x - 7)$").replace("1. Expand $3(x - 2)$", "1. Expand $2(x + 1)$")
    assert practice_issues(fresh) == []


def test_page_first_citations_files_and_outcome_codes_go():
    from lesson_quality import drop_labels, drop_number_marks
    uid = "ab07bf51-77a9-41a4-a07b-1ff2738f2220"
    assert drop_number_marks(f"Take $3x$ [1, 2].\nPatterns [1, {uid}].") == "Take $3x$.\nPatterns."
    assert drop_number_marks("The list is [1, 2].") == "The list is [1, 2]."
    assert drop_labels("Final answer: $x = 8$ (Source: 91261-ass-2023.pdf)") == "Final answer: $x = 8$"
    assert drop_labels("State the output. (Practises LO1)") == "State the output."
    assert drop_labels("State the output. Practises LO1: Write and debug small programs.") == "State the output."


def test_junit_counts_tests_not_asserts():
    from lesson_quality import fix_test_count
    shown = "```java\n@Test\nvoid a() { assertEquals(1, 1); assertEquals(2, 2); }\n```\n```text\n[ 3 tests successful ]\n[ 0 tests failed ]\n```\n"
    assert "[ 1 tests successful ]" in fix_test_count(shown)


def test_a_pasted_tutor_reply_is_said_again_or_left_out():
    from lesson_quality import reword_pasted
    reply = ("When the condition inside an assert statement is true, the command does nothing and allows the program to continue executing "
             "normally without interruption, so an assertion only triggers an action when the condition fails and it halts at once.")
    lesson = f"## Learning goal\nTest.\n\nYou asked about assert. {reply}\n\n### Worked Example 1\nTry it.\n\n### Your Turn 1\nGo.\n"
    short = "You asked about assert. A true check is silent: with `int age = 20;`, `assert(age > 17);` passes and the next line runs."
    said = reword_pasted(lesson, [reply], lambda *a, **k: json.dumps({"paragraphs": {"2": short}}))
    assert short in said and "without interruption" not in said and "### Worked Example 1" in said
    gone = reword_pasted(lesson, [reply], lambda *a, **k: "no")
    assert "without interruption" not in gone and "## Learning goal\nTest.\n\n### Worked Example 1" in gone
    assert reword_pasted(lesson, ["Something else entirely."], None) == lesson


def test_equal_and_opposite_roots_have_to_be_real():
    from lesson_quality import opposite_root_issues
    turn = "### Your Turn 4\nFind $k$ given that $(k + 3)x^2 + (6 - 2k)x + (k + 5) = 0$ has roots that are equal in magnitude and opposite in sign.\n"
    assert "k = 3" in opposite_root_issues(turn)[0]
    assert opposite_root_issues(turn.replace("(k + 5)", "(k - 5)")) == []


def test_a_question_is_not_called_wrong():
    from lesson_quality import drop_labels
    assert drop_labels("You asked: does it mean it slows down? That was wrong: a negative sign gives direction.") == (
        "You asked: does it mean it slows down? A negative sign gives direction.")
    said = "The last lesson said it is a pivot. That was wrong: it is a balance point."
    assert drop_labels(said) == said


def test_a_free_recall_question_is_moved_not_doubled():
    from lesson_quality import _final_repair
    lesson = "## Topic\nText.\n\n" + "".join(f"### Your Turn {n}\n{b}\n\n" for n, b in enumerate(
        ["Work out $3 + 4$.", "Without looking back, write the key ideas.", "Work out $5 + 9$."], 1)) + "## Summary\nDone.\n"
    mended, repairs, *_ = _final_repair(lesson, True, set(), None, [], [])
    assert mended.lower().count("without looking back") == 1 and "moved the free-recall Your Turn to the end" in repairs
    assert "### Your Turn 3\nWithout looking back" in mended


def test_a_misspelt_practice_heading_is_put_right():
    from lesson_quality import _tidy
    assert "### Your Turn 1\n" in _tidy("### Your Term 1\nSolve $x + 1 = 3$.\n")


def test_programs_in_practice_and_traces():
    import lesson_quality as q
    code = "import org.junit.jupiter.api.Test;\n\npublic class ATest {\n    @Test\n    public void testIt() {\n        assertEquals(2, 3);\n    }\n}\n"
    text = f"### Worked Example 1: x\n```java\n{code}```\n\n```text\n\tat ATest.testIt(ATest.java:15)\n```\n"
    assert "ATest.java:6)" in q.fix_trace_lines(text)
    twice = text.replace("        assertEquals(2, 3);\n", "        assertEquals(2, 3);\n        assertEquals(4, 3);\n")
    assert "ATest.java:15)" in q.fix_trace_lines(twice)
    turn = "### Your Turn 1\nFind the fault.\n```java\nif (age < 120) {\n    return 1; // BUG: allows negative numbers\n}\n```\n"
    assert "BUG" not in q.hide_bug_comments(turn) and "return 1;\n}" in q.hide_bug_comments(turn)
    worked = turn.replace("Your Turn", "Worked Example")
    assert q.hide_bug_comments(worked) == worked


def test_the_section_a_question_names():
    from lesson_quality import asked_sections
    lesson = "### Worked Example 1: a\nOne.\n\n### Worked Example 4: SHM graphs\nGradient.\n\n## Common mistakes\nx"
    assert asked_sections("In Worked Example 4, why is it positive?", lesson) == "### Worked Example 4: SHM graphs\nGradient."
    assert asked_sections("Why is it positive?", lesson) == "" == asked_sections("In Worked Example 9, why?", lesson)


def test_stray_line_ends_go():
    from lesson_quality import _tidy
    out = _tidy("Work at $t = 2$:\\\nThen stop.\n\n$$a \\\\\nb$$\n\n,,,")
    assert "$t = 2$:\nThen" in out and "\\\\\nb" in out and ",,," not in out


def test_an_equation_whose_only_answer_is_excluded():
    from lesson_quality import excluded_root_issues
    ask = r"### Your Turn 1" "\n" r"Solve the equation $\frac{5x^2 - 45}{x - 3} = 30$ and state the final value of $x$." "\n"
    assert "makes the denominator zero" in excluded_root_issues(ask)[0]
    assert excluded_root_issues(ask.replace("30", "40")) == []
    assert excluded_root_issues(ask.replace("state the final value of $x$", "explain why it has no solution")) == []


def test_round_35_file_names_units_and_headings():
    from lesson_quality import _tidy
    out = _tidy("Multiply each term (Study notes - Algebra.md, p. 2).\n* **Answer:** $3x$ (Algebra notes (sample).pdf, p. 1; Study notes - Algebra.md, p. 1).\n"
                "The mass is $2.00\\\\ \\text{kg}$ and read (input.txt) or f(x) (see p. 2).\n\n### Your Town 1\n### Your Turn 1\nFind $x$.\n")
    assert ".md" not in out and ".pdf" not in out and "* **Answer:** $3x$." in out
    assert "$2.00\\ \\text{kg}$" in out and "(input.txt)" in out and "(see p. 2)" in out
    assert "Town" not in out and out.count("### Your Turn 1") == 1
    rows = "$$\\begin{aligned}a &= 1\\\\ \\text{so } b &= 2\\end{aligned}$$"
    assert rows in _tidy(rows)


def test_page_marks_without_an_id():
    from lesson_quality import drop_number_marks
    marked = " ".join("Lines are straight [1, 3]." for _ in range(5)) + " On $[1, 3]$ it rises."
    assert "straight [1, 3]" not in drop_number_marks(marked) and "$[1, 3]$" in drop_number_marks(marked)
    assert drop_number_marks("It rises on the interval [1, 3].") == "It rises on the interval [1, 3]."


def test_a_given_quantity_is_not_copied_practice():
    from lesson_quality import practice_issues
    lesson = ("### Worked Example 1: a\nTake $g = 9.81\\text{ m s}^{-2}$ and solve $3x + 14 = 29$.\n\n### Your Turn 1\n%s\n\n### Your Turn 2\nRecall.\n")
    assert practice_issues(lesson % "Find the weight of $5.00\\text{ kg}$. Take $g = 9.81\\text{ m s}^{-2}$.") == []
    assert "Your Turn 1 repeats" in practice_issues(lesson % "Solve $3x + 14 = 29$.")[0]


def test_a_learning_goal_with_only_a_recap_gets_its_goal():
    from lesson_quality import fill_goal
    lesson = ("## Learning goal\n\nThis lesson builds on momentum, recapped below.\n- **Weight:** $mg$.\n\n## Hei Mahi\n1. a\n\n"
              "### Worked Example 1: Tension in a vertical circle\nx\n\n### Worked Example 2: Banked curves\ny\n")
    out = fill_goal(lesson)
    assert out.index("- Tension in a vertical circle\n- Banked curves") < out.index("This lesson builds on") < out.index("## Hei Mahi")
    assert fill_goal(out) == out
    has = lesson.replace("This lesson builds", "You will find tensions. This lesson builds")
    assert fill_goal(has) == has


def test_a_log_quotient_rounded_wrongly():
    from lesson_quality import fix_log_rounding
    assert fix_log_rounding(r"$x = \frac{\log(6)}{\log(2)} \approx 2.59$, so $2.59$ hours.") == r"$x = \frac{\log(6)}{\log(2)} \approx 2.58$, so $2.58$ hours."
    for right in (r"$\frac{\log 18}{\log 2} \approx 4.17$", r"$\frac{\ln(10)}{\ln(2)} = 3.3219$", r"$\frac{\log(6)}{\log(2)} \approx 3.00$",
                  r"You wrote $\frac{\log 6}{\log 2} = 2.59$, but it is $2.58$."):
        assert fix_log_rounding(right) == right


def test_a_word_in_another_alphabet():
    from lesson_quality import stray_script, draft_text_issues
    text = "It sits below the axis ( عندما $a < 0$), so there is no root."
    assert stray_script(text) == "عندما" and "عندما" in draft_text_issues(text)[0]
    assert stray_script("The angle α and the sum Σ in $\\text{µF}$, café.") == ""
    assert stray_script(text, "What does عندما mean?") == ""
    assert stray_script("水 is water, 火 is fire, 木 is tree") == ""


def test_formulas_are_no_repeated_case_and_blame_needs_the_very_claim():
    from lesson_quality import _cases, drop_false_blame
    assert _cases("### Your Turn 2\n$$x$$\n$\\text{First difference} = y_{n+1} - y_n$\n") == []
    said = "At the top of the circle, gravity points down towards the centre along with the tension, so both forces work together in a vertical circle."
    told = "The last lesson said gravity adds to tension at the top of a vertical circle. That was wrong: gravity helps."
    assert "It is easy to think that gravity adds" in drop_false_blame(told, [said])
    assert drop_false_blame(told, ["At the top of a vertical circle, gravity adds to the tension."]) == told


def test_a_repeated_program_names_what_was_used():
    from lesson_quality import program_names, repeat_issues
    code = "### Your Turn %d\n```c\nint %s(int n) {\n    int t = %d;\n    for (int i = 1; i < n; i++) { t *= i; }\n    return t;\n}\n```\n"
    old, new = code % (3, "compute_factorial", 1), code % (1, "compute_product", 1)
    assert program_names([old]) == ["compute_factorial"]
    issue = next(i for i in repeat_issues(new, [old]) if "earlier lesson's program" in i)
    assert "compute_factorial" in issue and "array" in issue


def test_prompt_names_are_not_shown():
    from lesson_quality import drop_labels
    assert drop_labels("Multiply by $100$ (tutor_replies). Next.") == "Multiply by $100$. Next."


def test_a_worked_example_in_a_bold_bullet_counts_as_met():
    first = ("### Skill A: Algebraic Fractions\n*   **Worked Example 1: Simplifying a fraction**\n    Simplify $\\frac{3x^2 - 12}{x - 2}$.\n"
             "    Final answer: $3x + 6$\n### Your Turn 1\nSimplify $\\frac{4x^2 - 16}{x - 2}$.\n")
    again = "### Worked Example 3: A coefficient\n- **Example:** Simplify $\\frac{3x^2 - 12}{x - 2}$.\n### Your Turn 1\nSimplify $\\frac{5x^2 - 45}{x + 3}$.\n"
    assert any("in Worked Example 3" in i for i in repeat_issues(again, [first]))
    assert not any("already worked" in i for i in repeat_issues(again.replace("3x^2 - 12", "7x^2 - 28"), [first]))


def test_learning_outcome_codes_are_not_shown():
    text = "### Your Turn 1\nTrace it.\n%s\n*Answer format:* One line.\n"
    for line in ("*Learning Outcome:* LO1 (Write and debug small programs)", "**Learning outcome:** LO1", "Learning outcome: LO1"):
        assert strip_grade_tags(text % line) == "### Your Turn 1\nTrace it.\n*Answer format:* One line.\n"
    assert strip_grade_tags(text % "*Answer format:* An explanation and the correction line `word[2] = '\\0';`.") == text.replace("%s\n", "")
    kept = "Learning outcome: expand brackets.\n"
    assert strip_grade_tags(kept) == kept
