"""Check the QVBS 2 data for consistency. Run this before committing any change.

Usage: python qvbs/scripts/validate.py [--root DIR] [--deep] [--check-links] [--models a,b] [--quiet]

Checks groups.json, every models/*/model.json and results/*.json against the schemas in schema/,
plus cross-references the schemas cannot express (files, instances, properties, groups, runs),
that files marked 'derived-from' another JANI file have the same model part, that the model lists models/index.json
and regression/models/index.json name exactly the model folders, and that the derived fields of each model.json
(property shapes, file sizes) are up to date (update_derived.py). It also checks that the combined catalogue
(build_catalogue.py) matches its schema.
  --deep         also open every JANI file and check its property names, model type and features
  --check-links  also check that external links respond (needs network access; nothing is uploaded)
  --models a,b   report only the errors and warnings of these models (and those of no model, e.g. of groups.json or
                 a model list); all models are still checked
Exit code 0 if there are no errors (warnings are allowed); with --models, if there are none of those reported.
"""

import argparse
import datetime
import json
import os
from fractions import Fraction
import sys
import urllib.request

try:
	import jsonschema
except ImportError:
	sys.exit("validate.py needs the 'jsonschema' package: pip install -r qvbs/scripts/requirements.txt")

from qvbs_common import (QVBS_ROOT, load_json, load_schema, model_ids, model_dir, collection_path, valuation_extends,
	expand_groups, best_result, medal_of, values_agree, value_as_fraction)
import build_catalogue
import exact_numbers
import update_derived

# in QVBS since before the rule that every number has an exact value (check_exact); its rewards have square roots
INEXACT_MODELS = {"fruit-tree-6"}
JANI_MODEL_PART_IGNORED = ("properties", "features", "metadata")


def drop_added_transients(base, derived):
	"""A derived JANI file may add transient variables (reward structures for extra properties, e.g. long-run
	averages) with their values in locations: they do not change the state space. Returns the derived file without
	the global transient variables that the base file does not have, and without their location values."""
	have = {v["name"] for v in base.get("variables", [])}
	added = {v["name"] for v in derived.get("variables", []) if v.get("transient") and v["name"] not in have}
	if not added:
		return derived
	derived = dict(derived, variables=[v for v in derived["variables"] if v["name"] not in added])
	automata = []
	for au in derived.get("automata", []):
		locs = []
		for loc in au["locations"]:
			if "transient-values" in loc:
				tvs = [tv for tv in loc["transient-values"] if tv["ref"] not in added]
				loc = {k: v for k, v in loc.items() if k != "transient-values"}
				if tvs:
					loc["transient-values"] = tvs
			locs.append(loc)
		automata.append(dict(au, locations=locs))
	derived["automata"] = automata
	if not derived["variables"] and "variables" not in base:
		del derived["variables"]
	return derived


# (formalism, JANI type) pairs where the file uses a more general JANI type than the model needs.
# JANI has no parametric model types: parametric models are JANI DTMCs/MDPs with undefined (symbolic) constants.
JANI_TYPE_OF = {"pdtmc": "dtmc", "pmdp": "mdp"}
JANI_MORE_GENERAL = {("pta", "sta"), ("dtmc", "mdp"), ("ctmc", "ma"), ("mdp", "ma"), ("ctmc", "ctmdp")}
# Formalisms with real-valued clocks or variables: UMB cannot represent them, so a UMB file of such a model is a translation.
TIMED_FORMALISMS = {"pta", "sta", "ha", "pha", "sha"}



def schema_validators(names):
	"""A validator per schema name. The schemas refer to each other by their $id (catalogue.schema.json uses the shape
	of model.schema.json), so all of them are registered."""
	from referencing import Registry, Resource
	schemas = [load_schema(n) for n in ("model", "run", "groups", "catalogue", "presets", "regression", "regression-catalogue")]
	registry = Registry().with_resources([(s["$id"], Resource.from_contents(s)) for s in schemas])
	return {n: jsonschema.Draft202012Validator(load_schema(n), registry=registry) for n in names}

class Checker:
	def __init__(self, root, deep, check_links):
		self.root, self.deep, self.check_links = root, deep, check_links
		self.errors, self.warnings = [], []
		self.requirements = set()  # of all files, for presets.json
		self.validators = schema_validators(("model", "run", "groups", "catalogue", "presets", "regression", "regression-catalogue"))
		self.models = {}  # id -> (collection, model.json), of both collections

	def error(self, where, msg):
		self.errors.append("%s: %s" % (where, msg))

	def warn(self, where, msg):
		self.warnings.append("%s: %s" % (where, msg))

	def schema(self, name, doc, where):
		ok = True
		for e in sorted(self.validators[name].iter_errors(doc), key=lambda e: list(e.absolute_path)):
			loc = "/".join(str(p) for p in e.absolute_path)
			self.error(where, "schema: %s%s" % ("at %s: " % loc if loc else "", e.message[:300]))
			ok = False
		return ok

	# ------------------------------------------------------------ groups

	def check_groups(self):
		where = "groups.json"
		doc = load_json(os.path.join(self.root, where))
		if not self.schema("groups", doc, where):
			return {}, doc
		kinds = [k["id"] for k in doc["kinds"]]
		if len(set(kinds)) != len(kinds):
			self.error(where, "duplicate kind ids")
		by_id = {}
		for g in doc["groups"]:
			if g["id"] in by_id:
				self.error(where, "duplicate group id %s" % g["id"])
			by_id[g["id"]] = g
			if g["kind"] not in kinds:
				self.error(where, "group %s has unknown kind %s" % (g["id"], g["kind"]))
			if g["id"].split(":")[0] != g["kind"]:
				self.error(where, "group id %s does not start with its kind '%s:'" % (g["id"], g["kind"]))
		for g in doc["groups"]:
			seen, p = {g["id"]}, g.get("parent")
			while p:
				if p not in by_id:
					self.error(where, "group %s has unknown parent %s" % (g["id"], p))
					break
				if by_id[p]["kind"] != g["kind"]:
					self.error(where, "group %s has a parent of another kind" % g["id"])
				if p in seen:
					self.error(where, "cycle in parents of %s" % g["id"])
					break
				seen.add(p)
				p = by_id[p].get("parent")
		return by_id, doc

	# ------------------------------------------------------------ models

	def check_model(self, mid, groups_by_id, members, collection="benchmark"):
		mdir = model_dir(mid, self.root, collection)
		where = "%s/%s/model.json" % (collection_path(collection), mid)
		m = load_json(os.path.join(mdir, "model.json"))
		if not self.schema("model", m, where):
			return
		self.models[mid] = (collection, m)
		try:
			stale = update_derived.update(mid, self.root, collection, check=True)
		except (OSError, ValueError, KeyError) as e:  # e.g. a missing JANI file, reported below
			stale = False
		if stale:
			self.error(where, "property shapes, texts for UMB files or file sizes are out of date; run scripts/update_derived.py --models %s%s" % (
				mid, " --collection regression" if collection == "regression" else ""))
		if m["id"] != mid:
			self.error(where, "id '%s' differs from folder name" % m["id"])
		for d in [m["date"]] + [v["date"] for v in m.get("version-history", []) if "date" in v]:
			try:  # the schema checks only the form YYYY-MM-DD
				datetime.date.fromisoformat(d)
			except ValueError:
				self.error(where, "the date %s does not exist" % d)
		for g in m["groups"]:
			if g not in groups_by_id:
				self.error(where, "unknown group %s" % g)
		for g in expand_groups([g for g in m["groups"] if g in groups_by_id], groups_by_id):
			members.add(g)

		params = [p["name"] for p in m["parameters"]]
		props = [p["name"] for p in m["properties"]]
		for kind, names in (("parameter", params), ("property", props)):
			if len(set(names)) != len(names):
				self.error(where, "duplicate %s names" % kind)
		for p in m["properties"]:
			for o in p.get("objectives", []):
				if "property" in o and o["property"] not in props:
					self.error(where, "property %s: objective %s is not a property of this model" % (p["name"], o["property"]))
			if p["type"] in ("multi-objective", "pareto") and "objectives" not in p:
				self.warn(where, "property %s is %s but lists no objectives" % (p["name"], p["type"]))
		files = self.check_files(where, mdir, m, params, props)
		ids = self.check_instances(where, mdir, m, files, params, props)
		self.check_runs(where, mdir, m, ids)

	def check_files(self, where, mdir, m, params, props):
		"""The files of a model: they exist, list known properties and parameters, and require their format.
		Returns the files by key (file name or link URL)."""
		files = {}
		for f in m["files"]:
			self.requirements.update(f["requires"])
			key = f.get("file") or f["link"]["url"]
			if key in files:
				self.error(where, "file %s listed twice" % key)
			files[key] = f
			if "file" in f and not os.path.isfile(os.path.join(mdir, f["file"])):
				self.error(where, "file %s does not exist" % f["file"])
			for extra in [pf["file"] for pf in f.get("property-files", [])] + f.get("original", {}).get("files", []) + f.get("conversion", {}).get("inputs", []):
				if not os.path.isfile(os.path.join(mdir, extra)):
					self.error(where, "file %s does not exist" % extra)
			if f["format"] == "umb" and f["properties"] and not f.get("property-files"):
				self.error(where, "%s file %s lists properties but has no property-files defining them" % (f["format"].upper(), key))
			langs = [pf["language"] for pf in f.get("property-files", [])]
			if len(set(langs)) != len(langs):
				self.warn(where, "file %s has several property files in the same language" % key)
			for p in f["properties"]:
				if p not in props:
					self.error(where, "file %s lists unknown property %s" % (key, p))
			for k in f.get("file-parameter-values", {}):
				if k not in params:
					self.error(where, "file %s sets unknown parameter %s" % (key, k))
			if f["format"] == "umb" and "umb" not in f["requires"]:
				self.error(where, "UMB file %s must require 'umb'" % key)
			if f["format"] == "jani" and "jani" not in f["requires"]:
				self.error(where, "JANI file %s must require 'jani'" % key)
			if "link" in f and self.check_links:
				self.check_link(where, f["link"]["url"])
		for key, f in files.items():
			tr = f.get("translation")
			if tr is not None and tr["formalism"] == m["formalism"]:
				self.error(where, "file %s is a translation into the model's own formalism %s" % (key, tr["formalism"]))
			if tr is not None and "derived-from" not in f:
				self.error(where, "file %s is a translation but names no file it is derived from" % key)
			if tr is None and f["format"] == "umb" and m["formalism"] in TIMED_FORMALISMS:
				self.error(where, "UMB file %s of a %s must be marked as a translation" % (key, m["formalism"].upper()))
			src = f.get("derived-from")
			if src is None:
				continue
			if src not in files:
				self.error(where, "file %s is derived from unknown file %s" % (key, src))
			elif f["format"] == "jani" and files[src]["format"] == "jani" and "file" in f and "file" in files[src]:
				self.check_same_jani_model(where, mdir, src, f["file"])
		if self.deep:
			symbolic = [p["name"] for p in m["parameters"] if p["kind"] == "symbolic"]
			seen = set()
			for f in m["files"]:
				if f["format"] == "jani" and "file" in f:
					seen |= self.check_jani(where, mdir, f, m["formalism"], symbolic)
			if seen:  # a file may lack parameters, e.g. when their number depends on the size of the model
				for p in symbolic:
					if p not in seen:
						self.error(where, "symbolic parameter %s is in none of the JANI files" % p)
			self.check_exact(where, mdir, m)
		return files

	def check_exact(self, where, mdir, m):
		"""Every number of the model has an exact value: in its JANI files, and in the PRISM files that UMB files were made
		from. The message quotes the PRISM file that a JANI file was converted from, if it is that file's doing."""
		said = set()
		for f in m["files"]:
			values = [i["parameters"] for i in m["instances"] if (f.get("file") or f.get("link", {}).get("url")) in i["files"]]
			sources = [n for n in f.get("conversion", {}).get("inputs", []) if n.endswith((".prism", ".pm", ".nm", ".sm")) and os.path.isfile(os.path.join(mdir, n))]
			own = f["format"] == "jani" and "file" in f
			found = exact_numbers.in_file(os.path.join(mdir, f["file"]), values) if own else []
			if own and not found:
				continue
			for n in sources:
				quoted = exact_numbers.in_file(os.path.join(mdir, n), values)
				if quoted:
					said.add(exact_numbers.rejection(n, quoted))
					found = []
			if found:
				said.add(exact_numbers.rejection(f["file"], found))
		for message in sorted(said):
			(self.warn if m["id"] in INEXACT_MODELS else self.error)(where, message)

	def check_instances(self, where, mdir, m, files, params, props):
		"""Instance ids, parameter values (known, set, of the declared type, consistent with the files) and reference
		results. Returns the instance ids."""
		mid = m["id"]
		symbolic = {p["name"] for p in m["parameters"] if p.get("kind") == "symbolic"}
		ptypes = {p["name"]: p.get("type", "").lower() for p in m["parameters"]}
		used_files = set()
		ids = set()
		for inst in m["instances"]:
			iw = "%s instance %s" % (where, inst["id"])
			if inst["id"] in ids:
				self.error(where, "duplicate instance id %s" % inst["id"])
			ids.add(inst["id"])
			if inst["id"] != mid and not inst["id"].startswith(mid + "."):
				self.error(iw, "instance id must be '%s' or start with '%s.'" % (mid, mid))
			for k in inst["parameters"]:
				if k not in params:
					self.error(iw, "unknown parameter %s" % k)
			unset = [p for p in params if p not in inst["parameters"] and p not in symbolic]
			if unset:
				self.warn(iw, "parameters not set: %s" % ", ".join(unset))
			# Values must fit the declared type (QVBS 1.0 once had "1false" for a Boolean).
			for k, v in inst["parameters"].items():
				t = ptypes.get(k, "")
				if t == "boolean" and not isinstance(v, bool):
					self.error(iw, "parameter %s is Boolean but has the value %r" % (k, v))
				elif ("integer" in t or "real" in t or t == "probability") and (isinstance(v, bool) or not isinstance(v, (int, float))):
					self.error(iw, "parameter %s is a %s but has the value %r" % (k, t, v))
			available = set()
			for key in inst["files"]:
				used_files.add(key)
				if key not in files:
					self.error(iw, "unknown file %s" % key)
					continue
				available.update(files[key]["properties"])
				fixed = files[key].get("file-parameter-values", {})
				unset_fixed = [k for k in fixed if k not in inst["parameters"]]
				if unset_fixed:  # not a contradiction: the instance lacks the value the file has
					self.error(iw, "no value for %s, which %s fixes (%s)" % (", ".join(unset_fixed), key,
						", ".join("%s=%s" % (k, json.dumps(fixed[k])) for k in unset_fixed)))
				elif not valuation_extends(inst["parameters"], fixed):
					self.error(iw, "parameter values contradict the file-parameter-values of %s" % key)
			seen = set()
			for r in inst.get("reference-results", []):
				if r["property"] in seen:
					self.error(iw, "several reference results for %s; keep only the best one" % r["property"])
				seen.add(r["property"])
				if r["property"] not in props:
					self.error(iw, "reference result for unknown property %s" % r["property"])
				elif r["property"] not in available:
					self.warn(iw, "reference result for %s, which none of the instance's files contains" % r["property"])
				if "run" in r and not os.path.isfile(os.path.join(mdir, r["run"])):
					self.error(iw, "run %s does not exist" % r["run"])
				cert = r.get("certificate", {})
				if "file" in cert and not os.path.isfile(os.path.join(mdir, cert["file"])):
					self.error(iw, "certificate %s does not exist" % cert["file"])
		for key in files:
			if key not in used_files:
				self.warn(where, "file %s is not used by any instance" % key)
		return ids

	def check_runs(self, where, mdir, m, ids):
		"""Reference runs: listed, existing, schema-valid, and each one computed a reference result."""
		mid = m["id"]
		used_runs = {r["run"] for i in m["instances"] for r in i.get("reference-results", []) if "run" in r}
		listed_runs = {run["file"] for run in m.get("runs", [])}
		for missing in sorted(used_runs - listed_runs):
			self.error(where, "reference results name the run %s, which is not listed in runs" % missing)
		for run in m.get("runs", []):
			path = os.path.join(mdir, run["file"])
			if run["file"] not in used_runs:
				self.error(where, "run %s computed no reference result; only reference runs are stored" % run["file"])
			if not os.path.isfile(path):
				self.error(where, "run %s does not exist" % run["file"])
				continue
			rdoc = load_json(path)
			timed = where.startswith(collection_path("benchmark") + "/")  # run times of regression tests are not compared
			if self.schema("run", rdoc, "%s/%s" % (os.path.dirname(where), run["file"])) and timed and self.cpus is not None \
					and rdoc["system"]["cpu"] not in self.cpus:
				self.warn(where, "run %s uses CPU '%s', which is not in cpu-data.json" % (run["file"], rdoc["system"]["cpu"]))
			if run["instance"] not in ids:
				self.error(where, "run %s refers to unknown instance %s" % (run["file"], run["instance"]))

	def check_same_jani_model(self, where, mdir, src, derived):
		a = load_json(os.path.join(mdir, src))
		b = drop_added_transients(load_json(os.path.join(mdir, src)), load_json(os.path.join(mdir, derived)))
		strip = lambda j: {k: v for k, v in j.items() if k not in JANI_MODEL_PART_IGNORED}
		if strip(a) != strip(b):
			diff = sorted(k for k in set(a) | set(b) if k not in JANI_MODEL_PART_IGNORED and a.get(k) != b.get(k))
			self.error(where, "%s is derived from %s but its model part differs (in: %s)" % (derived, src, ", ".join(diff)))

	def check_jani(self, where, mdir, f, formalism, symbolic):
		"""Returns the undefined constants of a parametric model (an empty set for other models)."""
		undefined = set()
		jani = load_json(os.path.join(mdir, f["file"]))
		names = {p["name"] for p in jani.get("properties", [])}
		for p in f["properties"]:
			if p not in names:
				self.error(where, "%s does not contain property %s" % (f["file"], p))
		jtype = jani.get("type")
		if formalism in JANI_TYPE_OF:
			undefined = {c["name"] for c in jani.get("constants", []) if "value" not in c}
			for p in symbolic:
				if any(c["name"] == p and "value" in c for c in jani.get("constants", [])):
					self.error(where, "%s: symbolic parameter %s is not an undefined constant" % (f["file"], p))
			formalism = JANI_TYPE_OF[formalism]
		if (formalism, jtype) in JANI_MORE_GENERAL:
			self.warn(where, "%s has the more general JANI type %s, model formalism is %s" % (f["file"], jtype, formalism))
		elif jtype != formalism:
			self.error(where, "%s has JANI type %s, model formalism is %s" % (f["file"], jtype, formalism))
		for feat in jani.get("features", []):
			if not isinstance(feat, str):
				self.error(where, "%s: features has an entry that is not a feature name: %s" % (f["file"], json.dumps(feat)))
			elif "jani:" + feat not in f["requires"]:
				self.error(where, "%s uses JANI feature %s but 'requires' lacks jani:%s" % (f["file"], feat, feat))
		return undefined

	def check_link(self, where, url):
		try:
			req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "qvbs-validate"})
			with urllib.request.urlopen(req, timeout=20) as resp:
				if resp.status >= 400:
					self.error(where, "link %s returned HTTP %d" % (url, resp.status))
		except Exception as e:  # report, don't crash
			self.error(where, "link %s is not reachable: %s" % (url, e))

	# ------------------------------------------------------------ tool presets

	# The values of the website's Property types filter (site/app.js, PROP_FILTER).
	PROP_ROWS = {"P": ["unbounded", "time", "step", "reward"], "E": ["reach", "total", "cumulative", "instant"], "S": [], "LTL": []}
	MO_QUERIES = ["pareto", "numerical", "achievability"]
	# Formats and the JANI extensions of the JANI specification, also those no file of the set requires.
	KNOWN_REQUIREMENTS = {"jani", "umb", "prism", "prism-games", "modest"} | {"jani:" + e for e in (
		"arrays", "datatypes", "derived-operators", "edge-priorities", "functions", "hyperbolic-functions",
		"multi-objective-properties", "named-expressions", "nondet-selection", "state-exit-rewards",
		"tradeoff-properties", "trigonometric-functions")}

	@classmethod
	def preset_tokens(cls):
		tokens = {"MO"} | {"MO:" + q for q in cls.MO_QUERIES}
		for m, values in cls.PROP_ROWS.items():
			for prefix in ("", "MO:"):
				if prefix and m == "LTL":
					continue
				tokens.add(prefix + m)
				tokens.update(prefix + m + ":" + v for v in values)
		return tokens

	def check_presets(self, requirements):
		"""presets.json (optional): schema, unique ids, known property kinds, and known formats and JANI extensions."""
		where = "presets.json"
		path = os.path.join(self.root, where)
		if not os.path.exists(path):
			return
		doc = load_json(path)
		if not self.schema("presets", doc, where):
			return
		ids = [p["id"] for p in doc["presets"]]
		for i in sorted({i for i in ids if ids.count(i) > 1}):
			self.error(where, "duplicate preset id %s" % i)
		tokens = self.preset_tokens()
		for p in doc["presets"]:
			for t in p["properties"]:
				if t not in tokens:
					self.error(where, "preset %s: unknown property kind %s" % (p["id"], t))
			for r in p["requires"]:
				if r not in requirements and r not in self.KNOWN_REQUIREMENTS:
					self.error(where, "preset %s: unknown format or JANI extension %s" % (p["id"], r))

	# ------------------------------------------------------------ all

	def run(self):
		cpu_path = os.path.join(self.root, "cpu-data.json")
		self.cpus = {c["name"] for c in load_json(cpu_path)} if os.path.exists(cpu_path) else None
		groups_by_id, groups_doc = self.check_groups()
		members = set()
		mids = model_ids(self.root)
		if not mids:
			self.error("models", "no models found")
		for mid in mids:
			self.check_model(mid, groups_by_id, members)
		regression = model_ids(self.root, "regression")
		for mid in regression:
			if mid in mids:
				self.error("%s/%s" % (collection_path("regression"), mid), "a benchmark model has the same id")
			else:
				self.check_model(mid, groups_by_id, members, "regression")
		for collection in ("benchmark", "regression"):
			self.check_model_list(collection)
		self.check_tests(groups_by_id, members)
		self.check_presets(self.requirements)
		for g in groups_by_id:
			if g not in members:
				self.warn("groups.json", "group %s has no members" % g)
		if not self.errors:  # the combined catalogue, as build_catalogue.py exports it and the website builds it
			for name, doc in build_catalogue.outputs(self.root).items():
				self.schema("catalogue" if name == "catalogue.json" else "regression-catalogue", doc, name + " (as built from the models)")
		return len(mids) + len(regression)

	def check_model_list(self, collection):
		"""models/index.json (regression/models/index.json): the sorted list of the collection's model ids, which the
		website reads. It must name exactly the model folders, each once."""
		folder = collection_path(collection)
		where = folder + "/index.json"
		mids = model_ids(self.root, collection)
		path = os.path.join(self.root, *where.split("/"))
		if not os.path.exists(path):
			if mids:
				self.error(where, "missing: it lists the ids of the models in %s" % folder)
			return
		listed = load_json(path)
		if not isinstance(listed, list) or not all(isinstance(x, str) for x in listed):
			self.error(where, "must be a JSON array of model ids")
			return
		for mid in sorted({x for x in listed if listed.count(x) > 1}):
			self.error(where, "lists %s more than once" % mid)
		if listed != sorted(listed):
			self.error(where, "is not sorted")
		for mid in mids:
			if mid not in listed:
				self.error("%s/%s" % (folder, mid), "not listed in %s; add its id there" % where)
		for mid in sorted(set(listed) - set(mids)):
			self.error("%s/%s" % (folder, mid), "listed in %s, but there is no model folder with a model.json" % where)

	def check_tests(self, groups_by_id, members):
		"""regression/tests.json: unique ids, challenges that are challenge groups of groups.json, and for each test an instance (of either collection) with a
		file that contains the property and an exact reference result for it, which no pitfall agrees with. Also warns
		about regression models that no test uses."""
		where = build_catalogue.TESTS
		path = os.path.join(self.root, *where.split("/"))
		regression = [mid for mid, (c, _) in self.models.items() if c == "regression"]
		if not os.path.exists(path):
			if regression:
				self.error(where, "missing, but there are models in %s" % collection_path("regression"))
			return
		doc = load_json(path)
		if not self.schema("regression", doc, where):
			return
		ids = [t["id"] for t in doc["tests"]]
		for n in sorted({n for n in ids if ids.count(n) > 1}):
			self.error(where, "duplicate test id %s" % n)
		instances = {i["id"]: (mid, i) for mid, (_, m) in self.models.items() for i in m["instances"]}
		used_models, drawing = set(), {}
		for t in doc["tests"]:
			at = "%s: test %s" % (where, t["id"])
			for g in t["challenges"]:
				if g not in groups_by_id or groups_by_id[g]["kind"] != "challenge":
					self.error(at, "unknown challenge group %s" % g)
			members.update(expand_groups([g for g in t["challenges"] if g in groups_by_id], groups_by_id))
			if t["instance"] not in instances:
				self.error(at, "unknown instance %s" % t["instance"])
				continue
			mid, inst = instances[t["instance"]]
			used_models.add(mid)
			collection, m = self.models[mid]
			files = {f.get("file") or f["link"]["url"]: f for f in m["files"]}
			if t["property"] not in [p["name"] for p in m["properties"]]:
				self.error(at, "model %s has no property %s" % (mid, t["property"]))
				continue
			if not any(t["property"] in files[k]["properties"] and "translation" not in files[k] for k in inst["files"] if k in files):
				self.error(at, "no file of instance %s contains property %s" % (inst["id"], t["property"]))
			results = [r for r in inst.get("reference-results", []) if r["property"] == t["property"]]
			if not results:
				self.error(at, "instance %s has no reference result for %s, which would be the test's expected value" % (inst["id"], t["property"]))
				continue
			best = best_result(results)
			if best["method"] != "exact" and medal_of(best) != "platinum":
				self.error(at, "the reference result of %s for %s is not exact (method %s): a test needs an exact expected value"
					% (inst["id"], t["property"], best["method"]))
			for pitfall in t.get("pitfalls", []):
				if same_value(best["value"], pitfall["value"]):
					self.error(at, "pitfall %s agrees with the expected value" % json.dumps(pitfall["value"]))
			if "drawing-parameters" in t:
				open_params = {p["name"] for p in m["parameters"] if p["kind"] == "open"}
				for k in t["drawing-parameters"]:
					if k not in open_params:
						self.error(at, "drawing-parameters: %s is not an open parameter of %s" % (k, mid))
				other = drawing.setdefault(t["instance"], t["drawing-parameters"])
				if other != t["drawing-parameters"]:
					self.error(at, "drawing-parameters differ from those of another test of %s" % t["instance"])
			if not os.path.exists(os.path.join(self.root, *build_catalogue.GRAPHS.split("/"), t["instance"] + ".json")):
				self.warn(at, "no drawing of the model; run scripts/export_graphs.py")
		for mid in sorted(set(regression) - used_models):
			self.warn("%s/%s" % (collection_path("regression"), mid), "no regression test uses this model")


def exact_value(v):
	"""A value as a Fraction if it is exact (an integer or a fraction {num, den}), else None."""
	if isinstance(v, int) and not isinstance(v, bool):
		return Fraction(v)
	return value_as_fraction(v)


def same_value(expected, pitfall):
	"""Whether a pitfall of a regression test is the expected value: exactly equal if both are exact (2^-1100 is not 0),
	otherwise up to the usual tolerance of values_agree."""
	a, b = exact_value(expected), exact_value(pitfall)
	if a is not None and b is not None:
		return a == b
	return values_agree(expected, pitfall)


def about_models(message, mids):
	"""Whether a message of the checker concerns one of the models mids, or no model at all (groups.json, a model list, ...)."""
	for collection in ("benchmark", "regression"):
		prefix = collection_path(collection) + "/"
		if message.startswith(prefix):
			name = message[len(prefix):].split("/", 1)[0].split(":", 1)[0]
			return name == "index.json" or name in mids
	return True


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--root", default=QVBS_ROOT)
	ap.add_argument("--deep", action="store_true")
	ap.add_argument("--check-links", action="store_true")
	ap.add_argument("--models", default="", help="comma-separated model ids: report only their errors and warnings "
		"(and those of no model)")
	ap.add_argument("--quiet", action="store_true", help="do not print warnings")
	args = ap.parse_args(argv)
	c = Checker(args.root, args.deep, args.check_links)
	n = c.run()
	errors, warnings = c.errors, c.warnings
	mids = set(filter(None, args.models.split(",")))
	if mids:
		unknown = sorted(mids - set(c.models) - set(model_ids(args.root)) - set(model_ids(args.root, "regression")))
		if unknown:
			ap.error("no model %s" % ", ".join(unknown))
		errors = [e for e in errors if about_models(e, mids)]
		warnings = [w for w in warnings if about_models(w, mids)]
	if not args.quiet:
		for w in warnings:
			print("warning:", w)
	for e in errors:
		print("ERROR:", e)
	if mids:
		hidden = (len(c.errors) - len(errors), len(c.warnings) - len(warnings))
		print("%d models checked: %d errors, %d warnings of %s (other models: %d errors, %d warnings)" % (
			n, len(errors), len(warnings), ", ".join(sorted(mids)), hidden[0], hidden[1]))
	else:
		print("%d models checked: %d errors, %d warnings" % (n, len(errors), len(warnings)))
	return 1 if errors else 0


if __name__ == "__main__":
	sys.exit(main())
