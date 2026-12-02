"""Compute characteristics (structural statistics) of QVBS instances with a pinned Storm version (stormpy in Docker).

Usage: python qvbs/scripts/compute_characteristics.py [--models a,b] [--instances x,y] [--jobs 4]
                                                 [--timeout 600] [--memory 12g] [--benchexec [--cores 1]]
                                                 [--max-states 50000000] [--recompute] [--only groups]
                                                 [--missing fields] [--dry-run]

For each selected instance with a local JANI or UMB file and a formalism Storm can build (dtmc, ctmc, mdp, ma,
pmc, pmdp, pomdp, smg), runs scripts/characteristics_worker.py inside the Docker image and adds one entry to the instance's
'characteristics' in model.json, marked with note "compute_characteristics.py". Existing entries from other
sources (e.g. the QVBS 1 state counts) are kept. Each result is saved as soon as it is computed, so
the script can be interrupted and simply run again: instances that already have statistics are
skipped (unless --recompute), and so are earlier failures recorded in reports/characteristics-failures.json
(unless --retry-failed). At the end catalogue.json is rebuilt, and reports/characteristics-report.md summarises
failures, skipped instances and state counts that differ from earlier entries.
The characteristics come in groups (CHARACTERISTIC_GROUPS in qvbs_common.py: size, rewards, transitions, components,
convergence, mecs, distances). On instances that already have computed statistics,
  --only convergence,distances      recomputes only these groups (where they apply) and keeps the other fields;
  --missing mixing-time,mean-distance  selects only the instances that lack one of these fields where its group
                                    applies, and recomputes those groups (or the --only groups).
Instances without computed statistics are left to a plain run, which computes them in full. --missing also selects instances where the field is
left out on purpose (e.g. reward fields of a model without rewards), so it is meant for a new characteristic, not
for every run. The size group is always recomputed; if the state count changed, rerun the instance with --recompute.
With --benchexec, BenchExec runs each instance on physical cores of its own (--cores per run), with --timeout as a
CPU-time limit and --memory as a limit without swap, and measures the CPU time, wall time and peak memory.
Requires Docker and the image qvbs-characteristics:2: the pinned stormpy image plus numpy, scipy and BenchExec. Build it
once with
  docker build -t qvbs-characteristics:2 -f qvbs/scripts/Dockerfile.characteristics qvbs/scripts
"""

import argparse
import collections
import concurrent.futures
import datetime
import json
import os
import sys
import threading

from qvbs_common import (QVBS_ROOT, REPORTS_DIR, load_json, write_json, write_report, model_ids, constant_string, known_states,
	local_files, run_in_docker, add_resource_options, setup_resources, measured_text, CHARACTERISTIC_GROUPS,
	CHARACTERISTIC_FORMALISMS, characteristic_group)
import build_catalogue

IMAGE = "qvbs-characteristics:2"  # movesrwth/stormpy:2.0.0 + numpy/scipy/BenchExec, see Dockerfile.characteristics
MARKER = "compute_characteristics.py"
SUPPORTED = {"dtmc", "ctmc", "mdp", "ma", "pmc", "pmdp", "pomdp", "smg"}


def pick_file(model, inst):
	"""The local file to build the instance from: a plain JANI file (not an extension sibling) if there is one,
	otherwise an explicit-state UMB file."""
	best = local_files(model, inst)
	return best[0]["file"] if best else None


def computed_entry(inst):
	"""The instance's characteristics entry written by this script, or None."""
	return next((s for s in inst.get("characteristics", []) if s.get("note") == MARKER), None)


def group_applies(group, model, entry, graph_limit):
	"""Whether the worker computes the group for this model, judging by the formalism and the known state count."""
	if model["formalism"] not in CHARACTERISTIC_FORMALISMS.get(group, {model["formalism"]}):
		return False
	states = entry.get("states") if entry else None
	return group == "size" or not isinstance(states, int) or states <= graph_limit


def groups_to_compute(model, entry, args):
	"""(selected, groups) for one instance: whether to run it, and the groups to compute (None: all of them).
	--only and --missing only select instances that already have computed statistics; a plain run does the others."""
	if entry is None:
		return not (args.only or args.missing), None
	if args.missing:
		lacking = sorted({characteristic_group(f) for f in args.missing if f not in entry
			and group_applies(characteristic_group(f), model, entry, args.graph_limit)}, key=list(CHARACTERISTIC_GROUPS).index)
		if not lacking:
			return False, None
		groups = args.only or lacking
	elif args.only:
		groups = args.only
	else:
		return args.recompute, None
	groups = [g for g in groups if group_applies(g, model, entry, args.graph_limit)]
	return bool(groups), groups


def merge_characteristics(old, stats, groups, provenance):
	"""The new entry: provenance, the fields of the earlier entry 'old' outside the recomputed groups (unless groups is
	None: all), and the computed 'stats' (without the worker's notes), in the order of CHARACTERISTIC_GROUPS. Fields of
	a recomputed group that the worker no longer gives are dropped."""
	fields = {}
	if old is not None and groups is not None:
		fields = {k: v for k, v in old.items() if characteristic_group(k) not in set(groups) | {"size", None}}
	fields.update((k, v) for k, v in stats.items() if k not in ("graph-analysis", "spectral-analysis", "mixing-analysis"))
	order = [f for fs in CHARACTERISTIC_GROUPS.values() for f in fs]
	entry = dict(provenance)
	for k in sorted(fields, key=lambda k: order.index(k) if k in order else len(order)):
		entry[k] = fields[k]
	return entry


def run_worker(args, mid, jani, consts, parametric=False, groups=None):
	cmd = ["python3", "/qvbs/scripts/characteristics_worker.py", "--file", "/qvbs/models/%s/%s" % (mid, jani),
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
		return {"ok": False, "error": "exit code %d: %s" % (p.returncode, (p.stderr or p.stdout).strip()[-300:])}


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--models", default="", help="comma-separated model ids (default: all)")
	ap.add_argument("--instances", default="", help="comma-separated instance ids")
	add_resource_options(ap, jobs=4, timeout=600, memory="12g", image=IMAGE)
	ap.add_argument("--max-states", type=float, default=5e7, help="skip instances known to be larger")
	ap.add_argument("--graph-limit", type=int, default=2000000, help="skip graph analyses above this many states")
	ap.add_argument("--recompute", action="store_true", help="also redo instances that already have computed statistics")
	ap.add_argument("--only", default="", help="comma-separated groups to recompute on instances that already have "
		"computed statistics: " + ", ".join(g for g in CHARACTERISTIC_GROUPS if g != "size"))
	ap.add_argument("--missing", default="", help="comma-separated fields: only instances whose computed statistics lack "
		"one of them (where its group applies); recomputes those groups unless --only is given")
	ap.add_argument("--retry-failed", action="store_true", help="also retry instances listed in characteristics-failures.json")
	ap.add_argument("--dry-run", action="store_true")
	args = ap.parse_args(argv)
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
	for mid in model_ids(QVBS_ROOT):
		if want_models and mid not in want_models:
			continue
		m = load_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"))
		models[mid] = m
		for inst in m["instances"]:
			if want_insts and inst["id"] not in want_insts:
				continue
			if skip_reason(m, inst, args) is not None:
				continue
			selected, groups = groups_to_compute(m, computed_entry(inst), args)
			if not selected:
				continue
			if inst["id"] in failures and not (args.retry_failed or inst["id"] in want_insts):
				skipped_failed += 1
				continue
			jobs.append((mid, inst, pick_file(m, inst), constant_string(m, inst), m["formalism"] in ("pmc", "pmdp"), groups))

	print("%d instances to analyse with %s (%d at a time, %d s each); %d earlier failures skipped (use --retry-failed)"
		% (len(jobs), IMAGE, args.jobs, args.timeout, skipped_failed))
	if args.dry_run:
		for mid, inst, jani, consts, _, groups in jobs:
			print("  %s: %s %s (%s)" % (inst["id"], jani, consts, ", ".join(groups) if groups else "all"))
		return 0

	setup_resources(args, IMAGE)
	lock = threading.Lock()
	done = [0]

	def work(job):
		"""Run one instance and save its result immediately, so an interrupted run loses at most the running instances."""
		mid, inst, jani, consts, parametric, groups = job
		res = run_worker(args, mid, jani, consts, parametric, groups)
		with lock:
			done[0] += 1
			if res.get("ok"):
				stats = res["characteristics"]
				provenance = {"tool": "Storm", "version": "stormpy " + res.get("stormpy", "?"), "date": today, "note": MARKER}
				old = computed_entry(inst)
				if groups is not None and old.get("states") != stats["states"]:
					print("  %s: WARNING: %s states instead of %s; the fields that were not recomputed belong to the "
						"old model, use --recompute" % (inst["id"], stats["states"], old.get("states")), flush=True)
				entry = merge_characteristics(old, stats, groups, provenance)
				for key in ("spectral-analysis", "mixing-analysis"):
					if key in stats:
						print("  %s: %s %s" % (inst["id"], key.replace("-", " "), stats[key]), flush=True)
				inst["characteristics"] = [s for s in inst.get("characteristics", []) if s.get("note") != MARKER] + [entry]
				write_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"), models[mid])
				failures.pop(inst["id"], None)
				print("[%d/%d] %s: %s states, %s" % (done[0], len(jobs), inst["id"], stats["states"],
					res["measured"] or "%.1f s" % res["total-time"]), flush=True)
			else:
				failures[inst["id"]] = {"error": res.get("error", "failed"), "timeout": args.timeout, "memory": args.memory, "date": today}
				print("[%d/%d] %s: %s" % (done[0], len(jobs), inst["id"], res.get("error", "failed")), flush=True)
			save_failures(failures)
		return res

	with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
		list(ex.map(work, jobs))

	summarise(args, failures)
	build_catalogue.main([])
	print("done; see reports/characteristics-report.md")
	return 0


FAILURES = os.path.join(REPORTS_DIR, "characteristics-failures.json")


def load_failures():
	return load_json(FAILURES) if os.path.exists(FAILURES) else {}


def save_failures(failures):
	write_json(FAILURES, dict(sorted(failures.items())))


def skip_reason(m, inst, args):
	if m["formalism"] not in SUPPORTED:
		return "formalism %s is not supported by the Storm builder" % m["formalism"]
	if not pick_file(m, inst):
		return "no local JANI file"
	ks = known_states(inst)
	if ks is not None and ks > args.max_states:
		return "known to have %s states" % ks
	return None


def summarise(args, failures):
	"""Summarise the current state of all models (not just this run)."""
	sections = collections.OrderedDict((k, []) for k in [
		"Failed (retry with more memory or time, e.g. --jobs 1 --memory 12g --timeout 3600 --retry-failed)",
		"Not analysed",
		"State counts that differ from earlier Storm entries",
		"Graph analyses skipped (too large)",
	])
	done = total = 0
	for mid in model_ids(QVBS_ROOT):
		m = load_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"))
		for inst in m["instances"]:
			total += 1
			comp = next((s for s in inst.get("characteristics", []) if s.get("note") == MARKER), None)
			if comp is None:
				reason = skip_reason(m, inst, args)
				if inst["id"] in failures:
					f = failures[inst["id"]]
					sections[list(sections)[0]].append("`%s`: %s (timeout %s s, memory %s, %s)" % (inst["id"], f["error"], f["timeout"], f["memory"], f["date"]))
				else:
					sections["Not analysed"].append("`%s`: %s" % (inst["id"], reason or "not run yet"))
				continue
			done += 1
			for old in inst.get("characteristics", []):
				if old is not comp and old.get("tool", "").startswith("Storm") and isinstance(old.get("states"), int) and old["states"] != comp["states"]:
					sections["State counts that differ from earlier Storm entries"].append(
						"`%s`: now %d, before %d (%s)" % (inst["id"], comp["states"], old["states"], old.get("note", old["tool"])))
			if "sccs" not in comp:
				sections["Graph analyses skipped (too large)"].append("`%s` (%s states)" % (inst["id"], comp["states"]))
	lines = ["# Characteristics report", "",
		"Generated by `scripts/compute_characteristics.py` (image `%s`). %d of %d instances have computed characteristics." % (IMAGE, done, total)]
	for section, items in sections.items():
		if items:
			lines += ["", "## %s (%d)" % (section, len(items)), ""] + ["- " + i for i in items]
	write_report("characteristics-report.md", lines)


if __name__ == "__main__":
	sys.exit(main())
