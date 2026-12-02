"""Compute characteristics (structural statistics) of QVBS instances with a pinned Storm version (stormpy in Docker).

Usage: python qvbs/scripts/compute_characteristics.py [--models a,b] [--instances x,y] [--jobs 4]
                                                 [--timeout 600] [--memory 12g] [--max-states 50000000]
                                                 [--recompute] [--dry-run]

For each selected instance with a local JANI or UMB file and a formalism Storm can build (dtmc, ctmc, mdp, ma,
pmc, pmdp, pomdp, smg), runs scripts/characteristics_worker.py inside the Docker image and adds one entry to the instance's
'characteristics' in model.json, marked with note "compute_characteristics.py". Existing entries from other
sources (e.g. the QVBS 1 state counts) are kept. Each result is saved as soon as it is computed, so
the script can be interrupted and simply run again: instances that already have statistics are
skipped (unless --recompute), and so are earlier failures recorded in reports/characteristics-failures.json
(unless --retry-failed). At the end catalogue.json is rebuilt, and reports/characteristics-report.md summarises
failures, skipped instances and state counts that differ from earlier entries.
Requires Docker and the image qvbs-characteristics:1: the pinned stormpy image plus numpy and scipy. Build it once with
  docker build -t qvbs-characteristics:1 -f qvbs/scripts/Dockerfile.characteristics qvbs/scripts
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
	local_files, run_in_docker)
import build_catalogue

IMAGE = "qvbs-characteristics:1"  # movesrwth/stormpy:2.0.0 + numpy/scipy, see Dockerfile.characteristics
MARKER = "compute_characteristics.py"
SUPPORTED = {"dtmc", "ctmc", "mdp", "ma", "pmc", "pmdp", "pomdp", "smg"}


def pick_file(model, inst):
	"""The local file to build the instance from: a plain JANI file (not an extension sibling) if there is one,
	otherwise an explicit-state UMB file."""
	best = local_files(model, inst)
	return best[0]["file"] if best else None


def run_worker(args, mid, jani, consts, parametric=False):
	cmd = ["python3", "/qvbs/scripts/characteristics_worker.py", "--file", "/qvbs/models/%s/%s" % (mid, jani),
		"--graph-limit", str(args.graph_limit)]
	if consts:
		cmd += ["--constants", consts]
	if parametric:
		cmd += ["--parametric"]
	p, failure = run_in_docker(IMAGE, cmd, {QVBS_ROOT: "/qvbs:ro"}, args.memory, args.timeout)
	if failure:
		return {"ok": False, "error": failure[1]}
	line = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
	try:
		return json.loads(line)
	except ValueError:
		return {"ok": False, "error": "exit code %d: %s" % (p.returncode, (p.stderr or p.stdout).strip()[-300:])}


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--models", default="", help="comma-separated model ids (default: all)")
	ap.add_argument("--instances", default="", help="comma-separated instance ids")
	ap.add_argument("--jobs", type=int, default=4)
	ap.add_argument("--timeout", type=int, default=600, help="seconds per instance")
	ap.add_argument("--memory", default="12g", help="memory limit per container")
	ap.add_argument("--max-states", type=float, default=5e7, help="skip instances known to be larger")
	ap.add_argument("--graph-limit", type=int, default=2000000, help="skip graph analyses above this many states")
	ap.add_argument("--recompute", action="store_true", help="also redo instances that already have computed statistics")
	ap.add_argument("--retry-failed", action="store_true", help="also retry instances listed in characteristics-failures.json")
	ap.add_argument("--dry-run", action="store_true")
	args = ap.parse_args(argv)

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
			if not args.recompute and any(s.get("note") == MARKER for s in inst.get("characteristics", [])):
				continue
			if inst["id"] in failures and not (args.retry_failed or inst["id"] in want_insts):
				skipped_failed += 1
				continue
			jobs.append((mid, inst, pick_file(m, inst), constant_string(m, inst), m["formalism"] in ("pmc", "pmdp")))

	print("%d instances to analyse with %s (%d at a time, %d s each); %d earlier failures skipped (use --retry-failed)"
		% (len(jobs), IMAGE, args.jobs, args.timeout, skipped_failed))
	if args.dry_run:
		for mid, inst, jani, consts, _ in jobs:
			print("  %s: %s %s" % (inst["id"], jani, consts))
		return 0

	lock = threading.Lock()
	done = [0]

	def work(job):
		"""Run one instance and save its result immediately, so an interrupted run loses at most the running instances."""
		mid, inst, jani, consts, parametric = job
		res = run_worker(args, mid, jani, consts, parametric)
		with lock:
			done[0] += 1
			if res.get("ok"):
				stats = res["characteristics"]
				entry = {"tool": "Storm", "version": "stormpy " + res.get("stormpy", "?"), "date": today, "note": MARKER}
				entry.update({k: v for k, v in stats.items() if k not in ("graph-analysis", "spectral-analysis", "mixing-analysis")})
				for key in ("spectral-analysis", "mixing-analysis"):
					if key in stats:
						print("  %s: %s %s" % (inst["id"], key.replace("-", " "), stats[key]), flush=True)
				inst["characteristics"] = [s for s in inst.get("characteristics", []) if s.get("note") != MARKER] + [entry]
				write_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"), models[mid])
				failures.pop(inst["id"], None)
				print("[%d/%d] %s: %s states, %.1f s" % (done[0], len(jobs), inst["id"], stats["states"], res["total-time"]), flush=True)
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
