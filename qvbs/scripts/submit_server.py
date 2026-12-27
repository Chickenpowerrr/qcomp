"""Submission helper: a local web form that guides a contributor through adding a model to QVBS (DESIGN.md,
"Submission helper").

Usage (normally inside the qvbs-submit image, see qvbs/submit/Dockerfile):
  python qvbs/scripts/submit_server.py --work DIR [--host 127.0.0.1] [--port 8080]

DIR is the contributor's workspace, in one of two modes (class Workspace):
- clone mode, for a pull request: DIR is the top folder of a (possibly sparse) clone of the repository. Each new model
  is qvbs/models/<id> (its files and the model.json the form writes), its id is added to qvbs/models/index.json, and
  proposed groups go into qvbs/groups.json; the git-ignored qvbs/.submit-helper.json lists the models the helper created
  and the groups it added, so that it never touches the other models. The last step shows the git commands.
- folder mode, for an email: DIR is a folder of its own, with one folder per new model and new-groups.json with the
  proposed groups; a DIR that holds model files itself is one model (the folder "."). The last step exports a .zip.
Nothing is sent anywhere: the helper only reads and writes DIR, runs the QVBS scripts on a private staging copy, and
offers the result as a .zip in both modes.

Steps (one page each in qvbs/submit/): 1 files, parameters and instances (with
storm-conv for PRISM models and UMB exports of instances, in the image), 2 metadata, 3 properties (filled in from the JANI
files), 4 checks (update_derived.py and validate.py --deep on the staging copy), 5 characteristics and 6 reference results
(compute_characteristics.py and compute_references.py; need Storm, i.e. the image), 7 preview (the website over the staging
copy) and 8 export.

The staging copy is a QVBS root of its own (schema, scripts, site, groups.json with the new groups, ... and models/<id>/
with a copy of each model folder), so the scripts run on it unchanged and see only the new models.
"""

import argparse
import datetime
import functools
import http.server
import io
import json
import mimetypes
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exact_numbers  # noqa: E402
import label_umb  # noqa: E402
import umb_properties  # noqa: E402
import update_derived  # noqa: E402
import validate  # noqa: E402
from property_shapes import _quantifier, jani_property_expressions, jani_shape, type_shape, with_query  # noqa: E402
from qvbs_common import COLLECTIONS, QVBS_ROOT, STORM_DIRECT, dump_json, load_json, load_schema, value_as_float, values_agree, write_json  # noqa: E402

UI_DIR = os.path.join(QVBS_ROOT, "submit")
# What the staging root needs besides the model: code and shared data, copied from this QVBS root.
STAGE_COPY = ["schema", "scripts", "site", "index.html", "regression.html", "groups.json", "cpu-data.json", "presets.json", "VERSION"]
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
JANI_TYPES = {"dtmc", "ctmc", "mdp", "ctmdp", "ma", "pta", "sta", "ha", "pha", "sha"}
ORIGINAL_LANGUAGES = {".prism": "PRISM", ".pm": "PRISM", ".nm": "PRISM", ".sm": "PRISM", ".props": "PRISM", ".pctl": "PRISM",
	".prctl": "PRISM", ".csl": "PRISM", ".modest": "Modest", ".drn": "DRN", ".ppddl": "PPDDL", ".dft": "Galileo"}
# The property types the form offers (schema: $defs/property-type), and the model types a JANI model type allows.
PROPERTY_TYPES = ["prob-reach", "prob-reach-time-bounded", "prob-reach-step-bounded", "prob-reach-reward-bounded", "exp-reward", "exp-time",
	"exp-steps", "exp-reward-time-bounded", "exp-reward-step-bounded", "exp-reward-time-instant", "steady-state-prob", "steady-state-reward",
	"multi-objective", "ltl"]
JANI_FORMALISMS = {"dtmc": ["dtmc", "pdtmc"], "mdp": ["mdp", "pmdp"], "sta": ["sta", "pta"]}
LOGICAL = {"∧", "∨", "¬", "⇒", "=", "≠", "<", "≤", ">", "≥"}
NEW_GROUPS = "new-groups.json"
STATE = ".submit-helper.json"  # clone mode: qvbs/<STATE> lists the helper's models, groups and tests (git-ignored); both modes: STEP1
STEP1 = "step1"  # in <STATE>, per model folder: the answers given in step 1 that model.json has no field for, and the files made
STATE_LOCK = threading.RLock()
MAKING = {}  # the conversions and exports that run: (model folder path, file name) -> {"proc", "stopped"}
CURRENT = threading.local()  # .job: the entry of MAKING this request works on
REGRESSION = "regression.json"  # folder mode: the regression models (folders) and the new regression tests
TESTS = "regression/tests.json"
# The sparse checkout of the contributing guide: the shared files, both model lists and the tests, without any model
# (new-model need not exist; see DESIGN.md, "Submission helper").
SPARSE_ADD = "git sparse-checkout add qvbs/models/new-model qvbs/regression/models/new-model"
MODEL_LINE = re.compile(r"^(?:regression/)?models/([^/]+)/")  # a validate.py message about one model
DATA_FILES = {"cpu-data.json", "presets.json", "VERSION"}  # shared data: taken from the clone in clone mode
HIDDEN = {"model.json", NEW_GROUPS, REGRESSION}
ROOT_MODEL = "."  # the workspace folder itself as a model folder


# ---------------------------------------------------------------- the model folder

class Work:
	"""The contributor's model folder (DIR)."""

	def __init__(self, path):
		self.path = os.path.abspath(path)  # not created here: the model may just have been deleted

	def draft_path(self):
		return os.path.join(self.path, "model.json")

	def draft(self):
		return load_json(self.draft_path()) if os.path.exists(self.draft_path()) else new_draft()

	def save_draft(self, model):
		"""Save the form's draft. The derived fields (update_derived.py) belong to the checks, which bring
		them up to date: those already in the file are kept, whatever the form sends."""
		if os.path.exists(self.draft_path()) and isinstance(model, dict):
			old = load_json(self.draft_path())
			if "file-sizes" in old:
				kept = {}
				for k, v in model.items():
					if k != "file-sizes":
						kept[k] = v
					if k == "files":  # where update_derived.py puts it
						kept["file-sizes"] = old["file-sizes"]
				kept.setdefault("file-sizes", old["file-sizes"])
				model = kept
			derived = {p.get("name"): {k: p[k] for k in update_derived.PROPERTY_FIELDS if k in p} for p in old.get("properties", []) if isinstance(p, dict)}
			if isinstance(model.get("properties"), list):
				model["properties"] = [dict({k: v for k, v in p.items() if k not in update_derived.PROPERTY_FIELDS}, **derived[p.get("name")])
					if isinstance(p, dict) and derived.get(p.get("name")) else p for p in model["properties"]]
		with STATE_LOCK:  # not while it is being deleted, nor after that
			if not os.path.isdir(self.path):
				raise ValueError("not saved: the model folder %s is gone (deleted?)" % os.path.basename(self.path))
			write_json(self.draft_path(), model)

	def files(self):
		"""The files of the model folder (not model.json), with sizes and times (ms); results/ files as 'results/<name>'."""
		out = []
		for name in sorted(os.listdir(self.path)):
			p = os.path.join(self.path, name)
			if name.startswith(".") or name in HIDDEN:
				continue
			if os.path.isfile(p):
				out.append({"name": name, "size": os.path.getsize(p), "mtime": os.stat(p).st_mtime_ns // 10**6})
			elif name == "results":
				out += [{"name": "results/" + r, "size": os.path.getsize(os.path.join(p, r))} for r in sorted(os.listdir(p))
					if os.path.isfile(os.path.join(p, r))]
		return out

	def file_path(self, name):
		"""Path of a file directly in the folder; ValueError for any other name (no paths, no hidden files)."""
		if not FILE_NAME.match(name or "") or name in HIDDEN:
			raise ValueError("not an allowed file name: %r (letters, digits and _ . + - only)" % name)
		return os.path.join(self.path, name)


LICENSE = "CC-BY-4.0"  # of every model in the benchmark set


def new_draft():
	today = datetime.date.today().isoformat()
	return {"qvbs-schema": "model/2", "id": "", "name": "", "formalism": "", "version": 1, "date": today,
		"version-history": [{"version": 1, "date": today, "notes": "Initial version."}],
		"authors": [{"name": "", "email": ""}], "submitter": {"name": "", "email": ""}, "source": "", "description": "",
		"references": [], "groups": [], "license": LICENSE, "parameters": [], "properties": [], "files": [], "instances": []}


# ---------------------------------------------------------------- regression/tests.json, edited as text

def inline_json(v):
	"""A value on one line, objects as { "a": 1 }."""
	if isinstance(v, dict):
		return "{ " + ", ".join("%s: %s" % (json.dumps(k, ensure_ascii=False), inline_json(x)) for k, x in v.items()) + " }" if v else "{}"
	if isinstance(v, list):
		return "[" + ", ".join(inline_json(x) for x in v) + "]"
	return json.dumps(v, ensure_ascii=False)


def format_json_value(v, depth, in_list=False):
	"""A value in the style of regression/tests.json: lists of strings and objects in a list (pitfalls) on one line,
	other objects on one line if short, else one key per line."""
	if isinstance(v, dict) and v:
		one = inline_json(v)
		if depth > 2 and (in_list or len(one) <= 100) and not any(isinstance(x, list) for x in v.values()):
			return one
		tab = "\t" * (depth + 1)
		return "{\n" + ",\n".join("%s%s: %s" % (tab, json.dumps(k, ensure_ascii=False), format_json_value(x, depth + 1)) for k, x in v.items()) + "\n" + "\t" * depth + "}"
	if isinstance(v, list) and any(isinstance(x, (dict, list)) for x in v):
		tab = "\t" * (depth + 1)
		return "[\n" + ",\n".join(tab + format_json_value(x, depth + 1, True) for x in v) + "\n" + "\t" * depth + "]"
	return inline_json(v)


def splice_tests(text, drop_ids, tests):
	"""regression/tests.json with the tests whose id is in drop_ids taken out and tests appended; every other test keeps its
	text exactly, so that a contribution changes only its own lines."""
	json.loads(text)  # a valid file
	nl = "\r\n" if "\r\n" in text else "\n"
	m = re.search(r'"tests"\s*:\s*\[', text)
	if not m:
		raise ValueError("%s has no list of tests" % TESTS)
	dec, pos, kept = json.JSONDecoder(), m.end(), []
	while True:
		while text[pos] in " \t\r\n,":
			pos += 1
		if text[pos] == "]":
			break
		obj, end = dec.raw_decode(text, pos)
		if not (isinstance(obj, dict) and obj.get("id") in drop_ids):
			kept.append(text[pos:end])
		pos = end
	items = kept + [format_json_value(t, 2).replace("\n", nl) for t in tests]
	body = ("," + nl).join("\t\t" + x for x in items)
	return text[:m.end()] + (nl + body + nl + "\t" if items else "") + text[pos:]


def locked(fn):
	"""One change of the state file at a time (a conversion may finish meanwhile)."""
	@functools.wraps(fn)
	def run(*args, **kw):
		with STATE_LOCK:
			return fn(*args, **kw)
	return run


def in_use(path):
	"""Whether something is there; an empty folder does not count (e.g. left behind when a model was deleted)."""
	return os.path.exists(path) and not (os.path.isdir(path) and not os.listdir(path))


# Requests run in parallel: no file is read while it is being written.
load_json, write_json = locked(load_json), locked(write_json)


class Workspace:
	"""The contributor's workspace: the model folders and the proposed new groups.

	Folder mode (an empty folder, for an email): DIR holds one folder per model and new-groups.json; a DIR that holds
	model files itself is one model (the folder ".").
	Clone mode (the top folder of a clone of the repository, for a pull request): the models are qvbs/models/<id> of the
	clone (qvbs/regression/models/<id>). The helper works only on the models it created, which it lists with the new groups
	and the regression tests in the git-ignored qvbs/.submit-helper.json. One submission is one model: the clone's shared
	files (the model list index.json, regression/tests.json, groups.json) get a model's entries only when it is submitted
	(submit_files), so that a pull request holds that model alone, however many models the helper has."""

	def __init__(self, path):
		self.path = os.path.abspath(path)
		os.makedirs(self.path, exist_ok=True)
		self.qvbs = os.path.join(self.path, "qvbs")
		self.clone = os.path.isfile(os.path.join(self.qvbs, "groups.json"))
		self.models_dir = os.path.join(self.qvbs, "models") if self.clone else self.path

	# --- clone mode: the state file, the model list and the sparse checkout

	def state_path(self):
		return os.path.join(self.qvbs if self.clone else self.path, STATE)

	def state(self):
		p = self.state_path()
		doc = load_json(p) if os.path.exists(p) else {}
		tests = doc.get("tests", [])
		if tests and all(isinstance(t, str) for t in tests):  # before 2026-12-16: the ids of its tests in regression/tests.json
			ids = set(tests)
			tests = [t for t in load_json(self.tests_path()).get("tests", []) if t.get("id") in ids] if os.path.isfile(self.tests_path()) else []
		return {"models": doc.get("models", []), "regression-models": doc.get("regression-models", []),
			"new-groups": doc.get("new-groups", []), "tests": tests, STEP1: doc.get(STEP1, {})}

	def save_state(self, state):
		write_json(self.state_path(), state)

	def step1(self, folder, change=None):
		"""What the helper keeps of step 1 of a model: {"answers": {...}, "made": {file: record}}. change(d) edits it."""
		with STATE_LOCK:
			state = self.state()
			d = dict({"answers": {}, "made": {}}, **state[STEP1].get(folder, {}))
			if change:
				before = json.dumps(d, sort_keys=True)
				change(d)
				if json.dumps(d, sort_keys=True) != before:
					state[STEP1][folder] = d
					self.save_state(state)
			return d

	def make(self, folder, output, request, run):
		"""Run a conversion or export and keep its record until model.json has it: the page may be reloaded meanwhile."""
		work = self.work(folder)
		key = (work.path, output)
		if key in MAKING:
			raise ValueError("%s is being made already" % output)
		MAKING[key] = CURRENT.job = {"proc": None, "stopped": False}
		try:
			result = run(work)
			times = {f["name"]: f.get("mtime") for f in work.files()}
			self.step1(folder, lambda d: d["made"].update({output: {"request": request, "mtime": times.get(output),
				"result": {k: v for k, v in result.items() if k not in ("files", "log")}}}))
			return result
		finally:
			CURRENT.job = None
			drop_hidden(work, ".making-" + output)  # of one that was stopped
			MAKING.pop(key, None)

	def stop_making(self, folder, output=None):
		"""Stop making this file (or all files of the model); nothing is kept of it. Returns whether something was running."""
		path = self.work(folder).path
		jobs = [job for (p, n), job in list(MAKING.items()) if p == path and output in (None, n)]
		for job in jobs:
			with STATE_LOCK:
				job["stopped"] = True
				if job["proc"] is not None:
					job["proc"].kill()
		return bool(jobs)

	def unrecorded(self, folder):
		"""The files made here whose record model.json lacks (as they were made: not replaced since), and those being made."""
		work = self.work(folder)
		times = {f["name"]: f.get("mtime") for f in work.files()}
		has = {f.get("file"): f.get("conversion") for f in work.draft().get("files", []) if isinstance(f, dict)}

		def prune(d):
			d["made"] = {n: x for n, x in d["made"].items() if times.get(n) == x["mtime"] and has.get(n) != x["result"].get("conversion")}
		made = self.step1(folder, prune)["made"]
		return {"made": [dict(x, file=n) for n, x in made.items()], "making": sorted(n for p, n in list(MAKING) if p == work.path)}

	def regression_doc(self):
		"""Folder mode: regression.json, the folders of the regression models and the new tests."""
		p = os.path.join(self.path, REGRESSION)
		doc = load_json(p) if os.path.exists(p) else {}
		return {"models": doc.get("models", []), "tests": doc.get("tests", [])}

	def save_regression_doc(self, doc):
		p = os.path.join(self.path, REGRESSION)
		if doc["models"] or doc["tests"]:
			write_json(p, doc)
		elif os.path.exists(p):
			os.remove(p)

	def collection(self, folder):
		"""benchmark or regression: where the model goes in the repository."""
		regression = self.state()["regression-models"] if self.clone else self.regression_doc()["models"]
		return "regression" if folder in regression else "benchmark"

	def collection_dir(self, collection):
		return os.path.join(self.qvbs, *COLLECTIONS[collection].split("/")) if self.clone else self.path

	def index_path(self, collection="benchmark"):
		return os.path.join(self.collection_dir(collection), "index.json")

	def tests_path(self):
		return os.path.join(self.qvbs, *TESTS.split("/"))

	def sparse_patterns(self):
		"""The cone patterns of a sparse clone (.git/info/sparse-checkout), or None for a full clone."""
		p = os.path.join(self.path, ".git", "info", "sparse-checkout")
		if not os.path.isfile(p):
			return None
		with open(p, encoding="utf-8") as f:
			return {line.strip() for line in f if line.strip()}

	def outside_sparse(self, mid, collection="benchmark"):
		"""Whether git would refuse to add qvbs/models/<mid> (or qvbs/regression/models/<mid>) because it is outside the
		sparse checkout."""
		patterns = self.sparse_patterns()
		if patterns is None or ("/*" in patterns and "!/*/" not in patterns):
			return False
		# Cone mode: a folder is checked out with everything in it if it, or a folder above it, is listed as "/<folder>/"
		# without the "!/<folder>/*/" that limits a parent folder to its files.
		parts = ["qvbs"] + COLLECTIONS[collection].split("/") + [mid]
		return not any("/%s/" % d in patterns and "!/%s/*/" % d not in patterns
			for d in ("/".join(parts[:k]) for k in range(1, len(parts) + 1)))

	def mode(self):
		return "clone" if self.clone else "folder"

	def is_clone(self):
		"""Started in some other part of a clone, or another repository: not a place for models."""
		if self.clone:
			return False
		entries = os.listdir(self.path)
		return ".git" in entries or "qvbs" in entries or os.path.isfile(os.path.join(self.path, "model.schema.json")) \
			or (os.path.isfile(os.path.join(self.path, "groups.json")) and os.path.isdir(os.path.join(self.path, "models")))

	def folder_warning(self):
		if self.clone or not self.is_clone():
			return ""
		if os.path.isfile(os.path.join(self.path, "groups.json")):
			return ("This is the qvbs folder of a clone. Stop the helper (Ctrl+C) and start it again one folder up, in the top "
				"folder of the clone, so that it can add your model to qvbs/models.")
		if os.path.isfile(os.path.join(self.path, ".git", "info", "sparse-checkout")) and not os.path.exists(self.qvbs):
			return ("This is a sparse clone without the qvbs folder. Stop the helper (Ctrl+C), run %s in this folder (this gets "
				"the shared files and the model lists, not the models), and start the helper again." % SPARSE_ADD.replace(" add ", " set "))
		return ("This folder looks like part of a clone of a repository, not its top folder. Stop the helper (Ctrl+C) and start "
			"it again in the top folder of your clone of the QVBS repository, or in a new, empty folder.")

	def sparse_message(self, missing):
		return ("Your clone has no %s: it is a sparse clone without the shared files. Run %s in the top folder of the clone "
			"(this gets the shared files and the model lists, not the models), then reload this page." % (missing, SPARSE_ADD))

	# --- the model folders

	def folders(self):
		"""The model folders: in clone mode the models the helper created; in folder mode every subfolder, and the
		workspace itself if it holds files (a single model)."""
		if self.clone:
			st = self.state()
			return [m for m in st["models"] if os.path.isdir(os.path.join(self.collection_dir("benchmark"), m))] + \
				[m for m in st["regression-models"] if os.path.isdir(os.path.join(self.collection_dir("regression"), m))]
		if self.is_clone():
			return []
		entries = sorted(os.listdir(self.path))
		out = [ROOT_MODEL] if any(os.path.isfile(os.path.join(self.path, e)) and not e.startswith(".") and e not in (NEW_GROUPS, REGRESSION)
			for e in entries) else []
		return out + [e for e in entries if os.path.isdir(os.path.join(self.path, e)) and not e.startswith(".")
			and e != "results" and FILE_NAME.match(e)]

	def resolve(self, folder):
		"""The model folder named folder; an empty name means the only one."""
		folders = self.folders()
		if not folder and len(folders) == 1:
			folder = folders[0]
		if folder not in folders:
			raise ValueError("no model folder %r in the workspace" % folder if folder else "choose a model first")
		return folder

	def work(self, folder):
		folder = self.resolve(folder)
		return Work(self.path if folder == ROOT_MODEL else os.path.join(self.collection_dir(self.collection(folder)), folder))

	def drafts(self):
		"""(folder, collection, draft) of every model, reading the workspace's list of models once."""
		regression = self.state()["regression-models"] if self.clone else self.regression_doc()["models"]
		out = []
		for folder in self.folders():
			c = "regression" if folder in regression else "benchmark"
			out.append((folder, c, Work(self.path if folder == ROOT_MODEL else os.path.join(self.collection_dir(c), folder)).draft()))
		return out

	def models(self):
		out = []
		for folder, collection, m in self.drafts():
			e = {"folder": folder, "id": m.get("id", ""), "name": m.get("name", ""), "collection": collection}
			if self.clone:
				e["outside_sparse"] = self.outside_sparse(folder, e["collection"])
			out.append(e)
		return out

	@locked
	def new_model(self, name, copy_from=None, collection="benchmark"):
		"""A new model folder <name> with a draft whose id is <name>; with copy_from, the details models of one
		contribution usually share (people, source, references, groups) are copied from that model. A
		regression model (collection "regression") is a model for regression tests. In clone mode the folder is
		qvbs/models/<name> (qvbs/regression/models/<name>); its id goes into that folder's index.json when it is submitted."""
		if collection not in COLLECTIONS:
			raise ValueError("unknown kind of model %r" % collection)
		if not FILE_NAME.match(name or "") or name == "results" or not re.match(load_schema("model")["$defs"]["identifier"]["pattern"], name):
			raise ValueError("not an allowed model id: %r (letters, digits and _ . + - only)" % name)
		if any(in_use(os.path.join(self.collection_dir(c), name)) for c in COLLECTIONS) or any(m["id"] == name for m in self.models()):
			raise ValueError("there is already a model %r" % name)
		if self.clone:
			if not os.path.isfile(self.index_path(collection)):
				raise ValueError(self.sparse_message("qvbs/%s/index.json" % COLLECTIONS[collection]))
			for c in COLLECTIONS:  # model ids are unique over both collections
				if os.path.isfile(self.index_path(c)) and name in load_json(self.index_path(c)):
					raise ValueError("there is already a model %r in %s" % (name, "the regression tests" if c == "regression" else "the benchmark set"))
		draft = new_draft()
		draft["id"] = name
		if copy_from:
			src = self.work(copy_from).draft()
			for k in ("authors", "submitter", "ai-assistance", "source", "references", "groups", "original"):
				if src.get(k):
					draft[k] = json.loads(json.dumps(src[k]))
		folder = os.path.join(self.collection_dir(collection), name)
		os.makedirs(folder, exist_ok=True)  # it may be there, empty
		Work(folder).save_draft(draft)
		if self.clone:
			state = self.state()
			key = "regression-models" if collection == "regression" else "models"
			state[key] = state[key] + [name]
			self.save_state(state)
		elif collection == "regression":
			doc = self.regression_doc()
			doc["models"] = doc["models"] + [name]
			self.save_regression_doc(doc)
		return name

	@locked
	def delete_model(self, folder):
		"""Delete a model: its folder is moved to the hidden folder .trash/<folder>.<time> of the workspace (the qvbs folder
		in clone mode), from where it can be moved back by hand, and it leaves the model lists. The regression tests on its
		instances go with it, into regression-tests.json in that folder. Returns the trash path and the ids of those tests."""
		if folder == ROOT_MODEL:
			raise ValueError("the model in the folder itself cannot be deleted here: move its files away by hand")
		collection = self.collection(folder)
		src = os.path.join(self.collection_dir(collection), folder)
		base = self.qvbs if self.clone else self.path
		dest = os.path.join(base, ".trash", "%s.%s" % (folder, datetime.datetime.now().strftime("%Y%m%d-%H%M%S")))
		os.makedirs(os.path.dirname(dest), exist_ok=True)
		tests = self.tests()
		gone = [t for t in tests if t.get("instance") == folder or str(t.get("instance", "")).startswith(folder + ".")]
		self.stop_making(folder)
		shutil.move(src, dest)
		if gone:
			write_json(os.path.join(dest, "regression-tests.json"), {"tests": gone})
			self.save_tests([t for t in tests if t not in gone])
		if self.clone:
			p = self.index_path(collection)
			if os.path.isfile(p) and folder in load_json(p):  # submitted before
				write_json(p, [m for m in load_json(p) if m != folder])
			drop = {t["id"] for t in gone}
			if drop and os.path.isfile(self.tests_path()) and drop & {t.get("id") for t in load_json(self.tests_path()).get("tests", [])}:
				with open(self.tests_path(), encoding="utf-8", newline="") as f:
					text = splice_tests(f.read(), drop, [])
				with open(self.tests_path(), "w", encoding="utf-8", newline="") as f:
					f.write(text)
			state = self.state()
			key = "regression-models" if collection == "regression" else "models"
			state[key] = [m for m in state[key] if m != folder]
			self.save_state(state)
		elif collection == "regression":
			doc = self.regression_doc()
			doc["models"] = [m for m in doc["models"] if m != folder]
			self.save_regression_doc(doc)
		if self.state()[STEP1].get(folder):
			state = self.state()
			del state[STEP1][folder]
			self.save_state(state)
		return os.path.relpath(dest, self.path).replace(os.sep, "/"), [t["id"] for t in gone]

	# --- regression tests

	def tests(self):
		"""The regression tests of this workspace (in clone mode kept in the state file until their model is submitted)."""
		return self.state()["tests"] if self.clone else self.regression_doc()["tests"]

	@locked
	def save_tests(self, tests):
		"""Replace this workspace's tests. In clone mode they stay in the state file; submit_files writes a model's tests
		into regression/tests.json."""
		if not isinstance(tests, list) or not all(isinstance(t, dict) and isinstance(t.get("id"), str) and t["id"] for t in tests):
			raise ValueError("each test needs an id")
		ids = [t["id"] for t in tests]
		if len(set(ids)) != len(ids):
			raise ValueError("two tests have the same id")
		if not self.clone:
			doc = self.regression_doc()
			doc["tests"] = tests
			self.save_regression_doc(doc)
			return
		state = self.state()
		if os.path.isfile(self.tests_path()):
			taken = {t.get("id") for t in load_json(self.tests_path()).get("tests", [])} - {t.get("id") for t in state["tests"]}
			clash = sorted(taken.intersection(ids))
			if clash:
				raise ValueError("there is already a test %s in %s; choose another id" % (clash[0], TESTS))
		state["tests"] = tests
		self.save_state(state)

	def model_tests(self, folder):
		"""The workspace's tests that go with the model in folder: those on its instances, and for a regression model also
		those on instances of no regression model of the workspace (e.g. of a benchmark model), as its step Regression tests shows them."""
		if self.collection(folder) != "regression":
			return []
		ids = [f for f in self.folders() if f != ROOT_MODEL and self.collection(f) == "regression"]
		return [t for t in self.tests() if instance_model(str(t.get("instance", "")), ids) in (folder, None)]

	def model_new_groups(self, folder):
		"""The proposed groups that the model in folder or its tests use."""
		used = set(self.work(folder).draft().get("groups", []))
		for t in self.model_tests(folder):
			used.update(t.get("challenges", []))
		return [g for g in self.new_groups() if g.get("id") in used]

	def submit_files(self, folder):
		"""Clone mode, for submitting one model: write its entries into the clone's shared files, i.e. its id into the
		model list, its tests into regression/tests.json (the other tests keep their text exactly) and the new groups it
		uses into groups.json. Entries of other models are not added. Returns the paths to commit, from the clone's top."""
		if not self.clone:
			raise ValueError("only in a clone of the repository")
		folder = self.resolve(folder)
		collection = self.collection(folder)
		index = self.index_path(collection)
		if not os.path.isfile(index):
			raise ValueError(self.sparse_message("qvbs/%s/index.json" % COLLECTIONS[collection]))
		ids = load_json(index)
		if folder not in ids:
			write_json(index, sorted(ids + [folder]))
		paths = ["qvbs/%s/%s" % (COLLECTIONS[collection], folder), "qvbs/%s/index.json" % COLLECTIONS[collection]]
		tests = self.model_tests(folder)
		if tests:
			if not os.path.isfile(self.tests_path()):
				raise ValueError(self.sparse_message("qvbs/" + TESTS))
			with open(self.tests_path(), encoding="utf-8", newline="") as f:
				text = f.read()
			text = splice_tests(text, {t["id"] for t in tests}, tests)
			with open(self.tests_path(), "w", encoding="utf-8", newline="") as f:
				f.write(text)
			paths.append("qvbs/" + TESTS)
		groups = self.model_new_groups(folder)
		if groups:
			p = os.path.join(self.qvbs, "groups.json")
			doc = load_json(p)
			ids_new = {g["id"] for g in groups}
			doc["groups"] = [g for g in doc["groups"] if g["id"] not in ids_new]  # an earlier version of one of them
			write_json(p, self.with_new_groups(doc, groups))
			paths.append("qvbs/groups.json")
		return paths

	def check_id(self, folder, model):
		"""The id is the name of the model's folder (except for the model in the workspace folder itself)."""
		folder = self.resolve(folder)
		if folder != ROOT_MODEL and isinstance(model, dict) and model.get("id") != folder:
			raise ValueError("the model id is the name of its folder %s and cannot be changed; to use another id, create a "
				"new model (it can start from a copy of this one) and delete this one" % (
				"qvbs/%s/%s" % (COLLECTIONS[self.collection(folder)], folder) if self.clone else folder))

	# --- groups

	def new_groups(self):
		if self.clone:
			return self.state()["new-groups"]
		p = os.path.join(self.path, NEW_GROUPS)
		return load_json(p) if os.path.exists(p) else []

	@locked
	def save_new_groups(self, groups):
		if not isinstance(groups, list) or not all(isinstance(g, dict) for g in groups):
			raise ValueError("the new groups must be a list of objects")
		if self.clone:
			state = self.state()
			state["new-groups"] = groups
			self.save_state(state)  # groups.json gets them when a model that uses them is submitted (submit_files)
			return
		p = os.path.join(self.path, NEW_GROUPS)
		if groups:
			write_json(p, groups)
		elif os.path.exists(p):
			os.remove(p)

	def base_groups(self):
		"""groups.json without the new groups: the image's file, or the clone's without the groups the helper added."""
		if not self.clone:
			return load_json(os.path.join(QVBS_ROOT, "groups.json"))
		doc = load_json(os.path.join(self.qvbs, "groups.json"))
		added = {g.get("id") for g in self.state()["new-groups"]}
		doc["groups"] = [g for g in doc["groups"] if g["id"] not in added]
		return doc

	@staticmethod
	def with_new_groups(doc, groups, mark=False):
		"""doc with the groups added after the last group of their kind (marked "new": true with mark)."""
		doc = json.loads(json.dumps(doc))
		known = {g["id"] for g in doc["groups"]}
		for g in groups:
			if g.get("id") in known:
				continue
			g = dict(g, new=True) if mark else dict(g)
			same = [k for k, x in enumerate(doc["groups"]) if x["kind"] == g.get("kind")]
			doc["groups"].insert(same[-1] + 1 if same else len(doc["groups"]), g)
		return doc

	def groups(self, mark=False):
		"""groups.json with the new groups added after the last group of their kind (marked "new": true with mark)."""
		return self.with_new_groups(self.base_groups(), self.new_groups(), mark)

	def data_path(self, name):
		"""A shared data file (groups.json, cpu-data.json, ...): the clone's, if it has one, else the image's."""
		if self.clone and os.path.exists(os.path.join(self.qvbs, name)):
			return os.path.join(self.qvbs, name)
		return os.path.join(QVBS_ROOT, name)


def referenced_files(model):
	"""Every local file model.json names: model files, their originals and property files, and reference runs."""
	names = set()
	for f in model.get("files", []):
		if f.get("file"):
			names.add(f["file"])
		names.update((f.get("original") or {}).get("files", []))
		names.update(p["file"] for p in f.get("property-files", []) if p.get("file"))
		names.update((f.get("conversion") or {}).get("inputs", []))
	names.update(r["file"] for r in model.get("runs", []) if r.get("file"))
	for inst in model.get("instances", []):
		names.update(r["run"] for r in inst.get("reference-results", []) if r.get("run"))
	runs = {n for n in names if n.startswith("results/")}
	for r in list(runs):  # a run file comes with its log
		names.add(r[:-len(".json")] + ".txt" if r.endswith(".json") else r)
	return names


# ---------------------------------------------------------------- reading JANI files

def property_type(expression, shape):
	"""The QVBS type string of a JANI property, from its shape (property_shapes.jani_shape); None if unknown."""
	if shape is None:
		return None
	m = shape["measure"]
	if m == "multi-objective":
		return "multi-objective"
	if m == "ltl":
		return "ltl"
	if m == "probability":
		return "prob-reach" + ("-%s-bounded" % shape["bounds"][0] if shape.get("bounds") else "")
	e = expression.get("values") if isinstance(expression, dict) and expression.get("op") == "filter" else expression
	q = _quantifier(e)[0] or {}
	if m == "long-run":
		e = q.get("exp")
		return "steady-state-prob" if isinstance(e, bool) or (isinstance(e, dict) and e.get("op") in LOGICAL) else "steady-state-reward"
	if shape.get("horizon") in ("cumulative", "instant"):
		kind = "time" if "time-instant" in q else "step" if "step-instant" in q else "reward"
		return "exp-reward-%s-%s" % (kind, "bounded" if shape["horizon"] == "cumulative" else "instant")
	if shape.get("bounds"):
		return "exp-reward-%s-bounded" % shape["bounds"][0]
	return "exp-reward"


def fitting_types(expression, shape):
	"""The property types a JANI property can have: the one its expression determines (property_type), except where the
	expression does not say: an expected reward until a goal may be a reward, a time or a number of steps, and a long-run
	average may be a probability written as the average of a 0/1 reward (e.g. unavailability)."""
	derived = property_type(expression, shape)
	for group in (["exp-reward", "exp-time", "exp-steps"], ["steady-state-prob", "steady-state-reward"]):
		if derived in group:
			return group
	return [derived] if derived else []


def constant_type(c):
	t = c.get("type")
	if isinstance(t, dict):  # bounded type
		return "integer in [%s, %s]" % (t.get("lower-bound", "…"), t.get("upper-bound", "…"))
	return {"int": "integer", "real": "real", "bool": "Boolean"}.get(t, str(t))


# The model types and the basic variable types of the JANI specification (https://jani-spec.org).
JANI_MODEL_TYPES = ("lts", "dtmc", "ctmc", "mdp", "ctmdp", "ma", "ta", "pta", "sta", "ha", "pha", "sha")
JANI_BASIC_TYPES = ("bool", "int", "real", "clock", "continuous")


def jani_problems(jani):
	"""Where a JANI file departs from the JANI specification in what the helper reads: the model type, the features
	(names) and the types of the variables and constants. A list of messages for the contributor."""
	problems = []
	for key, what in (("automata", "automata"), ("system", "system composition")):
		if key not in jani:
			problems.append("there is no %s (\"%s\")" % (what, key))
	if isinstance(jani.get("automata"), list) and not jani["automata"]:
		problems.append("the list of automata is empty")
	if jani.get("type") not in JANI_MODEL_TYPES:
		problems.append("the model type %s is not a JANI model type (%s)" % (json.dumps(jani.get("type")), ", ".join(JANI_MODEL_TYPES)))
	features = jani.get("features", [])
	if not isinstance(features, list):
		problems.append("features must be a list of feature names")
	else:
		bad = [i for i, f in enumerate(features) if not isinstance(f, str) or not f]
		if bad:
			problems.append("features has entries that are not feature names: %s (left out of requires)" % ", ".join(
				"%s at position %d" % (json.dumps(features[i]), i + 1) for i in bad))
	declared = [("variable", v) for v in jani.get("variables", [])] + [("constant", c) for c in jani.get("constants", [])]
	for a in jani.get("automata", []):
		declared += [("variable", v) for v in a.get("variables", [])]
	odd = {}
	for kind, v in declared:
		t = v.get("type")
		if not isinstance(t, dict) and t not in JANI_BASIC_TYPES:  # a dict is a bounded type or an extension's type
			odd.setdefault(json.dumps(t), []).append(v.get("name", "?"))
	for t, names in odd.items():
		problems.append("the type %s is not a JANI type (used by %s%s)" % (t, ", ".join(names[:5]), ", …" if len(names) > 5 else ""))
	return problems


def analyse_jani(path, formalism_hint=None):
	"""What a JANI file tells about the model: type, requirements, open constants and properties (name, type), and
	where it departs from the JANI specification (problems)."""
	jani = load_json(path)
	formalism = jani.get("type", "")
	formalism = formalism if isinstance(formalism, str) else ""
	features = jani.get("features", [])
	features = [f for f in features if isinstance(f, str) and f] if isinstance(features, list) else []
	consts = [{"name": c["name"], "type": constant_type(c)} for c in jani.get("constants", []) if "value" not in c]
	# constants with a literal value: perhaps parameters hard-coded in this file (file parameters)
	fixed = [{"name": c["name"], "type": constant_type(c), "value": c["value"]} for c in jani.get("constants", [])
		if isinstance(c.get("value"), (int, float, bool)) and c.get("name")]
	props = []
	for p in jani.get("properties", []):
		shape = jani_shape(p.get("expression"), formalism_hint or formalism)
		objectives = []
		if shape and shape["measure"] == "multi-objective":
			for o, s in zip(p["expression"].get("values", p["expression"]).get("properties", []), shape["objectives"]):
				objectives.append({k: v for k, v in (("direction", s.get("opt")), ("bound", s.get("bound"))) if v})
		props.append({"name": p["name"], "type": property_type(p.get("expression"), shape), "objectives": objectives,
			"types": fitting_types(p.get("expression"), shape), "description": p.get("comment", "")})
	return {"formalism": formalism, "formalisms": JANI_FORMALISMS.get(formalism, [formalism] if formalism in JANI_TYPES else []),
		"requires": ["jani"] + ["jani:" + f for f in features], "constants": consts, "fixed": fixed,
		"order": [c["name"] for c in jani.get("constants", []) if c.get("name")], "properties": props,
		"problems": jani_problems(jani)}


PRISM_PROPERTY = re.compile(r'^\s*"([^"]+)"\s*:')


def prism_property_comments(path):
	"""The comment lines right above each named property ("name": ...) of a PRISM property file, without RESULT lines:
	suggestions for the properties' descriptions."""
	out, comment = {}, []
	with open(path, encoding="utf-8", errors="replace") as f:
		for line in f:
			t = line.strip()
			if t.startswith("//"):
				text = t.lstrip("/").strip()
				if text and not text.upper().startswith("RESULT"):
					comment.append(text)
				continue
			m = PRISM_PROPERTY.match(t)
			if m and comment:
				out[m.group(1)] = " ".join(comment)
			if t:
				comment = []
	return out


def draft_shapes(work, model):
	"""The shape of each named property of a draft, as update_derived.py will derive it (property_shapes.model_shapes),
	for showing in step 1: from the property's JANI expression, or else from its type. A draft may be incomplete, so a
	property whose shape cannot be derived yet is left out."""
	props = [p for p in model.get("properties", []) if isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"]]
	files = [f for f in model.get("files", []) if isinstance(f, dict) and f.get("format") == "jani" and isinstance(f.get("file"), str)
		and isinstance(f.get("properties"), list)]
	m = {"formalism": model.get("formalism") or "", "properties": props, "files": files}
	try:
		expressions = jani_property_expressions(work.path, m)
	except Exception:  # noqa: BLE001 -- e.g. a JANI file that does not parse: step 1 reports it
		expressions = {}
	by_name, shapes = {p["name"]: p for p in props}, {}
	for p in props:
		try:
			s = jani_shape(expressions[p["name"]], m["formalism"]) if p["name"] in expressions else None
			s = dict(s, source="jani") if s is not None else dict(type_shape(p, m["formalism"], by_name), source="type")
			shapes[p["name"]] = with_query(s, p)
		except Exception:  # noqa: BLE001 -- no type yet, an unknown type, …
			pass
	return shapes


def analyse(work):
	"""Suggestions from the files of the model folder: per JANI file what analyse_jani() finds (or the error), the UMB
	files (with the JANI file they were probably exported from: the one whose name is the longest prefix of theirs, or
	the only one), and the other files: the JANI files whose names start with an original's, and the model type and
	constants of a PRISM file."""
	files = [f["name"] for f in work.files() if not f["name"].startswith("results/")]
	out = {"jani": [], "umb": [], "others": []}
	for name in files:
		if name.endswith(".jani"):
			try:
				out["jani"].append(dict(analyse_jani(work.file_path(name)), file=name))
			except Exception as e:  # noqa: BLE001 -- shown to the contributor
				out["jani"].append({"file": name, "error": "cannot read this JANI file: %s" % e})
	stems = {n[:-len(".jani")]: n for n in files if n.endswith(".jani")}
	for name in files:
		if name.endswith(".umb"):
			prefixed = sorted((st for st in stems if name.startswith((st + ".", st + "-"))), key=len)
			src = stems[prefixed[-1]] if prefixed else next(iter(stems.values())) if len(stems) == 1 else None
			out["umb"].append({"file": name, "derived-from": src})
	others = [n for n in files if not n.endswith((".jani", ".umb"))]
	originals = {}  # original -> its JANI files: per JANI file, the originals with the longest stem that its name starts with
	for st, jani in stems.items():
		near = {n: os.path.splitext(n)[0] for n in others if st == os.path.splitext(n)[0] or st.startswith(tuple(os.path.splitext(n)[0] + c for c in ".-_"))}
		for n, o in near.items():
			if len(o) == max(map(len, near.values())):
				originals.setdefault(n, []).append(jani)
	for name in others:
		ext = os.path.splitext(name)[1]
		other = {"file": name, "language": ORIGINAL_LANGUAGES.get(ext.lower()),
			"originals-of": originals.get(name) or (list(stems.values()) if len(stems) == 1 else [])}
		if ext.lower() in (".props", ".pctl", ".prctl", ".csl"):
			try:
				other["descriptions"] = prism_property_comments(work.file_path(name))
			except OSError:
				pass
		if ext.lower() in (".prism", ".pm", ".nm", ".sm"):
			try:
				other["prism"] = prism_info(work.file_path(name))
			except OSError:
				pass
		out["others"].append(other)
	out["files"] = work.files()  # the folder as it is now, also with files copied into it outside the helper
	return out


# ---------------------------------------------------------------- converting PRISM to JANI

CONSTANTS = re.compile(r"^[A-Za-z_]\w*=[^,=\s]+(,[A-Za-z_]\w*=[^,=\s]+)*$")
CONVERT_TIMEOUT = 600
COMPARE_SECONDS = 4  # for comparing the properties of a UMB file, on top of loading it
# The PRISM model types storm-conv reads (Storm 2.0.0; tried one by one): any other first word is a parsing error.
STORM_PRISM_TYPES = ("dtmc", "ctmc", "mdp", "ma", "pomdp", "pta", "smg")


def prism_model_type(path):
	"""The first word of a PRISM file (its model type), after comments and blank lines; None for an empty file."""
	with open(path, encoding="utf-8", errors="replace") as f:
		for line in f:
			words = line.split("//", 1)[0].split()
			if words:
				return words[0]
	return None


# What JANI and UMB call the PRISM model types whose name differs; and the types Storm exports as an exact UMB file
# (Storm 2.0.0, tried one by one): from a JANI file, or from the PRISM file for those without a JANI model type.
# Not: PTAs (made through their digital-clocks MDP), CTMDPs (not read) and parametric models ("Export of rational
# functions to UMB is not supported").
PRISM_FORMALISMS = {"smg": "tsg"}
UMB_FROM_JANI = ("dtmc", "ctmc", "mdp", "ma")
UMB_FROM_PRISM = ("pomdp", "tsg", "imdp")
FORMALISM_NAMES = {"pomdp": "POMDPs", "tsg": "stochastic games", "imdp": "interval MDPs", "idtmc": "interval DTMCs"}
PRISM_INTERVAL = re.compile(r"(?:->|\+)\s*\[[^\[\]]*,[^\[\]]*\]\s*:")
PRISM_CONSTANT = re.compile(r"\bconst\s+(?:(int|double|bool)\s+)?([A-Za-z_]\w*)\s*(?:=\s*([^;]*?)\s*)?;")
PRISM_LITERAL = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?$|true$|false$")


def prism_info(path):
	"""What a PRISM file says about its model: its model type as in model.json ("formalism"; an MDP with intervals of
	probabilities is an imdp, which PRISM and Storm call an mdp), its undefined constants with their JANI types, those
	fixed to a literal value (perhaps parameters hard-coded in this file), and the names of all in declaration order."""
	with open(path, encoding="utf-8", errors="replace") as f:
		text = re.sub(r"//[^\n]*", "", f.read())
	kind = prism_model_type(path)
	formalism = PRISM_FORMALISMS.get(kind, kind)
	if formalism in ("mdp", "dtmc") and PRISM_INTERVAL.search(text):
		formalism = "i" + formalism
	types = {"double": "real", "bool": "Boolean"}
	found = PRISM_CONSTANT.findall(text)
	return {"formalism": formalism, "constants": [{"name": n, "type": types.get(t, "integer")} for t, n, v in found if not v],
		"fixed": [{"name": n, "type": types.get(t, "integer"), "value": json.loads(v)} for t, n, v in found if PRISM_LITERAL.match(v)],
		"order": [n for _, n, _ in found]}


class Stopped(ValueError):
	"""The contributor stopped a conversion or export."""


def run_tool(cmd, cwd, timeout=CONVERT_TIMEOUT):
	"""Run a converter or Storm like subprocess.run, so that Workspace.stop_making can stop it. The TimeoutExpired of one
	that takes too long has what it printed."""
	job = getattr(CURRENT, "job", None) or {"proc": None, "stopped": False}
	with STATE_LOCK:
		if job["stopped"]:
			raise Stopped("stopped")
		p = job["proc"] = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
	try:
		out, err = p.communicate(timeout=timeout)
	except subprocess.TimeoutExpired:
		p.kill()
		out, err = p.communicate()
		if job["stopped"]:
			raise Stopped("stopped")
		raise subprocess.TimeoutExpired(cmd, timeout, out, err)
	finally:
		with STATE_LOCK:
			job["proc"] = None
	if job["stopped"]:
		raise Stopped("stopped")
	return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def begin(work, inputs, output):
	"""Before making a file: a hidden name to write it to (so that an unfinished file is never listed), and the times of its
	inputs, to see whether one is replaced meanwhile."""
	return ".making-" + output, {n: os.stat(work.file_path(n)).st_mtime_ns for n in inputs if n}


def finish(work, hidden, output, inputs):
	"""Give the file its name. It is newer than its inputs, or older if one was replaced while it was made. Whole seconds:
	a folder mounted in Docker may not keep more, and its clock may differ from the computer's."""
	path, second = os.path.join(work.path, hidden), 10**9
	now = {n: os.stat(work.file_path(n)).st_mtime_ns if os.path.isfile(work.file_path(n)) else None for n in inputs}
	if now != inputs:
		at = min(t for n, t in now.items() if t and t != inputs[n]) if any(t and t != inputs[n] for n, t in now.items()) else 2 * second
		os.utime(path, ns=((at // second - 1) * second,) * 2)
	elif os.stat(path).st_mtime_ns < max(inputs.values()):
		os.utime(path, ns=((max(inputs.values()) // second + 1) * second,) * 2)
	os.replace(path, work.file_path(output))


def drop_hidden(work, hidden):
	try:
		os.remove(os.path.join(work.path, hidden))
	except FileNotFoundError:
		pass


def converter():
	"""The path of storm-conv, or None (it is in the helper's image)."""
	return shutil.which("storm-conv")


def conversion_command(model, props, constants, output, compat=False):
	"""storm-conv's command line (a list) for a PRISM model, an optional property file and constants, writing output;
	with compat, in PRISM compatibility mode (-pc: e.g. a CTMC with probabilistic commands, as PRISM allows)."""
	cmd = ["storm-conv", "--prism", model]
	if props:
		cmd += ["--prop", props]
	if constants:
		cmd += ["--constants", constants]
	return cmd + (["-pc"] if compat else []) + ["--tojani", output]


def convert_prism(work, model, props="", constants="", output=""):
	"""Run storm-conv in the model folder: the PRISM file model (with the property file props and the constants, e.g.
	"N=3,K=2") becomes the JANI file output. Returns the conversion record for model.json and the folder's files."""
	for name in [model, output] + ([props] if props else []):
		work.file_path(name)  # ValueError for names that are not plain file names
	if not output.endswith(".jani"):
		raise ValueError("the JANI file's name must end with .jani")
	if output in (model, props):
		raise ValueError("the JANI file must not overwrite the PRISM files")
	for name in [model] + ([props] if props else []):
		if not os.path.isfile(work.file_path(name)):
			raise ValueError("there is no file %s in the model folder" % name)
	constants = (constants or "").replace(" ", "")
	if constants and not CONSTANTS.match(constants):
		raise ValueError("constants must look like N=3,K=2")
	kind = prism_model_type(work.file_path(model))
	if kind not in STORM_PRISM_TYPES:
		raise ValueError("%s starts with %s, which is not a model type that Storm-conv reads: it converts PRISM models of "
			"type %s. A model in a language that extends PRISM (e.g. sha, with continuous variables and invariants) needs a "
			"converter for that language: add the JANI file it makes, with this file as its original." % (
				model, "the model type %s" % kind if kind else "nothing", ", ".join(STORM_PRISM_TYPES[:-1]) + " and " + STORM_PRISM_TYPES[-1]))
	formalism = prism_info(work.file_path(model))["formalism"]
	if formalism in FORMALISM_NAMES:  # Storm-conv writes them, but as "undefined", or with only the lower bounds of the intervals
		raise ValueError("JANI has no model type for %s, so %s cannot be converted to JANI%s" % (FORMALISM_NAMES[formalism], model,
			": make UMB files from the PRISM file instead" if formalism in UMB_FROM_PRISM else ""))
	exe = converter()
	if exe is None:
		raise ValueError("storm-conv is not available here: start the helper with its Docker image (qvbs/submit/Dockerfile)")
	hidden, at = begin(work, [model, props], output)
	drop_hidden(work, hidden)
	for compat in (False, True):  # PRISM compatibility mode only where Storm asks for it
		cmd = conversion_command(model, props, constants, output, compat)
		try:
			p = run_tool([exe] + cmd[1:-1] + [hidden], work.path)
		except subprocess.TimeoutExpired:
			raise ValueError("storm-conv did not finish within %d s" % CONVERT_TIMEOUT)
		log = (p.stdout + p.stderr).strip()
		fatal = [line for line in log.splitlines() if "ERROR" in line or "terminate" in line]
		if not (fatal and "PRISM compatibility mode" in log):
			break
	if p.returncode != 0 or fatal or not os.path.isfile(os.path.join(work.path, hidden)):
		drop_hidden(work, hidden)
		raise ValueError("storm-conv failed: %s" % ((fatal or log.splitlines() or ["exit code %d" % p.returncode])[-1].strip()[:500]))
	finish(work, hidden, output, at)
	v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60)
	version = re.search(r"(\d+\.\d+\.\d+[^\s,]*(?: \(dev\))?)", v.stdout)
	record = {"tool": "Storm-conv", "url": "https://www.stormchecker.org", "command": " ".join(cmd),
		"inputs": [model] + ([props] if props else [])}
	if version:
		record["version"] = version.group(1)
	if STORM_DIRECT and os.environ.get("QVBS_IMAGE"):
		record["environment"] = "Docker image " + os.environ["QVBS_IMAGE"]
	return {"conversion": record, "log": log[-4000:], "files": work.files(), "compat": compat}


def storm_message(output, returncode):
	"""The last error line of Storm's output, without its source location (ERROR (storm-cli.cpp:49): ...) and exception
	class: what the contributor can act on."""
	lines = [line.strip() for line in output.strip().splitlines() if line.strip()]
	errors = [line for line in lines if "ERROR" in line] or lines or ["exit code %d" % returncode]
	text = re.sub(r"^.*?ERROR \([^)]*\):\s*", "", errors[-1])
	if "bad_any_cast" in text:  # Storm 2.0.0 evaluating a mod in exact arithmetic
		return ("Storm cannot compute exactly with this file. The usual cause is mod(a, b) in a probability, rate or reward: write a-b*floor(a/b), which is the same number")
	if "Exponent of power operator must be an integer" in text:
		return "a power in the file has an exponent that is not a whole number, so it has no exact value; QVBS stores exact numbers, and rounding would change the model"
	text = re.sub(r"^(\w+::)*\w+(Exception|Error):\s*", "", re.sub(r"^.*?(\w+(Exception|Error)):", r"\1:", text) if "Exception:" in text else text)
	return text.strip().rstrip(".") or errors[-1]


def umb_commands(source, constants, output, props="", formalism=""):
	"""Storm's command lines (lists) that export an instance of a JANI or PRISM file as an exact, xz-compressed UMB file and
	read it back. Storm needs the choice labels of a POMDP."""
	labels = ["--buildchoicelab"] if formalism == "pomdp" else []
	export = ["storm", "--jani" if source.endswith(".jani") else "--prism", source] + (["--constants", constants] if constants else []) + [
		"--exact", "--buildfull"] + labels + ["--exportbuild", output, "--compression", "xz"]
	read = ["storm", "--explicit-umb", output, "--exact"] + labels + (["--prop", props] if props else [])
	return export, read


def readable_properties(output):
	"""The properties in Storm's output that only use labels and reward structures the model has: a tool can check them on
	the UMB file, also where Storm cannot check any property of the model type (POMDPs, games, interval MDPs)."""
	known = set(re.findall(r"^\s+\* (\S+) -> \d+ item", output, re.M))
	for line in re.findall(r"^Reward Models:\s*(.*)$", output, re.M):
		known.update(x.strip() for x in line.split(","))
	return sorted(name for name, text in re.findall(r'^Model checking property "([^"]+)": (.*?) \.\.\.\s*$', output, re.M)
		if set(re.findall(r'"([^"]+)"', text)) <= known)


def constant_values(text):
	"""The values in "N=3,P=0.5,B=true" by name."""
	out = {}
	for part in filter(None, text.split(",")):
		name, v = part.split("=", 1)
		out[name] = v == "true" if v in ("true", "false") else Fraction(v)
	return out


def start_storm(cmd, **options):
	"""subprocess.Popen, so that Workspace.stop_making can stop it."""
	job = getattr(CURRENT, "job", None) or {"proc": None, "stopped": False}
	with STATE_LOCK:
		if job["stopped"]:
			raise Stopped("stopped")
		job["proc"] = p = subprocess.Popen(cmd, **options)
	return p


def labelled(work, source, umb, output, props, command):
	"""Add the labels and rewards that the properties of the instance need to the UMB file named umb, made with this
	command and to be called output (label_umb.py). The properties are those of the source and of the instance's other JANI
	files, or of the PRISM property file props for a PRISM source.
	Returns the names that were added, the properties that can be asked of the file, and why others cannot ("" if all can)."""
	draft = work.draft()
	jani = source.endswith(".jani")
	files, names = [], []
	if jani:
		instance = next((i for i in draft.get("instances", []) if output in i.get("files", []) or i.get("id") == output[:-4]), {})
		for name in [source] + [n for n in instance.get("files", []) if n.endswith(".jani") and n != source and os.path.isfile(work.file_path(n))]:
			files.append({"file": name, "format": "jani"})
			model = load_json(work.file_path(name))
			names += [p["name"] for p in model.get("properties", [])]
			open_constants = [c["name"] for c in model.get("constants", []) if "value" not in c]
			formalism = model["type"] if len(files) == 1 else formalism
			parameters = open_constants if len(files) == 1 else parameters + open_constants
	else:
		info = prism_info(work.file_path(source))
		formalism, parameters = info["formalism"], [c["name"] for c in info["constants"]]
		if props:
			with open(work.file_path(props), encoding="utf-8", errors="replace") as f:
				names = re.findall(r'^\s*"([^"\n]+)"\s*:', f.read(), re.M)
	entry = {"file": umb, "format": "umb", "conversion": {"command": command, "inputs": [source]}}
	if props and not jani:
		entry["property-files"] = [{"file": props, "language": "prism"}]
	parameters += [p["name"] for p in draft.get("parameters", []) if p.get("name")]
	model = {"formalism": formalism, "parameters": [{"name": p} for p in dict.fromkeys(parameters)], "properties": [{"name": n} for n in dict.fromkeys(names)],
		"files": files + [entry], "instances": [{"id": "", "files": [f["file"] for f in files] + [umb]}]}
	wishes, why, added = {}, "", []
	umb_properties.umb_texts(work.path, model, wishes)
	missing = wishes.get("", {})
	if missing.get("labels") or missing.get("rewards"):
		job = {"file": umb, "command": command, "labels": missing.get("labels", {}), "rewards": missing.get("rewards", {}),
			"timeout": CONVERT_TIMEOUT, "threads": 0}
		with tempfile.TemporaryDirectory() as tmp:
			target = os.path.join(tmp, "labelled.umb")
			try:
				label_umb.worker(job, os.path.join(work.path, umb), target, work.path, start_storm)
				added = sorted([*job["labels"], *job["rewards"]])
			except (ValueError, KeyError, OSError, subprocess.SubprocessError) as e:
				why = storm_message(str(e), 1) if "ERROR" in str(e) else str(e) or type(e).__name__
			finally:
				current = getattr(CURRENT, "job", None)
				if current:
					with STATE_LOCK:
						current["proc"] = None
			if current and current["stopped"]:
				raise Stopped("stopped")
			if added:
				shutil.copyfile(target, os.path.join(work.path, umb))
	texts = umb_properties.umb_texts(work.path, model)
	good = [n for n, t in texts.items() if isinstance(t, str) or isinstance(t, dict) and t]
	without = ["%s needs %s" % (n, t) for n, t in texts.items() if n not in good]
	return added, good, "; ".join(without) + (" (it could not be added: %s)" % why if why else "") if without else ""


def make_umb(work, source, constants="", output="", props=""):
	"""Export an instance of the JANI file source (or of a PRISM file, for the model types JANI lacks: UMB_FROM_PRISM), with
	its open constants set by constants, e.g. "N=3,K=2", with Storm as the UMB file output in the model folder, and read
	it back: kept only if it has the same numbers of states and transitions.
	With the PRISM property file props, the properties that Storm reads on the UMB file (it keeps the labels and reward
	structures, not the variables) are listed for it. Their exact values are compared with those on the source as far as
	that takes seconds (COMPARE_SECONDS): one with another value is not listed. Exact values can take hours where building
	the model takes no time, e.g. for a long-run average of an MDP, and the model is what the file is for.
	Labels and rewards that the properties need are added (labelled()); a file for which that fails is kept without them.
	Returns the conversion record, those properties and the folder's files."""
	import compute_references
	for name in [source, output] + ([props] if props else []):
		work.file_path(name)  # ValueError for names that are not plain file names
	if not output.endswith(".umb"):
		raise ValueError("the UMB file's name must end with .umb")
	jani = source.endswith(".jani")
	if not source.endswith((".jani", ".prism", ".pm", ".nm", ".sm")) or not os.path.isfile(work.file_path(source)):
		raise ValueError("there is no JANI or PRISM file %s in the model folder" % source)
	formalism = "" if jani else prism_info(work.file_path(source))["formalism"]
	if not jani and formalism not in UMB_FROM_PRISM:
		raise ValueError("%s is a %s model: convert it to JANI first, and make the UMB file from the JANI file" % (source, formalism))
	if props and not os.path.isfile(work.file_path(props)):
		raise ValueError("there is no file %s in the model folder" % props)
	constants = (constants or "").replace(" ", "")
	if constants and not CONSTANTS.match(constants):
		raise ValueError("constants must look like N=3,K=2")
	inexact = exact_numbers.in_file(work.file_path(source), [constant_values(constants)])
	if inexact:
		raise ValueError(exact_numbers.rejection(source, inexact))
	exe = shutil.which("storm")
	if not STORM_DIRECT or exe is None:
		raise ValueError("Storm is not available here: start the helper with its Docker image (qvbs/submit/Dockerfile)")

	hidden, at = begin(work, [source, props], output)
	drop_hidden(work, hidden)

	def run(cmd, timeout=None):
		"""Storm's result and its parsed output; with a timeout, the result of a run that is cut off is None."""
		try:
			p = run_tool([exe] + [hidden if x == output else x for x in cmd[1:]], work.path, timeout or CONVERT_TIMEOUT)
		except subprocess.TimeoutExpired as e:
			if timeout:
				return None, compute_references.parse_storm(e.output or "", True), e.output or ""
			raise ValueError("Storm did not finish within %d s: this instance is too large for an exact export here" % CONVERT_TIMEOUT)
		return p, compute_references.parse_storm(p.stdout, True), p.stdout

	export, read = umb_commands(source, constants, output, formalism=formalism)
	original = "JANI file" if jani else "PRISM file"
	target = os.path.join(work.path, hidden)
	start = time.time()
	p, built, _ = run(export)
	exported = time.time() - start
	if p.returncode != 0 or not os.path.isfile(target):
		drop_hidden(work, hidden)
		raise ValueError("Storm could not export the UMB file: %s" % storm_message(p.stderr or p.stdout, p.returncode))
	start = time.time()
	p, back, _ = run(read)
	loaded = time.time() - start
	size = (built["states"], built["transitions"])
	if p.returncode != 0 or (back["states"], back["transitions"]) != size or None in size:
		os.remove(target)
		raise ValueError("the UMB file was not kept: read back with %s states and transitions instead of %s" % (
			(back["states"], back["transitions"]), size))
	matched, unchecked, props_note = [], [], ""
	if props:
		compare = exported < COMPARE_SECONDS  # else the source takes long to build again, only for this
		with open(work.file_path(props), encoding="utf-8", errors="replace") as f:
			names = re.findall(r'^\s*"([^"\n]+)"\s*:', f.read(), re.M)
		values, readable, late, rest, failed = {}, set(), set(), None, None
		while rest is None or rest:  # the properties one after another: after one that takes too long, those behind it
			p, back, text = run(umb_commands(source, constants, output, props, formalism)[1] + ([",".join(rest)] if rest else []),
				2 * loaded + (COMPARE_SECONDS if compare else 1))
			if p is not None and p.returncode != 0 and not (jani and any("value" in r for r in back["results"].values())):
				failed = p if rest is None else None
				break
			readable.update(readable_properties(text))
			values.update({q: r["value"] for q, r in back["results"].items() if "value" in r})
			if p is not None:
				late.update(q for q in back["results"] if q not in values and not jani)  # Storm does not check these types
				break
			late.update(q for q in back["results"] if q not in values)
			left = [q for q in (names if rest is None else rest) if q not in back["results"]]
			if not back["results"] or len(left) == len(names if rest is None else rest):
				break
			rest = left
		if failed is None:
			# the same properties on the source: the JANI file's own, or those of the property file
			ref, differ, cut = {}, [], True
			if compare and values:
				cmd = export[:export.index("--exportbuild")] + (["--janiproperty"] if jani else ["--prop", props]) + (
					[",".join(sorted(values))] if late else [])
				p, res, _ = run(cmd, 2 * exported + COMPARE_SECONDS)
				ref, cut = {q: r["value"] for q, r in res["results"].items() if "value" in r}, p is None
			matched = sorted(q for q in values if q in ref and values_agree(values[q], ref[q]))
			unchecked = sorted(q for q in readable if q in late or q in values and q not in ref and cut)
			differ = sorted((set(values) | set(names if late else [])) - set(matched) - set(unchecked))
			why = "Storm does not check them for %s" % FORMALISM_NAMES.get(formalism, formalism) if not jani else "their values were not compared: that takes too long"
			props_note = "%s: %s" % (props, "; ".join(x for x in (
				"the same exact values as the %s for %s" % (original, ", ".join(matched)) if matched else "",
				"%s only use%s labels and reward structures of the file (%s)" % (", ".join(unchecked), "s" if len(unchecked) == 1 else "", why) if unchecked else "",
				"other values or none for %s" % ", ".join(differ) if differ else "") if x) or "no properties found")
		else:
			why = storm_message(failed.stdout + failed.stderr, failed.returncode)
			consts = re.search(r"undefined constants? ([\w, ]+)", why)
			if consts:
				props_note = ("Storm could not check %s on the UMB file, so it has no properties: they use the constant(s) %s, "
					"which a UMB file cannot be given (only the %s can)" % (props, consts.group(1).strip(), original))
			else:
				props_note = ("Storm could not check %s on the UMB file, so it has no properties: UMB files keep the labels and "
					"reward structures of the %s, not its variables, and these properties probably use variables%s" % (
					props, original, "" if why.endswith("std::exception") or why.startswith("exit code") else " (Storm: %s)" % why[:300]))
	command = " ".join(map(shlex.quote, export))
	try:
		added, askable, labels_note = labelled(work, source, hidden, output, props, command)
	except Stopped:
		raise
	except Exception as e:  # noqa: BLE001 -- e.g. a JANI file with an unusual property: the model itself is fine
		added, askable, labels_note = [], [], "the labels for the properties could not be added: %s" % (str(e) or type(e).__name__)
	if askable and not labels_note:
		props_note = props_note if matched + unchecked else ""  # what Storm said about the property file no longer matters
	listed = sorted(set(matched + unchecked) | set([] if jani else askable))
	finish(work, hidden, output, at)
	check = umb_commands(source, constants, output, props if matched else "", formalism)[1] + ([",".join(matched)] if matched and unchecked else [])
	record = {"tool": "Storm", "url": "https://www.stormchecker.org", "command": command,
		"inputs": [source] + ([props] if listed else []), "check": " ".join(map(shlex.quote, check))}
	if built["version"]:
		record["version"] = built["version"]
	if os.environ.get("QVBS_IMAGE"):
		record["environment"] = "Docker image " + os.environ["QVBS_IMAGE"]
	record["note"] = ("Exact (rational) values, xz-compressed, with the labels and reward structures. Checked by reading it "
		"back: %d states and %d transitions, as built from the %s%s." % (size[0], size[1], original,
		"; with the PRISM property file %s, the same exact values as the %s for %s" % (props, original, ", ".join(matched)) if matched else ""))
	if added:
		record["note"] += " " + label_umb.ADDED % ", ".join(added)
	return {"conversion": record, "properties": listed, "property-file": props if listed else None, "props-note": props_note, "labels-note": labels_note,
		"states": size[0], "transitions": size[1], "files": work.files()}


# ---------------------------------------------------------------- staging and checks

def instance_model(iid, ids):
	"""The model of an instance id: the longest model id that is the instance id or its prefix up to a dot."""
	found = [m for m in ids if iid == m or iid.startswith(m + ".")]
	return max(found, key=len) if found else None


def link_file(src, dst):
	"""A link to a file that is only read, for shutil.copytree: large model files are not copied for each check."""
	try:
		os.symlink(os.path.abspath(src), dst)
	except OSError:  # e.g. Windows without the right to make links
		shutil.copy2(src, dst)


class Stage:
	"""A private QVBS root with the shared files and one model (and, in clone mode, the benchmark models that its tests
	use), on which the scripts run and which the preview shows."""

	def __init__(self, copy=False):
		self.dir = tempfile.mkdtemp(prefix="qvbs-submit-")
		self.root = os.path.join(self.dir, "qvbs")
		self.copy = copy  # copies of the model's files, which a computation may change, instead of links to them
		self.lock = threading.RLock()  # one build (and check) at a time
		self.collections = {}  # model id -> collection of the staged models
		self.test_problems = {}  # test id -> why it is not staged (its model is not in the clone)

	def build(self, space, folder, model):
		"""Copy the shared files (groups.json with the new groups) and the files of the model in folder, with this
		model.json, into a fresh staging root, with the model lists and the model's regression tests."""
		if os.path.exists(self.root):
			shutil.rmtree(self.root)
		os.makedirs(os.path.join(self.root, "models"))
		for name in STAGE_COPY:
			src = space.data_path(name) if name in DATA_FILES else os.path.join(QVBS_ROOT, name)
			if os.path.isdir(src):
				shutil.copytree(src, os.path.join(self.root, name), ignore=shutil.ignore_patterns("__pycache__", "tests"))
			elif os.path.exists(src):
				shutil.copyfile(src, os.path.join(self.root, name))
		write_json(os.path.join(self.root, "groups.json"), space.groups())
		mid, collection, top = model["id"], space.collection(folder), space.work(folder).path
		self.collections, self.test_problems = {mid: collection}, {}

		def ignore(d, names):
			return [n for n in names if n.startswith(".") or (d == top and (n in ("model.json", NEW_GROUPS, REGRESSION)
				or (os.path.isdir(os.path.join(d, n)) and n != "results")))]

		shutil.copytree(top, self.model_dir(mid, collection), ignore=ignore, copy_function=shutil.copy2 if self.copy else link_file)
		write_json(os.path.join(self.model_dir(mid, collection), "model.json"), model)
		try:
			update_derived.update(mid, self.root, collection)  # property shapes and file sizes, as in the repository
		except Exception:  # noqa: BLE001 -- e.g. a JANI file that does not parse: validate.py reports it
			pass
		tests = self.stage_tests(space, folder)
		# The model lists the website reads (models/index.json and regression/models/index.json in the repository).
		for c in COLLECTIONS:
			ids = sorted(m for m, x in self.collections.items() if x == c)
			if ids or c == "benchmark":
				write_json(os.path.join(self.root, *COLLECTIONS[c].split("/"), "index.json"), ids)
		if collection == "regression":
			write_json(os.path.join(self.root, *TESTS.split("/")), {"qvbs-schema": "regression/1", "tests": tests})

	def stage_tests(self, space, folder):
		"""The model's tests that can be checked here. A test of a benchmark instance needs that model: in clone mode
		it is linked (or copied) from the clone into the staging root, read-only; otherwise the test is left out, with the
		reason in test_problems."""
		tests = []
		bench_ids = load_json(space.index_path("benchmark")) if space.clone and os.path.isfile(space.index_path("benchmark")) else []
		for t in space.model_tests(folder):
			iid = str(t.get("instance", ""))
			if instance_model(iid, self.collections):
				tests.append(t)
				continue
			mid = instance_model(iid, bench_ids)
			src = os.path.join(space.collection_dir("benchmark"), mid) if mid else None
			if not space.clone:
				self.test_problems[t.get("id")] = ("the instance %s is not one of this workspace's models: a test of a benchmark instance "
					"needs the helper started in a clone of the repository" % iid)
			elif not mid:
				self.test_problems[t.get("id")] = "there is no model of the instance %s, here or in the benchmark set" % iid
			elif not os.path.isfile(os.path.join(src, "model.json")):
				self.test_problems[t.get("id")] = ("the model %s is not in your clone: run git sparse-checkout add qvbs/models/%s "
					"in the top folder of the clone" % (mid, mid))
			else:
				if mid not in self.collections:
					try:
						os.symlink(src, self.model_dir(mid), target_is_directory=True)
					except OSError:  # e.g. Windows without the right to make links
						shutil.copytree(src, self.model_dir(mid))
					self.collections[mid] = "benchmark"
				tests.append(t)
		return tests

	def model_dir(self, mid, collection="benchmark"):
		return os.path.join(self.root, *COLLECTIONS[collection].split("/"), mid)


def test_by_id(stage, message):
	"""A schema error of regression/tests.json names the test by its position (at tests/3/pitfalls/0/value: …), which
	the contributor does not see: name it by its id instead (test <id>: schema: at pitfalls/0/value: …)."""
	m = re.match(r"%s: schema: at tests/(\d+)(?:/(\S+))?: (.*)$" % re.escape(TESTS), message, re.S)
	if not m:
		return message
	try:
		tid = load_json(os.path.join(stage.root, TESTS))["tests"][int(m.group(1))].get("id") or "#%d" % (int(m.group(1)) + 1)
	except (OSError, ValueError, IndexError, KeyError):
		return message
	return "%s: test %s: schema: %s%s" % (TESTS, tid, "at %s: " % m.group(2) if m.group(2) else "", m.group(3))


# The page of the form on which a message of the checks is shown: where its cause can be corrected. The page locks the
# steps after the first one with errors, so a message never belongs to a page before the one that corrects it.
PLACES = [(re.compile(p), step) for p, step in (
	(r"reference results? |^results/|the front reaches|certificate |: run ", "references"),
	(r"characteristics entered by hand", "characteristics"),
	(r"in the folder but not named|: (say how it was made|no value for)|is older than", "files"),
	(r"^model\.json: (no model id|the id |id '|the model in folder|version|license|the date|no description|unknown group)|^groups\.json"
		r"|instance id must|JANI type |(is|as) a translation", "model"),
	(r"file|instance|parameter|property|jani|JANI|features", "files"),
)]
SCHEMA_PLACES = {"files": "files", "parameters": "files", "instances": "files", "original": "files", "properties": "files", "runs": "references"}


def place(message):
	"""The step (its key in submit.js) that a message of check() belongs to; "preview", the first step after the form's,
	for one that is about none of its fields."""
	m = re.match(r"model\.json: schema: (?:at ([^:]+): )?(?:'([\w-]+)' is a required)?", message)
	if m:
		path = (m.group(1) or "").split("/") + [m.group(2) or ""]
		return "references" if "reference-results" in path else "characteristics" if "characteristics" in path \
			else SCHEMA_PLACES.get(path[0] or path[-1], "model")
	return next((step for p, step in PLACES if p.search(message)), "preview")


def completed(model):
	"""A copy of a draft that matches the schema, with something in each field that is still empty, so that validate.py
	can check its files before the later steps are filled in; None if more than that is missing."""
	m = json.loads(json.dumps(model))
	try:
		for key in ("name", "description"):
			m[key] = m.get(key) or "-"
		m["authors"] = m["submitter"] = {"name": "-"}
		m["authors"] = [m["authors"]]
		for key in ("references", "groups", "parameters"):
			m.setdefault(key, [])
		m["date"] = datetime.date.today().isoformat()
		for key in ("ai-assistance", "version-history", "runs"):
			m.pop(key, None)
		for p in m["parameters"] + m["properties"]:
			p["description"] = p.get("description") or "-"
		for p in m["parameters"]:
			p["type"] = p.get("type") or "-"
		for p in m["properties"]:
			p["type"] = p.get("type") or "prob-reach"
		m["properties"] = m["properties"] or [{"name": "-", "type": "prob-reach", "description": "-"}]
		for i in m["instances"]:
			for key in ("characteristics", "reference-results"):
				i.pop(key, None)
	except (AttributeError, KeyError, TypeError):  # not the shape of a model.json
		return None
	return None if next(validate.jsonschema.Draft202012Validator(load_schema("model")).iter_errors(m), None) else m


def check(space, stage, folder):
	"""Run validate.py --deep on a staged copy of the model in folder. Returns its errors and warnings, with the step
	each belongs to (steps: message -> key), those of its regression tests, and whether the copy is the model itself:
	a draft that does not match the schema yet is staged with its empty fields filled in, for the checks of its files."""
	with stage.lock:
		result = _check(space, stage, space.resolve(folder))
	result["steps"] = {m: place(m) for m in result["errors"] + result["warnings"]}
	return result


def _check(space, stage, folder):
	work = space.work(folder)
	model = work.draft()
	errors, warnings, test_errors, test_warnings = [], [], [], []
	mid = model.get("id")
	if not mid:
		errors.append("model.json: no model id yet")
	elif not isinstance(mid, str) or not FILE_NAME.match(mid):
		errors.append("model.json: the id %r may only contain letters, digits and _ . + -" % mid)
	elif not space.clone:  # there, the id is the name of the folder
		same = [f for f, _, m in space.drafts() if m.get("id") == mid and f != folder]
		if same:
			errors.append("model.json: the model in folder %s has the same id %s" % (same[0], mid))
	usable = not errors
	errors += ["model.json: " + p for p in fixed_problems(model)]
	fields = list(load_schema("model")["properties"])  # in the order of the form

	def order(e):
		key = str(e.path[0]) if e.path else (re.match(r"'([^']*)'", e.message) or [None, ""])[1]
		return (fields.index(key) if key in fields else -1, list(map(str, e.path)))
	schema = ["model.json: schema: %s%s" % ("at %s: " % "/".join(map(str, e.path)) if e.path else "", e.message[:300])
		for e in sorted(validate.jsonschema.Draft202012Validator(load_schema("model")).iter_errors(model), key=order)
		if e.path or not e.message.startswith("'description' is a required")]
	if not usable:  # said above
		schema = [e for e in schema if not e.startswith(("model.json: schema: at id:", "model.json: schema: 'id' is"))]
	if not str(model.get("description") or "").strip():  # which the schema allows, as it does an entry without a tool
		schema.append("model.json: no description yet")
	for i in model.get("instances") if isinstance(model.get("instances"), list) else []:
		entries = i.get("characteristics") if isinstance(i, dict) else None
		if any(isinstance(c, dict) and not str(c.get("tool") or "").strip() for c in (entries if isinstance(entries, list) else [])):
			schema.append("model.json: instance %s: the characteristics entered by hand need the tool that computed them" % i.get("id"))
	target = (completed(model) if schema or errors else model) if usable else None
	whole = target is model
	drafted = inexact_sources(work, model) + ([] if whole else draft_problems(work, model))
	errors += schema
	if target is None:
		return {"errors": errors + drafted, "warnings": warnings, "staged": False, "test_errors": [], "test_warnings": []}
	warnings += draft_warnings(model) + file_warnings(work, model, space.step1(folder)["answers"].get("hand", []))
	try:
		stage.build(space, folder, target)
		c = validate.Checker(stage.root, deep=True, check_links=False)
		c.run()
	except Exception as e:  # noqa: BLE001 -- a script failing on an unusual model is reported, not fatal
		return {"errors": errors + (drafted or ["the checks stopped: %s: %s" % (type(e).__name__, e)]), "warnings": warnings, "staged": whole,
			"test_errors": [], "test_warnings": []}
	collection = space.collection(folder)
	mine = "%s/%s/" % (COLLECTIONS[collection], mid)
	new_ids = {g.get("id") for g in space.new_groups()}
	# used by the other models of the workspace, too: a new group of theirs is not without members
	used = {g for _, _, m in space.drafts() for g in m.get("groups") or []} if new_ids else set()
	found = []
	for e in c.errors:
		if e == "models: no models found" and stage.collections:  # only a regression model: fine for the staging copy
			continue
		if e.startswith(TESTS):
			test_errors.append(test_by_id(stage, e))
		elif e.startswith(mine) or not MODEL_LINE.match(e):  # not the benchmark models that tests use, which are not the contributor's
			found.append(e.replace(mine, ""))
	for w in c.warnings:
		if "has no members" in w and (w.split()[-4] not in new_ids or w.split()[-4] in used):
			continue
		if "not in cpu-data.json" in w:  # the maintainers add the contributor's CPU, with its benchmark scores
			w += " (fine: the maintainers add your CPU to it)"
		if w.startswith(TESTS):
			test_warnings.append(w)
		elif "no regression test uses" in w:
			test_warnings.append("%s: no regression test uses this model yet" % TESTS)
		elif "parameters not set: " in w:  # every instance of a new model has a value for each parameter
			found.append(w.replace(mine, ""))
		elif (w.startswith(mine) or not MODEL_LINE.match(w)) and whole:
			warnings.append(w.replace(mine, ""))
	for tid, why in sorted(stage.test_problems.items(), key=lambda x: str(x[0])):
		test_errors.append("%s: test %s: %s" % (TESTS, tid, why))
	for t in space.model_tests(folder):  # which the schema allows
		test_errors += ["%s: test %s: %s" % (TESTS, t["id"], why) for key, why in (("name", "no name yet"), ("checks", "does not say yet what it checks"))
			if not str(t.get(key) or "").strip()]
	if whole:
		errors += found
		warnings += front_warnings(model)
		errors += [e for e in drafted if e not in found]
	else:  # of the filled-in copy, only what is about steps 1 and 2; on the files, validate.py says more than draft_problems()
		errors += [e for e in found if place(e) in ("files", "model")] + [e for e in drafted if e not in found and (place(e) != "files" or "has no exact value" in e)]
		test_errors, test_warnings = [], []
	if space.clone and whole:  # the property shapes and file sizes, in the clone's model.json, ready to commit
		try:
			with DRAFT_LOCK:
				update_derived.update(mid, space.qvbs, collection)
		except Exception:  # noqa: BLE001 -- e.g. a JANI file that does not parse: validate.py reported it
			pass
	listed = referenced_files(model)
	for f in work.files():
		if f["name"] not in listed:
			warnings.append(("%s: in the folder but not named in model.json; remove it, or name it in model.json, before you commit"
				if space.clone else "%s: in the folder but not named in model.json, so it is left out of the export") % f["name"])
	return {"errors": errors, "warnings": warnings, "staged": whole, "test_errors": test_errors, "test_warnings": test_warnings}


@functools.lru_cache(maxsize=256)
def _inexact(path, mtime, size):
	return exact_numbers.in_file(path)


def inexact_sources(work, model):
	"""Errors for the PRISM models of the folder with numbers that have no exact value and no JANI file yet, or none for
	their model type: as validate.py reports them once a JANI or UMB file is made from them."""
	files = model.get("files") if isinstance(model.get("files"), list) else []
	converted = {n for f in files if isinstance(f, dict) and f.get("format") == "jani" for n in (f.get("conversion") or {}).get("inputs", [])
		+ (f.get("original") or {}).get("files", [])}
	names = [f["name"] for f in work.files() if f["name"].endswith((".prism", ".pm", ".nm", ".sm")) and f["name"] not in converted]
	stats = [(n, os.stat(work.file_path(n))) for n in names]
	found = [(n, _inexact(work.file_path(n), st.st_mtime_ns, st.st_size)) for n, st in stats]
	return ["model.json: " + exact_numbers.rejection(n, x) for n, x in found if x]


def structural_errors(model):
	"""The schema's objections to a model.json, without those a draft has while it is being filled in (empty or missing
	fields, an empty list, a value not chosen yet): wrong types, unknown fields, values outside the allowed ones."""
	out = []
	for e in validate.jsonschema.Draft202012Validator(load_schema("model")).iter_errors(model):
		if e.validator in ("required", "minLength", "minItems") or e.instance in ("", [], None) and e.validator in ("enum", "pattern", "type", "anyOf", "oneOf"):
			continue
		if e.validator in ("anyOf", "oneOf") and any(c.validator in ("required", "minLength", "minItems") for c in e.context):
			continue
		out.append("%s: %s" % ("/".join(map(str, e.path)) or "the file", e.message[:200]))
	return out


def fixed_problems(model):
	"""The fields that are the same for every new model, where the file has another value."""
	out = []
	if model.get("version", 1) != 1:
		out.append("version: a new model has version 1")
	if model.get("license", LICENSE) != LICENSE:
		out.append("license: every model is released under %s" % LICENSE)
	return out


def draft_problems(work, model):
	"""Some of validate.py's checks, for a draft that does not match the schema yet (validate.py checks nothing more of
	such a model): files that model.json names but the folder lacks, duplicate names, instance values that are missing,
	unknown or not of the parameter's type, and impossible dates. Tolerant of any shape of model.json."""
	out = []
	as_list = lambda v: v if isinstance(v, list) else []  # noqa: E731
	dicts = lambda v: [x for x in as_list(v) if isinstance(x, dict)]  # noqa: E731
	names = set(f["name"] for f in work.files())
	for f in dicts(model.get("files")):
		for n in [f.get("file")] + as_list((f.get("original") or {}).get("files")) + as_list((f.get("conversion") or {}).get("inputs")):
			if isinstance(n, str) and n and n not in names:
				out.append("model.json: names the file %s, which is not in the model folder" % n)
	for kind, items in (("parameter", model.get("parameters")), ("property", model.get("properties"))):
		seen = [x.get("name") for x in dicts(items) if x.get("name")]
		for n in sorted(set(x for x in seen if seen.count(x) > 1)):
			out.append("model.json: two %s entries are called %s" % (kind, n))
	params = {p.get("name"): (p.get("type") or "").lower() for p in dicts(model.get("parameters")) if p.get("name")}
	symbolic = {p.get("name") for p in dicts(model.get("parameters")) if p.get("kind") == "symbolic"}
	for inst in dicts(model.get("instances")):
		values = inst.get("parameters") if isinstance(inst.get("parameters"), dict) else {}
		iid = inst.get("id") or "(an instance without id)"
		for k, v in values.items():
			t = params.get(k)
			if t is None:
				out.append("model.json: instance %s has a value for %s, which is not a parameter" % (iid, k))
			elif ("integer" in t and (isinstance(v, bool) or not isinstance(v, int))) or (
					("real" in t or t == "probability") and (isinstance(v, bool) or not isinstance(v, (int, float)))) or (
					t == "boolean" and not isinstance(v, bool)):
				out.append("model.json: instance %s: %s is a %s, but its value is %s" % (iid, k, t, json.dumps(v)))
		unset = [p for p in params if p not in values and p not in symbolic]
		if unset:
			out.append("model.json: instance %s has no value for %s" % (iid, ", ".join(unset)))
	for key in ("date",):
		d = model.get(key)
		if isinstance(d, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", d):
			try:
				datetime.date.fromisoformat(d)
			except ValueError:
				out.append("model.json: the date %s does not exist" % d)
	return out


def draft_warnings(model):
	"""What the contributing guide asks for and the schema does not: at least one reference result (a submitted model
	is tested), and a type for every parameter. (The form itself compares the citations with the references.)"""
	out = []
	if not any(i.get("reference-results") for i in model.get("instances", [])):
		out.append("model.json: no reference result yet: a submission needs at least one")
	for p in model.get("parameters", []):
		if not (p.get("type") or "").strip():
			out.append("model.json: parameter %s has no type, e.g. positive integer" % p.get("name", "?"))
	return out


def file_warnings(work, model, by_hand=()):
	"""Files the helper made from a file that was changed since (by their times), UMB files without a value for a parameter,
	files that do not say how they were made from their originals (by_hand: those said to be), and instances with two UMB files."""
	times, out = {f["name"]: f.get("mtime", 0) for f in work.files()}, []
	params = [p["name"] for p in model.get("parameters", []) if p.get("kind") != "symbolic"]
	umb = {f.get("file") for f in model.get("files", []) if f.get("format") == "umb"}
	for i in model.get("instances", []):
		two = sorted(umb & set(i.get("files", [])))
		if len(two) > 1:
			out.append("model.json: instance %s has several UMB files (%s): a UMB file is one instance" % (i.get("id"), ", ".join(two)))
	for f in model.get("files", []):
		if f.get("format") == "umb" and f.get("file"):
			unset = [p for p in params if p not in f.get("file-parameter-values", {})]
			if unset:
				out.append("%s: no value for %s, although a UMB file fixes all parameters" % (f["file"], ", ".join(unset)))
		if not f.get("conversion") and f.get("file") not in by_hand and (f.get("derived-from") or (f.get("original") or {}).get("files")):
			out.append("%s: say how it was made" % f.get("file"))
		c = f.get("conversion") or {}
		newer = [n for n in c.get("inputs", []) if times.get(n, 0) > times.get(f.get("file"), 0)]
		if "qvbs-submit" in c.get("environment", "") and f.get("file") in times and newer:
			out.append("%s is older than %s, which it was made from: make it again" % (f["file"], ", ".join(newer)))
	return out + label_warnings(work, model)


def label_warnings(work, model):
	"""UMB files that lack a label or reward for a property, e.g. a property that was added after the file was made."""
	if model.get("formalism") == "pta":  # their files are made by the maintainers
		return []
	wishes, out = {}, []
	try:
		umb_properties.umb_texts(work.path, model, wishes)
	except Exception:  # noqa: BLE001 -- an incomplete draft: other checks say what is wrong
		return []
	files = {f.get("file"): f for f in model["files"]}
	for i in model["instances"]:
		names = sorted(n for kind in wishes.get(i["id"], {}).values() for n in kind)
		umb = next((n for n in i["files"] if files.get(n, {}).get("format") == "umb"), None)
		if names and umb:
			made = label_umb.SOURCE.search((files[umb].get("conversion") or {}).get("command", ""))
			out.append("%s has no label or reward for some properties (%s)%s" % (umb, ", ".join(names), ": make it again" if made else ""))
	return out


def front_warnings(model, tol=1e-6):
	"""Multi-objective fronts with a point better than the optimum of one of its objectives on its own. Under the same
	semantics this is impossible; it happens when the single and multi-objective properties are computed under different
	semantics (e.g. Storm's cumulative semantics for reachability rewards in multi-objective properties; known-issues.md,
	wlan-mec)."""
	out = []
	props = {p["name"]: p for p in model.get("properties", [])}
	for inst in model.get("instances", []):
		values = {r["property"]: r["value"] for r in inst.get("reference-results", [])}
		for name, value in values.items():
			objectives = (props.get(name) or {}).get("objectives") or []
			if not (isinstance(value, dict) and value.get("points")):
				continue
			for k, o in enumerate(objectives):
				single = value_as_float(values.get(o.get("property")))
				if single is None or o.get("bound") or o.get("direction") not in ("min", "max"):
					continue
				sign = 1 if o["direction"] == "max" else -1
				better = [pt[k] for pt in value["points"] if k < len(pt) and sign * (pt[k] - single) > tol * max(1, abs(single))]
				if better:
					out.append("%s: %s: the front reaches %s for %s, better than its optimum %s on its own; check that both "
						"properties use the same semantics (see known-issues.md, wlan-mec)" % (inst["id"], name, better[0], o["property"], single))
	return out


# ---------------------------------------------------------------- jobs (steps 3 and 4)

class Job:
	"""One script run on the staging copy at a time, with its output. Each result goes into model.json as soon as the
	script has written it, so that a stopped run keeps what it finished."""

	PROGRESS = re.compile(r"^\[\d+/\d+\] ")  # the scripts print such a line after each run, once its results are written

	def __init__(self):
		self.lock = threading.Lock()
		self.state = {"kind": None, "running": False, "log": "", "returncode": None, "merged": None, "merges": 0}
		self.proc = None
		self.source = None  # merge_results' arguments for the last run
		self.last = None  # what the last merge brought: the page is told (merges) when this changes

	def start(self, space, stage, folder, kind, timeout, memory, sound=False):
		with self.lock:
			if self.state["running"]:
				raise ValueError("another computation is still running")
			result = check(space, stage, folder)
			if result["errors"]:
				raise ValueError("the model has errors: " + "; ".join(result["errors"][:3]))
			work = space.work(folder)
			model = work.draft()
			script = {"characteristics": "compute_characteristics.py", "references": "compute_references.py",
				"bounds": "check_bounds.py"}[kind]
			collection = space.collection(folder)
			cmd = [sys.executable, os.path.join(stage.root, "scripts", script), "--models", model["id"], "--jobs", "1",
				"--timeout", str(int(timeout)), "--memory", memory, "--collection", collection]
			if kind == "references":
				sub = model.get("submitter") or {}
				cmd += ["--submitter", "%s <%s>" % (sub.get("name", ""), sub.get("email", "")) if sub.get("email") else sub.get("name", "")]
				if sound:
					cmd.append("--sound")
			self.state = {"kind": kind, "model": model["id"], "running": True, "started": time.time(), "cancelled": False, "log": "$ " + " ".join(cmd[1:]).replace(stage.root + os.sep, "") + "\n",
				"returncode": None, "merged": None, "merges": 0}
			base = load_json(os.path.join(stage.model_dir(model["id"], collection), "model.json"))
			self.last = None
			self.source = (work, stage, model["id"], collection, base) if kind in ("characteristics", "references") else None
		threading.Thread(target=self.run, args=(stage, kind, cmd, collection), daemon=True).start()

	def merge(self):
		"""Bring what the script has computed so far into model.json."""
		if self.source is None:
			return
		try:
			_, stage, mid, collection, _ = self.source
			staged = load_json(os.path.join(stage.model_dir(mid, collection), "model.json"))
			counts = merge_results(*self.source)
		except (OSError, ValueError):  # the script is writing (or was stopped while writing) its model.json: next time
			return
		with self.lock:
			old = self.state["merged"] or {}
			counts["files"] += old.get("files", 0)
			if staged != self.last:  # not the counts: a second property of an instance leaves them as they are
				self.state["merges"] += 1
			self.last = staged
			self.state["merged"] = counts

	def save_draft(self, work, model, seen):
		"""Save the page's draft. A page that has not yet seen the last results of the run (seen: the number of merges it
		knows of) would drop them, so they are added again."""
		with DRAFT_LOCK:
			work.save_draft(model)
		if self.source is not None and self.source[0].path == work.path and seen < self.state["merges"]:
			self.merge()

	def run(self, stage, kind, cmd, collection="benchmark"):
		# in a session of its own, so that cancel() also stops the workers and Storm it started
		p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=stage.root, start_new_session=True)
		self.proc = p
		for line in p.stdout:
			with self.lock:
				self.state["log"] = (self.state["log"] + line.replace(stage.root + os.sep, ""))[-200000:]
			if self.PROGRESS.match(line):
				self.merge()
		p.wait()
		report = os.path.join(stage.root, "reports", ("regression-" if collection == "regression" else "") + "bounds-check-report.md")
		if kind == "bounds" and os.path.isfile(report):  # the report is in the staging copy, out of the contributor's reach
			with open(report, encoding="utf-8") as f, self.lock:
				self.state["log"] += "\n" + f.read().replace(stage.root + os.sep, "")
		self.proc = None
		self.merge()
		with self.lock:
			self.state.update(running=False, returncode=p.returncode)

	def cancel(self):
		"""Stop the running script with everything it started; what it finished stays in model.json."""
		with self.lock:
			p = self.proc
			if not self.state["running"] or p is None:
				return
			self.state["cancelled"] = True
		if not hasattr(os, "getsid"):  # Windows
			p.terminate()
			return
		# every process of the job's session: timeout(1) puts the workers in process groups of their own
		pids = [int(n) for n in os.listdir("/proc") if n.isdigit()] if os.path.isdir("/proc") else [p.pid]
		def kill(pid):
			try:
				os.kill(pid, signal.SIGTERM)
			except OSError:
				pass
		members = []
		for pid in pids:
			try:
				if os.getsid(pid) == p.pid and pid != p.pid:
					members.append(pid)
			except OSError:
				pass
		for pid in members:  # first the workers, which the script then reaps (no zombies left to the helper) ...
			kill(pid)
		time.sleep(0.5)
		kill(p.pid)  # ... then the script

	def status(self):
		with self.lock:
			out = dict(self.state)
		if out.get("running") and out.get("started"):
			out["elapsed"] = round(time.time() - out["started"])
		return out


DRAFT_LOCK = threading.RLock()  # model.json: the page's autosave and the results of a run


def merge_results(work, stage, mid, collection="benchmark", base=None):
	"""Copy what a script added on the staging copy since base, the staged model.json at its start (characteristics,
	reference results, reference runs and their files, and model files the scripts made, e.g. the digital-clocks
	translations of PTAs), into the draft, so that edits made in the meantime are kept. Returns the number of instances
	with new characteristics and with new reference results, and of files added now."""
	sdir = stage.model_dir(mid, collection)
	staged = load_json(os.path.join(sdir, "model.json"))
	before = {i["id"]: i for i in (base or {}).get("instances", [])}
	by_id = {i["id"]: i for i in staged.get("instances", [])}
	counts = {"characteristics": 0, "reference-results": 0, "files": 0}
	# a new entry replaces the draft's entry of the same property, or the same tool's characteristics
	same = {"reference-results": lambda r: r.get("property"),
		"characteristics": lambda c: (c.get("note"), None if c.get("note") else c.get("tool"))}
	with DRAFT_LOCK:
		model = work.draft()
		listed = {f.get("file") for f in model.get("files", [])}
		new_files = [f for f in staged.get("files", []) if f.get("file") and f["file"] not in listed and FILE_NAME.match(f["file"])
			and f not in (base or {}).get("files", []) and os.path.isfile(os.path.join(sdir, f["file"]))]
		for f in new_files:
			shutil.copyfile(os.path.join(sdir, f["file"]), work.file_path(f["file"]))
			if STORM_DIRECT and os.environ.get("QVBS_IMAGE") and f.get("conversion"):  # Storm ran in the helper's image
				f["conversion"]["environment"] = "Docker image " + os.environ["QVBS_IMAGE"]
			model.setdefault("files", []).append(f)
			counts["files"] += 1
		added = {f["file"] for f in new_files}
		for inst in model.get("instances", []):
			s = by_id.get(inst["id"])
			if not s:
				continue
			for key in same:
				new = [x for x in s.get(key, []) if x not in before.get(inst["id"], {}).get(key, [])]
				if not new:
					continue
				counts[key] += 1
				entries = inst.setdefault(key, [])
				for x in new:
					at = next((k for k, y in enumerate(entries) if same[key](y) == same[key](x)), len(entries))
					entries[at:at + 1] = [x]
			inst["files"] = inst.get("files", []) + [n for n in s.get("files", []) if n in added and n not in inst.get("files", [])]
		runs = staged.get("runs", [])
		dropped = [r for r in (base or {}).get("runs", []) if r not in runs]  # a better result replaced theirs
		kept = [r for r in model.get("runs", []) if r not in runs and r not in dropped]
		if runs or kept:
			model["runs"] = kept + runs
		names = set()
		for run in runs:  # not a file the script was still writing when it was stopped
			name = os.path.basename(run["file"])
			names.add(name)
			log = load_json(os.path.join(sdir, "results", name)).get("log")
			if log:
				names.add(os.path.basename(log))
		for name in sorted(names):
			os.makedirs(os.path.join(work.path, "results"), exist_ok=True)
			shutil.copyfile(os.path.join(sdir, "results", name), os.path.join(work.path, "results", name))
		work.save_draft(model)
	return counts


# ---------------------------------------------------------------- export

def export_zip(space, folder=None):
	"""The submission: per model (only the one in folder, if given: one submission is one model) model.json and the files
	it names, as qvbs/models/<id>/... (a regression model as qvbs/regression/models/<id>/...), qvbs/groups.json with the
	new groups the exported models and their tests use, and their regression tests in qvbs/regression/new-tests.json, for
	the maintainers to merge (unpack in the repository root)."""
	folders = [folder] if folder else [m["folder"] for m in space.models() if m["id"]]
	used = set()
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
		for f in folders:
			work = space.work(f)
			model = work.draft()
			used.update(model.get("groups", []))
			base = "qvbs/%s/%s/" % (COLLECTIONS[space.collection(f)], model.get("id") or "unnamed")
			names = [n for n in sorted(referenced_files(model)) if os.path.isfile(os.path.join(work.path, *n.split("/")))]
			with tempfile.TemporaryDirectory() as tmp:  # the exported folder, for its derived fields (update_derived.py)
				for name in names:
					os.makedirs(os.path.dirname(os.path.join(tmp, *name.split("/"))), exist_ok=True)
					shutil.copyfile(os.path.join(work.path, *name.split("/")), os.path.join(tmp, *name.split("/")))
				try:
					model = update_derived.derived(tmp, model)
				except Exception:  # noqa: BLE001 -- the checks report why; export the model as it is
					pass
			z.writestr(base + "model.json", dump_json(model))
			for name in names:
				z.write(os.path.join(work.path, *name.split("/")), base + name)
		tests = [t for f in folders if f != ROOT_MODEL for t in space.model_tests(f)] if folder else space.tests()
		if tests:
			z.writestr("qvbs/regression/new-tests.json", dump_json({"qvbs-schema": "regression/1", "tests": tests}))
			for t in tests:
				used.update(t.get("challenges", []))
		new = [g for g in space.new_groups() if g.get("id") in used]
		if new:
			z.writestr("qvbs/groups.json", dump_json(space.with_new_groups(space.base_groups(), new)))
	return buf.getvalue()


# ---------------------------------------------------------------- HTTP

def tools_available():
	"""Whether Storm can run here: in the helper image (direct mode), or through Docker with the image."""
	if STORM_DIRECT:
		return shutil.which("storm") is not None
	return False


def computable():
	"""What the computations of steps 3 and 4 can do here, from the scripts' own tables: the model types each can handle,
	and per model type the property types that exact (Gold) and sound (Silver) runs cannot check. PTAs are analysed
	through their digital-clocks MDP, which needs moconv of the Modest Toolset (not in the helper's image)."""
	import check_bounds
	import compute_characteristics
	import compute_references
	chars = set(compute_characteristics.SUPPORTED)
	if not shutil.which("moconv"):
		chars -= set(compute_characteristics.TRANSLATED)
	unsupported = {v: {f: sorted(t) for f, t in compute_references.UNSUPPORTED.get(v, {}).items()} for v in ("exact", "sound")}
	return {"characteristics": sorted(chars), "references": sorted(compute_references.SUPPORTED), "bounds": sorted(check_bounds.SUPPORTED),
		"unsupported": unsupported, "unsupported_requires": sorted(compute_references.UNSUPPORTED_REQUIRES)}


class Handler(http.server.BaseHTTPRequestHandler):
	server_version = "qvbs-submit"
	space, stage, job = None, None, None

	def log_message(self, fmt, *args):  # quieter: only errors
		if args and str(args[1]).startswith(("4", "5")):
			sys.stderr.write("%s\n" % (fmt % args))

	def reply(self, code, body, ctype="application/json; charset=utf-8", headers=None):
		if not isinstance(body, bytes):
			body = (json.dumps(body, ensure_ascii=False) if ctype.startswith("application/json") else str(body)).encode("utf-8")
		self.send_response(code)
		self.send_header("Content-Type", ctype)
		self.send_header("Content-Length", str(len(body)))
		self.send_header("Cache-Control", "no-store")
		for k, v in (headers or {}).items():
			self.send_header(k, v)
		self.end_headers()
		self.wfile.write(body)

	def body(self):
		n = int(self.headers.get("Content-Length") or 0)
		return self.rfile.read(n) if n else b""

	def json_body(self):
		return json.loads(self.body() or b"{}")

	def static(self, base, rel):
		path = os.path.normpath(os.path.join(base, *[p for p in rel.split("/") if p not in ("", ".", "..")]))
		if not path.startswith(os.path.normpath(base)) or not os.path.isfile(path):
			return self.reply(404, {"error": "not found"})
		ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
		if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
			ctype += "; charset=utf-8"
		with open(path, "rb") as f:
			self.reply(200, f.read(), ctype)

	def guarded(self, fn):
		try:
			fn()
		except Stopped:
			self.reply(200, {"stopped": True})
		except ValueError as e:
			self.reply(400, {"error": str(e)})
		except Exception as e:  # noqa: BLE001 -- keep the server running, tell the page
			self.reply(500, {"error": "%s: %s" % (type(e).__name__, e)})

	def do_GET(self):
		self.guarded(self.get)

	def do_PUT(self):
		self.guarded(self.put)

	def do_POST(self):
		self.guarded(self.post)

	def do_DELETE(self):
		self.guarded(self.delete)

	def route(self):
		u = urllib.parse.urlsplit(self.path)
		return u.path, urllib.parse.parse_qs(u.query)

	@staticmethod
	def folder(query):
		return (query.get("model") or [""])[0]

	def work(self, query):
		return self.space.work(self.folder(query))

	def get(self):
		path, query = self.route()
		if path == "/":
			return self.static(UI_DIR, "index.html")
		if path.startswith("/submit/"):
			return self.static(UI_DIR, path[len("/submit/"):])
		if path.startswith("/schema/"):  # model.schema.json, linked from the model.json step
			return self.static(os.path.join(QVBS_ROOT, "schema"), path[len("/schema/"):])
		if path.startswith("/site/"):  # the website's style sheet and theme switch, shared with the helper's page
			return self.static(os.path.join(QVBS_ROOT, "site"), path[len("/site/"):])
		if path == "/api/info":
			return self.reply(200, {"schema": load_schema("model"), "groups": self.space.groups(mark=True),
				"storm": tools_available(), "computable": computable(), "convert": converter() is not None,
				"umb": {"jani": UMB_FROM_JANI, "prism": UMB_FROM_PRISM, "no_jani": sorted(FORMALISM_NAMES)}, "work": self.space.path, "folder_warning": self.space.folder_warning(),
				"mode": self.space.mode(), "property_types": PROPERTY_TYPES, "sparse_add": SPARSE_ADD, "index_missing": self.space.clone and not os.path.isfile(self.space.index_path()),
				"regression_index_missing": self.space.clone and not os.path.isfile(self.space.index_path("regression")),
				"tests_missing": self.space.clone and not os.path.isfile(self.space.tests_path()),
				"sparse": self.space.clone and self.space.sparse_patterns() is not None, "tests": self.space.tests(),
				"models": self.space.models(), "today": datetime.date.today().isoformat()})
		if path == "/api/draft":
			work = self.work(query)
			folder = self.space.resolve(self.folder(query))
			return self.reply(200, {"model": work.draft(), "files": work.files(), "answers": self.space.step1(folder)["answers"]})
		if path == "/api/job":
			return self.reply(200, self.job.status())
		if path == "/api/tests":
			return self.reply(200, {"tests": self.space.tests()})
		if path == "/api/shapes":
			work = self.work(query)
			return self.reply(200, {"shapes": draft_shapes(work, work.draft())})
		if path == "/api/export.zip":
			folder = self.folder(query) or None
			name = "%s.zip" % ((self.space.work(folder).draft().get("id") or "model") if folder else "qvbs-models")
			return self.reply(200, export_zip(self.space, folder), "application/zip", {"Content-Disposition": 'attachment; filename="%s"' % name})
		if path.startswith("/preview/"):
			if not os.path.exists(self.stage.root):
				return self.reply(404, {"error": "the model is not checked yet"}, "text/plain; charset=utf-8")
			return self.static(self.stage.root, path[len("/preview/"):] or "index.html")
		return self.reply(404, {"error": "not found"})

	def put(self):
		path, query = self.route()
		if path == "/api/draft":
			model = self.json_body()
			if not isinstance(model, dict):
				raise ValueError("model.json must be a JSON object")
			self.space.check_id(self.folder(query), model)
			if query.get("editor"):  # the whole file, typed by hand: only what a draft may still lack is allowed
				wrong = structural_errors(model) + fixed_problems(model)
				if wrong:
					raise ValueError("not applied, this is not allowed: " + "; ".join(wrong[:8]))
			self.job.save_draft(self.work(query), model, int((query.get("merges") or ["0"])[0]))
			return self.reply(200, {"ok": True})
		if path == "/api/answers":  # of step 1, without a field in model.json
			answers = self.json_body()
			self.space.step1(self.space.resolve(self.folder(query)), lambda d: d.update(answers=answers))
			return self.reply(200, {"ok": True})
		if path == "/api/groups":
			self.space.save_new_groups(self.json_body())
			return self.reply(200, {"groups": self.space.groups(mark=True)})
		if path == "/api/tests":
			self.space.save_tests(self.json_body())
			return self.reply(200, {"tests": self.space.tests()})
		return self.reply(404, {"error": "not found"})

	def post(self):
		path, query = self.route()
		if path == "/api/models":
			b = self.json_body()
			folder = self.space.new_model(b.get("name"), b.get("copy_from") or None, b.get("collection") or "benchmark")
			return self.reply(200, {"folder": folder, "models": self.space.models()})
		if path == "/api/upload":
			work = self.work(query)
			target, data, same = work.file_path((query.get("name") or [""])[0]), self.body(), False
			if os.path.isfile(target):
				with open(target, "rb") as f:
					same = f.read() == data
			if not same:  # the same content again keeps its time: nothing made from it is outdated
				with open(target, "wb") as f:
					f.write(data)
			return self.reply(200, {"files": work.files(), "same": same})
		if path == "/api/submit-files":
			return self.reply(200, {"paths": self.space.submit_files(self.folder(query))})
		if path == "/api/analyse":
			return self.reply(200, dict(analyse(self.work(query)), **self.space.unrecorded(self.space.resolve(self.folder(query)))))
		if path == "/api/convert":
			b = self.json_body()
			model, props, constants, output = (str(b.get(k) or "") for k in ("model", "props", "constants", "output"))
			return self.reply(200, self.space.make(self.space.resolve(self.folder(query)), output, b,
				lambda work: convert_prism(work, model, props, constants, output)))
		if path == "/api/make/stop":  # a conversion or export
			return self.reply(200, {"stopped": self.space.stop_making(self.space.resolve(self.folder(query)), str(self.json_body().get("output") or ""))})
		if path == "/api/umb":
			b = self.json_body()
			source, props, constants, output = (str(b.get(k) or "") for k in ("source", "props", "constants", "output"))
			return self.reply(200, self.space.make(self.space.resolve(self.folder(query)), output, b,
				lambda work: make_umb(work, source, constants, output, props)))
		if path == "/api/check":
			return self.reply(200, check(self.space, self.stage, self.space.resolve(self.folder(query))))
		if path == "/api/job/cancel":
			self.job.cancel()
			return self.reply(200, self.job.status())
		if path == "/api/job":
			if not tools_available():
				raise ValueError("Storm is not available here: start the helper with its Docker image (qvbs/submit/Dockerfile)")
			b = self.json_body()
			if b.get("kind") not in ("characteristics", "references", "bounds"):
				raise ValueError("unknown computation %r" % b.get("kind"))
			if not re.match(r"^\d+(\.\d+)?[kmg]$", str(b.get("memory", "")).lower()):
				raise ValueError("memory must look like 4g or 500m")
			if not isinstance(b.get("timeout"), (int, float)) or isinstance(b.get("timeout"), bool) or b["timeout"] < 10:
				raise ValueError("the time limit must be a whole number of seconds, at least 10")
			self.job.start(self.space, self.job_stage, self.space.resolve(self.folder(query)), b["kind"], min(int(b["timeout"]), 86400),
				str(b["memory"]).lower(), bool(b.get("sound")))
			return self.reply(200, self.job.status())
		return self.reply(404, {"error": "not found"})

	def delete(self):
		path, query = self.route()
		if path == "/api/model":
			trash, tests = self.space.delete_model(self.space.resolve(self.folder(query)))
			return self.reply(200, {"models": self.space.models(), "trash": trash, "tests": self.space.tests(), "removed-tests": tests})
		if path == "/api/file":
			work = self.work(query)
			path = work.file_path((query.get("name") or [""])[0])
			if not os.path.isfile(path):
				return self.reply(404, {"error": "%s is not in the model folder (deleted already?)" % os.path.basename(path)})
			os.remove(path)
			return self.reply(200, {"files": work.files()})
		return self.reply(404, {"error": "not found"})


def make_server(work_dir, host="127.0.0.1", port=8080):
	handler = type("BoundHandler", (Handler,), {"space": Workspace(work_dir), "stage": Stage(), "job_stage": Stage(copy=True), "job": Job()})
	return http.server.ThreadingHTTPServer((host, port), handler)


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--work", required=True, help="the top folder of a clone of the repository (clone mode), or a folder for "
		"the new models (folder mode)")
	ap.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 inside the Docker image)")
	ap.add_argument("--port", type=int, default=8080)
	args = ap.parse_args(argv)
	server = make_server(args.work, args.host, args.port)
	mode = "a clone of the repository" if server.RequestHandlerClass.space.clone else "a folder for new models"
	print("QVBS submission helper, working in %s (%s): open http://localhost:%d (Ctrl+C to stop)"
		% (os.path.abspath(args.work), mode, args.port), flush=True)
	try:
		server.serve_forever()
	except KeyboardInterrupt:
		pass
	finally:
		shutil.rmtree(server.RequestHandlerClass.stage.dir, ignore_errors=True)


if __name__ == "__main__":
	sys.exit(main())
