"""Shared helpers for the QVBS 2 scripts (migration, catalogue, validation)."""

import gzip
import json
import math
import os
import sys
from fractions import Fraction

# Some exact reference results have numerators/denominators with thousands of digits.
sys.set_int_max_str_digits(0)

QVBS_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCHEMA_DIR = os.path.join(QVBS_ROOT, "schema")

MEDALS = ["platinum", "gold", "silver", "bronze", "claimed", "none"]  # best first

METHOD_MEDAL = {
	"verified-pipeline": "platinum",
	"exact": "gold",
	"interval-safe-rounding": "gold",
	"interval-float": "silver",
	"iterative-unsound": "bronze",
	"simulation": "bronze",
	"analytical": "claimed",
	"claimed": "claimed",
	"unknown": "none",
}


def load_json(path):
	"""Load JSON, tolerating a UTF-8 byte order mark (several QVBS 1 files have one) and gzip compression (*.gz)."""
	opener = gzip.open if path.endswith(".gz") else open
	with opener(path, "rt", encoding="utf-8-sig") as f:
		return json.load(f)


def dump_json(obj):
	return json.dumps(obj, indent="\t", ensure_ascii=False) + "\n"


def write_json(path, obj):
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w", encoding="utf-8", newline="\n") as f:
		f.write(dump_json(obj))


def load_schema(name):
	return load_json(os.path.join(SCHEMA_DIR, name + ".schema.json"))


def read_version(root):
	path = os.path.join(root, "VERSION")
	if os.path.exists(path):
		with open(path, encoding="utf-8") as f:
			return f.read().strip()
	return "unversioned"


def model_ids(root):
	models_dir = os.path.join(root, "models")
	if not os.path.isdir(models_dir):
		return []
	return sorted(d for d in os.listdir(models_dir) if os.path.isfile(os.path.join(models_dir, d, "model.json")))


# ---------------------------------------------------------------- parameter values

def normalize_param_value(v):
	"""Make parameter values comparable: 10 and 10.0 are equal, but True and 1 are not."""
	if isinstance(v, bool):
		return ("bool", v)
	if isinstance(v, (int, float)):
		f = float(v)
		return ("num", int(f) if f.is_integer() else f)
	return ("str", str(v))


def same_valuation(a, b):
	return a.keys() == b.keys() and all(normalize_param_value(a[k]) == normalize_param_value(b[k]) for k in a)


def valuation_extends(full, part):
	"""True if every parameter in 'part' has the same value in 'full'."""
	return all(k in full and normalize_param_value(full[k]) == normalize_param_value(v) for k, v in part.items())


def format_param_value(v):
	if isinstance(v, bool):
		return "true" if v else "false"
	if isinstance(v, float) and v.is_integer():
		return str(int(v))
	return str(v)


def instance_id(model_id, parameter_names, valuation):
	"""<model>.<v1>-<v2>-..., values in parameter declaration order (same convention as QVBS 1 file names)."""
	values = [format_param_value(valuation[p]) for p in parameter_names if p in valuation]
	return model_id + ("." + "-".join(values) if values else "")


# ---------------------------------------------------------------- reference values and medals

def medal_of(result):
	cert = result.get("certificate")
	if cert and cert.get("checker", {}).get("verified"):
		return "platinum"
	return METHOD_MEDAL.get(result["method"], "none")


def value_as_fraction(v):
	if isinstance(v, dict) and "num" in v:
		return Fraction(int(v["num"]), int(v["den"]))
	return None


def value_as_float(v):
	if isinstance(v, bool):
		return None
	if isinstance(v, (int, float)):
		return float(v)
	if v == "∞":
		return math.inf
	if v == "-∞":
		return -math.inf
	if isinstance(v, dict):
		if "approx" in v:
			return float(v["approx"])
		if "lower" in v:
			return (v["lower"] + v["upper"]) / 2
	return None


def values_agree(a, b, rel_tol=1e-6, abs_tol=1e-12):
	"""Whether two reference values agree, for cross-validation."""
	if isinstance(a, bool) or isinstance(b, bool):
		return a is b
	fa, fb = value_as_fraction(a), value_as_fraction(b)
	if fa is not None and fb is not None:
		return fa == fb
	for x, y in ((a, b), (b, a)):
		if isinstance(x, dict) and "lower" in x:
			fy = value_as_float(y)
			if fy is None:
				return False
			slack = max(abs_tol, rel_tol * abs(fy))
			if isinstance(y, dict) and "lower" in y:  # two intervals: overlap
				return x["lower"] - slack <= y["upper"] and y["lower"] - slack <= x["upper"]
			return x["lower"] - slack <= fy <= x["upper"] + slack
	fa, fb = value_as_float(a), value_as_float(b)
	if fa is None or fb is None:
		return a == b
	if math.isinf(fa) or math.isinf(fb):
		return fa == fb
	return math.isclose(fa, fb, rel_tol=rel_tol, abs_tol=abs_tol)


def summarize_reference_results(results):
	"""Best result (by medal), cross-validation flag and claimed flag for one property's reference results."""
	if not results:
		return None
	ranked = sorted(results, key=lambda r: MEDALS.index(medal_of(r)))
	best = ranked[0]
	tool_results = [r for r in results if medal_of(r) not in ("claimed", "none") and "tool" in r]
	cross = False
	for i, r in enumerate(tool_results):
		for s in tool_results[i + 1:]:
			if r["tool"]["name"] != s["tool"]["name"] and values_agree(r["value"], s["value"]):
				cross = True
	summary = {
		"value": best["value"],
		"medal": medal_of(best),
		"method": best["method"],
	}
	if "tool" in best:
		summary["tool"] = best["tool"]["name"]
	return {
		"reference": summary,
		"cross-validated": cross,
		"claimed": any(medal_of(r) == "claimed" for r in results),
		"needs-review": any("needs-review" in r for r in results),
	}


# ---------------------------------------------------------------- groups

def expand_groups(group_ids, groups_by_id):
	"""Add all ancestors of the given groups, keeping a stable order."""
	out = []
	for g in group_ids:
		while g and g not in out:
			out.append(g)
			g = groups_by_id.get(g, {}).get("parent")
	return out
