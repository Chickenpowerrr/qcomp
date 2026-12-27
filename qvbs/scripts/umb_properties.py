"""The properties of a model as PRISM property text over the labels and rewards of its UMB files.

A UMB file cannot store properties, so model.json has them as text: 'umb-prism' of a property, written by
scripts/update_derived.py and never by hand. The website shows it with each UMB file, with the instance's parameter
values filled in, in PRISM and in Modest syntax (site/umb-properties.js).

- The text comes from the JANI property of the instance's JANI file, or for a model without JANI files from its PRISM
  property file (property-files).
- A state formula may only use labels that the UMB file has, and a reward must be in the file and count where the JANI
  property counts it. A property that needs anything else has no 'umb-prism'.
- A goal that the labels of the model cannot express has a label of its own, <property>_goal; the states that the
  property must not pass are <property>_avoid; further ones of a multi-objective property are <property>_goal2 etc.
  scripts/label_umb.py adds these labels, and missing rewards, to the UMB files.
- The UMB file of a PTA is its digital-clocks MDP: the time is its reward "global_time_reward", as in the translation by
  the Modest Toolset.
- The syntax is PRISM's, with <<coalitions>> as in PRISM-games, and reward bounds and T as in Storm.
- If the text differs between instances (e.g. constants fixed per file), or only some UMB files have what it needs,
  'umb-prism' maps instance ids to texts.

Usage: python qvbs/scripts/umb_properties.py     lists the properties without a text, and why
"""

import json
import lzma
import os
import re
import sys
import tarfile

from qvbs_common import QVBS_ROOT, load_json, model_ids

OPERATORS = {"∧": "&", "∨": "|", "⇒": "=>", "=": "=", "≠": "!=", "<": "<", "≤": "<=", ">": ">", "≥": ">=", "+": "+", "-": "-", "*": "*", "/": "/"}
COMPARISONS = ("≥", ">", "≤", "<", "=")
FLIPPED = {"≥": "≤", "≤": "≥", ">": "<", "<": ">", "=": "="}
MARKOV_CHAINS = ("dtmc", "ctmc")
CLOCK = "global_time_reward"  # the time in the digital-clocks MDP of a PTA


class NoText(Exception):
	"""The property cannot be written over the UMB files; the message says what is missing."""


def condition_name(condition):
	"""The label for a condition of a PRISM model: v_gt_5 for v>5 or "(v > 5)", the name Storm gives it. Tools cannot
	read that name in a property."""
	left, op, right = re.fullmatch(r"\(?(\w+)\s*(>=|<=|!=|[<>=])\s*(\w+)\)?", condition).groups()
	return "%s_%s_%s" % (left, {">=": "ge", "<=": "le", "!=": "ne", "<": "lt", ">": "gt", "=": "is"}[op], right)


def umb_index(path):
	"""index.json of a UMB file; it is the first entry of the archive, so large files are not read further."""
	with tarfile.open(path, "r|*") as t:
		for entry in t:
			if entry.name == "index.json":
				return json.load(t.extractfile(entry))
	raise ValueError("%s has no index.json" % path)


def signature(path):
	"""What a UMB file has: labels, rewards with where they count, and whether there is one initial state."""
	index = umb_index(path)
	notes = index.get("annotations", {})
	return {"labels": {v.get("alias", k) for k, v in notes.get("aps", {}).items()},
		"rewards": {v.get("alias", k): set(v["applies-to"]) for k, v in notes.get("rewards", {}).items()},
		"single-initial": index["transition-system"]["#initial-states"] == 1}


class Printer:
	"""Prints a JANI property expression as PRISM text. With wishes (a dict), labels and rewards that the UMB file lacks
	are used as if it had them, and wishes gets what they mean."""

	def __init__(self, sig, formalism, parameters, constants, name="", wishes=None):
		self.sig, self.formalism, self.parameters, self.constants = sig, formalism, parameters, constants
		self.name, self.wishes, self.own = name, wishes, {}

	def value(self, e, top=True):
		"""An expression over numbers and parameters (a bound)."""
		if isinstance(e, bool) or e is None:
			raise NoText("a bound that is not a number")
		if isinstance(e, (int, float)):
			return str(int(e)) if e == int(e) else repr(e)
		if isinstance(e, str):
			if e in self.parameters:
				return e
			if e in self.constants:
				return self.value(self.constants[e], top)
			raise NoText("the value of %s" % e)
		if e.get("op") in ("+", "-", "*", "/") and "left" in e:
			text = "%s%s%s" % (self.value(e["left"], False), e["op"], self.value(e["right"], False))
			return text if top else "(%s)" % text
		raise NoText("a bound with %s" % e.get("op", "a special constant"))

	def state(self, e, top=False):
		if isinstance(e, bool):
			return "true" if e else "false"
		if isinstance(e, str):
			if e in self.sig["labels"]:
				return '"%s"' % e
			raise NoText("a label for %s" % e)
		op = e.get("op")
		if op == "initial":
			return '"init"'
		if op == "deadlock":
			return '"deadlock"'
		if op == "¬":
			return "!" + self.state(e["exp"])
		if op in ("∧", "∨", "⇒"):
			text = "%s %s %s" % (self.state(e["left"]), OPERATORS[op], self.state(e["right"]))
			return text if top else "(%s)" % text
		raise NoText("a label for a condition on variables")

	def own_name(self, kind, e):
		"""The name of the property's own label or reward for an expression; the same expression has the same name."""
		names = self.own.setdefault(kind, {})
		return names.setdefault(json.dumps(e, sort_keys=True), "%s_%s%s" % (self.name, kind, len(names) + 1 if names else ""))

	def states(self, e, role="goal", top=False):
		"""A state formula of the property, over the labels of the model or else with the property's own label."""
		try:
			return self.state(e, top)
		except NoText:
			label = self.own_name(role, e)
			if label not in self.sig["labels"]:
				if self.wishes is None:
					raise
				self.wishes.setdefault("labels", {})[label] = {"op": "¬", "exp": e} if role == "avoid" else e
			return ('!"%s"' if role == "avoid" else '"%s"') % label

	def reward(self, e, accumulate):
		"""R{"r"}, or T for the expected time or number of steps."""
		try:
			return self.model_reward(e, accumulate)
		except NoText:
			name = e if isinstance(e, str) else self.own_name("reward", e)
			parts = [w for w, by in (("states", "exit"), ("choices", "steps")) if by in (accumulate or ())]
			if not isinstance(e, str) and self.sig["rewards"].get(name) == set(parts):
				return 'R{"%s"}' % name
			if self.wishes is None or len(parts) != 1 or self.formalism not in ("dtmc", "mdp"):
				raise
			self.wishes.setdefault("rewards", {})[name] = {"exp": e, "counts": parts[0], "property": self.name}
			return 'R{"%s"}' % name

	def model_reward(self, e, accumulate):
		if isinstance(e, (int, float)) and not isinstance(e, bool) and e == 1:
			if self.formalism == "pta":
				if accumulate != ["time"]:
					raise NoText("a reward for the number of steps")
				return self.clock()
			if accumulate and self.formalism in ("ctmc", "ma") and "time" not in accumulate:
				raise NoText("a reward for the number of steps")
			return "T"
		if not isinstance(e, str) or e not in self.sig["rewards"]:
			raise NoText("a reward for %s" % (e if isinstance(e, str) else "an expression"))
		counts = self.sig["rewards"][e]
		if accumulate is not None:
			if "states" in counts and not {"exit", "time"} & set(accumulate):
				raise NoText("reward %s counted on steps only" % e)
			if "choices" in counts and "steps" not in accumulate:
				raise NoText("reward %s counted on states only" % e)
		return 'R{"%s"}' % e

	def clock(self):
		if self.sig["rewards"].get(CLOCK) != {"choices"}:
			raise NoText("a reward for the time")
		return 'R{"%s"}' % CLOCK

	def interval(self, b):
		low, high = b.get("lower"), b.get("upper")
		if low is not None and high is not None:
			if b.get("lower-exclusive") or b.get("upper-exclusive"):
				raise NoText("a strict bound in an interval")
			return "[%s,%s]" % (self.value(low), self.value(high))
		if high is not None:
			return "<%s%s" % ("" if b.get("upper-exclusive") else "=", self.value(high, False))
		return ">%s%s" % ("" if b.get("lower-exclusive") else "=", self.value(low, False))

	def bounds(self, e):
		kinds = [k for k in ("time-bounds", "step-bounds", "reward-bounds") if k in e]
		if len(kinds) > 1:
			raise NoText("bounds of several kinds")
		if not kinds:
			return ""
		if kinds[0] != "reward-bounds":
			if self.formalism == "pta":
				b = e[kinds[0]]
				if kinds[0] != "time-bounds" or b.get("lower-exclusive") or b.get("upper-exclusive"):
					raise NoText("a bound that digital clocks preserve")
				return self.clock()[1:] + self.interval(b)
			return self.interval(e[kinds[0]])
		out = []
		for b in e["reward-bounds"]:
			r = self.reward(b["exp"], b["accumulate"])
			if r == "T":
				raise NoText("a reward for the number of steps or the time")
			out.append(r[1:] + self.interval(b["bounds"]))
		return ",".join(out)

	def path(self, e):
		op = e["op"]
		if op in ("F", "G"):
			return "%s%s %s" % (op, self.bounds(e), self.states(e["exp"]))
		if op == "U" and e["left"] is True:
			return "F%s %s" % (self.bounds(e), self.states(e["right"]))
		if op in ("U", "W", "R"):
			return "%s %s%s %s" % (self.states(e["left"], "avoid"), op, self.bounds(e), self.states(e["right"]))
		raise NoText("a label for an LTL formula")

	def compared(self, e, objective=False):
		"""A P/E/S operator, or its comparison with a bound: (text, whether it has a bound)."""
		if e.get("op") not in COMPARISONS:
			return self.quantifier(e, "=?"), False
		left, right, op = e["left"], e["right"], e["op"]
		if not (isinstance(left, dict) and left.get("op", "")[:1] in "PES"):
			left, right, op = right, left, FLIPPED[op]
		if op == "=":
			if left["op"][0] != "P" or right not in (0, 1):
				raise NoText("a comparison with =")
			op = "≥" if right == 1 else "≤"
			left = dict(left, op="Pmin" if right == 1 else "Pmax")
		if self.formalism not in MARKOV_CHAINS:
			# P>=p is about all schedulers, so about the minimum; as an objective it is about the chosen scheduler
			if not objective and left["op"][1:] != ("min" if op in ("≥", ">") else "max"):
				raise NoText("PRISM syntax for some scheduler reaching a bound")
		return self.quantifier(left, OPERATORS[op] + self.value(right, False), bare=True), True

	def quantifier(self, e, comparison, bare=False):
		op = e.get("op")
		if op not in ("Pmin", "Pmax", "Emin", "Emax", "Smin", "Smax"):
			raise NoText("PRISM syntax for %s" % op)
		opt = "" if bare or self.formalism in MARKOV_CHAINS else op[1:]
		if op[0] == "P":
			return "P%s%s [ %s ]" % (opt, comparison, self.path(e["exp"]))
		accumulate = e.get("accumulate")
		if op[0] == "S":
			if not accumulate and not (isinstance(e["exp"], str) and e["exp"] in self.sig["rewards"]):
				return "%s%s%s [ %s ]" % ("LRA" if opt else "S", opt, comparison, self.states(e["exp"], top=True))
			r = self.reward(e["exp"], accumulate)
			return "%s%s%s [ LRA ]" % (r, opt, comparison)
		if "reward-instants" in e:
			at = e["reward-instants"]
			if len(at) != 1 or "reach" in e or "time-instant" in e or "step-instant" in e:
				raise NoText("PRISM syntax for several reward bounds on an expected reward")
			by = self.reward(at[0]["exp"], at[0]["accumulate"])
			if by == "T":
				raise NoText("a reward for the number of steps or the time")
			return "%s%s%s [ C%s<=%s ]" % (self.reward(e["exp"], accumulate), opt, comparison, by[1:], self.value(at[0]["instant"], False))
		instant = next((e[k] for k in ("time-instant", "step-instant") if k in e), None)
		r = self.reward(e["exp"], accumulate)
		if instant is not None:
			what = ("C<=" if accumulate else "I=") + self.value(instant, False)
		elif "reach" in e:
			what = "F " + self.states(e["reach"])
		else:
			what = "C"
		return "%s%s%s [ %s ]" % (r, opt, comparison, what)

	def property(self, e):
		around = None
		if e.get("op") == "filter":
			if not self.sig["single-initial"] and e["fun"] in ("min", "max"):
				around = e["fun"]
			e = e["values"]
		if e.get("op") == "Multi":
			objectives = [self.compared(q["exp"], True) for q in e["properties"]]
			if sum(1 for _, bound in objectives if not bound) == 1:
				objectives.sort(key=lambda o: o[1])  # PRISM wants the optimised one first
			text = "multi(%s)" % ", ".join(t for t, _ in objectives)
		else:
			text = self.compared(e)[0]
		return 'filter(%s, %s, "init")' % (around, text) if around else text


WORDS = {"P", "Pmin", "Pmax", "R", "Rmin", "Rmax", "S", "T", "Tmin", "Tmax", "LRA", "LRAmin", "LRAmax", "min", "max", "multi", "filter", "true",
	"false", "F", "G", "U", "W", "X", "C", "I", "Fc", "F0", "Finf"}


def prism_conditions(paths):
	"""The names in PRISM models that a property may use: (formulas and Boolean variables, which are conditions, and all
	constants, variables and formulas, which a condition may compare)."""
	conditions, names = set(), set()
	for path in paths:
		with open(path, encoding="utf-8", errors="replace") as f:
			text = re.sub(r"//[^\n]*", "", f.read())
		conditions.update(x or y for x, y in re.findall(r"\bformula\s+(\w+)\s*=|\b(\w+)\s*:\s*bool\b", text))
		names.update(x or y for x, y in re.findall(r"\bconst\s+(?:(?:int|double|bool)\s+)?(\w+)|\b(\w+)\s*:\s*(?:\[|int\b|clock\b)", text))
	return conditions, conditions | names


def props_texts(path, m, sig, missing=None, known=((), ())):
	"""Property name -> text or NoText, from a PRISM property file. With missing (a dict), conditions without a label are
	used as if they had one, and missing gets them (see Printer); known: see prism_conditions()."""
	with open(path, encoding="utf-8") as f:
		source = re.sub(r"//[^\n]*", "", f.read())
	parameters = {p["name"] for p in m["parameters"]}
	out = {}
	for part in source.split(";"):
		found = re.match(r'\s*(?:"([^"]*)"\s*:)?\s*(.*\S)\s*$', part, re.S)
		if not found:
			continue
		name = found.group(1) or (m["properties"][0]["name"] if len(m["properties"]) == 1 else None)
		if name is None:
			continue
		text = re.sub(r"\[ ?(.*?) ?\]$", r"[ \1 ]", " ".join(found.group(2).split()))  # spaces as Printer writes them
		# a formula or condition of the PRISM model may have a label: "dl" for dl, "v_gt_5" for v>5
		def labelled(f):
			if f.group(1) or f.group(2) in WORDS:
				return f.group(0)
			label = (condition_name(f.group(2)) if f.group(3) else f.group(2))
			if label not in sig["labels"]:
				before, after = f.string[:f.start()].rstrip(), f.string[f.end():].lstrip()
				part = before[-1:] in ("+", "-", "*", "/", "<", ">", "=") and before[-2:] != "=>" or after[:1] in ("+", "-", "*", "/", "(")
				names = re.findall(r"\b[A-Za-z_]\w*", f.group(2))
				if missing is None or part or not set(names) <= set(known[1 if f.group(3) else 0]):  # part of a longer expression
					return f.group(0)
				wished[label] = f.group(2)
			return '"%s"' % label
		wished = {}
		text = re.sub(r'("[^"]*"|<<[^>]*>>)|(\b[A-Za-z_]\w*\b(\s*(?:>=|<=|!=|[<>=])\s*\w+\b)?)', labelled, text)
		names = set(re.findall(r'"([^"]*)"', text))
		rest = re.sub(r'"[^"]*"|<<[^>]*>>', " ", text)
		unknown = sorted(n for n in names if n not in sig["labels"] and n not in sig["rewards"] and n not in wished) + sorted(
			set(re.findall(r"\b[A-Za-z_]\w*", rest)) - WORDS - parameters)
		out[name] = NoText("a label for %s" % ", ".join(unknown)) if unknown else text
		if wished and not unknown:
			missing.setdefault("labels", {}).update(wished)
	return out


def umb_texts(folder, m, wishes=None):
	"""Property name -> text, {instance id: text} or NoText, for every property of a model with UMB files; {} for a
	model without. With wishes (a dict), the texts are as if every UMB file had the labels and rewards it lacks, and
	wishes maps instance ids to those: {"labels": {name: expression}, "rewards": {name: ...}} (see Printer)."""
	formats = {f["file"]: f for f in m["files"] if f.get("file") and os.path.isfile(os.path.join(folder, f["file"]))}
	parameters = {p["name"] for p in m["parameters"]}
	jani = {}

	def jani_texts(name, sig, missing):
		if name not in jani:
			j = load_json(os.path.join(folder, name))
			jani[name] = j.get("properties", []), {c["name"]: c["value"] for c in j.get("constants", []) if "value" in c}
		texts = {}
		for p in jani[name][0]:
			found = None if missing is None else {}
			try:
				texts[p["name"]] = Printer(sig, m["formalism"], parameters, jani[name][1], p["name"], found).property(p["expression"])
			except NoText as e:
				texts[p["name"]] = e
				continue
			for kind, what in (found or {}).items():
				missing.setdefault(kind, {}).update({k: dict(v, file=name) if kind == "rewards" else v for k, v in what.items()})
		return texts

	per_instance = {p["name"]: {} for p in m["properties"]}
	for i in m["instances"]:
		files = [formats[f] for f in i["files"] if f in formats]
		umb = next((f for f in files if f["format"] == "umb"), None)
		if umb is None:
			continue
		try:
			sig, texts = signature(os.path.join(folder, umb["file"])), {}
		except (tarfile.TarError, lzma.LZMAError, OSError, EOFError, ValueError, KeyError):
			for found in per_instance.values():
				found[i["id"]] = NoText("a readable UMB file")
			continue
		for f in files:
			if f["format"] == "jani":
				missing = None if wishes is None else {}
				texts.update({k: v for k, v in jani_texts(f["file"], sig, missing).items() if k not in texts})
				for kind, what in (missing or {}).items():
					have = wishes.setdefault(i["id"], {}).setdefault(kind, {})
					have.update({k: v for k, v in what.items() if k not in have})
		for pf in umb.get("property-files", []):
			if pf["language"] == "prism" and os.path.isfile(os.path.join(folder, pf["file"])):
				missing = None if wishes is None else wishes.setdefault(i["id"], {})
				sources = [os.path.join(folder, n) for n in umb.get("conversion", {}).get("inputs", []) if n.endswith((".prism", ".pm", ".nm", ".sm"))]
				known = prism_conditions(filter(os.path.isfile, sources)) if wishes is not None else ((), ())
				texts.update({k: v for k, v in props_texts(os.path.join(folder, pf["file"]), m, sig, missing, known).items() if k not in texts})
		for name in per_instance:
			if name in texts:  # an instance need not have every property
				per_instance[name][i["id"]] = texts[name]
	if not any(per_instance.values()):
		return {}
	out = {}
	for name, found in per_instance.items():
		good = {i: t for i, t in found.items() if isinstance(t, str)}
		if not good:
			out[name] = next(iter(found.values()), NoText("a source for the property"))
		elif len(good) == len(found) and len(set(good.values())) == 1:
			out[name] = next(iter(good.values()))
		else:
			out[name] = good
	return out


def main():
	sys.stdout.reconfigure(encoding="utf-8")
	n, without = 0, []
	for mid in model_ids(QVBS_ROOT):
		folder = os.path.join(QVBS_ROOT, "models", mid)
		for name, text in umb_texts(folder, load_json(os.path.join(folder, "model.json"))).items():
			n += 1
			if isinstance(text, NoText):
				without.append("%s %s: needs %s" % (mid, name, text))
	print("\n".join(without))
	print("%d of the %d properties of models with UMB files have no text" % (len(without), n))


if __name__ == "__main__":
	main()
