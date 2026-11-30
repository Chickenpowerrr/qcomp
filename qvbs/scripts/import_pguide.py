"""Import the new MDP models of the Revised Practitioner's Guide to MDP Model Checking Algorithms.

Usage: python qvbs/scripts/import_pguide.py --artifact DIR [--force]

DIR is the unpacked 'reproduce.zip' of the artifact (https://doi.org/10.5281/zenodo.14500423), i.e. the
folder that contains qcomp/benchmarks and scripts/internal/reference_results.json. Nothing is downloaded.

- 13 models with JANI files are converted like the QVBS 1 migration did (migrate_v1.migrate_model).
- 6 models that only exist as explicit-state DRN files become explicit-state models: each instance gets a UMB file
  with exact values, converted with the storm CLI in Docker. The DRN file is kept (gzip-compressed) as its original.
- Reference results come from the artifact's reference_results.json (exact values computed by Storm).
- New groups: suite:practitioners-guide (with the gridworld and premise sub-suites),
  suite:practitioners-set-2024 (the paper's 'community24' set, also assigned to existing models),
  families, challenge:end-components and language:drn.
Writes qvbs/import-pguide-report.md and rebuilds catalogue.json. Requires Docker for the UMB conversion.
"""

import argparse
import collections
import gzip
import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction

from qvbs_common import QVBS_ROOT, load_json, write_json, instance_id, format_param_value
import build_catalogue
import migrate_v1

IMAGE = "movesrwth/stormpy:2.0.0"
GOAL_PROP = 'Pmax=? [F "_goal"]'  # passed to drn_to_umb.py, which checks this value after the conversion
GOAL_PROP_ARG = "'%s'" % GOAL_PROP  # the same, quoted for a shell command
ARTIFACT_DOI = "https://doi.org/10.5281/zenodo.14500423"
ARTIFACT_DATE = "2025-03-07"
STORM_VERSION = "1.9.0"  # the Storm version used in the paper (artifact README)

JANI_MODELS = ["airport-mdp", "avoid-mdp", "bigmec", "consensus-mec", "evade-mdp", "intercept-mdp", "manymecs",
	"mer", "obstacle-mdp", "random-grid", "refuel-mdp", "sensor", "wlan-mec"]
DRN_MODELS = ["airportA", "airportB", "evadeI", "evadeV", "refuelA", "refuelB"]

NEW_GROUPS = [
	{"id": "suite:practitioners-guide", "kind": "suite", "name": "Practitioner's Guide to MDP Model Checking",
		"description": "Models added for the (Revised) Practitioner's Guide to MDP Model Checking Algorithms by Hartmanns, Junges, Quatmann and Weininger.",
		"url": ARTIFACT_DOI},
	{"id": "suite:gridworld-by-storm", "kind": "suite", "name": "Gridworlds by Storm", "parent": "suite:practitioners-guide",
		"description": "MDP versions of gridworld planning benchmarks.", "url": "https://github.com/sjunges/gridworld-by-storm"},
	{"id": "suite:premise-mdp-benchmarks", "kind": "suite", "name": "Premise MDP benchmarks", "parent": "suite:practitioners-guide",
		"description": "Scaled-up explicit-state MDPs from the Premise tool.", "url": "https://github.com/sjunges/premise-mdp-benchmarks"},
	{"id": "suite:practitioners-set-2024", "kind": "suite", "name": "Practitioner's set 2024",
		"description": "Models with instances in the practitioners-set-2024 ('community24') benchmark set of the Revised Practitioner's Guide.",
		"url": ARTIFACT_DOI},
	{"id": "family:consensus", "kind": "family", "name": "Randomised consensus"},
	{"id": "family:airport", "kind": "family", "name": "Airport gridworld"},
	{"id": "family:evade", "kind": "family", "name": "Evade gridworld"},
	{"id": "family:refuel", "kind": "family", "name": "Refuel gridworld"},
	{"id": "challenge:end-components", "kind": "challenge", "name": "Large or many end components"},
	{"id": "language:drn", "kind": "language", "name": "DRN (Storm's explicit format)"},
]

GRIDWORLDS = ["airport-mdp", "avoid-mdp", "evade-mdp", "intercept-mdp", "obstacle-mdp", "random-grid", "refuel-mdp"]
MODEL_GROUPS = collections.defaultdict(list)
for m in JANI_MODELS + DRN_MODELS:
	MODEL_GROUPS[m].append("suite:practitioners-guide")
for m in GRIDWORLDS:
	MODEL_GROUPS[m] += ["suite:gridworld-by-storm", "domain:planning"]
for m in DRN_MODELS:
	MODEL_GROUPS[m] += ["suite:premise-mdp-benchmarks", "domain:planning", "language:drn"]
for fam, members in {"family:airport": ["airport-mdp", "airportA", "airportB"], "family:evade": ["evade-mdp", "evadeI", "evadeV"],
		"family:refuel": ["refuel-mdp", "refuelA", "refuelB"], "family:consensus": ["consensus", "consensus-mec"],
		"family:wlan": ["wlan-mec"]}.items():
	for m in members:
		MODEL_GROUPS[m].append(fam)
for m in ["bigmec", "manymecs", "consensus-mec", "wlan-mec"]:
	MODEL_GROUPS[m].append("challenge:end-components")
MODEL_GROUPS["mer"].append("domain:planning")
MODEL_GROUPS["bigmec"].append("domain:synthetic")
MODEL_GROUPS["manymecs"].append("domain:synthetic")
MODEL_GROUPS["consensus-mec"].append("domain:distributed-algorithms")
MODEL_GROUPS["wlan-mec"].append("domain:protocol")
MODEL_GROUPS["sensor"].append("domain:protocol")


def fix_index(short, idx, report):
	"""Correct errors in the artifact's index.json files (checked against the JANI constants and the paper's benchmark lists)."""
	fixes = []
	if short == "consensus-mec":
		# One entry says file consensus-mec.6.jani with N=4, K=10; the paper's sets use consensus-mec.4-10.
		for f in idx["files"]:
			if f["file"] == "consensus-mec.6.jani" and f["file-parameter-values"][0]["value"] == 4:
				f["file"] = "consensus-mec.4.jani"
				fixes.append("the entry for N=4, K=10 named file consensus-mec.6.jani; changed to consensus-mec.4.jani")
	if short == "wlan-mec":
		for f in idx["files"]:
			if f["file"] == "wlan-mec.1.jani" and f["file-parameter-values"][0]["value"] != 1:
				f["file-parameter-values"][0]["value"] = 1
				fixes.append("wlan-mec.1.jani was listed with MAX_BACKOFF=2; the file has MAX_BACKOFF=1")
	# Several entries for the same file: merge their open-parameter values.
	merged = collections.OrderedDict()
	for f in idx["files"]:
		if f["file"] in merged:
			merged[f["file"]]["open-parameter-values"] += f.get("open-parameter-values", [])
			fixes.append("merged duplicate entries for %s" % f["file"])
		else:
			merged[f["file"]] = f
	idx["files"] = list(merged.values())
	for fx in dict.fromkeys(fixes):
		report.add("Corrections to the artifact's metadata", "`%s`: %s" % (short, fx))
	return idx


def canonical_instance(iid):
	"""Instance id with numbers written as in QVBS ids (e.g. 0.0 -> 0), to match the artifact's spelling."""
	head, _, rest = iid.partition(".")
	if not rest:
		return iid
	out = []
	for tok in rest.split("-"):
		try:
			out.append(format_param_value(float(tok)))
		except ValueError:
			out.append(tok)
	return head + "." + "-".join(out)


def ref_value(text):
	f = Fraction(text)
	if f.denominator == 1 and abs(f.numerator) <= 2 ** 53:
		return int(f.numerator)
	return {"num": str(f.numerator), "den": str(f.denominator), "approx": float(f)}


def add_reference_results(model, refs, report):
	"""Attach the artifact's reference values ('<instance id>.<property>') to the model's instances."""
	insts = {canonical_instance(i["id"]): i for i in model["instances"]}
	props = {p["name"] for p in model["properties"]}
	n = 0
	for key, entry in refs.items():
		iid, prop = key.rsplit(".", 1)
		if iid.split(".")[0] != model["id"] and iid != model["id"]:
			continue
		iid = canonical_instance(iid)
		if iid not in insts or prop not in props:
			report.add("Reference values that match no instance or property", "`%s`" % key)
			continue
		cfgs = entry["cfgs"]
		tools = sorted({c.split(".")[0] for c in cfgs})
		r = {
			"property": prop,
			"value": ref_value(entry["value"]),
			"method": "exact",
			"tool": {"name": tools[0] if len(tools) == 1 else "/".join(tools), "version": STORM_VERSION, "variant": ["exact"]},
			"date": ARTIFACT_DATE,
			"note": "From the Revised Practitioner's Guide artifact (%s); obtained with the exact configurations %s." % (ARTIFACT_DOI, ", ".join(cfgs)),
		}
		inst = insts[iid]
		inst["reference-results"] = [x for x in inst.get("reference-results", []) if x.get("date") != ARTIFACT_DATE or x["property"] != prop] + [r]
		n += 1
	return n


def import_jani_model(short, bench, refs, report, counts):
	entry = {"short": short, "path": "mdp/" + short}
	idx = fix_index(short, load_json(os.path.join(bench, "mdp", short, "index.json")), report)
	migrate_v1.migrate_model(entry, MODEL_GROUPS, report, counts, v1_root=bench, index=idx)
	path = os.path.join(QVBS_ROOT, "models", short, "model.json")
	m = load_json(path)
	n = add_reference_results(m, refs, report)
	m["groups"] = sorted(set(m["groups"]))
	write_json(path, m)
	return m, n


def import_drn_model(short, bench, refs, report):
	src_dir = os.path.join(bench, "mdp", short)
	v1 = load_json(os.path.join(src_dir, "index.json"))
	out_dir = os.path.join(QVBS_ROOT, "models", short)
	os.makedirs(out_dir)
	params = [p["name"] for p in v1["parameters"]]
	authors = [migrate_v1.parse_person(a) for a in migrate_v1.as_list(v1["author"])]
	if v1.get("submitter"):
		submitter = migrate_v1.parse_person(v1["submitter"])
	else:
		submitter = authors[0]
		report.add("Metadata to complete", "`%s`: no submitter in the artifact; set to the author (%s)" % (short, submitter["name"]))
	prop_names = [p["name"] for p in v1["properties"]]
	if prop_names != ["MaxGoal"]:
		sys.exit("%s: expected only the MaxGoal property" % short)

	# Property files over the DRN/UMB label "_goal", in PRISM and Modest syntax.
	prism_props, modest_props = short + ".props", short + ".modest-props"
	with open(os.path.join(out_dir, prism_props), "w", encoding="utf-8", newline="\n") as f:
		f.write("// Properties over the labels of this model's DRN and UMB files (PRISM property syntax).\n\"MaxGoal\": Pmax=? [F \"_goal\"];\n")
	with open(os.path.join(out_dir, modest_props), "w", encoding="utf-8", newline="\n") as f:
		f.write("// Properties over the labels of this model's DRN and UMB files (Modest property syntax; not yet checked with mcsta).\nproperty MaxGoal = Pmax(<> _goal);\n")
	prop_files = [{"file": prism_props, "language": "prism"}, {"file": modest_props, "language": "modest"}]

	files, instances, conversions = [], [], []
	for f in v1["files"]:
		drn = next(x for x in f["original-file"] if x.endswith(".drn"))
		fpv = {v["name"]: v["value"] for v in f["file-parameter-values"]}
		iid = instance_id(short, params, fpv)
		gz, umb = iid + ".drn.gz", iid + ".umb"
		with open(os.path.join(src_dir, drn), "rb") as s, gzip.open(os.path.join(out_dir, gz), "wb", compresslevel=9) as d:
			shutil.copyfileobj(s, d)
		conversions.append((drn, umb))
		# Tools read the UMB file; the DRN file is its original, like a PRISM file is the original of a JANI file.
		files.append({
			"file": umb, "format": "umb", "requires": ["umb"], "properties": prop_names,
			"property-files": prop_files, "file-parameter-values": fpv, "original": {"language": "DRN", "files": [gz]},
			"conversion": {"tool": "Storm", "version": "2.0.0", "url": "https://www.stormchecker.org",
				"command": "gunzip -k %s && storm --explicit-drn %s --exact --exportbuild %s --prop %s" % (gz, gz[:-3], umb, GOAL_PROP_ARG),
				"inputs": [gz], "environment": "Docker image " + IMAGE,
				"check": "storm --explicit-umb %s --exact --prop %s" % (umb, GOAL_PROP_ARG),
				"note": "Exact (rational) values. Checked by reading the UMB file back with --exact: same model information and the same exact MaxGoal value."},
			"note": "Converted from the original file %s of the Practitioner's Guide artifact (%s), which is kept gzip-compressed as %s." % (drn, ARTIFACT_DOI, gz),
		})
		instances.append({"id": iid, "parameters": fpv, "files": [umb]})

	# Convert all DRN files of this model in one container.
	cmd = ["docker", "run", "--rm", "-v", "%s:/src:ro" % src_dir.replace("\\", "/"), "-v", "%s:/dst" % out_dir.replace("\\", "/"),
		"-v", "%s:/scripts:ro" % os.path.join(QVBS_ROOT, "scripts").replace("\\", "/"), IMAGE, "python3", "/scripts/drn_to_umb.py",
		"--prop", GOAL_PROP]
	for drn, umb in conversions:
		cmd += ["/src/" + drn, "/dst/" + umb]
	p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
	results = [json.loads(line) for line in p.stdout.splitlines() if line.startswith("{")]
	if len(results) != len(conversions):
		sys.exit("%s: UMB conversion failed:\n%s" % (short, p.stderr[-2000:]))
	umb_of = {"/src/" + drn: umb for drn, umb in conversions}
	for r in results:
		if not r["ok"]:
			# Without a UMB file, tools cannot read the instance: leave it out.
			umb = umb_of[r["src"]]
			files = [f for f in files if f["file"] != umb]
			instances = [i for i in instances if umb not in i["files"]]
			for k in (umb, umb[:-len(".umb")] + ".drn.gz"):
				if os.path.exists(os.path.join(out_dir, k)):
					os.remove(os.path.join(out_dir, k))
			report.add("UMB conversion problems (instance left out)", "`%s` %s: %s" % (short, r["src"], r.get("error", "").split("\n")[0]))
		elif "_goal" not in r["labels"]:
			report.add("UMB conversion problems", "`%s` %s: no _goal label (labels: %s)" % (short, r["src"], r["labels"]))

	model = {
		"qvbs-schema": "model/2",
		"id": short,
		"name": v1["name"],
		"formalism": v1["type"],
		"version": v1["version"],
		"date": v1["date"],
		"version-history": [{"version": 1, "date": v1["date"], "notes": "Initial version."}],
		"authors": authors,
		"submitter": submitter,
		"source": v1["source"],
		"description": v1["description"] + " This model only exists as an explicit state space: one UMB file per instance (exact values), converted from the original DRN file.",
		"references": v1.get("references", []),
		"notes": v1.get("notes", ""),
		"original": {"language": "DRN"},
		"groups": sorted(set(MODEL_GROUPS[short])),
		"license": migrate_v1.LICENSE,
		"parameters": v1["parameters"],
		"properties": v1["properties"],
		"files": files,
		"instances": instances,
	}
	n = add_reference_results(model, refs, report)
	write_json(os.path.join(out_dir, "model.json"), model)
	return model, n


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--artifact", required=True, help="unpacked reproduce.zip (folder containing qcomp/ and scripts/)")
	ap.add_argument("--force", action="store_true", help="replace already imported models")
	args = ap.parse_args(argv)
	bench = os.path.join(args.artifact, "qcomp", "benchmarks")
	refs = load_json(os.path.join(args.artifact, "scripts", "internal", "reference_results.json"))
	community = load_json(os.path.join(args.artifact, "scripts", "data", "community24.json"))

	for short in JANI_MODELS + DRN_MODELS:
		d = os.path.join(QVBS_ROOT, "models", short)
		if os.path.exists(d):
			if not args.force:
				sys.exit("qvbs/models/%s already exists; pass --force to replace the imported models" % short)
			shutil.rmtree(d)

	# Groups.
	gpath = os.path.join(QVBS_ROOT, "groups.json")
	groups = load_json(gpath)
	known = {g["id"] for g in groups["groups"]}
	groups["groups"] += [g for g in NEW_GROUPS if g["id"] not in known]
	write_json(gpath, groups)

	report = migrate_v1.Report()
	counts = collections.OrderedDict((k, [0, 0]) for k in ["files", "open-parameter-values entries → instances",
		"files without open parameters or data → instances", "reference values", "runs"])
	summary = []
	for short in JANI_MODELS:
		m, n = import_jani_model(short, bench, refs, report, counts)
		summary.append((short, "JANI", len(m["instances"]), n))
		print("imported %-15s %3d instances, %3d reference results" % (short, len(m["instances"]), n), flush=True)
	for short in DRN_MODELS:
		m, n = import_drn_model(short, bench, refs, report)
		summary.append((short, "DRN + UMB", len(m["instances"]), n))
		print("imported %-15s %3d instances, %3d reference results" % (short, len(m["instances"]), n), flush=True)

	# Existing models: new family groups and the practitioners-set-2024 collection.
	in_set = {key.split(".")[0] for key in community}
	for short in sorted(os.listdir(os.path.join(QVBS_ROOT, "models"))):
		path = os.path.join(QVBS_ROOT, "models", short, "model.json")
		if not os.path.exists(path):
			continue
		m = load_json(path)
		wanted = set(m["groups"]) | (set(MODEL_GROUPS.get(short, [])) if short not in JANI_MODELS + DRN_MODELS else set())
		if short in in_set:
			wanted.add("suite:practitioners-set-2024")
		if wanted != set(m["groups"]):
			m["groups"] = sorted(wanted)
			write_json(path, m)
	for key in community:
		if not os.path.exists(os.path.join(QVBS_ROOT, "models", key.split(".")[0])):
			report.add("practitioners-set-2024 entries for models not in QVBS", "`%s`" % key)
	for short in JANI_MODELS + DRN_MODELS:
		m = load_json(os.path.join(QVBS_ROOT, "models", short, "model.json"))
		for p in m["parameters"]:
			if p["description"].strip() in ("", p["name"]) or p["description"].startswith("File parameter"):
				report.add("Metadata to complete", "`%s`: parameter %s has no real description" % (short, p["name"]))
		for p in m["properties"]:
			if not p["description"].strip():
				report.add("Metadata to complete", "`%s`: property %s has no description" % (short, p["name"]))
		missing = [i["id"] for i in m["instances"] if not i.get("reference-results")]
		if missing:
			report.add("Instances without reference results", "`%s`: %s" % (short, ", ".join(missing)))

	path = os.path.join(QVBS_ROOT, "import-pguide-report.md")
	lines = ["# Practitioner's Guide import report", "", "Generated by `scripts/import_pguide.py` from %s." % ARTIFACT_DOI, "",
		"| Model | Files | Instances | Reference results |", "|---|---|---|---|"]
	lines += ["| `%s` | %s | %d | %d |" % row for row in summary]
	for section, items in report.sections.items():
		if section.startswith("How QVBS 1 notes"):
			continue
		lines += ["", "## %s (%d)" % (section, len(items)), ""] + ["- " + i for i in items]
	with open(path, "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")
	build_catalogue.main([])
	print("see import-pguide-report.md")


if __name__ == "__main__":
	main()
