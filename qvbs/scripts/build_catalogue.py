"""Generate catalogue.json: one flat list of all QVBS instances for tools and the website.

Usage: python qvbs/scripts/build_catalogue.py [--root DIR] [--check]

The catalogue is derived entirely from groups.json and models/*/model.json; never edit it by hand.
Re-run this script after every change to a model and commit the result.
With --check, nothing is written; the exit code is 1 if catalogue.json is out of date.
"""

import argparse
import os
import sys

from qvbs_common import (QVBS_ROOT, load_json, dump_json, read_version, model_ids, expand_groups, summarize_reference_results)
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


def build(root):
	groups_doc = load_json(os.path.join(root, "groups.json"))
	groups_by_id = {g["id"]: g for g in groups_doc["groups"]}
	models, instances = [], []
	for mid in model_ids(root):
		m = load_json(os.path.join(root, "models", mid, "model.json"))
		path = "models/" + mid
		groups = expand_groups(m["groups"], groups_by_id)
		open_params = [p["name"] for p in m["parameters"] if p["kind"] == "open"]
		prop_types = {p["name"]: p["type"] for p in m["properties"]}
		files_by_key = {file_key(f): f for f in m["files"]}
		sizes = file_sizes(os.path.join(root, "models", mid))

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
		shapes = model_shapes(os.path.join(root, "models", mid), m)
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


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--root", default=QVBS_ROOT, help="QVBS root folder (default: the folder containing scripts/)")
	ap.add_argument("--check", action="store_true", help="only check that catalogue.json is up to date")
	args = ap.parse_args(argv)
	catalogue = build(args.root)
	text = dump_json(catalogue)
	path = os.path.join(args.root, "catalogue.json")
	if args.check:
		current = open(path, encoding="utf-8").read() if os.path.exists(path) else None  # text mode: CRLF checkouts compare equal
		if current != text:
			print("catalogue.json is out of date; run scripts/build_catalogue.py")
			return 1
		print("catalogue.json is up to date")
		return 0
	with open(path, "w", encoding="utf-8", newline="\n") as f:
		f.write(text)
	print("wrote %s (%d models, %d instances)" % (path, len(catalogue["models"]), len(catalogue["instances"])))
	return 0


if __name__ == "__main__":
	sys.exit(main())
