"""Compute reference results of QVBS instances by model checking with a pinned Storm version (in Docker).

Usage: python qvbs/scripts/compute_references.py [--models a,b] [--instances x,y] [--properties p,q] [--multi-objective]
                                                [--sound | --symbolic]
                                                [--jobs 4] [--timeout 3600] [--memory 16g] [--benchexec [--cores 1]]
                                                [--max-states 1e8] [--older-than YYYY-MM-DD] [--retry-failed]
                                                [--submitter "Name <email>"] [--dry-run]

Selects, per instance, the properties of its local JANI files that have no reference result yet that is at least as
good as the one this run gives:
- by default exact values, with 'storm --exact' (method exact: Gold);
- with --sound, sound values in floating point, with 'storm --sound --precision 1e-6 --absolute' (method
  interval-float: Silver, a number stored as the interval value -/+ 1e-6), e.g. for properties that Storm cannot check
  exactly, such as time bounds in CTMCs;
- with --symbolic, exact values with Storm's symbolic engine, 'storm --engine dd --ddlib sylvan --exact' (method exact:
  Gold; tool variant ["exact", "dd"]), for state spaces too large to build explicitly but small as BDDs (e.g. egl with
  10^14 states). Only DTMCs and MDPs and no multi-objective or reward-bounded queries (Storm 2.0.0's dd engine checks
  neither CTMCs, MAs nor those), and no state limit unless --max-states is given. Sylvan gets 3/4 of --memory and one thread per core.
  Not offered with --sound: on MDPs the dd engine replaces sound methods by plain value iteration.
Models Storm cannot check (PTAs, STAs, hybrid models, POMDPs, parametric models) are skipped, and so are properties the
variant cannot check (UNSUPPORTED: e.g. time bounds of CTMCs and MAs with --exact) and files with a JANI extension Storm
cannot read (nondet-selection): Storm would only say so after building the model.
Multi-objective properties (type multi-objective or pareto) are checked with '--multiobjective:precision 1e-6 abs', in
both variants; --multi-objective selects only them, e.g. for a run that tries to make their Silver results (the FM
2026 runs) Gold with --exact. Their values are true/false for achievability queries, a number for numerical queries and a Pareto front
{"points": [...]} for trade-off queries, read from Storm's "N Pareto optimal points found:" list (one coordinate per
objective). Numbers and Pareto fronts are approximations up to that precision, also with --exact: there they are computed
in exact arithmetic (method exact, Gold) and get the precision, so a result that is only approximate says so; Storm does
not finish with precision 0. With --exact, Storm cannot check long-run averages or time bounds in Markov automata in
multi-objective queries; those fail and are left to --sound. Each property gets a Storm run of its own, so --timeout and --memory are limits per property
(building the state space included). With --benchexec (the intended use, on the server) BenchExec runs it on CPU
cores of its own, limits it (--timeout CPU seconds, --memory without swap) and measures time and memory.

Each run that computed a value is stored as a reference run in the model's results/ folder, in the QVBS 1.0 format
(schema/run.schema.json): <Tool>.<variant>.<parameter values>.<property>.<date>.json with Storm's log beside it (.txt), listed in
model.json 'runs'. Its values go into the instance's reference-results with note "compute_references.py". Each
property of an instance keeps one reference result: a new value replaces the earlier one unless that one is better
(qvbs_common.best_result: a higher medal, else a tighter value), and a run that no result names any more is removed.
A value that disagrees with the one it replaces is listed in the report.

Properties that failed (unsupported, error, timeout, out of memory, also when Storm stops itself for lack of it, e.g. a
full BDD table) are recorded in reports/references-failures.json,
per variant (exact, sound, exact-dd), and skipped next time unless --retry-failed or named with --instances; timeouts and out-of-memory failures are
retried by a run with a larger --timeout or --memory than they had. Every result is saved when its run ends, so
an interrupted run can simply be started again. --older-than D redoes the properties whose result of this script or
failure is dated before D, also those with a reference result from elsewhere: started with the day a run begins, the
same command resumes it. At the end update_derived.py brings model.json's derived fields up to date and reports/references-report.md is written.
Requires Docker and the image qvbs-characteristics:2 (see compute_characteristics.py).
"""

import argparse
import concurrent.futures
import datetime
import math
import os
import re
import shlex
import subprocess
import sys
import threading
from fractions import Fraction

from qvbs_common import (QVBS_ROOT, REPORTS_DIR, MEDALS, model_dir, report_path, add_collection_option, use_collection, load_json, write_json, write_report, model_ids, constant_string,
	known_states, local_files, medal_of, values_agree, best_result, run_in_docker, docker, add_resource_options, setup_resources,
	measured_text, memory_bytes, error_line, sound_interval, is_probability, STORM_WRONG)
import update_derived

# movesrwth/stormpy:2.0.0 (with the Storm command line) + BenchExec; QVBS_IMAGE names the submission helper's image
IMAGE = os.environ.get("QVBS_IMAGE", "qvbs-characteristics:2")
MARKER = "compute_references.py"
SUPPORTED = {"dtmc", "ctmc", "mdp", "ma", "tsg"}
MULTI_TYPES = {"multi-objective", "pareto"}
MULTI_OPTIONS = ["--multiobjective:precision", "1e-6", "abs"]
MULTI_PRECISION = {"absolute": 1e-6}
VARIANTS = {  # variant: (Storm options, method, the run's tool variant)
	"exact": (["--exact"], "exact", ["exact"]),
	"sound": (["--sound", "--precision", "1e-6", "--absolute"], "interval-float", ["sound"]),
	# Storm's symbolic engine with Sylvan's BDDs, in exact arithmetic; work_options() adds Sylvan's memory and threads
	"exact-dd": (["--engine", "dd", "--ddlib", "sylvan", "--exact"], "exact", ["exact", "dd"]),
}
SYMBOLIC_SUPPORTED = {"dtmc", "mdp"}  # Storm 2.0.0's dd engine checks no CTMCs or MAs, and no multi-objective queries
# Property types a variant cannot check, per model type: they are not run, since Storm only says so after building the
# model, which can take minutes or reach the limits. Storm's exact mode has no transient analysis of CTMCs and MAs
# (174 runs of 2026-12 said "unsupported", none computed a value); its dd engine checks no multi-objective or
# reward-bounded queries, and no long-run averages of MDPs (the symbolic run of 2026-12: 8 reward-bounded and 2
# long-run reward properties "unsupported").
TRANSIENT_TYPES = {"prob-reach-time-bounded", "exp-reward-time-bounded", "exp-reward-time-instant"}
SYMBOLIC_UNSUPPORTED = MULTI_TYPES | {"prob-reach-reward-bounded"}
UNSUPPORTED = {
	"exact": {"ctmc": TRANSIENT_TYPES, "ma": TRANSIENT_TYPES},
	"exact-dd": {"dtmc": SYMBOLIC_UNSUPPORTED, "mdp": SYMBOLIC_UNSUPPORTED | {"steady-state-reward", "steady-state-prob"}},
}
UNSUPPORTED_REQUIRES = {"jani:nondet-selection"}  # JANI extensions Storm cannot read: files that need them are not used
SYLVAN_SHARE = 0.75  # of --memory for Sylvan's tables; the rest is for Storm itself
SOUND_PRECISION = {"absolute": 1e-6}
def failures_path():
	"""reports/references-failures.json (regression-references-failures.json for the regression tests)."""
	return report_path("references-failures.json")


# ---------------------------------------------------------------- Storm's output

def storm_value(text, exact):
	"""The value in Storm's 'Result (for initial states): ...' line, in model.json form. Raises ValueError if there is
	none (e.g. a range for several initial states) or, for an exact run, if it is not exact."""
	token = text.strip().split(" (approx.")[0].split()[0].rstrip(".") if text.strip() else ""
	if token in ("true", "false"):
		return token == "true"
	if token in ("inf", "-inf"):
		return token.replace("inf", "∞")
	if re.fullmatch(r"-?\d+(/\d+)?", token):
		f = Fraction(token)
		return f.numerator if f.denominator == 1 else {"num": str(f.numerator), "den": str(f.denominator), "approx": float(f)}
	try:
		value = float(token)
	except ValueError:
		raise ValueError("cannot read the result '%s'" % text.strip()[:100])
	if exact:
		raise ValueError("not an exact result: %s" % token)
	return value


def storm_number(text, exact):
	"""One coordinate of a Pareto point as a float; with 'exact', Storm prints it as a rational."""
	token = text.strip()
	if re.fullmatch(r"-?\d+(/\d+)?", token):
		return float(Fraction(token))
	if exact:
		raise ValueError("not an exact coordinate: %s" % token)
	value = float(token)
	if math.isinf(value) or math.isnan(value):
		raise ValueError("cannot store the coordinate %s" % token)
	return value


def pareto_points(body, exact):
	"""The points of Storm's "N Pareto optimal points found:" list, as {"points": [[...], ...]}, or None if there is
	none. Each line is "( x, y )", with exact runs followed by "approx. ( ... )"."""
	match = re.search(r"^(\d+) Pareto optimal points found:[ \t]*\n((?:[ \t]*\(.*\n?)*)", body, re.M)
	if not match:
		return None
	points = [[storm_number(x, exact) for x in re.match(r"\s*\(([^)]*)\)", line).group(1).split(",")]
		for line in match.group(2).splitlines() if line.strip()]
	if len(points) != int(match.group(1)):
		raise ValueError("expected %s Pareto points, read %d" % (match.group(1), len(points)))
	return {"points": points}


def parse_storm(text, exact):
	"""Storm's output (with --timemem) as a dict: version, states, transitions, choices, build-time, walltime, memory
	(bytes) and results: {property: {"value": v, "time": s} or {"error": message}} for every property it started."""
	def number(pattern, cast=float):
		m = re.search(pattern, text, re.M)
		return cast(m.group(1)) if m else None
	out = {"version": number(r"^Storm (\S+)", str), "states": number(r"^States:\s*(\d+)", int),
		"transitions": number(r"^Transitions:\s*(\d+)", int), "choices": number(r"^Choices:\s*(\d+)", int),
		"build-time": number(r"^Time for model construction: ([\d.]+)s"),
		"walltime": number(r"wallclock time: ([\d.]+)s"), "memory": number(r"peak memory usage: (\d+)MB", int), "results": {}}
	if out["memory"] is not None:
		out["memory"] *= 2 ** 20
	parts = re.split(r'^Model checking property "([^"]+)": .*$', text, flags=re.M)
	for name, body in zip(parts[1::2], parts[2::2]):
		result = re.search(r"^Result \(for initial states\): (.*)$", body, re.M)
		error = re.search(r"^ERROR \([^)]*\): (.*)$", body, re.M)
		if result:
			try:
				points = pareto_points(body, exact)
				out["results"][name] = {"value": points if points else storm_value(result.group(1), exact),
					"time": float(re.search(r"^Time for model checking: ([\d.]+)s", body, re.M).group(1))}
			except (ValueError, AttributeError) as e:
				out["results"][name] = {"error": str(e)}
		else:
			out["results"][name] = {"error": error.group(1).strip() if error else "no result"}
	return out


# ---------------------------------------------------------------- selection

def date_arg(text):
	datetime.date.fromisoformat(text)
	return text


def limits_raised(failed, args):
	"""Whether a failure was a timeout or out-of-memory kill under a smaller limit than this run's."""
	if failed["error"].startswith("timeout"):
		return failed["timeout"] < args.timeout
	if failed["error"].startswith("out of memory"):
		return memory_bytes(failed["memory"]) < memory_bytes(args.memory)
	return False


def wanted(model, inst, prop, args, failures):
	"""Whether to compute the property of the instance in this run (see the module documentation)."""
	results = [r for r in inst.get("reference-results", []) if r["property"] == prop]
	failed = failures.get(args.variant, {}).get("%s:%s" % (inst["id"], prop))
	target = MEDALS.index(medal_of({"method": VARIANTS[args.variant][1]}))
	if args.older_than:
		if any(r.get("note") == MARKER and r.get("date", "") >= args.older_than for r in results):
			return False
		if any(MEDALS.index(medal_of(r)) < target for r in results):
			return False  # a better result would be kept anyway
		return (not failed or failed["date"] < args.older_than or args.retry_failed or inst["id"] in args.instance_set
			or limits_raised(failed, args))
	if any(MEDALS.index(medal_of(r)) <= target for r in results):
		return False
	return not failed or args.retry_failed or inst["id"] in args.instance_set or limits_raised(failed, args)


def jobs_of(model, args, failures):
	"""[(instance, JANI file, [property])]: one Storm run each, so that the limits hold per property. The property is
	checked from the first local JANI file that has it and needs no extension Storm cannot read. Properties of a type
	the variant cannot check (UNSUPPORTED) are left out."""
	symbolic = args.variant == "exact-dd"
	if model["formalism"] not in (SYMBOLIC_SUPPORTED if symbolic else SUPPORTED):
		return []
	types = {p["name"]: p["type"] for p in model["properties"]}
	unsupported = UNSUPPORTED.get(args.variant, {}).get(model["formalism"], set())
	jobs = []
	for inst in model["instances"]:
		if args.instance_set and inst["id"] not in args.instance_set:
			continue
		states = known_states(inst)
		if states is not None and args.max_states is not None and states > args.max_states:
			continue
		for prop in types:
			if args.property_set and prop not in args.property_set:
				continue
			if types[prop] in unsupported or (getattr(args, "multi_objective", False) and types[prop] not in MULTI_TYPES):
				continue
			files = [f for f in local_files(model, inst, ("jani",), prop)
				if not UNSUPPORTED_REQUIRES & set(f["requires"]) and f["file"] not in STORM_WRONG]
			if files and wanted(model, inst, prop, args, failures):
				jobs.append((inst, files[0]["file"], [prop]))
	return jobs


# ---------------------------------------------------------------- reference runs

def run_name(model, inst, jani, variant, props, date):
	"""<Tool>.<variant>[.<sibling tag>].<parameter values>.<properties>.<date> for a new run file (without .json), not
	yet taken in results/. The tag names an extension sibling: 'multi' for brp.multi.jani derived from brp.jani."""
	values = inst["id"][len(model["id"]) + 1:] if inst["id"].startswith(model["id"] + ".") else inst["id"]
	entry = next(f for f in model["files"] if f.get("file") == jani)
	parts = ["Storm", variant]
	if "derived-from" in entry:
		stem, base = jani[:-len(".jani")], entry["derived-from"][:-len(".jani")]
		parts.append(stem[len(base) + 1:] if stem.startswith(base + ".") else stem)
	base = ".".join(parts + [values, "-".join(re.sub(r"[^A-Za-z0-9_-]", "_", p) for p in props), date])
	results = os.path.join(model_dir(model["id"]), "results")
	name, i = base, 1
	while os.path.exists(os.path.join(results, name + ".json")):
		i += 1
		name = "%s.%d" % (base, i)
	return name


def run_record(model, inst, jani, variant, date, command, parsed, measured, system, submitter, log):
	"""The reference run in the QVBS 1.0 format (schema/run.schema.json)."""
	time = measured["walltime"] if measured else parsed["walltime"]
	memory = (measured or {}).get("memory") or parsed["memory"]
	done = [(p, r) for p, r in parsed["results"].items() if "value" in r]
	run = {"file": "../" + jani, "version": model["version"], "date": date, "submitter": submitter, "log": log,
		"open-parameter-values": [{"name": p["name"], "value": inst["parameters"][p["name"]]} for p in model["parameters"]
			if p["kind"] == "open" and p["name"] in inst["parameters"]],
		"tool": {"name": "Storm", "version": parsed["version"] or "?", "url": "https://www.stormchecker.org",
			"variant": list(VARIANTS[variant][2])},
		"system": system, "command": command, "time": round(time or 0.0, 3)}
	if memory:
		run["memory"] = memory
	run["property-times"] = [{"name": p, "time": r["time"]} for p, r in done]
	exploration = [{"name": "time", "value": parsed["build-time"], "unit": "s"}] if parsed["build-time"] is not None else []
	exploration += [{"name": k, "value": parsed[k]} for k in ("states", "transitions", "choices") if parsed[k] is not None]
	run["data"] = [{"group": "State space exploration", "values": exploration}] + [
		{"property": p, "value": r["value"], "values": [{"name": "time", "value": r["time"], "unit": "s"}]} for p, r in done]
	return run


def is_multi(model, prop):
	return any(p["name"] == prop and p["type"] in MULTI_TYPES for p in model.get("properties", []))


def directions(model, prop):
	"""The optimisation direction of each objective of a multi-objective property, in the order of its points."""
	q = next((p for p in model.get("properties", []) if p["name"] == prop), {})
	return [o.get("direction") for o in q.get("objectives", [])]


def result_precision(variant, multi, value):
	"""The precision of a computed value: that of multi-objective numbers and Pareto fronts (also in exact arithmetic),
	else that of the sound variant; None for exact values."""
	if multi and not isinstance(value, bool):
		return dict(MULTI_PRECISION)
	return dict(SOUND_PRECISION) if variant == "sound" else None


def add_results(model, inst, run_file, variant, date, command, version, values):
	"""Add the computed values ({property: value}) to the instance. Each property keeps one reference result,
	best_result() of the new and the earlier one: normally the new one, which wanted() only computes when nothing at
	least as good exists. Returns (disagreements, run files no reference result names any more, possibly this run's)."""
	method = VARIANTS[variant][1]
	run = "results/" + run_file
	results = inst.setdefault("reference-results", [])
	disagreements, dropped = [], set()
	types = {p["name"]: p["type"] for p in model.get("properties", [])}
	for prop, value in values.items():
		earlier = [r for r in results if r["property"] == prop]
		entry = {"property": prop, "value": value, "method": method}
		precision = result_precision(variant, is_multi(model, prop), value)
		# A sound number is stored as the interval its precision guarantees; other values keep the precision.
		interval = sound_interval(value, precision, is_probability(types.get(prop, ""))) if variant == "sound" else None
		if interval:
			entry["value"] = interval
		elif precision:
			entry["precision"] = precision
		for r in earlier:
			if not agree(entry, r, directions(model, prop)):
				disagreements.append("`%s` %s: %s gives %s, %s (%s, %s) gives %s" % (inst["id"], prop, variant, short(value),
					r.get("tool", {}).get("name", "?"), r["method"], r.get("date", "?"), short(r["value"])))
		entry.update({"tool": {"name": "Storm", "version": version, "variant": list(VARIANTS[variant][2]), "command": command},
			"date": date, "run": run, "note": MARKER})
		keep = best_result([entry] + earlier)
		dropped.update(r.get("run") for r in [entry] + earlier if r is not keep)
		at = next((k for k, r in enumerate(results) if r["property"] == prop), len(results))
		results[:] = [r for r in results if r["property"] != prop]
		results.insert(at, keep)
	named = {r.get("run") for i in model["instances"] for r in i.get("reference-results", [])}
	runs = model.setdefault("runs", [])
	if run in named:
		runs.append({"file": run, "instance": inst["id"]})
	unused = sorted(f for f in dropped if f and f not in named)
	model["runs"] = [r for r in runs if r["file"] not in unused]
	return disagreements, unused


def agree(entry, other, objective_directions=None):
	"""Whether a new result agrees with another reference result: within the sum of their precisions, since each may
	be that far from the true value."""
	slack = [r["precision"] for r in (entry, other) if r.get("precision")]
	return values_agree(entry["value"], other["value"], rel_tol=max([1e-6] + [p.get("relative", 0) for p in slack]),
		abs_tol=max(1e-12, sum(p.get("absolute", 0) for p in slack)), approximate=bool(slack),
		directions=objective_directions)


def short(value):
	"""A value for the log and the report. An exact rational is shown as a decimal only if that is exact and short,
	else as the fraction (if short) and an approximation: 43039994950/3486784401 is not '12.34375 (exact)'."""
	if isinstance(value, dict) and "points" in value:
		return "a front of %d points" % len(value["points"])
	if isinstance(value, dict) and "num" in value:
		f = Fraction(int(value["num"]), int(value["den"]))
		decimal = exact_decimal(f)
		if decimal is not None:
			return "%s (exact)" % decimal
		approx = "≈%.10g" % float(f)
		return "%s/%s %s" % (f.numerator, f.denominator, approx) if len(value["num"]) + len(value["den"]) <= 30 else "%s (exact rational)" % approx
	return str(value)


def exact_decimal(f, digits=12):
	"""The fraction as a decimal with at most 'digits' significant digits if that is exact, else None."""
	d, twos, fives = f.denominator, 0, 0
	while d % 2 == 0:
		d, twos = d // 2, twos + 1
	while d % 5 == 0:
		d, fives = d // 5, fives + 1
	if d != 1:
		return None
	places = max(twos, fives)
	text = str(abs(f.numerator) * 10 ** places // f.denominator).rjust(places + 1, "0")
	if len(text.lstrip("0")) > digits:
		return None
	text = (text[:-places] + "." + text[-places:]).rstrip("0").rstrip(".") if places else text
	return ("-" if f < 0 else "") + text


def storm_options(args, multi):
	"""Storm's options for the variant of this run (after the model, properties and constants)."""
	options = list(VARIANTS[args.variant][0])
	if args.variant == "exact-dd":  # Sylvan: most of the memory limit (its default is 4 GB), one thread per core
		options += ["--sylvan:maxmem", str(int(memory_bytes(args.memory) * SYLVAN_SHARE) // 2 ** 20),
			"--sylvan:threads", str(args.cores if args.benchexec else 1)]
	return options + (MULTI_OPTIONS if multi else []) + ["--timemem"]


def system_info():
	"""The machine as the reference runs record it, read in a container: CPU (as in cpu-data.json: 2x for two
	sockets, without frequency and trademark signs), RAM in GB, and the OS."""
	p = docker(["docker", "run", "--rm", IMAGE, "sh", "-c", "grep -m1 'model name' /proc/cpuinfo; "
		"grep 'physical id' /proc/cpuinfo | sort -u | wc -l; grep MemTotal /proc/meminfo; . /etc/os-release; "
		"echo \"$PRETTY_NAME\"; uname -r"], 120)
	if p is None or p.returncode != 0:
		raise RuntimeError("cannot read the system in %s: %s" % (IMAGE, p and p.stderr.strip()))
	cpu, sockets, mem, os_name, kernel = p.stdout.strip().split("\n")[:5]
	cpu = cpu_name(cpu.split(":", 1)[1])
	if int(sockets or 0) > 1:
		cpu = "%sx %s" % (sockets, cpu)
	return {"cpu": cpu, "ram": round(int(mem.split()[1]) / 2 ** 20), "os": "%s (Docker image %s) on Linux %s" % (
		os_name, IMAGE, kernel)}


def cpu_name(raw):
	"""A CPU's name in /proc/cpuinfo as cpu-data.json names it: without trademark signs, frequency, "CPU", "Processor",
	the number of cores and Intel's generation ("13th Gen Intel(R) Core(TM) i7-13700H" is "Intel Core i7-13700H")."""
	cpu = re.sub(r"\((R|TM)\)|\bCPU\b|@.*|\d+-Core Processor|\bProcessor\b|\b\d+(st|nd|rd|th) Gen\b", "", raw)
	return " ".join(cpu.split())


def default_submitter():
	"""'Name <email>' from the Git configuration."""
	def git(key):
		p = subprocess.run(["git", "config", key], capture_output=True, text=True)
		return p.stdout.strip()
	name, email = git("user.name"), git("user.email")
	return "%s <%s>" % (name, email) if email else name


# ---------------------------------------------------------------- main

def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--models", default="", help="comma-separated model ids (default: all)")
	ap.add_argument("--instances", default="", help="comma-separated instance ids")
	ap.add_argument("--properties", default="", help="comma-separated property names")
	ap.add_argument("--multi-objective", action="store_true", help="only multi-objective properties (types "
		"multi-objective and pareto), e.g. to try to make them Gold with the default --exact")
	variant = ap.add_mutually_exclusive_group()
	variant.add_argument("--sound", action="store_true", help="sound floating-point values (Silver) instead of exact ones (Gold)")
	variant.add_argument("--symbolic", action="store_true", help="exact values (Gold) with Storm's symbolic engine (BDDs, "
		"Sylvan) instead of explicit state spaces: DTMCs and MDPs, no multi-objective queries, no state limit unless "
		"--max-states is given")
	add_resource_options(ap, jobs=4, timeout=3600, memory="16g", image=IMAGE)
	add_collection_option(ap)
	ap.add_argument("--max-states", type=float, help="skip instances known to be larger (default 1e8; none with --symbolic)")
	ap.add_argument("--older-than", metavar="YYYY-MM-DD", type=date_arg, help="redo properties whose result of this "
		"script or failure is dated before this day; rerun the same command to resume an interrupted run")
	ap.add_argument("--retry-failed", action="store_true", help="also retry properties in references-failures.json")
	ap.add_argument("--submitter", help='for the run files, e.g. "Name <email>" (default: user.name <user.email> from Git)')
	ap.add_argument("--dry-run", action="store_true")
	args = ap.parse_args(argv)
	use_collection(args.collection)
	args.variant = "sound" if args.sound else "exact-dd" if args.symbolic else "exact"
	if args.max_states is None and not args.symbolic:
		args.max_states = 1e8
	args.instance_set = set(filter(None, args.instances.split(",")))
	args.property_set = set(filter(None, args.properties.split(",")))
	want_models = set(filter(None, args.models.split(",")))
	failures = load_json(failures_path()) if os.path.exists(failures_path()) else {}
	today = datetime.date.today().isoformat()

	models, jobs = {}, []
	for mid in model_ids(QVBS_ROOT):
		if not want_models or mid in want_models:
			models[mid] = load_json(os.path.join(model_dir(mid), "model.json"))
			jobs += [(mid,) + job for job in jobs_of(models[mid], args, failures)]
	jobs.sort(key=lambda j: known_states(j[1]) or float("inf"))  # small instances first
	print("%d Storm runs (%d properties, %s) with %s, %d at a time, %d s each" % (len(jobs), sum(len(j[3]) for j in jobs),
		args.variant, IMAGE, args.jobs, args.timeout))
	if args.dry_run:
		for mid, inst, jani, props in jobs:
			print("  %s: %s %s" % (inst["id"], jani, ",".join(props)))
		return 0

	submitter = args.submitter or default_submitter()
	if not submitter:
		ap.error('no submitter for the run files: give --submitter "Name <email>" or set user.name and user.email in Git')
	setup_resources(args, IMAGE)
	system = system_info()
	print("system: %s, %s GB, %s; submitter: %s" % (system["cpu"], system["ram"], system["os"], submitter))
	lock = threading.Lock()
	done, disagreements, computed = [0], [], [0]

	def work(job):
		mid, inst, jani, props = job
		mdir = model_dir(mid)
		consts = constant_string(models[mid], inst)
		unpack, storm_file = "", jani
		if jani.endswith(".gz"):  # Storm reads no compressed JANI: unpack it in the container first
			storm_file = "/tmp/" + os.path.basename(jani)[:-len(".gz")]
			unpack = "gunzip -c %s > %s && " % (shlex.quote(jani), shlex.quote(storm_file))
		storm = ["storm", "--jani", storm_file, "--janiproperty", ",".join(props)] + (["--constants", consts] if consts else [])
		storm += storm_options(args, any(is_multi(models[mid], q) for q in props))
		command = unpack + shlex.join(storm)
		p, failure = run_in_docker(IMAGE, ["sh", "-c", "cd /model && " + command], {mdir: "/model:ro"}, args.memory,
			args.timeout, args.pool)
		log = (p.stdout + (p.stderr or "")) if p is not None else ""
		parsed = parse_storm(log, VARIANTS[args.variant][1] == "exact")
		values = {q: r["value"] for q, r in parsed["results"].items() if "value" in r and q in props}
		errors = {q: parsed["results"].get(q, {}).get("error") for q in props if q not in values}
		for q in errors:
			if failure:
				errors[q] = failure[1]
			elif not errors[q]:
				errors[q] = "no result (exit code %s): %s" % (p.returncode, error_line(log))
		with lock:
			done[0] += 1
			model = models[mid]
			if values:
				name = run_name(model, inst, jani, args.variant, sorted(values), today)
				os.makedirs(os.path.join(mdir, "results"), exist_ok=True)
				with open(os.path.join(mdir, "results", name + ".txt"), "w", encoding="utf-8", newline="\n") as f:
					f.write(log)
				write_json(os.path.join(mdir, "results", name + ".json"), run_record(model, inst, jani, args.variant, today,
					command, parsed, getattr(p, "measured", None), system, submitter, name + ".txt"))
				found, unused = add_results(model, inst, name + ".json", args.variant, today, command,
					parsed["version"] or "?", values)
				disagreements.extend(found)
				for run in unused:
					remove_run(mdir, run)
				write_json(os.path.join(mdir, "model.json"), model)
				computed[0] += len(values)
			bucket = failures.setdefault(args.variant, {})
			for q in values:
				bucket.pop("%s:%s" % (inst["id"], q), None)
			for q, error in errors.items():
				bucket["%s:%s" % (inst["id"], q)] = {"error": error[:300], "file": jani, "timeout": args.timeout,
					"memory": args.memory, "date": today}
			write_json(failures_path(), {v: dict(sorted(b.items())) for v, b in sorted(failures.items())})
			outcome = "; ".join(["computed %s" % short(values[q]) if q in values else errors[q][:140] for q in props])
			print("[%d/%d] %s %s (%s): %s%s" % (done[0], len(jobs), inst["id"], ", ".join(props), jani, outcome,
				"; " + measured_text(p) if p is not None and measured_text(p) else ""), flush=True)

	with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
		list(ex.map(work, jobs))

	report(args, failures, disagreements, computed[0], len(jobs))
	update_derived.update_models()  # file sizes of new files (e.g. UMB exports) and property shapes
	print("done; see %s" % os.path.relpath(report_path("references-report.md"), QVBS_ROOT))
	return 0


def remove_run(mdir, run):
	"""Delete a reference run (results/<name>.json) and its log."""
	path = os.path.join(mdir, run)
	if os.path.exists(path):
		log = load_json(path).get("log")
		os.remove(path)
		if log and os.path.exists(os.path.join(os.path.dirname(path), log)):
			os.remove(os.path.join(os.path.dirname(path), log))


def report(args, failures, disagreements, computed, runs):
	"""reports/references-report.md: this run's disagreements, and the recorded failures."""
	lines = ["# Reference results report", "",
		"Generated by `scripts/compute_references.py` (image `%s`). The last run (%s) computed %d values in %d Storm runs." % (
			IMAGE, args.variant, computed, runs)]
	if disagreements:
		lines += ["", "## Disagreements with other reference results (%d)" % len(disagreements), ""]
		lines += ["- " + d for d in disagreements]
	for variant, bucket in sorted(failures.items()):
		if bucket:
			lines += ["", "## Failed %s (%d; retried with a larger --timeout or --memory, or with --retry-failed; or try --sound)" % (variant, len(bucket)), ""]
			lines += ["- `%s`: %s (timeout %s s, memory %s, %s)" % (k, f["error"], f["timeout"], f["memory"], f["date"])
				for k, f in sorted(bucket.items())]
	write_report("references-report.md", lines)


if __name__ == "__main__":
	sys.exit(main())
