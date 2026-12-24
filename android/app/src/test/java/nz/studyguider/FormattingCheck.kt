package nz.studyguider

fun main() {
    check(inlineRuns("**Force:** value").first().bold)
    check(inlineRuns("$" + "v_i = 0" + "$" ).single().text.contains("v_i"))
    check(practiceQuestions("1. Displacement ($" + "s" + "$) is a change in position measured in metres.")
        .none { it.kind == PracticeQuestion.Kind.BlankFormula })
    val definitions = "**Velocity:** Rate of change of displacement.\n**Force:** A push or pull on an object.\n**Mass:** Amount of matter in an object."
    val multipleChoice = practiceQuestions(definitions).first()
    check(multipleChoice.choices.size == 3)
    check(multipleChoice.answer in multipleChoice.choices)
    check(practiceQuestions("Explain why a force changes the motion of an object.").all { it.choices.isEmpty() })
    val equations = "1. ${'$'}v = u + at${'$'}\n2. ${'$'}s = ut + 0.5at^2${'$'}\n3. ${'$'}v^2 = u^2 + 2as${'$'}"
    check(practiceQuestions(equations).isEmpty())
    check(practiceQuestions("1 C: **meth-** (S1)\n2 C: **eth-** (S1)\n3 C: **prop-** (S1)\n4 C: **but-** (S1)").isEmpty())
    check(practiceQuestions("**Assumed Prior Knowledge:** This is the first lesson in the Organic Chemistry course. It assumes basic atomic structure and covalent bonding.").isEmpty())
    check(practiceQuestions("By the end of this lesson, you will be able to define organic compounds and identify key functional groups.").isEmpty())
    // A quote inside a formula must not be able to end the data-tex attribute and add an event handler.
    val hostile = KaTeX.toHtml("${'$'}x\" onmouseover=\"alert(1)${'$'}")
    check("onmouseover=\"" !in hostile && hostile.count { it == '"' } == 4) { hostile }
    check("&quot;" in hostile)
    // Money is an escaped dollar, not maths: the sentence stays text and only $x$ becomes a formula.
    val money = KaTeX.toHtml("A bus for \\${'$'}560 for a day; \\${'$'}1.50 each and ${'$'}x${'$'} students.")
    check(money.startsWith("A bus for ${'$'}560 for a day; ${'$'}1.50 each and <span data-tex=\"x\"") && money.count { it == '$' } == 2) { money }
    check(withoutSourceMarkers("review [5d374a3f-74f2-412a-8f6a-b582963eb2e0, learner_answers].") == "review.")
    check(withoutSourceMarkers("review [S1, learner_answers].") == "review.")
    check(withoutSourceMarkers("carbon (, p. 1). series (, p. 1;, p. 2).") == "carbon. series.")
    check(withoutSourceMarkers("damping [fbe407e5-2bdf-412c-89ef-0155f3bd4bbd, page 8, 25f731d3-852d-480c-9151-508405e0e9ec, page 6].") == "damping.")
    // Round 33's lesson showed "(resource_id: , page: 2)" after nearly every line.
    check(withoutSourceMarkers("then \$B = 0\$ (resource_id: 11b9daf2-855b-4c62-892c-fdd14f8d1082, page: 2).") == "then \$B = 0\$.")
    check(withoutSourceMarkers("problems (resource_id: S1, pages: 1–3).") == "problems.")
    check(withoutSourceMarkers("factor zero (a0f6be9b-13e0-47eb-b80d-0ac028f5b604, 1).") == "factor zero.")
    check(withoutSourceMarkers("quadratic patterns [1, ab07bf51-77a9-41a4-a07b-1ff2738f2220].") == "quadratic patterns.")
    check(withoutSourceMarkers("one\n*(cbfc7b0e-6d7b-45b7-81a8-09b0ab018985, p. 1)*\ntwo") == "one\n\ntwo")
    check(withoutSourceMarkers("one\n(8232aeac-b6f5-4410-8190-262dfbc60413, p. 1-2).\ntwo") == "one\n\ntwo")
    check(withoutSourceMarkers("AS 91166 (Resource ID: `abc3458d-b975-4d7f-8d04-35513966b94f`, p. 1), including") == "AS 91166, including")
    check(withoutSourceMarkers("(\"Demonstrate\", Resource ID: `3206fc65-14f9-4563-a428-f7c18863a105`, p. 1)") == "(\"Demonstrate\")")
    check(withoutSourceMarkers("the index rule (evidence ID: abc3458d-b975-4d7f-8d04-35513966b94f, pages 1–2).") == "the index rule.")
    check(withoutSourceMarkers("see (Data booklet, p. 4) ok") == "see (Data booklet, p. 4) ok")
    // Round 30 cited a bare page number, and the app showed "[S1, 7]".
    check(withoutSourceMarkers("calculus [S1, 1-6; S2, 1]. A bracket [S1, 7].") == "calculus. A bracket.")
    check(withoutSourceMarkers("calculus [5d374a3f-74f2-412a-8f6a-b582963eb2e0, 7].") == "calculus.")
    check(withoutSourceMarkers("the point (3, 7) and [2, 5]") == "the point (3, 7) and [2, 5]")
    check(KaTeX.toHtml("a fee of ${'$'}\\\\${'$'}40${'$'} a day").contains("data-tex=\"\\${'$'}40\""))
    check(scienceText("Ca(OH)2 and Fe2O3 and 91164 Q1") == "Ca(OH)₂ and Fe₂O₃ and 91164 Q1")
    check(scienceText("keep ${'$'}H2O${'$'} as is") == "keep ${'$'}H2O${'$'} as is")
}
