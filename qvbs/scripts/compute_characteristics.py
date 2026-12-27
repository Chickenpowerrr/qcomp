"""Compute characteristics (structural statistics) of QVBS instances with a pinned Storm version (stormpy in Docker).

Usage: python qvbs/scripts/compute_characteristics.py [--models a,b] [--instances x,y] [--jobs 4]
                                                 [--timeout 600] [--memory 12g] [--benchexec [--cores 1]]
                                                 [--max-states 50000000] [--recompute | --older-than YYYY-MM-DD]
                                                 [--only groups] [--missing fields] [--umb] [--dry-run]

For each selected instance with a local JANI or UMB file and a formalism Storm can build (dtmc, ctmc, mdp, ma,
pdtmc, pmdp, pomdp, tsg) or translate (pta, see below), runs scripts/characteristics_worker.py inside the Docker image and adds one entry to the instance's
'characteristics' in model.json, marked with note "compute_characteristics.py". Existing entries from other
sources (e.g. the QVBS 1.0 state counts) are kept. Each result is saved as soon as it is computed, so
the script can be interrupted and simply run again: instances that already have statistics are
skipped (unless --recompute), and so are earlier failures recorded in reports/characteristics-failures.json
(unless --retry-failed). To redo everything in a way that can be resumed, use --older-than with the day the run
starts instead of --recompute --retry-failed: it redoes the instances whose statistics or failure are older, and the
same command, run again after an interruption, skips what is already done. At the end update_derived.py brings file sizes and property shapes in model.json up to date, and reports/characteristics-report.md summarises
failures, skipped instances and state counts that differ from earlier entries.
The characteristics come in groups (CHARACTERISTIC_GROUPS in qvbs_common.py: size, branches, graph, end-components,
rewards, convergence, symbolic). On instances that already have computed statistics,
  --only convergence,graph          recomputes only these groups (where they apply) and keeps the other fields;
  --missing mixing-time,mtbdd-nodes  selects only the instances that lack one of these fields where its group
                                    applies, and recomputes those groups (or the --only groups).
Instances without computed statistics are left to a plain run, which computes them in full. --missing also selects
instances where the field is left out on purpose (e.g. reward fields of a model without rewards), so it is meant for a new characteristic, not
for every run. The size group is always recomputed; if the state count changed, rerun the instance with --recompute.
With --umb, each analysed instance built from a plain JANI file (not parametric, not a Markov automaton) that has no
UMB file yet is also
exported with exact values as an xz-compressed UMB file, <instance id>.umb in the model folder: only the model, since
Storm cannot check JANI properties on it. It is read back, and kept and added to model.json (derived from the JANI
file) only if it has the same numbers of states and branches and is smaller than --umb-max-size (default 100m).
With --umb-properties as well, the PRISM property file among the JANI file's originals (e.g. model.props) is checked on
the UMB file, which keeps the labels and reward structures: the properties whose exact values equal the instance's
reference results are listed for the UMB file, with the PRISM file as its property file (used for the regression tests).
An instance that already has computed statistics but no UMB file is selected too, and only its size group is
recomputed. If Storm cannot read the property file on the UMB file (e.g. a property names a model variable), the UMB file is kept
with only the model, as without --umb-properties.
PTAs have no finite state space of their own: each PTA instance is translated into its digital-clocks MDP with moconv
of the Modest Toolset, which Storm exports as an exact, xz-compressed UMB file <instance id>.dc.umb (read back like
the --umb exports). The characteristics are computed from that file and marked with "translation": "digital-clocks",
plus the PTA's clocks and the largest clock constant (from its JANI file, for every PTA instance); the file is kept in the model folder
and listed in model.json, marked as a translation, if it is smaller than --umb-max-size. The translation is made anew
on every run and replaces the stored one.
With --umb, the labels and rewards that the properties need are added to the UMB files (label_umb.py): to those made in
this run, and to those already there that lack some, also when nothing else is computed for their instance.
With --benchexec, BenchExec runs each instance on physical cores of its own (--cores per run), with --timeout as a
CPU-time limit and --memory as a limit without swap, and measures the CPU time, wall time and peak memory.
Requires Docker and the image qvbs-characteristics:2: the pinned stormpy image plus numpy, scipy, BenchExec and the
Modest Toolset (downloaded while the image is built, as it may not be redistributed). Build it
once with
  docker build -t qvbs-characteristics:2 -f qvbs/scripts/Dockerfile.characteristics qvbs/scripts
"""

import argparse
import collections
import concurrent.futures
import datetime
import fractions
import json
import math
import os
import re
import shlex
import shutil
import sys
import tarfile
import tempfile
import threading

from qvbs_common import (QVBS_ROOT, REPORTS_DIR, model_dir, collection_path, report_path, add_collection_option, use_collection, load_json, write_json, write_report, model_ids, constant_string, known_states,
	local_files, run_in_docker, add_resource_options, setup_resources, measured_text, memory_bytes, error_line, CHARACTERISTIC_GROUPS,
	CHARACTERISTIC_FORMALISMS, characteristic_group, values_agree, STORM_WRONG)
import update_derived
import compute_references
import label_umb

# movesrwth/stormpy:2.0.0 + numpy/scipy/BenchExec, see Dockerfile.characteristics; QVBS_IMAGE: see compute_references.py
IMAGE = os.environ.get("QVBS_IMAGE", "qvbs-characteristics:2")
MARKER = "compute_characteristics.py"
SUPPORTED = {"dtmc", "ctmc", "mdp", "ma", "pdtmc", "pmdp", "pomdp", "tsg", "pta"}
# Formalisms whose instances are analysed through a translation: (method, formalism of the translation, file suffix).
TRANSLATED = {"pta": ("digital-clocks", "mdp", ".dc.umb")}
TIMED = {"pta"}  # formalisms whose clock characteristics are read from the JANI file
LABELS = "labels"  # instead of the groups of a job: only add labels to the instance's UMB file
MODEST_VERSION = "v3.1.315-g5c27830737"  # the version pinned in Dockerfile.characteristics


def wants_umb(model, inst, jani):
	"""Whether --umb exports this instance: built from a plain JANI file, without a UMB file yet, and not parametric or
	a Markov automaton (the Storm command line exports Markov automata only after reducing them, e.g. cabinets.2-2-false
	has 198660 states but its UMB file 35723)."""
	has_umb = any(f.get("file") in inst["files"] and f["format"] == "umb" for f in model["files"])
	return jani.endswith(".jani") and model["formalism"] not in ("pdtmc", "pmdp", "ma") + tuple(TRANSLATED) and not has_umb


def prism_property_file(model, jani):
	"""The PRISM property file among the originals of a JANI file (e.g. model.props), or None."""
	entry = next((f for f in model["files"] if f.get("file") == jani), {})
	original = entry.get("original", {})
	if original.get("language") != "PRISM":
		return None
	return next((f for f in original.get("files", []) if re.search(r"\.(props|prctl|pctl|csl)$", f)), None)


def export_umb(args, mid, jani, consts, iid, stats, check=None):
	"""Export the instance with exact values as an xz-compressed UMB file and read it back. Keeps it in the model folder
	if it has the same numbers of states and branches as 'stats' and is smaller than --umb-max-size. With check =
	(PRISM property file, {property: reference value}), the property file is checked on the UMB file when reading it
	back. Returns (conversion record or None, message, the properties whose values equal the reference values)."""
	name = iid + ".umb"
	props_file, expected = check or (None, {})

	def commands(out):  # export and read back, run in the model's folder, writing to folder 'out'
		export = ["storm", "--jani", jani] + (["--constants", consts] if consts else []) + [
			"--exact", "--buildfull", "--exportbuild", out + name, "--compression", "xz"]
		read = ["storm", "--explicit-umb", out + name, "--exact"] + (["--prop", props_file] if props_file else [])
		return " ".join(map(shlex.quote, export)), " ".join(map(shlex.quote, read))

	mdir = model_dir(mid)
	with tempfile.TemporaryDirectory(prefix=".umb-", dir=mdir) as out:
		script = "cd /model && %s && %s" % commands("/out/")
		p, failure = run_in_docker(IMAGE, ["sh", "-c", script], {mdir: "/model:ro", out: "/out"}, args.memory, args.timeout, args.pool)
		if failure or p is None:
			return None, "UMB not exported: %s" % (failure[1] if failure else "no result"), []
		if p.returncode != 0 and props_file:  # e.g. a property over model variables, which UMB files do not keep
			conversion, message, matched = export_umb(args, mid, jani, consts, iid, stats)
			return conversion, message + "; property file %s not readable on it" % props_file, matched
		if p.returncode != 0:
			return None, "UMB not exported: %s" % (p.stderr or p.stdout).strip()[-200:], []
		read = tuple(int(x) for x in re.findall(r"^(?:States|Transitions):\s*(\d+)", p.stdout, re.M)[-2:])
		if read != (stats["states"], stats["branches"]):  # Storm prints the branches as "Transitions"
			return None, "UMB not kept: read back with %s states and branches instead of %s" % (
				read, (stats["states"], stats["branches"])), []
		size = os.path.getsize(os.path.join(out, name))
		if size >= memory_bytes(args.umb_max_size):
			return None, "UMB not kept: %s (limit %s)" % (size_text(size), args.umb_max_size), []
		shutil.copyfile(os.path.join(out, name), os.path.join(mdir, name))  # a copy belongs to the user, not to Docker
	export, read_back = commands("")
	matched = []
	if props_file:
		results = compute_references.parse_storm(p.stdout, True)["results"]
		matched = sorted(q for q, v in expected.items() if "value" in results.get(q, {}) and values_agree(results[q]["value"], v))
	conversion = {"tool": "Storm", "version": "2.0.0", "url": "https://www.stormchecker.org", "command": export,
		"environment": "Docker image %s" % IMAGE, "check": read_back}
	if matched:
		conversion["inputs"] = [jani, props_file]
		conversion["note"] = ("Exact (rational) values, xz-compressed, with the labels and reward structures. Checked by reading "
			"it back with the PRISM property file %s: same numbers of states and branches as the characteristics, and "
			"the same exact values as the reference results for %s." % (props_file, ", ".join(matched)))
	else:
		conversion["note"] = ("Exact (rational) values, xz-compressed. Checked by reading it back: same numbers of states and branches as "
			"the characteristics.")
	missed = sorted(set(expected) - set(matched))
	return conversion, "UMB " + size_text(size) + ("; property file differs for " + ", ".join(missed) if missed else ""), matched


class NotANumber(Exception):
	"""An expression whose value is not a number known from the constants and parameters (e.g. it uses a variable)."""


def evaluate(e, env, seen=()):
	"""The value of a JANI expression over constants: numbers, constants and parameters (env: name -> value or
	expression) and arithmetic. Fractions keep divisions exact. Raises NotANumber for anything else."""
	if isinstance(e, bool):
		raise NotANumber(e)
	if isinstance(e, (int, float)):
		return fractions.Fraction(e)
	if isinstance(e, str):
		if e not in env or e in seen or env[e] is None:
			raise NotANumber(e)
		return evaluate(env[e], env, seen + (e,))
	if not isinstance(e, dict) or "op" not in e:
		raise NotANumber(e)
	op = e["op"]
	if op in ("floor", "ceil", "trc", "abs"):
		x = evaluate(e["exp"], env, seen)
		return fractions.Fraction({"floor": math.floor, "ceil": math.ceil, "trc": math.trunc, "abs": abs}[op](x))
	a, b = evaluate(e["left"], env, seen), evaluate(e["right"], env, seen)
	if op == "+":
		return a + b
	if op == "-":
		return a - b
	if op == "*":
		return a * b
	if op == "/" and b != 0:
		return a / b
	if op == "%" and b != 0:
		return a - b * math.floor(a / b)
	if op == "pow" and b.denominator == 1 and abs(b) <= 64:
		return a ** int(b)
	if op in ("min", "max"):
		return min(a, b) if op == "min" else max(a, b)
	raise NotANumber(e)


CLOCK_COMPARISONS = {"<", "≤", ">", "≥", "=", "≠"}


def jani_clock_characteristics(jani_path, parameters):
	"""clocks: the number of clock variables of a timed model's JANI file (global and local ones); max-clock-constant:
	the largest constant a clock is compared with in its automata (guards and invariants), for these parameter
	values. The constant is left out unless every comparison is between a clock and an expression whose value is a
	whole number known from the constants and parameters: a comparison with an expression over state variables (e.g.
	52 * 2^cd in csma-pta, with the backoff counter cd) or between two clocks has no single constant."""
	doc = load_json(jani_path)
	env = {c["name"]: c.get("value") for c in doc.get("constants", [])}
	env.update((k, v) for k, v in parameters.items() if not isinstance(v, bool))
	global_clocks = {v["name"] for v in doc.get("variables", []) if v["type"] == "clock"}
	count, constants, known = len(global_clocks), [], True

	def mentions(e, clocks):
		if isinstance(e, str):
			return e in clocks
		if isinstance(e, dict):
			return any(mentions(v, clocks) for v in e.values())
		if isinstance(e, list):
			return any(mentions(v, clocks) for v in e)
		return False

	def walk(e, clocks):
		nonlocal known
		if isinstance(e, list):
			for v in e:
				walk(v, clocks)
		if not isinstance(e, dict):
			return
		if e.get("op") in CLOCK_COMPARISONS and (mentions(e.get("left"), clocks) or mentions(e.get("right"), clocks)):
			left, right = e["left"], e["right"]
			other = right if isinstance(left, str) and left in clocks else left if isinstance(right, str) and right in clocks else None
			try:
				if other is None or mentions(other, clocks):
					raise NotANumber(e)  # e.g. a comparison of two clocks
				value = evaluate(other, env)
				if value.denominator != 1 or value < 0:
					raise NotANumber(e)
				constants.append(int(value))
			except NotANumber:
				known = False
			return
		for v in e.values():
			walk(v, clocks)

	for automaton in doc["automata"]:
		local = {v["name"] for v in automaton.get("variables", []) if v["type"] == "clock"}
		count += len(local)
		walk([automaton.get("locations", []), automaton.get("edges", [])], global_clocks | local)
	out = {"clocks": count}
	if count and known:
		out["max-clock-constant"] = max(constants, default=0)
	return out


def clock_fields(model, inst):
	"""The clock characteristics of a timed model's instance, from its plain JANI file ({} if it has none)."""
	files = local_files(model, inst, formats=("jani",))
	if model["formalism"] not in TIMED or not files:
		return {}
	return jani_clock_characteristics(os.path.join(model_dir(model["id"]), files[0]["file"]), inst["parameters"])


def store_clock_fields(model, inst, today):
	"""Put the instance's clock characteristics into its computed entry; an instance whose state space is not analysed
	(e.g. its PTA has no digital-clocks MDP) gets an entry with only these fields. Returns whether anything changed."""
	fields = clock_fields(model, inst)
	if not fields:
		return False
	entries = inst.setdefault("characteristics", [])
	entry = next((s for s in entries if s.get("note") == MARKER), None)
	if entry is None:
		entry = {"tool": "JANI file", "date": today, "note": MARKER}
		entries.append(entry)
	elif all(entry.get(k) == v for k, v in fields.items()) and ("max-clock-constant" in entry) == ("max-clock-constant" in fields):
		return False
	entry.pop("max-clock-constant", None)
	entry.update(fields)
	order = [f for fs in CHARACTERISTIC_GROUPS.values() for f in fs]
	keys = [k for k in entry if characteristic_group(k) is None] + sorted((k for k in entry if characteristic_group(k)), key=order.index)
	entry_copy = {k: entry[k] for k in keys}
	entry.clear()
	entry.update(entry_copy)
	return True


def translate(args, mid, jani, consts, iid, tmp):
	"""Translate the instance into the formalism of TRANSLATED (PTA: its digital-clocks MDP, with moconv) and export
	that with Storm as an exact, xz-compressed UMB file into the folder 'tmp' inside the model folder, then read it back.
	Returns (conversion record, None) if the file read back has the numbers of states and branches that Storm built,
	else (None, error)."""
	name = iid + TRANSLATED["pta"][2]
	mdir = os.path.join(QVBS_ROOT, "models", mid)

	def commands(out):  # translate, export and read back, run in the model's folder, writing to folder 'out'
		mdp = out + iid + ".dc.jani"
		conv = ["modest", "moconv", jani] + (["-E", consts] if consts else []) + ["--digital-clocks", "-O", mdp, "-Y"]
		export = ["storm", "--jani", mdp, "--exact", "--buildfull", "--exportbuild", out + name, "--compression", "xz"]
		check = ["storm", "--explicit-umb", out + name, "--exact"]
		return [" ".join(map(shlex.quote, c)) for c in (conv, export, check)]

	conv, export, check = commands("/out/")
	# moconv exits with 0 even when it reports an error (e.g. "Open clock constraints are not allowed": digital clocks
	# need a closed PTA) and then writes no file.
	script = "cd /model && %s && test -s /out/%s.dc.jani && %s && %s" % (conv, iid, export, check)
	p, failure = run_in_docker(IMAGE, ["sh", "-c", script], {mdir: "/model:ro", tmp: "/out"}, args.memory, args.timeout, args.pool)
	if failure or p is None:
		return None, "translation failed: %s" % (failure[1] if failure else "no result")
	if p.returncode != 0:
		output = p.stdout + (p.stderr or "")
		if re.search(r"modest: (?:\d+: )?(?:not found|No such file)", output):
			return None, ("translation failed: the Modest Toolset is not installed. It is only in the image "
				"qvbs-characteristics:2: as it may not be redistributed, the submission helper's image cannot include it, "
				"so the maintainers compute the characteristics of PTAs")
		moconv = re.search(r": error: (.*)", output)
		return None, "translation failed: %s" % ("moconv: " + moconv.group(1).strip() if moconv else error_line(output))
	counts = [int(x) for x in re.findall(r"^(?:States|Transitions):\s*(\d+)", p.stdout, re.M)]
	if len(counts) != 4 or counts[:2] != counts[2:]:
		return None, "translation not kept: Storm built %s states and branches but read back %s" % (counts[:2], counts[2:])
	conv, export, check = commands("")
	method, formalism, _ = TRANSLATED["pta"]
	conversion = {"tool": "moconv", "version": "Modest Toolset " + MODEST_VERSION, "url": "https://www.modestchecker.net",
		"command": conv + " && " + export, "inputs": [jani], "environment": "Docker image %s" % IMAGE, "check": check,
		"note": "The digital-clocks translation of the PTA by moconv (an MDP in JANI, %s.dc.jani, not kept), exported by "
			"Storm 2.0.0 with exact (rational) values, xz-compressed. Only the model: the properties of the translation "
			"are not exported. Checked by reading it back: the same numbers of states and branches as Storm built from "
			"the translation." % iid}
	return conversion, None


def analyse_translated(args, mid, model, inst, jani, consts, groups):
	"""Characteristics of an instance analysed through its translation (PTA: digital-clocks MDP), made anew on every
	run (it takes little time next to the analysis, and the clock characteristics are read from it). The translation
	is returned for storing (replacing an earlier one) if it is small enough.
	Returns (worker result with the clock characteristics, (conversion record or None, message) or None)."""
	mdir = model_dir(mid)
	name = inst["id"] + TRANSLATED[model["formalism"]][2]
	with tempfile.TemporaryDirectory(prefix=".dc-", dir=mdir) as tmp:
		conversion, error = translate(args, mid, jani, consts, inst["id"], tmp)
		if conversion is None:
			return {"ok": False, "error": error}, None
		res = run_worker(args, mid, os.path.basename(tmp) + "/" + name, None, groups=groups)
		if not res.get("ok"):
			return res, None
		res["characteristics"].update(clock_fields(model, inst))
		size = os.path.getsize(os.path.join(tmp, name))
		if size >= memory_bytes(args.umb_max_size):
			return res, (None, "translation not kept: %s (limit %s)" % (size_text(size), args.umb_max_size))
		if os.path.exists(os.path.join(mdir, name)) and same_umb(os.path.join(tmp, name), os.path.join(mdir, name)):
			return res, (conversion, "translation unchanged")
		shutil.copyfile(os.path.join(tmp, name), os.path.join(mdir, name))  # a copy belongs to the user, not to Docker
	return res, (conversion, "translation %s" % size_text(size))


def same_umb(a, b):
	"""Whether two xz-compressed UMB files hold the same model: the same tar members with the same contents, apart
	from the creation date in index.json, which Storm sets on every export."""
	def contents(path):
		out = {}
		with tarfile.open(path, "r:xz") as t:
			for member in t.getmembers():
				data = t.extractfile(member).read() if member.isfile() else None
				if member.name.endswith("index.json"):
					data = json.loads(data)
					drop_creation_date(data)
				out[member.name] = data
		return out
	try:
		return contents(a) == contents(b)
	except (tarfile.TarError, OSError, ValueError):
		return False


def drop_creation_date(doc):
	"""Remove every "creation-date" key from a JSON document."""
	if isinstance(doc, dict):
		doc.pop("creation-date", None)
		for v in doc.values():
			drop_creation_date(v)
	elif isinstance(doc, list):
		for v in doc:
			drop_creation_date(v)


def add_translated_file(model, inst, jani, conversion):
	"""List the stored translation in model.json: a UMB file derived from the JANI file, marked as a translation."""
	method, formalism, suffix = TRANSLATED[model["formalism"]]
	name = inst["id"] + suffix
	entry = {"file": name, "format": "umb", "requires": ["umb"], "properties": [],
		"file-parameter-values": dict(inst["parameters"]), "derived-from": jani,
		"translation": {"method": method, "formalism": formalism}, "conversion": conversion}
	model["files"] = [f for f in model["files"] if f.get("file") != name] + [entry]
	if name not in inst["files"]:
		inst["files"].append(name)


def size_text(size):
	return "%.1f MB" % (size / 2 ** 20) if size >= 2 ** 20 else "%d kB" % max(1, round(size / 2 ** 10))


def add_umb_file(model, inst, jani, conversion, properties=(), props_file=None):
	"""List the exported UMB file in model.json: derived from the JANI file, for this one instance; with the properties
	that its PRISM property file was checked for (--umb-properties)."""
	name = inst["id"] + ".umb"
	entry = {"file": name, "format": "umb", "requires": ["umb"], "properties": list(properties)}
	if properties:
		entry["property-files"] = [{"file": props_file, "language": "prism"}]
	entry.update({"file-parameter-values": dict(inst["parameters"]), "derived-from": jani, "conversion": conversion})
	model["files"] = [f for f in model["files"] if f.get("file") != name] + [entry]
	if name not in inst["files"]:
		inst["files"].append(name)


def pick_file(model, inst):
	"""The local file to build the instance from: a plain JANI file (not an extension sibling) if there is one,
	otherwise an explicit-state UMB file."""
	best = [f for f in local_files(model, inst) if f["file"] not in STORM_WRONG]
	return best[0]["file"] if best else None


def date_arg(text):
	"""argparse type for YYYY-MM-DD; dates in model.json compare correctly as strings."""
	datetime.date.fromisoformat(text)
	return text


def computed_entry(inst):
	"""The instance's characteristics entry written by this script with an analysed state space, or None. (An entry
	with only the clock characteristics of a timed model, read from its JANI file, does not count.)"""
	return next((s for s in inst.get("characteristics", []) if s.get("note") == MARKER and "states" in s), None)


def group_applies(group, model, entry, graph_limit):
	"""Whether the worker computes the group for this model, judging by the formalism and the known state count."""
	if model["formalism"] not in CHARACTERISTIC_FORMALISMS.get(group, {model["formalism"]}):
		return False
	states = entry.get("states") if entry else None
	return group in ("size", "symbolic") or not isinstance(states, int) or states <= graph_limit


def groups_to_compute(model, entry, args):
	"""(selected, groups) for one instance: whether to run it, and the groups to compute (None: all of them).
	--only and --missing only select instances that already have computed statistics; a plain run does the others.
	--older-than D only selects instances whose statistics are dated before D (and recomputes them)."""
	if entry is None:
		return not (args.only or args.missing), None
	if args.older_than and entry.get("date", "") >= args.older_than:
		return False, None
	if args.missing:
		lacking = sorted({characteristic_group(f) for f in args.missing if f not in entry
			and group_applies(characteristic_group(f), model, entry, args.graph_limit)}, key=list(CHARACTERISTIC_GROUPS).index)
		if not lacking:
			return False, None
		groups = args.only or lacking
	elif args.only:
		groups = args.only
	else:
		return args.recompute or bool(args.older_than), None
	groups = [g for g in groups if group_applies(g, model, entry, args.graph_limit)]
	return bool(groups), groups


def merge_characteristics(old, stats, groups, provenance):
	"""The new entry: provenance, the fields of the earlier entry 'old' outside the recomputed groups (unless groups is
	None: all), and the computed 'stats' (without the worker's notes), in the order of CHARACTERISTIC_GROUPS. Fields of
	a recomputed group that the worker no longer gives are dropped."""
	fields = {}
	if old is not None and groups is not None:
		fields = {k: v for k, v in old.items() if characteristic_group(k) not in set(groups) | {"size", None}}
	fields.update((k, v) for k, v in stats.items() if k not in ("graph-analysis", "spectral-analysis", "mixing-analysis", "symbolic-analysis"))
	order = [f for fs in CHARACTERISTIC_GROUPS.values() for f in fs]
	entry = dict(provenance)
	for k in sorted(fields, key=lambda k: order.index(k) if k in order else len(order)):
		entry[k] = fields[k]
	return entry


def run_worker(args, mid, jani, consts, parametric=False, groups=None):
	cmd = ["python3", "/qvbs/scripts/characteristics_worker.py", "--file", "/qvbs/%s/%s/%s" % (collection_path(), mid, jani),
		"--graph-limit", str(args.graph_limit)]
	if consts:
		cmd += ["--constants", consts]
	if parametric:
		cmd += ["--parametric"]
	if groups is not None:
		cmd += ["--only", ",".join(groups)]
	p, failure = run_in_docker(IMAGE, cmd, {QVBS_ROOT: "/qvbs:ro"}, args.memory, args.timeout, args.pool)
	if failure:
		return {"ok": False, "error": failure[1]}
	line = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
	try:
		return dict(json.loads(line), measured=measured_text(p))
	except ValueError:
		return {"ok": False, "error": "exit code %d: %s" % (p.returncode, error_line(p.stdout + (p.stderr or "")))}


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--models", default="", help="comma-separated model ids (default: all)")
	ap.add_argument("--instances", default="", help="comma-separated instance ids")
	add_resource_options(ap, jobs=4, timeout=600, memory="12g", image=IMAGE)
	add_collection_option(ap)
	ap.add_argument("--max-states", type=float, default=5e7, help="skip instances known to be larger")
	ap.add_argument("--graph-limit", type=int, default=2000000, help="skip graph analyses above this many states")
	ap.add_argument("--recompute", action="store_true", help="also redo instances that already have computed statistics")
	ap.add_argument("--only", default="", help="comma-separated groups to recompute on instances that already have "
		"computed statistics: " + ", ".join(g for g in CHARACTERISTIC_GROUPS if g != "size"))
	ap.add_argument("--missing", default="", help="comma-separated fields: only instances whose computed statistics lack "
		"one of them (where its group applies); recomputes those groups unless --only is given")
	ap.add_argument("--retry-failed", action="store_true", help="also retry instances listed in characteristics-failures.json")
	ap.add_argument("--older-than", metavar="YYYY-MM-DD", type=date_arg, help="redo instances whose "
		"statistics or failure are dated before this day; rerun the same command to resume an interrupted run")
	ap.add_argument("--umb", action="store_true", help="also export each analysed JANI instance that has no UMB file yet "
		"as an exact, xz-compressed UMB file, and add the labels that properties need to all UMB files that lack them")
	ap.add_argument("--umb-max-size", default="100m", help="keep only UMB files smaller than this (default 100m)")
	ap.add_argument("--umb-properties", action="store_true", help="with --umb: check the PRISM property file of the JANI "
		"file's originals on the UMB file, and list the properties that give the reference results")
	ap.add_argument("--dry-run", action="store_true")
	args = ap.parse_args(argv)
	use_collection(args.collection)
	args.only = [g for g in args.only.split(",") if g]
	args.missing = [f for f in args.missing.split(",") if f]
	bad = [g for g in args.only if g not in CHARACTERISTIC_GROUPS or g == "size"]
	bad += [f for f in args.missing if characteristic_group(f) is None]
	if bad:
		ap.error("unknown groups or fields: %s (see CHARACTERISTIC_GROUPS in qvbs_common.py)" % ", ".join(bad))

	want_models = set(filter(None, args.models.split(",")))
	want_insts = set(filter(None, args.instances.split(",")))
	today = datetime.date.today().isoformat()
	failures = load_failures()

	models, jobs, skipped_failed = {}, [], 0
	lacking = {}  # (model, instance) -> what label_umb.py adds to its UMB file
	for mid in model_ids(QVBS_ROOT):
		if want_models and mid not in want_models:
			continue
		m = load_json(os.path.join(model_dir(mid), "model.json"))
		models[mid] = m
		lacking.update({(mid, i): job for i, job in label_umb.missing(model_dir(mid), m, args.timeout).items()} if args.umb else {})
		clocks_changed = 0
		for inst in m["instances"]:
			if want_insts and inst["id"] not in want_insts:
				continue
			# Clock characteristics need only the JANI file, so every selected instance of a timed model gets them,
			# even one whose state space is not analysed.
			if not args.dry_run and store_clock_fields(m, inst, today):
				clocks_changed += 1
			only_labels = (mid, inst, pick_file(m, inst), "", False, LABELS) if (mid, inst["id"]) in lacking and not (
				args.only or args.missing) else None
			if skip_reason(m, inst, args) is not None:
				jobs += [only_labels] if only_labels else []
				continue
			selected, groups = groups_to_compute(m, computed_entry(inst), args)
			if not selected and args.umb and computed_entry(inst) and not (args.only or args.missing or args.older_than) \
					and wants_umb(m, inst, pick_file(m, inst)):
				selected, groups = True, []  # only the size group, which the export is checked against
			if not selected:
				jobs += [only_labels] if only_labels else []
				continue
			failed = failures.get(inst["id"])
			if failed and not (args.retry_failed or inst["id"] in want_insts
					or (args.older_than and failed.get("date", "") < args.older_than)):
				skipped_failed += 1
				jobs += [only_labels] if only_labels else []
				continue
			jobs.append((mid, inst, pick_file(m, inst), constant_string(m, inst), m["formalism"] in ("pdtmc", "pmdp"), groups))
		if clocks_changed:
			write_json(os.path.join(model_dir(mid), "model.json"), m)
			print("%s: clock characteristics of %d instances updated from the JANI file" % (mid, clocks_changed))

	labels_only = sum(j[5] == LABELS for j in jobs)
	print("%d instances to analyse with %s (%d at a time, %d s each)%s; %d earlier failures skipped (use --retry-failed)"
		% (len(jobs) - labels_only, IMAGE, args.jobs, args.timeout, ", %d UMB files to label" % labels_only if args.umb else "", skipped_failed))
	if args.dry_run:
		for mid, inst, jani, consts, _, groups in jobs:
			print("  %s: %s %s (%s)" % (inst["id"], jani, consts, LABELS if groups == LABELS else ", ".join(groups) if groups else "all"))
		return 0

	setup_resources(args, IMAGE)
	lock = threading.Lock()
	done = [0]
	umb_notes = []

	def add_labels(mid, inst):
		"""Add the labels and rewards that the instance's UMB file lacks; what was done, for the progress line, or None."""
		job = label_umb.missing(model_dir(mid), dict(models[mid], instances=[inst]), args.timeout).get(inst["id"])
		if job is None:
			return None
		limit = memory_bytes(args.umb_max_size)
		if args.pool is not None:
			with args.pool.take() as cpus:
				error = label_umb.run(model_dir(mid), job, args.memory, limit, cpus)
		else:
			error = label_umb.run(model_dir(mid), job, args.memory, limit)
		with lock:
			if error:
				umb_notes.append("`%s`: labels not added: %s" % (inst["id"], error))
				return "labels not added: %s" % error
			label_umb.note(models[mid], job)
			write_json(os.path.join(model_dir(mid), "model.json"), models[mid])
		return "labels added"

	def work(job):
		"""Run one instance and save its result immediately, so an interrupted run loses at most the running instances."""
		mid, inst, jani, consts, parametric, groups = job
		if groups == LABELS:
			text = add_labels(mid, inst)
			with lock:
				done[0] += 1
				print("[%d/%d] %s: %s" % (done[0], len(jobs), inst["id"], text or "no labels needed"), flush=True)
			return None
		translated = models[mid]["formalism"] in TRANSLATED
		umb = None
		if translated:
			res, umb = analyse_translated(args, mid, models[mid], inst, jani, consts, groups)
		else:
			res = run_worker(args, mid, jani, consts, parametric, groups)
		if not translated and args.umb and res.get("ok") and wants_umb(models[mid], inst, jani):
			props_file = prism_property_file(models[mid], jani) if args.umb_properties else None
			expected = {r["property"]: r["value"] for r in inst.get("reference-results", []) if r["method"] == "exact"}
			umb = export_umb(args, mid, jani, consts, inst["id"], res["characteristics"], (props_file, expected) if props_file else None)
		with lock:
			done[0] += 1
			if res.get("ok"):
				stats = res["characteristics"]
				provenance = {"tool": "Storm", "version": "stormpy " + res.get("stormpy", "?"), "date": today, "note": MARKER}
				if translated:
					provenance["translation"] = TRANSLATED[models[mid]["formalism"]][0]
				old = computed_entry(inst)
				if groups is not None and old.get("states") != stats["states"]:
					print("  %s: WARNING: %s states instead of %s; the fields that were not recomputed belong to the "
						"old model, use --recompute" % (inst["id"], stats["states"], old.get("states")), flush=True)
				entry = merge_characteristics(old, stats, groups, provenance)
				for key in ("spectral-analysis", "mixing-analysis"):
					if key in stats:
						print("  %s: %s %s" % (inst["id"], key.replace("-", " "), stats[key]), flush=True)
				inst["characteristics"] = [s for s in inst.get("characteristics", []) if s.get("note") != MARKER] + [entry]
				if umb and umb[0] and translated:
					add_translated_file(models[mid], inst, jani, umb[0])
				elif umb and umb[0]:
					add_umb_file(models[mid], inst, jani, umb[0], umb[2], prism_property_file(models[mid], jani))
				elif umb:
					umb_notes.append("`%s`: %s" % (inst["id"], umb[1]))
				write_json(os.path.join(model_dir(mid), "model.json"), models[mid])
				failures.pop(inst["id"], None)
				print("[%d/%d] %s: %s states, %s%s" % (done[0], len(jobs), inst["id"], stats["states"],
					res["measured"] or "%.1f s" % res["total-time"], "; " + umb[1] if umb else ""), flush=True)
			else:
				failures[inst["id"]] = {"error": res.get("error", "failed"), "timeout": args.timeout, "memory": args.memory, "date": today}
				print("[%d/%d] %s: %s" % (done[0], len(jobs), inst["id"], res.get("error", "failed")), flush=True)
			save_failures(failures)
		if umb and umb[0] or (mid, inst["id"]) in lacking:
			text = add_labels(mid, inst)
			if text:
				print("  %s: %s" % (inst["id"], text), flush=True)
		return res

	with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
		list(ex.map(work, jobs))

	summarise(args, failures, umb_notes)
	update_derived.update_models()  # file sizes of new files (e.g. UMB exports) and property shapes
	print("done; see %s" % os.path.relpath(report_path("characteristics-report.md"), QVBS_ROOT))
	return 0


def failures_path():
	"""reports/characteristics-failures.json (regression-characteristics-failures.json for the regression tests)."""
	return report_path("characteristics-failures.json")


def load_failures():
	return load_json(failures_path()) if os.path.exists(failures_path()) else {}


def save_failures(failures):
	write_json(failures_path(), dict(sorted(failures.items())))


def skip_reason(m, inst, args):
	if m["formalism"] not in SUPPORTED:
		return "formalism %s is not supported by the Storm builder (nor translated)" % m["formalism"]
	if not pick_file(m, inst):
		return "no local JANI file"
	ks = known_states(inst)
	if ks is not None and ks > args.max_states:
		return "known to have %s states" % ks
	return None


def summarise(args, failures, umb_notes=()):
	"""Summarise the current state of all models (not just this run), and the UMB exports of this run that failed or
	were not kept."""
	sections = collections.OrderedDict((k, []) for k in [
		"Failed (retry with more memory or time, e.g. --jobs 1 --memory 12g --timeout 3600 --retry-failed)",
		"Not translated (moconv refused the translation, e.g. digital clocks need a PTA without strict clock comparisons)",
		"Not analysed",
		"State counts that differ from earlier Storm entries",
		"Graph analyses skipped (too large)",
		"UMB files of this run not exported or not kept",
	])
	sections["UMB files of this run not exported or not kept"] = sorted(umb_notes)
	done = total = 0
	for mid in model_ids(QVBS_ROOT):
		m = load_json(os.path.join(model_dir(mid), "model.json"))
		for inst in m["instances"]:
			total += 1
			comp = computed_entry(inst)
			if comp is None:
				reason = skip_reason(m, inst, args)
				if inst["id"] in failures:
					f = failures[inst["id"]]
					refused = f["error"].startswith("translation failed: moconv: ")
					sections[list(sections)[1 if refused else 0]].append("`%s`: %s (timeout %s s, memory %s, %s)" % (inst["id"], f["error"], f["timeout"], f["memory"], f["date"]))
				else:
					sections["Not analysed"].append("`%s`: %s" % (inst["id"], reason or "not run yet"))
				continue
			done += 1
			for old in inst.get("characteristics", []):
				if old is not comp and old.get("tool", "").startswith("Storm") and isinstance(old.get("states"), int) and old["states"] != comp["states"]:
					sections["State counts that differ from earlier Storm entries"].append(
						"`%s`: now %d, before %d (%s)" % (inst["id"], comp["states"], old["states"], old.get("note", old["tool"])))
			if "max-scc-size" not in comp:
				sections["Graph analyses skipped (too large)"].append("`%s` (%s states)" % (inst["id"], comp["states"]))
	lines = ["# Characteristics report", "",
		"Generated by `scripts/compute_characteristics.py` (image `%s`). %d of %d instances have computed characteristics." % (IMAGE, done, total)]
	for section, items in sections.items():
		if items:
			lines += ["", "## %s (%d)" % (section, len(items)), ""] + ["- " + i for i in items]
	write_report("characteristics-report.md", lines)


if __name__ == "__main__":
	sys.exit(main())
