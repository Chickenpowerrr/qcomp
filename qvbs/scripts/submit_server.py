"""Submission helper: a local web form that guides a contributor through adding a model to QVBS (DESIGN.md,
"Submission helper").

Usage (normally inside the qvbs-submit image, see qvbs/submit/Dockerfile):
  python qvbs/scripts/submit_server.py --work DIR [--host 127.0.0.1] [--port 8080]

DIR is the new model's folder: the contributor's files, and the model.json the form writes. Nothing is sent anywhere:
the helper only reads and writes DIR, runs the QVBS scripts on a private staging copy, and offers the result as a .zip.

Steps (one page each in qvbs/submit/): 1 files, 2 metadata, 3 parameters and instances, 4 properties (filled in from the
JANI files), 5 checks (build_catalogue.py and validate.py --deep on the staging copy), 6 characteristics and 7 reference
results (compute_characteristics.py and compute_references.py; need Storm, i.e. the image), 8 preview (the website over the
staging copy) and 9 export.

The staging copy is a QVBS root of its own (schema, scripts, site, groups.json, ... and models/<id>/ with a copy of DIR),
so the scripts run on it unchanged and see only the new model.
"""

import argparse
import datetime
import http.server
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_catalogue  # noqa: E402
import validate  # noqa: E402
from property_shapes import _quantifier, jani_shape  # noqa: E402
from qvbs_common import QVBS_ROOT, STORM_DIRECT, dump_json, load_json, load_schema, value_as_float, write_json  # noqa: E402

UI_DIR = os.path.join(QVBS_ROOT, "submit")
# What the staging root needs besides the model: code and shared data, copied from this QVBS root.
STAGE_COPY = ["schema", "scripts", "site", "index.html", "groups.json", "cpu-data.json", "presets.json", "VERSION"]
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
JANI_TYPES = {"dtmc", "ctmc", "mdp", "ctmdp", "ma", "pta", "sta", "ha", "pha", "sha"}
ORIGINAL_LANGUAGES = {".prism": "PRISM", ".pm": "PRISM", ".nm": "PRISM", ".sm": "PRISM", ".props": "PRISM", ".pctl": "PRISM",
	".prctl": "PRISM", ".csl": "PRISM", ".modest": "Modest", ".drn": "DRN", ".ppddl": "PPDDL", ".dft": "Galileo"}
LOGICAL = {"∧", "∨", "¬", "⇒", "=", "≠", "<", "≤", ">", "≥"}
HIDDEN = {"model.json"}


# ---------------------------------------------------------------- the model folder

class Work:
	"""The contributor's model folder (DIR)."""

	def __init__(self, path):
		self.path = os.path.abspath(path)
		os.makedirs(self.path, exist_ok=True)

	def draft_path(self):
		return os.path.join(self.path, "model.json")

	def draft(self):
		return load_json(self.draft_path()) if os.path.exists(self.draft_path()) else new_draft()

	def save_draft(self, model):
		write_json(self.draft_path(), model)

	def files(self):
		"""The files of the model folder (not model.json), with sizes; results/ files as 'results/<name>'."""
		out = []
		for name in sorted(os.listdir(self.path)):
			p = os.path.join(self.path, name)
			if name.startswith(".") or name in HIDDEN:
				continue
			if os.path.isfile(p):
				out.append({"name": name, "size": os.path.getsize(p)})
			elif name == "results":
				out += [{"name": "results/" + r, "size": os.path.getsize(os.path.join(p, r))} for r in sorted(os.listdir(p))
					if os.path.isfile(os.path.join(p, r))]
		return out

	def file_path(self, name):
		"""Path of a file directly in the folder; ValueError for any other name (no paths, no hidden files)."""
		if not FILE_NAME.match(name or "") or name in HIDDEN:
			raise ValueError("not an allowed file name: %r (letters, digits and _ . + - only)" % name)
		return os.path.join(self.path, name)


def new_draft():
	today = datetime.date.today().isoformat()
	return {"qvbs-schema": "model/2", "id": "", "name": "", "formalism": "", "version": 1, "date": today,
		"version-history": [{"version": 1, "date": today, "notes": "Initial version."}],
		"authors": [{"name": "", "email": ""}], "submitter": {"name": "", "email": ""}, "source": "", "description": "",
		"references": [], "groups": [], "license": "CC-BY-4.0", "parameters": [], "properties": [], "files": [], "instances": []}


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


def constant_type(c):
	t = c.get("type")
	if isinstance(t, dict):  # bounded type
		return "integer in [%s, %s]" % (t.get("lower-bound", "…"), t.get("upper-bound", "…"))
	return {"int": "integer", "real": "real", "bool": "Boolean"}.get(t, str(t))


def analyse_jani(path, formalism_hint=None):
	"""What a JANI file tells about the model: type, requirements, open constants and properties (name, type)."""
	jani = load_json(path)
	formalism = jani.get("type", "")
	features = jani.get("features", [])
	consts = [{"name": c["name"], "type": constant_type(c)} for c in jani.get("constants", []) if "value" not in c]
	props = []
	for p in jani.get("properties", []):
		shape = jani_shape(p.get("expression"), formalism_hint or formalism)
		objectives = []
		if shape and shape["measure"] == "multi-objective":
			for o, s in zip(p["expression"].get("values", p["expression"]).get("properties", []), shape["objectives"]):
				objectives.append({k: v for k, v in (("direction", s.get("opt")), ("bound", s.get("bound"))) if v})
		props.append({"name": p["name"], "type": property_type(p.get("expression"), shape), "objectives": objectives,
			"description": p.get("comment", "")})
	return {"formalism": formalism, "requires": ["jani"] + ["jani:" + f for f in features], "constants": consts,
		"properties": props}


def analyse(work):
	"""Suggestions from the files of the model folder: per JANI file what analyse_jani() finds (or the error), and
	original files that share a JANI file's name."""
	files = [f["name"] for f in work.files() if not f["name"].startswith("results/")]
	out = {"jani": [], "others": []}
	for name in files:
		if name.endswith(".jani"):
			try:
				out["jani"].append(dict(analyse_jani(work.file_path(name)), file=name))
			except Exception as e:  # noqa: BLE001 -- shown to the contributor
				out["jani"].append({"file": name, "error": "cannot read this JANI file: %s" % e})
	stems = {n[:-len(".jani")]: n for n in files if n.endswith(".jani")}
	for name in files:
		if name.endswith(".jani"):
			continue
		stem, ext = os.path.splitext(name)
		out["others"].append({"file": name, "language": ORIGINAL_LANGUAGES.get(ext.lower()),
			"original-of": stems.get(stem) or (next(iter(stems.values())) if len(stems) == 1 else None)})
	return out


# ---------------------------------------------------------------- staging and checks

class Stage:
	"""A private QVBS root with only the new model, on which the scripts run."""

	def __init__(self):
		self.dir = tempfile.mkdtemp(prefix="qvbs-submit-")
		self.root = os.path.join(self.dir, "qvbs")
		self.model_id = None
		self.lock = threading.RLock()  # one build (and check) at a time

	def build(self, work, model):
		"""Copy the shared files and the model folder (as models/<id>) into a fresh staging root."""
		if os.path.exists(self.root):
			shutil.rmtree(self.root)
		os.makedirs(os.path.join(self.root, "models"))
		for name in STAGE_COPY:
			src = os.path.join(QVBS_ROOT, name)
			if os.path.isdir(src):
				shutil.copytree(src, os.path.join(self.root, name), ignore=shutil.ignore_patterns("__pycache__", "tests"))
			elif os.path.exists(src):
				shutil.copyfile(src, os.path.join(self.root, name))
		self.model_id = model.get("id") or "unnamed"
		mdir = os.path.join(self.root, "models", self.model_id)
		shutil.copytree(work.path, mdir, ignore=shutil.ignore_patterns(".*"))
		write_json(os.path.join(mdir, "model.json"), model)
		return mdir

	def model_dir(self):
		return os.path.join(self.root, "models", self.model_id)


def check(work, stage):
	"""Stage the model, rebuild the catalogue and run validate.py --deep: errors and warnings about the model."""
	with stage.lock:
		return _check(work, stage)


def _check(work, stage):
	model = work.draft()
	errors, warnings = [], []
	if not model.get("id"):
		errors.append("model.json: no model id yet (step 2)")
	elif not FILE_NAME.match(model["id"]):
		errors.append("model.json: the id %r may only contain letters, digits and _ . + -" % model["id"])
	if errors:
		return {"errors": errors, "warnings": warnings, "staged": False}
	stage.build(work, model)
	try:
		jsonschema_errors = []
		for e in sorted(validate.jsonschema.Draft202012Validator(load_schema("model")).iter_errors(model), key=lambda e: list(e.path)):
			jsonschema_errors.append("model.json: schema: %s%s" % ("at %s: " % "/".join(map(str, e.path)) if e.path else "", e.message[:300]))
		if jsonschema_errors:  # the catalogue cannot be built from a model that does not match the schema
			return {"errors": jsonschema_errors, "warnings": warnings, "staged": True}
		write_json(os.path.join(stage.root, "catalogue.json"), build_catalogue.build(stage.root))
		c = validate.Checker(stage.root, deep=True, check_links=False)
		c.run()
	except Exception as e:  # noqa: BLE001 -- a script failing on an unusual model is reported, not fatal
		return {"errors": ["the checks stopped: %s: %s" % (type(e).__name__, e)], "warnings": warnings, "staged": True}
	errors += [e.replace("models/%s/" % stage.model_id, "") for e in c.errors]
	warnings += [w.replace("models/%s/" % stage.model_id, "") for w in c.warnings if "has no members" not in w and "not in cpu-data.json" not in w]
	warnings += front_warnings(model)
	listed = referenced_files(model)
	for f in work.files():
		if f["name"] not in listed:
			warnings.append("%s: in the folder but not named in model.json, so it is left out of the export" % f["name"])
	return {"errors": errors, "warnings": warnings, "staged": True}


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


# ---------------------------------------------------------------- jobs (steps 6 and 7)

class Job:
	"""One script run on the staging copy at a time, with its output; afterwards its results go back into model.json."""

	def __init__(self):
		self.lock = threading.Lock()
		self.state = {"kind": None, "running": False, "log": "", "returncode": None, "merged": None}

	def start(self, work, stage, kind, timeout, memory, sound=False):
		with self.lock:
			if self.state["running"]:
				raise ValueError("another computation is still running")
			result = check(work, stage)
			if result["errors"]:
				raise ValueError("fix the errors of step 5 first: " + "; ".join(result["errors"][:3]))
			model = work.draft()
			script = {"characteristics": "compute_characteristics.py", "references": "compute_references.py",
				"bounds": "check_bounds.py"}[kind]
			cmd = [sys.executable, os.path.join(stage.root, "scripts", script), "--models", model["id"], "--jobs", "1",
				"--timeout", str(int(timeout)), "--memory", memory]
			if kind == "references":
				sub = model.get("submitter") or {}
				cmd += ["--submitter", "%s <%s>" % (sub.get("name", ""), sub.get("email", "")) if sub.get("email") else sub.get("name", "")]
				if sound:
					cmd.append("--sound")
			self.state = {"kind": kind, "running": True, "log": "$ " + " ".join(cmd[1:]) + "\n", "returncode": None, "merged": None}
		threading.Thread(target=self.run, args=(work, stage, kind, cmd), daemon=True).start()

	def run(self, work, stage, kind, cmd):
		p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=stage.root)
		for line in p.stdout:
			with self.lock:
				self.state["log"] = (self.state["log"] + line)[-200000:]
		p.wait()
		merged = merge_results(work, stage) if kind in ("characteristics", "references") and p.returncode == 0 else None
		with self.lock:
			self.state.update(running=False, returncode=p.returncode, merged=merged)

	def status(self):
		with self.lock:
			return dict(self.state)


def merge_results(work, stage):
	"""Copy what the scripts added on the staging copy (characteristics, reference results, reference runs and their
	files) into the draft, per instance id, so that edits made in the meantime are kept."""
	staged = load_json(os.path.join(stage.model_dir(), "model.json"))
	model = work.draft()
	by_id = {i["id"]: i for i in staged.get("instances", [])}
	counts = {"characteristics": 0, "reference-results": 0}
	for inst in model.get("instances", []):
		s = by_id.get(inst["id"])
		if not s:
			continue
		for key in counts:
			if s.get(key) and s.get(key) != inst.get(key):
				counts[key] += 1
				inst[key] = s[key]
	if staged.get("runs"):
		model["runs"] = staged["runs"]
	results = os.path.join(stage.model_dir(), "results")
	if os.path.isdir(results):
		os.makedirs(os.path.join(work.path, "results"), exist_ok=True)
		for name in os.listdir(results):
			shutil.copyfile(os.path.join(results, name), os.path.join(work.path, "results", name))
	work.save_draft(model)
	return counts


# ---------------------------------------------------------------- export

def export_zip(work):
	"""The submission: model.json and the files it names, as qvbs/models/<id>/... (unpack in the repository root)."""
	model = work.draft()
	base = "qvbs/models/%s/" % (model.get("id") or "unnamed")
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
		z.writestr(base + "model.json", dump_json(model))
		for name in sorted(referenced_files(model)):
			p = os.path.join(work.path, *name.split("/"))
			if os.path.isfile(p):
				z.write(p, base + name)
	return buf.getvalue()


# ---------------------------------------------------------------- HTTP

def tools_available():
	"""Whether Storm can run here: in the helper image (direct mode), or through Docker with the image."""
	if STORM_DIRECT:
		return shutil.which("storm") is not None
	return False


class Handler(http.server.BaseHTTPRequestHandler):
	server_version = "qvbs-submit"
	work, stage, job = None, None, None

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

	def get(self):
		path, query = self.route()
		if path == "/":
			return self.static(UI_DIR, "index.html")
		if path.startswith("/submit/"):
			return self.static(UI_DIR, path[len("/submit/"):])
		if path.startswith("/site/"):  # the website's style sheet and theme switch, shared with the helper's page
			return self.static(os.path.join(QVBS_ROOT, "site"), path[len("/site/"):])
		if path == "/api/info":
			return self.reply(200, {"schema": load_schema("model"), "groups": load_json(os.path.join(QVBS_ROOT, "groups.json")),
				"storm": tools_available(), "work": self.work.path, "today": datetime.date.today().isoformat()})
		if path == "/api/draft":
			return self.reply(200, {"model": self.work.draft(), "files": self.work.files()})
		if path == "/api/job":
			return self.reply(200, self.job.status())
		if path == "/api/export.zip":
			name = "%s.zip" % (self.work.draft().get("id") or "model")
			return self.reply(200, export_zip(self.work), "application/zip", {"Content-Disposition": 'attachment; filename="%s"' % name})
		if path.startswith("/preview/"):
			if not os.path.exists(self.stage.root):
				return self.reply(404, {"error": "run the checks (step 5) first"}, "text/plain; charset=utf-8")
			return self.static(self.stage.root, path[len("/preview/"):] or "index.html")
		return self.reply(404, {"error": "not found"})

	def put(self):
		path, _ = self.route()
		if path == "/api/draft":
			model = self.json_body()
			if not isinstance(model, dict):
				raise ValueError("model.json must be a JSON object")
			self.work.save_draft(model)
			return self.reply(200, {"ok": True})
		return self.reply(404, {"error": "not found"})

	def post(self):
		path, query = self.route()
		if path == "/api/upload":
			target = self.work.file_path((query.get("name") or [""])[0])
			with open(target, "wb") as f:
				f.write(self.body())
			return self.reply(200, {"files": self.work.files()})
		if path == "/api/analyse":
			return self.reply(200, analyse(self.work))
		if path == "/api/check":
			return self.reply(200, check(self.work, self.stage))
		if path == "/api/job":
			if not tools_available():
				raise ValueError("Storm is not available here: start the helper with its Docker image (qvbs/submit/Dockerfile)")
			b = self.json_body()
			if b.get("kind") not in ("characteristics", "references", "bounds"):
				raise ValueError("unknown computation %r" % b.get("kind"))
			if not re.match(r"^\d+(\.\d+)?[kmg]$", str(b.get("memory", "")).lower()):
				raise ValueError("memory must look like 4g or 500m")
			self.job.start(self.work, self.stage, b["kind"], max(10, min(int(b.get("timeout", 600)), 86400)),
				str(b["memory"]).lower(), bool(b.get("sound")))
			return self.reply(200, self.job.status())
		return self.reply(404, {"error": "not found"})

	def delete(self):
		path, query = self.route()
		if path == "/api/file":
			name = (query.get("name") or [""])[0]
			os.remove(self.work.file_path(name))
			return self.reply(200, {"files": self.work.files()})
		return self.reply(404, {"error": "not found"})


def make_server(work_dir, host="127.0.0.1", port=8080):
	handler = type("BoundHandler", (Handler,), {"work": Work(work_dir), "stage": Stage(), "job": Job()})
	return http.server.ThreadingHTTPServer((host, port), handler)


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--work", required=True, help="the model's folder: its files and model.json")
	ap.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 inside the Docker image)")
	ap.add_argument("--port", type=int, default=8080)
	args = ap.parse_args(argv)
	server = make_server(args.work, args.host, args.port)
	print("QVBS submission helper for %s: open http://localhost:%d (Ctrl+C to stop)" % (os.path.abspath(args.work), args.port), flush=True)
	try:
		server.serve_forever()
	except KeyboardInterrupt:
		pass
	finally:
		shutil.rmtree(server.RequestHandlerClass.stage.dir, ignore_errors=True)


if __name__ == "__main__":
	sys.exit(main())
