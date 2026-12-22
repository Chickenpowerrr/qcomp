"""Find numbers in a model that have no exact value, e.g. pow(2, 0.5) or a probability with e^(-0.3).

QVBS stores exact models: UMB files have rational numbers, and Gold reference results are exact. A probability, rate or
reward that is irrational would have to be rounded, which gives another model, so validate.py and the submission helper
reject such files. Found are powers whose exponent is not a whole number, logarithms, exponential and trigonometric
functions, and the constants e and pi, where the model uses them. Inside floor and ceil and in comparisons they are fine: the result is exact.
Where it is unclear whether an exponent is whole (e.g. an undefined real constant), the file is not reported.
"""

import json
import re
from fractions import Fraction

FUNCTIONS = {"exp", "ln", "sqrt", "sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "arccot", "arcsec", "arccsc",
	"sinh", "cosh", "tanh", "coth", "sech", "csch", "arsinh", "arcosh", "artanh", "arcoth", "arsech", "arcsch"}
ROUNDING = {"floor", "ceil", "round", "trc"}
COMPARISONS = {"<", ">", "≤", "≥", "=", "≠"}
CONTINUOUS = {"sta", "ha", "pha", "sha"}  # their distributions and dynamics are not exact in the first place
MAX_POWER = 10000


def rejection(name, found):
	"""Why the file is not accepted, for its author."""
	text, why = found[0]
	return "the file %s cannot be used: %s has no exact value, as %s%s. QVBS stores exact numbers, so it would have to be rounded, and that changes the model" % (
		name, text if len(text) <= 90 else text[:87] + "...", why, " (and %d more like it)" % (len(found) - 1) if len(found) > 1 else "")


def in_file(path, valuations=(), jani=None):
	"""The expressions without an exact value that a JANI or PRISM model uses: a list of (text, why)."""
	if path.endswith(".jani"):
		if jani is None:
			with open(path, encoding="utf-8-sig") as f:
				jani = json.load(f)
		return in_jani(jani, valuations)
	with open(path, encoding="utf-8", errors="replace") as f:
		return in_prism(f.read(), valuations)


class Names:
	"""What the names in expressions stand for: the definitions of constants and formulas, the types of the others
	("int", "real", "bool"), and the parameter values of the instances (at least one, perhaps empty)."""

	def __init__(self, definitions, types, valuations):
		self.definitions, self.types = definitions, types
		self.valuations = valuations or [{}]
		self.busy = set()

	def lookup(self, name, use):
		if name not in self.definitions or name in self.busy:
			return None
		self.busy.add(name)
		try:
			return use(self.definitions[name])
		finally:
			self.busy.discard(name)

	def value(self, e, given):
		"""The exact value of an expression without variables, or None."""
		if isinstance(e, bool):
			return e
		if isinstance(e, (int, float)):
			return Fraction(str(e))
		if isinstance(e, Fraction):
			return e
		if isinstance(e, str):
			v = given.get(e)
			if v is not None:
				return v if isinstance(v, bool) else Fraction(str(v)) if isinstance(v, (int, float, Fraction)) else None
			return self.lookup(e, lambda d: self.value(d, given))
		op = e.get("op") if isinstance(e, dict) else None
		if op == "ite":
			c = self.value(e["if"], given)
			return None if c is None else self.value(e["then"] if c else e["else"], given)
		args = [self.value(e[k], given) for k in ("exp", "left", "right") if k in e] if op else []
		if not args or any(a is None for a in args):
			return None
		try:
			if op == "-" and len(args) == 1:
				return -args[0]
			if op in ROUNDING:
				return Fraction({"floor": args[0].__floor__, "ceil": args[0].__ceil__, "round": args[0].__round__, "trc": args[0].__trunc__}[op]())
			if op == "pow":
				return args[0] ** int(args[1]) if args[1].denominator == 1 and abs(args[1]) <= MAX_POWER else None
			return {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a / b, "%": lambda a, b: a % b,
				"min": min, "max": max, "<": lambda a, b: a < b, ">": lambda a, b: a > b, "≤": lambda a, b: a <= b, "≥": lambda a, b: a >= b,
				"=": lambda a, b: a == b, "≠": lambda a, b: a != b, "∧": lambda a, b: a and b, "∨": lambda a, b: a or b}[op](*args)
		except (KeyError, TypeError, AttributeError, ZeroDivisionError, OverflowError):
			return None

	def kind(self, e):
		""""int" if the expression is always a whole number, "real" if it need not be, None if that is unclear."""
		values = [self.value(e, g) for g in self.valuations]
		if all(v is not None for v in values):
			return "int" if all(Fraction(v).denominator == 1 for v in values) else "real"
		if any(v is not None and Fraction(v).denominator != 1 for v in values):
			return "real"
		if isinstance(e, str):
			return self.lookup(e, self.kind) if e in self.definitions else self.types.get(e)
		op = e.get("op") if isinstance(e, dict) else None
		if op in ROUNDING:
			return "int"
		if op in ("-", "+", "*", "min", "max", "%", "ite", "pow"):
			kinds = [self.kind(e[k]) for k in ("exp", "then", "else", "left", "right") if k in e]
			return None if None in kinds else "real" if "real" in kinds else "int"
		return "real" if op == "/" and None not in (self.kind(e["left"]), self.kind(e["right"])) else None

	def problem(self, e):
		"""Why the outermost operation of the expression has no exact value, or None."""
		op = e.get("op")
		if op == "pow" and self.kind(e["right"]) == "real":
			return "its exponent is not a whole number"
		if op == "log":
			for g in self.valuations:
				a, b = self.value(e["left"], g), self.value(e["right"], g)
				if a is None or b is None or b <= 1 or a <= 0 or not any(b ** k == a for k in range(-64, 65)):
					return "it is a logarithm"
		if op in FUNCTIONS:
			return "it uses %s" % op
		return "it is irrational" if e.get("constant") in ("e", "π") else None


# ---------------------------------------------------------------- JANI

def text_of(e, inner=False):
	"""A JANI expression as in PRISM."""
	if isinstance(e, bool):
		return str(e).lower()
	if not isinstance(e, dict):
		return str(e)
	op = e.get("op")
	if op == "ite":
		out = "%s ? %s : %s" % tuple(text_of(e[k], True) for k in ("if", "then", "else"))
	elif op and "left" in e and op.isalpha():
		return "%s(%s, %s)" % (op, text_of(e["left"]), text_of(e["right"]))
	elif op and "left" in e:
		out = "%s%s%s" % (text_of(e["left"], True), op, text_of(e["right"], True))
	elif op and "exp" in e:
		return "%s%s" % (op, text_of(e["exp"], True)) if not op.isalpha() else "%s(%s)" % (op, text_of(e["exp"]))
	else:
		return "%s(…)" % e["function"] if op == "call" else str(e.get("constant") or e.get("name") or "…")
	return "(%s)" % out if inner else out


def jani_type(t):
	if isinstance(t, dict):
		t = t.get("base")
	return t if t in ("int", "real", "bool") else "real" if t in ("clock", "continuous") else None


def in_jani(jani, valuations=()):
	"""The expressions without an exact value in a JANI model, outside its properties: a list of (text, why)."""
	if jani.get("type") in CONTINUOUS:
		return []
	constants = jani.get("constants", [])
	types = {}
	for v in constants + jani.get("variables", []) + [v for a in jani.get("automata", []) for v in a.get("variables", [])]:
		t = jani_type(v.get("type"))
		types[v.get("name")] = t if types.get(v.get("name"), t) == t else None  # local variables of the same name
	for c in constants:
		if "value" not in c and types.get(c.get("name")) == "real":
			types[c["name"]] = None  # its value may be whole
	names = Names({c["name"]: c["value"] for c in constants if "value" in c}, types, list(valuations))
	found, used = {}, set()
	functions = {f["name"]: f.get("body") for part in [jani] + jani.get("automata", []) for f in part.get("functions", [])}
	todo = [(v, "") for k, v in jani.items() if k not in ("constants", "functions", "properties", "metadata", "features")]
	while todo:
		x, prefix = todo.pop()
		if isinstance(x, list):
			todo.extend((y, prefix) for y in x if isinstance(y, (dict, list, str)))
		elif isinstance(x, str):
			if x in names.definitions and x not in used:
				used.add(x)
				todo.append((names.definitions[x], x + " = "))
		elif isinstance(x, dict):
			op = x.get("op")
			if op in ROUNDING or op in COMPARISONS:
				continue
			if op == "call" and x.get("function") in functions and ("call", x["function"]) not in used:
				used.add(("call", x["function"]))
				todo.append((functions[x["function"]], "%s: " % x["function"]))
			why = names.problem(x) if op or "constant" in x else None
			if why:
				found.setdefault(prefix + text_of(x), why)
				continue
			todo.extend((y, prefix) for k, y in x.items() if isinstance(y, (dict, list, str)) and k not in ("name", "comment", "op", "function", "functions"))
	return sorted(found.items(), key=lambda f: len(f[0]))


# ---------------------------------------------------------------- PRISM

TOKEN = re.compile(r'\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)(?!\.\.)|([A-Za-z_]\w*\'?)|("[^"]*")|(\.\.|->|<=>|=>|<=|>=|!=|.))', re.S)
LEVELS = [("|",), ("&",), ("=", "!=", "<", "<=", ">", ">="), ("+", "-"), ("*", "/")]
JANI_OPS = {"|": "∨", "&": "∧", "!=": "≠", "<=": "≤", ">=": "≥"}


def tokens(text):
	"""(kind, text, start) of each token; "0..2" is read as 0, .., 2."""
	out, at = [], 0
	text = text.rstrip()
	while at < len(text):
		range_ = re.compile(r"\s*(\d+)(?=\.\.)").match(text, at)
		m = range_ or TOKEN.match(text, at)
		kind = "number" if range_ else ("number", "name", "string", "symbol")[m.lastindex - 1]
		out.append((kind, m.group(m.lastindex), m.start(m.lastindex)))
		at = m.end()
	return out


class Parser:
	"""PRISM expressions as JANI expressions; ValueError for what is not one."""

	def __init__(self, toks, at):
		self.toks, self.at = toks, at

	def peek(self):
		return self.toks[self.at][1] if self.at < len(self.toks) else ""

	def take(self, wanted=None):
		if self.at >= len(self.toks) or wanted is not None and self.peek() != wanted:
			raise ValueError("no expression")
		self.at += 1
		return self.toks[self.at - 1]

	def expression(self):
		c = self.level(0)
		if self.peek() != "?":
			return c
		self.take()
		then = self.expression()
		self.take(":")
		return {"op": "ite", "if": c, "then": then, "else": self.expression()}

	def level(self, n):
		if n == len(LEVELS):
			return self.unary()
		left = self.level(n + 1)
		while self.peek() in LEVELS[n]:
			op = self.take()[1]
			left = {"op": JANI_OPS.get(op, op), "left": left, "right": self.level(n + 1)}
		return left

	def unary(self):
		kind, t, _ = self.take()
		if t in ("-", "!"):
			return {"op": "-" if t == "-" else "¬", "exp": self.unary()}
		if t == "(":
			e = self.expression()
			self.take(")")
			return e
		if kind == "number":
			return Fraction(t)
		if kind != "name":
			raise ValueError("no expression")
		if t in ("true", "false"):
			return t == "true"
		if self.peek() != "(":
			return t
		self.take()
		if t == "func":  # func(pow, a, b), the old notation
			t = self.take()[1]
			self.take(",")
		args = [self.expression()]
		while self.peek() == ",":
			self.take()
			args.append(self.expression())
		self.take(")")
		t = {"mod": "%"}.get(t, t)
		if len(args) == 1:
			return {"op": t, "exp": args[0]}
		e = args[0]
		for a in args[1:]:  # min and max take any number
			e = {"op": t, "left": e, "right": a}
		return e


def in_prism(text, valuations=()):
	"""The expressions without an exact value in a PRISM model: a list of (text, why)."""
	text = re.sub(r"//[^\n]*", lambda m: " " * len(m.group()), text)
	if not re.search(r"\b(pow|log|%s)\b" % "|".join(sorted(FUNCTIONS)), text):
		return []
	toks = tokens(text)
	definitions, types = {}, {}
	for m in re.finditer(r"\bconst\s+(?:(int|double|bool|rate|prob)\s+)?(\w+)\s*(=)?", text):
		types[m.group(2)] = {"bool": "bool", "int": "int", None: "int"}.get(m.group(1)) if not m.group(3) else None
	for m in re.finditer(r"(?<![\w'])(\w+)\s*:\s*(\[|bool\b|int\b|clock\b)", text):
		types.setdefault(m.group(1), {"bool": "bool", "clock": "real"}.get(m.group(2), "int"))
	starts = {t[2]: i for i, t in enumerate(toks)}
	for m in re.finditer(r"\b(?:const|formula)\s+(?:(?:int|double|bool|rate|prob)\s+)?(\w+)\s*=\s*(?=\S)", text):
		try:
			definitions[m.group(1)] = Parser(toks, starts[m.end()]).expression()
		except (ValueError, KeyError, RecursionError):
			pass
	names = Names(definitions, types, list(valuations))
	# in which definition ("": the rest of the model) each finding is, and which definitions each of them uses
	found, uses, stack, where, exact, until = {}, {}, [], "", False, -1
	for i, (kind, t, at) in enumerate(toks):
		if t in ("(", ")"):
			if t == "(":
				stack.append(toks[i - 1][1] if i else "")
			elif stack:
				stack.pop()
		elif not stack and t == "]" and not (i > 1 and toks[i - 2][1] == ".."):
			exact = True  # a guard
		elif t in ("->", ";"):
			exact, where = False, "" if t == ";" else where
		elif t == "label" and not stack:
			exact = True
		elif t in ("const", "formula"):
			m = re.compile(r"\w+\s+(?:(?:int|double|bool|rate|prob)\s+)?(\w+)\s*=").match(text, at)
			where = m.group(1) if m else ""
		elif kind == "name" and not exact and not ROUNDING & set(stack):
			if t in definitions and t != where:
				uses.setdefault(where, set()).add(t)
			if i < until or not (t in ("pow", "log", "func") or t in FUNCTIONS) or i + 1 == len(toks) or toks[i + 1][1] != "(":
				continue
			p = Parser(toks, i)
			try:
				why = names.problem(p.unary())
			except (ValueError, KeyError, RecursionError):
				continue
			if why:
				quote = re.sub(r"\s+", " ", text[at:toks[p.at - 1][2] + 1])
				found.setdefault((where, "%s = %s" % (where, quote) if where else quote), why)
				until = p.at  # not its parts, too
	reached, todo = set(), [""]
	while todo:
		x = todo.pop()
		if x not in reached:
			reached.add(x)
			todo.extend(uses.get(x, ()))
	return [(quote, why) for (d, quote), why in found.items() if d in reached]
