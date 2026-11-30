"""Import the multi-objective benchmarks of 'Tools and Algorithms for Sound Multi-Objective Probabilistic Model Checking'
(Hartmanns, Quatmann, van Wijk; FM 2026; artifact https://doi.org/10.5281/zenodo.18604532, CC-BY 4.0).

Usage: python qvbs/scripts/import_fm26.py --artifact DIR [--force]

DIR is a folder containing the artifact's 'artifact/qcomp/benchmarks' (at least the models listed in
scripts/data/all.json), 'artifact/scripts/data/all.json' and the Storm logs in 'artifact/paper_results/logs'.
Nothing is downloaded.

- Removes the multi-objective properties and files generated earlier by add_multiobjective.py.
- Imports the 7 new models (the QComp 2023 multi-objective models in QVBS form). Their JANI files that also
  contain single-objective properties are split into a base file and a .multi.jani sibling.
- Adds the artifact's multi-objective (Pareto) properties to existing models: in a .multi.jani derived from
  our file when the artifact's model part is identical, otherwise as the artifact's re-converted file.
- Reference results: the Pareto-optimal points of Storm's most precise sound run in the paper's logs.
- Groups: suite:qcomp-2023-multi and suite:sound-mo-pmc-2026.
Writes qvbs/import-fm26-report.md and rebuilds catalogue.json.
"""

import argparse
import collections
import copy
import json
import os
import re
import shutil
import sys

from qvbs_common import QVBS_ROOT, load_json, write_json, format_param_value
import build_catalogue
import migrate_v1

DOI = "https://doi.org/10.5281/zenodo.18604532"
DATE = "2026-02-11"
STORM_VERSION = "1.11.1 (dev)"
FEATURE = "multi-objective-properties"
NEW_MODELS = ["care-home", "client-server", "human-uav", "mars-rover", "network-virus", "sensor-network", "team-formation"]
NEW_GROUPS = [
	{"id": "suite:qcomp-2023-multi", "kind": "suite", "name": "QComp 2023 multi-objective",
		"description": "Models of the multi-objective analysis category of QComp 2023.", "url": "https://github.com/tquatmann/qcomp23-multi"},
	{"id": "suite:sound-mo-pmc-2026", "kind": "suite", "name": "Sound multi-objective PMC (FM 2026)",
		"description": "Models with instances in the benchmark set of 'Tools and Algorithms for Sound Multi-Objective Probabilistic Model Checking' (FM 2026).",
		"url": DOI},
]
MODEL_GROUPS = {
	"care-home": ["domain:planning"], "human-uav": ["domain:planning"], "mars-rover": ["domain:planning"],
	"client-server": ["domain:protocol"], "sensor-network": ["domain:protocol"], "network-virus": ["domain:security"],
	"team-formation": ["domain:distributed-algorithms"],
}
for _m in NEW_MODELS:
	MODEL_GROUPS[_m] = MODEL_GROUPS[_m] + ["suite:qcomp-2023-multi"]


def is_multi(prop):
	v = prop.get("expression", {})
	v = v.get("values", v) if isinstance(v, dict) else v
	return isinstance(v, dict) and v.get("op") == "Multi"


def strip_model(j):
	return {k: v for k, v in j.items() if k not in ("properties", "features", "metadata")}


def describe(exp):
	op = exp.get("op", "?")
	if op.startswith(("Emin", "Emax")) and isinstance(exp.get("exp"), str):
		return "%s of reward %s" % (op, exp["exp"])
	return "%s objective" % op


def objectives(prop, singles):
	"""Objectives of a Multi property, named after a single-objective property with the same expression if there is one."""
	out = []
	for o in prop["expression"]["values"]["properties"]:
		name = next((n for n, v in singles.items() if v == o["exp"]), None)
		entry = {"property": name} if name else {"description": describe(o["exp"])}
		entry["direction"] = o.get("opt", "max")
		out.append(entry)
	return out


def canonical(iid):
	head, _, rest = iid.partition(".")
	if not rest:
		return iid
	toks = []
	for t in rest.split("-"):
		try:
			toks.append(format_param_value(float(t)))
		except ValueError:
			toks.append(t)
	return head + "." + "-".join(toks)


def remove_generated(m, mdir):
	"""Remove what add_multiobjective.py added (properties mo_*, their files and reference results)."""
	gen_props = {p["name"] for p in m["properties"] if p.get("type") == "multi-objective" and p["name"].startswith("mo_")}
	gen_files = {f["file"] for f in m["files"] if "add_multiobjective.py" in f.get("note", "")}
	m["properties"] = [p for p in m["properties"] if p["name"] not in gen_props]
	m["files"] = [f for f in m["files"] if f.get("file") not in gen_files]
	for inst in m["instances"]:
		inst["files"] = [k for k in inst["files"] if k not in gen_files]
		if "reference-results" in inst:
			inst["reference-results"] = [r for r in inst["reference-results"] if r["property"] not in gen_props]
			if not inst["reference-results"]:
				del inst["reference-results"]
	for f in gen_files:
		if os.path.exists(os.path.join(mdir, f)):
			os.remove(os.path.join(mdir, f))
	return len(gen_props), len(gen_files)


def add_multi_file(m, mdir, base_entry, multi_jani, multi_names, derived, note):
	"""Write <base>.multi.jani and register it in model.json next to its base file."""
	target = base_entry["file"][:-len(".jani")] + ".multi.jani"
	write_json(os.path.join(mdir, target), multi_jani)
	known = {p["name"] for p in m["properties"]}
	names = [p["name"] for p in multi_jani.get("properties", []) if p["name"] in known]
	entry = {"file": target, "format": "jani",
		"requires": ["jani"] + ["jani:" + f for f in multi_jani.get("features", [])],
		"properties": names}
	if "file-parameter-values" in base_entry:
		entry["file-parameter-values"] = base_entry["file-parameter-values"]
	if derived:
		entry["derived-from"] = base_entry["file"]
	entry["note"] = note
	m["files"] = [f for f in m["files"] if f.get("file") != target] + [entry]
	for inst in m["instances"]:
		if base_entry["file"] in inst["files"] and target not in inst["files"]:
			inst["files"].append(target)
	return target


def import_new_model(short, bench, report, counts):
	idx = load_json(os.path.join(bench, "mdp", short, "index.json"))
	idx.pop("part-of", None)
	for p in idx["properties"]:
		if p["type"] == "multi-tradeoff":
			p["type"] = "multi-objective"
	migrate_v1.migrate_model({"short": short, "path": "mdp/" + short}, MODEL_GROUPS, report, counts, v1_root=bench, index=idx)
	mdir = os.path.join(QVBS_ROOT, "models", short)
	m = load_json(os.path.join(mdir, "model.json"))
	for base in [f for f in m["files"] if f["format"] == "jani"]:
		jani = load_json(os.path.join(mdir, base["file"]))
		multi = [p for p in jani["properties"] if is_multi(p)]
		single = [p for p in jani["properties"] if not is_multi(p)]
		singles = {p["name"]: p["expression"].get("values") for p in single}
		for p in m["properties"]:
			match = next((x for x in multi if x["name"] == p["name"]), None)
			if match is not None and "objectives" not in p:
				p["objectives"] = objectives(match, singles)
		if not multi or not single:
			continue
		# Split: base file without the multi-objective properties, and a .multi.jani with everything.
		full = copy.deepcopy(jani)
		jani["properties"] = single
		jani["features"] = [f for f in jani.get("features", []) if f != FEATURE]
		write_json(os.path.join(mdir, base["file"]), jani)
		base["requires"] = [r for r in base["requires"] if r != "jani:" + FEATURE]
		base["properties"] = [n for n in base["properties"] if n in {p["name"] for p in single}]
		add_multi_file(m, mdir, base, full, [p["name"] for p in multi], True,
			"%s plus its multi-objective properties, from the FM 2026 artifact (%s)." % (base["file"], DOI))
		report.add("New models: files split into base and .multi.jani", "`%s/%s`" % (short, base["file"]))
	write_json(os.path.join(mdir, "model.json"), m)
	return m


def import_existing(short, bench, fm_props, report):
	mdir = os.path.join(QVBS_ROOT, "models", short)
	m = load_json(os.path.join(mdir, "model.json"))
	np_, nf = remove_generated(m, mdir)
	if np_ or nf:
		report.add("Removed generated multi-objective properties", "`%s`: %d properties, %d files" % (short, np_, nf))
	typ = next(t for t in os.listdir(bench) if os.path.isdir(os.path.join(bench, t, short)))
	fm_idx = load_json(os.path.join(bench, typ, short, "index.json"))
	fm_descr = {p["name"]: p for p in fm_idx["properties"]}
	known = {p["name"] for p in m["properties"]}
	bases = [f for f in m["files"] if f["format"] == "jani" and "file" in f and "derived-from" not in f and f["file"].endswith(".jani")]
	added = set()
	for base in bases:
		src = os.path.join(bench, typ, short, base["file"])
		if not os.path.exists(src):
			continue
		fm = load_json(src)
		multi = [p for p in fm.get("properties", []) if is_multi(p) and p["name"] in fm_props]
		if not multi:
			continue
		ours = load_json(os.path.join(mdir, base["file"]))
		singles = {p["name"]: p["expression"].get("values") for p in ours.get("properties", []) if not is_multi(p)}
		for p in multi:
			if p["name"] not in known:
				d = fm_descr.get(p["name"], {})
				m["properties"].append({"name": p["name"], "type": "multi-objective",
					"description": d.get("description") or "Multi-objective trade-off.", "objectives": objectives(p, singles)})
				known.add(p["name"])
		if strip_model(fm) == strip_model(ours):
			out = copy.deepcopy(ours)
			out["features"] = list(ours.get("features", [])) + ([FEATURE] if FEATURE not in ours.get("features", []) else [])
			out["properties"] = list(ours.get("properties", [])) + multi
			add_multi_file(m, mdir, base, out, [p["name"] for p in multi], True,
				"%s plus multi-objective properties from the FM 2026 artifact (%s)." % (base["file"], DOI))
		else:
			add_multi_file(m, mdir, base, fm, [p["name"] for p in multi], False,
				"The FM 2026 artifact's version of %s (%s), re-converted with the reward structures its multi-objective properties use. "
				"Its model part differs from %s." % (base["file"], DOI, base["file"]))
			report.add("Existing models: multi-objective file is the artifact's re-converted model", "`%s/%s`" % (short, base["file"]))
		added.update(p["name"] for p in multi)
	write_json(os.path.join(mdir, "model.json"), m)
	return m, added


def sound_precision(note):
	"""Precision exponent of a sound Storm run from its invocation note, or None if the run is not sound."""
	if "(sound)" not in note:
		return None
	match = re.search(r"10\^-(\d+)", note)
	return int(match.group(1)) if match else 0


def result_value(log_text):
	"""The result in a Storm log: Pareto points for trade-off queries, true/false for achievability queries,
	a number for numerical queries; None if there is no result (e.g. the property was unsupported)."""
	match = re.search(r"(\d+) Pareto optimal points found:\n((?:\s*\(.*\)\s*\n)+)", log_text)
	if match:
		return {"points": [[float(x) for x in line.strip().strip("()").split(",")] for line in match.group(2).strip().splitlines()]}
	match = re.search(r"Result \(for initial states\): (\S+)\s*\n", log_text)
	if not match:
		return None
	text = match.group(1)
	if text in ("true", "false"):
		return text == "true"
	try:
		return float(text)
	except ValueError:
		return None


def best_storm_runs(logs_dir):
	"""benchmark id -> (precision exponent, configuration, json summary, log text) of the most precise sound Storm run."""
	best = {}
	for name in os.listdir(logs_dir):
		if not (name.startswith("Storm.") and name.endswith(".json")):
			continue
		s = load_json(os.path.join(logs_dir, name))
		if s.get("timeout") or s.get("execution-error") or s.get("return-codes", [1])[0] != 0:
			continue
		k = sound_precision(s.get("invocation-note", ""))
		if k is None:
			continue
		bid = s["benchmark-id"]
		gamma_default = "-g5" in s["configuration-id"] or "-g" not in s["configuration-id"]
		key = (k, gamma_default, -s["wallclock-time"])
		if bid not in best or key > best[bid][0]:
			with open(os.path.join(logs_dir, s["log"]), encoding="utf-8", errors="replace") as f:
				best[bid] = (key, s, f.read())
	return best


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--artifact", required=True)
	ap.add_argument("--force", action="store_true")
	args = ap.parse_args(argv)
	root = os.path.join(args.artifact, "artifact")
	bench = os.path.join(root, "qcomp", "benchmarks")
	all_ids = load_json(os.path.join(root, "scripts", "data", "all.json"))
	fm_props = collections.defaultdict(set)
	for b in all_ids:
		iid, prop = b.rsplit(".", 1)
		fm_props[iid.split(".")[0]].add(prop)

	for short in NEW_MODELS:
		d = os.path.join(QVBS_ROOT, "models", short)
		if os.path.exists(d):
			if not args.force:
				sys.exit("qvbs/models/%s exists; pass --force to re-import" % short)
			shutil.rmtree(d)

	gpath = os.path.join(QVBS_ROOT, "groups.json")
	groups = load_json(gpath)
	known_groups = {g["id"] for g in groups["groups"]}
	groups["groups"] += [g for g in NEW_GROUPS if g["id"] not in known_groups]
	write_json(gpath, groups)

	report = migrate_v1.Report()
	counts = collections.OrderedDict((k, [0, 0]) for k in ["files", "open-parameter-values entries → instances",
		"files without open parameters or data → instances", "reference values", "runs"])
	summary = []
	for short in NEW_MODELS:
		m = import_new_model(short, bench, report, counts)
		summary.append((short, "new", len(m["instances"])))
	existing = sorted(k for k in fm_props if k not in NEW_MODELS)
	for short in existing:
		if not os.path.exists(os.path.join(QVBS_ROOT, "models", short, "model.json")):
			report.add("Models in the artifact's set that are not in QVBS", "`%s`" % short)
			continue
		m, added = import_existing(short, bench, fm_props[short], report)
		missing = fm_props[short] - added
		if missing:
			report.add("Multi-objective properties not found in a matching JANI file", "`%s`: %s" % (short, ", ".join(sorted(missing))))
		summary.append((short, "existing", len(m["instances"])))
	# Remove generated properties from models the artifact does not cover.
	for short in os.listdir(os.path.join(QVBS_ROOT, "models")):
		path = os.path.join(QVBS_ROOT, "models", short, "model.json")
		if short in fm_props or not os.path.exists(path):
			continue
		m = load_json(path)
		np_, nf = remove_generated(m, os.path.dirname(path))
		if np_ or nf:
			write_json(path, m)
			report.add("Removed generated multi-objective properties", "`%s`: %d properties, %d files" % (short, np_, nf))

	# Reference results and collection membership.
	runs = best_storm_runs(os.path.join(root, "paper_results", "logs"))
	n_refs = 0
	for short in sorted(fm_props):
		path = os.path.join(QVBS_ROOT, "models", short, "model.json")
		if not os.path.exists(path):
			continue
		m = load_json(path)
		if "suite:sound-mo-pmc-2026" not in m["groups"]:
			m["groups"] = sorted(set(m["groups"]) | {"suite:sound-mo-pmc-2026"})
		insts = {canonical(i["id"]): i for i in m["instances"]}
		props = {p["name"] for p in m["properties"]}
		for bid in [b for b in all_ids if b.split(".")[0] == short]:
			iid, prop = bid.rsplit(".", 1)
			inst = insts.get(canonical(iid))
			if inst is None or prop not in props:
				report.add("Benchmark instances not matched", "`%s`" % bid)
				continue
			if bid not in runs:
				report.add("Instances without a sound Storm result (PTAs: Storm cannot check them; or all runs timed out)", "`%s`" % bid)
				continue
			(k, _, _), s, log = runs[bid]
			value = result_value(log)
			if value is None:
				err = re.search(r"Cannot handle property: (.*)", log)
				report.add("Storm runs without a result", "`%s`: %s" % (bid, err.group(1)[:160] if err else s["log"]))
				continue
			r = {"property": prop, "value": value, "method": "interval-float", "precision": {"absolute": 10 ** -k},
				"tool": {"name": "Storm", "version": STORM_VERSION, "variant": [s["configuration-id"]], "command": s["commands"][0]},
				"date": DATE,
				"note": "%s, from the FM 2026 artifact (%s): %s." % (
					"Pareto-optimal points of Storm's sound under-approximation" if isinstance(value, dict) else "Storm's result", DOI, s["invocation-note"])}
			inst["reference-results"] = [x for x in inst.get("reference-results", []) if not (x["property"] == prop and x.get("date") == DATE)] + [r]
			n_refs += 1
		write_json(path, m)

	lines = ["# FM 2026 multi-objective import report", "", "Generated by `scripts/import_fm26.py` from %s." % DOI, "",
		"%d multi-objective reference results (Storm, sound) added." % n_refs, "", "| Model | Kind | Instances |", "|---|---|---|"]
	lines += ["| `%s` | %s | %d |" % row for row in summary]
	for section, items in report.sections.items():
		if section.startswith("How QVBS 1 notes"):
			continue
		lines += ["", "## %s (%d)" % (section, len(items)), ""] + ["- " + i for i in items]
	with open(os.path.join(QVBS_ROOT, "import-fm26-report.md"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")
	build_catalogue.main([])
	print("%d reference results; see import-fm26-report.md" % n_refs)


if __name__ == "__main__":
	main()
