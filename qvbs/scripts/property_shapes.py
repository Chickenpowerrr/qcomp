"""The shape of a property: what kind of question it asks, derived from its JANI expression.

Usage: python qvbs/scripts/property_shapes.py [--root DIR]

The 'type' of a property in model.json is one string from the QVBS 1.0 vocabulary (prob-reach, exp-reward-time-bounded,
multi-objective, ...). Its shape describes the same property along separate dimensions:

  measure     probability | expectation | long-run | ltl | multi-objective
  opt         min | max: what is optimised over the strategies; left out for Markov chains, where there is no choice
  bounds      [time | step | reward]: bounds on the path, for probabilities
  horizon     for expectations: reach (until a target), total (no target), cumulative (accumulated up to a bound)
              or instant (the reward at an instant)
  query       value | threshold (compared to a bound, e.g. P>=1) | pareto | numerical | achievability (multi-objective)
              | solution-function | feasibility | verification (parametric, from the property's 'query' in model.json)
  bound       the bound a threshold query or a constraint compares to, e.g. '>= 7/25' (in JANI's symbols)
  objectives  for multi-objective properties: the shape of each objective; one with a 'bound' is a constraint
  source      jani (derived from the JANI property) or type (from the type string, for properties without a JANI file)

update_derived.py writes the shape of every property into its model.json; the website's Property types filter uses it.
Run this script to write reports/property-shapes-report.md, which lists where the shape and the type (or the reference
results) disagree.
"""

import argparse
import os
import re
import sys

from qvbs_common import QVBS_ROOT, load_json, model_ids, write_report

# Models without nondeterminism: Pmin and Pmax are the same there, so a shape has no 'opt'.
MARKOV_CHAINS = {"dtmc", "ctmc", "pdtmc"}
COMPARISONS = {"<", "≤", ">", "≥", "=", "≠"}
QUANTIFIERS = {"Pmin", "Pmax", "Emin", "Emax", "Smin", "Smax"}
BOUND_KEYS = (("time-bounds", "time"), ("step-bounds", "step"), ("reward-bounds", "reward"))
INSTANT_KEYS = ("time-instant", "step-instant", "reward-instants")


FLIPPED = {"<": ">", "≤": "≥", ">": "<", "≥": "≤", "=": "=", "≠": "≠"}
ARITHMETIC = {"+", "-", "*", "/", "pow"}


def expression_text(e):
	"""A bound such as {"op": "/", "left": 7, "right": 25} as text ("7/25"); "…" for anything but simple arithmetic."""
	if isinstance(e, bool):
		return "true" if e else "false"
	if isinstance(e, (int, float)):
		return str(int(e)) if float(e).is_integer() else repr(e)
	if isinstance(e, str):
		return e
	if isinstance(e, dict) and e.get("op") in ARITHMETIC:
		def side(x):
			t = expression_text(x)
			return "(%s)" % t if isinstance(x, dict) else t
		return "%s%s%s" % (side(e.get("left")), "^" if e["op"] == "pow" else e["op"], side(e.get("right")))
	return "…"


def _quantifier(e):
	"""The P/E/S operator in a (possibly compared) expression, and the bound it is compared to ('≥ 7/25'), or None."""
	if isinstance(e, dict):
		if e.get("op") in QUANTIFIERS:
			return e, None
		if e.get("op") in COMPARISONS:
			for side, other, op in (("left", "right", e["op"]), ("right", "left", FLIPPED[e["op"]])):
				q, _ = _quantifier(e.get(side))
				if q is not None:
					return q, "%s %s" % (op, expression_text(e.get(other)))
	return None, None


def _single(q, bound, markov_chain):
	"""Shape of one P/E/S operator."""
	op = q["op"]
	shape = {}
	if op[0] == "P":
		shape["measure"] = "probability"
		path = q.get("exp") if isinstance(q.get("exp"), dict) else {}
		bounds = [name for key, name in BOUND_KEYS if key in path]
		if bounds:
			shape["bounds"] = bounds
	elif op[0] == "E":
		shape["measure"] = "expectation"
		if any(k in q for k in INSTANT_KEYS):
			shape["horizon"] = "cumulative" if q.get("accumulate") else "instant"
		elif "reach" in q:
			shape["horizon"] = "reach"
		else:
			shape["horizon"] = "total"
		bounds = [name for key, name in BOUND_KEYS if key in q]
		if bounds:
			shape["bounds"] = bounds
	else:
		shape["measure"] = "long-run"
	if not markov_chain:
		shape["opt"] = op[1:]
	shape["query"] = "threshold" if bound else "value"
	if isinstance(bound, str):
		shape["bound"] = bound
	return shape


def jani_shape(expression, formalism):
	"""Shape of a JANI property expression, or None if it is not one QVBS uses."""
	markov_chain = formalism in MARKOV_CHAINS
	e = expression
	threshold = False
	if isinstance(e, dict) and e.get("op") == "filter":
		threshold = e.get("fun") in ("∀", "∃")  # e.g. filter(∀, Pmax(F x) = 1, initial)
		e = e.get("values")
	if isinstance(e, dict) and e.get("op") == "Multi":
		objectives = []
		for o in e.get("properties", []):
			q, bound = _quantifier(o.get("exp"))
			if q is None:
				return None
			s = _single(q, bound, markov_chain)
			del s["query"]  # an objective with a 'bound' is a constraint, one without is optimised
			objectives.append(s)
		optimised = sum(1 for o in objectives if "bound" not in o)
		query = "achievability" if optimised == 0 else "numerical" if optimised == 1 else "pareto"
		return {"measure": "multi-objective", "query": query, "objectives": objectives}
	q, bound = _quantifier(e)
	if q is None:
		return None
	return _single(q, bound or threshold, markov_chain)


TYPE_RE = re.compile(r"^(prob-reach|exp-reward|exp-time|exp-steps|steady-state-prob|steady-state-reward)(?:-(time|step|reward)-(bounded|instant))?$")


def type_shape(prop, formalism, props_by_name=None):
	"""Shape implied by the type string of a property in model.json (no 'opt': the type does not say)."""
	t = prop["type"]
	if t in ("multi-objective", "pareto"):
		shape = {"measure": "multi-objective"}
		if t == "pareto":
			shape["query"] = "pareto"
		objectives = []
		for o in prop.get("objectives", []):
			named = (props_by_name or {}).get(o.get("property"))
			s = type_shape(named, formalism) if named else {}
			s.pop("query", None)
			if o.get("bound"):
				s["bound"] = o["bound"]
			objectives.append(s)
		if objectives:
			shape["objectives"] = objectives
		return shape
	if t == "ltl":
		return {"measure": "ltl", "query": "value"}
	m = TYPE_RE.match(t)
	if not m:
		return {}
	base, bound, kind = m.groups()
	if base == "prob-reach":
		shape = {"measure": "probability"}
		if bound:
			shape["bounds"] = [bound]
	elif base.startswith("exp-"):
		shape = {"measure": "expectation", "horizon": "reach" if not bound else "cumulative" if kind == "bounded" else "instant"}
	else:
		shape = {"measure": "long-run"}
	shape["query"] = "value"
	return shape


def with_query(shape, prop):
	"""The parametric query of a property (model.json 'query') replaces the query derived from the expression."""
	if prop.get("query"):
		shape = dict(shape, query=prop["query"]["kind"])
	return shape


def jani_property_expressions(model_dir, m):
	"""Property name -> JANI expression, from the smallest local JANI file of the model that has the property."""
	files = [f for f in m["files"] if f["format"] == "jani" and "file" in f and os.path.exists(os.path.join(model_dir, f["file"]))]
	files.sort(key=lambda f: os.path.getsize(os.path.join(model_dir, f["file"])))
	wanted = {p["name"] for p in m["properties"]}
	found = {}
	for f in files:
		missing = wanted.intersection(f["properties"]) - set(found)
		if not missing:
			continue
		jani = load_json(os.path.join(model_dir, f["file"]))
		for p in jani.get("properties", []):
			if p["name"] in missing:
				found[p["name"]] = p["expression"]
		if len(found) == len(wanted):
			break
	return found


def model_shapes(model_dir, m):
	"""Property name -> shape, for every property of a model."""
	expressions = jani_property_expressions(model_dir, m)
	props_by_name = {p["name"]: p for p in m["properties"]}
	shapes = {}
	for p in m["properties"]:
		s = jani_shape(expressions[p["name"]], m["formalism"]) if p["name"] in expressions else None
		if s is not None:
			s["source"] = "jani"
		else:
			s = dict(type_shape(p, m["formalism"], props_by_name), source="type")
		shapes[p["name"]] = with_query(s, p)
	return shapes


def _core(shape):
	return {k: v for k, v in shape.items() if k in ("measure", "bounds", "horizon")}


def value_query(value):
	"""What a multi-objective reference value answers: a Pareto front, a number or a yes/no."""
	if isinstance(value, bool):
		return "achievability"
	if isinstance(value, dict) and "points" in value:
		return "pareto"
	return "numerical"


def disagreements(m, shapes):
	"""Where the derived shape of a property contradicts its type, its objectives or its reference results."""
	out = []
	props_by_name = {p["name"]: p for p in m["properties"]}
	for p in m["properties"]:
		s = shapes[p["name"]]
		if s["source"] != "jani":
			continue
		t = type_shape(p, m["formalism"], props_by_name)
		if s["measure"] != "multi-objective":
			if _core(s) != _core(t):
				out.append((p["name"], "type `%s` says %s, the JANI property is %s" % (p["type"], describe(t), describe(s))))
			continue
		if t.get("measure") != "multi-objective":
			out.append((p["name"], "type `%s`, but the JANI property is multi-objective" % p["type"]))
			continue
		objs = p.get("objectives", [])
		if len(objs) != len(s["objectives"]):
			out.append((p["name"], "model.json lists %d objectives, the JANI property has %d" % (len(objs), len(s["objectives"]))))
		else:
			for k, (o, so) in enumerate(zip(objs, s["objectives"])):
				named = props_by_name.get(o.get("property"))
				if named and _core(type_shape(named, m["formalism"])) != _core(so):
					out.append((p["name"], "objective %d is `%s` (%s), the JANI objective is %s" % (k + 1, named["name"], named["type"], describe(so))))
				if o.get("direction") and "bound" not in so and so.get("opt") and o["direction"] != so["opt"]:
					out.append((p["name"], "objective %d: model.json says %s, the JANI objective %s" % (k + 1, o["direction"], so["opt"])))
		answered = {value_query(r["value"]) for i in m["instances"] for r in i.get("reference-results", []) if r["property"] == p["name"]}
		for q in sorted(answered - {s["query"]}):
			out.append((p["name"], "the JANI property asks for %s, but reference results are %s" % (QUERY_TEXT[s["query"]], QUERY_TEXT[q])))
	return out


QUERY_TEXT = {"pareto": "a Pareto front (Pareto query)", "numerical": "a number (numerical query)", "achievability": "yes/no (achievability query)"}
HORIZON_TEXT = {"reach": "reachability reward", "total": "total reward", "cumulative": "cumulative reward", "instant": "instantaneous reward"}


def describe(shape):
	"""Short text such as 'max probability, time-bounded'."""
	if not shape:
		return "unknown"
	words = [shape.get("opt", ""), shape["measure"]]
	extra = []
	if shape.get("bounds"):
		extra.append("/".join(shape["bounds"]) + "-bounded")
	if shape.get("horizon"):
		extra.append(HORIZON_TEXT[shape["horizon"]])
	if shape.get("bound"):
		extra.append(shape["bound"])
	return " ".join(w for w in words if w) + (" (%s)" % ", ".join(extra) if extra else "")


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--root", default=QVBS_ROOT, help="QVBS root folder (default: the folder containing scripts/)")
	args = ap.parse_args(argv)
	counts, from_type, rows = {}, [], []
	for mid in model_ids(args.root):
		m = load_json(os.path.join(args.root, "models", mid, "model.json"))
		shapes = model_shapes(os.path.join(args.root, "models", mid), m)
		for name, s in shapes.items():
			key = describe({k: v for k, v in s.items() if k not in ("opt", "bound")}) + ("" if s.get("query") in ("value", None) else ", " + s["query"])
			counts[key] = counts.get(key, 0) + 1
			if s["source"] == "type":
				from_type.append("%s.%s" % (mid, name))
		rows += [(mid, name, text) for name, text in disagreements(m, shapes)]
	lines = ["# Property shapes", "",
		"Generated by `scripts/property_shapes.py`. The shape of a property is derived from its JANI expression; "
		"see the script's docstring and DESIGN.md (\"Property shapes\").", "",
		"## Shapes", "", "| Shape | Properties |", "|---|---|"]
	lines += ["| %s | %d |" % (k, n) for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
	lines += ["", "## Without a JANI property (%d)" % len(from_type), "",
		"Their shape comes from the type string, so it has no min/max: " + (", ".join("`%s`" % x for x in from_type) or "none") + ".", "",
		"## Disagreements (%d)" % len(rows), ""]
	lines += ["- `%s` `%s`: %s" % r for r in rows] or ["None."]
	write_report("property-shapes-report.md", lines)
	print("wrote reports/property-shapes-report.md (%d disagreements)" % len(rows))
	return 0


if __name__ == "__main__":
	sys.exit(main())
