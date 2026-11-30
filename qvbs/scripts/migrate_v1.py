"""Convert the QVBS 1 benchmark set (benchmarks/) into the QVBS 2 layout (qvbs/).

Usage: python qvbs/scripts/migrate_v1.py [--force]

Reads benchmarks/index.json and every benchmarks/<type>/<model>/index.json and writes
  qvbs/models/<model>/model.json   (+ a copy of all model files, original files and results/)
  qvbs/groups.json
  qvbs/migration-report.md
then rebuilds qvbs/catalogue.json. benchmarks/ is only read, never modified.
Re-running with --force regenerates everything from scratch and gives the same output.
"""

import argparse
import collections
import os
import re
import shutil
import sys

from qvbs_common import (QVBS_ROOT, METHOD_MEDAL, load_json, write_json, instance_id, same_valuation, valuation_extends)
import build_catalogue

classification = collections.Counter()  # (v1 note, value kind, method) -> count, for the report

REPO_ROOT = os.path.dirname(QVBS_ROOT)
V1_ROOT = os.path.join(REPO_ROOT, "benchmarks")

LICENSE = "CC-BY-4.0"

# ---------------------------------------------------------------- group seed data

KINDS = [
	{"id": "family", "name": "Family", "description": "Variants of the same system: different abstractions, formalisms or extensions of one case study."},
	{"id": "suite", "name": "Suite", "description": "The benchmark suite, case-study collection, competition or paper benchmark set a model comes from or is part of."},
	{"id": "domain", "name": "Application domain", "description": "The kind of system that is modelled."},
	{"id": "challenge", "name": "Challenge", "description": "What makes the model interesting or hard for tools."},
	{"id": "language", "name": "Original language", "description": "The modelling language the model was originally written in."},
]

SUITES = {  # v1 part-of name -> group id
	"the PRISM Benchmark Suite": "suite:prism-benchmark-suite",
	"the PRISM Case Studies": "suite:prism-case-studies",
	"the Twente Arberretum": "suite:twente-arberretum",
	"the IPPC 2006 Benchmark Set": "suite:ippc-2006",
	"the IPPC 2008 Benchmark Set": "suite:ippc-2008",
}
SUITE_PARENTS = [
	{"id": "suite:prism", "kind": "suite", "name": "PRISM", "description": "Models distributed with or published on the website of the PRISM model checker.", "url": "https://www.prismmodelchecker.org/"},
	{"id": "suite:ippc", "kind": "suite", "name": "International Probabilistic Planning Competition", "description": "Planning domains from the IPPC, translated from PPDDL."},
]
SUITE_PARENT_OF = {
	"suite:prism-benchmark-suite": "suite:prism",
	"suite:prism-case-studies": "suite:prism",
	"suite:ippc-2006": "suite:ippc",
	"suite:ippc-2008": "suite:ippc",
}

LANGUAGES = {  # v1 'original' -> (group id, display name, parent)
	"PRISM": ("language:prism", "PRISM", None),
	"PRISM-MA": ("language:prism-ma", "PRISM with Markov automata", "language:prism"),
	"PRISM-∞": ("language:prism-inf", "PRISM with unbounded variables", "language:prism"),
	"Modest": ("language:modest", "Modest", None),
	"Galileo": ("language:galileo", "Galileo (dynamic fault trees)", None),
	"GreatSPN": ("language:greatspn", "GreatSPN (generalised stochastic Petri nets)", None),
	"PPDDL": ("language:ppddl", "PPDDL", None),
	"PGCL": ("language:pgcl", "pGCL", None),
}

COLLECTIONS = [
	("suite:qcomp-2019", "QComp 2019", "Instances used in the performance evaluation of QComp 2019.", "competition/2019/benchmarks.html", "https://qcomp.org/competition/2019/"),
	("suite:qcomp-2020", "QComp 2020", "Instances used in the performance evaluation of QComp 2020.", "competition/2020/benchmarks.html", "https://qcomp.org/competition/2020/"),
]

DOMAINS = {
	"domain:protocol": ("Communication protocols", ["bluetooth", "brp", "brp-pta", "beb", "csma", "csma-pta", "csma_abst-pta", "echoring", "firewire", "firewire_abst", "firewire_dl", "firewire-pta", "firewire_abst-pta", "wlan", "wlan_dl", "wlan-large", "zeroconf", "zeroconf_dl", "zeroconf-pta", "repudiation_honest", "repudiation_malicious"]),
	"domain:distributed-algorithms": ("Randomised distributed algorithms", ["consensus", "herman", "ij", "leader_sync", "oscillators", "philosophers", "philosophers-mdp", "pnueli-zuck", "rabin"]),
	"domain:security": ("Security and privacy", ["bitcoin-attack", "crowds", "egl", "repudiation_honest", "repudiation_malicious"]),
	"domain:biology": ("Systems biology", ["hill-toggle", "majority", "mapk_cascade", "p53", "speed-ind", "toggle-switch"]),
	"domain:dependability": ("Dependability and fault trees", ["cabinets", "cluster", "embedded", "ftpp", "ftwc", "hecs", "mcs", "nand", "sf", "sms", "vgs"]),
	"domain:performance": ("Performance and queueing", ["breakdown-queues", "polling", "polling-system", "readers-writers", "reentrant-queues", "stream", "tandem"]),
	"domain:manufacturing": ("Manufacturing", ["fms", "flexible-manufacturing", "kanban"]),
	"domain:scheduling": ("Scheduling and power management", ["dpm", "eajs", "jobs"]),
	"domain:planning": ("Planning", ["blocksworld", "boxworld", "cdrive", "elevators", "exploding-blocksworld", "pacman", "random-predicates", "rectangle-tireworld", "resource-gathering", "tireworld", "triangle-tireworld", "zenotravel"]),
	"domain:synthetic": ("Synthetic and illustrative", ["coupon", "erlang", "haddad-monmege"]),
}

FAMILIES = {
	"family:firewire": ("IEEE 1394 FireWire root contention", ["firewire", "firewire_abst", "firewire_dl", "firewire-pta", "firewire_abst-pta"]),
	"family:zeroconf": ("IPv4 Zeroconf", ["zeroconf", "zeroconf_dl", "zeroconf-pta"]),
	"family:csma": ("IEEE 802.3 CSMA/CD", ["csma", "csma-pta", "csma_abst-pta"]),
	"family:wlan": ("IEEE 802.11 wireless LAN", ["wlan", "wlan_dl", "wlan-large"]),
	"family:brp": ("Bounded retransmission protocol", ["brp", "brp-pta"]),
	"family:philosophers": ("Dining philosophers", ["philosophers", "philosophers-mdp"]),
	"family:repudiation": ("Non-repudiation protocol", ["repudiation_honest", "repudiation_malicious"]),
	"family:muller-c-element": ("Genetic Muller C-element", ["majority", "speed-ind"]),
	"family:tireworld": ("Tireworld (IPPC)", ["tireworld", "rectangle-tireworld", "triangle-tireworld"]),
	"family:blocksworld": ("Blocksworld (IPPC)", ["blocksworld", "exploding-blocksworld"]),
	"family:workstation-cluster": ("Fault-tolerant workstation cluster", ["cluster", "ftwc"]),
}
CHALLENGES = {  # seeded from the QVBS 1 'challenge' and 'notes' fields
	"challenge:rare-event": ("Rare events", ["breakdown-queues", "cabinets", "ftpp", "hecs"]),
	"challenge:small-bisimulation-quotient": ("Small weak bisimulation quotient", ["cabinets", "ftpp", "hecs", "mcs", "sf", "sms"]),
	"challenge:long-time-bounds": ("Long time bounds", ["bitcoin-attack", "wlan-large"]),
	"challenge:partial-order-reduction": ("Partial order reduction", ["beb"]),
	"challenge:reward-bounded": ("Reward-bounded properties", ["resource-gathering"]),
	"challenge:adversarial-value-iteration": ("Adversarial for value iteration", ["haddad-monmege"]),
}
INFINITE_STATE = ("challenge:infinite-state", "Infinite state space")  # assigned to models with an '∞' state count

# ---------------------------------------------------------------- conversion helpers


def parse_person(s):
	m = re.fullmatch(r"\s*(.*?)\s*<([^>]*)>\s*", s)
	return {"name": m.group(1), "email": m.group(2)} if m else {"name": s.strip()}


def as_list(x):
	return x if isinstance(x, list) else [x]


def convert_value(v):
	if isinstance(v, dict) and "num" in v:
		return {"num": str(v["num"]), "den": str(v["den"]), "approx": v["approx"]}
	if isinstance(v, int) and not isinstance(v, bool) and abs(v) > 2 ** 53:
		return {"num": str(v), "den": "1", "approx": float(v)}
	return v


def classify(note, value):
	"""QVBS 1 note (e.g. 'Storm/hybrid/exact') -> tool, method, needs-review reason.

	Rules agreed by the maintainers (see DESIGN.md, "Migration from QVBS 1"):
	value iteration (even in exact arithmetic) is unsound; 'exact' is exact; 'sound' and any
	reported interval count as sound floating point; everything else is unsound iteration.
	"""
	parts = note.split("/")
	tool = {"name": parts[0]}
	if len(parts) > 1:
		tool["variant"] = parts[1:]
	variant = set(parts[1:])
	if "vi" in variant:
		method = "iterative-unsound"
	elif "exact" in variant:
		method = "exact"
	elif "sound" in variant or (isinstance(value, dict) and "lower" in value):
		method = "interval-float"
	else:
		method = "iterative-unsound"
	return tool, method, None


def statistics_from_states(states):
	out = []
	for s in states:
		note = s.get("note")
		entry = {"tool": re.split(r"[/,( ]", note)[0] if note else "unknown"}
		if note and note != entry["tool"]:
			entry["note"] = note
		entry["states"] = s["number"]
		out.append(entry)
	return out


def run_properties(run):
	return {g["property"] for g in run.get("data", []) if "property" in g}


def qcomp_models(page):
	path = os.path.join(REPO_ROOT, page)
	with open(path, encoding="utf-8") as f:
		return set(re.findall(r"index\.html#([A-Za-z0-9_-]+)", f.read()))


# ---------------------------------------------------------------- main conversion


class Report:
	def __init__(self):
		self.sections = collections.OrderedDict()

	def add(self, section, line):
		self.sections.setdefault(section, []).append(line)

	def write(self, path, counts):
		lines = ["# QVBS 1 → 2 migration report", "", "Generated by `scripts/migrate_v1.py`. Items below need a maintainer's decision.", "", "## Counts", ""]
		lines += ["| | QVBS 1 | QVBS 2 |", "|---|---|---|"]
		for name, (a, b) in counts.items():
			lines.append("| %s | %s | %s |" % (name, a, b))
		for section, items in self.sections.items():
			lines += ["", "## %s (%d)" % (section, len(items)), ""]
			lines += ["- " + i for i in items]
		with open(path, "w", encoding="utf-8", newline="\n") as f:
			f.write("\n".join(lines) + "\n")


def migrate_model(entry, groups_of, report, counts, v1_root=V1_ROOT, index=None):
	"""Convert one QVBS 1 model folder (v1_root/<type>/<short>) into qvbs/models/<short>. Also used by import_pguide.py,
	which passes a corrected copy of the folder's index.json as 'index'."""
	short, v1_dir = entry["short"], os.path.join(v1_root, entry["path"])
	m = index if index is not None else load_json(os.path.join(v1_dir, "index.json"))
	out_dir = os.path.join(QVBS_ROOT, "models", short)

	# Copy everything except the v1 metadata file.
	referenced = {"index.json"}
	shutil.copytree(v1_dir, out_dir, ignore=lambda d, names: ["index.json"] if os.path.samefile(d, v1_dir) else [])

	param_names = [p["name"] for p in m["parameters"]]
	prop_names = [p["name"] for p in m["properties"]]
	files, instances = [], []
	jani_prop_seen = set()

	for f in m["files"]:
		counts["files"][0] += 1
		jani = load_json(os.path.join(v1_dir, f["file"]))
		referenced.add(f["file"])
		originals = as_list(f["original-file"])
		referenced.update(originals)
		if jani.get("type") != m["type"]:
			report.add("JANI type differs from QVBS 1 type", "`%s/%s`: JANI says `%s`, index.json says `%s`" % (short, f["file"], jani.get("type"), m["type"]))
		jani_props = [p["name"] for p in jani.get("properties", [])]
		jani_prop_seen.update(jani_props)
		undocumented = [p for p in jani_props if p not in prop_names]
		if undocumented:
			report.add("JANI properties without metadata (not listed in v2)", "`%s/%s`: %s" % (short, f["file"], ", ".join(undocumented)))
		fpv = {v["name"]: v["value"] for v in f.get("file-parameter-values", [])}
		v2file = {
			"file": f["file"],
			"format": "jani",
		}
		if f["file"].endswith(".gz"):
			v2file["compression"] = "gzip"
		v2file.update({
			"requires": ["jani"] + ["jani:" + feat for feat in jani.get("features", [])],
			"properties": [p for p in prop_names if p in jani_props],
		})
		if fpv:
			v2file["file-parameter-values"] = fpv
		v2file["original"] = {"language": m["original"], "files": originals}
		if "conversion" in f:
			v2file["conversion"] = f["conversion"]
		files.append(v2file)
		counts["files"][1] += 1

		opvs = f.get("open-parameter-values", [])
		open_params = [p["name"] for p in m["parameters"] if p["kind"] == "open"]
		synthetic = not opvs and not open_params
		if synthetic:
			# A file without open parameters is an instance even if QVBS 1 lists no data for it.
			opvs = [{}]
		elif not opvs:
			report.add("Files without instances", "`%s/%s` has open parameters but no values for them" % (short, f["file"]))
		for opv in opvs:
			counter = "files without open parameters or data → instances" if synthetic else "open-parameter-values entries → instances"
			if not synthetic:
				counts[counter][0] += 1
			counts[counter][1] += 1
			valuation = dict(fpv)
			valuation.update({v["name"]: v["value"] for v in opv.get("values", [])})
			missing = [p for p in param_names if p not in valuation]
			if missing:
				report.add("Instances with unset parameters", "`%s/%s`: %s not set" % (short, f["file"], ", ".join(missing)))
			inst = {"id": instance_id(short, param_names, valuation), "parameters": {p: valuation[p] for p in param_names if p in valuation}, "files": [f["file"]]}
			if opv.get("states"):
				inst["characteristics"] = statistics_from_states(opv["states"])
			refs = []
			for r in opv.get("results", []):
				counts["reference values"][0] += 1
				value = convert_value(r["value"])
				tool, method, review = classify(r["note"], r["value"])
				classification[(r["note"], "interval" if isinstance(r["value"], dict) and "lower" in r["value"] else "value", method)] += 1
				ref = {"property": r["property"], "value": value, "method": method, "tool": tool, "note": r["note"]}
				if review:
					ref["needs-review"] = review
					report.add("Reference results needing review", "`%s` %s: %s" % (inst["id"], r["property"], review))
				if r["property"] not in prop_names:
					report.add("Reference results for unknown properties", "`%s` %s" % (inst["id"], r["property"]))
				refs.append(ref)
				counts["reference values"][1] += 1
			if refs:
				inst["reference-results"] = refs
			instances.append(inst)

	for p in prop_names:
		if p not in jani_prop_seen:
			report.add("Documented properties missing from all JANI files", "`%s`: %s" % (short, p))

	ids = collections.Counter(i["id"] for i in instances)
	for i, n in ids.items():
		if n > 1:
			report.add("Duplicate instance ids", "`%s` (%d times)" % (i, n))

	# Runs: match each run to an instance through its model file and parameter values.
	runs = []
	for r in m.get("results", []):
		counts["runs"][0] += 1
		path = r if isinstance(r, str) else r["file"]
		run = load_json(os.path.join(v1_dir, path))
		rfile = os.path.basename(run["file"])
		v1file = next((f for f in m["files"] if f["file"] == rfile), None)
		if v1file is None:  # runs on the original (e.g. PRISM) files
			v1file = next((f for f in m["files"] if rfile in as_list(f["original-file"])), None)
		if v1file is not None:
			rfile = v1file["file"]
		valuation = {v["name"]: v["value"] for v in (v1file or {}).get("file-parameter-values", [])}
		valuation.update({v["name"]: v["value"] for v in run.get("open-parameter-values", [])})
		cands = [i for i in instances if rfile in i["files"]]
		match = [i for i in cands if same_valuation(i["parameters"], valuation)]
		if not match:
			match = [i for i in cands if valuation_extends(i["parameters"], valuation)]
		inst_id = match[0]["id"] if len(match) == 1 else None
		if inst_id is None:
			report.add("Runs not matched to an instance", "`%s/%s` (%s)" % (short, path, "ambiguous" if match else "no instance with these parameter values"))
		entry_out = {"file": path.replace("\\", "/"), "instance": inst_id}
		if isinstance(r, dict) and r.get("reference"):
			entry_out["reference"] = True
		runs.append(entry_out)
		counts["runs"][1] += 1
		# Link reference results to the run that most likely produced them.
		if inst_id:
			inst = match[0]
			rprops, rvariant = run_properties(run), set(run["tool"].get("variant", []))
			for ref in inst.get("reference-results", []):
				if "run" in ref or ref["tool"]["name"] != run["tool"]["name"] or ref["property"] not in rprops:
					continue
				if set(ref["tool"].get("variant", [])) != rvariant:
					continue
				ref["run"] = entry_out["file"]
				ref["tool"]["version"] = run["tool"]["version"]
				ref["tool"]["command"] = run["command"]
				ref["date"] = run["date"]

	# Group membership.
	groups = list(groups_of.get(short, []))
	if m.get("part-of"):
		groups.append(SUITES[m["part-of"]["name"]])
	if m["original"] in LANGUAGES:
		groups.append(LANGUAGES[m["original"]][0])
	if any(s.get("states") == "∞" for i in instances for s in i.get("characteristics", [])):
		groups.append(INFINITE_STATE[0])

	model = collections.OrderedDict()
	model["qvbs-schema"] = "model/2"
	model["id"] = short
	model["name"] = m["name"]
	model["formalism"] = m["type"]
	model["version"] = m["version"]
	model["date"] = m["date"]
	if "version-history" in m:
		history, prev = [], 0
		for h in m["version-history"]:
			v = h.get("version")
			if v is None:
				v = min(prev + 1, m["version"])
				report.add("Inferred values", "`%s`: version-history entry of %s has no version; set to %d" % (short, h["date"], v))
			history.append({"version": v, "date": h["date"], "notes": h["notes"]})
			prev = v
		model["version-history"] = history
	model["authors"] = [parse_person(a) for a in as_list(m["author"])]
	if m.get("submitter"):
		model["submitter"] = parse_person(m["submitter"])
	else:
		model["submitter"] = model["authors"][0]
		report.add("Metadata to complete", "`%s`: no submitter; set to the first author (%s)" % (short, model["authors"][0]["name"]))
	model["source"] = m["source"]
	model["description"] = m["description"]
	for key in ("references", "notes", "challenge"):
		if key in m:
			model[key] = m[key]
	model["original"] = {"language": m["original"]}
	model["groups"] = sorted(set(groups))
	model["license"] = LICENSE
	model["parameters"] = m["parameters"]
	model["properties"] = m["properties"]
	model["files"] = files
	model["instances"] = instances
	if runs:
		model["runs"] = runs
	write_json(os.path.join(out_dir, "model.json"), model)

	# Files in the folder that index.json does not mention (copied anyway).
	for name in sorted(os.listdir(v1_dir)):
		if os.path.isfile(os.path.join(v1_dir, name)) and name not in referenced:
			report.add("Files not referenced by index.json (copied)", "`%s/%s`" % (short, name))
	return m


def main():
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--force", action="store_true", help="overwrite an existing qvbs/models and qvbs/groups.json")
	args = ap.parse_args()

	models_dir = os.path.join(QVBS_ROOT, "models")
	if os.path.exists(models_dir):
		if not args.force:
			sys.exit("qvbs/models already exists; pass --force to regenerate it from benchmarks/ (hand edits in qvbs/models are lost).")
		# Data that did not come from QVBS 1 (e.g. computed statistics, which carry a date) would be lost.
		for mid in sorted(os.listdir(models_dir)):
			path = os.path.join(models_dir, mid, "model.json")
			if os.path.exists(path) and any("date" in s for i in load_json(path)["instances"] for s in i.get("characteristics", [])):
				sys.exit("qvbs/models/%s contains data added after the migration (e.g. computed statistics); refusing to overwrite it. "
					"The migration is a one-time step; edit qvbs/models directly instead." % mid)
		shutil.rmtree(models_dir)

	index = load_json(os.path.join(V1_ROOT, "index.json"))
	shorts = {e["short"] for e in index}
	report = Report()
	counts = collections.OrderedDict((k, [0, 0]) for k in ["models", "files", "open-parameter-values entries → instances", "files without open parameters or data → instances", "reference values", "runs"])

	groups_of = collections.defaultdict(list)
	seeded = []
	for table in (FAMILIES, DOMAINS, CHALLENGES):
		for gid, (name, members) in table.items():
			seeded.append((gid, name))
			for s in members:
				if s not in shorts:
					report.add("Seed tables mention unknown models", "`%s` in `%s`" % (s, gid))
				groups_of[s].append(gid)
	for gid, name, desc, page, url in COLLECTIONS:
		for s in sorted(qcomp_models(page)):
			if s in shorts:
				groups_of[s].append(gid)
			else:
				report.add("Seed tables mention unknown models", "`%s` in `%s`" % (s, gid))

	part_of_urls = {}
	for e in index:
		counts["models"][0] += 1
		m = migrate_model(e, groups_of, report, counts)
		if m.get("part-of"):
			part_of_urls[SUITES[m["part-of"]["name"]]] = (m["part-of"]["name"], m["part-of"]["url"])
		counts["models"][1] += 1

	# groups.json
	groups = list(SUITE_PARENTS)
	for gid in sorted(part_of_urls):
		name, url = part_of_urls[gid]
		g = {"id": gid, "kind": "suite", "name": re.sub(r"^the ", "", name), "url": url}
		if gid in SUITE_PARENT_OF:
			g["parent"] = SUITE_PARENT_OF[gid]
		groups.append(g)
	for gid, name, desc, page, url in COLLECTIONS:
		groups.append({"id": gid, "kind": "suite", "name": name, "description": desc, "url": url})
	for table in (FAMILIES, DOMAINS, CHALLENGES):
		for gid, (name, members) in table.items():
			groups.append({"id": gid, "kind": gid.split(":")[0], "name": name})
	groups.append({"id": INFINITE_STATE[0], "kind": "challenge", "name": INFINITE_STATE[1]})
	for orig, (gid, name, parent) in LANGUAGES.items():
		g = {"id": gid, "kind": "language", "name": name}
		if parent:
			g["parent"] = parent
		groups.append(g)
	write_json(os.path.join(QVBS_ROOT, "groups.json"), {"qvbs-schema": "groups/2", "kinds": KINDS, "groups": groups})
	# CPU benchmark ratings, used by the website to scale run times.
	shutil.copy2(os.path.join(V1_ROOT, "cpu-data.json"), os.path.join(QVBS_ROOT, "cpu-data.json"))

	for (note, kind, method), n in sorted(classification.items()):
		report.add("How QVBS 1 notes were classified (for information)", "`%s` (%s) → `%s` (%s): %d" % (note, kind, method, METHOD_MEDAL[method], n))

	report.write(os.path.join(QVBS_ROOT, "migration-report.md"), counts)
	build_catalogue.main([])

	for name, (a, b) in counts.items():
		note = "" if a == b else ("   (new in v2)" if a == 0 else "   <-- differs")
		print("%-50s v1 %5d   v2 %5d%s" % (name, a, b, note))


if __name__ == "__main__":
	main()
