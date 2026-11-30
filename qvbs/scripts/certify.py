"""Give reference results the Platinum medal with certificates checked by a formally verified checker.

Usage: python qvbs/scripts/certify.py [--models a,b] [--instances x,y] [--properties p,q] [--jobs 2]
                                      [--timeout 900] [--memory 16g] [--max-states 5e7]
                                      [--methods "ex-pi;fp-roundii 0"] [--keep-certificates DIR]
                                      [--recompute] [--retry-failed] [--dry-run]

For every selected instance and property in scope (unbounded reachability probabilities, also P[a U b], and expected
rewards until reaching a target, on DTMCs and MDPs with a local JANI file, or a UMB file and a PRISM property file), runs scripts/cert_worker.py in the Docker image qvbs-cert:1:
Storm 2.0.0 computes the value with --exact --certificate, and the formally verified checker Cert (TACAS 2025,
see cert-checker/README.md) checks the certificate against the model Storm built. The methods are tried in order
until one gives a valid certificate: exact policy iteration (exact value) first, then rounded interval iteration
(an interval of relative width 1e-6).

A valid certificate adds a reference result with a 'certificate' whose checker is verified, which gives Platinum.
Each result is saved as soon as it is computed; certified properties and earlier failures (certify-failures.json)
are skipped on the next run, so the script can be interrupted and run again. Certified values that contradict
an existing reference result are listed in certify-report.md. At the end catalogue.json is rebuilt.

The certificates are deleted after checking unless --keep-certificates is given; they can be large (one value
and rank per state). Build the image once with
  docker build -t qvbs-cert:1 -f qvbs/scripts/Dockerfile.cert qvbs/scripts
"""

import argparse
import collections
import concurrent.futures
import datetime
import gzip
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
from fractions import Fraction

from qvbs_common import QVBS_ROOT, load_json, write_json, model_ids, value_as_fraction, value_as_float
from compute_characteristics import constant_string, known_states
import build_catalogue

IMAGE = "qvbs-cert:1"  # movesrwth/stormpy:2.0.0 + the verified checker, see Dockerfile.cert
MARKER = "certify.py"
FORMALISMS = {"dtmc", "mdp"}
PROPERTY_TYPES = {"prob-reach", "exp-reward", "exp-steps", "exp-time"}
CHECKER = {"name": "Cert (reachcert)", "version": "TACAS 2025 artifact", "url": "https://doi.org/10.5281/zenodo.14626585", "verified": True}
FAILURES = os.path.join(QVBS_ROOT, "certify-failures.json")
REPORT = os.path.join(QVBS_ROOT, "certify-report.md")


def model_args(model, inst, prop):
	"""Worker arguments for a local file of the instance that contains the property: a plain JANI file if possible,
	otherwise a UMB file with a PRISM property file. None if there is no such file."""
	files = {f.get("file"): f for f in model["files"] if "file" in f}
	cands = [files[k] for k in inst["files"] if k in files and prop in files[k]["properties"]]
	jani = sorted((f for f in cands if f["format"] == "jani"), key=lambda f: ("derived-from" in f, len(f["requires"])))
	if jani:
		return ["--jani", jani[0]["file"]]
	for f in cands:
		props = [p["file"] for p in f.get("property-files", []) if p["language"] == "prism"]
		if f["format"] == "umb" and props:
			return ["--umb", f["file"], "--prop-file", props[0]]
	return None


def run_job(args, mid, margs, prop, consts, workdir):
	"""Tries the methods in order. Returns the worker result of the first valid one, or of the last attempt."""
	attempts = []
	for method in args.methods:
		out = os.path.join(workdir, method.split()[0])
		os.makedirs(out, exist_ok=True)
		cmd = ["docker", "run", "--rm", "--memory", args.memory,
			"-v", "%s:/qvbs:ro" % QVBS_ROOT.replace("\\", "/"), "-v", "%s:/out" % out.replace("\\", "/"), IMAGE,
			"timeout", str(args.timeout), "python3", "/qvbs/scripts/cert_worker.py",
			"--property", prop, "--method", method, "--out", "/out"]
		cmd += [a if a.startswith("--") else "/qvbs/models/%s/%s" % (mid, a) for a in margs]
		if consts:
			cmd += ["--constants", consts]
		try:
			p = subprocess.run(cmd, capture_output=True, text=True, timeout=args.timeout + 120, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
			lines = [l for l in p.stdout.splitlines() if l.startswith("RESULT ")]
			if lines:
				res = json.loads(lines[-1][7:])
			elif p.returncode == 124:
				res = {"status": "timeout", "detail": "after %d s" % args.timeout}
			elif p.returncode in (137, 9, -9):
				res = {"status": "memory", "detail": "killed, probably out of memory (limit %s)" % args.memory}
			else:
				res = {"status": "error", "detail": "exit code %d: %s" % (p.returncode, (p.stderr or p.stdout).strip()[-300:])}
		except subprocess.TimeoutExpired:
			res = {"status": "timeout", "detail": "after %d s" % args.timeout}
		res["method"], res["dir"] = method, out
		attempts.append(res)
		if res["status"] in ("valid", "unsupported"):
			break
	best = attempts[-1]
	best["attempts"] = ["%s: %s" % (a["method"], a["status"] + (" (%s)" % a["detail"] if a.get("detail") else "")) for a in attempts]
	return best


def round_float(x, down):
	f = float(x)
	if down and Fraction(f) > x:
		f = math.nextafter(f, -math.inf)
	if not down and Fraction(f) < x:
		f = math.nextafter(f, math.inf)
	return f


def certified_value(lower, upper):
	"""The reference value for certified bounds: exact if they coincide, otherwise an interval rounded outward."""
	if lower == "inf" and upper == "inf":
		return "∞"
	if upper == "inf":
		return None  # an interval with an infinite upper bound cannot be stored
	lo, hi = Fraction(lower), Fraction(upper)
	if lo == hi:
		return lo.numerator if lo.denominator == 1 else {"num": str(lo.numerator), "den": str(lo.denominator), "approx": float(lo)}
	return {"lower": round_float(lo, True), "upper": round_float(hi, False)}


def contradicts(cert_lower, cert_upper, other):
	"""Whether an existing reference value lies outside the certified bounds (with a relative 1e-6 margin for floats)."""
	if other == "∞" or cert_upper == "inf":
		return (other == "∞") != (cert_upper == "inf" and cert_lower == "inf")
	lo, hi = Fraction(cert_lower), Fraction(cert_upper)
	exact = value_as_fraction(other)
	if exact is not None:
		return not lo <= exact <= hi
	if isinstance(other, dict) and "lower" in other:
		return other["upper"] < float(lo) * (1 - 1e-6) - 1e-12 or other["lower"] > float(hi) * (1 + 1e-6) + 1e-12
	v = value_as_float(other)
	if v is None or isinstance(other, bool):
		return False
	return not float(lo) - abs(v) * 1e-6 - 1e-12 <= v <= float(hi) + abs(v) * 1e-6 + 1e-12


def keep_certificate(args, res, iid, prop):
	target = os.path.join(args.keep_certificates, "%s.%s" % (iid, prop))
	os.makedirs(target, exist_ok=True)
	for name in ("model.cem", "certificate.txt", "certificate.json"):
		src = os.path.join(res["dir"], name)
		if os.path.exists(src):
			with open(src, "rb") as s, gzip.open(os.path.join(target, name + ".gz"), "wb") as d:
				shutil.copyfileobj(s, d)


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--models", default="", help="comma-separated model ids (default: all)")
	ap.add_argument("--instances", default="", help="comma-separated instance ids")
	ap.add_argument("--properties", default="", help="comma-separated property names")
	ap.add_argument("--jobs", type=int, default=2)
	ap.add_argument("--timeout", type=int, default=900, help="seconds per method and property")
	ap.add_argument("--memory", default="16g", help="memory limit per container")
	ap.add_argument("--max-states", type=float, default=5e7, help="skip instances known to be larger")
	ap.add_argument("--methods", default="ex-pi;fp-roundii 0", help="certificate methods to try in order, separated by ';'")
	ap.add_argument("--keep-certificates", default="", help="directory to keep the (gzipped) model and certificate files in")
	ap.add_argument("--workdir", default="", help="directory for temporary files (default: a new temporary directory)")
	ap.add_argument("--recompute", action="store_true", help="also redo properties that already have a certified result")
	ap.add_argument("--retry-failed", action="store_true", help="also retry properties listed in certify-failures.json")
	ap.add_argument("--dry-run", action="store_true")
	args = ap.parse_args(argv)
	args.methods = [m.strip() for m in args.methods.split(";") if m.strip()]

	want = {k: set(filter(None, getattr(args, k).split(","))) for k in ("models", "instances", "properties")}
	today = datetime.date.today().isoformat()
	failures = load_json(FAILURES) if os.path.exists(FAILURES) else {}
	models, jobs, skipped = {}, [], collections.Counter()
	for mid in model_ids(QVBS_ROOT):
		if want["models"] and mid not in want["models"]:
			continue
		m = load_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"))
		if m["formalism"] not in FORMALISMS:
			continue
		models[mid] = m
		ptype = {p["name"]: p["type"] for p in m["properties"]}
		for inst in m["instances"]:
			if want["instances"] and inst["id"] not in want["instances"]:
				continue
			ks = known_states(inst)
			for prop in sorted({r["property"] for r in inst.get("reference-results", [])}):
				if ptype.get(prop) not in PROPERTY_TYPES or (want["properties"] and prop not in want["properties"]):
					continue
				key = "%s:%s" % (inst["id"], prop)
				if ks is not None and ks > args.max_states:
					skipped["larger than %g states" % args.max_states] += 1
				elif not args.recompute and any(r.get("note", "").startswith(MARKER) for r in inst["reference-results"] if r["property"] == prop):
					skipped["already certified"] += 1
				elif key in failures and not (args.retry_failed or inst["id"] in want["instances"]):
					skipped["failed before (use --retry-failed)"] += 1
				elif not model_args(m, inst, prop):
					skipped["no local JANI or UMB file"] += 1
				else:
					jobs.append((mid, inst, prop, model_args(m, inst, prop), constant_string(m, inst)))
	print("%d properties to certify with %s (%d at a time, %d s per method); skipped: %s"
		% (len(jobs), IMAGE, args.jobs, args.timeout, dict(skipped) or "none"), flush=True)
	if args.dry_run:
		for mid, inst, prop, margs, consts in jobs:
			print("  %s %s: %s %s" % (inst["id"], prop, " ".join(margs), consts))
		return 0

	workroot = args.workdir or tempfile.mkdtemp(prefix="qvbs-certify-")
	lock, done = threading.Lock(), [0]

	def work(job):
		mid, inst, prop, margs, consts = job
		key = "%s:%s" % (inst["id"], prop)
		wd = os.path.join(workroot, key.replace(":", "."))
		res = run_job(args, mid, margs, prop, consts, wd)
		value = certified_value(res["lower"], res["upper"]) if res["status"] == "valid" else None
		if res["status"] == "valid" and value is None:
			res.update(status="unsupported", detail="certified upper bound is infinite")
		if res["status"] == "valid" and args.keep_certificates:
			keep_certificate(args, res, inst["id"], prop)
		shutil.rmtree(wd, ignore_errors=True)
		with lock:
			done[0] += 1
			if res["status"] == "valid":
				method = res["method"].split()[0]
				interval = isinstance(value, dict) and "lower" in value
				entry = {"property": prop, "value": value, "method": "interval-float" if interval else "exact"}
				if interval:
					entry["precision"] = {"relative": 1e-6}
				entry["tool"] = {"name": "Storm", "version": res.get("storm-version") or "2.0.0",
					"variant": ["exact", "certificate", method, "topological"],
					"command": res["command"].replace("/qvbs/models/%s/" % mid, "").replace("/out/", "")}
				entry["date"] = today
				entry["certificate"] = {"format": "reachcert", "checker": dict(CHECKER)}
				entry["note"] = "%s: certificate for the model Storm built (%d states, %d choices), checked in %.1f s; certified bounds %s, %s" % (
					MARKER, res["states"], res["choices"], res.get("check-time", 0), res["lower"], res["upper"])
				others = [r for r in inst["reference-results"] if r["property"] == prop and not r.get("note", "").startswith(MARKER)]
				conflicts = [r for r in others if contradicts(res["lower"], res["upper"], r["value"])]
				inst["reference-results"] = [r for r in inst["reference-results"] if not (r["property"] == prop and r.get("note", "").startswith(MARKER))] + [entry]
				write_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"), models[mid])
				failures.pop(key, None)
				if conflicts:
					failures[key] = {"status": "contradiction", "detail": "certified [%s, %s] but other reference value(s) %s" % (
						res["lower"], res["upper"], ", ".join(json.dumps(r["value"])[:60] for r in conflicts)), "date": today}
				print("[%d/%d] %s %s: %s with %s (%d states)%s" % (done[0], len(jobs), inst["id"], prop, json.dumps(value)[:60],
					method, res["states"], "  CONTRADICTS " + failures[key]["detail"] if conflicts else ""), flush=True)
			else:
				failures[key] = {"status": res["status"], "detail": "; ".join(res["attempts"])[:500], "timeout": args.timeout,
					"memory": args.memory, "date": today}
				print("[%d/%d] %s %s: %s" % (done[0], len(jobs), inst["id"], prop, failures[key]["detail"]), flush=True)
			write_json(FAILURES, dict(sorted(failures.items())))
		return res

	with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
		list(ex.map(work, jobs))
	if not args.workdir:
		shutil.rmtree(workroot, ignore_errors=True)
	write_report(failures)
	build_catalogue.main([])
	print("done; see certify-report.md")
	return 0


def write_report(failures):
	"""Summarise the current state of all models (not just this run)."""
	certified, by_method = [], collections.Counter()
	in_scope = 0
	for mid in model_ids(QVBS_ROOT):
		m = load_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"))
		if m["formalism"] not in FORMALISMS:
			continue
		ptype = {p["name"]: p["type"] for p in m["properties"]}
		for inst in m["instances"]:
			props = {r["property"] for r in inst.get("reference-results", []) if ptype.get(r["property"]) in PROPERTY_TYPES}
			in_scope += len(props)
			for r in inst.get("reference-results", []):
				if r.get("note", "").startswith(MARKER):
					certified.append((inst["id"], r))
					by_method[r["tool"]["variant"][2]] += 1
	contradictions = {k: v for k, v in failures.items() if v["status"] == "contradiction"}
	failed = collections.defaultdict(list)
	for k, v in failures.items():
		if v["status"] != "contradiction":
			failed[v["status"]].append((k, v))
	lines = ["# Certification report", "",
		"Generated by `scripts/certify.py`. Certificates from Storm 2.0.0 (`--exact --certificate`), checked by the formally verified checker of Chatterjee et al. (TACAS 2025), see `scripts/cert-checker/README.md`.", "",
		"%d of %d instance properties in scope are certified (Platinum): %s." % (len(certified), in_scope,
			", ".join("%d with %s" % (n, m) for m, n in sorted(by_method.items())) or "none"),
		"In scope: unbounded reachability probabilities (also `P[a U b]`) and expected rewards until reaching a target, on DTMCs and MDPs given as JANI, or as UMB with a PRISM property file."]
	lines += ["", "## Contradictions with other reference results (%d)" % len(contradictions), ""]
	lines += ["- `%s`: %s" % (k, v["detail"]) for k, v in sorted(contradictions.items())] or ["None."]
	titles = {"invalid": "Certificate rejected by the checker", "error": "Errors", "unsupported": "Not supported",
		"timeout": "Timeouts", "memory": "Out of memory"}
	for status in ("invalid", "error", "unsupported", "timeout", "memory"):
		items = sorted(failed.get(status, []))
		if items:
			lines += ["", "## %s (%d)" % (titles[status], len(items)), ""]
			lines += ["- `%s`: %s" % (k, v["detail"]) for k, v in items]
	lines += ["", "## Certified (%d)" % len(certified), ""]
	lines += ["- `%s` %s: %s (%s)" % (iid, r["property"], json.dumps(r["value"])[:80], r["tool"]["variant"][2]) for iid, r in sorted(certified, key=lambda x: (x[0], x[1]["property"]))]
	with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
	main()
