from cprogram import ask_what_it_does, describe, program_faults, run_c, saw_no_failure

LOOP = """#include <stdio.h>
#include <assert.h>
int process_decrements(int start) {
    int score = 50;
    for (int i = start; i >= 0; i--) {
        if (i % 4 == 0) { score -= (i * 3); }
    }
    return score;
}
int main() {
    assert(process_decrements(8) == 14);
    printf("Score Verified\\n");
    return 0;
}
"""


def test_what_a_program_does():
    assert run_c(LOOP) == {"failed": None, "passed": ["process_decrements ( 8 ) == 14"], "output": "Score Verified\n"}
    stopped = run_c(LOOP.replace("14", "15"))
    assert stopped["failed"] == "process_decrements ( 8 ) == 15" and stopped["output"] == ""
    assert "is false" in describe(stopped)


def test_arrays_loops_and_c_division():
    source = """#define SIZE 4
int total(int a[], int n) { int t = 0, i = 0; while (true) { if (i == n) break; t += a[i++]; } return t; }
int main(void) {
    int a[SIZE] = {3, -7, 5}; double half = total(a, SIZE) / 2.0;
    printf("%d %d %.1f %s", -7 / 2, -7 % 3, half, "x");
    return 0;
}"""
    assert run_c(source) is None          # "%s" is outside the part covered
    assert run_c(source.replace(' %s", -7', '", -7').replace(', half, "x"', ", half"))["output"] == "-3 -1 0.5"


def test_what_it_cannot_read_gives_nothing():
    for body in ("while (1) { }", "int x; return x;", "int a[2]; a[5] = 1;", "scanf(0);", "int x = 1 / 0;", "int *p;", "x = 1;"):
        assert run_c("int main() { " + body + " }") is None
    assert run_c("int f() { return 1; }") is None and run_c("") is None


def test_a_question_about_a_failure_that_does_not_happen():
    ask = "### Your Turn 2\nExamine this programme featuring a loop bug:\n```c\n%s```\nExplain why the assertion fails and fix it.\n\n"
    assert "every assertion passes" in program_faults(ask % LOOP)[0]
    assert program_faults(ask % LOOP.replace("14", "15")) == []
    mended = ask_what_it_does(ask % LOOP)
    assert mended.startswith("### Your Turn 2") and "exact console output" in mended and "fails" not in mended and program_faults(mended) == []
    assert ask_what_it_does(ask % LOOP.replace("14", "15")) == ask % LOOP.replace("14", "15")


def test_a_program_that_does_not_do_what_is_said():
    shown = "### Worked Example 1: A check\n```c\n%s```\nFinal console output:\n```text\n%s\n```\n"
    assert program_faults(shown % (LOOP, "Score Verified")) == []
    assert "prints 'Score Verified'" in program_faults(shown % (LOOP, "Passed"))[0]
    assert "is false" in program_faults(shown % (LOOP.replace("14", "15"), "Score Verified"))[0]


def test_a_learner_who_sees_that_the_question_is_wrong():
    ask = "### Your Turn 2\n```c\n%s```\nExplain why the assertion fails and fix it.\n"
    said = "My trace gives 14 == 14, so the assertion does NOT fail and I could not find a bug to fix."
    assert "every assertion passes" in saw_no_failure(ask % LOOP, said)
    assert saw_no_failure(ask % LOOP, "It fails because i starts too high; start at 7.") == ""
    assert saw_no_failure(ask % LOOP.replace("14", "15"), said) == ""
    assert saw_no_failure((ask % LOOP).replace("Explain why the assertion fails and fix it.", "What does it print?"), said) == ""
