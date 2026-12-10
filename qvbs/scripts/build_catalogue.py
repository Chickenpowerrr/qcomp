"""Generate catalogue.json, one flat list of all instances of the benchmark set for tools and the website, and
regression.json, the regression tests.

Usage: python qvbs/scripts/build_catalogue.py [--root DIR] [--check]

catalogue.json is derived entirely from groups.json and models/*/model.json, and regression.json from
regression/tests.json, the models in regression/models/*/model.json and the benchmark instances the tests point to
(DESIGN.md, "Regression tests"); never edit them by hand. Re-run this script after every change to a model or test and
commit the result. With --check, nothing is written; the exit code is 1 if a file is out of date.
"""

import argparse
import os
import sys

from qvbs_common import (QVBS_ROOT, load_json, dump_json, read_version, model_ids, model_dir, collection_path, expand_groups,
	summarize_reference_results)
from property_shapes import model_shapes

MODEL_SUMMARY_KEYS = ["id", "name", "formalism", "version", "date"]


def published_size(path):
	"""Size of a file as stored in the repository. Git keeps text files with LF line endings but may check them out with
	CRLF (core.autocrlf, .gitattributes 'text=auto'), so CRLF is counted as LF in text files. Like Git, a file with a
	zero byte in its first 8000 bytes counts as binary and keeps its size."""
	with open(path, "rb") as f:
		data = f.read()
	return len(data) if b"\0" in data[:8000] else len(data) - data.count(b"\r\n")


def file_sizes(model_dir):
	"""Published sizes of the files directly in a model folder (model files, originals, property files)."""
	return {name: published_size(os.path.join(model_dir, name)) for name in sorted(os.listdir(model_dir))
		if os.path.isfile(os.path.join(model_dir, name))}


def file_entry(model_path, f, sizes):
	e = {}
	if "file" in f:
		e["path"] = model_path + "/" + f["file"]
		if f["file"] in sizes:
			e["size"] = sizes[f["file"]]
	else:
		e["url"] = f["link"]["url"]
		for k in ("sha256", "size"):
			if k in f["link"]:
				e[k] = f["link"][k]
	e["format"] = f["format"]
	if "compression" in f:
		e["compression"] = f["compression"]
	e["requires"] = f["requires"]
	e["properties"] = f["properties"]
	if "translation" in f:
		e["translation"] = f["translation"]
	if "property-files" in f:
		e["property-files"] = [{"path": model_path + "/" + pf["file"], "language": pf["language"]} for pf in f["property-files"]]
	return e


def file_key(f):
	return f["file"] if "file" in f else f["link"]["url"]


def build(root, collection="benchmark"):
	"""The catalogue of a collection's models: catalogue.json for the benchmark set; for the regression tests, the
	same structure is the basis of regression.json (build_regression)."""
	groups_doc = load_json(os.path.join(root, "groups.json"))
	groups_by_id = {g["id"]: g for g in groups_doc["groups"]}
	models, instances = [], []
	for mid in model_ids(root, collection):
		m = load_json(os.path.join(model_dir(mid, root, collection), "model.json"))
		path = collection_path(collection) + "/" + mid
		groups = expand_groups(m["groups"], groups_by_id)
		open_params = [p["name"] for p in m["parameters"] if p["kind"] == "open"]
		prop_types = {p["name"]: p["type"] for p in m["properties"]}
		files_by_key = {file_key(f): f for f in m["files"]}
		sizes = file_sizes(model_dir(mid, root, collection))

		summary = {k: m[k] for k in MODEL_SUMMARY_KEYS if k in m}
		summary["path"] = path
		if "original" in m:
			summary["original"] = m["original"]["language"]
		summary["groups"] = groups
		for k in ("notes", "challenge"):
			if k in m:
				summary[k] = m[k]
		if m["submitter"] is None:
			summary["unclaimed"] = True
		summary["parameters"] = m["parameters"]
		# Each property with its shape (property_shapes.py), derived from its JANI expression.
		shapes = model_shapes(model_dir(mid, root, collection), m)
		summary["properties"] = [dict(p, shape=shapes[p["name"]]) for p in m["properties"]]
		summary["instances"] = [i["id"] for i in m["instances"]]
		summary["file-sizes"] = sizes
		models.append(summary)

		for inst in m["instances"]:
			ifiles = [files_by_key[k] for k in inst["files"]]
			available = []
			for f in ifiles:
				available += [p for p in f["properties"] if p not in available]
			props = []
			for name in [p["name"] for p in m["properties"] if p["name"] in available]:
				entry = {"name": name, "type": prop_types[name]}
				s = summarize_reference_results([r for r in inst.get("reference-results", []) if r["property"] == name])
				if s:
					entry.update(s)
				props.append(entry)
			e = {
				"id": inst["id"],
				"model": mid,
				"formalism": m["formalism"],
				"groups": groups,
				"parameters": inst["parameters"],
			}
			opv = {k: v for k, v in inst["parameters"].items() if k in open_params}
			if opv:
				e["open-parameters"] = opv
			e["files"] = [file_entry(path, f, sizes) for f in ifiles]
			if inst.get("characteristics"):
				e["characteristics"] = inst["characteristics"]
			e["properties"] = props
			instances.append(e)

	return {
		"qvbs-schema": "catalogue/2",
		"qvbs-version": read_version(root),
		"kinds": groups_doc["kinds"],
		"groups": groups_doc["groups"],
		"models": models,
		"instances": instances,
	}


TESTS = "regression/tests.json"
GRAPHS = "regression/graphs"  # drawings of the tests' models, by the test's instance id


def build_regression(root, benchmark=None):
	"""regression.json: the tests of regression/tests.json and their challenge groups, each with its instance's files that contain
	the property, the property and its expected value (the instance's reference result), and the models of the regression
	tests. A test's instance is one of a regression model or of the benchmark set ('collection'). None if there are no
	regression tests. 'benchmark' is the benchmark set's catalogue, if already built."""
	path = os.path.join(root, *TESTS.split("/"))
	if not os.path.exists(path):
		return None
	doc = load_json(path)
	regression = build(root, "regression")
	benchmark = benchmark or build(root)
	groups_by_id = {g["id"]: g for g in benchmark["groups"]}
	instances = {}
	for collection, cat in (("benchmark", benchmark), ("regression", regression)):
		models = {m["id"]: m for m in cat["models"]}
		for i in cat["instances"]:
			instances[i["id"]] = (collection, i, models[i["model"]])
	tests = []
	for t in doc["tests"]:
		if t["instance"] not in instances:
			continue  # validate.py reports it
		collection, inst, model = instances[t["instance"]]
		prop = next((p for p in model["properties"] if p["name"] == t["property"]), None)
		summary = next((p for p in inst["properties"] if p["name"] == t["property"]), None)
		if prop is None or summary is None:
			continue
		e = {k: t[k] for k in ("id", "name", "checks", "submitter") if k in t}
		e["challenges"] = expand_groups(t["challenges"], groups_by_id)
		full = load_json(os.path.join(model_dir(model["id"], root, collection), "model.json"))
		e.update({"collection": collection, "model": model["id"], "model-authors": full["authors"],
			"model-submitter": full["submitter"], "instance": inst["id"], "formalism": inst["formalism"],
			"parameters": inst["parameters"], "original": model.get("original"),
			"states": next((c["states"] for c in inst.get("characteristics", []) if "states" in c), None)})
		if "open-parameters" in inst:
			e["open-parameters"] = inst["open-parameters"]
		e["property"] = {k: prop[k] for k in ("name", "type", "description", "shape", "objectives") if k in prop}
		if "reference" in summary:
			e["expected"] = summary["reference"]
		e["files"] = [f for f in inst["files"] if t["property"] in f["properties"] and "translation" not in f]
		for k in ("pitfalls", "semantics", "origin", "added"):
			if k in t:
				e[k] = t[k]
		graph = GRAPHS + "/" + inst["id"] + ".json"  # export_graphs.py
		if os.path.exists(os.path.join(root, *graph.split("/"))):
			g = load_json(os.path.join(root, *graph.split("/")))
			e["graph"] = {"path": graph, "states": g["state-count"]}
			if "drawing-parameters" in g:
				e["graph"]["parameters"] = g["drawing-parameters"]
		tests.append(e)
	return {
		"qvbs-schema": "regression-catalogue/1",
		"qvbs-version": read_version(root),
		"kinds": [k for k in benchmark["kinds"] if k["id"] == "challenge"],
		"groups": [g for g in benchmark["groups"] if any(g["id"] in e["challenges"] for e in tests)],
		"tests": tests,
		"models": regression["models"],
	}


def outputs(root):
	"""The generated files and their contents: catalogue.json and, if there are regression tests, regression.json."""
	catalogue = build(root)
	out = {"catalogue.json": catalogue}
	regression = build_regression(root, catalogue)
	if regression is not None:
		out["regression.json"] = regression
	return out


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--root", default=QVBS_ROOT, help="QVBS root folder (default: the folder containing scripts/)")
	ap.add_argument("--check", action="store_true", help="only check that catalogue.json is up to date")
	args = ap.parse_args(argv)
	stale = 0
	for name, doc in outputs(args.root).items():
		text = dump_json(doc)
		path = os.path.join(args.root, name)
		if args.check:
			current = open(path, encoding="utf-8").read() if os.path.exists(path) else None  # text mode: CRLF checkouts compare equal
			if current != text:
				print("%s is out of date; run scripts/build_catalogue.py" % name)
				stale += 1
			else:
				print("%s is up to date" % name)
			continue
		with open(path, "w", encoding="utf-8", newline="\n") as f:
			f.write(text)
		if name == "catalogue.json":
			print("wrote %s (%d models, %d instances)" % (path, len(doc["models"]), len(doc["instances"])))
		else:
			print("wrote %s (%d tests, %d models)" % (path, len(doc["tests"]), len(doc["models"])))
	return 1 if stale else 0


if __name__ == "__main__":
	sys.exit(main())
