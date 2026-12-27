"""Write the fields of model.json that are derived from the model's files: the 'shape' of every property, its text for
the UMB files ('umb-prism') and the 'file-sizes' of the files in the model folder.

Usage: python qvbs/scripts/update_derived.py [--collection benchmark|regression] [--models a,b] [--check]

The website and tools read these from model.json, so they never have to open the (often large) model files:
- properties[].shape: what kind of question the property asks, from its JANI expression (scripts/property_shapes.py);
  the website's Property types filter uses it.
- properties[].umb-prism: the property as PRISM text over the labels and rewards of the model's UMB files, which cannot
  store properties (scripts/umb_properties.py); missing if the UMB files lack something it needs.
- file-sizes: the size in bytes of every file directly in the model folder except model.json, as stored in the
  repository (Git keeps text files with LF line endings, so CRLF counts as LF); the website shows them next to the
  download links.
Run it after changing a model's files or properties; the scripts that compute characteristics and reference results
run it themselves. Nothing else in model.json changes, and the model's version stays the same. With --check, nothing
is written; the exit code is 1 if a model.json is out of date (validate.py runs this check).
"""

import argparse
import os
import sys

from qvbs_common import (QVBS_ROOT, COLLECTIONS, add_collection_option, use_collection, load_json, write_json, model_ids,
	model_dir)
from property_shapes import model_shapes
from umb_properties import umb_texts, NoText


PROPERTY_FIELDS = ("umb-prism", "shape")  # the derived fields of a property


def published_size(path):
	"""Size of a file as stored in the repository. Git keeps text files with LF line endings but may check them out with
	CRLF (core.autocrlf, .gitattributes 'text=auto'), so CRLF is counted as LF in text files. Like Git, a file with a
	zero byte in its first 8000 bytes counts as binary and keeps its size."""
	with open(path, "rb") as f:
		data = f.read()
	return len(data) if b"\0" in data[:8000] else len(data) - data.count(b"\r\n")


def file_sizes(folder):
	"""Published sizes of the files directly in a model folder (model files, originals, property files), without
	model.json itself."""
	return {name: published_size(os.path.join(folder, name)) for name in sorted(os.listdir(folder))
		if name != "model.json" and os.path.isfile(os.path.join(folder, name))}


def derived(folder, m):
	"""model.json m with its derived fields as they should be (a new dict; m is not changed). 'file-sizes' follows
	'files'; 'umb-prism' and 'shape' are the last fields of each property."""
	shapes = model_shapes(folder, m)
	texts = {name: {"umb-prism": t} for name, t in umb_texts(folder, m).items() if not isinstance(t, NoText)}
	out = {}
	for k, v in m.items():
		if k == "file-sizes":
			continue
		if k == "properties":
			v = [dict({kk: vv for kk, vv in p.items() if kk not in PROPERTY_FIELDS}, **texts.get(p["name"], {}), shape=shapes[p["name"]]) for p in v]
		out[k] = v
		if k == "files":
			out["file-sizes"] = file_sizes(folder)
	return out


def update(mid, root=QVBS_ROOT, collection=None, check=False):
	"""Bring one model's derived fields up to date. Returns True if model.json was (or, with check, would be) changed."""
	folder = model_dir(mid, root, collection)
	path = os.path.join(folder, "model.json")
	m = load_json(path)
	new = derived(folder, m)
	if new == m:
		return False
	if not check:
		write_json(path, new)
	return True


def update_models(mids=None, root=QVBS_ROOT, collection=None, check=False):
	"""update() for the given models (default: all of the collection); the ids that were (or would be) changed."""
	return [mid for mid in (mids if mids is not None else model_ids(root, collection)) if update(mid, root, collection, check)]


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--root", default=QVBS_ROOT, help="QVBS root folder (default: the folder containing scripts/)")
	add_collection_option(ap)
	ap.add_argument("--all-collections", action="store_true", help="both the benchmark set and the regression models")
	ap.add_argument("--models", help="comma-separated model ids (default: all models of the collection)")
	ap.add_argument("--check", action="store_true", help="only report model.json files that are out of date")
	args = ap.parse_args(argv)
	use_collection(args.collection)
	collections = sorted(COLLECTIONS) if args.all_collections else [args.collection]
	stale = []
	for c in collections:
		known = model_ids(args.root, c)
		mids = None
		if args.models:
			mids = [m for m in args.models.split(",") if m in known]
			if not args.all_collections:
				unknown = [m for m in args.models.split(",") if m not in known]
				if unknown:
					ap.error("unknown model(s): %s" % ", ".join(unknown))
		changed = update_models(mids, args.root, c, args.check)
		stale += changed
		for mid in changed:
			print(("%s: model.json is out of date; run scripts/update_derived.py" if args.check else "%s: updated") % mid)
	if not stale:
		print("all model.json files are up to date")
	return 1 if args.check and stale else 0


if __name__ == "__main__":
	sys.exit(main())
