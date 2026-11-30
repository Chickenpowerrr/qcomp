"""Import the multi-objective reinforcement-learning benchmarks of 'Multi-Objective Statistical Model Checking using
Lightweight Strategy Sampling' (D'Argenio, Hartmanns, Wienhöft, van Wijk; QEST+FORMATS 2026;
artifact https://doi.org/10.5281/zenodo.19660159, CC-BY 4.0).

Usage: python qvbs/scripts/import_mosmc.py --models DIR [--force]

DIR is the artifact's 'benchmark/models' folder (from the artifact's Docker image). Nothing is downloaded.
Each model folder has model.modest, model.jani (without properties), constants.txt, properties.pctl and
reference_pareto.txt. The Pareto property of the Modest model is added to the JANI file as a JANI 'Multi'
property; the reference Pareto fronts become reference results ('claimed': the paper took them from model
insight or from probabilistic model checking). Also marks the paper's other benchmarks (care-home, mars-rover,
eajs, resource-gathering) with suite:mo-smc-2026. Writes qvbs/import-mosmc-report.md.
"""

import argparse
import datetime
import os
import re
import shutil
import sys

from qvbs_common import QVBS_ROOT, load_json, write_json, instance_id
import build_catalogue

DOI = "https://doi.org/10.5281/zenodo.19660159"
PAPER = "https://doi.org/10.48550/arXiv.2511.13460"
AUTHORS = [{"name": "Pedro R. D'Argenio"}, {"name": "Arnd Hartmanns"}, {"name": "Patrick Wienhöft"}, {"name": "Mark van Wijk"}]
FEATURE = "multi-objective-properties"
GROUPS = [
	{"id": "suite:mo-rl-environments", "kind": "suite", "name": "Multi-objective RL environments",
		"description": "Multi-objective reinforcement-learning environments modelled as MDPs for multi-objective statistical model checking.", "url": DOI},
	{"id": "suite:mo-smc-2026", "kind": "suite", "name": "Multi-objective SMC (QEST+FORMATS 2026)",
		"description": "Models in the benchmark set of 'Multi-Objective Statistical Model Checking using Lightweight Strategy Sampling'.", "url": PAPER},
	{"id": "family:deep-sea-treasure", "kind": "family", "name": "Deep sea treasure"},
	{"id": "family:fruit-tree", "kind": "family", "name": "Fruit tree"},
	{"id": "family:puddle-world", "kind": "family", "name": "Racetrack puddle world"},
]
BARTO = "https://doi.org/10.1016/0004-3702(94)00011-O"
PUDDLE = "https://proceedings.neurips.cc/paper_files/paper/1994/hash/ef50c335cca9f340bde656363ebd02fd-Abstract.html"
GARDNER = "https://doi.org/10.1038/scientificamerican0173-108"
PUDDLE_TEXT = ("A racetrack [1] in which the car has to reach the goal with limited `Fuel´, made multi-objective with the puddle-world reward scheme [2]: "
	"minimise the (normalised) number of steps and the (normalised) time spent in puddles.")
# folder -> (QVBS id, name, family, references, description, track width for the puddle worlds)
MODELS = {
	"breakable_bottle": ("breakable-bottles", "Breakable Bottles", None, ["https://doi.org/10.1016/J.ENGAPPAI.2021.104186"],
		"The breakable bottles environment [1]: an agent carries bottles that may break; it trades off broken bottles, delivered bottles and rest.", None),
	"deep_sea": ("deep-sea-treasure", "Deep Sea Treasure", "family:deep-sea-treasure", ["https://doi.org/10.1007/S10994-010-5232-5"],
		"The deep sea treasure environment [1]: a submarine trades off the time taken against the value of the treasure it reaches.", None),
	"deep_sea_probabilistic": ("deep-sea-treasure-probabilistic", "Deep Sea Treasure (Probabilistic)", "family:deep-sea-treasure", ["https://doi.org/10.1007/S10994-010-5232-5"],
		"A probabilistic version of the deep sea treasure environment [1].", None),
	"fruit_tree_2": ("fruit-tree-2", "Fruit Tree (2 Objectives)", "family:fruit-tree",
		["https://proceedings.neurips.cc/paper/2019/hash/4a46fbfca3f1465a27b210f4bdfe6ab3-Abstract.html"],
		"The fruit tree environment [1] with 2 objectives: the agent descends a tree of depth `D´ and collects a fruit with several nutrition values.", None),
	"fruit_tree_6": ("fruit-tree-6", "Fruit Tree (6 Objectives)", "family:fruit-tree",
		["https://proceedings.neurips.cc/paper/2019/hash/4a46fbfca3f1465a27b210f4bdfe6ab3-Abstract.html"],
		"The fruit tree environment [1] with 6 objectives: the agent descends a tree of depth `D´ and collects a fruit with several nutrition values.", None),
	"puddle_world_barto_big": ("puddle-world-barto-big", "Puddle World (Barto Big Track)", "family:puddle-world", [GARDNER, PUDDLE, BARTO], PUDDLE_TEXT + " Track from [3].", 30),
	"puddle_world_barto_small": ("puddle-world-barto-small", "Puddle World (Barto Small Track)", "family:puddle-world", [GARDNER, PUDDLE, BARTO], PUDDLE_TEXT + " Track from [3].", 35),
	"puddle_world_hansen": ("puddle-world-hansen", "Puddle World (Hansen Track)", "family:puddle-world", [GARDNER, PUDDLE], PUDDLE_TEXT, 69),
	"puddle_world_ring": ("puddle-world-ring", "Puddle World (Ring Track)", "family:puddle-world", [GARDNER, PUDDLE], PUDDLE_TEXT, 63),
	"puddle_world_river": ("puddle-world-river", "Puddle World (River Track)", "family:puddle-world", [GARDNER, PUDDLE], PUDDLE_TEXT, 50),
	"puddle_world_tiny": ("puddle-world-tiny", "Puddle World (Tiny Track)", "family:puddle-world", [GARDNER, PUDDLE], PUDDLE_TEXT, 5),
}
EXISTING = ["care-home", "mars-rover", "eajs", "resource-gathering"]


def binop(op, left, right):
	return {"op": op, "left": left, "right": right}


def objective(op, reward, reach):
	return {"exp": {"op": op, "exp": reward, "accumulate": ["steps"], "reach": reach}, "opt": "min" if op == "Emin" else "max"}


def multi_property(folder, width):
	"""The Modest property 'Pareto0' as a JANI Multi property (expected accumulated transient rewards until a goal)."""
	if width is not None:
		# multi(Xmin(S(s / Fuel), goals[y*W+x] || fuel <= 0), Xmin(S(puddleScore / Fuel), goals[y*W+x] || fuel <= 0))
		goal = binop("∨", {"op": "aa", "exp": "goals", "index": binop("+", binop("*", "y", width), "x")}, binop("≤", "fuel", 0))
		objs = [objective("Emin", binop("/", "s", "Fuel"), goal), objective("Emin", binop("/", "puddleScore", "Fuel"), goal)]
	elif folder in ("deep_sea", "deep_sea_probabilistic"):
		t = "time" if folder == "deep_sea" else "timeReward"
		goal = binop("=", "s", "Step")
		objs = [objective("Emin", t, goal), objective("Emax", "treasure", goal)]
	elif folder == "breakable_bottle":
		objs = [objective("Emin", "brokenBottles", "finished"), objective("Emax", "bottlesDelivered", "finished"), objective("Emax", "rest", "finished")]
	elif folder == "fruit_tree_2":
		objs = [objective("Emax", r, "finished") for r in ("a", "b")]
	else:
		objs = [objective("Emax", "r%d" % i, "finished") for i in range(1, 7)]
	return {"name": "pareto", "expression": {"op": "filter", "fun": "values", "states": {"op": "initial"},
		"values": {"op": "Multi", "type": "tradeoff", "properties": objs}}}


def describe_objective(o):
	exp = o["exp"]["exp"]
	reward = exp if isinstance(exp, str) else "%s / %s" % (exp["left"], exp["right"])
	return {"description": "expected accumulated %s" % reward, "direction": o["opt"]}


def parse_constants(line):
	vals = {}
	for part in filter(None, line.strip().split(",")):
		k, v = part.split("=")
		vals[k] = int(v) if re.fullmatch(r"-?\d+", v) else float(v)
	return vals


def parse_fronts(text):
	"""reference_pareto.txt -> {constants index: [points]}."""
	fronts, current = {}, None
	for line in text.splitlines():
		line = line.strip()
		m = re.match(r"property=\d+,constants=(\d+)", line)
		if m:
			current = int(m.group(1))
			fronts[current] = []
		elif line.startswith("(") and current is not None:
			fronts[current].append([float(x) for x in line.strip("()").split(",")])
	return fronts


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--models", required=True)
	ap.add_argument("--force", action="store_true")
	args = ap.parse_args(argv)
	today = datetime.date.today().isoformat()
	notes = []

	gpath = os.path.join(QVBS_ROOT, "groups.json")
	groups = load_json(gpath)
	known = {g["id"] for g in groups["groups"]}
	groups["groups"] += [g for g in GROUPS if g["id"] not in known]
	write_json(gpath, groups)

	for folder, (mid, name, family, refs, descr, width) in MODELS.items():
		src = os.path.join(args.models, folder)
		mdir = os.path.join(QVBS_ROOT, "models", mid)
		if os.path.exists(mdir):
			if not args.force:
				sys.exit("qvbs/models/%s exists; pass --force" % mid)
			shutil.rmtree(mdir)
		os.makedirs(mdir)
		shutil.copy2(os.path.join(src, "model.modest"), os.path.join(mdir, mid + ".modest"))
		jani = load_json(os.path.join(src, "model.jani"))
		prop = multi_property(folder, width)
		jani["properties"] = [prop]
		jani["features"] = list(jani.get("features", [])) + [FEATURE]
		write_json(os.path.join(mdir, mid + ".jani"), jani)
		with open(os.path.join(src, "constants.txt"), encoding="utf-8") as f:
			consts = [parse_constants(l) for l in f if l.strip()]
		with open(os.path.join(src, "reference_pareto.txt"), encoding="utf-8") as f:
			fronts = parse_fronts(f.read())
		params = list(consts[0])
		instances = []
		for i, valuation in enumerate(consts):
			inst = {"id": instance_id(mid, params, valuation), "parameters": valuation, "files": [mid + ".jani"]}
			if fronts.get(i):
				inst["reference-results"] = [{"property": "pareto", "value": {"points": fronts[i]}, "method": "claimed",
					"date": "2026-06-22",
					"note": "Reference Pareto front of the multi-objective SMC paper (%s), from insight into the model or from probabilistic model checking." % DOI}]
			instances.append(inst)
		objs = prop["expression"]["values"]["properties"]
		model = {
			"qvbs-schema": "model/2", "id": mid, "name": name, "formalism": "mdp", "version": 1, "date": today,
			"version-history": [{"version": 1, "date": today, "notes": "Imported from the multi-objective SMC artifact."}],
			"authors": AUTHORS, "submitter": {"name": "Mark van Wijk", "email": "mark.vanwijk@utwente.nl"},
			"source": PAPER,
			"description": descr + " Modelled in Modest for multi-objective statistical model checking [0].",
			"references": refs, "notes": "multi-objective RL environment",
			"original": {"language": "Modest"},
			"groups": sorted({"suite:mo-rl-environments", "suite:mo-smc-2026", "language:modest", "domain:planning"} | ({family} if family else set())),
			"license": "CC-BY-4.0",
			"parameters": [{"name": p, "kind": "open", "type": "positive integer", "description": "Model parameter %s" % p} for p in params],
			"properties": [{"name": "pareto", "type": "multi-objective",
				"description": "Pareto front of " + ", ".join("%s (%s)" % (o["description"], "minimise" if o["direction"] == "min" else "maximise") for o in map(describe_objective, objs)) + ".",
				"objectives": [describe_objective(o) for o in objs]}],
			"files": [{"file": mid + ".jani", "format": "jani", "requires": ["jani"] + ["jani:" + x for x in jani["features"]],
				"properties": ["pareto"], "original": {"language": "Modest", "files": [mid + ".modest"]},
				"note": "JANI file from the artifact (converted from the Modest model by the authors); the Pareto property was added from the Modest model's property 'Pareto0'."}],
			"instances": instances,
		}
		write_json(os.path.join(mdir, "model.json"), model)
		notes.append("`%s` (%d instances, %d reference fronts)" % (mid, len(instances), sum(1 for i in instances if "reference-results" in i)))

	for mid in EXISTING:
		path = os.path.join(QVBS_ROOT, "models", mid, "model.json")
		if os.path.exists(path):
			m = load_json(path)
			if "suite:mo-smc-2026" not in m["groups"]:
				m["groups"] = sorted(set(m["groups"]) | {"suite:mo-smc-2026"})
				write_json(path, m)

	lines = ["# Multi-objective SMC import report", "", "Generated by `scripts/import_mosmc.py` from %s." % DOI, "", "## Models", ""]
	lines += ["- " + n for n in notes]
	lines += ["", "## Notes", "",
		"- The JANI properties follow the Modest models' property `Pareto0`. The artifact's `properties.pctl` files for the puddle worlds do not match it "
		"(they use track width 50 for every track, lack the `fuel <= 0` condition in the first objective, and do not divide the rewards by `Fuel`).",
		"- Parameter descriptions are generic and should be completed.",
		"- Reference fronts are marked `claimed`: the paper took them from model insight or from probabilistic model checking.",
		"- The paper's PMC benchmarks care-home, mars-rover, eajs and resource-gathering are already in QVBS; they were added to `suite:mo-smc-2026`."]
	with open(os.path.join(QVBS_ROOT, "import-mosmc-report.md"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(lines) + "\n")
	build_catalogue.main([])


if __name__ == "__main__":
	main()
