"""Check the arithmetic in AI-written text in code, not by asking a model.

A lesson, marking guide or answer key written by the model can state a sum that is wrong ("128 + 32 + 4 + 2 = 174", which leaves
out the 8), and a reviewing model can miss it. Here every stated calculation whose sides are plain numbers is evaluated with a
small, safe expression evaluator (Python's parser, numbers and + - * / ^ sqrt only, nothing else is ever run), and the stated
result compared within the rounding it was written to. Unit conversions within one unit ("2.5 km = 2500 m", "350 mL = 0.35 L")
are checked the same way.

Anything with a variable, a function other than sqrt, or a unit inside the working is skipped: this finds wrong arithmetic,
it does not judge a method. What it finds goes back to the writer for correction, and is shown as a warning when that fails.
"""
import ast
import itertools
import math
import operator
import re

_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
# A number written with thousands separators ("27,086") or as a power of ten.
_THOUSANDS = re.compile(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?![\d,])")
_ARITH = re.compile(r"^[\d.\s+\-*/()^]+$")
PREFIX = {"G": 1e9, "M": 1e6, "k": 1e3, "": 1.0, "c": 1e-2, "m": 1e-3, "μ": 1e-6, "µ": 1e-6, "u": 1e-6, "n": 1e-9}
BASE_UNITS = ("g", "m", "L", "J", "W", "Pa", "s", "Hz", "V", "A", "N", "mol", "Wh", "B")
_UNIT = re.compile(r"(-?\d+(?:\.\d+)?(?:\s*\*\s*10\s*\^\s*\(?-?\d+\)?)?)\s*(G|M|k|c|m|μ|µ|n)?(" + "|".join(sorted(BASE_UNITS, key=len, reverse=True)) + r")\b")


class _Unsafe(ValueError):
    pass


def _evaluate(node):
    if isinstance(node, ast.Expression):
        return _evaluate(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _evaluate(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e12):
            raise _Unsafe("power too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sqrt" and len(node.args) == 1 and not node.keywords:
        value = _evaluate(node.args[0])
        if value < 0:
            raise _Unsafe("square root of a negative number")
        return math.sqrt(value)
    raise _Unsafe(type(node).__name__)


# "4.624 * 10^13" as typed after a division sign.
_STANDARD_FORM = re.compile(r"/\s*(\d+(?:\.\d+)?\s*\*\s*10\s*\^\s*(?:\(\s*-?\s*\d+\s*\)|-?\d+))")


def evaluate(expression):
    """The value of a plain arithmetic expression, or None when it is not one."""
    source = expression.replace("^", "**")
    if len(source) > 300:
        return None
    try:
        return _evaluate(ast.parse(source, mode="eval"))
    except (SyntaxError, _Unsafe, ZeroDivisionError, OverflowError, ValueError, TypeError, RecursionError):
        return None


def plain(text):
    """LaTeX and typeset maths turned into plain arithmetic: \\frac{a}{b} -> ((a)/(b)), \\times -> *, x² -> x^2, 10^{3} -> 10^(3)."""
    text = text.replace("$", " ")
    text = re.sub(r"\\(?:text|mathrm|textrm|mathbf)\{([^{}]*)\}", r" \1 ", text)
    for _ in range(4):      # nested fractions and roots
        text = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", text)
        text = re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", text)
        # Round 36's lesson said \frac{1}{16^{1/5}} = \frac{1}{2}: the power inside kept the fraction from being read.
        text = re.sub(r"(?<=\d)\^\{([\d\s./()+\-*]*)\}", r"^(\1)", text)
    text = re.sub(r"\\(?:times|cdot|ast)", "*", text)
    text = re.sub(r"\\div", "/", text)
    text = re.sub(r"\\approx|≈", " ≈ ", text)
    text = re.sub(r"\\(?:left|right|,|;|!|quad|qquad)", " ", text)
    text = re.sub(r"\^\{([^{}]*)\}", r"^(\1)", text)
    # "2\pi\sqrt{0.35}", "4\pi^2": pi is a number, and what touches it multiplies it.
    text = re.sub(r"(?<=[\d)])[ \t]*\\pi(?![A-Za-z])", r"*\\pi", text)
    text = re.sub(r"\\pi(?![A-Za-z])[ \t]*(?=[\d(]|sqrt\()", r"\\pi*", text)
    text = re.sub(r"\\pi(?![A-Za-z])", "(" + repr(math.pi) + ")", text)
    text = text.replace("×", "*").replace("·", "*").replace("÷", "/").replace("−", "-").replace("–", "-")
    text = re.sub(r"([\d)])([⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+)", lambda m: m.group(1) + "^(" + m.group(2).translate(_SUPERSCRIPT) + ")", text)
    text = _THOUSANDS.sub(lambda m: m.group(0).replace(",", ""), text)
    # "3 x 4" written for 3 times 4, within one line: "12x$$" then "$$4 \times 2 = 8$$" is not 12 * 4 * 2 = 8.
    text = re.sub(r"(?<=\d)[ \t]*x[ \t]*(?=\d)|(?<=\d)[ \t]+x[ \t]+(?=-\d)", " * ", text)
    # Round 22's "2(-8) - 24(-2) + 7 = -57" went unchecked: a number or bracket against an opening bracket multiplies it.
    text = re.sub(r"(?<=[\d)])(?=\()", "*", text)
    return text


def _tail(side):
    """The arithmetic at the end of the text before '=' ("so the total is 128 + 32" -> "128 + 32")."""
    match = re.search(r"((?:sqrt\()?[\d.(][\d.\s+\-*/()^]*(?:sqrt\([\d.\s+\-*/()^]*\)[\d.\s+\-*/()^]*)*)$", side.rstrip())
    if not match:
        return ""
    # "add the two numbers. $2 + 2 = 5$": the full stop before the sum is not part of it, and used to hide the sum.
    if re.match(r"\.\s", match.group(1)):
        return match.group(1)[1:].strip()
    # "f''(\sqrt{6}) = ...", "f(2) = 9": the bracket is what a function is applied to, not the value it is equal to.
    if match.group(1).startswith("(") and re.search(r"[A-Za-zα-ω']$", side[:match.start()]):
        return ""
    # Round 22's "x_1 = 3 + 2.449 = 5.449": a number after '_' is a subscript, not a value.
    if re.search(r"_\s*$", side[:match.start()]):
        return ""
    # Round 26's "G m1 m2 = (6.67 x 10^-11)(1.50 x 10^9)": a number touching a letter is part of a name such as m2.
    if re.search(r"[A-Za-zα-ω]$", side[:match.start()]):
        return ""
    # "from 0 to 1: -1 - 0 = -1", "the change is -1 - 0": a minus touching the number, after no number or variable, is its sign.
    if re.search(r"(?:^|[^\w)\s]|[A-Za-z]{2,})\s*-$", side[:match.start()]):
        return "-" + match.group(1).strip()
    # "3x + 4 - 4 = 15", "x^2 - 9 = 0": the numbers are joined by an operator to a variable before them, so this is algebra.
    if re.search(r"[A-Za-zα-ω\d)]\s*[+\-*/^]\s*$", side[:match.start()]):
        return ""
    # "2\pi\sqrt{0.35}": a symbol such as \pi or \alpha just before the numbers multiplies them.
    if re.search(r"\\[A-Za-z]+\s*$", side[:match.start()]):
        return ""
    return match.group(1).strip()


def _head(side):
    """The arithmetic at the start of the text after '=' ("174 kJ" -> "174")."""
    match = re.match(r"\s*(-?\s*(?:sqrt\()?[\d.(][\d.\s+\-*/()^]*(?:sqrt\([\d.\s+\-*/()^]*\)[\d.\s+\-*/()^]*)*)", side)
    if not match:
        return ""
    head = match.group(1).strip()
    # Round 32's "0 = 36.0 + 1.50 vB" and "11 = 3(-2)^2 + m(-2) + n" were read as 36.0 + 1.50 and 3(-2)^2: the sum goes on into
    # a letter, so it is an equation, not a calculation.
    after = side[match.end():]
    name = re.match(r"\s*([A-Za-z]{1,2})(?:_\{?\w+\}?|\d)?(?![A-Za-z])", after)
    if name and (re.search(r"[+\-*/^]$", head) or re.search(r"\d\s*[+\-]", head) and re.fullmatch(r"[a-z][A-Z]", name[1])
                 and not _UNIT.fullmatch("1" + name[1])
                 or re.search(r"\d\s*[+\-]", head) and re.match(r"\s*[A-Za-z]\s*[+\-*/^]\s*[A-Za-z\d(]", after)):    # 12 - 2m + n
        return ""
    # "= 3.0 v" is 3.0 times v, not the number 3.0: a single letter that is not a unit symbol makes it algebra.
    if re.match(r"\s*\*?\s*[a-zA-Zα-ω](?![a-zA-Z])", side[match.end():]) and not re.match(r"\s*[msgNJKWVALCTh]\b", side[match.end():]):
        return ""
    # "= 0^2 + 2\alpha(45.0)", "= 2\pi\sqrt{...}": a symbol after the numbers multiplies them.
    if re.match(r"\s*\\[A-Za-z]", side[match.end():]):
        return ""
    # Stop before a sentence's full stop, a trailing operator or a dangling open bracket left by the text that follows.
    head = re.sub(r"[\s+\-*/^(.]+$", "", head)
    return head if head.count("(") == head.count(")") else ""


def _has_operator(expression):
    # Round 26's "-3 × -7 = -21" went unchecked: the second number may carry its own minus.
    return bool(re.search(r"\d\s*[+\-*/^]\s*-?\s*[\d(s]|sqrt", expression.lstrip("-")))


def _close(computed, stated_text, approximate, slack=0.0):
    stated = evaluate(stated_text)
    if stated is None:
        return True
    if approximate:
        return abs(computed - stated) <= max(abs(stated) * 0.02, 1e-9)
    tolerance = 1e-9 + abs(stated) * 1e-9
    number = re.fullmatch(r"-?\s*(\d+)(?:\.(\d+))?", stated_text.replace(" ", ""))
    if number:
        decimals = len(number.group(2) or "")
        tolerance = max(tolerance, 0.5 * 10 ** -decimals + 1e-9)
        # Round 32's 45 / 2.71682 = 16.5636, for 16.5635: with six figures shown, the last one can carry an earlier rounding.
        if decimals and len((number.group(1) + number.group(2)).lstrip("0")) >= 6:
            tolerance = max(tolerance, 2 * 10 ** -decimals)
        digits = (number.group(1).lstrip("0") + (number.group(2) or "")).rstrip("0") if decimals == 0 else (number.group(1).lstrip("0") + number.group(2)).lstrip("0")
        if decimals == 0 and len(digits) <= 3 and abs(stated) >= 100:
            tolerance = max(tolerance, 0.5 * 10 ** (len(number.group(1)) - len(digits)))   # "27100" written to three figures
    else:
        # Round 20's "\sqrt{\frac{18.5}{0.350}} = \sqrt{52.857}": a rounded value inside a working step is as precise as its figures.
        figures = [len((whole.lstrip("0") + part).lstrip("0")) for whole, part in re.findall(r"(\d+)\.(\d+)", stated_text)]
        if figures:
            tolerance = max(tolerance, abs(stated) * 0.5 * 10 ** (1 - min(figures)))
    return abs(computed - stated) <= tolerance + slack


def _input_slack(expression, computed, stated=""):
    """How far a product or quotient of rounded decimals can move when each is half a last digit out: round 25's learner wrote
    1.4771 / 0.6990 = 2.1133, which is ln 30 / ln 5 to four places, though the rounded inputs give 2.11316."""
    if re.search(r"(?<=[\d)\s])[+\-]", expression.strip().lstrip("-")):
        # Round 29's learner wrote 6.68 - 5.89 = 0.796, right from the unrounded values, and was marked down for it. A result
        # with more decimal places than any number in a plain sum was carried from unrounded ones.
        places = [len(part) for part in re.findall(r"\d+\.(\d+)", expression)]
        carried = re.fullmatch(r"\s*-?\s*\d+\.(\d+)\s*", stated)
        if places and carried and len(carried[1]) > max(places) and re.fullmatch(r"[\d.\s+\-]+", expression):
            return sum(0.5 * 10 ** -n for n in places)
        return 0.0
    relative = sum(0.5 * 10 ** -len(part) / abs(float(whole + "." + part))
                   for whole, part in re.findall(r"(\d+)\.(\d+)", expression) if float(whole + "." + part))
    return abs(computed) * relative


def _scaled(computed, stated):
    """True when the two differ by a power of 1000 or 1024 (a unit prefix such as kilo or mega), to three figures."""
    if not stated or not computed:
        return False
    for base in (1000, 1024):
        for power in range(-3, 4):
            if power and abs(computed / base ** power - stated) <= abs(stated) * 0.005:
                return True
    return False


_SAID_SUMS = [(re.compile(rf"(?i)(?<=[\d)])\s+(?:{said})\s+(?=-?\s*(?:[\d(]|sqrt))"), symbol) for said, symbol in (
    ("times|multiplied by|lots of", " * "), ("divided by|over", " / "), ("plus|add", " + "), ("minus|take away|subtract", " - "))]


def arithmetic_problems(text):
    """[{"claim", "computed", "stated"}] for each stated calculation in the text whose result is wrong."""
    problems = []
    # Round 26's graphs feedback said "$-5 - 1$ evaluates to $-4$".
    said = re.sub(r"\$([^$\n]+)\$\s+(?:evaluates to|comes to|equals|simplifies to|works out (?:to|as))\s+\$([^$\n]+)\$",
                  r"$\1 = \2$", text or "")
    # Round 28's "so this is -491. -491 + 32 = -459." ran on as -491 - 491 + 32: a full stop after a number ends the sum.
    for line in re.sub(r"(?<=\d)\.[ \t]+", ".\n", plain(said)).splitlines():
        # Round 36's "4 times 1/3 = 4/3" and "3 times 1/8 = 3/8" were read as 1/3 = 4/3 and 1/8 = 3/8, and two right answers marked down.
        for word, symbol in _SAID_SUMS:
            line = word.sub(symbol, line)
        pieces = re.split(r"(=|≈)", line)
        for index in range(0, len(pieces) - 2, 2):
            left, sign, right = pieces[index], pieces[index + 1], pieces[index + 2]
            expression, result = _tail(left), _head(right)
            if not expression or not result or not _ARITH.match(expression.replace("sqrt", "")) or not _ARITH.match(result.replace("sqrt", "")):
                continue
            if re.search(r"(?i)(?:\d|%|\b(?:half|thirds?|quarters?|fifths?|tenths?|percent))\s+(?:of|lots of)\s*$", left[:left.rstrip().rfind(expression)]):
                continue        # "1/3 of 4/5 = 4/15"
            # A claim is a calculation on one side and its value on the other ("x = 5" alone is a statement, not a sum).
            if not (_has_operator(expression) or _has_operator(result)):
                continue
            computed, other = (evaluate(expression), result) if _has_operator(expression) else (evaluate(result), expression)
            if computed is None or evaluate(other) is None:
                continue
            # Round 22's "Surcharge for region 1 = 30 + 10 = 40": a lone number after a word is a label when the chain goes on to
            # the sum's value.
            if other is expression and re.search(r"[A-Za-z]\s+$", left[:left.rstrip().rfind(expression)]) and index + 4 < len(pieces):
                following = _head(pieces[index + 4])
                if following and not _has_operator(following) and _close(computed, following, pieces[index + 3] == "≈"):
                    continue
            # "1500 × 1000 = 1.5 megapixels", "27086 = 27.1 kJ": a result followed by a unit may carry a scale in that unit.
            if other is result and re.match(r"\s*[A-Za-zμµΩ]{2,}", right[right.find(result) + len(result):]) and _scaled(computed, evaluate(other)):
                continue
            # Round 29's learner typed 5.983 x 10^18 / 4.624 x 10^13 = 1.29 x 10^5, right as standard form, and this check told the
            # marker it came to 1.29 x 10^31. Either reading of the line may be the one meant.
            if other is result and _STANDARD_FORM.search(expression):
                grouped = evaluate(_STANDARD_FORM.sub(r"/ (\1)", expression))
                if grouped is not None and _close(grouped, other, sign == "≈", _input_slack(expression, grouped, result)):
                    continue
            # "16^(1/5) = 2" is 1.74 rounded to no places: a root said to be a whole number is that number or it is wrong.
            root = other is result and sign == "=" and re.fullmatch(r"\d+\^\(.*[./].*\)", expression) and re.fullmatch(r"\d+", result)
            if root and abs(computed - int(result)) > 0.01 * max(1, int(result)) or not _close(computed, other, sign == "≈", _input_slack(expression, computed, result) if other is result else 0.0):
                problems.append({"claim": f"{expression} {sign} {result}", "computed": round(computed, 6), "stated": evaluate(other)})
    return problems + carried_problems(text) + substitution_problems(text) + derivative_problems(text) + factor_problems(text) + simplify_problems(text) + quiz_problems(text) + log_problems(text) + unit_problems(text) + sign_problems(text) + chain_problems(text) + expand_problems(text) + power_problems(text) + exponent_problems(text) + rearrange_problems(text) + combine_problems(text) + nature_problems(text) + result_problems(text) + said_problems(text)


_SAME_SIGN = (r"(?:(?:does|do|did)(?: not|n't|n’t) change sign|no (?:sign change|change (?:in|of) sign)|(?:has|have|is|are|keeps?) the same sign on (?:both|each) sides?|"
              r"(?:gradient|derivative|\\frac\{dy\}\{dx\}|f'\(\w\))\S*[^.\n]{0,40}?\b(?:is|stays?|remains?) (?:positive|negative) on (?:both|either) sides?)")


def nature_problems(text):
    """A stationary point called a maximum or minimum because the gradient keeps its sign, which makes it an inflection. Round
    31's differentiation said "Because the first derivative does not change sign ..., t = 0 is a local minimum rather than a
    stationary point of inflection"; the checking model worked both signs out as positive and agreed four times out of four."""
    problems = []
    for sentence in re.split(r"(?<=[a-z)$])[.!?](?=\s|$)|\n", text or ""):
        if re.search(r"(?i)mistake|\bwrong|incorrect|\berror|second derivative|f''|d\^2|\bif\b|\?", sentence):
            continue
        found = re.search(r"(?i)" + _SAME_SIGN + r".*?\b(?:is|has|have|gives|means|makes it|making it|forms|forming|must be)\s+(?:therefore |only |clearly )?(?:an? |the )?(?:local |relative )?(minimum|maximum|turning point)\b", sentence)
        if found and not re.search(r"(?i)\b(?:not|never|neither|nor|no)\s+(?:an? |the )?(?:local )?$", sentence[:found.start(1)]):
            problems.append({"claim": sentence.strip()[-160:], "computed": None, "stated": None,
                             "message": f"The working calls a stationary point a {found[1]} because the gradient does not change sign there. "
                                        "A maximum or minimum needs a change of sign; the same sign on both sides makes it a "
                                        "stationary point of inflection."})
    # The same example's rule: "For a stationary point of inflection, we require ... with a change in sign of $\\frac{dy}{dx}$".
    for found in re.finditer(r"(?i)point of inflection[^.\n]{0,120}\b(?:with|and) a (?:change (?:in|of) sign|sign change) (?:of|in) "
                             r"\$(?:\\frac\{dy\}\{dx\}|f'\(x\)|y')\$", text or ""):
        problems.append({"claim": found[0], "computed": None, "stated": None,
                         "message": "The working says a stationary point of inflection needs the first derivative to change sign. It needs "
                                    "the first derivative to keep its sign; the second derivative is the one that changes."})
    # And the tutor, asked about it: "For a stationary point of inflection, the first derivative must be zero and it must change sign".
    for found in re.finditer(r"(?i)point of inflection[^.;\n]{0,40}\bfirst derivative (?:must|has to|needs to)\b(?:(?!second|not)[^.;\n]){0,60}\bchange sign\b", text or ""):
        problems.append({"claim": found[0], "computed": None, "stated": None,
                         "message": "The working says the first derivative must change sign at a stationary point of inflection. It must keep "
                                    "its sign there; a change of sign makes a maximum or minimum."})
    return problems


def result_problems(text):
    """A linear equation and the value a sentence says it gives: round 31's correction of a common mistake said "$-2.5 - 2.5a = 0$,
    leading correctly to $a = 1$"."""
    problems = []
    for found in re.finditer(r"\$([^$=\n]+)=([^$=\n]+)\$[^$.;\n]{0,24}\b(?:gives|giving|gave|leads|leading|leads?|so|therefore|hence|thus)\b[^$.;\n]{0,20}"
                             r"\$([A-Za-z])\s*=\s*(-?[^$=\n]{1,20})\$(?!\s*(?:or|and|,)\s*\$)", text or ""):
        left, right, letter, stated = (part.strip() for part in found.groups())
        value, tree = evaluate(plain(stated)), _in_one_letter(f"({left})-({right})")
        if value is None or not tree or tree[0] is None or tree[1] != letter or re.fullmatch(r"[A-Za-z]", left):
            continue
        at = [_at(tree[0], x) for x in (0.0, 1.0, 2.0, 3.0)]
        if None in at or abs(slope := at[1] - at[0]) < 1e-9 or any(abs(at[0] + slope * n - v) > 1e-9 * max(1.0, abs(v)) for n, v in enumerate(at)):
            continue
        root = -at[0] / slope
        if not _close(root, plain(stated).strip(), True) and abs(root - value) > 0.01 * max(1.0, abs(root)):
            problems.append({"claim": f"{letter} = {stated}", "computed": None, "stated": None,
                             "message": f"${left} = {right}$ gives ${letter} = {_number(root)}$, not ${letter} = {stated}$."})
    return problems


def carried_problems(text):
    """A substitution whose value is given a line or two later: "$$m = \\frac{0.199^2 \\times 2.46}{4\\pi^2}$$", then
    "Substituting these values yields $m = 0.0246$ kg" (round 20's mechanics lesson; the sum is 0.00246)."""
    problems = []
    lines = [line for line in plain(text or "").splitlines() if line.strip()]
    for index, line in enumerate(lines):
        match = re.fullmatch(r"\s*([A-Za-z](?:_\{?\w+\}?)?)\s*=\s*([^=≈]+?)[\s.,]*", line)
        if not match or not _ARITH.match(match.group(2).replace("sqrt", "")) or not _has_operator(match.group(2)):
            continue
        computed = evaluate(match.group(2))
        if computed is None:
            continue
        for later in lines[index + 1:index + 3]:
            stated = re.search(r"(?<![\w\\])" + re.escape(match.group(1)) + r"\s*(=|≈)\s*(-?\d+(?:\.\d+)?)(?![\d.]*\s*[*/^+\-]\s*[\d(])", later)
            if stated:
                if not _close(computed, stated.group(2), stated.group(1) == "≈"):
                    problems.append({"claim": f"{match.group(1)} = {match.group(2).strip()} = {stated.group(2)}",
                                     "computed": round(computed, 6), "stated": evaluate(stated.group(2))})
                break
    return problems


def substitution_problems(text):
    """Numbers multiplied out wrongly beside a letter: round 29's answer key said "$12(2)x - 12(1) + 0 = 24x - 6$". A side that
    still shows a product of two numbers ("12(2)x") is being worked out, not solved, so a side after it in the same letter has
    to equal it. The leading terms have to agree too, which leaves an equation ("3(2)x = 5x + 4") alone."""
    problems = []
    for line in (text or "").splitlines():
        if re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            continue
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            pieces = re.split(r"=", re.sub(r"\\[,;:! ]", " ", math_text))
            for before, after in zip(pieces, pieces[1:]):
                if not re.search(r"\d\s*\(\s*-?\d+(?:\.\d+)?\s*\)", before) or not re.search(r"[A-Za-z]", after):
                    continue
                if _same_polynomial(before, after) is False:
                    first, second = _in_one_letter(before), _in_one_letter(after)
                    if not first or not second or first[0] is None or second[0] is None or first[1] != second[1]:
                        continue
                    far = _at(first[0], 1000.0), _at(second[0], 1000.0)
                    if None in far or abs(far[0] - far[1]) > 0.02 * max(1.0, abs(far[0])):
                        continue
                    problems.append({"claim": f"{before.strip()} = {after.strip()}", "computed": None, "stated": None,
                                     "message": f"The working states ${before.strip()} = {after.strip()}$, but multiplying it out "
                                                "again gives different terms."})
    return problems


_CALLS = {"exp": math.exp, "ln": math.log, "sin": math.sin, "cos": math.cos, "tan": math.tan, "sqrt": math.sqrt}
_X_TOKEN = re.compile(r"\s*(\d+\.?\d*|\.\d+|exp|ln|sin|cos|tan|sqrt|x|[-+*/^()])")
_SAMPLES = (-1.73, -0.61, 0.37, 0.83, 1.41, 2.29, 3.17)


def _value_at(node, x):
    if isinstance(node, ast.Expression):
        return _value_at(node.body, x)
    if isinstance(node, ast.Name) and node.id == "x":
        return x
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _value_at(node.operand, x)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _value_at(node.left, x), _value_at(node.right, x)
        if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e12):
            raise _Unsafe("power too large")
        value = _OPS[type(node.op)](left, right)
        if isinstance(value, complex):
            raise _Unsafe("not a real number")
        return value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _CALLS and len(node.args) == 1 and not node.keywords:
        return _CALLS[node.func.id](_value_at(node.args[0], x))
    raise _Unsafe(type(node).__name__)


_TYPED_DIVISOR = re.compile(r"/\s*(\d+\.?\d*\s*x(?:\s*\^\s*(?:\([^()]*\)|-?\d+\.?\d*))?)")      # "/ 2x", "/ 6x^2"


def function_of_x(latex, divisor=None):
    """A function of x written in LaTeX ("e^{-2x}(4 - 4x)", "-\\frac{1}{x^2} + 6x^{-4}") as a parsed expression, or None when it
    has anything else in it (another letter, a bracket it cannot read) or no x at all. A typed "12x^2 / 2x" can mean 12x^2 over
    2x or half of 12x^2 times x, so it is None as well unless divisor says which: "whole" for the first, "number" for the second."""
    text = plain(latex).replace("[", "(").replace("]", ")").replace("\\{", "(").replace("\\}", ")")
    text = re.sub(r"\\(ln|sin|cos|tan|exp)(?![A-Za-z])", r" \1 ", text)
    text = re.sub(r"(?<![A-Za-z])e\s*\^\s*\(", "exp(", text)
    text = re.sub(r"(?<![A-Za-z])e\s*\^\s*(x|\d)", r"exp(\1)", text)       # e^x; "e^2x" is e squared times x
    text = re.sub(r"(?<![A-Za-z])e(?![A-Za-z])", "exp(1)", text)
    text = re.sub(r"\b(ln|sin|cos|tan)\s+x(?![\w(^])", r"\1(x)", text)
    if _TYPED_DIVISOR.search(text):
        if divisor is None:
            return None
        if divisor == "whole":
            text = _TYPED_DIVISOR.sub(r"/(\1)", text)
    tokens, position = [], 0
    while position < len(text.rstrip()):
        match = _X_TOKEN.match(text, position)
        if not match:
            return None
        tokens.append(match.group(1))
        position = match.end()
    if "x" not in tokens:
        return None
    source = ""
    for index, token in enumerate(tokens):
        before = tokens[index - 1] if index else ""
        if before in _CALLS and token != "(":
            return None                  # "\sin 2x": which part is the argument is not clear
        if (before == "x" or before == ")" or re.fullmatch(r"[\d.]+", before)) and (token in ("x", "(") or token in _CALLS or re.fullmatch(r"[\d.]+", token)):
            if re.fullmatch(r"[\d.]+", before) and re.fullmatch(r"[\d.]+", token):
                return None
            source += "*"                # "4x", "e^{-2x}(4 - 4x)", "2(x + 1)": side by side is times
        source += "**" if token == "^" else token
    if len(source) > 300:
        return None
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError:
        return None
    return tree


def _at(tree, x):
    try:
        value = _value_at(tree, x)
    except (_Unsafe, ZeroDivisionError, OverflowError, ValueError, TypeError, RecursionError):
        return None
    return value if abs(value) < 1e8 else None


def _slope(tree, x, order):
    """The order-th derivative of the expression at x, by central differences."""
    h = 1e-5 if order == 1 else 1e-4
    points = [_at(tree, x + h), _at(tree, x), _at(tree, x - h)]
    if None in points:
        return None
    return (points[0] - points[2]) / (2 * h) if order == 1 else (points[0] - 2 * points[1] + points[2]) / h ** 2


def _derivative_name(piece):
    """("f", 1) for "f'(x)", ("y", 2) for "\\frac{d^2y}{dx^2}", ("f", 0) for "f(x)", or None."""
    name = re.sub(r"\s+", "", piece)
    name = re.sub(r"\^\{?((?:\\prime)+)\}?", lambda m: "'" * m.group(1).count("prime"), name).replace("\\prime", "'")
    # Round 35's Your Turns named their functions p(x) and y(x), so p'(x) = e^{4x}(8x^2 + 4x + 1), wrong, was marked correct.
    match = re.fullmatch(r"([A-Za-z])('{0,2})\(x\)", name) or re.fullmatch(r"(y)('{0,2})", name)
    if match:
        return match.group(1), len(match.group(2))
    match = re.fullmatch(r"\\d?frac\{d(?:\^\{?2\}?)?y\}\{dx(\^\{?2\}?)?\}|dy/dx", name)
    if match:
        return "y", 2 if match.group(1) else 1
    return None


def derivative_problems(text):
    """A stated derivative that is not the derivative of the function: round 20's "$f(x) = e^{-2x}(4 - 4x)$ ... $f'(x) =
    e^{-2x}(4 - 4x)$". Each f'(x), f''(x), dy/dx or d²y/dx² written as a function of x is compared, at several values of x, with
    the slope of the latest f(x) or y written before it. A common-mistakes section, or a line about a mistake, is left alone."""
    problems, known, section = [], {}, ""
    for line in (text or "").splitlines():
        heading = re.match(r"\s*#{1,6}\s*(.*)", line)
        if heading:
            section = heading.group(1)
        # A new section or numbered question has its own function: Hei Mahi "1. ... f(x) = 4x^3 ...", "3. ... f'(x) = 6x^{-2} ...".
        if heading or re.match(r"\s*\d{1,2}[.)]\s", line):
            known = {}
        if re.search(r"(?i)mistake|misconception|\berror|pitfall", section) or re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            continue
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            math_text = re.sub(r"\\[,;:! ]", " ", math_text)
            math_text = re.sub(r"\\text\{[^{}]*\}|\\(?:quad|qquad|implies|Rightarrow|Longrightarrow|therefore|approx|neq|ne|leq?|geq?)(?![A-Za-z])|[,;<>≈&]|\\\\", "\n", math_text)
            for chain in math_text.splitlines():
                pieces = chain.split("=")
                named = _derivative_name(pieces[0]) if len(pieces) > 1 else None
                if not named:
                    continue
                letter, order = named
                # Round 30's question gave f(x) and the learner wrote dy/dx: with one function about, both name it.
                if order and letter not in known and len(known) == 1 and {letter, *known} == {"f", "y"}:
                    letter = next(iter(known))
                for piece in pieces[1:]:
                    tree = function_of_x(piece)
                    if tree is None:
                        continue
                    if order == 0:
                        known[letter] = {0: tree}
                        continue
                    lower = max((k for k in known.get(letter, {}) if k < order), default=None)
                    if lower is None:
                        known.setdefault(letter, {})[order] = tree
                        continue
                    checked = []
                    for x in _SAMPLES:
                        slope, stated = _slope(known[letter][lower], x, order - lower), _at(tree, x)
                        if slope is not None and stated is not None:
                            checked.append((x, slope, stated, abs(slope - stated) > 1e-4 * max(1.0, abs(slope))))
                    wrong = [c for c in checked if c[3]]
                    function = re.sub(r"\s+", " ", pieces[0].strip())
                    if len(checked) >= 3 and len(wrong) * 2 > len(checked):
                        if any(p["claim"] == f"{function} = {piece.strip()}" for p in problems):
                            continue
                        x, slope, stated, _ = wrong[0]
                        problems.append({"claim": f"{function} = {piece.strip()}", "computed": slope, "stated": stated,
                                         "message": f"The working states {function} = {piece.strip()}, but that is not the derivative of what it "
                                                    f"differentiates: at x = {x:g} the derivative is {_number(slope)}, while this gives {_number(stated)}."})
                    elif len(checked) >= 3:
                        known[letter][order] = tree
    return problems


def _in_one_letter(latex, divisor=None):
    """function_of_x for an expression in one letter, which need not be x: "\\frac{4t}{3t^2}" is read with t as x. None when it has
    two letters, a word, or no letter at all."""
    bare = re.sub(r"\\[A-Za-z]+|\b(?:exp|ln|sin|cos|tan|sqrt)\b", " ", latex)
    letters = set(re.findall(r"(?<![A-Za-z])([A-Za-z])(?![A-Za-z])", bare)) - {"e"}
    if len(letters) != 1 or re.search(r"[A-Za-z]{2,}", bare):
        return None
    letter = letters.pop()
    return function_of_x(latex if letter == "x" else re.sub(r"(?<![\\A-Za-z])" + letter + r"(?![A-Za-z])", "x", latex), divisor), letter


def chain_problems(text):
    """A step in a chain of equals that changes the value: round 20's learner wrote "$\\frac{d^2y}{dx^2} =
    \\frac{-\\frac{1}{t^2}}{6t^2} = -\\frac{1}{6t^2}$" and was marked correct. In a chain that names what it works out ("y = ... =
    ...", "\\frac{dy}{dx} = ... = ..."), every step after the name is the same quantity, so two neighbouring steps in the same one
    letter have to agree at several values of it. An equation being solved ("2x + 3 = x + 5") has no name before it and is left
    alone, as is a line about a mistake."""
    problems = []
    for line in (text or "").splitlines():
        if re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            continue
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            math_text = re.sub(r"\\[,;:! ]", " ", math_text)
            math_text = re.sub(r"\\text\{[^{}]*\}|\\(?:quad|qquad|implies|Rightarrow|Longrightarrow|therefore|approx|neq|ne|leq?|geq?)(?![A-Za-z])|[,;<>≈&]|\\\\", "\n", math_text)
            for chain in math_text.splitlines():
                pieces = chain.split("=")
                name = re.sub(r"\s+", "", pieces[0])
                if len(pieces) < 3 or not (_derivative_name(pieces[0]) or re.fullmatch(
                        r"[A-Za-z](?:_\{?\w+\}?)?|[A-Za-z]'*\([A-Za-z]\)|d\^?2?[A-Za-z]/d[A-Za-z]\^?2?|\\d?frac\{d(?:\^\{?2\}?)?[A-Za-z]\}\{d[A-Za-z](?:\^\{?2\}?)?\}", name)):
                    continue
                for before, after in zip(pieces[1:], pieces[2:]):
                    # Round 33's learner typed "12t^2 / 2t = 6t", which is right, and lost the mark to the other reading of "/ 2t".
                    # The step is wrong only when it is wrong however it is read.
                    wrong = []
                    for one, other in ((a, b) for a in ("whole", "number") for b in ("whole", "number")):
                        first, second = _in_one_letter(before, one), _in_one_letter(after, other)
                        if not first or not second or first[0] is None or second[0] is None or first[1] != second[1]:
                            break
                        pairs = [(_at(first[0], x), _at(second[0], x)) for x in _SAMPLES]
                        pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
                        wrong.append(len(pairs) >= 3 and sum(abs(a - b) > 1e-6 * max(1.0, abs(a)) for a, b in pairs) * 2 > len(pairs))
                    if wrong and all(wrong):
                        problems.append({"claim": f"{before.strip()} = {after.strip()}", "computed": None, "stated": None,
                                         "message": f"The working states ${before.strip()} = {after.strip()}$, but the two sides are "
                                                    f"not equal: they give different values for the same {first[1]}."})
    return problems


def _with_values(side, letters, values):
    """A side in several letters as a function of x: the first letter becomes x and each other one a number in brackets.
    Letters side by side ("2px^2") are a product; a command or function name is left as it is."""
    names = dict(zip(letters[1:], (f"({value})" for value in values)), **{letters[0]: "x"})
    side = re.sub(r"\\[A-Za-z]+|sqrt|exp|ln|sin|cos|tan|[A-Za-z]", lambda m: names.get(m[0], m[0]), side)
    return function_of_x(side)


def expand_problems(text):
    """An expansion that is not the bracket it expands: round 21's learner wrote "Expand the left-hand side: ... -x(p - 1) = -px - x"
    and was marked correct, and the next lesson's recap carried its -(4p + 7)x. On a line that says expand, "bracket = terms" in
    the same letters has to agree at several values of them. With one letter the leading terms have to agree too, so an
    equation being solved ("2(x + 3) = x + 10") is left alone."""
    problems = []
    for line in (text or "").splitlines():
        if not re.search(r"(?i)\bexpand", line) or re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            continue
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            pieces = re.sub(r"\\[,;:! ]", " ", math_text).split("=")
            if len(pieces) != 2 or "(" not in pieces[0] or "(" in pieces[1]:
                continue
            # Letters side by side are a product ("-px"); a run of four or more is a word.
            bare = [re.sub(r"\\text\{[^{}]*\}|\\[A-Za-z]+|sqrt|exp|ln|sin|cos|tan", " ", side) for side in pieces]
            if any(re.search(r"[A-Za-z]{4,}", side) for side in bare):
                continue
            letters = [sorted(set(re.findall(r"[A-Za-z]", side)) - {"e"}) for side in bare]
            if not letters[0] or letters[0] != letters[1] or len(letters[0]) > 3:
                continue
            names = sorted(letters[0], key=lambda letter: letter != "x")
            pairs = []
            for shift in (0.29, 1.13, -0.71):
                values = [round(shift + 0.47 * n, 2) for n in range(1, len(names))]
                left, right = _with_values(pieces[0], names, values), _with_values(pieces[1], names, values)
                if left is None or right is None:
                    break
                pairs += [(_at(left, x), _at(right, x)) for x in _SAMPLES]
                if len(names) == 1:
                    far = (_at(left, 1000.0), _at(right, 1000.0))
                    if None in far or abs(far[0] - far[1]) > 0.05 * max(1.0, abs(far[0])):
                        pairs = []
                        break
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            if len(pairs) >= 5 and sum(abs(a - b) > 1e-6 * max(1.0, abs(a)) for a, b in pairs) * 2 > len(pairs):
                problems.append({"claim": f"{pieces[0].strip()} = {pieces[1].strip()}", "computed": None, "stated": None,
                                 "message": f"The working expands ${pieces[0].strip()}$ as ${pieces[1].strip()}$, but they are "
                                            f"not equal: expanding it again gives different terms."})
    return problems


def _same_polynomial(first, second):
    """True when two polynomials in at most three letters ("-4kx + -3kx", "-7kx") agree at several values of them, False when
    they differ, None when either cannot be read."""
    letters = sorted(set(re.findall(r"[A-Za-z]", first + second)) - {"e"}, key=lambda letter: letter != "x")
    if not letters or len(letters) > 3 or _polynomial_letters(first) is None or _polynomial_letters(second) is None:
        return None
    pieces = [f"({first}) + 0{letters[0]}", f"({second}) + 0{letters[0]}"]
    differ = total = 0
    for shift in (0.29, 1.13, -0.71):
        values = [round(shift + 0.47 * n, 2) for n in range(1, len(letters))]
        trees = [_with_values(piece, letters, values) for piece in pieces]
        if None in trees:
            return None
        for x in _SAMPLES:
            a, b = _at(trees[0], x), _at(trees[1], x)
            if a is not None and b is not None:
                total += 1
                differ += abs(a - b) > 1e-6 * max(1.0, abs(a))
    return None if total < 5 else differ * 2 <= total


def combine_problems(text):
    """Like terms combined wrongly in prose: round 25's marker wrote that the learner "combined $-4kx$ and $-3kx$ as $-7kx$
    instead of $-6kx$", and marked a right k = 3/7 wrong for it. The checks above read only "=" between numbers."""
    problems = []
    flat = re.sub(r"\\[,;:! ]", " ", text or "")
    for match in re.finditer(r"(?i)\bcombin\w*\s+\$([^$]+)\$\s+and\s+\$([^$]+)\$\s+(?:as|into|to get|to give|to)\s+\$([^$]+)\$"
                             r"\s*,?\s*(?:instead of|rather than|not)\s+\$([^$]+)\$", flat):
        a, b, stated, other = (piece.strip() for piece in match.groups())
        total = f"({a}) + ({b})"
        if _same_polynomial(total, stated) and _same_polynomial(total, other) is False:
            problems.append({"claim": f"{a} + {b} = {other}", "computed": None, "stated": None,
                             "message": f"${a}$ and ${b}$ combine to ${stated}$, not ${other}$."})
    for line in flat.splitlines():
        for match in re.finditer(r"(?i)\b(?:collect\w*|combin\w*|group\w*)\b[^$]{0,40}?\b(?:correctly\s+)?(?:gives|is|makes|comes to)\s+\$([^$]+)\$", line):
            before = [chunk for chunk in re.findall(r"\$([^$]+)\$", line[:match.start()])
                      if len(re.findall(r"[^\s^(+\-]\s*[+\-]", chunk.split("=")[0])) >= 2]
            if before:
                source, stated = before[-1].split("=")[0].strip(), match[1].strip()
                if _same_polynomial(source, stated) is False:
                    problems.append({"claim": f"{source} = {stated}", "computed": None, "stated": None,
                                     "message": f"Collecting ${source}$ gives ${stated}$ in the working, but they are not equal."})
    return problems


def _polynomial_letters(side):
    """The letters of a side that is a polynomial in at most three of them ("(x^2 - 2x)(p + 4)"), or None: a fraction, root, word,
    function or negative power is not one."""
    if re.search(r"\\(?!cdot|times)[A-Za-z]+|/|sqrt|\^\s*\{?\s*[-.(]|[A-Za-z]{4,}|\|", side):
        return None
    letters = sorted(set(re.findall(r"[A-Za-z]", side)) - {"e"})
    return letters if 0 < len(letters) <= 3 and "e" not in re.findall(r"[A-Za-z]", side) else None


def _one_term_changed(before, after, names):
    """True when after is k times before except for one term: after - k * before is one nonzero monomial (-24, 3px) at several
    values of the letters. Two different equations ("2x + 1 = 0" after "x - 3 = 0") differ by more than one term."""
    points = []
    for shift in (0.29, 1.13, -0.71):
        values = [round(shift + 0.47 * n, 2) for n in range(1, len(names))]
        first, second = _with_values(before, names, values), _with_values(after, names, values)
        if first is None or second is None:
            return False
        for x in _SAMPLES:
            a, b = _at(first, x), _at(second, x)
            if a is not None and b is not None and abs(a) > 1e-6:
                points.append(([x] + values, a, b))
    if len(points) < 8:
        return False
    for powers in itertools.product(range(4), repeat=len(names)):
        if sum(powers) > 3:
            continue
        rows = [(a, math.prod(v ** n for v, n in zip(point, powers)), b) for point, a, b in points]
        # b = k * a + c * m from the two points furthest apart, then checked at every point.
        (a1, m1, b1), (a2, m2, b2) = rows[0], rows[-1]
        det = a1 * m2 - a2 * m1
        if abs(det) < 1e-9:
            continue
        k, c = (b1 * m2 - b2 * m1) / det, (a1 * b2 - a2 * b1) / det
        if abs(k) > 1e-6 and abs(c) > 1e-6 and all(abs(k * a + c * m - b) < 1e-6 * max(1.0, abs(b)) for a, m, b in rows):
            return True
    return False


def rearrange_problems(text):
    """A rearrangement to "... = 0" that is not the equation it came from: round 24's learner cross-multiplied to
    "(x^2 - 2x)(p + 4) = (5x + 3)(p - 4)", then wrote "Move the right side to the left: px^2 + 4x^2 - 2px - 8x - 5px + 20x - 3p - 12
    = 0", moving +3p - 12 across as -3p - 12, and was marked correct. On a line that says the terms are moved, collected or put in
    standard form, left - right has to be a constant multiple of the latest polynomial equation in the same letters before it,
    at several values of them, and differ from it by one term. A heading or a line about a mistake starts afresh."""
    problems, last = [], None
    for line in (text or "").splitlines():
        if re.match(r"\s*#{1,6}\s", line) or re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            last = None
            continue
        moved = re.search(r"(?i)\b(?:mov(?:e|es|ed|ing)|rearrang\w*|collect\w*|bring\w*|subtract\w*|standard form|one side|across)\b", line)
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            math_text = re.sub(r"\\[,;:! ]", " ", math_text)
            for equation in re.split(r"\\(?:quad|qquad|implies|Rightarrow|therefore)(?![A-Za-z])|[,;]|\\\\|\\text\{[^{}]*\}", math_text):
                sides = equation.split("=")
                if len(sides) != 2 or re.fullmatch(r"\s*[A-Za-z]\s*", sides[0]):
                    continue
                # A number side ("= 6") has no letters; anything else that is not a polynomial breaks the chain.
                letters = [[] if re.fullmatch(r"\s*-?\s*\d+(?:\.\d+)?\s*", side) else _polynomial_letters(side) for side in sides]
                if None in letters or not (letters[0] or letters[1]):
                    last = None
                    continue
                names = sorted(set(letters[0]) | set(letters[1]), key=lambda letter: letter != "x")
                difference = f"({sides[0]}) - ({sides[1]})"
                # Any two lines "ax + b" are k times each other plus a number, so the rearranged side needs three terms or more.
                if moved and sides[1].strip() == "0" and last and last[0] == names \
                        and len(re.findall(r"[^\s^(+\-]\s*[+\-]", re.sub(r"\([^()]*\)|\{[^{}]*\}", "()", sides[0]))) >= 2 \
                        and _one_term_changed(last[1], difference, names):
                    problems.append({"claim": f"{last[2]} -> {equation.strip()}", "computed": None, "stated": None,
                                     "message": f"The working rearranges ${last[2]}$ as ${equation.strip()}$, but they are not "
                                                f"the same equation: a term changed when it was moved across.",
                                     "right": last[1]})
                # An equation already "= 0" (a factor, a second equation) is not one whose terms are then moved.
                last = (names, difference, equation.strip()) if sides[1].strip() != "0" else None
    return problems


def _top_level_sum(side):
    """True when a side adds or subtracts terms outside every bracket ("4W^2 + W^2"); a leading sign and "W^{-2}" do not count."""
    flat = side
    for _ in range(6):
        flat = re.sub(r"\([^()]*\)|\{[^{}]*\}", "()", flat)
    return bool(re.search(r"[^\s^*/(+\-]\s*[+\-]", flat.strip()))


def power_problems(text):
    """A power or product of one term that changes its value: round 23's learner wrote "(4W)^2 = 4W^2" and was marked correct.
    When neither side adds terms and both are in the same one letter, the two sides have to be equal, so a constant ratio
    other than 1 between them at several values of the letter is an error. An equation being solved ("3x^2 = 12x") has a
    ratio that changes with the letter and is left alone, as is a line about a mistake."""
    problems = []
    for line in (text or "").splitlines():
        if re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            continue
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            pieces = re.sub(r"\\[,;:! ]", " ", math_text).split("=")
            for before, after in zip(pieces, pieces[1:]):
                # "R1" and "R2" are names of their own, not R times a number.
                if _top_level_sum(before) or _top_level_sum(after) or "(" not in before + after and "^" not in before + after \
                        or re.search(r"[A-Za-z]\d", before + after):
                    continue
                first, second = _in_one_letter(before), _in_one_letter(after)
                if not first or not second or first[0] is None or second[0] is None or first[1] != second[1]:
                    continue
                ratios = [(_at(first[0], x), _at(second[0], x)) for x in _SAMPLES]
                ratios = [a / b for a, b in ratios if a is not None and b is not None and abs(b) > 1e-9]
                if len(ratios) >= 3 and abs(ratios[0]) > 1e-6 and max(ratios) - min(ratios) <= 1e-6 * max(abs(r) for r in ratios) \
                        and abs(ratios[0] - 1) > 1e-6:
                    problems.append({"claim": f"{before.strip()} = {after.strip()}", "computed": None, "stated": None,
                                     "message": f"The working states ${before.strip()} = {after.strip()}$, but the left side is "
                                                f"{_number(ratios[0])} times the right for every {first[1]}, so they are not equal."})
    return problems


def exponent_problems(text):
    """A power whose own index is worked out wrongly: round 32's tutor wrote "4 \\times \\frac{2}{3}x^{\\frac{2}{3} - 1} =
    \\frac{8}{3}x^{-\\frac{2}{3}}", where the index is -1/3."""
    problems = []
    power = re.compile(r"([A-Za-z])\s*\^\s*\{((?:[^{}]|\{[^{}]*\})*)\}")
    for line in (text or "").splitlines():
        if re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            continue
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            pieces = math_text.split("=")
            for before, after in zip(pieces, pieces[1:]):
                first, second = power.findall(before), power.findall(after)
                # One power of the same letter on each side, and nothing added to it, so the two indices have to agree.
                outside = [power.sub("", side) for side in (before, after)]
                if len(first) != 1 or len(second) != 1 or first[0][0] != second[0][0] or any(
                        re.search(r"[+(]|(?<=[\w}])\s*-", side) or re.search(rf"(?<![A-Za-z\\]){first[0][0]}(?![A-Za-z])", side) for side in outside):
                    continue
                if not re.search(r"[+\-]\s*[\d\\]", first[0][1].strip()[1:]):
                    continue
                worked, stated = evaluate(plain(first[0][1]).strip()), evaluate(plain(second[0][1]).strip())
                if worked is not None and stated is not None and abs(worked - stated) > 1e-6 + 0.005 * (("." in second[0][1])):
                    problems.append({"claim": f"{before.strip()} = {after.strip()}", "computed": None, "stated": None,
                                     "message": f"The index ${first[0][1].strip()}$ comes to {_number(worked)}, not ${second[0][1].strip()}$, so "
                                                f"${before.strip()} = {after.strip()}$ is wrong."})
    return problems


def solve_problems(text):
    """A solution that does not solve the equation before it: round 23's learner went from "$-3 = 5x$" to "$x = 3/5$" and was
    marked correct. Each "letter = number" is checked against the latest linear equation in that letter before it; a heading,
    a numbered item, a line about a mistake or any other equation starts afresh, and a line with "or", ± or an inequality
    (two answers, or none exact) or a trial value ("try x = 2") is left alone."""
    problems, last, seen = [], None, set()
    for line in (text or "").splitlines():
        if re.match(r"\s*#{1,6}\s", line) or re.match(r"\s*\d{1,2}[.)]\s", line) or re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            last = None
            continue
        if re.search(r"(?i)\bor\b|±|\\pm|\\[lg]eq?\b|[<>≤≥]|\b(?:if|try|trying|suppose|guess|test|check|checking|verify|when|at)\b", line):
            continue
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            pieces = re.sub(r"\\[,;:! ]", " ", math_text).split("=")
            if len(pieces) != 2:
                last = None
                continue
            left, right = pieces[0].strip(), pieces[1].strip()
            value = evaluate(plain(right)) if re.fullmatch(r"[A-Za-z]", left) else None
            if value is not None:
                if last and last[1] == left and not _close(last[0], plain(right).strip(), "≈" in right or "approx" in right) \
                        and abs(last[0] - value) > 1e-6 * max(1.0, abs(value)) and (last[2], math_text) not in seen:
                    seen.add((last[2], math_text))
                    problems.append({"claim": f"{left} = {right}", "computed": None, "stated": None,
                                     "message": f"The working solves ${last[2]}$ as ${left} = {right}$, but that equation gives "
                                                f"${left} = {_number(last[0])}$."})
                continue
            found = _in_one_letter(f"({left})-({right})")
            before, last = last, None
            if not found or found[0] is None:
                continue
            values = [_at(found[0], x) for x in (0.0, 1.0, 2.0, 3.0)]
            if None in values:
                continue
            slope = values[1] - values[0]
            if abs(slope) > 1e-9 and all(abs(values[0] + slope * n - v) <= 1e-9 * max(1.0, abs(v)) for n, v in enumerate(values)):
                last = (-values[0] / slope, found[1], f"{left} = {right}", abs(slope))
                # Round 24's learner took "3x - 2 = 4" to "3x = 2": a step that keeps the letter's term and leaves it alone on
                # one side has to keep the root too.
                alone = any(evaluate(plain(a)) is not None and not _top_level_sum(b) for a, b in ((left, right), (right, left)))
                if before and alone and before[1] == found[1] and abs(before[3] - abs(slope)) <= 1e-9 * abs(slope)                         and abs(before[0] - last[0]) > 1e-6 * max(1.0, abs(last[0])) and (before[2], math_text) not in seen:
                    seen.add((before[2], math_text))
                    problems.append({"claim": f"{left} = {right}", "computed": None, "stated": None,
                                     "message": f"The working takes ${before[2]}$ to ${left} = {right}$, but the first gives "
                                                f"${found[1]} = {_number(before[0])}$ and the second ${found[1]} = {_number(last[0])}$."})
    return problems


def _equations_to_zero(text):
    """Each "polynomial = 0" in $...$, as (its left side, where it starts, where it ends)."""
    for match in re.finditer(r"\$\$?([^$]+)\$\$?", text or ""):
        pieces = re.sub(r"\\[,;:! ]", " ", match[1]).split("=")
        if len(pieces) == 2 and pieces[1].strip() == "0" and _polynomial_letters(pieces[0]):
            yield pieces[0].strip(), match.start(), match.end()


def _same_equation(first, second):
    """Whether "first = 0" and "second = 0" are the same equation in one letter: one is a constant times the other."""
    trees = [function_of_x(first), function_of_x(second)]
    if None in trees:
        return False
    pairs = [(_at(trees[0], x), _at(trees[1], x)) for x in _SAMPLES]
    ratios = [b / a for a, b in pairs if a is not None and b is not None and abs(a) > 1e-6]
    return len(ratios) >= 3 and abs(ratios[0]) > 1e-6 and max(ratios) - min(ratios) <= 1e-6 * max(1.0, abs(ratios[0]))


def _rearranged_later(problem, text):
    """True when the learner goes on to the right form of an equation first rearranged wrongly: round 33's wrote 3x^2 - 15x - 12 = 0,
    "but the roots came out messy, so I rechecked the signs", then 3x^2 - 15x + 12 = 0, and was marked down for the first try."""
    wrong = problem["claim"].split(" -> ")[-1].split("=")[0].strip()
    right, seen = problem.get("right"), False
    for side, _, _ in _equations_to_zero(text):
        if right and seen and _same_equation(right, side):
            return True
        seen = seen or side == wrong
    return False


def collect_problems(text):
    """Like terms added wrongly in an equation: round 33's learner wrote "x^2 - 6x + 6 + 1 = 0, which I wrote as x^2 - 6x + 5 = 0"
    and was marked correct. Compared only when the first has two plain numbers to add and the next equation follows directly."""
    problems, found = [], list(_equations_to_zero(text))
    for (before, _, end), (after, start, _) in zip(found, found[1:]):
        between = text[end:start]
        plain_numbers = re.findall(r"(?:^|[+\-])\s*\d+(?:\.\d+)?\s*(?=$|[+\-])", before)
        if len(plain_numbers) >= 2 and "(" not in before and "(" not in after and len(between) < 60 and "\n" not in between.strip() \
                and re.search(r"[A-Za-z]\s*\^", after) and not _same_equation(before, after) \
                and _one_term_changed(before, after, _polynomial_letters(before)):
            problems.append({"claim": f"{before} -> {after}", "computed": None, "stated": None, "right": before,
                             "message": f"The working goes from ${before} = 0$ to ${after} = 0$, but they are not the same equation: "
                                        f"the plain numbers were added wrongly."})
    return problems


def point_problems(question, answer):
    """A final point that is not on a graph the question gives: round 33's learner gave (1, 0) and (5, 4) for where y = x^2 - 5x + 6
    meets y = x - 1, and was marked correct. Whole-number points only, since a rounded one never fits exactly."""
    if not re.search(r"(?i)simultaneous|intersect|\bmeets?\b", question or ""):
        return []
    sides = []
    for math_text in re.findall(r"\$\$?([^$]+)\$\$?", question):
        pieces = math_text.split("=")
        if len(pieces) == 2 and all(re.fullmatch(r"\s*-?\s*\d+(?:\.\d+)?\s*", p) or set(_polynomial_letters(p) or "?") <= {"x", "y"} for p in pieces) \
                and re.search(r"y", math_text) and re.search(r"x", math_text):
            sides.append((math_text.strip(), f"({pieces[0]}) - ({pieces[1]})"))
    final = re.split(r"(?i)\bfinal answer\b", answer or "")
    if len(sides) != 2 or len(final) < 2:
        return []
    for x, y in re.findall(r"\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)", final[-1]):
        for equation, difference in sides:
            tree = _with_values(f"{difference} + 0x", ["x", "y"], [int(y)])
            off = _at(tree, int(x)) if tree is not None else None
            if off is not None and abs(off) > 1e-6:
                return [{"claim": f"({x}, {y})", "computed": None, "stated": None,
                         "message": f"The final point $({x}, {y})$ does not fit ${equation}$: putting $x = {x}$ and $y = {y}$ in does "
                                    f"not make the two sides equal, so a step before it is wrong."}]
    return []


_SCALES = {"hundreds": 100, "thousands": 1000, "millions": 1000000}


def scale_problems(question, answer):
    """An amount turned into dollars by the wrong scale: round 34's P was in hundreds of dollars, and the learner's P = 8 became
    "8 x $1,000 = $8,000", marked correct."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", (answer or "").replace("\\$", "").replace("$", "").replace("{,}", ""))
    scales = {letter: _SCALES[word.lower()] for letter, word in
              re.findall(r"(?<![A-Za-z\\])([A-Za-z])\$?,?\s*\(?(?:is |measured |given )*in (hundreds|thousands|millions) of dollars", question or "")}
    # Only amounts written as money: a "-50 + 80 - 24" in a check is not fifty dollars.
    money = re.sub(r"(?<=\d)(?:,|\{,\})(?=\d{3})", "", answer or "")
    amounts = {float(n or m) for n, m in re.findall(r"\$\s?(\d+(?:\.\d+)?)(?![\d.]*\s*[-+^(])|(?<![\w.])(\d+(?:\.\d+)?)\s*dollars\b", money)}
    values = {letter: found[-1] for letter in scales
              if (found := re.findall(r"(?<![A-Za-z])" + letter + r"\s*=(?:[^\n.;]|\.(?=\d))*?(?<![\w.^(/*])(\d+(?:\.\d+)?)(?=\s*(?:[.,;]?(?:\s+[A-Z(]|\s*$)|,|;))", text, re.M))}
    right = {round(float(v) * scales[letter], 6) for letter, v in values.items()}
    for letter, value in values.items():
        want = round(float(value) * scales[letter], 6)
        if want in amounts or not float(value):
            continue
        for scale in (10, 100, 1000, 10000, 1000000):
            got = round(float(value) * scale, 6)
            if scale != scales[letter] and got in amounts and got not in right:
                return [{"claim": f"{letter} = {value} is ${got:g}", "computed": want, "stated": got,
                         "message": f"{letter} is in {next(w for w, s in _SCALES.items() if s == scales[letter])} of dollars, so {letter} = {value} "
                                    f"is {value} x {scales[letter]} = {want:g} dollars, not {got:g} dollars."}]
    return []


def decay_problems(answer):
    """Round 35's learner wrote three days running that an exponential graph "grows or decays faster and faster", and was marked correct."""
    if re.search(r"(?i)\bdecays? (?:away )?(?:faster and faster|more and more quickly|quicker and quicker)\b(?![^.\n]{0,30}\bslow)", answer or ""):
        message = "An exponential that decays does not decay faster and faster: it falls more and more slowly, levelling off at its asymptote (only growth speeds up)."
        return [{"claim": message, "computed": None, "stated": None, "message": message}]
    return []


def code_problems(answer):
    """A JUnit test that cannot run: round 33's learner left @Test off one test and its import out of another, and both were marked
    correct. An answer that shows no import lines is a part of a file, so a missing import is not held against it."""
    text, problems = answer or "", []
    if not re.search(r"\bassert(?:Equals|True|False|Throws|NotNull|Null|ArrayEquals|All)\s*\(", text) or not re.search(r"\bvoid\s+\w+\s*\(", text):
        return []
    imports = re.findall(r"\bimport\s+(?:static\s+)?org\.junit[\w.*]*", text)
    if re.search(r"@Test\b", text) and imports and not any(re.search(r"org\.junit(?:\.jupiter\.api)?\.(?:Test\b|\*)", i) for i in imports if "static" not in i):
        problems.append("The test class uses @Test but never imports it (import org.junit.jupiter.api.Test;), so it does not compile.")
    if imports and not re.search(r"@(?:\w*Test|TestFactory)\b", text):
        name = re.search(r"\bvoid\s+(?!main\b)(\w+)\s*\([^)]*\)\s*(?:throws\s+\w+\s*)?\{[^{}]*?\bassert", text)
        if name:
            problems.append(f"The method {name[1]} has no @Test above it, so JUnit never runs it and it checks nothing.")
    return [{"claim": message, "computed": None, "stated": None, "message": message} for message in problems]


def factor_problems(text):
    """A factorised form that is not the expression it factorises: round 20's "$$-x^2 + 6 = 0$$ Factorise the expression by
    taking out $x^2$: $$x^2(6 - x^2) = 0$$". After a line that says it factorises, the next "... = 0" has to be a constant
    times the latest "... = 0" before it, checked at several values of x."""
    problems, last, pending = [], None, 0
    for line in (text or "").splitlines():
        if re.match(r"\s*#{1,6}\s", line) or re.match(r"\s*\d{1,2}[.)]\s", line):
            last, pending = None, 0
        says = re.search(r"(?i)factori[sz]|taking out|take out|factor out", line)
        if re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of", line):
            says = None
        named = here = False
        for match in re.finditer(r"\$\$?([^$]+)\$\$?", line):
            pieces = re.sub(r"\\[,;:! ]", " ", match.group(1)).split("=")
            tree = function_of_x(pieces[0]) if len(pieces) == 2 and pieces[1].strip() == "0" else None
            if tree is None:
                continue
            # "Factorise $x^2 - 5x + 6 = 0$:" names the equation to factorise, so only one on a later line is its factorised form.
            same_line = says and match.start() > says.end()
            # A factorised form has brackets; "$x - 2 = 0$" after "$(x - 2)(x + 7) = 0$" is the zero-product step.
            if (pending or same_line) and last and "(" in pieces[0]:
                ratios = []
                for x in _SAMPLES:
                    before, after = _at(last[0], x), _at(tree, x)
                    if before is not None and after is not None and abs(before) > 1e-6:
                        ratios.append(after / before)
                differs = len(ratios) >= 3 and max(ratios) - min(ratios) > 1e-6 * max(1.0, max(abs(r) for r in ratios))
                # Round 27's "the cubic $3x^3 - 5x^2 - 14x - 5 = 0$ given that one factorisation starts with
                # $(3x - 1)(x^2 - 2x - 8) = 0$" named the equation before the word.
                if differs and (pending or named or here):
                    problems.append({"claim": f"{pieces[0].strip()} = 0", "computed": None, "stated": None,
                                     "message": f"The working factorises ${last[1]} = 0$ as ${pieces[0].strip()} = 0$, but that "
                                                f"is not the same expression: expanding it does not give back ${last[1]}$."})
                if not differs or pending or named:
                    says, pending = None, 0
            # "Factorise $x^2 + 5x + 6 = 0$ to get $(x + 2)(x + 3) = 0$": the first names it, the next factorises it.
            named = bool(says and match.start() > says.end() and not pending)
            last = (tree, pieces[0].strip())
            here = True
        # The factorised form is on one of the next two lines.
        pending = 3 if says and last else max(pending - 1, 0)
    return problems


def _samples(*trees):
    """The values of x to compare at: only the positive ones when a side has a root power such as ^{-0.5}, since index laws
    for those hold for positive x (round 26's $(81x^6)^{-0.5} = \\frac{1}{9x^3}$ is $\\frac{1}{9|x|^3}$ for negative x)."""
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
                exponent = node.right.operand if isinstance(node.right, ast.UnaryOp) else node.right
                if not isinstance(exponent, ast.Constant) or not float(exponent.value).is_integer():
                    return tuple(x for x in _SAMPLES if x > 0)
    return _SAMPLES


def simplify_problems(text):
    """A simplified form that is not the expression it simplifies: round 20's "Simplify $\\frac{3x^2 - 14x - 5}{x(5 + 3x)}$"
    factorised the top as $(3x + 1)(x - 5)$, then cancelled $(3x + 5)$ from another fraction and ended "Final Answer:
    $\\frac{3x + 5}{x}$". The final answer after a "Simplify $...$" has to have the same value at several values of x."""
    problems, asked = [], None
    for line in (text or "").splitlines():
        if re.match(r"\s*#{1,6}\s", line):
            asked = None
        question = re.search(r"(?i)\bsimplify\b[^$\n]*\$\$?([^$]+)\$", line)
        final = re.search(r"(?i)final answer\W*\$\$?([^$]+)\$", line)
        # "- Step 4: ... or simplify $...$" is the working, not the question it answers.
        if question and not final and not re.match(r"(?i)\s*(?:[-*]|\d{1,2}[.)]|step\b)", line):
            tree = function_of_x(question.group(1).split("=")[-1])
            asked = (tree, question.group(1).strip()) if tree else None
        elif final and asked:
            stated = final.group(1).split("=")[-1].strip()
            tree = function_of_x(stated)
            pairs = [(_at(asked[0], x), _at(tree, x)) for x in _samples(asked[0], tree)] if tree else []
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            if len(pairs) >= 3 and any(abs(a - b) > 1e-6 * max(1.0, abs(a)) for a, b in pairs):
                problems.append({"claim": stated, "computed": None, "stated": None,
                                 "message": f"The working simplifies ${asked[1]}$ to ${stated}$, but they are not equal: "
                                            f"they give different values for the same $x$."})
            asked = None
    return problems


def said_problems(text):
    """"$A$, which expands to $B$" where B is another expression: round 35's tutor wrote (3x^2 - 1)(1) - (6x)(x - 2) as -3x^2 + 12x + 1."""
    problems = []
    for m in re.finditer(r"\$([^$\n]+)\$,?\s+(?:which |that |and |it |this )?(?:expands|simplifies|multiplies out|works out)(?: and (?:expands|simplifies))? (?:to|as|to give)\s+\$([^$\n]+)\$", text or ""):
        sentence = re.split(r"[.!?]\s", text[:m.start()])[-1]
        if re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of|\byou wrote\b", sentence[-160:]) or "=" in m[2]:
            continue
        before = re.sub(r"\\[,;:! ]", " ", m[1]).split("=")[-1]
        first, second = _in_one_letter(before), _in_one_letter(re.sub(r"\\[,;:! ]", " ", m[2]))
        if not first or not second or first[0] is None or second[0] is None or first[1] != second[1]:
            continue
        pairs = [(a, b) for a, b in ((_at(first[0], x), _at(second[0], x)) for x in _SAMPLES) if a is not None and b is not None]
        if len(pairs) >= 3 and sum(abs(a - b) > 1e-6 * max(1.0, abs(a)) for a, b in pairs) * 2 > len(pairs):
            problems.append({"claim": f"{before.strip()} = {m[2].strip()}", "computed": None, "stated": None,
                             "message": f"${before.strip()}$ does not come to ${m[2].strip()}$: they give different values for the same {first[1]}."})
    return problems


def log_problems(text):
    """The definition of a logarithm given wrongly: round 34's Your Turn gave "\\log_b(a) = c \\iff b^c = c"."""
    problems = []
    for m in re.finditer(r"\\log_\{?([a-z])\}?\s*(?:\(\s*([A-Za-z])\s*\)|([A-Za-z]))\s*=\s*([A-Za-z])\s*\\(?:iff|Leftrightarrow|implies|Rightarrow)\s*"
                         r"([a-z])\^\{?([A-Za-z])\}?\s*=\s*([A-Za-z])(?![\w^(])", text or ""):
        base, value, power = m[1], m[2] or m[3], m[4]
        if (m[5], m[6], m[7]) != (base, power, value):
            problems.append({"claim": m[0], "computed": None, "stated": None,
                             "message": f"${m[0]}$ is not the definition of a logarithm: it should be ${base}^{power} = {value}$."})
    return problems


def _linear_root(equation):
    """(root, letter) of a linear equation in one letter written out in full, or None."""
    pieces = re.sub(r"\\[,;:! ]", " ", equation).split("=")
    found = _in_one_letter(f"({pieces[0]})-({pieces[1]})") if len(pieces) == 2 and all(p.strip() for p in pieces) else None
    if not found or found[0] is None:
        return None
    values = [_at(found[0], x) for x in (0.0, 1.0, 2.0, 3.0)]
    if None in values or abs(values[1] - values[0]) < 1e-9:
        return None
    slope = values[1] - values[0]
    if any(abs(values[0] + slope * n - v) > 1e-9 * max(1.0, abs(v)) for n, v in enumerate(values)):
        return None
    return -values[0] / slope, found[1]


def quiz_problems(text):
    """A Hei Mahi answer that is not the expression its question rewrites: round 20's "1. Expand $-3(5x - 4)$" was answered
    "1. $-12x + 12$: multiplying $-3$ by $5x$ gives $-15x$". Each numbered question that says expand, simplify or factorise is
    matched with the answer of the same number, and the answer's first maths has to have the same value at several values of x."""
    asked, answers, part = {}, {}, None
    equations, lines = {}, {}
    for line in (text or "").splitlines():
        heading = re.match(r"\s*#{1,6}\s*(.*)", line)
        if heading:
            title = heading.group(1).lower()
            part = "answers" if "hei mahi" in title and "answer" in title else "questions" if "hei mahi" in title else None
            continue
        item = re.match(r"\s*(\d{1,2})[.)]\s+(.*)", line)
        if not part or not item:
            continue
        maths = re.findall(r"\$\$?([^$]+)\$", item.group(2))
        if part == "questions" and re.match(r"(?i)\W*(?:solve|find)\b", item.group(2)) and len(maths) == 1 and (root := _linear_root(maths[0])):
            equations[item.group(1)] = (*root, maths[0].strip())
        elif part == "answers":
            lines[item.group(1)] = (item.group(2), maths)
        if part == "questions" and re.match(
                r"(?i)\W*(?:expand|simplify|factori[sz]e|(?:find|write|give|state)\b[^$]{0,40}\bfactori[sz]ed form)\b", item.group(2)) and maths and "=" not in maths[0]:
            tree = function_of_x(maths[0])
            if tree:
                asked[item.group(1)] = (tree, maths[0].strip())
        elif part == "answers" and maths:
            answers[item.group(1)] = maths[0].split("=")[-1].strip()
    problems = []
    for number, (tree, question) in asked.items():
        stated = answers.get(number)
        answer = function_of_x(stated) if stated else None
        pairs = [(_at(tree, x), _at(answer, x)) for x in _samples(tree, answer)] if answer else []
        pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
        if len(pairs) >= 3 and any(abs(a - b) > 1e-6 * max(1.0, abs(a)) for a, b in pairs):
            problems.append({"claim": stated, "computed": None, "stated": None,
                             "message": f"Hei Mahi {number} rewrites ${question}$, but its answer ${stated}$ is not equal to it: "
                                        f"they give different values for the same $x$."})
    # Round 36's "2x - 5 = 9" was answered "adding 5 to both sides gives 2x = 18, and dividing by 2 gives x = 7".
    for number, (root, letter, question) in equations.items():
        line, maths = lines.get(number, ("", []))
        if re.search(r"(?i)\b(?:not|instead|wrong|mistake|incorrect|check|when|if)\b|≈|\\approx", line):
            continue
        for step in (s.strip() for m in maths for s in re.split(r"\\(?:implies|Rightarrow|therefore|to|quad)\b|⇒|,", m)):
            found = _linear_root(step) if step.count("=") == 1 else None
            if found and found[1] == letter and abs(found[0] - root) > 0.006 * max(1.0, abs(root)):
                problems.append({"claim": step, "computed": None, "stated": None,
                                 "message": f"Hei Mahi {number} solves ${question}$, which gives ${letter} = {_number(root)}$, but a step of its "
                                            f"answer says ${step}$, which gives ${letter} = {_number(found[0])}$."})
                break
    return problems


def unit_problems(text):
    """Conversions within one unit that are wrong: "2.5 km = 250 m", "350 mL = 3.5 L"."""
    problems = []
    flat = plain(text or "")
    for match in re.finditer(r"(" + _UNIT.pattern + r")\s*=\s*(" + _UNIT.pattern + r")", flat):
        left = _UNIT.fullmatch(match.group(1).strip())
        right = _UNIT.fullmatch(match.group(5).strip())
        if not left or not right or left.group(3) != right.group(3) or (left.group(2) or "") == (right.group(2) or ""):
            continue
        a, b = evaluate(left.group(1)), evaluate(right.group(1))
        if a is None or b is None:
            continue
        expected = a * PREFIX[left.group(2) or ""] / PREFIX[right.group(2) or ""]
        if not _close(expected, right.group(1).replace(" ", ""), False) and abs(expected - b) > abs(expected) * 0.005:
            problems.append({"claim": match.group(0).strip(), "computed": expected, "stated": b})
    return problems


_TERM = r"[A-Za-z](?:_\{?[^{}$=\-+\s]+\}?)?"


def sign_problems(text):
    """One quantity given as A - B and, a few lines later, as B - A: round 20's top-of-loop section said
    "$F_R = F_c - F_g$" and then "the normal reaction force is reduced ($F_R = F_g - F_c$)", the crest form."""
    problems, seen = [], {}
    for number, line in enumerate((text or "").splitlines()):
        # Round 21's mechanics lesson gave the crest form in one labelled bullet and the dip form in the next.
        if re.match(r"\s*(?:#{1,6}\s|(?:[-*+]|\d+[.)])\s+\*\*)", line):
            seen = {}
        # A line that sets a form against another case or a mistake is comparing them, not contradicting itself.
        contrast = re.search(r"(?i)crest|\bdip\b|trough|whereas|compared|instead|wrong|mistake|incorrect", line)
        for left, a, b in re.findall(rf"\$\$?\s*({_TERM})\s*=\s*({_TERM})\s*-\s*({_TERM})\s*\$", line):
            key = (left.replace("{", "").replace("}", ""), a.replace("{", "").replace("}", ""), b.replace("{", "").replace("}", ""))
            earlier = seen.get((key[0], key[2], key[1]))
            if earlier is not None and number - earlier <= 6 and not contrast:
                problems.append({"claim": f"{left} = {a} - {b}", "computed": None, "stated": None,
                                 "message": f"The section gives ${left} = {b} - {a}$ and then ${left} = {a} - {b}$; "
                                            f"only one can be right for the same situation."})
            seen[key] = number
    return problems


def typed_maths(text):
    """A typed answer's maths put between $ signs, as a lesson writes it, so the checks that read only $...$ see it. Round 20's
    learner typed "f'(x) = 4x^3 - 8x" for x^4 - 8x^2 + 5; "So 4x = 0, giving x = 0" becomes "$4x = 0$ $x = 0$", and the words
    between stay as words. A line that already has $ signs is left alone. A spelled-out Greek letter ("144 - 3.00 theta") is a
    symbol, and " x " between numbers or brackets ("0.150 x (1.80)^2") is times."""
    lines = []
    for line in (text or "").splitlines():
        if "$" in line or "=" not in line:
            lines.append(line)
            continue
        line = re.sub(r"\b(theta|omega|alpha|beta|lambda|mu|sigma|delta|tau|phi|rho|pi)\b", r"\\\1 ", line)
        line = re.sub(r"(?<=[\d)])[ \t]+x[ \t]+(?=-?[\d(])", r" \\times ", line)
        # The separators stay, so "= 8x, 3 x 5 = 15" does not run together as 8x 3 x 5.
        pieces = re.split(r"([,;:]\s+|\.(?:\s+|$))", line)
        for index in range(0, len(pieces), 2):
            if "=" in pieces[index]:
                # Round 23's "I wrote (4W)^2 = 4W^2": "I" before another word is a word too, but "I = V/R" is the current.
                # A list bullet ("- -3/x = -3x^-1") is not a minus sign.
                words = re.match(r"\s*(?:[-*+]\s+(?=\S))?(?:[A-Za-z]{2,}\s+|I\s+(?=[A-Za-z]{2,}\s))*", pieces[index]).group(0)
                pieces[index] = words + "$" + pieces[index][len(words):].strip() + "$"
        lines.append("".join(pieces))
    return "\n".join(lines)


def stationary_problems(text):
    """A derivative set to zero with one of its signs changed: round 30's learner found f'(x) = -x^-2 - 27x^-4, then solved
    "-x^-2 + 27x^-4 = 0" and was marked correct for a stationary point that does not exist."""
    problems, slopes = [], []
    unsigned = lambda side: re.sub(r"(?<![\^{(])\s*[+\-]\s*|\s+", "|", side.strip()).strip("|").replace("||", "|")
    for line in (text or "").splitlines():
        for math_text in re.findall(r"\$\$?([^$]+)\$\$?", line):
            pieces = re.sub(r"\\[,;:! ]", " ", math_text).split("=")
            if len(pieces) < 2:
                continue
            named = _derivative_name(pieces[0])
            if named and named[1] and pieces[-1].strip() != "0":
                slopes = [(piece, function_of_x(piece)) for piece in pieces[1:]]
            elif pieces[-1].strip() == "0":
                for piece in pieces[:-1]:
                    tree = function_of_x(piece)
                    for slope, first in slopes:
                        if tree is None or first is None or unsigned(piece) != unsigned(slope) or "|" not in unsigned(slope):
                            continue
                        pairs = [(_at(first, x), _at(tree, x)) for x in _SAMPLES]
                        pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
                        differ = lambda sign: sum(abs(a - sign * b) > 1e-6 * max(1.0, abs(a)) for a, b in pairs) * 2 > len(pairs)
                        if len(pairs) >= 3 and differ(1) and differ(-1):
                            problems.append({"claim": f"{piece.strip()} = 0", "computed": None, "stated": None,
                                             "message": f"The working finds the derivative ${slope.strip()}$ but then solves "
                                                        f"${piece.strip()} = 0$: a sign changed between the two."})
    return problems[:1]


def bracket_problems(text):
    """A sum inside a bracket worked out wrongly from one step to the next: round 30's "e^(-5)(6 - 3 x 2.5) = e^(-5)(6 - 5.5)" was
    marked correct. Steps are compared only when they are the same but for one bracket that holds numbers alone."""
    problems = []
    for line in re.sub(r"(?<=\d)[ \t]+x[ \t]+(?=\d)", " * ", text or "").splitlines():
        steps = [re.sub(r"\s+", " ", s).strip(" $") for s in line.split("=")]
        for before, after in zip(steps, steps[1:]):
            inner = lambda s: [m for m in re.finditer(r"\(([^()]*)\)", s)]
            for a, b in zip(inner(before), inner(after)):
                same = re.sub(r"\s", "", before[:a.start()][-12:]) == re.sub(r"\s", "", after[:b.start()]) [-12:] and before[a.end():].strip() == after[b.end():].strip()
                first, second = evaluate(plain(a[1])), evaluate(plain(b[1]))
                if same and before[:a.start()].strip() and a[1] != b[1] and _has_operator(plain(a[1])) and first is not None and second is not None \
                        and abs(first - second) > 0.02 * max(1.0, abs(first)):
                    problems.append({"claim": f"({a[1]}) = ({b[1]})", "computed": None, "stated": None,
                                     "message": f"The working goes from ({a[1].strip()}) to ({b[1].strip()}), but the first comes to "
                                                f"{_number(first)} and the second to {_number(second)}."})
    return problems[:2]


def answer_problems(question, answer):
    """Code-checked errors in a learner's working, as sentences for the marker. The question comes first, so a derivative in the
    answer is checked against the function the question gives; an error already in the question is not the learner's, nor is a
    slip the learner points out ("I first wrote 4^3 = 12 ... but")."""
    in_question = {p["claim"] for p in arithmetic_problems(question)}
    # Round 27's "$4x^3 - 12x^2 - 40x = 0$ given that one factorisation starts with $(2x + 1)(x^2 - 3x - 10) = 0$" gives a wrong
    # hint, and the learner's right $4x(x - 5)(x + 2) = 0$ was faulted for not matching it, so a wrong hint is not compared with.
    for hint in factor_problems(question):
        question = question.replace(hint["claim"], "")
    kept = "\n".join(line for line in (answer or "").splitlines()
                     if not re.search(r"(?i)mistake|\bwrong|incorrect|\berror|instead of|first wrote|at first|\bslip|"
                                      # Round 31's learner wrote "First I wrote (3t)^2 = 3t^2, but the 3 has to be squared as well".
                                      r"\b(?:first|initially|originally),? (?:i|my)\b|\bi (?:initially|originally|nearly|almost) (?:wrote|put|had|got|said|thought)\b|"
                                      r"\bi (?:wrote|put|had|got)\b[^.\n]*\bbut\b[^.\n]*\b(?:should|has to|have to|needs? to|must)\b", line))
    typed = typed_maths(kept)
    problems = arithmetic_problems((question or "") + "\n" + typed) + solve_problems((question or "") + "\n" + typed)
    problems += stationary_problems(typed) + bracket_problems(typed)
    whole = typed_maths(answer or "")
    problems = [p for p in problems if not (p.get("right") and _rearranged_later(p, whole))]
    problems += [p for p in collect_problems(typed) if not _rearranged_later(p, whole)] + point_problems(question, answer) + scale_problems(question, answer) + code_problems(answer) + decay_problems(answer)
    # Round 23's learner wrote "I worked (-2)^2 as -4 here" and carried the -4 on: a value worked as another is a claim too.
    for match in re.finditer(r"(?i)\b(?:worked(?: out)?|took|calculated|used)\s+([\d(][^\s,;$]*)\s+as\s+(-?\d+(?:\.\d+)?)\b", typed):
        computed = evaluate(plain(match[1]))
        if computed is not None and not _close(computed, match[2], False):
            problems.append({"claim": f"{match[1]} = {match[2]}", "computed": round(computed, 6), "stated": float(match[2])})
    return describe([p for p in problems if p["claim"] not in in_question and not _corrected_later(p, typed)
                     # The line that owns up to the slip ("I must have the sign wrong") is one of those left out above.
                     and not _corrected_later(p, typed_maths(answer or ""))])


_SECOND_TRY = re.compile(r"(?i)\bre-?(?:check|do|work|calculat|try)\w*|\bhmm+\b|\bmust have\b[^.\n]{0,40}\bwrong\b|\b(?:sign|that|this|it) (?:is|was|looks) wrong\b|"
                         r"\b(?:check|try|do) (?:it |that |this )?again\b|\boops\b|\bwait\b|\bi made a (?:mistake|slip)\b")


def _corrected_later(problem, text):
    """True when the learner works the same sum again and gets it right: round 23's "y = 3(5) - 1 = 15" was followed by "I went
    back and saw 3(5) - 1 = 15 - 1 = 14", and the final answer used 14."""
    if problem.get("computed") is None or problem.get("message"):
        return False
    expression = problem["claim"].split(" = ")[0].split(" ≈ ")[0]
    flat = plain(text)
    position = flat.find(expression)
    while position >= 0:
        rest = flat[position + len(expression):].split("\n")[0]
        for value in re.findall(r"[=≈]\s*(-?\d+(?:\.\d+)?)(?![\d.]*\s*[*/^+\-]\s*[\d(])(?![\d.]*\s*[A-Za-z(\\])", rest):
            if _close(problem["computed"], value, False):
                return True
        position = flat.find(expression, position + 1)
    # Round 32's learner wrote 121 - 48 = 73, "I must have the sign wrong", then 121 + 48 = 169 and both right roots.
    start = flat.find(problem["claim"])
    doubt = _SECOND_TRY.search(flat, start + len(problem["claim"])) if start >= 0 else None
    return bool(doubt) and any(_close(problem["computed"], value, False) for value in
                               re.findall(r"[=≈]\s*(-?\d+(?:\.\d+)?)(?![\d.]*[ \t]*[*/^+\-][ \t]*[\d(])(?![\d.]*[ \t]*[A-Za-z(\\])", flat[doubt.end():]))


def describe(problems, limit=6):
    """Problems as sentences for a writer to fix, or for a learner to see as a warning."""
    return [p.get("message") or f"The working states {p['claim']}, but that comes to {_number(p['computed'])}, not {_number(p['stated'])}."
            for p in problems[:limit]]


def _number(value):
    return f"{value:.6g}"


def issues(text):
    """Arithmetic problems as review issues for a writer, in the reviewer's form."""
    # "**Mistake:** ... such as writing $-6 \\times -3 = -18$. **Correction:** ..." shows the wrong sum on purpose.
    # Round 31's l2algebra was flagged for "**Wrong:** ... writing $16^{-0.5} = -0.25$", labelled as the slip to avoid.
    text = re.sub(r"(?im)^(\s*(?:[-*]\s+)?\W*)(?:wrong|incorrect|not this|common error)\b(?=[^\n]{0,4}:)[^\n]*?(?=\bcorrect(?:ion|ed)?\b|\bright\b|\n|\Z)", r"\1", text or "")
    text = re.sub(r"(?i)\bmistake\b[^\n]*?(?=\bcorrect|\binstead\b|\bshould\b|\n|\Z)", "mistake ", text or "")
    # So does "You asked whether $-4 \\times -5$ equals $-20$ or $+20$."
    text = re.sub(r"(?i)\byou (?:also )?asked (?:whether|if)\b[^\n]*?[.?](?=\s|\Z)", "", text)
    return ["Arithmetic error: " + sentence + " Correct the working and everything that depends on it." for sentence in describe(arithmetic_problems(text))]


WARNING = "Check the arithmetic: "


def warning(problems):
    """A note to show with AI-written working that is still wrong after it was sent back for correction."""
    return WARNING + " ".join(describe(problems)) if problems else ""
