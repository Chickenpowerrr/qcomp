"""Shared helpers for the QVBS 2 scripts: JSON files, instances and their files, reference values and medals, groups,
and running Storm in Docker."""

import gzip
import json
import math
import os
import subprocess
import sys
from fractions import Fraction

# Some exact reference results have numerators/denominators with thousands of digits.
sys.set_int_max_str_digits(0)

QVBS_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCHEMA_DIR = os.path.join(QVBS_ROOT, "schema")
REPORTS_DIR = os.path.join(QVBS_ROOT, "reports")  # generated reports and failure lists of the scripts

MEDALS = ["platinum", "gold", "silver", "bronze", "none"]  # best first

# Bronze is a modeller's claim (since 2026-12-01; it was a separate "claimed" badge before). Unsound methods get no
# medal: such values are kept and shown, but the property counts as having no reference result.
METHOD_MEDAL = {
	"verified-pipeline": "platinum",
	"exact": "gold",
	"interval-safe-rounding": "gold",
	"interval-float": "silver",
	"analytical": "bronze",
	"claimed": "bronze",
	"iterative-unsound": "none",
	"simulation": "none",
	"unknown": "none",
}
CLAIM_METHODS = ("analytical", "claimed")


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


def write_report(name, lines):
	"""Write a generated Markdown report to reports/<name>."""
	os.makedirs(REPORTS_DIR, exist_ok=True)
	with open(os.path.join(REPORTS_DIR, name), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")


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


# ---------------------------------------------------------------- instances and their files

def normalize_param_value(v):
	"""Make parameter values comparable: 10 and 10.0 are equal, but True and 1 are not."""
	if isinstance(v, bool):
		return ("bool", v)
	if isinstance(v, (int, float)):
		f = float(v)
		return ("num", int(f) if f.is_integer() else f)
	return ("str", str(v))


def valuation_extends(full, part):
	"""True if every parameter in 'part' has the same value in 'full'."""
	return all(k in full and normalize_param_value(full[k]) == normalize_param_value(v) for k, v in part.items())


def constant_string(model, inst):
	"""The instance's open parameters as Storm's --constants argument, e.g. "N=16,MAX=2"."""
	parts = []
	for p in model["parameters"]:
		if p["kind"] == "open" and p["name"] in inst["parameters"]:
			v = inst["parameters"][p["name"]]
			parts.append("%s=%s" % (p["name"], ("true" if v else "false") if isinstance(v, bool) else v))
	return ",".join(parts)


def known_states(inst):
	"""The largest state count in the instance's characteristics (inf for "∞"), or None if there is none."""
	vals = [s.get("states") for s in inst.get("characteristics", [])]
	if "∞" in vals:
		return math.inf
	nums = [v for v in vals if isinstance(v, int)]
	return max(nums) if nums else None


def local_files(model, inst, formats=("jani", "umb"), prop=None):
	"""The instance's local files in the given formats (and with the property, if given), best first: in the order of
	'formats', then plain files before derived ones (such as *.multi.jani), then by the fewest requirements."""
	files = {f["file"]: f for f in model["files"] if "file" in f}
	found = [files[k] for k in inst["files"] if k in files and files[k]["format"] in formats
		and (prop is None or prop in files[k]["properties"])]
	return sorted(found, key=lambda f: (formats.index(f["format"]), "derived-from" in f, len(f["requires"])))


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
	"""Best result (by medal) and cross-validation flag for one property's reference results."""
	if not results:
		return None
	ranked = sorted(results, key=lambda r: MEDALS.index(medal_of(r)))
	best = ranked[0]
	tool_results = [r for r in results if r["method"] not in CLAIM_METHODS and "tool" in r]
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
	return {"reference": summary, "cross-validated": cross}


# ---------------------------------------------------------------- groups

def expand_groups(group_ids, groups_by_id):
	"""Add all ancestors of the given groups, keeping a stable order."""
	out = []
	for g in group_ids:
		while g and g not in out:
			out.append(g)
			g = groups_by_id.get(g, {}).get("parent")
	return out


# ---------------------------------------------------------------- Storm in Docker

def run_in_docker(image, command, mounts, memory, timeout=None):
	"""Run 'command' in a new container of 'image' with a memory limit; 'mounts' maps host folders to container paths
	(add ":ro" for read-only). With a timeout (seconds), the command runs under 'timeout' inside the container.
	Returns (process, failure): failure is None, ("timeout", "timeout after N s") or ("memory", "out of memory (limit M)");
	process is None if the container did not end in time."""
	cmd = ["docker", "run", "--rm", "--memory", memory]
	for host, inside in mounts.items():
		cmd += ["-v", "%s:%s" % (host.replace("\\", "/"), inside)]
	cmd.append(image)
	if timeout:
		cmd += ["timeout", str(timeout)]
	cmd += command
	timed_out = ("timeout", "timeout after %s s" % timeout)
	try:
		# MSYS_NO_PATHCONV stops Git Bash on Windows from rewriting the container paths.
		p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 120 if timeout else None,
			env=dict(os.environ, MSYS_NO_PATHCONV="1"))
	except subprocess.TimeoutExpired:
		return None, timed_out
	if timeout and p.returncode == 124:
		return p, timed_out
	if p.returncode in (137, 9, -9):  # killed; 'timeout' passes on 9 when the out-of-memory killer stops the command
		return p, ("memory", "out of memory (limit %s)" % memory)
	return p, None
