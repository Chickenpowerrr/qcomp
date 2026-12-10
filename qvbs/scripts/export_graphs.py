"""Export drawings of the models of the regression tests: regression/graphs/<instance>.json, drawn by regression.html.

Usage: python qvbs/scripts/export_graphs.py [--tests a,b] [--max-states 30] [--dry-run]

For the instance of every test in regression/tests.json, Storm (in the Docker image qvbs-characteristics:2) builds the
model exactly with state valuations, action names, labels and rewards, and exports it as DRN. A test whose instance is
too large to draw (more than --max-states states) names smaller values of the model's open parameters in its
"drawing-parameters" (e.g. N=5 instead of N=20); the drawing uses them, and the page says so. Graphviz (dot, in the same
image) lays the graph out; the file keeps the positions, so the page only draws:

- states: their variable values (location names for automata with several locations), labels, state rewards and, for
  CTMCs, exit rates; the initial states are marked;
- for nondeterministic models, each action with several successors is a point with the action's name (and its rewards);
  actions with one successor are a single edge; for Markov chains, edges carry probabilities or rates;
- property-labels: the labels each property of the tests uses (e.g. "goal"), whose states the page highlights.

Values are exact (fractions as Storm writes them). Rebuild regression.json afterwards (build_catalogue.py; this script
does it). Writes qvbs/reports/regression-graphs-report.md.
"""

import argparse
import json
import os
import re
import shlex
import sys
import tempfile

from qvbs_common import (QVBS_ROOT, load_json, write_json, write_report, model_ids, model_dir, constant_string, known_states,
	local_files, run_in_docker, error_line, use_collection)
import build_catalogue

IMAGE = os.environ.get("QVBS_IMAGE", "qvbs-characteristics:2")
GRAPHS = os.path.join(QVBS_ROOT, "regression", "graphs")
NONDETERMINISTIC = {"mdp", "ma", "pomdp", "tsg", "pmdp", "ctmdp", "imdp"}
POINTS = 72  # Graphviz sizes are in inches, positions in points
MODEL_DIRS = {}  # model id -> its folder, in either collection


# ------------------------------------------------------------ DRN

def parse_drn(text):
	"""The parts of an exact DRN file that a drawing needs: type, reward model names, and per state its id, exit rate,
	rewards, labels, valuation (the comment Storm writes with --buildstateval) and choices (action, rewards, branches)."""
	g = {"type": None, "rewards": [], "states": []}
	section, state = None, None
	for raw in text.splitlines():
		line = raw.strip()
		if not line or (line.startswith("//") and not line.startswith("//[")):
			continue
		if line.startswith("@"):
			section = line[1:]
			if section.startswith("type:"):
				g["type"] = section.split(":", 1)[1].strip().lower()
			continue
		if section == "reward_models":
			g["rewards"] = line.split()
			continue
		if section != "model":
			continue
		m = re.match(r"^state (\d+)(?: !(\S+))?(?: \[([^\]]*)\])?(.*)$", line)
		if m:
			state = {"id": int(m.group(1)), "labels": m.group(4).split(), "choices": [], "valuation": {}}
			if m.group(2):
				state["exit-rate"] = m.group(2)
			if m.group(3) is not None:
				state["rewards"] = [r.strip() for r in m.group(3).split(",")]
			g["states"].append(state)
			continue
		if line.startswith("//["):
			for item in line[3:].rstrip("]").split("\t& "):
				item = item.strip()
				if "=" in item:
					k, v = item.split("=", 1)
					state["valuation"][k] = v
				elif item.startswith("!"):
					state["valuation"][item[1:]] = "false"
				elif item:
					state["valuation"][item] = "true"
			continue
		m = re.match(r"^action (\S+)(?: \[([^\]]*)\])?$", line)
		if m:
			choice = {"action": None if m.group(1) == "__NOLABEL__" else m.group(1), "branches": []}
			if m.group(2) is not None:
				choice["rewards"] = [r.strip() for r in m.group(2).split(",")]
			state["choices"].append(choice)
			continue
		m = re.match(r"^(\d+) : (\S+)$", line)
		if m:
			state["choices"][-1]["branches"].append((int(m.group(1)), m.group(2)))
	return g


# ------------------------------------------------------------ JANI

def jani_variables(jani):
	"""The names of the model's (non-transient) variables, and per automaton with several locations its location names."""
	names = [v["name"] for v in jani.get("variables", []) if not v.get("transient")]
	locations = {}
	for a in jani.get("automata", []):
		names += [v["name"] for v in a.get("variables", []) if not v.get("transient")]
		if len(a.get("locations", [])) > 1:
			locations["_loc_" + a["name"]] = (a["name"], [loc["name"] for loc in a["locations"]])
	return names, locations


def identifiers(e):
	"""All strings in a JANI expression: variable, constant and label names."""
	if isinstance(e, str):
		yield e
	elif isinstance(e, dict):
		for k, v in e.items():
			if k not in ("op", "fun", "comment"):
				yield from identifiers(v)
	elif isinstance(e, list):
		for x in e:
			yield from identifiers(x)


def property_labels(jani, props, labels):
	"""Per property, the labels of the model that it names (e.g. its goal), in the order of the property."""
	out = {}
	for p in jani.get("properties", []):
		if p["name"] in props:
			seen = []
			for x in identifiers(p["expression"]):
				if x in labels and x not in seen and x not in ("init", "deadlock"):
					seen.append(x)
			out[p["name"]] = seen
	return out


# ------------------------------------------------------------ the drawing

def state_text(s, names, locations):
	"""The variable values of a state, e.g. "s=1" or "x=2, y=0, proc=waiting"."""
	parts = []
	for k, v in s["valuation"].items():
		if k in locations:
			aut, locs = locations[k]
			parts.append("%s=%s" % (aut, locs[int(v)] if v.isdigit() and int(v) < len(locs) else v))
		elif k in names:
			parts.append("%s=%s" % (k, v))
	return ", ".join(parts)


def nonzero(names, values):
	return {n: v for n, v in zip(names, values or []) if v not in ("0", "0.0")}


def reward_text(rewards):
	return ", ".join("%s %s" % (n, v) for n, v in rewards.items())


def dot_source(g, formalism, names, locations):
	"""The Graphviz input: states, action points and edges, with the labels the page draws (so that dot leaves room)."""
	q = lambda s: '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
	lines = ["digraph model {", "\trankdir=LR; nodesep=0.35; ranksep=0.55;",
		'\tnode [shape=ellipse fontname="Helvetica" fontsize=11 margin="0.06,0.02"];',
		'\tedge [fontname="Helvetica" fontsize=10 arrowsize=0.6];']
	nondet = formalism in NONDETERMINISTIC
	for s in g["states"]:
		label = state_text(s, names, locations) or str(s["id"])
		r = nonzero(g["rewards"], s.get("rewards"))
		if r:
			label += "\n" + reward_text(r)
		lines.append("\ts%d [label=%s];" % (s["id"], q(label)))
	for s in g["states"]:
		for k, c in enumerate(s["choices"]):
			r = nonzero(g["rewards"], c.get("rewards"))
			act = " ".join(x for x in [c["action"] or "", "(%s)" % reward_text(r) if r else ""] if x)
			if nondet and len(c["branches"]) > 1:
				lines.append('\tc%d_%d [shape=point width=0.07];' % (s["id"], k))
				lines.append("\ts%d -> c%d_%d [label=%s arrowhead=none];" % (s["id"], s["id"], k, q(act)))
				for t, p in c["branches"]:
					lines.append("\tc%d_%d -> s%d [label=%s];" % (s["id"], k, t, q(p)))
			else:
				for t, p in c["branches"]:
					text = act if nondet else " ".join(x for x in [p, act] if x)
					lines.append("\ts%d -> s%d [label=%s];" % (s["id"], t, q(text)))
	lines.append("}")
	return "\n".join(lines) + "\n"


def drawing(g, layout, formalism, names, locations):
	"""The drawing for the page: positions from dot's JSON output, with y pointing down, in points."""
	x0, y0, x1, y1 = (float(v) for v in layout["bb"].split(","))
	flip = lambda x, y: [round(float(x) - x0, 1), round(y1 - float(y), 1)]
	objects = layout.get("objects", [])
	by_name = {o["name"]: o for o in objects}
	states = []
	for s in g["states"]:
		o = by_name["s%d" % s["id"]]
		x, y = o["pos"].split(",")
		e = {"id": s["id"], "pos": flip(x, y), "size": [round(float(o["width"]) * POINTS, 1), round(float(o["height"]) * POINTS, 1)],
			"text": o["label"].replace("\\n", "\n"), "values": {k: v for k, v in s["valuation"].items() if k in names or k in locations},
			"labels": s["labels"]}
		r = nonzero(g["rewards"], s.get("rewards"))
		if r:
			e["rewards"] = r
		if "exit-rate" in s:
			e["exit-rate"] = s["exit-rate"]
		states.append(e)
	points = []
	for o in objects:
		if o["name"].startswith("c"):
			x, y = o["pos"].split(",")
			points.append(flip(x, y))
	edges = []
	for ed in layout.get("edges", []):
		parts = ed["pos"].split(" ")
		end = None
		if parts[0].startswith("e,"):
			end = flip(*parts[0][2:].split(","))
			parts = parts[1:]
		e = {"path": [flip(*p.split(",")) for p in parts], "to-point": objects[ed["head"]]["name"].startswith("c")}
		if end:
			e["end"] = end
		if ed.get("label"):
			e["label"] = ed["label"]
			e["label-pos"] = flip(*ed["lp"].split(","))
		edges.append(e)
	return {"size": [round(x1 - x0, 1), round(y1 - y0, 1)], "states": states, "points": points, "edges": edges}


# ------------------------------------------------------------ running

def build_drn(model, inst, jani_file, tmp, args):
	"""Storm's exact DRN export of an instance, parsed; or (None, error)."""
	mdir = MODEL_DIRS[model["id"]]
	unpack, storm_file = "", jani_file
	if jani_file.endswith(".gz"):
		storm_file = "/tmp/" + os.path.basename(jani_file)[:-len(".gz")]
		unpack = "gunzip -c %s > %s && " % (shlex.quote(jani_file), shlex.quote(storm_file))
	consts = constant_string(model, inst)
	storm = ["storm", "--jani", storm_file, "--janiproperty", "--exact", "--buildfull", "--buildstateval", "--buildchoicelab",
		"--exportbuild", "/out/model.drn"] + (["--constants", consts] if consts else [])
	command = shlex.join(storm)
	p, failure = run_in_docker(IMAGE, ["sh", "-c", "cd /model && " + unpack + command], {mdir: "/model:ro", tmp: "/out"},
		args.memory, args.timeout)
	path = os.path.join(tmp, "model.drn")
	log = (p.stdout + (p.stderr or "")) if p is not None else ""
	if failure or not os.path.exists(path):
		return None, (failure[1] if failure else error_line(log)), None, command
	version = re.search(r"Storm (\d+\.\d+\.\d+)", log)
	with open(path, encoding="utf-8") as f:
		return parse_drn(f.read()), None, version.group(1) if version else "?", command


def layout_dot(source, tmp, args):
	with open(os.path.join(tmp, "model.dot"), "w", encoding="utf-8", newline="\n") as f:
		f.write(source)
	p, failure = run_in_docker(IMAGE, ["sh", "-c", "dot -V 2>&1; dot -Tjson /out/model.dot -o /out/layout.json"], {tmp: "/out"},
		args.memory, args.timeout)
	path = os.path.join(tmp, "layout.json")
	if failure or not os.path.exists(path):
		return None, None
	version = re.search(r"version (\S+)", p.stdout or "")
	return load_json(path), version.group(1) if version else "?"


def export(inst, props, model, drawing_parameters, args):
	"""The drawing of a test's instance, with its drawing parameters if it has any; or an error text."""
	if drawing_parameters:
		inst = dict(inst, parameters=dict(inst["parameters"], **drawing_parameters))
	elif (known_states(inst) or 0) > args.max_states:
		return None, "%d states; give the test smaller drawing-parameters" % known_states(inst)
	files = [f for f in local_files(model, inst, formats=("jani",)) if all(p in f["properties"] for p in props)]
	if not files:
		return None, "no local JANI file has the properties %s" % ", ".join(props)
	jani_file = files[0]["file"]
	with tempfile.TemporaryDirectory(dir=MODEL_DIRS[model["id"]], prefix=".graph-") as tmp:
		g, error, storm, command = build_drn(model, inst, jani_file, tmp, args)
		if g is None:
			return None, "Storm failed: %s" % error
		if len(g["states"]) > args.max_states:
			return None, "%d states; give the test%s drawing-parameters" % (len(g["states"]), " smaller" if drawing_parameters else "")
		path = os.path.join(MODEL_DIRS[model["id"]], jani_file)
		jani = load_json(path) if not path.endswith(".gz") else None
		names, locations = jani_variables(jani) if jani else (list({k for s in g["states"] for k in s["valuation"]}), {})
		source = dot_source(g, model["formalism"], names, locations)
		layout, dot = layout_dot(source, tmp, args)
		if layout is None:
			return None, "Graphviz failed"
	labels = sorted({x for s in g["states"] for x in s["labels"]})
	doc = {"qvbs-schema": "graph/1", "instance": inst["id"], "formalism": model["formalism"], "file": jani_file,
		"parameters": inst["parameters"]}
	if drawing_parameters:
		doc["drawing-parameters"] = drawing_parameters
	doc.update({"state-count": len(g["states"]), "rewards": g["rewards"], "labels": labels,
		"property-labels": property_labels(jani, props, set(labels)) if jani else {},
		"tools": "Storm %s and Graphviz dot %s (Docker image %s)" % (storm, dot, IMAGE), "command": command})
	doc.update(drawing(g, layout, model["formalism"], names, locations))
	return doc, None


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--tests", default="", help="only these test ids (comma-separated)")
	ap.add_argument("--max-states", type=int, default=30, help="draw models with at most this many states (default 30)")
	ap.add_argument("--memory", default="4g")
	ap.add_argument("--timeout", type=int, default=300)
	ap.add_argument("--dry-run", action="store_true")
	args = ap.parse_args(argv)
	use_collection("regression")
	tests = load_json(os.path.join(QVBS_ROOT, *build_catalogue.TESTS.split("/")))["tests"]
	want = set(filter(None, args.tests.split(",")))
	models = {}
	for collection in ("benchmark", "regression"):
		for mid in model_ids(QVBS_ROOT, collection):
			MODEL_DIRS[mid] = model_dir(mid, collection=collection)
			models[mid] = load_json(os.path.join(MODEL_DIRS[mid], "model.json"))
	instances = {i["id"]: (m, i) for m in models.values() for i in m["instances"]}
	todo, params = {}, {}  # test instance -> properties of its tests, and its drawing parameters
	for t in tests:
		if (not want or t["id"] in want) and t["instance"] in instances:
			todo.setdefault(t["instance"], []).append(t["property"])
			params[t["instance"]] = t.get("drawing-parameters") or params.get(t["instance"])
	print("%d instances to draw (at most %d states each) with %s" % (len(todo), args.max_states, IMAGE))
	if args.dry_run:
		for iid, props in sorted(todo.items()):
			print("  %s: %s" % (iid, ", ".join(props)))
		return 0
	os.makedirs(GRAPHS, exist_ok=True)
	lines = ["# Drawings of the regression tests", "", "Generated by `scripts/export_graphs.py` (image `%s`, at most %d states)."
		% (IMAGE, args.max_states), ""]
	for iid, props in sorted(todo.items()):
		model, inst = instances[iid]
		doc, error = export(inst, sorted(set(props)), model, params[iid], args)
		path = os.path.join(GRAPHS, iid + ".json")
		if doc is None:
			if os.path.exists(path):
				os.remove(path)
			lines.append("- `%s`: not drawn (%s)" % (iid, error))
		else:
			write_json(path, doc)
			other = ", drawn with %s" % ", ".join("%s=%s" % kv for kv in doc["drawing-parameters"].items()) if "drawing-parameters" in doc else ""
			lines.append("- `%s`: %d states%s" % (iid, doc["state-count"], other))
		print(lines[-1][2:], flush=True)
	write_report("graphs-report.md", lines)
	build_catalogue.main([])
	return 0


if __name__ == "__main__":
	sys.exit(main())
