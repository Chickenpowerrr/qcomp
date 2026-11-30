"""Import the stochastic game benchmarks of QComp 2023 (https://doi.org/10.5281/zenodo.7831409, CC-BY 4.0).

Usage: python qvbs/scripts/import_games.py --package DIR [--force]

DIR contains the archive's 'evaluation' folder (models/, instances.json, data.json). Nothing is downloaded.
Models stay in PRISM-games format; each property records its coalition (rPATL <<players>>).
Reference results come from the package's tool runs (data.json): PET (sound, precision 1e-6) and PRISM-games
(explicit value iteration). Writes qvbs/import-games-report.md.
"""

import argparse
import collections
import datetime
import os
import re
import shutil
import sys

from qvbs_common import QVBS_ROOT, load_json, write_json, instance_id
import convert_prism

DOI = "https://doi.org/10.5281/zenodo.7831409"
SUBMITTER = {"name": "Tobias Meggendorfer"}
GROUP = {"id": "suite:qcomp-2023-games", "kind": "suite", "name": "QComp 2023 stochastic games",
	"description": "Turn-based stochastic games of the QComp 2023 stochastic games category.", "url": DOI}
# model file (relative to models/) -> (QVBS id, name, file parameter name or None, domain)
MODELS = {
	"avoid/avoid.prism": ("avoid-game", "Avoid the Observer (Game)", None, "domain:security"),
	"dice/dice.prism": ("dice-game", "Dice Game", None, "domain:synthetic"),
	"hallway_human/hallway_human.prism": ("hallway-human-game", "Hallway with a Human (Game)", None, "domain:planning"),
	"handcrafted/BigMec.prism": ("bigmec-game", "Big MEC (Game)", None, "domain:synthetic"),
	"handcrafted/ManyMecs.prism": ("manymecs-game", "Many MECs (Game)", None, "domain:synthetic"),
	"investors/investors2.prism": ("investors-game", "Futures Market Investors (Game)", "N", "domain:planning"),
	"investors/investors3.prism": ("investors-game", "Futures Market Investors (Game)", "N", "domain:planning"),
	"safe_nav/safe_nav8x8_A.prism": ("safe-nav-game", "Safe Navigation (Game)", "variant", "domain:planning"),
	"safe_nav/safe_nav8x8_B.prism": ("safe-nav-game", "Safe Navigation (Game)", "variant", "domain:planning"),
	"safe_nav/safe_nav8x8_C.prism": ("safe-nav-game", "Safe Navigation (Game)", "variant", "domain:planning"),
	"safe_nav/safe_nav8x8_D.prism": ("safe-nav-game", "Safe Navigation (Game)", "variant", "domain:planning"),
}
FAMILY = {"bigmec-game": "challenge:end-components", "manymecs-game": "challenge:end-components"}


def read(path):
	with open(path, encoding="utf-8", errors="replace") as f:
		return f.read()


def named_properties(text, default_name):
	"""(name, property) pairs; unnamed properties get default_name."""
	text = re.sub(r"//[^\n]*", "", text)
	out = []
	for stmt in re.split(r";|\n\s*\n", text):
		stmt = stmt.strip()
		if not stmt:
			continue
		m = re.match(r'"([^"]+)"\s*:\s*(.*)$', stmt, re.S)
		out.append((m.group(1), m.group(2).strip()) if m else (default_name, " ".join(stmt.split())))
	return out


def file_param_value(name, path):
	stem = os.path.basename(path)[:-len(".prism")]
	if name == "N":
		return int(re.findall(r"\d+", stem)[-1])
	return stem.rsplit("_", 1)[-1]


def tool_result(entry, tool):
	"""The tool's value as a number, bool or {lower, upper}; None if it did not finish."""
	r = entry.get("tools", {}).get(tool, {}).get("result", {})
	if r.get("type") != "terminated":
		return None
	v = str((r.get("outcome") or {}).get("result")).strip()
	if v.lower() in ("true", "false"):
		return v.lower() == "true"
	m = re.fullmatch(r"\[([^,]+),([^\]]+)\]", v)
	try:
		if m:
			lo, hi = float(m.group(1)), float(m.group(2))
			return lo if lo == hi else {"lower": lo, "upper": hi}
		return float(v)
	except ValueError:
		return None


# tool key in data.json -> (method, tool record, precision); the first two are sound
TOOLS = [
	("pet", "interval-float", {"name": "PET", "variant": ["ssg", "precision 1e-6"]}, {"absolute": 1e-6}),
	("prism-games-extension-ii", "interval-float", {"name": "PRISM-games", "variant": ["explicit", "interval iteration"]}, None),
	("prism-games-explicit", "iterative-unsound", {"name": "PRISM-games", "variant": ["explicit", "value iteration"]}, None),
	("prism-games-mtbdd", "iterative-unsound", {"name": "PRISM-games", "variant": ["mtbdd", "value iteration"]}, None),
]


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--package", required=True)
	ap.add_argument("--force", action="store_true")
	args = ap.parse_args(argv)
	ev = os.path.join(args.package, "evaluation")
	today = datetime.date.today().isoformat()
	instances = load_json(os.path.join(ev, "instances.json"))
	data = {d["key"]: d for d in load_json(os.path.join(ev, "data.json"))}
	notes = collections.defaultdict(list)

	gpath = os.path.join(QVBS_ROOT, "groups.json")
	groups = load_json(gpath)
	if GROUP["id"] not in {g["id"] for g in groups["groups"]}:
		groups["groups"].append(GROUP)
		write_json(gpath, groups)

	models = collections.OrderedDict()
	for rel, (mid, name, fparam, domain) in MODELS.items():
		m = models.get(mid)
		if m is None:
			mdir = os.path.join(QVBS_ROOT, "models", mid)
			if os.path.exists(mdir):
				if not args.force:
					sys.exit("qvbs/models/%s exists; pass --force" % mid)
				shutil.rmtree(mdir)
			os.makedirs(mdir)
			m = models[mid] = {"dir": mdir, "name": name, "fparam": fparam, "domain": domain, "files": [], "props": collections.OrderedDict(),
				"prop_files": {}, "params": ([fparam] if fparam else []), "instances": collections.OrderedDict()}
		src = os.path.join(ev, "models", rel)
		shutil.copy2(src, os.path.join(m["dir"], os.path.basename(rel)))
		consts = re.findall(r"^\s*const\s+(?:int|double|bool)?\s*([A-Za-z_]\w*)\s*;", read(src), re.M)
		for c in consts:
			if c not in m["params"]:
				m["params"].append(c)
		m["files"].append((os.path.basename(rel), {fparam: file_param_value(fparam, rel)} if fparam else {}))

	for inst in instances:
		rel = os.path.relpath(inst["model"], "models").replace("\\", "/")
		if rel not in MODELS:
			notes["Instances for models not in the table"].append("`%s`" % inst["key"])
			continue
		mid = MODELS[rel][0]
		m = models[mid]
		pfile = os.path.basename(inst["prop"])
		if pfile not in m["prop_files"]:
			shutil.copy2(os.path.join(ev, inst["prop"]), os.path.join(m["dir"], pfile))
			m["prop_files"][pfile] = named_properties(read(os.path.join(ev, inst["prop"])), "goal")
			for pname, pstr in m["prop_files"][pfile]:
				coalition = re.match(r"\s*<<([^>]*)>>", pstr)
				m["props"][pname] = {"name": pname, "type": "prob-reach" if re.search(r">>\s*P", pstr) else "exp-reward",
					"description": pstr, "coalition": [p.strip() for p in coalition.group(1).split(",")] if coalition else []}
		fpv = dict(next(f[1] for f in m["files"] if f[0] == os.path.basename(rel)))
		valuation = dict(fpv)
		for k, v in inst.get("constants", {}).items():
			valuation[k] = int(v) if re.fullmatch(r"-?\d+", str(v)) else float(v)
		iid = instance_id(mid, m["params"], valuation)
		qi = m["instances"].setdefault(iid, {"id": iid, "parameters": {p: valuation[p] for p in m["params"] if p in valuation},
			"files": [os.path.basename(rel)], "reference-results": []})
		entry = data.get(inst["key"], {})
		prop_name = m["prop_files"][pfile][0][0]
		found = False
		for key, method, tool, precision in TOOLS:
			v = tool_result(entry, key)
			if v is None:
				continue
			r = {"property": prop_name, "value": v, "method": method, "tool": dict(tool), "date": "2023-04-15",
				"note": "From the QComp 2023 stochastic games evaluation (%s)." % DOI}
			if precision:
				r["precision"] = precision
			qi["reference-results"].append(r)
			found = True
			if method == "iterative-unsound" and any(x["tool"]["name"] == "PRISM-games" for x in qi["reference-results"][:-1]):
				qi["reference-results"].pop()  # one unsound PRISM-games value per instance is enough
		if not found:
			notes["Instances without a result in data.json"].append("`%s` (%s)" % (iid, inst["key"]))

	listed = {os.path.relpath(i["model"], "models").replace("\\", "/") for i in instances}
	for rel, (mid, *_rest) in MODELS.items():
		if rel in listed:
			continue
		m = models[mid]
		props = sorted(f for f in os.listdir(os.path.join(ev, "models", os.path.dirname(rel))) if f.endswith(".props"))
		for pfile in props:
			shutil.copy2(os.path.join(ev, "models", os.path.dirname(rel), pfile), os.path.join(m["dir"], pfile))
			m["prop_files"][pfile] = named_properties(read(os.path.join(ev, "models", os.path.dirname(rel), pfile)), "goal")
			for pname, pstr in m["prop_files"][pfile]:
				coalition = re.match(r"\s*<<([^>]*)>>", pstr)
				m["props"][pname] = {"name": pname, "type": "prob-reach" if re.search(r">>\s*P", pstr) else "exp-reward",
					"description": pstr, "coalition": [p.strip() for p in coalition.group(1).split(",")] if coalition else []}
		fpv = dict(next(f[1] for f in m["files"] if f[0] == os.path.basename(rel)))
		iid = instance_id(mid, m["params"], fpv)
		m["instances"].setdefault(iid, {"id": iid, "parameters": fpv, "files": [os.path.basename(rel)], "reference-results": []})
		notes["Instances without a result in data.json"].append("`%s` (not in instances.json; no tool finished)" % iid)

	for mid, m in models.items():
		pfiles = [{"file": f, "language": "prism"} for f in m["prop_files"]]
		files = []
		for fname, fpv in m["files"]:
			e = {"file": fname, "format": "prism-games", "requires": ["prism-games"], "properties": list(m["props"]), "property-files": pfiles}
			if fpv:
				e["file-parameter-values"] = fpv
			files.append(e)
		insts = []
		for qi in m["instances"].values():
			if not qi["reference-results"]:
				del qi["reference-results"]
			insts.append(qi)
		used = {k for i in insts for k in i["files"]}
		files = [f for f in files if f["file"] in used] or files
		model = {
			"qvbs-schema": "model/2", "id": mid, "name": m["name"], "formalism": "smg", "version": 1, "date": today,
			"version-history": [{"version": 1, "date": today, "notes": "Imported from the QComp 2023 stochastic games category."}],
			"authors": [SUBMITTER], "submitter": SUBMITTER, "source": DOI,
			"description": "Turn-based stochastic game from the QComp 2023 stochastic games category [0], in PRISM-games format.",
			"references": [], "original": {"language": "PRISM-games"},
			"groups": sorted({"suite:qcomp-2023-games", m["domain"]} | ({FAMILY[mid]} if mid in FAMILY else set())), "license": "CC-BY-4.0",
			"parameters": [{"name": p, "kind": "file" if p == m["fparam"] else "open", "type": "integer" if p != "variant" else "in {A, B, C, D}",
				"description": "Model parameter %s" % p} for p in m["params"]],
			"properties": list(m["props"].values()), "files": files, "instances": insts,
		}
		write_json(os.path.join(m["dir"], "model.json"), model)
		notes["Models"].append("`%s`: %d instances, %d reference results" % (mid, len(insts), sum(len(i.get("reference-results", [])) for i in insts)))
		notes["Metadata to complete"].append("`%s`: authors and description (set to the package's creator)" % mid)

	notes["Not imported"].append("`task_graph/task_graph6.prism`: open constants k1 and k2 without values in the package")
	notes["Not imported"].append("`minigrid/square_2_adv_with_walls.prism`: no tool finished it (QComp 2023 tools; Storm 2.0.0 could not build it for the UMB export)")
	lines = ["# Stochastic games import report", "", "Generated by `scripts/import_games.py` from %s." % DOI]
	for section, items in notes.items():
		lines += ["", "## %s (%d)" % (section, len(items)), ""] + ["- " + i for i in items]
	with open(os.path.join(QVBS_ROOT, "import-games-report.md"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")
	# Tools read UMB: export each instance (the PRISM-games files stay as the originals).
	convert_prism.main(["--models", ",".join(models)])
	print("\n".join(notes["Models"]))


if __name__ == "__main__":
	main()
