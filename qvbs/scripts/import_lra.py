"""Import the long-run average (LRA) benchmarks of QComp 2023 (https://doi.org/10.5281/zenodo.8219191, CC-BY 4.0).

Usage: python qvbs/scripts/import_lra.py --package DIR [--force]

DIR is the unpacked qcomp_lra.zip (folders 'benchmarks' and 'original_logs'). Nothing is downloaded.
Each benchmark is a PRISM file, a property and the constants from the original Storm log:
- If the PRISM file is identical (ignoring comments and whitespace) to a file of an existing QVBS model,
  the LRA property is added to that model's JANI file (as Storm writes it; the model part is unchanged).
- Otherwise the model is new, or a modified copy of an existing model, which becomes a separate model
  '<model>-lra' in the original's family. The PRISM file is converted to JANI with stormpy.
Reference results are computed exactly with 'storm --exact' (Docker image movesrwth/stormpy:2.0.0).
Note (2026-11-30): the copies eajs-lra, ij-lra, pnueli-zuck-lra, rabin-lra and zeroconf-lra only added a reward structure or
fixed constants, so they were merged into their base models afterwards (a '.lra.jani' sibling of the base file, or for eajs
the property in eajs.2.jani). Running this script again would recreate them as separate models.
Writes qvbs/import-lra-report.md and rebuilds catalogue.json.
"""

import argparse
import collections
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from fractions import Fraction

from qvbs_common import QVBS_ROOT, load_json, write_json, instance_id, valuation_extends
import build_catalogue
import migrate_v1

IMAGE = "movesrwth/stormpy:2.0.0"
DOI = "https://doi.org/10.5281/zenodo.8219191"
PACKAGE_AUTHORS = [{"name": "Kush Grover"}, {"name": "Maximilian Weininger"}, {"name": "Jan Křetínský"}]
GROUP = {"id": "suite:qcomp-2023-lra", "kind": "suite", "name": "QComp 2023 long-run average",
	"description": "Models of the long-run average rewards category of QComp 2023.", "url": DOI}

# New models and modified copies: PRISM file -> (model id, name, file parameter values, extra metadata).
NEW = {
	"busyRing4": ("busy-ring", "Busy-Ring Asynchronous Arbiter", {"N": 4}, {"domain": "domain:distributed-algorithms"}),
	"cs_nfail3": ("cs-nfail", "Client-Server with Failures", {"N": 3}, {}),
	"investor": ("investor", "Investing in the Futures Market", {}, {"authors": [{"name": "Annabelle McIver"}, {"name": "Carroll Morgan"}], "domain": "domain:planning"}),
	"largergrid": ("larger-grid", "Larger Grid (Frozen Lake Style)", {}, {"domain": "domain:planning"}),
	"sensors": ("sensors", "Sensor Network with Acknowledgements", {}, {"domain": "domain:protocol"}),
	"virus.3": ("virus", "Network Virus", {"N": 3}, {"authors": [{"name": "Gethin Norman"}, {"name": "David Parker"}], "domain": "domain:security"}),
	"eajs.500": ("eajs-lra", None, {"energy_capacity": 500}, {"original": "eajs"}),
	"eajs.1000": ("eajs-lra", None, {"energy_capacity": 1000}, {"original": "eajs"}),
	"ij.10": ("ij-lra", None, {"N": 10}, {"original": "ij"}),
	"mer.3": ("mer-lra", None, {"N": 3}, {"original": "mer"}),
	"mer.4": ("mer-lra", None, {"N": 4}, {"original": "mer"}),
	"pacman.10": ("pacman-lra", None, {"MAXSTEPS": 10}, {"original": "pacman"}),
	"pacman.15": ("pacman-lra", None, {"MAXSTEPS": 15}, {"original": "pacman"}),
	"pnueli-zuck.3.v1": ("pnueli-zuck-lra", None, {"N": 3}, {"original": "pnueli-zuck"}),
	"rabin.3": ("rabin-lra", None, {"N": 3}, {"original": "rabin"}),
	"zeroconf": ("zeroconf-lra", None, {}, {"original": "zeroconf"}),
}
LOG_NAMES = {"cs_nfail3": "cs_nfail.3", "pnueli-zuck.3.v1": "pnueli-zuck.v1"}


def norm(text):
	return re.sub(r"\s+", "", re.sub(r"//.*", "", text))


def read(path):
	with open(path, encoding="utf-8", errors="replace") as f:
		return f.read()


def benchmark_from_log(pkg, stem):
	"""Property and constants from the original Storm log, or None if there is no log for this file."""
	path = os.path.join(pkg, "original_logs", "storm", LOG_NAMES.get(stem, stem) + ".log")
	if not os.path.exists(path):
		return None
	cmd = re.search(r"Command line arguments: (.*)", read(path)).group(1)
	prop = re.search(r"-prop '([^']*)'", cmd).group(1)
	const = re.search(r"-const '?([^' ]*)'?", cmd)
	return prop.strip(), (const.group(1) if const else "")


def prop_name(prop):
	m = re.match(r'R\{"([^"]+)"\}(min|max)=\?', prop.replace(" ", ""))
	return ("lra_%s_%s" % (re.sub(r"\W", "_", m.group(1)), m.group(2))) if m else "lra"


def prop_description(prop):
	m = re.match(r'R\{"([^"]+)"\}(min|max)=\?', prop.replace(" ", ""))
	if not m:
		return "Long-run average reward."
	return "%s long-run average of reward '%s'." % ("Maximal" if m.group(2) == "max" else "Minimal", m.group(1))


def run_worker(mode, src, prop, name, out_dir, out_file, constants):
	src_dir, src_name = os.path.split(src)
	cmd = ["docker", "run", "--rm", "--memory", "6g", "-v", "%s:/src:ro" % src_dir.replace("\\", "/"),
		"-v", "%s:/out" % out_dir.replace("\\", "/"), "-v", "%s:/scripts:ro" % os.path.join(QVBS_ROOT, "scripts").replace("\\", "/"),
		IMAGE, "python3", "/scripts/prop_worker.py", mode, "--" + ("prism" if mode == "convert" else "jani"), "/src/" + src_name,
		"--prop", prop, "--name", name, "--out", "/out/" + out_file]
	if constants:
		cmd += ["--constants", constants]
	p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
	lines = [l for l in p.stdout.splitlines() if l.startswith("{")]
	return json.loads(lines[-1]) if lines else {"ok": False, "error": (p.stderr or "")[-400:]}


def ref_result(res, prop, constants, today):
	if "value" not in res:
		return None
	f = Fraction(res["value"])
	value = int(f) if f.denominator == 1 and abs(f) <= 2 ** 53 else {"num": str(f.numerator), "den": str(f.denominator), "approx": float(f)}
	return {"property": prop, "value": value, "method": "exact", "tool": {"name": "Storm", "version": "2.0.0", "variant": ["exact"],
		"command": "storm --jani <file> --janiproperty %s%s --exact" % (prop, " --constants " + constants if constants else "")},
		"date": today, "note": "Computed by scripts/import_lra.py for the QComp 2023 LRA benchmark (%s)." % DOI}


def parse_constants(text):
	vals = {}
	for part in filter(None, text.split(",")):
		k, v = part.split("=")
		try:
			f = float(v)
			vals[k] = int(f) if f.is_integer() else f
		except ValueError:
			vals[k] = v
	return vals


def add_to_existing(short, jani_file, prop, constants, pkg_stem, report, today):
	mdir = os.path.join(QVBS_ROOT, "models", short)
	m = load_json(os.path.join(mdir, "model.json"))
	name = prop_name(prop)
	res = run_worker("add", os.path.join(mdir, jani_file), prop, name, mdir, jani_file, constants)
	if not res.get("ok"):
		report.add("Failures", "`%s/%s` %s: %s" % (short, jani_file, name, res.get("error")))
		return
	if name not in {p["name"] for p in m["properties"]}:
		m["properties"].append({"name": name, "type": "steady-state-reward", "description": prop_description(prop) + " From the QComp 2023 LRA category."})
	entry = next(f for f in m["files"] if f.get("file") == jani_file)
	if name not in entry["properties"]:
		entry["properties"].append(name)
	for feat in res.get("features-added", []):
		if "jani:" + feat not in entry["requires"]:
			entry["requires"].append("jani:" + feat)
	valuation = dict(entry.get("file-parameter-values", {}))
	valuation.update(parse_constants(constants))
	params = [p["name"] for p in m["parameters"]]
	inst = next((i for i in m["instances"] if jani_file in i["files"] and valuation_extends(i["parameters"], valuation) and valuation_extends(valuation, i["parameters"])), None)
	if inst is None:
		inst = {"id": instance_id(short, params, valuation), "parameters": {p: valuation[p] for p in params if p in valuation}, "files": [jani_file]}
		m["instances"].append(inst)
		report.add("Instances added to existing models", "`%s`" % inst["id"])
	r = ref_result(res, name, constants, today)
	if r:
		inst["reference-results"] = [x for x in inst.get("reference-results", []) if x["property"] != name] + [r]
	else:
		report.add("No exact value", "`%s` %s: %s" % (inst["id"], name, res.get("value-error")))
	write_json(os.path.join(mdir, "model.json"), m)
	report.add("LRA properties added to existing models", "`%s` %s on `%s` (from %s.prism)" % (short, name, inst["id"], pkg_stem))


def create_models(entries, pkg, report, today):
	"""entries: model id -> list of (stem, file params, extra, property, constants)."""
	for mid, files in entries.items():
		mdir = os.path.join(QVBS_ROOT, "models", mid)
		os.makedirs(mdir)
		stem0, fpv0, extra, prop, _ = files[0]
		orig = extra.get("original")
		om = load_json(os.path.join(QVBS_ROOT, "models", orig, "model.json")) if orig else None
		name = prop_name(prop)
		params = list(fpv0) + [k for k in parse_constants(files[0][4]) if k not in fpv0]
		model = {
			"qvbs-schema": "model/2", "id": mid,
			"name": (om["name"] + " (LRA variant)") if om else NEW[stem0][1],
			"formalism": "mdp", "version": 1, "date": today,
			"version-history": [{"version": 1, "date": today, "notes": "Imported from the QComp 2023 LRA category."}],
			"authors": om["authors"] if om else extra.get("authors", PACKAGE_AUTHORS),
			"submitter": PACKAGE_AUTHORS[0],
			"source": DOI,
			"description": ("A copy of `%s´ modified for the long-run average rewards category of QComp 2023 [0]: it adds the reward structure used by the long-run average property. " % orig
				if om else "Benchmark of the long-run average rewards category of QComp 2023 [0]. ")
				+ ("The PRISM file starts with: %s" % header_comment(os.path.join(pkg, "benchmarks", stem0 + ".prism")) if not om else ""),
			"references": [],
			"original": {"language": "PRISM"},
			"groups": sorted(set(["suite:qcomp-2023-lra", "language:prism"] + ([extra["domain"]] if extra.get("domain") else [])
				+ ([g for g in om["groups"] if g.startswith(("family:", "domain:"))] if om else []))),
			"license": "CC-BY-4.0",
			"parameters": [{"name": p, "kind": "file" if p in fpv0 else "open", "type": "integer", "description": "%s (as in the QComp 2023 LRA benchmark)" % p} for p in params],
			"properties": [{"name": name, "type": "steady-state-reward", "description": prop_description(prop)}],
			"files": [], "instances": [],
		}
		if not om and "authors" not in extra:
			report.add("Metadata to complete", "`%s`: authors unknown; set to the LRA package's creators" % mid)
		for stem, fpv, _, prop_i, constants in files:
			base = instance_id(mid, list(fpv), fpv)
			jani, prism, props = base + ".jani", base + ".prism", base + ".props"
			shutil.copy2(os.path.join(pkg, "benchmarks", stem + ".prism"), os.path.join(mdir, prism))
			with open(os.path.join(mdir, props), "w", encoding="utf-8", newline="\n") as f:
				f.write('"%s": %s;\n' % (name, prop_i))
			res = run_worker("convert", os.path.join(mdir, prism), prop_i, name, mdir, jani, constants)
			if not res.get("ok"):
				report.add("Failures", "`%s/%s`: %s" % (mid, stem, res.get("error")))
				continue
			jfeat = load_json(os.path.join(mdir, jani)).get("features", [])
			entry = {"file": jani, "format": "jani", "requires": ["jani"] + ["jani:" + x for x in jfeat], "properties": [name]}
			if fpv:
				entry["file-parameter-values"] = fpv
			entry["original"] = {"language": "PRISM", "files": [prism, props]}
			entry["conversion"] = {"tool": "stormpy", "version": "2.0.0", "url": "https://github.com/moves-rwth/stormpy",
				"command": "stormpy PrismProgram.to_jani (scripts/prop_worker.py convert)"}
			model["files"].append(entry)
			valuation = dict(fpv)
			valuation.update(parse_constants(constants))
			inst = {"id": instance_id(mid, params, valuation), "parameters": {p: valuation[p] for p in params if p in valuation}, "files": [jani]}
			r = ref_result(res, name, constants, today)
			if r:
				inst["reference-results"] = [r]
			else:
				report.add("No exact value", "`%s`: %s" % (inst["id"], res.get("value-error")))
			if "states" in res:
				inst["characteristics"] = [{"tool": "Storm", "note": "storm --exact (import_lra.py)", "states": res["states"]}]
			model["instances"].append(inst)
		write_json(os.path.join(mdir, "model.json"), model)
		report.add("New models", "`%s` (%d instances)" % (mid, len(model["instances"])))


def header_comment(path):
	lines = [l.strip()[2:].strip() for l in read(path).splitlines()[:6] if l.strip().startswith("//")]
	return " ".join(l for l in lines if l and not l.startswith(("Number of", "Max ")))[:300] or "(no comment)"


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--package", required=True)
	ap.add_argument("--force", action="store_true")
	args = ap.parse_args(argv)
	pkg = args.package
	today = datetime.date.today().isoformat()
	report = migrate_v1.Report()

	ours = {}
	for mid in os.listdir(os.path.join(QVBS_ROOT, "models")):
		path = os.path.join(QVBS_ROOT, "models", mid, "model.json")
		if not os.path.exists(path):
			continue
		for f in load_json(path)["files"]:
			for o in f.get("original", {}).get("files", []):
				if o.endswith((".prism", ".nm", ".pm")) and os.path.exists(os.path.join(QVBS_ROOT, "models", mid, o)):
					ours[norm(read(os.path.join(QVBS_ROOT, "models", mid, o)))] = (mid, f["file"])

	new_entries = collections.OrderedDict()
	for name in sorted(os.listdir(os.path.join(pkg, "benchmarks"))):
		if not name.endswith(".prism"):
			continue
		stem = name[:-len(".prism")]
		bench = benchmark_from_log(pkg, stem)
		if bench is None:
			report.add("Skipped (no original Storm log, not in the QComp comparison)", "`%s`" % name)
			continue
		prop, constants = bench
		hit = ours.get(norm(read(os.path.join(pkg, "benchmarks", name))))
		if hit:
			if stem not in NEW:
				add_to_existing(hit[0], hit[1], prop, constants, stem, report, today)
				continue
		if stem not in NEW:
			report.add("Skipped (not in the import table)", "`%s`" % name)
			continue
		mid, _, fpv, extra = NEW[stem]
		new_entries.setdefault(mid, []).append((stem, fpv, extra, prop, constants))

	for mid in new_entries:
		d = os.path.join(QVBS_ROOT, "models", mid)
		if os.path.exists(d):
			if not args.force:
				sys.exit("qvbs/models/%s exists; pass --force" % mid)
			shutil.rmtree(d)
	gpath = os.path.join(QVBS_ROOT, "groups.json")
	groups = load_json(gpath)
	known = {g["id"] for g in groups["groups"]}
	groups["groups"] += [g for g in [GROUP] if g["id"] not in known]
	write_json(gpath, groups)
	create_models(new_entries, pkg, report, today)

	lines = ["# QComp 2023 LRA import report", "", "Generated by `scripts/import_lra.py` from %s." % DOI]
	for section, items in report.sections.items():
		lines += ["", "## %s (%d)" % (section, len(items)), ""] + ["- " + i for i in items]
	with open(os.path.join(QVBS_ROOT, "import-lra-report.md"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")
	build_catalogue.main([])
	print("see import-lra-report.md")


if __name__ == "__main__":
	main()
