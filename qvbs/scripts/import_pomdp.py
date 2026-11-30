"""Import the POMDP benchmarks of QComp 2023 (https://doi.org/10.5281/zenodo.8215346, CC-BY 4.0).

Usage: python qvbs/scripts/import_pomdp.py --package DIR [--force]

DIR is the unpacked pomdp_qcomp23.zip (folders models/ and logs/). Nothing is downloaded. The models stay in PRISM
(the canonical format for POMDPs). Reference results are sound bounds [lower, upper]: computed with storm-pomdp 2.0.0
(belief exploration, Docker image movesrwth/stormpy:2.0.0), plus the tightest bounds found in the package's logs.
Writes qvbs/import-pomdp-report.md.
"""

import argparse
import datetime
import glob
import os
import re
import shutil
import subprocess
import sys

from qvbs_common import QVBS_ROOT, load_json, write_json
import convert_prism

IMAGE = "movesrwth/stormpy:2.0.0"
DOI = "https://doi.org/10.5281/zenodo.8215346"
COLLECTION = "https://github.com/moves-rwth/pomdp-collection"
GROUP = {"id": "suite:qcomp-2023-pomdp", "kind": "suite", "name": "QComp 2023 POMDPs",
	"description": "POMDP benchmarks of the QComp 2023 POMDP category, from the POMDP collection.", "url": DOI}
LITTMAN = [{"name": "Michael L. Littman"}, {"name": "Anthony R. Cassandra"}, {"name": "Leslie Pack Kaelbling"}]
COLLECTORS = [{"name": "Alexander Bork"}]
# id -> (model file, property, constants, name, description, authors, extra groups, log folder name)
MODELS = {
	"grid-pomdp": ("prism/grid/4x4grid-sl.prism", 'Rmin=? [ F "goal" ]', {"sl": 0.3}, "4x4 Grid (POMDP)",
		"The 4x4 grid POMDP of Littman, Cassandra and Kaelbling [1]: only the target in the south-east corner is observable, and moves slip with probability `sl´. Minimise the expected number of steps to the goal.",
		LITTMAN, ["domain:planning"], "grid"),
	"grid-avoid-pomdp": ("paynt/paynt_grid_avoid_sl/sketch.templ", 'Pmax=? [ !"bad" U "goal" ]', {}, "Grid with Obstacles (POMDP)",
		"A 4x4 grid POMDP [1] with an obstacle to avoid; moves slip with probability 0.1. Maximise the probability of reaching the goal without hitting the obstacle.",
		LITTMAN, ["domain:planning"], "grid_avoid"),
	"refuel-pomdp": ("storm/refuel/refuel.prism", 'Pmax=? [ "notbad" U "goal" ]', {"N": 10}, "Refuel (POMDP)",
		"A rover on an `N´x`N´ grid with limited fuel that can refuel at stations; only the start and the fuel level are observable. Maximise the probability of reaching the goal without hitting an obstacle.",
		COLLECTORS, ["domain:planning", "family:refuel"], "refuel"),
}


def storm_pomdp(model_dir, model_file, prop, constants):
	cmd = ["docker", "run", "--rm", "--memory", "6g", "-v", "%s:/m:ro" % model_dir.replace("\\", "/"), IMAGE, "timeout", "600",
		"storm-pomdp", "--prism", "/m/" + model_file, "--prop", prop, "--belief-exploration", "both"]
	if constants:
		cmd += ["--constants", ",".join("%s=%s" % kv for kv in constants.items())]
	out = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1")).stdout
	m = re.search(r"Result: \[([^,]+), ([^\]]+)\]", out)
	return (float(m.group(1)), float(m.group(2))) if m else None, " ".join(cmd[cmd.index("storm-pomdp"):]).replace("/m/", "")


def best_logged_bounds(logs, key, minimise):
	"""The tightest bounds in the package's logs for this model: (lower, upper, tool, note) or None.
	PRISM logs give intervals; Storm logs give one side per run ('Result: ≤ x' or '≥ x'), combined here."""
	lows, highs = [], []
	for path in glob.glob(os.path.join(logs, "*", "*")):
		base = os.path.basename(path).lower()
		if not (base.startswith(key + "-") or base.startswith(key + "_") or "/models/%s/" % key in open(path, encoding="utf-8", errors="replace").read(2000)):
			continue
		with open(path, encoding="utf-8", errors="replace") as f:
			text = f.read()
		tool = "PRISM" if "Command line: prism" in text else "Storm" if "storm" in text.lower() else "?"
		for lo, hi in re.findall(r"Result bounds: \[([^,]+),([^\]]+)\]", text):
			lows.append((float(lo), tool)); highs.append((float(hi), tool))
		for side, v in re.findall(r"Result: ([≤≥]) ([0-9.eE+-]+)", text):
			(highs if side == "≤" else lows).append((float(v), tool))
	if not lows or not highs:
		return None
	lo, hi = max(lows), min(highs)
	tools = sorted({lo[1], hi[1]})
	return lo[0], hi[0], "/".join(tools), "best lower bound by %s, best upper bound by %s" % (lo[1], hi[1])


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--package", required=True)
	ap.add_argument("--force", action="store_true")
	args = ap.parse_args(argv)
	today = datetime.date.today().isoformat()
	notes = []
	gpath = os.path.join(QVBS_ROOT, "groups.json")
	groups = load_json(gpath)
	if GROUP["id"] not in {g["id"] for g in groups["groups"]}:
		groups["groups"].append(GROUP)
		write_json(gpath, groups)
	for mid, (src, prop, consts, name, descr, authors, extra, logkey) in MODELS.items():
		mdir = os.path.join(QVBS_ROOT, "models", mid)
		if os.path.exists(mdir):
			if not args.force:
				sys.exit("qvbs/models/%s exists; pass --force" % mid)
			shutil.rmtree(mdir)
		os.makedirs(mdir)
		mfile, pfile = mid + ".prism", mid + ".props"
		shutil.copy2(os.path.join(args.package, "models", src), os.path.join(mdir, mfile))
		with open(os.path.join(mdir, pfile), "w", encoding="utf-8", newline="\n") as f:
			f.write('"goal": %s;\n' % prop)
		iid = mid + ("." + "-".join(str(v) for v in consts.values()) if consts else "")
		inst = {"id": iid, "parameters": consts, "files": [mfile], "reference-results": []}
		bounds, cmd = storm_pomdp(mdir, mfile, prop, consts)
		if bounds:
			inst["reference-results"].append({"property": "goal", "value": {"lower": bounds[0], "upper": bounds[1]}, "method": "interval-float",
				"tool": {"name": "Storm", "version": "2.0.0", "variant": ["storm-pomdp", "belief-exploration"], "command": cmd}, "date": today,
				"note": "Sound bounds from storm-pomdp's belief exploration (under- and over-approximation)."})
		logged = best_logged_bounds(os.path.join(args.package, "logs"), logkey, prop.startswith("Rmin"))
		if logged:
			inst["reference-results"].append({"property": "goal", "value": {"lower": logged[0], "upper": logged[1]}, "method": "interval-float",
				"tool": {"name": logged[2]}, "date": "2023-08-04",
				"note": "Tightest sound bounds in the QComp 2023 POMDP logs (%s): %s." % (DOI, logged[3])})
		if not inst["reference-results"]:
			del inst["reference-results"]
		model = {
			"qvbs-schema": "model/2", "id": mid, "name": name, "formalism": "pomdp", "version": 1, "date": today,
			"version-history": [{"version": 1, "date": today, "notes": "Imported from the QComp 2023 POMDP category."}],
			"authors": authors, "submitter": COLLECTORS[0], "source": COLLECTION, "description": descr + " From the POMDP collection [0].",
			"references": ["Littman, Cassandra and Kaelbling: Learning policies for partially observable environments: Scaling up. Technical Report CS, Brown University"] if authors is LITTMAN else [],
			"original": {"language": "PRISM"},
			"groups": sorted({"suite:qcomp-2023-pomdp", "language:prism"} | set(extra)), "license": "CC-BY-4.0",
			"parameters": [{"name": k, "kind": "open", "type": "probability" if isinstance(v, float) else "positive integer",
				"description": "Slip probability" if k == "sl" else "Grid size"} for k, v in consts.items()],
			"properties": [{"name": "goal", "type": "prob-reach" if prop.startswith("P") else "exp-steps", "description": prop}],
			"files": [{"file": mfile, "format": "prism", "requires": ["prism"], "properties": ["goal"], "property-files": [{"file": pfile, "language": "prism"}],
				"note": "PRISM POMDP (with an observables block)."}],
			"instances": [inst],
		}
		write_json(os.path.join(mdir, "model.json"), model)
		notes.append("`%s`: Storm %s, logs %s" % (iid, bounds, logged[:2] if logged else None))
		print(notes[-1], flush=True)
	with open(os.path.join(QVBS_ROOT, "import-pomdp-report.md"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(["# POMDP import report", "", "Generated by `scripts/import_pomdp.py` from %s." % DOI, ""] + ["- " + n for n in notes]
			+ ["", "The full POMDP collection (%s) has no license yet, so only the QComp 2023 models (CC-BY 4.0) were imported." % COLLECTION,
				"`refuel-pomdp`: authors set to the package's creator; to be completed."]) + "\n")
	# Tools read UMB: export each instance (the PRISM files stay as the originals).
	convert_prism.main(["--models", ",".join(MODELS)])


if __name__ == "__main__":
	main()
