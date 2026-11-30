"""Convert models whose files are PRISM or PRISM-games into the formats tools read; the PRISM files become originals.

Usage: python qvbs/scripts/convert_prism.py [--models a,b] [--jobs 3] [--memory 8g] [--root QVBS_ROOT]

- Parametric models (pmc, pmdp): each PRISM file becomes a JANI file (storm-conv). Symbolic parameters stay undefined
  JANI constants. Checked with storm-pars on every instance: same model information, and the same solution functions
  for unbounded properties of pMCs.
- POMDPs and stochastic games: each instance becomes an exact UMB file (storm --buildfull --exact --exportbuild),
  checked by reading it back. Instances that cannot be converted are left out and listed in the report.
Needs Docker with movesrwth/stormpy:2.0.0. Models without PRISM files are skipped, so the script can be rerun.
Writes qvbs/convert-prism-report.md.
"""

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile

from qvbs_common import QVBS_ROOT, load_json, write_json, model_ids
import build_catalogue

IMAGE = "movesrwth/stormpy:2.0.0"
PRISM_FORMATS = {"prism": "PRISM", "prism-games": "PRISM-games"}
PARAMETRIC = {"pmc", "pmdp"}


def constants_of(model, inst, kinds):
	kind = {p["name"]: p["kind"] for p in model["parameters"]}
	parts = []
	for k, v in inst["parameters"].items():
		if kind.get(k) in kinds:
			parts.append("%s=%s" % (k, ("true" if v else "false") if isinstance(v, bool) else v))
	return ",".join(parts)


def plan(model):
	"""Conversion jobs (paths relative to the model folder) for one model."""
	files = {f["file"]: f for f in model["files"] if "file" in f}
	jobs = []
	for f in model["files"]:
		if f.get("format") not in PRISM_FORMATS:
			continue
		props = f["property-files"][0]["file"]
		users = [i for i in model["instances"] if f["file"] in i["files"]]
		if model["formalism"] in PARAMETRIC:
			unbounded = [p["name"] for p in model["properties"] if (p.get("query") or {}).get("kind") == "solution-function"]
			jobs.append({"kind": "jani", "src": f["file"], "props": props, "dst": os.path.splitext(f["file"])[0] + ".jani",
				# Solution functions are compared where the instance has one as a reference result (they can be expensive).
				"check": [{"constants": constants_of(model, i, {"open"}), "properties": [r["property"] for r in i.get("reference-results", [])
					if r["property"] in unbounded and isinstance(r["value"], dict) and "function" in r["value"]]} for i in users]
					or [{"constants": "", "properties": []}]})
		else:
			for i in users:
				jobs.append({"kind": "umb", "src": f["file"], "props": props, "dst": i["id"] + ".umb", "instance": i["id"],
					"constants": constants_of(model, i, {"open"}), "choice-labels": model["formalism"] == "pomdp"})
	return jobs, files


def run_jobs(mdir, jobs, memory):
	with tempfile.NamedTemporaryFile("w", suffix=".json", dir=mdir, delete=False) as tf:
		json.dump([dict(j, src="/m/" + j["src"], props="/m/" + j["props"], dst="/m/" + j["dst"]) for j in jobs], tf)
	try:
		cmd = ["docker", "run", "--rm", "--memory", memory, "-v", "%s:/m" % mdir.replace("\\", "/"),
			"-v", "%s:/scripts:ro" % os.path.join(QVBS_ROOT, "scripts").replace("\\", "/"), IMAGE,
			"python3", "/scripts/prism_convert.py", "/m/" + os.path.basename(tf.name)]
		p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
	finally:
		os.remove(tf.name)
	out = {os.path.basename(r["dst"]): r for r in (json.loads(l) for l in p.stdout.splitlines() if l.startswith("{"))}
	for j in jobs:
		out.setdefault(j["dst"], {"ok": False, "error": "no result (container: %s)" % p.stderr.strip()[-300:]})
	return out


def convert_model(root, mid, memory):
	mdir = os.path.join(root, "models", mid)
	path = os.path.join(mdir, "model.json")
	model = load_json(path)
	jobs, files = plan(model)
	if not jobs:
		return mid, []
	results = run_jobs(mdir, jobs, memory)
	notes = []
	new_files, replace = [], {}
	for j in jobs:
		r = results[j["dst"]]
		src = files[j["src"]]
		if not r["ok"]:
			if os.path.exists(os.path.join(mdir, j["dst"])):
				os.remove(os.path.join(mdir, j["dst"]))
			notes.append("`%s` %s: not converted (%s)" % (mid, j.get("instance", j["src"]), r.get("error", "").split("\n")[0]))
			continue
		original = {"language": PRISM_FORMATS[src["format"]], "files": [j["src"]] + [pf["file"] for pf in src["property-files"]]}
		if j["kind"] == "jani":
			jani = load_json(os.path.join(mdir, j["dst"]))
			e = {"file": j["dst"], "format": "jani", "requires": ["jani"] + ["jani:" + x for x in jani.get("features", [])],
				"properties": src["properties"], "original": original,
				"conversion": {"tool": "Storm-conv", "version": r["storm"], "url": "https://www.stormchecker.org",
					"command": "storm-conv --prism %s --prop %s --tojani %s" % (j["src"], j["props"], j["dst"]),
					"inputs": [j["src"], j["props"]], "environment": "Docker image " + IMAGE,
					"note": "Symbolic parameters are undefined JANI constants. Checked with storm-pars on every instance: same model"
						+ (" and the same solution functions." if any(c["properties"] for c in j["check"]) else ".")}}
			if "file-parameter-values" in src:
				e["file-parameter-values"] = src["file-parameter-values"]
			replace[j["src"]] = j["dst"]
		else:
			inst = next(i for i in model["instances"] if i["id"] == j["instance"])
			opts = " --buildchoicelab" if j["choice-labels"] else ""
			e = {"file": j["dst"], "format": "umb", "requires": ["umb"], "properties": src["properties"],
				"property-files": src["property-files"], "file-parameter-values": dict(inst["parameters"]), "original": original,
				"conversion": {"tool": "Storm", "version": r["storm"], "url": "https://www.stormchecker.org",
					"command": "storm --prism %s --prop %s --buildfull --exact --exportbuild %s%s%s" % (
						j["src"], j["props"], j["dst"], " --constants " + j["constants"] if j["constants"] else "", opts),
					"inputs": [j["src"], j["props"]], "environment": "Docker image " + IMAGE,
					"check": "storm --explicit-umb %s --exact%s" % (j["dst"], opts),
					"note": "Exact (rational) values. Checked by reading the UMB file back: same model information."}}
			replace[(j["instance"], j["src"])] = j["dst"]
		new_files.append(e)
		notes.append("`%s` %s → %s: %s states" % (mid, j.get("instance", j["src"]), j["dst"], format(r["states"], ",") if r.get("states") else "?"))
	model["files"] = [f for f in model["files"] if f.get("format") not in PRISM_FORMATS] + new_files
	kept = []
	for inst in model["instances"]:
		inst["files"] = [replace.get(k, replace.get((inst["id"], k), k)) for k in inst["files"]]
		if any(k in files and files[k].get("format") in PRISM_FORMATS for k in inst["files"]):
			continue  # its conversion failed: no file tools can read
		kept.append(inst)
	model["instances"] = kept
	if model["formalism"] not in PARAMETRIC:
		for p in model["parameters"]:
			p["kind"] = "file"  # every UMB file fixes all parameters
	used = {k for i in kept for k in i["files"]}
	model["files"] = [f for f in model["files"] if f.get("file") in used or f["format"] == "jani"]
	if not kept:
		notes.append("`%s`: no instance could be converted; the model must be removed or fixed by hand" % mid)
	write_json(path, model)
	return mid, notes


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--models", default="")
	ap.add_argument("--jobs", type=int, default=3)
	ap.add_argument("--memory", default="8g")
	ap.add_argument("--root", default=QVBS_ROOT)
	args = ap.parse_args(argv)
	mids = [m for m in (args.models.split(",") if args.models else model_ids(args.root)) if m]
	todo = [m for m in mids if any(f.get("format") in PRISM_FORMATS for f in load_json(os.path.join(args.root, "models", m, "model.json"))["files"])]
	report = []
	with concurrent.futures.ThreadPoolExecutor(args.jobs) as ex:
		for mid, notes in ex.map(lambda m: convert_model(args.root, m, args.memory), todo):
			print("\n".join(notes), flush=True)
			report += notes
	if todo:
		path = os.path.join(args.root, "convert-prism-report.md")
		old = open(path, encoding="utf-8").read().split("\n## Conversions\n")[-1].strip().splitlines() if os.path.exists(path) else []
		old = [x for x in old if not any(x.startswith("- `%s`" % m) for m in todo)]  # this run replaces the lines of its models
		with open(path, "w", encoding="utf-8", newline="\n") as f:
			f.write("# PRISM conversion report\n\nGenerated by `scripts/convert_prism.py`. PRISM and PRISM-games files are kept as originals.\n\n## Conversions\n\n"
				+ "\n".join(sorted(set(old + ["- " + n for n in report]))) + "\n")
		build_catalogue.main(["--root", args.root])


if __name__ == "__main__":
	main()
