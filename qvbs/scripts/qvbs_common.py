"""Shared helpers for the QVBS 2 scripts: JSON files, instances and their files, reference values and medals, groups,
and running Storm in Docker."""

import contextlib
import gzip
import json
import math
import os
import queue
import subprocess
import sys
import re
from decimal import Decimal
from fractions import Fraction

# Some exact reference results have numerators/denominators with thousands of digits.
sys.set_int_max_str_digits(0)

QVBS_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCHEMA_DIR = os.path.join(QVBS_ROOT, "schema")
REPORTS_DIR = os.path.join(QVBS_ROOT, "reports")  # generated reports and failure lists of the scripts

# The collections of models, each in its own folder below the QVBS root (DESIGN.md, "Regression tests"): the benchmark
# set, and the models of the regression tests, which are kept apart so that they never appear in the benchmark set's
# catalogue. Model ids are unique over all collections. Scripts that work on one collection at a time (computing
# characteristics and reference results) select it with use_collection; the others name it where they need it.
COLLECTIONS = {"benchmark": "models", "regression": "regression/models"}
_current_collection = ["benchmark"]


def use_collection(name):
	"""Select the collection that model_ids, model_dir and the reports of this script refer to by default."""
	if name not in COLLECTIONS:
		raise ValueError("unknown collection %s" % name)
	_current_collection[0] = name


def current_collection():
	return _current_collection[0]


def collection_path(collection=None):
	"""The folder of a collection's models relative to the QVBS root, with '/', e.g. "regression/models"."""
	return COLLECTIONS[collection or current_collection()]


def models_dir(root=QVBS_ROOT, collection=None):
	return os.path.join(root, *collection_path(collection).split("/"))


def model_dir(mid, root=QVBS_ROOT, collection=None):
	return os.path.join(models_dir(root, collection), mid)


def report_path(name):
	"""reports/<name> for the benchmark set, reports/regression-<name> for the regression tests."""
	prefix = "" if current_collection() == "benchmark" else current_collection() + "-"
	return os.path.join(REPORTS_DIR, prefix + name)


def add_collection_option(ap):
	"""--collection for the scripts that compute results; call use_collection(args.collection) after parsing."""
	ap.add_argument("--collection", choices=sorted(COLLECTIONS), default="benchmark",
		help="the models to work on: the benchmark set (default) or the models of the regression tests")

MEDALS = ["platinum", "gold", "silver", "bronze", "none"]  # best first

# Bronze is a modeller's claim (since 2026-12-01; it was a separate "claimed" badge before). Unsound methods get no
# medal: such values are kept and shown, but the property counts as having no reference result.
METHOD_MEDAL = {
	"exact": "gold",
	"interval-safe-rounding": "gold",
	"interval-float": "silver",
	"analytical": "bronze",
	"claimed": "bronze",
	"iterative-unsound": "none",
	"simulation": "none",
	"unknown": "none",
}


def load_json(path):
	"""Load JSON, tolerating a UTF-8 byte order mark (several QVBS 1.0 files have one) and gzip compression (*.gz)."""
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
	"""Write a generated Markdown report to reports/<name> (reports/regression-<name> for the regression tests)."""
	os.makedirs(REPORTS_DIR, exist_ok=True)
	with open(report_path(name), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")


def load_schema(name):
	return load_json(os.path.join(SCHEMA_DIR, name + ".schema.json"))


def read_version(root):
	path = os.path.join(root, "VERSION")
	if os.path.exists(path):
		with open(path, encoding="utf-8") as f:
			return f.read().strip()
	return "unversioned"


def model_ids(root, collection=None):
	"""The ids of the models of a collection (default: the current one), sorted."""
	folder = models_dir(root, collection)
	if not os.path.isdir(folder):
		return []
	return sorted(d for d in os.listdir(folder) if os.path.isfile(os.path.join(folder, d, "model.json")))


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


# JANI files that Storm 2.0.0 builds wrongly (known-issues.md, "variables another automaton sets in the same step"):
# nothing is computed from them.
STORM_WRONG = {"dtn-routing.example-reliable.jani", "dtn-routing.walker-reliable.jani"}


def local_files(model, inst, formats=("jani", "umb"), prop=None):
	"""The instance's local files in the given formats (and with the property, if given), best first: in the order of
	'formats', then plain files before derived ones (such as *.multi.jani), then by the fewest requirements."""
	files = {f["file"]: f for f in model["files"] if "file" in f}
	found = [files[k] for k in inst["files"] if k in files and files[k]["format"] in formats
		and (prop is None or prop in files[k]["properties"])]
	return sorted(found, key=lambda f: (formats.index(f["format"]), "derived-from" in f, len(f["requires"])))


def size_means(stats):
	"""mean-choices (choices per state, nondeterministic models) and mean-branching (branches per choice) from the
	counts of a characteristics entry; a Markov chain stores no 'choices' and has one choice per state."""
	out = {}
	states, branches = stats.get("states"), stats.get("branches")
	if not isinstance(states, int) or not isinstance(branches, int) or states == 0:
		return out
	choices = stats.get("choices")
	if isinstance(choices, int):
		out["mean-choices"] = float("%.6g" % (choices / states))
	else:
		choices = states
	if choices:
		out["mean-branching"] = float("%.6g" % (branches / choices))
	return out


# The characteristics that characteristics_worker.py computes, by group, in the order they are stored (the groups match
# the sections of the website, site/characteristics.js, except that "size" holds the Size and Type-specific sections and
# "branches" the Shape and Probabilities and rates sections). "size" needs only the built model and is always computed;
# the others only up to the graph limit, "convergence" only for DTMCs and CTMCs, "symbolic" only for JANI files
# (CHARACTERISTIC_FORMALISMS). A field may also be left out within its group, e.g. reward fields for a model without
# rewards, the exitable end components of a Markov chain, or the mixing time of a periodic chain.
CHARACTERISTIC_GROUPS = {
	"size": ("states", "choices", "branches", "markovian-states", "observations", "max-observation-size", "players",
		"clocks", "max-clock-constant", "parameters", "initial-states", "mean-choices", "mean-branching"),
	"branches": ("max-choices", "nondeterministic-states", "max-branching", "parametric-branches", "min-nonzero-probability",
		"distinct-probabilities", "max-self-loop-probability", "max-exit-rate", "rate-ratio"),
	"graph": ("max-scc-size", "transient-cycle-states", "bfs-depth"),
	"end-components": ("nontrivial-mecs", "max-mec-size", "exitable-mecs", "states-in-exitable-mecs"),
	"rewards": ("rewards", "reward-ratio", "zero-reward-ec-states", "reward-ranges"),
	"convergence": ("transient-relaxation-time", "bscc-relaxation-time", "mixing-time"),
	"symbolic": ("dd-variables", "mtbdd-nodes"),
}
# pta: of its digital-clocks MDP, which the worker reads as a UMB file (so no symbolic fields)
CHARACTERISTIC_FORMALISMS = {"convergence": {"dtmc", "ctmc"},
	"symbolic": {"dtmc", "ctmc", "mdp", "ma"}}


def characteristic_group(field):
	"""The group that computes a characteristic, or None for provenance fields and fields of other tools."""
	return next((g for g, fields in CHARACTERISTIC_GROUPS.items() if field in fields), None)


# ---------------------------------------------------------------- reference values and medals

def medal_of(result):
	"""Platinum for a certificate accepted by a formally verified checker (which checks the value for the explicit model
	the tool built; building that model is not verified), else the medal of the method."""
	if result.get("certificate", {}).get("checker", {}).get("verified"):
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


def fronts_agree(a, b, directions=None, rel_tol=1e-6, abs_tol=1e-12):
	"""Whether two Pareto fronts (lists of points) can approximate the same achievable set: for every weight vector w
	(non-negative, summing to 1, coordinates of minimised objectives negated) the largest weighted sum over a and over b
	differ by at most the tolerance. The fronts of two approximations with absolute precisions e1 and e2 differ by at
	most e1 + e2 in each such direction, so a larger difference shows that one of them is wrong. Checked for the axes,
	the pairs of axes and the uniform weights (all weights in {0, 1, 2} up to four objectives)."""
	if not a or not b or len({len(p) for p in a + b}) != 1:
		return False
	d = len(a[0])
	signs = [-1 if (directions or [])[i:i + 1] == ["min"] else 1 for i in range(d)]
	if d <= 4:
		weights = [[]]
		for _ in range(d):
			weights = [w + [k] for w in weights for k in (0, 1, 2)]
		weights = [w for w in weights if any(w)]
	else:
		weights = [[int(i == j) for i in range(d)] for j in range(d)] + [[1] * d]
		weights += [[int(i in (j, k)) for i in range(d)] for j in range(d) for k in range(j + 1, d)]
	scale = max(1.0, max(abs(x) for p in a + b for x in p))
	tol = abs_tol + rel_tol * scale
	for w in weights:
		total = sum(w)
		def best(points):
			return max(sum(wi * si * x for wi, si, x in zip(w, signs, p)) for p in points) / total
		if abs(best(a) - best(b)) > tol:
			return False
	return True


def values_agree(a, b, rel_tol=1e-6, abs_tol=1e-12, approximate=False, directions=None):
	"""Whether two reference values agree, e.g. a new value and the one it replaces. Two exact rationals must be equal
	unless 'approximate' says that one of them is only exact up to a precision (e.g. Storm's multi-objective queries in
	exact arithmetic). Pareto fronts are compared with fronts_agree(), using the objectives' directions."""
	if isinstance(a, bool) or isinstance(b, bool):
		return a is b
	pa, pb = isinstance(a, dict) and "points" in a, isinstance(b, dict) and "points" in b
	if pa or pb:
		return pa and pb and fronts_agree(a["points"], b["points"], directions, rel_tol, abs_tol)
	fa, fb = value_as_fraction(a), value_as_fraction(b)
	if fa is not None and fb is not None and not approximate:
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


def is_probability(prop_type):
	"""Whether a property type's values are probabilities (in [0, 1])."""
	return prop_type.startswith("prob-") or prop_type == "steady-state-prob"


def sound_interval(value, precision, probability=False):
	"""A number from a sound method up to an absolute precision (Silver), as the interval that precision guarantees:
	{lower, upper} = value -/+ precision, computed in decimal so that the bounds keep the value's digits, and within
	[0, 1] for probabilities. None for other values (booleans, Pareto fronts, infinity) or other precisions."""
	if isinstance(value, bool) or not isinstance(value, (int, float)) or not precision or set(precision) != {"absolute"}:
		return None
	v, eps = Decimal(repr(value)), Decimal(repr(precision["absolute"]))
	lower, upper = float(v - eps), float(v + eps)
	if probability:
		lower, upper = max(lower, 0.0), min(upper, 1.0)
	return {"lower": lower, "upper": upper}


def looseness(result):
	"""How far the value may be from the true one: the width of an interval, else the largest precision given (also
	for exact arithmetic up to a precision, as in multi-objective queries), else 0 for exact values; infinite
	otherwise."""
	v = result["value"]
	if isinstance(v, dict) and "lower" in v:
		return v["upper"] - v["lower"]
	if result.get("precision"):
		return max(result["precision"].values())
	return 0 if result["method"] == "exact" else math.inf


def best_result(results):
	"""The reference result to keep of several for one property (each property of an instance keeps one): the best
	medal, then the tightest value (looseness()), then the newest; the first one on a full tie."""
	def newest(r):
		digits = r.get("date", "").replace("-", "")
		return -int(digits) if digits.isdigit() else 0
	return min(results, key=lambda r: (MEDALS.index(medal_of(r)), looseness(r), newest(r)))


def summarize_reference_results(results):
	"""The catalogue's summary of one property's reference result (validate.py allows only one)."""
	if not results:
		return None
	best = best_result(results)
	summary = {
		"value": best["value"],
		"medal": medal_of(best),
		"method": best["method"],
	}
	if "tool" in best:
		summary["tool"] = best["tool"]["name"]
	return {"reference": summary}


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

def run_in_docker(image, command, mounts, memory, timeout=None, pool=None):
	"""Run 'command' in a new container of 'image' with a memory limit; 'mounts' maps host folders to container paths
	(add ":ro" for read-only).
	- Without a pool: the timeout (seconds) is a wall-time limit, enforced with 'timeout' inside the container.
	- With a CorePool 'pool' (--benchexec): the command runs under BenchExec (measure.py) on CPU cores of its own,
	  the timeout is a CPU-time limit, and process.measured holds the CPU time, wall time and peak memory.
	Returns (process, failure): failure is None, ("timeout", "timeout after N s") or ("memory", "out of memory (limit M)"),
	also when the tool stopped itself for lack of memory (see own_memory_failure); process is None if the container did
	not end in time."""
	if pool is not None:
		with pool.take() as cpus:
			return run_measured(image, command, mounts, memory, timeout, cpus)
	cmd = ["docker", "run", "--rm", "--memory", memory] + volume_args(mounts) + [image]
	if timeout:
		cmd += ["timeout", str(timeout)]
	p = docker(cmd + command, timeout + 120 if timeout else None)
	if p is None or (timeout and p.returncode == 124):
		return p, ("timeout", "timeout after %s s" % timeout)
	if p.returncode in (137, 9, -9):  # killed; 'timeout' passes on 9 when the out-of-memory killer stops the command
		return p, ("memory", "out of memory (limit %s)" % memory)
	return p, own_memory_failure(p, memory)


def run_measured(image, command, mounts, memory, timeout, cpus):
	"""run_in_docker() with BenchExec: limits enforced and resources measured by BenchExec inside the container. BenchExec
	needs a privileged container; Docker's own limits (cores, memory with some room for BenchExec) are a second line."""
	limit = memory_bytes(memory)
	mounts = dict(mounts, **{os.path.join(QVBS_ROOT, "scripts"): "/opt/qvbs-scripts:ro"})
	cmd = ["docker", "run", "--rm", "--privileged", "--cap-drop=all", "--cpuset-cpus", ",".join(map(str, cpus)),
		"--memory", str(limit + 2 ** 30), "--memory-swap", str(limit + 2 ** 30)] + volume_args(mounts) + [image,
		"python3", "/opt/qvbs-scripts/measure.py", "--cores", ",".join(map(str, cpus)), "--memlimit", str(limit),
		"--timelimit", str(timeout), "--"] + command
	p = docker(cmd, timeout + 30 + 120)
	if p is None:
		return None, ("timeout", "timeout after %s s" % timeout)
	lines = p.stdout.rstrip("\n").split("\n")
	if not lines[-1].startswith("MEASURED "):
		return p, ("error", "BenchExec did not run: %s" % (p.stderr or p.stdout).strip()[-300:])
	p.measured = json.loads(lines[-1][9:])
	p.stdout = "\n".join(lines[:-1]).rstrip("\n") + "\n"
	if SWAP_WARNING in (p.stderr or ""):
		p.measured["swapped"] = True
	reason = p.measured.get("terminationreason")
	if reason in ("cputime", "cputime-soft", "walltime"):
		return p, ("timeout", "timeout after %s s %s time" % (timeout, "wall" if reason == "walltime" else "CPU"))
	if reason == "memory":
		return p, ("memory", "out of memory (limit %s)" % memory)
	if reason:
		return p, ("error", "BenchExec stopped the run: %s" % reason)
	return p, own_memory_failure(p, memory)


# What a tool prints when it stops itself for lack of memory before the memory limit is reached: Sylvan's BDD node
# table cannot grow any further (Storm's symbolic engine; the table's size is capped by --sylvan:maxmem), or an
# allocation failed.
OWN_MEMORY_FAILURES = {"BDD Unique table full": "BDD table full", "std::bad_alloc": "allocation failed"}
# BenchExec's warning (on standard error) when the machine swapped during a run: its measured times are then unreliable.
SWAP_WARNING = "System has swapped during benchmarking"


def own_memory_failure(p, memory):
	"""("memory", "out of memory (limit M): <what>") if the failed process's output shows that it ran out of memory
	itself (OWN_MEMORY_FAILURES), else None."""
	if p.returncode == 0:
		return None
	log = p.stdout + (p.stderr or "")
	for text, what in OWN_MEMORY_FAILURES.items():
		if text in log:
			return "memory", "out of memory (limit %s): %s" % (memory, what)
	return None


def error_line(log):
	"""The line of a tool's output that best explains why it failed: the last line with an error or exception, else
	the last line; BenchExec's own warnings left out."""
	lines = [line.strip() for line in log.splitlines() if line.strip() and not line.startswith("WARNING:root:")]
	errors = [line for line in lines if re.search(r"\bERROR\b|[Ee]rror:|[Ee]xception|terminate called", line)]
	return (errors or lines or [""])[-1][:200]


def docker(cmd, timeout):
	"""Run a docker command line; None if it did not end within the timeout. With QVBS_STORM_DIRECT=1 (set in the image
	of the submission helper, which contains Storm itself) a 'docker run' line runs its command directly instead."""
	if STORM_DIRECT and cmd[:2] == ["docker", "run"]:
		cmd = direct_command(cmd)
	try:
		# MSYS_NO_PATHCONV stops Git Bash on Windows from rewriting the container paths.
		return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
	except subprocess.TimeoutExpired:
		return None


STORM_DIRECT = os.environ.get("QVBS_STORM_DIRECT") == "1"
# Options of 'docker run' that take a value (the ones the scripts use).
DOCKER_VALUE_OPTIONS = {"-v", "--volume", "--memory", "--memory-swap", "--cpuset-cpus", "--cpus", "-w", "--workdir", "-e", "--env"}


def direct_command(cmd):
	"""The command a 'docker run' line runs in its container, for running it without Docker in an image that has the
	tools itself: the options and the image are dropped, and container paths of the volumes become the host paths.
	Limits: the wall-time limit stays (the 'timeout' command inside); a memory limit is the helper container's own."""
	mounts, i = [], 2
	while i < len(cmd) and cmd[i].startswith("-"):
		if cmd[i] in ("-v", "--volume"):
			spec = cmd[i + 1][:-3] if cmd[i + 1].endswith((":ro", ":rw")) else cmd[i + 1]
			host, inside = spec.rsplit(":", 1)
			mounts.append((inside.rstrip("/"), host.rstrip("/")))
		i += 2 if cmd[i] in DOCKER_VALUE_OPTIONS else 1
	command = cmd[i + 1:]  # cmd[i] is the image
	mounts.sort(key=lambda m: -len(m[0]))  # the longest container path first
	def translate(arg):
		for inside, host in mounts:
			arg = re.sub(r"(?<![\w./-])%s(?=/|$|[\s'\"])" % re.escape(inside), lambda _: host, arg)
		return arg
	return [translate(a) for a in command]


def volume_args(mounts):
	return [a for host, inside in mounts.items() for a in ("-v", "%s:%s" % (host.replace("\\", "/"), inside))]


def memory_bytes(text):
	"""'12g', '3500m' or a number of bytes, as bytes (Docker's units: powers of 1024)."""
	units = {"k": 2 ** 10, "m": 2 ** 20, "g": 2 ** 30}
	text = str(text).strip().lower().rstrip("b")
	return int(float(text[:-1]) * units[text[-1]]) if text[-1] in units else int(text)


class CorePool:
	"""Disjoint sets of CPU cores for runs in parallel. Each set has 'per_run' physical cores with all their hardware
	threads (hyperthreads), so that parallel runs never share a physical core. The topology is read in a container of
	'image', i.e. as Docker sees the machine."""

	def __init__(self, image, per_run):
		p = docker(["docker", "run", "--rm", image, "sh", "-c",
			"for c in /sys/devices/system/cpu/cpu[0-9]*; do cat $c/topology/thread_siblings_list; done"], 120)
		if p is None or p.returncode != 0:
			raise RuntimeError("cannot read the CPU topology in %s: %s" % (image, p and p.stderr.strip()))
		self.sets = core_sets(p.stdout.split(), per_run)
		if not self.sets:
			raise RuntimeError("the machine has fewer than %d physical cores" % per_run)
		self.free = queue.Queue()
		for s in self.sets:
			self.free.put(s)

	@contextlib.contextmanager
	def take(self):
		"""A free set of cores for the duration of one run (waits until one is free)."""
		cpus = self.free.get()
		try:
			yield cpus
		finally:
			self.free.put(cpus)


def core_sets(sibling_lists, per_run):
	"""Group CPUs into disjoint sets of 'per_run' physical cores. sibling_lists: per CPU, the CPU list of its physical
	core (thread_siblings_list), e.g. ["0,10", "1,11", ..., "0,10", ...]."""
	physical = sorted({tuple(parse_cpu_list(s)) for s in sibling_lists})
	return [sorted(c for core in physical[i:i + per_run] for c in core) for i in range(0, len(physical) - per_run + 1, per_run)]


def parse_cpu_list(text):
	"""Linux CPU list syntax: '0-3,8,10-11' -> [0, 1, 2, 3, 8, 10, 11]."""
	out = []
	for part in text.strip().split(","):
		a, _, b = part.partition("-")
		out += range(int(a), int(b or a) + 1)
	return out


def add_resource_options(ap, jobs, timeout, memory, image):
	"""The resource options of the scripts that run Storm in Docker. After parsing, call setup_resources(args)."""
	ap.add_argument("--jobs", type=int, default=jobs, help="runs at the same time")
	ap.add_argument("--timeout", type=int, default=timeout, help="seconds per run (CPU time with --benchexec, else wall time)")
	ap.add_argument("--memory", default=memory, help="memory limit per run, e.g. 12g")
	ap.add_argument("--benchexec", action="store_true", help="limit and measure each run with BenchExec on CPU cores of its "
		"own (needs a privileged container and the image %s)" % image)
	ap.add_argument("--cores", type=int, default=1, help="with --benchexec: physical cores per run (default 1)")


def setup_resources(args, image):
	"""Set args.pool (a CorePool with --benchexec, else None) and lower args.jobs to the number of core sets."""
	args.pool = CorePool(image, args.cores) if args.benchexec else None
	if args.pool:
		if args.jobs > len(args.pool.sets):
			print("--jobs %d lowered to %d: there are %d sets of %d physical core(s)" % (args.jobs, len(args.pool.sets),
				len(args.pool.sets), args.cores))
		args.jobs = min(args.jobs, len(args.pool.sets))
	ram = machine_memory(image)
	if ram and args.jobs * memory_bytes(args.memory) > ram:
		print("warning: --jobs %d x --memory %s is more than the machine's %d GB of memory: when the runs use it, the "
			"machine swaps, which makes the measured times unreliable (BenchExec: 'System has swapped'); use fewer --jobs "
			"or a smaller --memory" % (args.jobs, args.memory, round(ram / 2 ** 30)), flush=True)


def machine_memory(image):
	"""The memory of the machine in bytes, as Docker sees it (read in a container of 'image'), or None."""
	p = docker(["docker", "run", "--rm", image, "grep", "MemTotal", "/proc/meminfo"], 120)
	m = re.search(r"MemTotal:\s*(\d+)\s*kB", p.stdout) if p is not None and p.returncode == 0 else None
	return int(m.group(1)) * 2 ** 10 if m else None


def measured_text(p):
	"""'CPU 12.3 s, wall 12.5 s, 512 MB' for a run under BenchExec, else ''. Without BenchExec's peak memory, Storm's
	own ('512 MB (Storm)'), else 'memory not measured'; ', the system swapped' if BenchExec saw the machine swap (times unreliable)."""
	m = getattr(p, "measured", None)
	if not m:
		return ""
	text = "CPU %.1f s, wall %.1f s" % (m["cputime"], m["walltime"])
	if m.get("memory"):
		text += ", %d MB" % (m["memory"] // 2 ** 20)
	else:  # BenchExec measures no peak memory on some systems: Storm's own measure (--timemem), marked as such
		storm = re.search(r"peak memory usage: (\d+)MB", (getattr(p, "stdout", "") or "") + (getattr(p, "stderr", "") or ""))
		text += ", %s MB (Storm)" % storm.group(1) if storm else ", memory not measured"
	return text + (", the system swapped" if m.get("swapped") else "")
