"""What a short C program from a lesson really does: which assertion fails and what it prints.

Round 35's day 4 set "Explain why the assertion fails when running process_decrements(8)" over a program whose assertion passes, and the
day before a rewrite asserted 30 == 14. The programs lessons set are small, so they are worked through here, one statement at a time, with
no compiler and nothing run on the machine. Anything outside the small part of C below gives None, never a guess."""
import re

STEPS = 20000
_TYPES = {"int", "long", "short", "unsigned", "signed", "bool", "double", "float", "const", "static", "void", "size_t"}
_TOKEN = re.compile(r'\s+|//[^\n]*|/\*.*?\*/|(?P<num>\d+\.\d+|\d+)|(?P<name>[A-Za-z_]\w*)|(?P<str>"(?:\\.|[^"\\\n])*")|'
                    r"(?P<char>'(?:\\.|[^'\\\n])')|(?P<op>\+\+|--|[-+*/%]=|==|!=|<=|>=|&&|\|\||[-+*/%<>=!(){}\[\];,?:])", re.S)
_LEVELS = [("||",), ("&&",), ("==", "!="), ("<", ">", "<=", ">="), ("+", "-"), ("*", "/", "%")]
_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'", "0": "\0"}


class _Unsupported(Exception):
    pass


class _Abort(Exception):
    pass


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    pass


def _text(token):
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m[1], m[1]), token[1:-1])


class _Parser:
    def __init__(self, source):
        source = re.sub(r"(?m)^[ \t]*#[ \t]*include[^\n]*", "", source)
        for name, value in re.findall(r"(?m)^[ \t]*#[ \t]*define[ \t]+(\w+)[ \t]+(-?\d+(?:\.\d+)?)[ \t]*(?://[^\n]*)?$", source):
            source = re.sub(rf"\b{name}\b", value, re.sub(rf"(?m)^[ \t]*#[ \t]*define[ \t]+{name}\b[^\n]*", "", source))
        self.tokens, at = [], 0
        while at < len(source):
            m = _TOKEN.match(source, at)
            if not m:
                raise _Unsupported(source[at:at + 10])
            if m.lastgroup:
                self.tokens.append((m.lastgroup, m[0]))
            at = m.end()
        self.at = 0

    def peek(self, ahead=0):
        return self.tokens[self.at + ahead][1] if self.at + ahead < len(self.tokens) else ""

    def kind(self, ahead=0):
        return self.tokens[self.at + ahead][0] if self.at + ahead < len(self.tokens) else ""

    def take(self, want=None):
        value = self.peek()
        if not value or want is not None and value != want:
            raise _Unsupported(f"{want} not {value}")
        self.at += 1
        return value

    def type(self):
        words = []
        while self.peek() in _TYPES:
            words.append(self.take())
        if not words:
            raise _Unsupported("type")
        return "real" if {"double", "float"} & set(words) else "bool" if "bool" in words else "void" if "void" in words else "int"

    def program(self):
        functions, globals_ = {}, []
        while self.at < len(self.tokens):
            start = self.at
            kind = self.type()
            name = self.take()
            if self.peek() != "(":
                self.at = start
                globals_.append(self.declaration())
                continue
            self.take("(")
            params = []
            while self.peek() != ")":
                if self.peek() == "void" and self.peek(1) == ")":
                    self.take()
                    break
                sort = self.type()
                params.append((sort, self.take()))
                if self.peek() == "[":
                    self.take("[")
                    self.take("]")
                    params[-1] = ("array", params[-1][1])
                if self.peek() == ",":
                    self.take()
            self.take(")")
            if self.peek() == ";":       # a prototype
                self.take()
                continue
            functions[name] = (kind, params, self.block())
        return functions, globals_

    def block(self):
        self.take("{")
        body = []
        while self.peek() != "}":
            body.append(self.statement())
        self.take("}")
        return ("block", body)

    def declaration(self):
        kind, parts = self.type(), []
        while True:
            if self.kind() != "name":
                raise _Unsupported("name")
            name, size, value = self.take(), None, None
            if self.peek() == "[":
                self.take()
                size = self.expression() if self.peek() != "]" else ("num", -1)
                self.take("]")
            if self.peek() == "=":
                self.take()
                if self.peek() == "{":
                    self.take()
                    items = []
                    while self.peek() != "}":
                        items.append(self.expression())
                        if self.peek() == ",":
                            self.take()
                    self.take("}")
                    value = ("list", items)
                else:
                    value = self.expression()
            parts.append((name, size, value))
            if self.peek() != ",":
                break
            self.take()
        self.take(";")
        return ("declare", kind, parts)

    def statement(self):
        word = self.peek()
        if word == "{":
            return self.block()
        if word == ";":
            self.take()
            return ("block", [])
        if word in _TYPES:
            return self.declaration()
        if word == "if":
            self.take()
            self.take("(")
            test = self.expression()
            self.take(")")
            yes, no = self.statement(), None
            if self.peek() == "else":
                self.take()
                no = self.statement()
            return ("if", test, yes, no)
        if word == "while":
            self.take()
            self.take("(")
            test = self.expression()
            self.take(")")
            return ("for", None, test, None, self.statement())
        if word == "for":
            self.take()
            self.take("(")
            first = self.declaration() if self.peek() in _TYPES else self.simple()
            test = self.expression() if self.peek() != ";" else ("num", 1)
            self.take(";")
            after = self.expression() if self.peek() != ")" else None
            self.take(")")
            return ("for", first, test, after, self.statement())
        if word in ("break", "continue"):
            self.take()
            self.take(";")
            return (word,)
        if word == "return":
            self.take()
            value = self.expression() if self.peek() != ";" else None
            self.take(";")
            return ("return", value)
        return self.simple()

    def simple(self):
        if self.peek() == ";":
            self.take()
            return ("block", [])
        value = self.expression()
        self.take(";")
        return ("do", value)

    def expression(self):
        left = self.ternary()
        if self.peek() in ("=", "+=", "-=", "*=", "/=", "%="):
            if left[0] not in ("name", "index"):
                raise _Unsupported("assignment")
            sign = self.take()
            return ("set", left, sign[:-1], self.expression())
        return left

    def ternary(self):
        test = self.binary(0)
        if self.peek() != "?":
            return test
        self.take()
        yes = self.expression()
        self.take(":")
        return ("pick", test, yes, self.expression())

    def binary(self, level):
        if level == len(_LEVELS):
            return self.unary()
        left = self.binary(level + 1)
        while self.peek() in _LEVELS[level] and self.kind() == "op":
            sign = self.take()
            left = ("two", sign, left, self.binary(level + 1))
        return left

    def unary(self):
        word = self.peek()
        if word in ("-", "!", "+") and self.kind() == "op":
            self.take()
            return ("one", word, self.unary())
        if word in ("++", "--"):
            self.take()
            return ("step", word, self.unary(), True)
        if word == "(" and self.peek(1) in _TYPES:       # a cast
            self.take()
            kind = self.type()
            self.take(")")
            return ("cast", kind, self.unary())
        return self.postfix()

    def postfix(self):
        kind, word = self.kind(), self.take()
        if word == "(":
            value = self.expression()
            self.take(")")
        elif kind == "num":
            value = ("num", float(word) if "." in word else int(word))
        elif kind == "str":
            text = _text(word)
            while self.kind() == "str":
                text += _text(self.take())
            value = ("str", text)
        elif kind == "char":
            value = ("num", ord(_text(word)))
        elif kind == "name":
            value = ("num", int(word == "true")) if word in ("true", "false") else ("name", word)
        else:
            raise _Unsupported(word)
        while self.peek() in ("(", "[", "++", "--"):
            sign = self.take()
            if sign == "(":
                if value[0] != "name":
                    raise _Unsupported("call")
                items, start = [], self.at
                while self.peek() != ")":
                    items.append(self.expression())
                    if self.peek() == ",":
                        self.take()
                shown = " ".join(t for _, t in self.tokens[start:self.at])
                self.take(")")
                value = ("call", value[1], items, shown)
            elif sign == "[":
                value = ("index", value, self.expression())
                self.take("]")
            else:
                value = ("step", sign, value, False)
        return value


class _Machine:
    def __init__(self, functions, globals_):
        self.functions, self.globals, self.steps, self.depth = functions, {}, 0, 0
        self.output, self.passed, self.failed = "", [], None
        for item in globals_:
            self.run(item, [self.globals])

    def tick(self):
        self.steps += 1
        if self.steps > STEPS:
            raise _Unsupported("too long")

    def find(self, name, scopes):
        for scope in reversed(scopes):
            if name in scope:
                return scope
        raise _Unsupported(name)

    @staticmethod
    def fit(kind, value):
        if kind == "real":
            return float(value)
        if kind == "bool":
            return int(bool(value))
        value = int(value)
        if not -2 ** 31 <= value < 2 ** 31:
            raise _Unsupported("overflow")
        return value

    def place(self, target, scopes):
        """(holder, key, kind) of a variable or an array's element."""
        if target[0] == "name":
            scope = self.find(target[1], scopes)
            kind = scope[target[1]][0]
            if kind == "array":
                raise _Unsupported("array")
            return scope, target[1], kind
        if target[0] == "index" and target[1][0] == "name":
            entry, at = self.find(target[1][1], scopes)[target[1][1]], self.value(target[2], scopes)
            if entry[0] != "array" or not isinstance(at, int) or not 0 <= at < len(entry[1]):
                raise _Unsupported("index")
            return entry[1], at, entry[2]
        raise _Unsupported("place")

    def store(self, target, value, scopes):
        holder, key, kind = self.place(target, scopes)
        value = self.fit(kind, value)
        holder[key] = (kind, value) if isinstance(holder, dict) else value
        return value

    def value(self, node, scopes):
        self.tick()
        sort = node[0]
        if sort == "num":
            return node[1]
        if sort in ("name", "index"):
            holder, key, _ = self.place(node, scopes)
            found = holder[key][1] if isinstance(holder, dict) else holder[key]
            if found is None:
                raise _Unsupported("never set")
            return found
        if sort == "one":
            value = self.value(node[2], scopes)
            return int(not value) if node[1] == "!" else -value if node[1] == "-" else value
        if sort == "cast":
            return self.fit(node[1], self.value(node[2], scopes))
        if sort == "pick":
            return self.value(node[2] if self.value(node[1], scopes) else node[3], scopes)
        if sort == "step":
            before = self.value(node[2], scopes)
            after = self.store(node[2], before + (1 if node[1] == "++" else -1), scopes)
            return after if node[3] else before
        if sort == "set":
            value = self.value(node[3], scopes)
            return self.store(node[1], self.sum(node[2], self.value(node[1], scopes), value) if node[2] else value, scopes)
        if sort == "two":
            left = self.value(node[2], scopes)
            if node[1] == "&&":
                return int(bool(left) and bool(self.value(node[3], scopes)))
            if node[1] == "||":
                return int(bool(left) or bool(self.value(node[3], scopes)))
            return self.sum(node[1], left, self.value(node[3], scopes))
        if sort == "call":
            return self.call(node, scopes)
        raise _Unsupported(sort)

    @staticmethod
    def sum(sign, a, b):
        if sign in ("/", "%"):
            if b == 0:
                raise _Unsupported("division by zero")
            if isinstance(a, float) or isinstance(b, float):
                if sign == "%":
                    raise _Unsupported("%")
                return a / b
            whole = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)      # C rounds towards zero
            return whole if sign == "/" else a - whole * b
        return {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "==": lambda: int(a == b), "!=": lambda: int(a != b),
                "<": lambda: int(a < b), ">": lambda: int(a > b), "<=": lambda: int(a <= b), ">=": lambda: int(a >= b)}[sign]()

    def call(self, node, scopes):
        name, items, shown = node[1], node[2], node[3]
        if name == "assert" and len(items) == 1 and name not in self.functions:
            if not self.value(items[0], scopes):
                self.failed = shown
                raise _Abort()
            self.passed.append(shown)
            return 0
        if name == "printf" and items and items[0][0] == "str":
            values = [self.value(i, scopes) for i in items[1:]]

            def put(m):
                if m[0] == "%%":
                    return "%"
                if not values:
                    raise _Unsupported("printf")
                value = values.pop(0)
                if m[0][-1] in "di" and isinstance(value, int) or m[0][-1] == "f" and isinstance(value, float):
                    return re.sub("[lh]", "", m[0]) % value
                raise _Unsupported("printf")
            self.output += re.sub(r"%(?:%|[-0]?\d*(?:\.\d+)?l{0,2}[a-z])", put, items[0][1])
            return 0
        if name == "fflush" and shown == "stdout" and name not in self.functions:
            return 0
        if name not in self.functions:
            raise _Unsupported(name)
        kind, params, body = self.functions[name]
        if len(params) != len(items) or self.depth > 200:
            raise _Unsupported("call")
        frame = {}
        for (sort, param), item in zip(params, items):
            if sort == "array":
                if item[0] != "name":
                    raise _Unsupported("array")
                frame[param] = self.find(item[1], scopes)[item[1]]
                if frame[param][0] != "array":
                    raise _Unsupported("array")
            else:
                frame[param] = (sort, self.fit(sort, self.value(item, scopes)))
        self.depth += 1
        try:
            self.run(body, [self.globals, frame])
        except _Return as back:
            if kind == "void":
                return 0
            if back.args[0] is None:
                raise _Unsupported("return")
            return self.fit(kind, back.args[0])
        finally:
            self.depth -= 1
        if kind == "void" or name == "main":
            return 0
        raise _Unsupported("no return")

    def run(self, node, scopes):
        self.tick()
        sort = node[0]
        if sort == "block":
            inner = scopes + [{}]
            for item in node[1]:
                self.run(item, inner)
        elif sort == "declare":
            for name, size, value in node[2]:
                if size is not None:
                    items = [self.fit(node[1], self.value(i, scopes)) for i in value[1]] if value and value[0] == "list" else []
                    length = self.value(size, scopes)
                    if length < 0 and not items or length > 1000 or value and value[0] != "list":
                        raise _Unsupported("array")
                    fill = [0 if value else None] * max(0, length - len(items))
                    scopes[-1][name] = ("array", items + fill, node[1])
                elif value and value[0] == "list":
                    raise _Unsupported("list")
                else:
                    scopes[-1][name] = (node[1], None if value is None else self.fit(node[1], self.value(value, scopes)))
        elif sort == "do":
            self.value(node[1], scopes)
        elif sort == "if":
            if self.value(node[1], scopes):
                self.run(node[2], scopes)
            elif node[3]:
                self.run(node[3], scopes)
        elif sort == "for":
            inner = scopes + [{}]
            if node[1]:
                self.run(node[1], inner)
            while self.value(node[2], inner):
                try:
                    self.run(node[4], inner)
                except _Break:
                    break
                except _Continue:
                    pass
                if node[3]:
                    self.value(node[3], inner)
        elif sort == "break":
            raise _Break()
        elif sort == "continue":
            raise _Continue()
        elif sort == "return":
            raise _Return(None if node[1] is None else self.value(node[1], scopes))


def run_c(source):
    """{"failed": the assertion that stops the program or None, "passed": [assertions], "output": text printed} for a whole program,
    or None when it has no main or uses anything this does not cover."""
    try:
        functions, globals_ = _Parser(source).program()
        if "main" not in functions:
            return None
        machine = _Machine(functions, globals_)
        try:
            machine.call(("call", "main", [], ""), [machine.globals])
        except _Abort:
            pass
        return {"failed": machine.failed, "passed": machine.passed, "output": machine.output}
    except (_Unsupported, _Break, _Continue, _Return, RecursionError, IndexError, TypeError, ValueError, OverflowError):
        return None


def programs(text):
    """[(result, end)] of each whole C program in some text that can be worked through."""
    found = [(run_c(m[1]), m.end()) for m in re.finditer(r"(?ms)^[ \t]*```[ \t]*c[ \t]*\n(.*?)^[ \t]*```", text or "")]
    return [(result, end) for result, end in found if result]


def describe(result):
    """What a program does, in one sentence for a marker."""
    printed = f"prints {result['output'].strip()!r}" if result["output"].strip() else "prints nothing"
    if result["failed"]:
        return f"assert({result['failed']}) is false, so the program stops there; before that it {printed}."
    return (f"every assertion passes ({'; '.join(result['passed'])}); " if result["passed"] else "") + f"the program runs to its end and {printed}."


_SAYS_FAILS = re.compile(r"(?i)\b(?:why|how) (?:the |this |its |that )?(?:first |second |last )?assert\w*(?: \w+){0,3}? (?:fails|failed|is false|evaluates to false)\b|"
                         r"\bwhy (?:the |this )?program(?:me)? (?:aborts|fails|crashes|stops)\b")
_MEANT_TO_FAIL = re.compile(r"(?i)\bfail|\bbug|\babort|\bfault|\bflaw|\berror|\bwrong|\bincorrect|\bfix|\bbroken|\bcrash|\bwhether\b|\bif not\b|\bdoes not\b")


def section_programs(lesson):
    """[{"section", "does"}] for each program in a lesson that can be worked through, for a tutor asked about one."""
    found = []
    for part in re.split(r"(?m)^(?=#{2,4} )", lesson or ""):
        heading = part.split("\n", 1)[0].strip("# ").strip()
        found += [{"section": heading[:120], "does": describe(result)} for result, _ in programs(part)]
    return found


_SAW_IT_PASS = re.compile(r"(?i)\bassert\w*[^.\n]{0,60}\b(?:pass(?:es|ed)?|holds|succeeds)\b|\b(?:does|did|do|will)(?: not|n['’]t) (?:actually )?(?:fail|abort)\b|"
                          r"\bit (?:actually )?passes\b|\bnever fails\b|\b(?:no|not find a|not find any) bug\b|\bassert\w*[^.\n]{0,60}\bis true\b")


def saw_no_failure(question, answer):
    """What the question's program does, when the question asks why an assertion fails, every one passes, and the answer says so; else ""."""
    ran = programs(question)
    prose = re.sub(r"(?ms)^[ \t]*```.*?^[ \t]*```", " ", question)
    if len(ran) != 1 or ran[0][0]["failed"] or not ran[0][0]["passed"] or not _SAYS_FAILS.search(prose) or not _SAW_IT_PASS.search(answer or ""):
        return ""
    return describe(ran[0][0])


def ask_what_it_does(body):
    """A question that asks why an assertion fails when every one passes, asking what the program does instead: the last resort when
    rewriting has not put a bug in it."""
    ran = programs(body)
    if len(ran) != 1 or ran[0][0]["failed"] or not ran[0][0]["passed"] or not _SAYS_FAILS.search(re.sub(r"(?ms)^[ \t]*```.*?^[ \t]*```", " ", body)):
        return body
    start = body.index("```")
    lead = re.sub(r"(?i)\s*\b(?:bug|containing a bug|with a bug)\b", "", body[:start])
    return (lead.rstrip("\n") + "\n" + body[start:ran[0][1]] + "\nTrace the program one step at a time. Say whether each assertion passes, with the value it compares, "
            "and give the exact console output.\n\n")


def program_faults(body):
    """What a section says about its C programs that they do not do."""
    ran = programs(body)
    if not ran:
        return []
    prose = re.sub(r"(?ms)^[ \t]*```.*?^[ \t]*```", " ", body)
    faults = []
    says = _SAYS_FAILS.search(prose)
    if says and not any(r["failed"] for r, _ in ran) and any(r["passed"] for r, _ in ran):
        faults.append(f"The section says \"{says[0]}\", but worked through, {describe(next(r for r, _ in ran if r['passed']))} "
                      "Put a real bug in the program, or ask what it prints.")
    comments = " ".join(re.findall(r"//[^\n]*|/\*.*?\*/", body, re.S))
    stopped = next((r for r, _ in ran if r["failed"]), None)
    if stopped and not _MEANT_TO_FAIL.search(prose + " " + comments):
        faults.append(f"The program does not do what the section says: {describe(stopped)} Correct the expected value or the program.")
    for result, end in ran:
        shown = re.match(r"(?s)[^`#]{0,200}?```[ \t]*(?:text|output|console|plaintext)[ \t]*\n(.*?)[ \t]*```", body[end:])
        if shown and not result["failed"] and result["output"].strip() and result["output"].split() != shown[1].split():
            faults.append(f"The output shown is {' '.join(shown[1].split())[:200]!r}, but the program prints {result['output'].strip()[:200]!r}.")
    return faults
