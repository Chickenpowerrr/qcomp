"""Import the parametric Markov model benchmark collection (https://github.com/sjunges/parametric-Markov-models,
archived at https://doi.org/10.5281/zenodo.10646479, CC-BY 4.0; QComp 2023 parametric category).

Usage: python qvbs/scripts/import_param.py --collection DIR [--force]

DIR is the unpacked collection (folders pmc/ and pmdp/). Nothing is downloaded. The benchmark queries are those of
the collection's benchmark-runner.py: solution functions and feasibility (gradient descent) for pMCs, feasibility
(parameter lifting) and verification for pMDPs. Models stay in PRISM (the canonical format for parametric models);
undefined probabilities become 'symbolic' parameters. Reference results are computed with storm-pars 2.0.0 (Docker
image movesrwth/stormpy:2.0.0) using the runner's options. Writes qvbs/import-param-report.md.
"""

import argparse
import collections
import datetime
import os
import re
import shutil
import subprocess
import sys
from fractions import Fraction

from qvbs_common import QVBS_ROOT, load_json, write_json, instance_id
import convert_prism
import migrate_v1

IMAGE = "movesrwth/stormpy:2.0.0"
SOURCE = "https://github.com/sjunges/parametric-Markov-models"
DOI = "https://doi.org/10.5281/zenodo.10646479"
MAINTAINER = {"name": "Sebastian Junges"}
GROUP = {"id": "suite:parametric-markov-models", "kind": "suite", "name": "Parametric Markov models",
	"description": "The parametric Markov model benchmark collection of the QComp 2023 parametric category.", "url": SOURCE}

# folder -> (QVBS id, original QVBS model or None, name for new models, domain for new models)
FAMILIES = {
	"pmc/brp": ("brp-param", "brp", None, None), "pmc/crowds": ("crowds-param", "crowds", None, None),
	"pmc/egl": ("egl-param", "egl", None, None), "pmc/herman": ("herman-param", "herman", None, None),
	"pmc/nand": ("nand-param", "nand", None, None), "pmc/zeroconf": ("zeroconf-param", None, "IPv4 Zeroconf Protocol (Parametric)", "domain:protocol"),
	"pmdp/consensus": ("consensus-param", "consensus", None, None), "pmdp/csma": ("csma-param", "csma", None, None),
	"pmdp/hotelroom": ("hotel-room", None, "Hotel Room", "domain:planning"),
	"pmdp/routing": ("routing", None, "Routing", "domain:protocol"),
}
# (folder, model file, property, constants, query kind, storm-pars options) from benchmark-runner.py
GD = ["--mode", "feasibility", "--feasibility:method", "gd"]
PLA = ["--mode", "feasibility", "--feasibility:method", "pla"]
BENCHMARKS = [
	("pmc/brp", "brp.pm", 'P=? [F "target"]', {"N": 16, "MAX": 2}, "solution-function", ["--mode", "solutionfunction"]),
	("pmc/crowds", "crowds.pm", "P=? [F observe0>1 ]", {"CrowdSize": 3, "TotalRuns": 3}, "solution-function", ["--mode", "solutionfunction"]),
	("pmc/egl", "egl.pm", 'R{"messages_A_needs"}=? [ F phase=4 ]', {"N": 2, "L": 2}, "solution-function", ["--mode", "solutionfunction"]),
	("pmc/herman", "herman3.pm", 'R=? [F "stable" ]', {}, "solution-function", ["--mode", "solutionfunction"]),
	("pmc/nand", "nand.pm", 'P=? [F "target" ]', {"N": 5, "K": 5}, "solution-function", ["--mode", "solutionfunction"]),
	("pmc/zeroconf", "zeroconf.pm", "P=? [F s=n+1 ]", {"n": 10}, "solution-function", ["--mode", "solutionfunction"]),
	("pmc/brp", "brp.pm", 'P<=0.01 [F "target"]', {"N": 32, "MAX": 5}, "feasibility", GD),
	("pmc/crowds", "crowds.pm", "P>0.9 [F observe0>1 ]", {"CrowdSize": 5, "TotalRuns": 5}, "feasibility", GD),
	("pmc/egl", "egl.pm", 'R{"messages_A_needs"}<=1.6 [ F phase=4 ]', {"N": 4, "L": 4}, "feasibility", GD),
	("pmc/herman", "herman7.pm", 'R<=10 [F "stable" ]', {}, "feasibility", GD),
	("pmc/nand", "nand.pm", 'P<=0.03 [F "target" ]', {"N": 5, "K": 5}, "feasibility", GD),
	("pmc/zeroconf", "zeroconf.pm", "P>=0.9 [F s=n+1 ]", {"n": 100}, "feasibility", GD),
	("pmdp/consensus", "consensus2.nm", 'R{"steps"}min=? [ F "finished" ]', {"K": 2}, "feasibility", PLA + ["--direction", "min", "--guarantee", "0.01", "rel", "--regionbound", "0.03"]),
	("pmdp/csma", "csma2-2.nm", 'R{"time"}min=? [ F "all_delivered" ]', {}, "feasibility", PLA + ["--direction", "max", "--guarantee", "0.1", "rel", "--regionbound", "0.03"]),
	("pmdp/routing", "routing.nm", 'Rmin>=0.3 [F "done"]', {"N": 2, "Z": 2, "M": 2}, "feasibility", PLA + ["--regionbound", "0.03"]),
	("pmdp/hotelroom", "room.nm", 'Rmin=? [F "done"]', {"N": 5}, "feasibility", PLA + ["--direction", "min", "--guarantee", "0.01", "rel", "--regionbound", "0.03"]),
	("pmdp/routing", "routing.nm", 'Rmin>=0.3 [F "done"]', {"N": 2, "Z": 2, "M": 2}, "verification", ["--mode", "verification", "--regionbound", "0.03"]),
	("pmdp/routing", "routing.nm", 'Rmin<=0.2 [F "done"]', {"N": 8, "Z": 4, "M": 4}, "verification", ["--mode", "verification", "--regionbound", "0.03"]),
	("pmdp/hotelroom", "room.nm", 'Rmin=? [F "done"]', {"N": 20}, "verification", ["--mode", "verification", "--regionbound", "0.03"]),
]
FILE_PARAM = {"herman": "N", "consensus": "N", "csma": "N"}


def read(path):
	with open(path, encoding="utf-8", errors="replace") as f:
		return f.read()


def undefined_constants(text):
	return [(t or "int", n) for t, n in re.findall(r"^\s*const\s+(int|double|bool|float)?\s*([A-Za-z_]\w*)\s*;", text, re.M)]


def readme(folder):
	path = os.path.join(folder, "README.md")
	if not os.path.exists(path):
		return "", []
	lines = read(path).splitlines()
	body = [l for l in lines[2:] if l.strip() and not l.startswith(("-", "Source", "["))]
	refs = [re.sub(r"^\[\d+\]\s*", "", l).strip() for l in lines if re.match(r"^\[\d+\]", l.strip())]
	return " ".join(body).strip(), refs


def prop_type(prop):
	return "prob-reach" if prop.lstrip().startswith("P") else "exp-reward"


def threshold(prop):
	m = re.match(r"\s*[PR](?:\{[^}]*\})?(?:min|max)?\s*(<=|>=|<|>)\s*([0-9.]+)", prop)
	return "%s %s" % (m.group(1), m.group(2)) if m else None


def run_storm_pars(folder, model_file, props_file, prop_name, constants, options):
	cmd = ["docker", "run", "--rm", "--memory", "6g", "-v", "%s:/m:ro" % folder.replace("\\", "/"), IMAGE, "timeout", "300",
		"storm-pars"] + options + ["--prism", "/m/" + model_file, "--prop", "/m/" + props_file, prop_name]
	if constants:
		cmd += ["--constants", ",".join("%s=%s" % kv for kv in constants.items())]
	p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
	return p.stdout, " ".join(c if " " not in c else "'%s'" % c for c in cmd[cmd.index("storm-pars"):]).replace("/m/", "")


def parse_result(out, kind, thr):
	"""(value, witness, method, note) from storm-pars output, or None."""
	if kind == "solution-function":
		m = re.search(r"Result \(initial states\): (.+)", out)
		return ({"function": m.group(1).strip()}, None, "exact", "Solution function computed by storm-pars") if m else None
	if kind == "verification":
		if "satisfied by all parameter instantiations" in out:
			return (True, None, "interval-float", "storm-pars parameter lifting: satisfied in the whole region")
		if re.search(r"violated|not satisfied", out, re.I):
			return (False, None, "interval-float", "storm-pars parameter lifting: not satisfied in the whole region")
		return None
	m = re.search(r"Result at initial state: (\S+) \(\s*approx\. ([^)]+)\) at \[([^\]]*)\]", out)
	if not m:
		return None
	witness = {}
	for part in m.group(3).split(","):
		k, v = part.strip().split("=")
		witness[k] = float(Fraction(v))
	approx = float(m.group(2))
	if thr:
		op, bound = thr.split()
		ok = {"<=": approx <= float(bound), "<": approx < float(bound), ">=": approx >= float(bound), ">": approx > float(bound)}[op]
		return (ok, witness, "iterative-unsound", "storm-pars feasibility: value %s at the witness" % m.group(2))
	f = Fraction(m.group(1))
	value = {"num": str(f.numerator), "den": str(f.denominator), "approx": float(f)} if f.denominator != 1 else int(f)
	return (value, witness, "interval-float", "storm-pars feasibility (parameter lifting): optimum within the requested guarantee, attained at the witness")


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--collection", required=True)
	ap.add_argument("--force", action="store_true")
	args = ap.parse_args(argv)
	col = args.collection
	today = datetime.date.today().isoformat()
	report = migrate_v1.Report()

	gpath = os.path.join(QVBS_ROOT, "groups.json")
	groups = load_json(gpath)
	if GROUP["id"] not in {g["id"] for g in groups["groups"]}:
		groups["groups"].append(GROUP)
		write_json(gpath, groups)

	by_family = collections.defaultdict(list)
	for b in BENCHMARKS:
		by_family[b[0]].append(b)
	for folder, (mid, orig, new_name, domain) in FAMILIES.items():
		src = os.path.join(col, folder)
		mdir = os.path.join(QVBS_ROOT, "models", mid)
		if os.path.exists(mdir):
			if not args.force:
				sys.exit("qvbs/models/%s exists; pass --force" % mid)
			shutil.rmtree(mdir)
		os.makedirs(mdir)
		om = load_json(os.path.join(QVBS_ROOT, "models", orig, "model.json")) if orig else None
		descr, refs = readme(src)
		formalism = "pmc" if folder.startswith("pmc") else "pmdp"
		model_files = sorted(f for f in os.listdir(src) if f.endswith((".pm", ".nm")))
		fparam = FILE_PARAM.get(folder.split("/")[1])
		# Parameters: undefined ints are open (set per instance), undefined doubles are symbolic.
		params, kinds = [], {}
		if fparam:
			params.append(fparam)
			kinds[fparam] = ("file", "integer", "Hard-coded per file")
		for t, n in undefined_constants(read(os.path.join(src, model_files[0]))):
			if n not in kinds:
				params.append(n)
				kinds[n] = ("symbolic", "real", "Symbolic parameter") if t in ("double", "float") else ("open", "integer", "Model constant %s" % n)
		# Properties: one per benchmark query.
		props, names = [], {}
		for i, (_, mfile, prop, consts, kind, _) in enumerate(by_family[folder]):
			key = (prop, kind)
			if key in names:
				continue
			name = {"solution-function": "solution", "feasibility": "feasibility", "verification": "verification"}[kind]
			if name in [p["name"] for p in props]:
				name += str(1 + sum(1 for p in props if p["name"].startswith(name)))
			names[key] = name
			q = {"kind": kind, "graph-preserving": True}
			thr = threshold(prop)
			if thr:
				q["threshold"] = thr
			props.append({"name": name, "type": prop_type(prop), "description": "%s query for %s" % (kind.replace("-", " ").capitalize(), prop.strip()), "query": q})
		props_file = mid + ".props"
		with open(os.path.join(mdir, props_file), "w", encoding="utf-8", newline="\n") as f:
			for (prop, kind), name in names.items():
				f.write('"%s": %s;\n' % (name, prop.strip().rstrip(";")))
		files = []
		for mf in model_files:
			shutil.copy2(os.path.join(src, mf), os.path.join(mdir, mf))
			entry = {"file": mf, "format": "prism", "requires": ["prism"], "properties": [p["name"] for p in props],
				"property-files": [{"file": props_file, "language": "prism"}]}
			if fparam:
				nums = re.findall(r"\d+", mf)
				entry["file-parameter-values"] = {fparam: int(nums[0])}
			files.append(entry)
		instances = {}
		for (_, mf, prop, consts, kind, options) in by_family[folder]:
			valuation = dict(next((f.get("file-parameter-values", {}) for f in files if f["file"] == mf), {}))
			valuation.update(consts)
			order = [p for p in params if kinds[p][0] != "symbolic"]
			iid = instance_id(mid, order, valuation)
			inst = instances.setdefault(iid, {"id": iid, "parameters": {p: valuation[p] for p in order if p in valuation}, "files": [mf]})
			if options is None:
				report.add("Queries without a reference result", "`%s` %s: times out in the collection's own setup" % (iid, names[(prop, kind)]))
				continue
			out, cmd = run_storm_pars(mdir, mf, props_file, names[(prop, kind)], consts, options)
			res = parse_result(out, kind, threshold(prop))
			if res is None:
				err = re.search(r"ERROR[^\n]*", out)
				report.add("Queries without a reference result", "`%s` %s: %s" % (iid, names[(prop, kind)], err.group(0)[:200] if err else "no result"))
				continue
			value, witness, method, note = res
			r = {"property": names[(prop, kind)], "value": value, "method": method,
				"tool": {"name": "storm-pars", "version": "2.0.0", "command": cmd}, "date": today, "note": note + "."}
			if witness:
				r["witness"] = witness
			inst.setdefault("reference-results", []).append(r)
			report.add("Reference results", "`%s` %s: %s" % (iid, names[(prop, kind)], "function" if isinstance(value, dict) and "function" in value else value))
		model = {
			"qvbs-schema": "model/2", "id": mid,
			"name": (om["name"] + " (Parametric)") if om else new_name,
			"formalism": formalism, "version": 1, "date": today,
			"version-history": [{"version": 1, "date": today, "notes": "Imported from the parametric Markov model collection."}],
			"authors": om["authors"] if om else [MAINTAINER], "submitter": MAINTAINER, "source": SOURCE,
			"description": (descr or "Parametric Markov model.") + " From the parametric Markov model collection [0] of the QComp 2023 parametric category.",
			"references": refs, "original": {"language": "PRISM"},
			"groups": sorted({"suite:parametric-markov-models", "language:prism"} | ({domain} if domain else set())
				| ({g for g in om["groups"] if g.startswith(("family:", "domain:"))} if om else set())),
			"license": "CC-BY-4.0",
			"parameters": [{"name": p, "kind": kinds[p][0], "type": kinds[p][1], "description": kinds[p][2]} for p in params],
			"properties": props, "files": files, "instances": list(instances.values()),
		}
		if not om:
			report.add("Metadata to complete", "`%s`: authors set to the collection's maintainer; see the references" % mid)
		write_json(os.path.join(mdir, "model.json"), model)
		print("imported %-16s %d instances" % (mid, len(instances)), flush=True)

	lines = ["# Parametric models import report", "", "Generated by `scripts/import_param.py` from %s (%s)." % (SOURCE, DOI)]
	for section, items in report.sections.items():
		lines += ["", "## %s (%d)" % (section, len(items)), ""] + ["- " + i for i in items]
	lines += ["", "## Not imported (1)", "",
		"- `pmdp/drone-weather`: storm-conv's JANI translation reaches 8 states that the PRISM model does not (x=15, y in {1,2}, z in {0,1}), so there is no trustworthy JANI file. It had no reference result (the feasibility query times out in the collection's own setup)."]
	with open(os.path.join(QVBS_ROOT, "import-param-report.md"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")
	# Tools read JANI: convert the PRISM files (they stay as the originals).
	convert_prism.main(["--models", ",".join(v[0] for v in FAMILIES.values())])


if __name__ == "__main__":
	main()
