"""Tests for the QVBS 2 scripts.

Run from the repository root:  python -m unittest discover -s qvbs/scripts/tests -v
Needs the 'jsonschema' package (qvbs/scripts/requirements.txt); the tests of characteristics_worker.py also need numpy
and scipy, as in the Docker image qvbs-characteristics, and are skipped without them.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import build_catalogue  # noqa: E402
import update_derived  # noqa: E402
import property_shapes  # noqa: E402
import umb_properties  # noqa: E402
import validate  # noqa: E402
import qvbs_common  # noqa: E402
from qvbs_common import QVBS_ROOT, load_json, write_json, values_agree, best_result, medal_of, model_ids  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")


def refresh(root):
	"""What a contributor runs after a change: the derived fields of every model.json (update_derived.py), and the local
	export catalogue.json / regression.json (build_catalogue.py), which some tests read."""
	for c in ("benchmark", "regression"):
		update_derived.update_models(root=root, collection=c)
	build_catalogue.main(["--root", root])


def write_model_list(root, collection, ids):
	write_json(os.path.join(root, *qvbs_common.collection_path(collection).split("/"), "index.json"), sorted(ids))


class FixtureTest(unittest.TestCase):
	"""Each test works on a fresh copy of the fixture root, with its derived fields and local catalogue up to date."""

	def setUp(self):
		self.tmp = tempfile.mkdtemp()
		self.root = os.path.join(self.tmp, "qvbs")
		shutil.copytree(FIXTURES, self.root)
		refresh(self.root)

	def tearDown(self):
		shutil.rmtree(self.tmp)

	def check(self, deep=True):
		c = validate.Checker(self.root, deep=deep, check_links=False)
		c.run()
		return c

	def edit_model(self, mid, fn):
		path = os.path.join(self.root, "models", mid, "model.json")
		m = load_json(path)
		fn(m)
		write_json(path, m)
		refresh(self.root)

	def assertError(self, c, text):
		self.assertTrue(any(text in e for e in c.errors), "expected an error containing %r, got %r" % (text, c.errors))

	# ------------------------------------------------------------ valid data

	def test_fixture_is_valid(self):
		c = self.check()
		self.assertEqual(c.errors, [])

	def test_catalogue(self):
		cat = load_json(os.path.join(self.root, "catalogue.json"))
		inst = {i["id"]: i for i in cat["instances"]}
		self.assertEqual(sorted(inst), ["explicit-toy", "toy.0.25", "toy.0.5"])

		# The UMB export is only offered for the instance it was made for.
		self.assertEqual([f["format"] for f in inst["toy.0.5"]["files"]], ["jani", "jani", "umb"])
		self.assertEqual([f["format"] for f in inst["toy.0.25"]["files"]], ["jani", "jani"])
		self.assertEqual(inst["toy.0.5"]["files"][1]["requires"], ["jani", "jani:multi-objective-properties"])

		# A UMB-only model hosted elsewhere.
		f = inst["explicit-toy"]["files"][0]
		self.assertEqual((f["format"], f["url"], "path" in f), ("umb", "https://zenodo.org/records/0000000/files/explicit-toy.umb", False))
		self.assertEqual([pf["language"] for pf in f["property-files"]], ["prism", "modest"])

		# Ancestor groups are included.
		self.assertIn("suite:fixtures", inst["explicit-toy"]["groups"])

		props = {p["name"]: p for p in inst["toy.0.5"]["properties"]}
		self.assertEqual(props["goal"]["reference"]["medal"], "gold")
		self.assertEqual(props["steps"]["reference"]["medal"], "bronze")  # a modeller's claim
		self.assertIn("goal_vs_steps", props)
		self.assertNotIn("reference", props["goal_vs_steps"])

		goal25 = {p["name"]: p for p in inst["toy.0.25"]["properties"]}["goal"]
		self.assertEqual(goal25["reference"]["medal"], "silver")
		self.assertEqual(inst["explicit-toy"]["properties"][0]["reference"]["medal"], "gold")

	def test_unclaimed_model(self):
		self.assertNotIn("unclaimed", load_json(os.path.join(self.root, "catalogue.json"))["models"][0])
		self.edit_model("toy", lambda m: m.update(submitter=None))
		self.assertEqual(self.check(deep=False).errors, [])
		models = {m["id"]: m for m in load_json(os.path.join(self.root, "catalogue.json"))["models"]}
		self.assertIs(models["toy"]["unclaimed"], True)
		self.assertNotIn("unclaimed", models["explicit-toy"])
		# An empty submitter is not the same as none.
		self.edit_model("toy", lambda m: m.update(submitter={"name": ""}))
		self.assertError(self.check(deep=False), "submitter")

	def test_ai_assistance(self):
		stated = {"authoring": [], "submission": ["Claude Opus 5.6", "GPT-5"]}  # empty: the AI model is not known
		self.edit_model("toy", lambda m: m.update({"ai-assistance": stated}))
		self.assertEqual(self.check(deep=False).errors, [])
		models = {m["id"]: m for m in load_json(os.path.join(self.root, "catalogue.json"))["models"]}
		self.assertEqual(models["toy"]["ai-assistance"], stated)
		self.assertNotIn("ai-assistance", models["explicit-toy"])
		for wrong in ({}, {"submission": [""]}, {"submission": "Claude"}, {"review": ["Claude"]}):
			self.edit_model("toy", lambda m: m.update({"ai-assistance": wrong}))
			self.assertError(self.check(deep=False), "ai-assistance")

	def test_translated_file(self):
		umb = lambda m: next(f for f in m["files"] if f["file"] == "toy.0.5.umb")
		# A UMB file of a PTA must be marked as a translation (UMB cannot represent clocks).
		self.edit_model("toy", lambda m: m.update(formalism="pta"))
		self.assertError(self.check(deep=False), "must be marked as a translation")
		# Marked as the digital-clocks MDP, with characteristics of the translation: valid, and in the catalogue.
		def translate(m):
			umb(m)["translation"] = {"method": "digital-clocks", "formalism": "mdp"}
			m["instances"][0]["characteristics"].append({"tool": "Storm", "translation": "digital-clocks", "states": 4})
		self.edit_model("toy", translate)
		self.assertEqual(self.check(deep=False).errors, [])
		inst = {i["id"]: i for i in load_json(os.path.join(self.root, "catalogue.json"))["instances"]}
		self.assertEqual(inst["toy.0.5"]["files"][2]["translation"], {"method": "digital-clocks", "formalism": "mdp"})
		self.assertNotIn("translation", inst["toy.0.5"]["files"][0])
		# A translation into the model's own formalism, or without the file it was made from, is an error.
		self.edit_model("toy", lambda m: m.update(formalism="mdp"))
		self.assertError(self.check(deep=False), "translation into the model's own formalism")
		self.edit_model("toy", lambda m: (m.update(formalism="pta"), umb(m).pop("derived-from")))
		self.assertError(self.check(deep=False), "names no file it is derived from")

	def test_regression_tests(self):
		# explicit-toy becomes a model of the regression tests; a test may also point to a benchmark instance (toy.0.5).
		shutil.move(os.path.join(self.root, "models", "explicit-toy"), os.path.join(self.root, "regression", "models", "explicit-toy"))
		refresh(self.root)
		self.assertError(self.check(deep=False), "models/explicit-toy: listed in models/index.json, but there is no model folder")
		self.assertError(self.check(deep=False), "regression/models/index.json: missing")
		write_model_list(self.root, "benchmark", ["toy"])
		write_model_list(self.root, "regression", ["explicit-toy"])
		self.assertError(self.check(deep=False), "missing, but there are models in regression/models")
		groups = load_json(os.path.join(self.root, "groups.json"))  # a test is about challenges, as a model can be
		groups["kinds"].append({"id": "challenge", "name": "Challenge", "description": "..."})
		groups["groups"].append({"id": "challenge:x", "kind": "challenge", "name": "X"})
		write_json(os.path.join(self.root, "groups.json"), groups)
		path = os.path.join(self.root, "regression", "tests.json")
		test = lambda tid, inst, **kw: dict({"id": tid, "name": tid, "challenges": ["challenge:x"], "instance": inst, "property": "goal",
			"checks": "...", "submitter": {"name": "Ann Tester"}, "added": "2026-12-10"}, **kw)
		doc = {"qvbs-schema": "regression/1", "tests": [
			test("a", "toy.0.5", pitfalls=[{"value": {"num": "1", "den": "4"}, "cause": "..."}]),
			test("b", "explicit-toy", **{"ai-assistance": {"submission": ["Claude Opus 5.6"]}})]}
		write_json(path, doc)
		build_catalogue.main(["--root", self.root])
		self.assertEqual(self.check(deep=False).errors, [])
		self.assertEqual(model_ids(self.root), ["toy"])
		self.assertEqual(model_ids(self.root, "regression"), ["explicit-toy"])
		cat = load_json(os.path.join(self.root, "catalogue.json"))
		self.assertEqual([m["id"] for m in cat["models"]], ["toy"])  # the benchmark set has no regression models
		reg = load_json(os.path.join(self.root, "regression.json"))
		self.assertEqual([m["id"] for m in reg["models"]], ["explicit-toy"])
		tests = {t["id"]: t for t in reg["tests"]}
		self.assertEqual((tests["a"]["collection"], tests["b"]["collection"]), ("benchmark", "regression"))
		self.assertEqual(tests["a"]["expected"]["value"], {"num": "1", "den": "2", "approx": 0.5})
		# Only the files that contain the property (the fixture's UMB file has none).
		self.assertEqual([f["path"] for f in tests["a"]["files"]], ["models/toy/toy.jani", "models/toy/toy.multi.jani"])
		self.assertEqual(tests["a"]["property"]["type"], "prob-reach")
		self.assertEqual((tests["a"]["challenges"], [g["id"] for g in reg["groups"]]), (["challenge:x"], ["challenge:x"]))
		# Who made the test, and who made its model (here a benchmark model).
		self.assertEqual(tests["a"]["submitter"], {"name": "Ann Tester"})
		self.assertEqual((tests["a"].get("ai-assistance"), tests["b"]["ai-assistance"]), (None, {"submission": ["Claude Opus 5.6"]}))
		toy = load_json(os.path.join(self.root, "models", "toy", "model.json"))
		self.assertEqual((tests["a"]["model-authors"], tests["a"]["model-submitter"]), (toy["authors"], toy["submitter"]))

		def broken(change, text):
			bad = load_json(path)
			change(bad)
			write_json(path, bad)
			build_catalogue.main(["--root", self.root])
			self.assertError(self.check(deep=False), text)
			write_json(path, doc)
		broken(lambda d: d["tests"].append(test("c", "toy.0.25")), "is not exact (method interval-float)")
		broken(lambda d: d["tests"][0]["pitfalls"].append({"value": 0.5, "cause": "..."}), "agrees with the expected value")
		broken(lambda d: d["tests"].append(test("c", "toy.9")), "unknown instance toy.9")
		broken(lambda d: d["tests"].append(test("c", "toy.0.5", property="nope")), "has no property nope")
		broken(lambda d: d["tests"].append(test("c", "toy.0.5", challenges=["challenge:u"])), "unknown challenge group challenge:u")
		broken(lambda d: d["tests"][0].update(challenges=["suite:fixtures"]), "does not match '^challenge:'")
		broken(lambda d: d["tests"].append(test("a", "toy.0.5")), "duplicate test id a")
		broken(lambda d: d["tests"][0].pop("submitter"), "'submitter' is a required property")
		broken(lambda d: d["tests"][0].update({"ai-assistance": {"authoring": []}}), "ai-assistance")
		broken(lambda d: d["tests"][0].update({"drawing-parameters": {"nope": 1}}), "nope is not an open parameter of toy")
		# Model ids are unique over both collections.
		shutil.copytree(os.path.join(self.root, "models", "toy"), os.path.join(self.root, "regression", "models", "toy"))
		self.assertError(self.check(deep=False), "a benchmark model has the same id")

	def test_pitfalls_compare_exactly(self):
		tiny = {"num": "1", "den": str(2 ** 1100), "approx": 0.0}
		self.assertFalse(validate.same_value(tiny, 0))  # 2^-1100 is not 0, although values_agree's tolerance says so
		self.assertTrue(values_agree(tiny, 0))
		self.assertTrue(validate.same_value({"num": "1", "den": "2", "approx": 0.5}, 0.5))
		self.assertTrue(validate.same_value(1, {"num": "2", "den": "2"}))
		self.assertFalse(validate.same_value("∞", 1))

	def test_collections(self):
		try:
			self.assertEqual(os.path.relpath(qvbs_common.report_path("x.md"), qvbs_common.REPORTS_DIR), "x.md")
			qvbs_common.use_collection("regression")
			self.assertEqual(os.path.relpath(qvbs_common.report_path("x.md"), qvbs_common.REPORTS_DIR), "regression-x.md")
			self.assertEqual(qvbs_common.model_dir("m", "/q"), os.path.join("/q", "regression", "models", "m"))
			self.assertRaises(ValueError, qvbs_common.use_collection, "other")
		finally:
			qvbs_common.use_collection("benchmark")

	def test_values_agree(self):
		self.assertTrue(values_agree({"num": "1", "den": "2", "approx": 0.5}, {"num": "2", "den": "4", "approx": 0.5}))
		self.assertFalse(values_agree({"num": "1", "den": "3", "approx": 0.333}, {"num": "1", "den": "2", "approx": 0.5}))
		self.assertTrue(values_agree({"lower": 0.1, "upper": 0.2}, 0.15))
		self.assertFalse(values_agree({"lower": 0.1, "upper": 0.2}, 0.3))
		self.assertTrue(values_agree("∞", "∞"))
		self.assertFalse(values_agree(True, 1))
		# rationals that are exact only up to a precision may differ within it
		self.assertTrue(values_agree({"num": "1", "den": "3", "approx": 1 / 3}, 0.3333336, abs_tol=1e-6, approximate=True))

	def test_fronts_agree(self):
		front = {"points": [[4, 0], [3.170731724, 0.170731707]]}
		self.assertTrue(values_agree(front, {"points": [[3.9999995, 0.0], [3.1707319, 0.1707317]]}, abs_tol=2e-6))
		self.assertTrue(values_agree(front, {"points": [[3.170731724, 0.170731707], [4, 0]]}))  # order does not matter
		self.assertFalse(values_agree(front, {"points": [[4, 0]]}, abs_tol=2e-6))  # a missing corner
		self.assertFalse(values_agree(front, {"points": [[4.01, 0], [3.170731724, 0.170731707]]}, abs_tol=2e-6))
		self.assertFalse(values_agree(front, {"points": [[4, 0, 1]]}))  # other dimension
		self.assertFalse(values_agree(front, 4))
		# a minimised objective: the front is the lower-left corner, so a point with more steps is not on it
		steps = {"points": [[1, 48]]}
		self.assertTrue(values_agree(steps, {"points": [[1, 48], [0.5, 60]]}, directions=["max", "min"]))
		self.assertFalse(values_agree(steps, {"points": [[1, 50]]}, abs_tol=1e-6, directions=["max", "min"]))

	# ------------------------------------------------------------ errors are caught

	def test_derived_jani_model_must_match(self):
		path = os.path.join(self.root, "models", "toy", "toy.multi.jani")
		j = load_json(path)
		j["variables"][0]["type"]["upper-bound"] = 3
		write_json(path, j)
		self.assertError(self.check(), "model part differs")

	def test_stale_derived_fields(self):
		path = os.path.join(self.root, "models", "toy", "model.json")
		m = load_json(path)
		m["file-sizes"]["toy.jani"] += 1
		write_json(path, m)
		self.assertError(self.check(), "models/toy/model.json: property shapes, texts for UMB files or file sizes are out of date")
		self.assertEqual(update_derived.main(["--root", self.root, "--check"]), 1)
		self.assertEqual(update_derived.main(["--root", self.root]), 0)
		self.assertEqual(update_derived.main(["--root", self.root, "--check"]), 0)
		self.assertEqual(self.check().errors, [])
		m = load_json(path)
		self.assertNotIn("model.json", m["file-sizes"])
		self.assertTrue(all("shape" in p for p in m["properties"]))
		self.assertEqual(list(m).index("file-sizes"), list(m).index("files") + 1)

	def test_model_list(self):
		write_model_list(self.root, "benchmark", ["toy"])
		self.assertError(self.check(deep=False), "models/explicit-toy: not listed in models/index.json")
		write_model_list(self.root, "benchmark", ["explicit-toy", "toy", "zzz"])
		self.assertError(self.check(deep=False), "models/zzz: listed in models/index.json, but there is no model folder")
		write_json(os.path.join(self.root, "models", "index.json"), ["toy", "explicit-toy"])
		self.assertError(self.check(deep=False), "models/index.json: is not sorted")
		write_json(os.path.join(self.root, "models", "index.json"), ["explicit-toy", "toy", "toy"])
		self.assertError(self.check(deep=False), "lists toy more than once")
		# Reported also when only another model's messages are asked for (validate.py --models).
		self.assertTrue(validate.about_models("models/index.json: lists toy more than once", {"other"}))

	def test_one_reference_result_per_property(self):
		self.edit_model("toy", lambda m: m["instances"][0]["reference-results"].append(
			{"property": "goal", "value": 0.5000001, "method": "iterative-unsound", "tool": {"name": "ToolB"}}))
		self.assertError(self.check(), "several reference results for goal")

	def test_best_result(self):
		pet = {"value": 0.48, "method": "interval-float", "precision": {"absolute": 1e-6}, "date": "2023-04-15"}
		prism_games = {"value": 0.48, "method": "interval-float", "date": "2023-04-15"}
		self.assertIs(best_result([prism_games, pet]), pet)  # a precision beats none
		wide = {"value": {"lower": 0.1, "upper": 0.9}, "method": "interval-float"}
		narrow = {"value": {"lower": 0.4, "upper": 0.5}, "method": "interval-float"}
		self.assertIs(best_result([wide, narrow]), narrow)
		exact = {"value": {"num": "1", "den": "2", "approx": 0.5}, "method": "exact", "date": "2019-01-01"}
		newer = dict(exact, date="2026-12-03")
		self.assertIs(best_result([pet, exact, newer]), newer)  # the medal first, then the newest
		up_to = dict(newer, precision={"absolute": 1e-6})  # exact arithmetic, but only up to a precision
		self.assertIs(best_result([up_to, exact]), exact)
		self.assertIs(best_result([pet, up_to]), up_to)
		checker = {"name": "Cert", "verified": True}
		certified = {"value": {"lower": 0.49, "upper": 0.51}, "method": "interval-float", "certificate": {"checker": checker}}
		self.assertEqual(medal_of(certified), "platinum")  # a verified checker beats the method's medal
		self.assertIs(best_result([newer, certified]), certified)
		unverified = dict(certified, certificate={"checker": dict(checker, verified=False)})
		self.assertEqual(medal_of(unverified), "silver")

	def test_certificate_file_missing(self):
		def add(m):
			r = m["instances"][0]["reference-results"][0]
			r["certificate"] = {"file": "missing.cert", "checker": {"name": "Cert", "verified": True}}
		self.edit_model("toy", add)
		self.assertError(self.check(), "certificate missing.cert does not exist")

	def test_presets(self):
		path = os.path.join(self.root, "presets.json")
		preset = {"id": "tool", "name": "Tool", "description": "A tool.", "basis": "Its manual.", "checked": "2026-12-04",
			"model-types": ["dtmc"], "properties": ["P", "E:reach", "MO:pareto", "MO:E:total"], "requires": ["jani"]}
		write_json(path, {"qvbs-schema": "presets/1", "presets": [preset]})
		self.assertEqual(self.check(deep=False).errors, [])
		write_json(path, {"qvbs-schema": "presets/1", "presets": [preset, dict(preset, properties=["P:sometimes", "LTL:x"], requires=["jani", "jani:teleport"])]})
		c = self.check(deep=False)
		self.assertError(c, "duplicate preset id tool")
		self.assertError(c, "unknown property kind P:sometimes")
		self.assertError(c, "unknown property kind LTL:x")
		self.assertError(c, "unknown format or JANI extension jani:teleport")
		write_json(path, {"qvbs-schema": "presets/1", "presets": [dict(preset, requires=["jani", "jani:trigonometric-functions"])]})
		self.assertEqual(self.check(deep=False).errors, [])  # a known extension no file of the set requires
		write_json(path, {"qvbs-schema": "presets/1", "presets": [dict(preset, **{"model-types": ["markov-chain"]})]})
		self.assertError(self.check(deep=False), "schema")

	def test_models_filter(self):
		self.edit_model("toy", lambda m: m["groups"].append("family:nonexistent"))
		mids = [m for m in model_ids(self.root) if m != "toy"]
		self.assertTrue(validate.about_models("models/toy/model.json: unknown group", {"toy"}))
		self.assertFalse(validate.about_models("models/toy/model.json: unknown group", set(mids)))
		self.assertTrue(validate.about_models("groups.json: group x has no members", set(mids)))
		self.assertFalse(validate.about_models("regression/models/r/model.json: x", {"toy"}))
		out = io.StringIO()
		with contextlib.redirect_stdout(out):
			self.assertEqual(validate.main(["--root", self.root, "--models", ",".join(mids)]), 0)  # toy's error is not reported
			self.assertEqual(validate.main(["--root", self.root, "--models", "toy"]), 1)
		self.assertIn("1 errors, 0 warnings of toy", out.getvalue())

	def test_unknown_group(self):
		self.edit_model("toy", lambda m: m["groups"].append("family:nonexistent"))
		self.assertError(self.check(), "unknown group family:nonexistent")

	def test_missing_local_file(self):
		os.remove(os.path.join(self.root, "models", "toy", "toy.0.5.umb"))
		self.assertError(self.check(), "toy.0.5.umb does not exist")

	def test_link_must_be_https(self):
		def f(m):
			m["files"][0]["link"]["url"] = "http://example.org/x.umb"
			m["instances"][0]["files"] = ["http://example.org/x.umb"]
		self.edit_model("explicit-toy", f)
		self.assertError(self.check(), "schema")

	def test_umb_properties_need_property_files(self):
		self.edit_model("explicit-toy", lambda m: m["files"][0].pop("property-files"))
		self.assertError(self.check(), "has no property-files")

	def test_instance_contradicts_file(self):
		self.edit_model("toy", lambda m: m["instances"][1]["files"].append("toy.0.5.umb"))
		self.assertError(self.check(), "contradict the file-parameter-values of toy.0.5.umb")

	def test_unknown_objective(self):
		self.edit_model("toy", lambda m: m["properties"][2]["objectives"].append({"property": "nope"}))
		self.assertError(self.check(), "objective nope")

	def test_deep_checks_jani_properties(self):
		self.edit_model("toy", lambda m: m["files"][0]["properties"].append("goal_vs_steps"))
		self.assertError(self.check(deep=True), "toy.jani does not contain property goal_vs_steps")


	def test_only_reference_runs_are_stored(self):
		run = load_json(os.path.join(os.path.dirname(FIXTURES), "..", "..", "models", "brp", "results", "Storm.exact.16-2.2018-10-17.json"))
		os.makedirs(os.path.join(self.root, "models", "toy", "results"))
		write_json(os.path.join(self.root, "models", "toy", "results", "ToolA.0.5.json"), run)
		self.edit_model("toy", lambda m: m.update(runs=[{"file": "results/ToolA.0.5.json", "instance": "toy.0.5"}]))
		self.assertError(self.check(), "computed no reference result")
		self.edit_model("toy", lambda m: m["instances"][0]["reference-results"][0].update(run="results/ToolA.0.5.json"))
		self.assertEqual(self.check().errors, [])
		self.edit_model("toy", lambda m: m.pop("runs"))
		self.assertError(self.check(), "not listed in runs")

	def test_parametric_and_game_fields(self):
		def edit(m):
			m["parameters"].append({"name": "q", "kind": "symbolic", "type": "real", "description": "Symbolic parameter"})
			m["properties"][0]["query"] = {"kind": "feasibility", "threshold": ">= 0.4", "region": {"q": [0.1, 0.9]}, "graph-preserving": True}
			m["properties"][1]["coalition"] = ["p1"]
			m["instances"][0]["reference-results"][0] = {"property": "goal", "value": {"function": "q/(1+q)"}, "method": "exact",
				"witness": {"q": 0.5}, "tool": {"name": "ToolA"}}
		self.edit_model("toy", edit)
		c = self.check(deep=False)
		self.assertEqual(c.errors, [])
		self.assertFalse(any("parameters not set" in w for w in c.warnings), c.warnings)


	def test_drn_is_an_original_not_a_format(self):
		def as_original(m):
			m["files"][0]["original"] = {"language": "DRN", "files": ["explicit-toy.drn.gz"]}
		self.edit_model("explicit-toy", as_original)
		self.assertError(self.check(deep=False), "file explicit-toy.drn.gz does not exist")
		open(os.path.join(self.root, "models", "explicit-toy", "explicit-toy.drn.gz"), "wb").close()
		self.assertError(self.check(deep=False), "property shapes, texts for UMB files or file sizes are out of date")  # model.json lists the sizes of the model's files
		refresh(self.root)
		self.assertEqual(self.check(deep=False).errors, [])
		self.edit_model("explicit-toy", lambda m: m["files"][0].update(format="drn"))
		self.assertTrue(self.check(deep=False).errors)


class DerivedJaniTest(unittest.TestCase):
	def test_added_reward_variables_do_not_change_the_model_part(self):
		from validate import drop_added_transients
		base = {"variables": [{"name": "x", "type": "int", "initial-value": 0}],
			"automata": [{"name": "a", "locations": [{"name": "l"}], "edges": []}], "properties": []}
		reward = {"name": "r", "type": "real", "transient": True, "initial-value": 0}
		derived = {"variables": base["variables"] + [reward],
			"automata": [{"name": "a", "locations": [{"name": "l", "transient-values": [{"ref": "r", "value": 1}]}], "edges": []}],
			"properties": [{"name": "lra"}], "features": ["state-exit-rewards"]}
		strip = lambda j: {k: v for k, v in j.items() if k not in ("properties", "features")}
		self.assertEqual(strip(drop_added_transients(base, derived)), strip(base))
		# a new state variable does change the model
		changed = dict(derived, variables=derived["variables"] + [{"name": "y", "type": "int", "initial-value": 0}])
		self.assertNotEqual(strip(drop_added_transients(base, changed)), strip(base))


class FileSizeTest(unittest.TestCase):
	def test_published_size_counts_crlf_as_lf_in_text_files(self):
		tmp = tempfile.mkdtemp()
		try:
			cases = {"lf.txt": b"a\nb\n", "crlf.txt": b"a\r\nb\r\n", "bin.umb": b"\x1f\x8b\0\r\n\r\n"}
			for name, data in cases.items():
				with open(os.path.join(tmp, name), "wb") as f:
					f.write(data)
			open(os.path.join(tmp, "model.json"), "w").close()
			self.assertEqual(update_derived.file_sizes(tmp), {"bin.umb": 7, "crlf.txt": 4, "lf.txt": 4})
		finally:
			shutil.rmtree(tmp)


def has_modules(*names):
	import importlib.util
	return all(importlib.util.find_spec(n) for n in names)


@unittest.skipUnless(has_modules("numpy", "scipy"), "needs numpy and scipy (as in the Docker image qvbs-characteristics)")
class CharacteristicsWorkerTest(unittest.TestCase):
	"""Helpers of characteristics_worker.py (stormpy itself only exists in the Docker image)."""

	@classmethod
	def setUpClass(cls):
		import types
		sys.modules.setdefault("stormpy", types.ModuleType("stormpy"))
		import characteristics_worker
		cls.w = characteristics_worker

	def chain(self, rows):
		"""A DTMC from dense rows, with its components, as spectral() and mixing() take them."""
		n = len(rows)
		entries = [(i, j, p) for i, row in enumerate(rows) for j, p in enumerate(row) if p]
		P = self.w.chain_matrix(n, *zip(*entries), None)
		succ = self.w.matrix_successors(P)
		ncomp, _, comp = self.w.strongly_connected_components(succ)
		_, leaves, _ = self.w.component_shapes(succ, comp, ncomp)
		return P, comp, leaves, succ

	def test_relaxation_and_mixing_time(self):
		# Two states, 0 -> 1 with a = 0.2 and 1 -> 0 with b = 0.3: eigenvalues 1 and 1 - a - b = 0.5, so the BSCC
		# relaxation time is 1 / (a + b) = 2, and there are no transient states. The limit is (b, a) / (a + b) = (0.6, 0.4);
		# from state 0 the distance after t steps is 0.4 * 0.5^t, which is at most 1e-6 from t = 19 on.
		P, comp, leaves, succ = self.chain([[0.8, 0.2], [0.3, 0.7]])
		self.assertEqual(self.w.spectral(P, comp, leaves, succ), {"transient-relaxation-time": 1.0, "bscc-relaxation-time": 2.0})
		self.assertEqual(self.w.mixing(P, comp, leaves, succ, [0], 1000, 10), ({"mixing-time": 19}, None))

	def test_transient_states(self):
		# 0 stays with 1/2 and moves to the absorbing state 1 otherwise: transient spectral radius 1/2, so a transient
		# relaxation time of 2; the only bottom SCC is a single state. The distance 0.5^t is at most 1e-6 from t = 20 on.
		P, comp, leaves, succ = self.chain([[0.5, 0.5], [0, 1]])
		self.assertEqual(self.w.spectral(P, comp, leaves, succ), {"transient-relaxation-time": 2.0, "bscc-relaxation-time": 1.0})
		self.assertEqual(self.w.mixing(P, comp, leaves, succ, [0], 1000, 10), ({"mixing-time": 20}, None))

	def test_periodic_chain_has_no_mixing_time(self):
		P, comp, leaves, succ = self.chain([[0, 1], [1, 0]])
		self.assertEqual(self.w.spectral(P, comp, leaves, succ), {"transient-relaxation-time": 1.0, "bscc-relaxation-time": 1.0})  # only roots of unity
		self.assertEqual(self.w.mixing(P, comp, leaves, succ, [0], 1000, 10), ({}, "no mixing time: a periodic bottom SCC is reached"))

	def test_uniformised_ctmc(self):
		# Rates 0 -> 1: 2 and 1 -> 0: 3. Uniformised with q = 3: P = [[1/3, 2/3], [1, 0]], eigenvalues 1 and -2/3, so the
		# relaxation time is 1 / (1 - 2/3) = 3. The self-loop of state 0 makes the chain aperiodic.
		P = self.w.chain_matrix(2, [0, 1], [1, 0], [2.0, 3.0], [2.0, 3.0])
		self.assertEqual(P.toarray().round(12).tolist(), [[round(1 / 3, 12), round(2 / 3, 12)], [1.0, 0.0]])
		succ = self.w.matrix_successors(P)
		self.assertEqual(self.w.bscc_period([0, 1], succ), 1)
		self.assertEqual(self.w.spectral(P, [0, 0], [True], succ), {"transient-relaxation-time": 1.0, "bscc-relaxation-time": 3.0})

	def test_maximal_end_components(self):
		# State 0: a -> 1, b -> 0 (self-loop); state 1: c -> 0, d -> 2; state 2: e -> 2. MECs: {0, 1} with a, b and c,
		# which d leaves, and the absorbing {2}, which nothing leaves.
		choices = ([0, 0, 1, 1, 2], [0, 1, 2, 3, 4, 5], [1, 0, 0, 2, 2])
		mec, allowed = self.w.maximal_end_components(3, *choices, [True] * 5)
		self.assertEqual(mec[0], mec[1])
		self.assertNotEqual(mec[0], mec[2])
		self.assertEqual(allowed.tolist(), [True, True, True, False, True])
		self.assertEqual(sorted(self.w.end_component_summary(mec, allowed, choices[0], 3)), [(1, False), (2, True)])
		# Only choices without reward (here all but c): {0} with its self-loop b, which a leaves, and {2}.
		mec, allowed = self.w.maximal_end_components(3, *choices, [True, True, False, True, True])
		self.assertEqual(sorted(self.w.end_component_summary(mec, allowed, choices[0], 3)), [(1, False), (1, True)])
		self.assertEqual(mec[1], -1)

	def test_decimal_text(self):
		self.assertEqual(self.w.decimal_text("6.750183e-326"), "6.75018e-326")
		self.assertEqual(self.w.decimal_text("1e-400"), "1e-400")

	def test_component_shapes(self):
		# 0 -> 1 <-> 2 -> 3 (absorbing, self-loop), 0 -> 4 -> 4 (self-loop), 4 -> 5 <-> 6 (bottom)
		succ = [[1, 4], [2], [1, 3], [3], [4, 5], [6], [5]]
		ncomp, largest, comp = self.w.strongly_connected_components(succ)
		size, bottom, cyclic = self.w.component_shapes(succ, comp, ncomp)
		shape = sorted((size[c], bottom[c], cyclic[c]) for c in range(ncomp))
		# {0}: transient, acyclic; {3}: bottom with self-loop; {4}: transient with self-loop; {1,2}: transient cycle; {5,6}: bottom
		self.assertEqual(shape, [(1, False, False), (1, False, True), (1, True, True), (2, False, True), (2, True, True)])

	def test_bfs_depth(self):
		self.assertEqual(self.w.bfs_depth([[1, 2], [3], [3], [3]], [0]), 2)
		self.assertEqual(self.w.bfs_depth([[0]], [0]), 0)

	def test_reward_summary(self):
		self.assertEqual(self.w.reward_summary([0, 50, 1000, 50]), {"max": 1000.0, "negative": False, "min": 50.0, "ratio": 20.0})
		self.assertEqual(self.w.reward_summary([0, -2, 1]), {"max": 2.0, "negative": True, "min": 1.0, "ratio": 2.0})
		self.assertEqual(self.w.reward_summary([0, 0]), {"max": 0.0, "negative": False})


class InstanceHelperTest(unittest.TestCase):
	"""Helpers for running tools on instances (qvbs_common.py) that do not need Docker."""

	def setUp(self):
		self.model = load_json(os.path.join(FIXTURES, "models", "toy", "model.json"))

	def test_constants_use_open_parameters_only(self):
		from qvbs_common import constant_string
		inst = {"parameters": {"p": 0.5}}
		self.assertEqual(constant_string(self.model, inst), "p=0.5")
		model = {"parameters": [{"name": "N", "kind": "file"}, {"name": "B", "kind": "open"}]}
		self.assertEqual(constant_string(model, {"parameters": {"N": 3, "B": True}}), "B=true")

	def test_picks_plain_jani_file(self):
		from compute_characteristics import pick_file
		# toy.multi.jani is derived from toy.jani and needs an extension; the UMB file is not JANI.
		self.assertEqual(pick_file(self.model, self.model["instances"][0]), "toy.jani")
		explicit = load_json(os.path.join(FIXTURES, "models", "explicit-toy", "model.json"))
		self.assertIsNone(pick_file(explicit, explicit["instances"][0]))

	def test_local_files_order_and_property(self):
		from qvbs_common import local_files
		inst = self.model["instances"][0]
		self.assertEqual([f["file"] for f in local_files(self.model, inst)], ["toy.jani", "toy.multi.jani", "toy.0.5.umb"])
		self.assertEqual([f["file"] for f in local_files(self.model, inst, ("umb", "jani"), "goal_vs_steps")], ["toy.multi.jani"])

	def test_resource_helpers(self):
		from qvbs_common import core_sets, parse_cpu_list, memory_bytes
		self.assertEqual(parse_cpu_list("0-3,8,10-11"), [0, 1, 2, 3, 8, 10, 11])
		# 3 physical cores with 2 hardware threads each (Linux numbers siblings far apart): whole cores, never shared
		siblings = ["0,3", "1,4", "2,5", "0,3", "1,4", "2,5"]
		self.assertEqual(core_sets(siblings, 1), [[0, 3], [1, 4], [2, 5]])
		self.assertEqual(core_sets(siblings, 2), [[0, 1, 3, 4]])
		self.assertEqual(core_sets(siblings, 4), [])
		self.assertEqual((memory_bytes("12g"), memory_bytes("3500m"), memory_bytes(1024)), (12 * 2 ** 30, 3500 * 2 ** 20, 1024))

	def test_failure_helpers(self):
		import types
		from qvbs_common import own_memory_failure, error_line, measured_text
		# The end of a symbolic run of the server (2026-12-04): Sylvan's table full, after BenchExec's swap warning.
		log = ("Time for model checking: 0.898s.\n\nUsing Sylvan with 1 parallel threads.\n"
			"WARNING:root:System has swapped during benchmarking. Benchmark results are unreliable!\n"
			"BDD Unique table full, 262564960 of 268435456 buckets filled!\n")
		run = types.SimpleNamespace(returncode=1, stdout="", stderr=log)
		self.assertEqual(own_memory_failure(run, "32g"), ("memory", "out of memory (limit 32g): BDD table full"))
		self.assertIsNone(own_memory_failure(types.SimpleNamespace(returncode=0, stdout=log, stderr=""), "32g"))
		self.assertIsNone(own_memory_failure(types.SimpleNamespace(returncode=1, stdout="ERROR: x", stderr=None), "32g"))
		self.assertEqual(error_line(log), "BDD Unique table full, 262564960 of 268435456 buckets filled!")
		self.assertEqual(error_line("Storm 2.0.0\nERROR (Foo.cpp:12): Not supported.\nTime: 1s\n"), "ERROR (Foo.cpp:12): Not supported.")
		self.assertEqual(error_line(""), "")
		measured = {"cputime": 527.7, "walltime": 527.7, "memory": None, "swapped": True}
		self.assertEqual(measured_text(types.SimpleNamespace(measured=measured, stdout=log, stderr="")),
			"CPU 527.7 s, wall 527.7 s, memory not measured, the system swapped")
		timemem = "Performance statistics:\n  * peak memory usage: 2048MB\n  * CPU time: 1.0s\n"
		self.assertEqual(measured_text(types.SimpleNamespace(measured=measured, stdout=timemem, stderr=None)),
			"CPU 527.7 s, wall 527.7 s, 2048 MB (Storm), the system swapped")
		measured.update(memory=512 * 2 ** 20, swapped=False)
		self.assertEqual(measured_text(types.SimpleNamespace(measured=measured, stdout=timemem, stderr="")),
			"CPU 527.7 s, wall 527.7 s, 512 MB")

	def test_known_states(self):
		from qvbs_common import known_states
		self.assertEqual(known_states({"characteristics": [{"states": 10}, {"states": 12}]}), 12)
		self.assertEqual(known_states({"characteristics": [{"states": "∞"}]}), float("inf"))
		self.assertIsNone(known_states({}))

	def test_clock_characteristics(self):
		from compute_characteristics import jani_clock_characteristics
		jani = {"constants": [{"name": "D", "type": "int"}, {"name": "MAX", "type": "int", "value": {"op": "-", "left": 1670, "right": "D"}}],
			"variables": [{"name": "x", "type": "clock"}, {"name": "cd", "type": {"kind": "bounded", "base": "int", "lower-bound": 0, "upper-bound": 4}}],
			"automata": [{"name": "A", "variables": [{"name": "c", "type": "clock"}],
				"locations": [{"name": "l", "time-progress": {"exp": {"op": "≤", "left": "c", "right": "MAX"}}}],
				"edges": [{"location": "l", "guard": {"exp": {"op": "∧", "left": {"op": "≥", "left": 5, "right": "x"},
					"right": {"op": "<", "left": "cd", "right": 99}}}, "destinations": []}]}]}
		with tempfile.TemporaryDirectory() as d:
			path = os.path.join(d, "m.jani")
			write_json(path, jani)
			# Constants and parameters are evaluated; cd < 99 compares no clock.
			self.assertEqual(jani_clock_characteristics(path, {"D": 30}), {"clocks": 2, "max-clock-constant": 1640})
			# A clock compared with an expression over a state variable (as csma-pta's 52 * 2^cd) has no constant.
			jani["automata"][0]["locations"][0]["time-progress"]["exp"]["right"] = {"op": "*", "left": 52,
				"right": {"op": "trc", "exp": {"op": "pow", "left": 2, "right": "cd"}}}
			write_json(path, jani)
			self.assertEqual(jani_clock_characteristics(path, {"D": 30}), {"clocks": 2})
			# So has a comparison of two clocks.
			jani["automata"][0]["locations"][0]["time-progress"]["exp"]["right"] = "x"
			write_json(path, jani)
			self.assertEqual(jani_clock_characteristics(path, {"D": 30}), {"clocks": 2})

	def test_size_means(self):
		from qvbs_common import size_means
		self.assertEqual(size_means({"states": 4, "choices": 6, "branches": 9}), {"mean-choices": 1.5, "mean-branching": 1.5})
		self.assertEqual(size_means({"states": 3, "branches": 7}), {"mean-branching": 2.33333})  # a Markov chain
		self.assertEqual(size_means({"states": "∞"}), {})  # QVBS 1.0 entries without counts

	def test_characteristic_groups_cover_the_schema(self):
		from qvbs_common import CHARACTERISTIC_GROUPS, load_schema
		fields = [f for fs in CHARACTERISTIC_GROUPS.values() for f in fs]
		self.assertEqual(len(fields), len(set(fields)), "a field in two groups")
		schema = set(load_schema("model")["$defs"]["characteristics"]["properties"])
		# provenance only
		self.assertEqual(schema - set(fields), {"tool", "version", "date", "note", "translation"})
		self.assertEqual(set(fields) - schema, set())

	def test_groups_to_compute(self):
		import argparse
		from compute_characteristics import groups_to_compute
		mdp, dtmc = {"formalism": "mdp"}, {"formalism": "dtmc"}
		entry = {"note": "compute_characteristics.py", "states": 100, "max-scc-size": 3, "bfs-depth": 4, "nontrivial-mecs": 1}

		def run(model, entry, only="", missing="", recompute=False, graph_limit=1000, older_than=""):
			args = argparse.Namespace(only=[g for g in only.split(",") if g], missing=[f for f in missing.split(",") if f],
				recompute=recompute, graph_limit=graph_limit, older_than=older_than)
			return groups_to_compute(model, entry, args)

		# --older-than: recompute what is older than the day, so rerunning the same command resumes
		dated = dict(entry, date="2026-12-01")
		self.assertEqual(run(mdp, dated, older_than="2026-12-02"), (True, None))
		self.assertEqual(run(mdp, dated, older_than="2026-12-01"), (False, None))
		self.assertEqual(run(mdp, dated, older_than="2026-12-02", only="graph"), (True, ["graph"]))
		self.assertEqual(run(mdp, None, older_than="2026-12-02"), (True, None))

		self.assertEqual(run(mdp, None), (True, None))  # new instances: in full, by a plain run
		self.assertEqual(run(mdp, None, only="graph"), (False, None))
		self.assertEqual(run(mdp, None, missing="max-scc-size"), (False, None))
		self.assertEqual(run(mdp, entry), (False, None))
		self.assertEqual(run(mdp, entry, recompute=True), (True, None))
		self.assertEqual(run(mdp, entry, only="graph,end-components"), (True, ["graph", "end-components"]))
		self.assertEqual(run(mdp, entry, only="convergence"), (False, []))  # MDPs have no convergence group
		self.assertEqual(run(mdp, entry, only="graph", graph_limit=50), (False, []))
		self.assertEqual(run(dtmc, entry, missing="mixing-time,transient-cycle-states,max-scc-size"), (True, ["graph", "convergence"]))
		self.assertEqual(run(mdp, entry, missing="mixing-time,max-scc-size"), (False, None))
		self.assertEqual(run(mdp, entry, missing="transient-cycle-states", only="graph,end-components"), (True, ["graph", "end-components"]))
		self.assertEqual(run(mdp, entry, missing="mtbdd-nodes"), (True, ["symbolic"]))
		self.assertEqual(run({"formalism": "pomdp"}, entry, missing="mtbdd-nodes"), (False, None))  # only from JANI files

	def test_umb_export_entry(self):
		from compute_characteristics import wants_umb, add_umb_file
		model = {"formalism": "dtmc", "files": [{"file": "m.jani", "format": "jani"}],
			"instances": [{"id": "m.2-3", "parameters": {"N": 2, "K": 3}, "files": ["m.jani"]}]}
		inst = model["instances"][0]
		self.assertTrue(wants_umb(model, inst, "m.jani"))
		self.assertFalse(wants_umb(model, inst, "m.jani.gz"))
		self.assertFalse(wants_umb(dict(model, formalism="ma"), inst, "m.jani"))  # Storm exports a reduced MA
		add_umb_file(model, inst, "m.jani", {"tool": "Storm"})
		self.assertEqual(inst["files"], ["m.jani", "m.2-3.umb"])
		self.assertEqual(model["files"][1], {"file": "m.2-3.umb", "format": "umb", "requires": ["umb"], "properties": [],
			"file-parameter-values": {"N": 2, "K": 3}, "derived-from": "m.jani", "conversion": {"tool": "Storm"}})
		self.assertFalse(wants_umb(model, inst, "m.jani"))  # already has one

	def test_labels_an_umb_file_lacks(self):
		import label_umb
		from unittest import mock
		command = "storm --jani m.jani --exact --buildfull --exportbuild m.1.umb --compression xz"
		model = {"files": [{"file": "m.jani", "format": "jani"}, {"file": "m.1.umb", "format": "umb",
			"conversion": {"command": command, "note": "Exact."}}, {"file": "m.2.umb", "format": "umb", "conversion": {"command": command}}],
			"instances": [{"id": "m.1", "files": ["m.jani", "m.1.umb"]}, {"id": "m.2", "files": ["m.2.umb"]}, {"id": "m.3", "files": ["m.jani"]}]}

		def texts(folder, m, wishes):
			wishes.update({i["id"]: {"labels": {"p_goal": "s=1"}} for i in m["instances"] if i["id"] != "m.2"})
		with mock.patch("umb_properties.umb_texts", texts):
			jobs = label_umb.missing("", model, 60)
		self.assertEqual(list(jobs), ["m.1"])  # m.2 lacks nothing, m.3 has no UMB file
		label_umb.note(model, jobs["m.1"])
		label_umb.note(model, jobs["m.1"])  # labelled again: the note is replaced
		self.assertEqual(model["files"][1]["conversion"]["note"], "Exact. " + label_umb.ADDED % "p_goal")

	def test_merge_characteristics(self):
		from compute_characteristics import merge_characteristics
		old = {"tool": "Storm", "version": "old", "date": "2026-01-01", "note": "x", "states": 10, "nontrivial-mecs": 3,
			"bfs-depth": 2, "max-scc-size": 4, "unknown": 1}
		prov = {"tool": "Storm", "version": "new", "date": "2026-12-02", "note": "x"}
		new = merge_characteristics(old, {"states": 10, "bfs-depth": 5, "spectral-analysis": "note"}, ["graph"], prov)
		# the largest SCC of the old run is dropped (its group is recomputed), the end components kept, unknown fields
		# dropped, fields in the order of CHARACTERISTIC_GROUPS
		self.assertEqual(list(new.items()), list(prov.items()) + [("states", 10), ("bfs-depth", 5), ("nontrivial-mecs", 3)])
		self.assertEqual(merge_characteristics(old, {"states": 11, "bfs-depth": 5}, None, prov),
			dict(prov, states=11, **{"bfs-depth": 5}))


STORM_OUTPUT = """Storm 2.0.0

Time for model construction: 0.024s.

Model type: 	DTMC (sparse)
States: 	677
Transitions: 	867

Model checking property "p1": Pmin=? [F (s = 5)] ...
Result (for initial states): 3/8 (approx. 0.375)
Time for model checking: 0.010s.

Model checking property "p2": Pmin=? [(!"down") U<=12 "fail"] ...
ERROR (model-handling-main-cli.h:230): Property is unsupported by selected engine/settings.


Model checking property "p4": Pmin=? [F (!((srep = 0)) & !(recv))] ...
Result (for initial states): 1/125000 (approx. 8e-06). Exact solution.
Time for model checking: 0.000s.

Model checking property "p5": Pmin=? [F "x"] ...
Result (for initial states): 1
Time for model checking: 0.001s.

Performance statistics:
  * peak memory usage: 73MB
  * CPU time: 0.031s
  * wallclock time: 0.052s
"""


STORM_MULTI_SOUND = """Model checking property "pareto": multi(R{"withvirus"}max=? [LRA], R{"clean"}max=? [LRA]) ...
Result (for initial states): 
Underapproximation of achievable values: Polytope with 3 Halfspaces:
   (         0,          1) * x <= 0.170732
   (  0.205882,          1) * x <= 0.823529
   (         1,          0) * x <= 4

Overapproximation of achievable values: Polytope with 4 Halfspaces:
   (         1,          0) * x <= 4
   (         0,          1) * x <= 0.170732

2 Pareto optimal points found:
   (          4,           0 )
   (3.170731724, 0.170731707 )


Time for model checking: 0.088s.

Model checking property "qual1": multi(R{"withvirus"}max>=(16 / 5) [LRA], R{"clean"}max>=3/20 [LRA]) ...
WARN  (SparseMultiObjectivePreprocessor.cpp:312): Optimization direction of formula R{"withvirus"}max>=(16 / 5) [LRA] ignored as the formula also specifies a threshold.
Result (for initial states): true

Time for model checking: 0.021s.

Model checking property "quant": multi(R{"withvirus"}max=? [LRA], R{"clean"}max>=3/20 [LRA]) ...
Result (for initial states): 3.271428639
Time for model checking: 0.070s.
"""

STORM_MULTI_EXACT = """Model checking property "multi_neg": multi(Pmax=? [F ("finished" & (!"agree"))], R{"steps"}max=? [F "finished"]) ...
Result (for initial states): 
Underapproximation of achievable values: Polytope with 3 Halfspaces:
   (         0,          1) * x <= 75
   (         1,          0) * x <= 13/120

2 Pareto optimal points found:
   (              13/120,                258/5 ) approx.    (0.1083333333,        51.6 )
   (                   0,                   75 ) approx.    (          0,          75 )


Time for model checking: 0.219s.

Model checking property "multi_pos": multi(Pmax>=1 [F "done"], R{"time"}min=? [F "done"]) ...
Result (for initial states): 1305734337235823384456589/9444732965739290427392 (approx. 138.2500005)
Time for model checking: 0.234s.

Model checking property "lra": multi(R{"a"}max=? [LRA], R{"b"}max=? [LRA]) ...
ERROR (SparseNondeterministicInfiniteHorizonHelper.cpp:111): Scheduler generation not supported for the chosen LRA method. Try value-iteration.
ERROR (model-handling-main-cli.h:230): Property is unsupported by selected engine/settings.
"""


class GraphExportTest(unittest.TestCase):
	DRN = """// Exported by storm
@type: MDP
@value_type: rational
@reward_models
cost
@nr_states
3
@model
state 0 [0] init
//[_loc_m=0	& s=0	& !goal	& cost=0]
	action loop [0]
		1 : 1
	action try [1]
		1 : 1/4
		2 : 3/4
state 1 !3 [2]
//[_loc_m=0	& s=1	& !goal	& cost=0]
	action __NOLABEL__ [0]
		0 : 1
state 2 [0] goal
//[_loc_m=0	& s=2	& 	& cost=0]
	action done [0]
		2 : 1
"""

	def test_parse_drn(self):
		import export_graphs
		g = export_graphs.parse_drn(self.DRN)
		self.assertEqual((g["type"], g["rewards"], len(g["states"])), ("mdp", ["cost"], 3))
		s0, s1, s2 = g["states"]
		self.assertEqual((s0["labels"], s0["valuation"]["s"], s0["valuation"]["goal"]), (["init"], "0", "false"))
		self.assertEqual([(c["action"], c["rewards"], c["branches"]) for c in s0["choices"]],
			[("loop", ["0"], [(1, "1")]), ("try", ["1"], [(1, "1/4"), (2, "3/4")])])
		self.assertEqual((s1["exit-rate"], s1["rewards"], s1["choices"][0]["action"]), ("3", ["2"], None))
		# Storm writes a true transient Boolean as an empty item; the drawing shows only non-transient variables anyway.
		self.assertEqual((s2["labels"], s2["valuation"]), (["goal"], {"_loc_m": "0", "s": "2", "cost": "0"}))

	def test_dot_source_and_labels(self):
		import export_graphs
		g = export_graphs.parse_drn(self.DRN)
		jani = {"variables": [{"name": "goal", "type": "bool", "transient": True}],
			"automata": [{"name": "m", "locations": [{"name": "l"}], "variables": [{"name": "s", "type": "int"}]}],
			"properties": [{"name": "p", "expression": {"op": "filter", "values": {"op": "Pmax", "exp": {"op": "F", "exp": "goal"}}, "states": {"op": "initial"}}}]}
		names, locations = export_graphs.jani_variables(jani)
		self.assertEqual((names, locations), (["s"], {}))  # transient variables and single locations are left out
		dot = export_graphs.dot_source(g, "mdp", names, locations)
		self.assertIn('s0 [label="s=0"]', dot)
		self.assertIn('s1 [label="s=1\\ncost 2"]', dot)  # a state reward
		self.assertIn('s0 -> c0_1 [label="try (cost 1)" arrowhead=none]', dot)  # an action with two successors: a point
		self.assertIn('c0_1 -> s2 [label="3/4"]', dot)
		self.assertIn('s0 -> s1 [label="loop"]', dot)  # with one successor: an edge
		self.assertEqual(export_graphs.property_labels(jani, ["p"], {"goal", "init"}), {"p": ["goal"]})

class ReferencesTest(unittest.TestCase):
	"""compute_references.py: reading Storm's output, naming runs and adding results."""

	def test_storm_value(self):
		import compute_references as cr
		self.assertEqual(cr.storm_value("3/8 (approx. 0.375)", True), {"num": "3", "den": "8", "approx": 0.375})
		self.assertEqual(cr.storm_value("4/2", True), 2)
		self.assertEqual(cr.storm_value("true", True), True)
		self.assertEqual(cr.storm_value("inf", True), "∞")
		self.assertEqual(cr.storm_value("0.0008058411396", False), 0.0008058411396)
		with self.assertRaises(ValueError):
			cr.storm_value("0.5", True)  # not exact
		with self.assertRaises(ValueError):
			cr.storm_value("[0.1, 0.2] (range)", False)  # several initial states

	def test_short_values(self):
		import compute_references as cr
		self.assertEqual(cr.short({"num": "3", "den": "8", "approx": 0.375}), "0.375 (exact)")
		self.assertEqual(cr.short({"num": "-1", "den": "40", "approx": -0.025}), "-0.025 (exact)")
		# not a short decimal: the fraction and an approximation, not "12.34375 (exact)"
		self.assertEqual(cr.short({"num": "43039994950", "den": "3486784401", "approx": 12.34375}), "43039994950/3486784401 ≈12.34375")
		self.assertEqual(cr.short({"num": "1", "den": "3", "approx": 1 / 3}), "1/3 ≈0.3333333333")
		self.assertEqual(cr.short({"num": "1", "den": str(3 ** 70), "approx": 3 ** -70}), "≈3.994957557e-34 (exact rational)")
		self.assertEqual(cr.short(0.5), "0.5")

	def test_cpu_name(self):
		import compute_references as cr
		self.assertEqual(cr.cpu_name(" 13th Gen Intel(R) Core(TM) i7-13700H"), "Intel Core i7-13700H")
		self.assertEqual(cr.cpu_name(" Intel(R) Core(TM) i7-4790 CPU @ 3.60GHz"), "Intel Core i7-4790")
		self.assertEqual(cr.cpu_name(" AMD Ryzen 9 7950X3D 16-Core Processor"), "AMD Ryzen 9 7950X3D")
		self.assertEqual(cr.cpu_name(" 11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz"), "Intel Core i5-1135G7")

	def test_parse_storm(self):
		import compute_references as cr
		out = cr.parse_storm(STORM_OUTPUT, True)
		self.assertEqual((out["version"], out["states"], out["transitions"], out["choices"]), ("2.0.0", 677, 867, None))
		self.assertEqual((out["build-time"], out["walltime"], out["memory"]), (0.024, 0.052, 73 * 2 ** 20))
		self.assertEqual(out["results"]["p1"], {"value": {"num": "3", "den": "8", "approx": 0.375}, "time": 0.01})
		self.assertEqual(out["results"]["p2"], {"error": "Property is unsupported by selected engine/settings."})
		self.assertEqual(out["results"]["p4"]["value"]["den"], "125000")
		self.assertEqual(out["results"]["p5"]["value"], 1)

	def test_parse_storm_multi_objective(self):
		import compute_references as cr
		out = cr.parse_storm(STORM_MULTI_SOUND, False)["results"]
		self.assertEqual(out["pareto"], {"value": {"points": [[4.0, 0.0], [3.170731724, 0.170731707]]}, "time": 0.088})
		self.assertEqual(out["qual1"]["value"], True)
		self.assertEqual(out["quant"]["value"], 3.271428639)
		out = cr.parse_storm(STORM_MULTI_EXACT, True)["results"]
		self.assertEqual(out["multi_neg"]["value"], {"points": [[13 / 120, 51.6], [0.0, 75.0]]})
		self.assertEqual(out["multi_pos"]["value"]["den"], "9444732965739290427392")
		self.assertIn("Scheduler generation not supported", out["lra"]["error"])
		with self.assertRaises(ValueError):
			cr.pareto_points("1 Pareto optimal points found:\n   (0.5, 1)\n", True)  # not exact

	def test_failures_retried_with_larger_limits(self):
		import argparse
		import compute_references as cr
		args = argparse.Namespace(timeout=3600, memory="32g", older_than=None, retry_failed=False, instance_set=set(),
			variant="exact")
		inst = {"id": "m.1", "reference-results": []}
		def failed(error, timeout=5, memory="32g"):
			return {"exact": {"m.1:p": {"error": error, "timeout": timeout, "memory": memory, "date": "2026-12-03"}}}
		self.assertTrue(cr.wanted({}, inst, "p", args, failed("timeout after 5 s CPU time")))
		self.assertFalse(cr.wanted({}, inst, "p", args, failed("timeout after 3600 s CPU time", timeout=3600)))
		self.assertTrue(cr.wanted({}, inst, "p", args, failed("out of memory (limit 16g)", memory="16g")))
		self.assertTrue(cr.wanted({}, inst, "p", args, failed("out of memory (limit 16g): BDD table full", memory="16g")))
		self.assertFalse(cr.wanted({}, inst, "p", args, failed("out of memory (limit 32g): BDD table full")))
		self.assertFalse(cr.wanted({}, inst, "p", args, failed("Property is unsupported by selected engine/settings.")))
		self.assertTrue(cr.wanted({}, inst, "p", args, {"sound": failed("x")["exact"]}))  # other variant
		inst["reference-results"] = [{"property": "p", "value": 1, "method": "exact"}]
		self.assertFalse(cr.wanted({}, inst, "p", args, {}))  # already Gold

	def test_run_name(self):
		import compute_references as cr
		model = {"id": "no-such-model", "files": [{"file": "m.jani"}, {"file": "m.multi.jani", "derived-from": "m.jani"}]}
		inst = {"id": "no-such-model.16-2"}
		self.assertEqual(cr.run_name(model, inst, "m.jani", "exact", ["p1"], "2026-12-03"), "Storm.exact.16-2.p1.2026-12-03")
		self.assertEqual(cr.run_name(model, inst, "m.multi.jani", "sound", ["num_v/2"], "2026-12-03"),
			"Storm.sound.multi.16-2.num_v_2.2026-12-03")

	def test_one_run_per_property(self):
		import compute_references as cr
		model = {"id": "m", "formalism": "dtmc", "parameters": [], "files": [{"file": "m.jani", "format": "jani", "requires": ["jani"],
			"properties": ["p1", "p2", "mo"]}], "properties": [{"name": "p1", "type": "prob-reach"},
			{"name": "p2", "type": "prob-reach"}, {"name": "mo", "type": "multi-objective"}],
			"instances": [{"id": "m.1", "parameters": {}, "files": ["m.jani"], "reference-results": []}]}
		args = cr.argparse.Namespace(instance_set=set(), property_set=set(), max_states=1e8, older_than=None,
			retry_failed=False, variant="exact", timeout=60, memory="1g")
		self.assertEqual([(j[1], j[2]) for j in cr.jobs_of(model, args, {})], [("m.jani", ["p1"]), ("m.jani", ["p2"]),
			("m.jani", ["mo"])])

	def test_symbolic(self):
		import compute_references as cr
		model = {"id": "m", "formalism": "mdp", "parameters": [], "files": [{"file": "m.jani", "format": "jani",
			"requires": ["jani"], "properties": ["p", "mo"]}], "properties": [{"name": "p", "type": "prob-reach"},
			{"name": "mo", "type": "multi-objective"}], "instances": [{"id": "m.1", "parameters": {}, "files": ["m.jani"],
			"characteristics": [{"states": 10 ** 14}], "reference-results": []}]}
		# no state limit by default, no multi-objective properties, failures of explicit runs do not count
		args = cr.argparse.Namespace(instance_set=set(), property_set=set(), max_states=None, older_than=None,
			retry_failed=False, variant="exact-dd", timeout=60, memory="32g", benchexec=True, cores=2)
		failed = {"exact": {"m.1:p": {"error": "out of memory (limit 32g)", "timeout": 60, "memory": "32g", "date": "2026-12-03"}}}
		self.assertEqual([j[2] for j in cr.jobs_of(model, args, failed)], [["p"]])
		args.max_states = 1e8
		self.assertEqual(cr.jobs_of(model, args, {}), [])
		model["formalism"] = "ctmc"  # not supported by the dd engine
		args.max_states = None
		self.assertEqual(cr.jobs_of(model, args, {}), [])
		self.assertEqual(cr.storm_options(args, False), ["--engine", "dd", "--ddlib", "sylvan", "--exact",
			"--sylvan:maxmem", "24576", "--sylvan:threads", "2", "--timemem"])
		# Gold like explicit exact runs, recorded as tool variant ["exact", "dd"]
		inst = model["instances"][0]
		cr.add_results({"instances": [inst], "runs": []}, inst, "r.json", "exact-dd", "2026-12-04", "storm ...", "2.0.0",
			{"p": {"num": "1025", "den": "2048", "approx": 1025 / 2048}})
		self.assertEqual((inst["reference-results"][0]["method"], inst["reference-results"][0]["tool"]["variant"]),
			("exact", ["exact", "dd"]))
		self.assertEqual(cr.run_name(model, inst, "m.jani", "exact-dd", ["p"], "2026-12-04"), "Storm.exact-dd.1.p.2026-12-04")
		# Properties the variant cannot check and files Storm cannot read are not run
		model = {"id": "m", "formalism": "mdp", "parameters": [], "files": [
			{"file": "m.jani", "format": "jani", "requires": ["jani", "jani:nondet-selection"], "properties": ["p", "rb", "tb"]},
			{"file": "m.plain.jani", "format": "jani", "requires": ["jani"], "derived-from": "m.jani", "properties": ["p", "rb", "mo"]}],
			"properties": [{"name": "p", "type": "prob-reach"}, {"name": "rb", "type": "prob-reach-reward-bounded"},
			{"name": "tb", "type": "prob-reach-time-bounded"}, {"name": "mo", "type": "multi-objective"}], "instances": [{"id": "m.1", "parameters": {},
			"files": ["m.jani", "m.plain.jani"], "reference-results": []}]}
		self.assertEqual([(j[1], j[2]) for j in cr.jobs_of(model, args, {})], [("m.plain.jani", ["p"])])
		args.variant = "exact"
		self.assertEqual([(j[1], j[2]) for j in cr.jobs_of(model, args, {})], [("m.plain.jani", ["p"]), ("m.plain.jani", ["rb"]), ("m.plain.jani", ["mo"])])
		model["formalism"] = "ctmc"
		model["files"][1]["properties"].append("tb")
		self.assertEqual([j[2] for j in cr.jobs_of(model, args, {})], [["p"], ["rb"], ["mo"]])  # no time bounds with --exact
		args.variant = "sound"
		self.assertEqual([j[2] for j in cr.jobs_of(model, args, {})], [["p"], ["rb"], ["tb"], ["mo"]])
		args.multi_objective, args.variant = True, "exact"  # --multi-objective: only those
		self.assertEqual([j[2] for j in cr.jobs_of(model, args, {})], [["mo"]])
		# --symbolic and --sound exclude each other
		with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
			cr.main(["--symbolic", "--sound", "--dry-run"])

	def test_add_results(self):
		import compute_references as cr
		old_run = "results/Storm.exact.1.2026-12-01.json"
		third = {"property": "p1", "value": {"num": "1", "den": "3", "approx": 1 / 3}, "method": "exact",
			"run": "results/old.json", "date": "2019-01-01"}
		inst = {"id": "m.1", "reference-results": [third,
			{"property": "p2", "value": 0.5, "method": "exact", "note": cr.MARKER, "run": old_run, "date": "2026-12-01"},
			{"property": "p3", "value": 0.25, "method": "interval-float", "precision": {"absolute": 1e-6}},
			{"property": "p4", "value": 0.75, "method": "exact", "run": "results/old.json"}]}
		model = {"instances": [inst], "runs": [{"file": old_run, "instance": "m.1"}, {"file": "results/old.json", "instance": "m.1"}]}
		values = {"p1": {"num": "1", "den": "3", "approx": 1 / 3}, "p2": {"num": "1", "den": "2", "approx": 0.5},
			"p3": {"num": "1", "den": "2", "approx": 0.5}}
		found, unused = cr.add_results(model, inst, "new.json", "exact", "2026-12-03", "storm ...", "2.0.0", values)
		self.assertEqual(len(found), 1)  # p3: 0.5 against 0.25; p1 and p2 agree
		self.assertIn("p3", found[0])
		self.assertEqual(unused, [old_run])  # old.json still holds p4
		self.assertEqual([r["file"] for r in model["runs"]], ["results/old.json", "results/new.json"])
		# one result per property, in the earlier order; the new ones replace the older or worse ones
		self.assertEqual([r["property"] for r in inst["reference-results"]], ["p1", "p2", "p3", "p4"])
		self.assertTrue(all(r["run"] == "results/new.json" for r in inst["reference-results"][:3]))
		# a sound value agrees with an exact one within its precision
		self.assertTrue(cr.agree({"value": 0.3333336, "precision": cr.SOUND_PRECISION}, third))
		# a worse value is not kept, and its run is not needed
		found, unused = cr.add_results(model, inst, "sound.json", "sound", "2026-12-04", "storm ...", "2.0.0", {"p4": 0.7500001})
		self.assertEqual((found, unused), ([], ["results/sound.json"]))
		self.assertEqual(inst["reference-results"][3]["value"], 0.75)
		self.assertEqual([r["file"] for r in model["runs"]], ["results/old.json", "results/new.json"])
		# a sound number is stored as the interval its precision guarantees, within [0, 1] for probabilities
		model["properties"] = [{"name": "p5", "type": "prob-reach"}, {"name": "p6", "type": "exp-reward"}]
		cr.add_results(model, inst, "sound.json", "sound", "2026-12-04", "storm ...", "2.0.0", {"p5": 0.9999995, "p6": 137})
		p5, p6 = inst["reference-results"][4:]
		self.assertEqual((p5["value"], "precision" in p5), ({"lower": 0.9999985, "upper": 1.0}, False))
		self.assertEqual(p6["value"], {"lower": 136.999999, "upper": 137.000001})

	def test_sound_interval(self):
		from qvbs_common import sound_interval, is_probability
		self.assertEqual(sound_interval(0.09123940783, {"absolute": 1e-6}), {"lower": 0.09123840783, "upper": 0.09124040783})
		self.assertEqual(sound_interval(5e-7, {"absolute": 1e-6}, True), {"lower": 0.0, "upper": 1.5e-6})
		for value in (True, "∞", {"points": [[1, 2]]}):
			self.assertIsNone(sound_interval(value, {"absolute": 1e-6}))
		self.assertIsNone(sound_interval(0.5, {"relative": 1e-6}))
		self.assertIsNone(sound_interval(0.5, None))
		self.assertEqual([is_probability(t) for t in ("prob-reach", "steady-state-prob", "steady-state-reward", "exp-time")],
			[True, True, False, False])

	def test_add_multi_objective_results(self):
		import compute_references as cr
		silver = {"property": "front", "value": {"points": [[1, 48.0000004]]}, "method": "interval-float",
			"precision": {"absolute": 1e-6}, "run": "results/fm.json"}
		inst = {"id": "m.1", "reference-results": [silver,
			{"property": "num", "value": 138.250001, "method": "interval-float", "precision": {"absolute": 1e-6}}]}
		model = {"properties": [{"name": "front", "type": "multi-objective", "objectives": [{"direction": "max"},
			{"direction": "min"}]}, {"name": "num", "type": "multi-objective"}, {"name": "ach", "type": "multi-objective"}],
			"instances": [inst], "runs": []}
		values = {"front": {"points": [[1.0, 48.0]]}, "num": {"num": "553", "den": "4", "approx": 138.25}, "ach": True}
		found, unused = cr.add_results(model, inst, "new.json", "exact", "2026-12-03", "storm ...", "2.0.0", values)
		self.assertEqual((found, unused), ([], ["results/fm.json"]))
		results = {r["property"]: r for r in inst["reference-results"]}
		# exact arithmetic, but numbers and fronts only up to the precision; achievability is exact
		self.assertEqual([(results[p]["method"], results[p].get("precision")) for p in ("front", "num", "ach")],
			[("exact", {"absolute": 1e-6}), ("exact", {"absolute": 1e-6}), ("exact", None)])
		# a front that misses a corner by more than the precisions is reported
		found, _ = cr.add_results(model, inst, "sound.json", "sound", "2026-12-04", "storm ...", "2.0.0",
			{"front": {"points": [[1.0, 48.1]]}})
		self.assertEqual(len(found), 1)
		self.assertIn("a front of 1 points", found[0])


class ReachcertImportTest(unittest.TestCase):
	STORM = """Command:	$REACH_CERT/bin/storm --prism $REACH_CERT/qcomp/benchmarks/mdp/toy/toy.prism --prop $REACH_CERT/qcomp/benchmarks/mdp/toy/toy.props goal --constants N=2 --certificate --exact --cert:method ex-pi --cert:topological --timemem
Repitition:	1
Output:
Storm 1.9.0

Date: Wed Oct  9 09:53:18 2024
Result (for initial states): Certified reachability probability: [5/128, 5/128] (approx. [0.0390625, 0.0390625])
"""

	def logs(self, verdict):
		return {"Storm.exprt-topoexpi.toy.2.goal.run1.log": self.STORM,
			"cert.topoexpi.toy.2.goal.run1.log": "Command:\t$REACH_CERT/bin/Cert a.cem a.txt\nWallclock time:\t0.5\nOutput:\n%s\n" % verdict}

	def test_certified(self):
		from import_reachcert import certified, short_command
		c = certified(self.logs("Certificate valid!"), "toy.2.goal", "topoexpi")
		self.assertEqual((c["lower"], c["upper"], c["date"], c["version"], c["checked"]), ("5/128", "5/128", "2024-10-09", "1.9.0", 0.5))
		self.assertTrue(short_command(c["command"]).startswith("storm --prism toy.prism --prop toy.props goal --constants N=2"))
		self.assertIsNone(certified(self.logs("Certificate invalid!Value Vector not (co-)inductive"), "toy.2.goal", "topoexpi"))
		self.assertIsNone(certified(self.logs(""), "toy.2.goal", "topoexpi"))  # killed: no verdict

	def test_values(self):
		from import_reachcert import reference_value, contradicts, canonical
		self.assertEqual(reference_value("5/128", "5/128"), {"num": "5", "den": "128", "approx": 0.0390625})
		self.assertEqual(reference_value("75", "75"), 75)
		self.assertEqual(reference_value("inf", "inf"), "∞")
		self.assertIsNone(reference_value("1", "inf"))
		v = reference_value("1/3", "2/3")  # rounded outward
		self.assertLessEqual(v["lower"], 1 / 3)
		self.assertGreaterEqual(v["upper"], 2 / 3)
		self.assertFalse(contradicts("5/128", "5/128", {"num": "10", "den": "256", "approx": 0.0390625}))
		self.assertTrue(contradicts("5/128", "5/128", {"num": "1", "den": "2", "approx": 0.5}))
		self.assertFalse(contradicts("1/3", "2/3", 0.5))
		self.assertTrue(contradicts("1/3", "2/3", {"lower": 0.7, "upper": 0.8}))
		self.assertTrue(contradicts("1", "1", "∞"))
		self.assertEqual(canonical("intercept-mdp.20-0.0"), "intercept-mdp.20-0")
		self.assertEqual(canonical("wlan.2-0"), "wlan.2-0")


def _filter(values):
	return {"op": "filter", "fun": "values", "states": {"op": "initial"}, "values": values}


class UmbPropertiesTest(unittest.TestCase):
	"""umb_properties.py: JANI and PRISM properties as PRISM text over the labels and rewards of a UMB file."""
	SIG = {"labels": {"goal", "bad", "deadlock"}, "rewards": {"cost": {"choices"}, "waiting": {"states"}, "both": {"states", "choices"}}, "single-initial": True}

	def text(self, values, formalism="mdp", sig=None, fun="max"):
		printer = umb_properties.Printer(sig or self.SIG, formalism, {"B"}, {"K": 3})
		return printer.property({"op": "filter", "fun": fun, "states": {"op": "initial"}, "values": values})

	def needs(self, values, message, formalism="mdp"):
		with self.assertRaises(umb_properties.NoText) as c:
			self.text(values, formalism)
		self.assertIn(message, str(c.exception))

	def test_probabilities(self):
		until = {"op": "U", "left": {"op": "¬", "exp": "bad"}, "right": "goal"}
		self.assertEqual(self.text({"op": "Pmax", "exp": until}), 'Pmax=? [ !"bad" U "goal" ]')
		self.assertEqual(self.text({"op": "Pmax", "exp": until}, "dtmc"), 'P=? [ !"bad" U "goal" ]')
		both = {"op": "F", "exp": {"op": "∧", "left": "goal", "right": {"op": "¬", "exp": "bad"}}}
		self.assertEqual(self.text({"op": "Pmin", "exp": both}), 'Pmin=? [ F ("goal" & !"bad") ]')
		self.needs({"op": "Pmax", "exp": {"op": "F", "exp": {"op": "=", "left": "s", "right": 2}}}, "a label for a condition on variables")
		self.needs({"op": "Pmax", "exp": {"op": "F", "exp": "done"}}, "a label for done")

	def test_thresholds(self):
		reach = {"op": "F", "exp": "goal"}
		# all schedulers: P>=1 is about the minimum, P<=0 about the maximum
		self.assertEqual(self.text({"op": "=", "left": {"op": "Pmin", "exp": reach}, "right": 1}, fun="∀"), 'P>=1 [ F "goal" ]')
		self.assertEqual(self.text({"op": "≥", "left": 0.5, "right": {"op": "Pmax", "exp": reach}}, fun="∀"), 'P<=0.5 [ F "goal" ]')
		self.needs({"op": "≥", "left": {"op": "Pmax", "exp": reach}, "right": 0.5}, "some scheduler")

	def test_bounds(self):
		def bounded(b):
			return self.text({"op": "Pmax", "exp": dict({"op": "F", "exp": "goal"}, **b)})
		self.assertEqual(bounded({"step-bounds": {"upper": "B"}}), 'Pmax=? [ F<=B "goal" ]')
		self.assertEqual(bounded({"step-bounds": {"upper": "K", "upper-exclusive": True}}), 'Pmax=? [ F<3 "goal" ]')  # a constant of the file
		self.assertEqual(bounded({"reward-bounds": [{"exp": "cost", "accumulate": ["steps"], "bounds": {"upper": {"op": "*", "left": "B", "right": 2}}}]}),
			'Pmax=? [ F{"cost"}<=(B*2) "goal" ]')
		with self.assertRaises(umb_properties.NoText):
			bounded({"step-bounds": {"upper": "unknown"}})

	def test_rewards_count_where_the_property_counts_them(self):
		def reach(r, accumulate):
			return {"op": "Emin", "exp": r, "accumulate": accumulate, "reach": "goal"}
		self.assertEqual(self.text(reach("cost", ["steps"])), 'R{"cost"}min=? [ F "goal" ]')
		self.assertEqual(self.text(reach("both", ["steps", "exit"])), 'R{"both"}min=? [ F "goal" ]')
		self.assertEqual(self.text(reach(1, ["steps"])), 'Tmin=? [ F "goal" ]')
		self.needs(reach("both", ["steps"]), "counted on steps only")
		self.needs(reach("cost", ["exit"]), "counted on states only")
		self.needs(reach("missing", ["steps"]), "a reward for missing")
		self.needs(reach(1, ["time"]), "a reward for the time", "pta")

	def test_time_of_a_pta_is_a_reward_of_its_digital_clocks_mdp(self):
		sig = dict(self.SIG, rewards={"global_time_reward": {"choices"}})
		within = {"op": "Pmax", "exp": {"op": "F", "exp": "goal", "time-bounds": {"upper": "B"}}}
		self.assertEqual(self.text(within, "pta", sig), 'Pmax=? [ F{"global_time_reward"}<=B "goal" ]')
		self.assertEqual(self.text({"op": "Emin", "exp": 1, "accumulate": ["time"], "reach": "goal"}, "pta", sig), 'R{"global_time_reward"}min=? [ F "goal" ]')
		within["exp"]["time-bounds"]["upper-exclusive"] = True  # digital clocks do not preserve strict bounds
		with self.assertRaises(umb_properties.NoText):
			self.text(within, "pta", sig)

	def test_reward_bound_on_expected_reward(self):
		e = {"op": "Emin", "exp": "cost", "accumulate": ["steps"], "reward-instants": [{"exp": "cost", "accumulate": ["steps"], "instant": "B"}]}
		self.assertEqual(self.text(e), 'R{"cost"}min=? [ C{"cost"}<=B ]')

	def test_own_labels_and_rewards(self):
		at = lambda k: {"op": "=", "left": "s", "right": k}
		within = lambda left, right: {"op": "Pmax", "exp": {"op": "U", "left": left, "right": right}}
		multi = {"op": "Multi", "properties": [{"exp": within("goal", at(1))}, {"exp": within(at(3), at(2))}, {"exp": {"op": "Emin", "exp": "both", "accumulate": ["steps"], "reach": at(1)}},
			{"exp": {"op": "Emin", "exp": {"op": "/", "left": "cost", "right": "B"}, "accumulate": ["steps"], "reach": at(1)}}]}
		wishes = {}
		text = umb_properties.Printer(self.SIG, "mdp", {"B"}, {}, "p", wishes).property(multi)
		self.assertEqual(text, 'multi(Pmax=? [ "goal" U "p_goal" ], Pmax=? [ !"p_avoid" U "p_goal2" ], R{"both"}min=? [ F "p_goal" ], R{"p_reward"}min=? [ F "p_goal" ])')
		self.assertEqual(wishes["labels"], {"p_goal": at(1), "p_goal2": at(2), "p_avoid": {"op": "¬", "exp": at(3)}})
		self.assertEqual({k: r["counts"] for k, r in wishes["rewards"].items()}, {"both": "choices", "p_reward": "choices"})
		# with these in the file, the text is the same without wishes
		full = dict(self.SIG, labels=self.SIG["labels"] | set(wishes["labels"]), rewards=dict(self.SIG["rewards"], both={"choices"}, p_reward={"choices"}))
		self.assertEqual(umb_properties.Printer(full, "mdp", {"B"}, {}, "p").property(multi), text)

	def test_conditions_of_a_prism_file(self):
		for condition in ("v>5", "v > 5", "(v > 5)"):
			self.assertEqual(umb_properties.condition_name(condition), "v_gt_5")
		tmp = tempfile.mkdtemp()
		try:
			path = os.path.join(tmp, "m.props")
			with open(path, "w") as f:
				f.write('"p": <<v>> Pmax=? [ F<=N ("goal"&v>5 | dl) ];')
			sig = {"labels": {"goal", "v_gt_5", "dl"}, "rewards": {}}
			self.assertEqual(umb_properties.props_texts(path, {"parameters": [{"name": "N"}], "properties": [{"name": "p"}]}, sig)["p"],
				'<<v>> Pmax=? [ F<=N ("goal"&"v_gt_5" | "dl") ]')
		finally:
			shutil.rmtree(tmp)

	def test_labels_for_the_conditions_of_a_prism_file(self):
		import label_umb
		tmp = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, tmp)
		model, props = os.path.join(tmp, "m.prism"), os.path.join(tmp, "m.props")
		with open(model, "w") as f:
			f.write("smg\nconst int K;\nmodule m\n v : [0..9]; b : bool; // w : bool\nendmodule\nformula dl = v=3;")
		with open(props, "w") as f:
			f.write('"p": Pmax=? [ F ("goal"&v>5 | dl) ];\n"k": Pmax=? [ !b U v=K ];\n"sum": Pmax=? [ F v+1>5 ];\n"typo": Pmax=? [ F w>5 ];\n"number": Pmax=? [ F v ];')
		wished, names = {}, ("p", "k", "sum", "typo", "number")
		texts = umb_properties.props_texts(props, {"parameters": [], "properties": [{"name": n} for n in names]}, {"labels": {"goal"}, "rewards": {}},
			wished, umb_properties.prism_conditions([model]))
		self.assertEqual({n: t for n, t in texts.items() if isinstance(t, str)}, {"p": 'Pmax=? [ F ("goal"&"v_gt_5" | "dl") ]', "k": 'Pmax=? [ !"b" U "v_is_K" ]'})
		self.assertEqual({k: "".join(v.split()) for k, v in wished["labels"].items()}, {"v_gt_5": "v>5", "dl": "dl", "b": "b", "v_is_K": "v=K"})
		self.assertTrue(label_umb.with_prism_labels("smg", {"v_gt_5": "v>5"}).endswith('\nlabel "v_gt_5" = v>5;\n'))

	def test_labels_are_transient_variables(self):
		import label_umb
		always = lambda ref, value: [{"ref": ref, "value": value}]
		jani = {"variables": [{"name": "s"}, {"name": "done", "type": "bool", "transient": True}], "properties": [1],
			"automata": [{"locations": [{"name": "l", "transient-values": always("done", {"op": "=", "left": "s", "right": 1})}]}]}
		new = label_umb.with_labels(jani, {"p_goal": {"op": "¬", "exp": "done"}})
		self.assertEqual(new["variables"][-1], {"name": "p_goal", "type": "bool", "transient": True, "initial-value": False})
		# a transient variable cannot refer to another one, so its value is filled in
		self.assertEqual(new["automata"][0]["locations"][0]["transient-values"][-1], {"ref": "p_goal", "value": {"op": "¬", "exp": {"op": "=", "left": "s", "right": 1}}})
		self.assertEqual(len(jani["variables"]), 2)
		self.assertRaises(ValueError, label_umb.with_labels, jani, {"done": True})
		index = {"transition-system": {}}
		label_umb.compared((index, {"a": 1}), (index, {"a": 1, "b": 2}))
		self.assertRaises(ValueError, label_umb.compared, (index, {"a": 1}), (index, {"a": 2}))

	def test_multi_objective(self):
		reach, cost = {"op": "Pmax", "exp": {"op": "F", "exp": "goal"}}, {"op": "Emin", "exp": "cost", "accumulate": ["steps"], "reach": "goal"}
		multi = lambda *q: {"op": "Multi", "type": "tradeoff", "properties": [{"exp": x} for x in q]}
		self.assertEqual(self.text(multi(reach, cost)), 'multi(Pmax=? [ F "goal" ], R{"cost"}min=? [ F "goal" ])')
		# PRISM wants the optimised objective first
		self.assertEqual(self.text(multi({"op": "≥", "left": reach, "right": 0.9}, cost)), 'multi(R{"cost"}min=? [ F "goal" ], P>=0.9 [ F "goal" ])')

	def test_model(self):
		tmp = tempfile.mkdtemp()
		try:
			index = {"annotations": {"aps": {"goal": {"alias": "goal", "applies-to": ["states"]}}}, "transition-system": {"#initial-states": 1}}
			for name in ("m.1.umb", "m.2.umb"):
				with tarfile.open(os.path.join(tmp, name), "w:xz") as t:
					data = json.dumps(index).encode()
					entry = tarfile.TarInfo("index.json")
					entry.size = len(data)
					t.addfile(entry, io.BytesIO(data))
			with open(os.path.join(tmp, "m.props"), "w") as f:
				f.write('// comment\n"p": <<one>> Pmax=? [F<=N "goal"];\n"q": Pmax=? [ F x=1 ];')
			files = [{"file": "m.%d.umb" % k, "format": "umb", "property-files": [{"file": "m.props", "language": "prism"}]} for k in (1, 2)]
			m = {"formalism": "tsg", "parameters": [{"name": "N"}], "properties": [{"name": "p"}, {"name": "q"}], "files": files,
				"instances": [{"id": "m.%d" % k, "files": ["m.%d.umb" % k]} for k in (1, 2)]}
			texts = umb_properties.umb_texts(tmp, m)
			self.assertEqual(texts["p"], '<<one>> Pmax=? [ F<=N "goal" ]')
			self.assertIsInstance(texts["q"], umb_properties.NoText)
			with open(os.path.join(tmp, "m.2.umb"), "w") as f:
				f.write("not a UMB file")
			self.assertEqual(umb_properties.umb_texts(tmp, m)["p"], {"m.1": '<<one>> Pmax=? [ F<=N "goal" ]'})
			self.assertEqual(umb_properties.umb_texts(tmp, dict(m, files=[])), {})
		finally:
			shutil.rmtree(tmp)


class PropertyShapeTest(unittest.TestCase):
	shape = staticmethod(property_shapes.jani_shape)

	def test_probabilities(self):
		until = {"op": "U", "left": True, "right": "goal"}
		self.assertEqual(self.shape(_filter({"op": "Pmax", "exp": until}), "mdp"), {"measure": "probability", "opt": "max", "query": "value"})
		bounded = dict(until, **{"time-bounds": {"upper": 5}})
		self.assertEqual(self.shape(_filter({"op": "Pmin", "exp": bounded}), "ctmc"), {"measure": "probability", "bounds": ["time"], "query": "value"})
		# The bound on the left is flipped: 0.9 < P means P > 0.9.
		self.assertEqual(self.shape(_filter({"op": "<", "left": 0.9, "right": {"op": "Pmax", "exp": until}}), "mdp"),
			{"measure": "probability", "opt": "max", "query": "threshold", "bound": "> 0.9"})
		forall = {"op": "filter", "fun": "∀", "states": {"op": "initial"}, "values": {"op": "=", "left": {"op": "Pmin", "exp": {"op": "F", "exp": "x"}}, "right": 1}}
		self.assertEqual(self.shape(forall, "pta")["bound"], "= 1")

	def test_expectations(self):
		e = {"op": "Emin", "exp": "r", "accumulate": ["steps"]}
		self.assertEqual(self.shape(_filter(dict(e, reach="goal")), "mdp")["horizon"], "reach")
		self.assertEqual(self.shape(_filter(e), "mdp")["horizon"], "total")
		self.assertEqual(self.shape(_filter(dict(e, **{"time-instant": 10})), "ctmc")["horizon"], "cumulative")
		self.assertEqual(self.shape(_filter({"op": "Emax", "exp": "r", "time-instant": 10}), "ctmc")["horizon"], "instant")
		self.assertEqual(self.shape(_filter({"op": "Smax", "exp": "r", "accumulate": ["time"]}), "ma"), {"measure": "long-run", "opt": "max", "query": "value"})

	def test_multi_objective(self):
		p = {"op": "Pmax", "exp": {"op": "F", "exp": "goal"}}
		e = {"op": "Emin", "exp": "time", "accumulate": ["steps"], "reach": "goal"}
		bounded = {"op": "≥", "left": p, "right": {"op": "/", "left": 7, "right": 25}}
		multi = lambda *objs: _filter({"op": "Multi", "type": "tradeoff", "properties": objs})
		pareto = self.shape(multi({"exp": p, "opt": "max"}, {"exp": e, "opt": "min"}), "mdp")
		self.assertEqual(pareto["query"], "pareto")
		self.assertEqual(pareto["objectives"], [{"measure": "probability", "opt": "max"}, {"measure": "expectation", "horizon": "reach", "opt": "min"}])
		numerical = self.shape(multi({"exp": bounded}, {"exp": e, "opt": "min"}), "mdp")
		self.assertEqual((numerical["query"], numerical["objectives"][0]["bound"]), ("numerical", "≥ 7/25"))
		self.assertEqual(self.shape(multi({"exp": bounded}, {"exp": bounded}), "mdp")["query"], "achievability")

	def test_type_shape(self):
		ts = property_shapes.type_shape
		self.assertEqual(ts({"type": "prob-reach-step-bounded"}, "dtmc"), {"measure": "probability", "bounds": ["step"], "query": "value"})
		self.assertEqual(ts({"type": "exp-reward-time-bounded"}, "ctmc")["horizon"], "cumulative")
		named = {"goal": {"name": "goal", "type": "prob-reach"}}
		mo = ts({"type": "multi-objective", "objectives": [{"property": "goal", "direction": "max"}, {"description": "x"}]}, "mdp", named)
		self.assertEqual(mo["objectives"], [{"measure": "probability"}, {}])

	def test_disagreements(self):
		m = {"formalism": "mdp", "properties": [{"name": "a", "type": "prob-reach-step-bounded"}, {"name": "m", "type": "multi-objective", "objectives": [{"description": "x"}, {"description": "y"}]}],
			"instances": [{"reference-results": [{"property": "m", "value": 0.5}]}]}
		shapes = {"a": {"measure": "probability", "bounds": ["time"], "query": "value", "source": "jani"},
			"m": {"measure": "multi-objective", "query": "pareto", "objectives": [{}, {}], "source": "jani"}}
		found = [name for name, _ in property_shapes.disagreements(m, shapes)]
		self.assertEqual(found, ["a", "m"])

	def test_catalogue_has_shapes(self):
		root = os.path.join(tempfile.mkdtemp(), "qvbs")
		shutil.copytree(FIXTURES, root)
		try:
			for m in build_catalogue.build(root)["models"]:  # from model.json, where update_derived.py wrote them
				for p in m["properties"]:
					self.assertIn(p["shape"]["source"], ("jani", "type"))
		finally:
			shutil.rmtree(os.path.dirname(root))


class SubmitHelperTest(unittest.TestCase):
	"""submit_server.py: reading JANI files, checking a draft on a staging copy, the export, and the HTTP interface."""

	def setUp(self):
		import submit_server
		self.s = submit_server
		self.dir = tempfile.mkdtemp()
		toy = os.path.join(FIXTURES, "models", "toy")
		for name in ("toy.jani", "toy.multi.jani"):
			shutil.copyfile(os.path.join(toy, name), os.path.join(self.dir, name))
		with open(os.path.join(self.dir, "toy.prism"), "w", encoding="utf-8") as f:
			f.write("mdp\n")
		self.work = submit_server.Work(self.dir)
		self.space = submit_server.Workspace(self.dir)

	def tearDown(self):
		shutil.rmtree(self.dir)

	def draft(self):
		return {"qvbs-schema": "model/2", "id": "toy-submit", "name": "Toy", "formalism": "mdp", "version": 1, "date": "2026-12-07",
			"authors": [{"name": "A. Author"}], "submitter": {"name": "A. Author"}, "description": "A toy with parameter `p´.",
			"groups": ["domain:synthetic"], "license": "CC-BY-4.0",
			"parameters": [{"name": "p", "kind": "open", "type": "probability", "description": "Success probability"}],
			"properties": [{"name": "goal", "type": "prob-reach", "description": "Goal."}, {"name": "steps", "type": "exp-steps", "description": "Steps."}],
			"files": [{"file": "toy.jani", "format": "jani", "requires": ["jani"], "properties": ["goal", "steps"]}],
			"instances": [{"id": "toy-submit.0.5", "parameters": {"p": 0.5}, "files": ["toy.jani"]}]}

	def test_merge_new_files(self):
		"""Files the scripts made on the staging copy (here a UMB export) come back into the folder and model.json,
		linked to their instance; the edits made in the meantime are kept."""
		self.work.save_draft(self.draft())
		sdir = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, sdir)
		staged = self.draft()
		umb = {"file": "toy-submit.0.5.umb", "format": "umb", "requires": ["umb"], "properties": [], "derived-from": "toy.jani",
			"conversion": {"tool": "Storm", "command": "storm --jani toy.jani --exportbuild toy-submit.0.5.umb"}}
		staged["files"].append(umb)
		staged["instances"][0]["files"].append(umb["file"])
		staged["instances"][0]["characteristics"] = [{"tool": "Storm", "states": 3}]
		write_json(os.path.join(sdir, "model.json"), staged)
		with open(os.path.join(sdir, umb["file"]), "wb") as f:
			f.write(b"umb")
		edited = self.draft()
		edited["name"] = "Toy, edited"
		self.work.save_draft(edited)
		stage = type("Stage", (), {"model_dir": lambda _, mid, collection="benchmark": sdir})()
		counts = self.s.merge_results(self.work, stage, "toy-submit")
		self.assertEqual(counts, {"characteristics": 1, "reference-results": 0, "files": 1})
		model = self.work.draft()
		self.assertEqual(model["name"], "Toy, edited")
		self.assertEqual(model["files"][-1]["file"], umb["file"])
		self.assertEqual(model["instances"][0]["files"], ["toy.jani", umb["file"]])
		self.assertTrue(os.path.isfile(os.path.join(self.dir, umb["file"])))
		self.assertEqual(self.s.merge_results(self.work, stage, "toy-submit")["files"], 0)  # listed already

	def test_convert_unknown_model_type(self):
		"""A file that extends PRISM with a model type Storm-conv does not read gets an explanation, not Storm's parser error."""
		with open(os.path.join(self.dir, "etcs.nm"), "w", encoding="utf-8") as f:
			f.write("// a stochastic hybrid automaton\n\nsha\n\nmodule m\n  x : var init 0;\nendmodule\n")
		self.assertEqual(self.s.prism_model_type(os.path.join(self.dir, "etcs.nm")), "sha")
		self.assertEqual(self.s.prism_model_type(os.path.join(self.dir, "toy.prism")), "mdp")
		with self.assertRaisesRegex(ValueError, "etcs.nm starts with the model type sha, which is not a model type that Storm-conv reads"):
			self.s.convert_prism(self.work, "etcs.nm", "", "", "etcs.jani")

	def test_non_standard_jani(self):
		"""A JANI file that departs from the specification (e.g. made by a tool of its own) is read, with its problems."""
		jani = load_json(os.path.join(self.dir, "toy.jani"))
		jani.update(type="sa", features=["derived-operators", None])
		jani.setdefault("variables", []).append({"name": "t", "type": "timer", "initial-value": 0})
		write_json(os.path.join(self.dir, "odd.jani"), jani)
		a = self.s.analyse_jani(os.path.join(self.dir, "odd.jani"))
		self.assertEqual((a["requires"], a["formalisms"]), (["jani", "jani:derived-operators"], []))
		self.assertEqual(len(a["problems"]), 3)
		self.assertIn("null at position 2", a["problems"][1])
		self.assertIn('"timer"', a["problems"][2])
		self.assertEqual(self.s.analyse_jani(os.path.join(self.dir, "toy.jani"))["problems"], [])
		for key in ("automata", "system"):  # a JANI file without the parts every tool needs
			del jani[key]
		write_json(os.path.join(self.dir, "odd.jani"), jani)
		problems = self.s.analyse_jani(os.path.join(self.dir, "odd.jani"))["problems"]
		self.assertIn('there is no automata ("automata")', problems)
		self.assertIn('there is no system composition ("system")', problems)

	def test_draft_safety(self):
		"""What protects a draft from mistakes: the id stays the folder's name, the model.json editor refuses structural
		errors (not what a draft still lacks), the checks a draft that does not match the schema still gets, and deleting a
		model moves it to .trash/."""
		self.space.new_model("mine")
		with self.assertRaisesRegex(ValueError, "name of its folder"):
			self.space.check_id("mine", {"id": "other"})
		self.space.check_id("mine", {"id": "mine"})
		d = self.draft()
		self.assertEqual(self.s.structural_errors(dict(d, name="", instances=[], formalism="")), [])  # a draft being filled in
		wrong = self.s.structural_errors(dict(d, files="x", formalism="banana", bogus=1))
		self.assertEqual(len(wrong), 3, wrong)
		work = self.space.work("mine")
		d = dict(d, id="mine", name="", date="2026-02-30", parameters=d["parameters"] * 2,
			instances=[{"id": "mine.x", "parameters": {"p": "x", "q": 1}, "files": []}, {"id": "mine", "parameters": {}, "files": []}])
		problems = " | ".join(self.s.draft_problems(work, d))
		for part in ("toy.jani, which is not in the model folder", "two parameter entries are called p", "q, which is not a parameter",
				'p is a probability, but its value is "x"', "instance mine has no value for p", "2026-02-30 does not exist"):
			self.assertIn(part, problems)
		self.space.save_tests([{"id": "mine-goal", "instance": "mine.0.5", "property": "goal"}, {"id": "other", "instance": "mine2.1", "property": "goal"}])
		trash, tests = self.space.delete_model("mine")
		self.assertTrue(trash.startswith(".trash/mine."), trash)
		self.assertEqual((tests, [t["id"] for t in self.space.tests()]), (["mine-goal"], ["other"]))  # the model's tests go with it
		self.assertEqual(load_json(os.path.join(self.dir, trash, "regression-tests.json"))["tests"][0]["id"], "mine-goal")
		self.assertTrue(os.path.isfile(os.path.join(self.dir, trash, "model.json")))
		self.assertNotIn("mine", [m["folder"] for m in self.space.models()])
		self.assertEqual(self.s.conversion_command("m.prism", "", "", "m.jani", compat=True), ["storm-conv", "--prism", "m.prism", "-pc", "--tojani", "m.jani"])

	def test_name_of_deleted_model(self):
		"""The name of a deleted model is free, also when the page asked for that model while it was being deleted."""
		self.space.new_model("again")
		work = self.space.work("again")
		self.space.delete_model("again")
		late = self.s.Work(work.path)  # requests that came just before the deletion
		late.draft()
		self.assertFalse(os.path.exists(work.path))
		with self.assertRaises(ValueError):
			late.save_draft(self.draft())
		self.assertFalse(os.path.exists(work.path))
		os.makedirs(work.path)  # an empty folder left behind by an earlier version
		self.assertEqual(self.space.new_model("again"), "again")
		with self.assertRaises(ValueError):
			self.space.new_model("again")

	def test_draft_shapes(self):
		"""Step 3 shows the shapes update_derived.py will write, also for an incomplete draft."""
		d = self.draft()
		self.assertEqual(self.s.draft_shapes(self.work, d)["goal"]["measure"], "probability")
		self.assertEqual(self.s.draft_shapes(self.work, d)["goal"]["source"], "jani")
		self.assertEqual(self.s.draft_shapes(self.work, {"properties": [{"name": "x"}, {}], "files": "x"}), {})  # no type yet: nothing to show

	def test_test_by_id(self):
		stage = self.s.Stage()
		os.makedirs(os.path.join(stage.root, "regression"))
		write_json(os.path.join(stage.root, "regression", "tests.json"), {"tests": [{"id": "a"}, {"id": "b-goal"}]})
		self.assertEqual(self.s.test_by_id(stage, "regression/tests.json: schema: at tests/1/pitfalls/0: 'value' is a required property"),
			"regression/tests.json: test b-goal: schema: at pitfalls/0: 'value' is a required property")
		self.assertEqual(self.s.test_by_id(stage, "regression/tests.json: schema: at tests/0: 'name' is a required property"),
			"regression/tests.json: test a: schema: 'name' is a required property")
		self.assertEqual(self.s.test_by_id(stage, "regression/tests.json: test a: no model"), "regression/tests.json: test a: no model")

	def test_storm_message(self):
		"""Storm's errors without source locations and exception classes; nothing for a bare std::exception to act on."""
		self.assertEqual(self.s.storm_message("x\nERROR (storm-cli.cpp:49): An exception caused Storm to terminate. The message of the exception "
			"is: InvalidArgumentException: Program still contains these undefined constants: N (int)..", 1),
			"Program still contains these undefined constants: N (int)")
		self.assertTrue(self.s.storm_message("ERROR (storm-cli.cpp:52): An unexpected exception occurred. The message is: std::exception", 1).endswith("std::exception"))
		self.assertEqual(self.s.storm_message("", 3), "exit code 3")

	def test_property_comments(self):
		"""The comments above the named properties of a PRISM property file, without RESULT lines, describe them."""
		path = os.path.join(self.dir, "c.props")
		with open(path, "w", encoding="utf-8") as f:
			f.write('// Probability of success\n// (property 1)\n// RESULT (N=1): 0.5\n"p1": P=? [ F s=5 ];\n\n"p2": P=? [ F s=4 ];\n// trailing\n')
		self.assertEqual(self.s.prism_property_comments(path), {"p1": "Probability of success (property 1)"})

	def test_make_umb(self):
		export, read = self.s.umb_commands("toy.jani", "p=0.5", "toy.0.5.umb", "toy.props")
		self.assertEqual(export, ["storm", "--jani", "toy.jani", "--constants", "p=0.5", "--exact", "--buildfull", "--exportbuild",
			"toy.0.5.umb", "--compression", "xz"])
		self.assertEqual(read, ["storm", "--explicit-umb", "toy.0.5.umb", "--exact", "--prop", "toy.props"])
		for args, message in [(("toy.jani", "", "toy.jani"), "must end with .umb"), (("toy.txt", "", "t.umb"), "no JANI or PRISM file"), (("toy.prism", "", "t.umb"), "is a mdp model: convert it to JANI first"),
				(("toy.jani", "p=0.5", "t.umb", "missing.props"), "no file missing.props"), (("toy.jani", "p 0.5", "t.umb"), "constants"),
				(("toy.jani", "", "../t.umb"), "")]:
			with self.assertRaisesRegex(ValueError, message):
				self.s.make_umb(self.work, *args)

	def test_numbers_without_exact_value(self):
		"""A model that uses irrational numbers is refused, with the reason; whole exponents and rounded values are fine."""
		import exact_numbers as x
		head = "dtmc\nconst int N; const double p; const int K=3; const double H=K/2;\nformula d = pow(s+1, 0.5); // pow(2, 0.5)\nmodule m\n s:[0..3] init 0;\n [] %s -> %s : (s'=1) + 1-1/4 : (s'=s);\nendmodule\n%s"
		def found(probability, guard="s=0", rest="", values=()):
			return [q for q, _ in x.in_prism(head % (guard, probability, rest), values)]
		for fine in ("pow(2, -s)", "pow(0.5, K-1)", "1/pow(3, 2*H)", "pow(2, N+4)", "pow(2, p)", "pow(2, floor(s/2))", "floor(pow(5, 0.5))/4", "1/log(8, 2)", "1/4"):
			self.assertEqual(found(fine), [], fine)
		self.assertEqual(found("1/4", "s<d & pow(s, 0.5)>1", 'label "x" = d>1;'), [])  # only compared; an unused formula
		self.assertEqual(found("1/d"), ["d = pow(s+1, 0.5)"])
		self.assertEqual(found("1/4", rest='rewards "r"\n true : 2*pow(2, s/2);\nendrewards'), ["pow(2, s/2)"])
		for bad in ("pow(2, -H)", "pow(3, 0.5*s)", "log(s+2, 2)", "pow(2, pow(s, 0.5))", "func(pow, 2, 0.5)"):
			self.assertEqual(found(bad), [bad], bad)
		self.assertEqual((found("pow(2, p)", values=[{"p": 1}, {"p": 0.5}]), found("pow(2, p)", values=[{"p": 1}])), (["pow(2, p)"], []))
		text = x.rejection("m.prism", x.in_prism(head % ("s=0", "1/d", "")))
		self.assertEqual(text, "the file m.prism cannot be used: d = pow(s+1, 0.5) has no exact value, as its exponent is not a whole number. "
			"QVBS stores exact numbers, so it would have to be rounded, and that changes the model")
		self.assertEqual(self.s.place("model.json: " + text), "files")

		half = {"op": "pow", "left": 2, "right": {"op": "/", "left": "s", "right": 2}}
		jani = {"type": "dtmc", "constants": [{"name": "c", "type": "real", "value": half}], "variables": [{"name": "s", "type": {"kind": "bounded", "base": "int"}}],
			"automata": [{"edges": [{"destinations": [{"probability": {"exp": 0.5}}]}]}]}
		self.assertEqual(x.in_jani(jani), [])  # the constant is not used
		jani["automata"][0]["edges"][0]["destinations"][0]["probability"]["exp"] = {"op": "*", "left": "c", "right": {"constant": "e"}}
		self.assertEqual({q for q, _ in x.in_jani(jani)}, {"c = pow(2, s/2)", "e"})
		self.assertEqual(x.in_jani(dict(jani, type="sta")), [])
		jani = {"type": "dtmc", "functions": [{"name": "f", "parameters": [], "body": {"op": "sqrt", "exp": 2}}], "automata": []}
		self.assertEqual(x.in_jani(jani), [])  # a function that only a property may use
		call = {"op": "call", "function": "f", "args": []}
		self.assertEqual(x.in_jani(dict(jani, automata=[{"rate": call}])), [("f: sqrt(2)", "it uses sqrt")])

		with open(os.path.join(self.dir, "g.prism"), "w", encoding="utf-8") as f:  # no JANI or UMB file is made from it
			f.write((head % ("s=0", "1/d", "")).replace("dtmc", "smg"))
		with self.assertRaisesRegex(ValueError, "g.prism cannot be used: d = pow"):
			self.s.make_umb(self.work, "g.prism", "N=1,p=0.5", "g.umb")
		errors = self.s.inexact_sources(self.work, self.draft())
		self.assertEqual(len(errors), 1)
		self.assertIn("that changes the model", errors[0])
		self.assertEqual(self.s.inexact_sources(self.work, {"files": [{"format": "jani", "conversion": {"inputs": ["g.prism"]}}]}), [])
		self.assertIn("a-b*floor(a/b)", self.s.storm_message("ERROR (storm-cli.cpp:52): An unexpected exception occurred. The message of this exception is: boost::bad_any_cast: failed", 1))
		self.assertIn("no exact value", self.s.storm_message("ERROR (storm-cli.cpp:49): InvalidArgumentException: Exponent of power operator must be an integer.", 1))

	def test_make_umb_slow_property(self):
		"""A property whose exact value takes too long does not hold up the UMB file: it is listed without a comparison."""
		from unittest import mock
		with open(os.path.join(self.dir, "toy.props"), "w", encoding="utf-8") as f:
			f.write('"slow": R{"r"}max=? [ LRA ];\n"goal": Pmax=? [ F "done" ];\n')
		size = "Storm 2.0.0\nStates: \t2\nTransitions: \t3\nReward Models:  r\n   * done -> 1 item(s)\n"
		slow = 'Model checking property "slow": R{"r"}max=? [LRA] ...\n'
		goal = 'Model checking property "goal": Pmax=? [F "done"] ...\nResult (for initial states): 1/2\nTime for model checking: 0.1s.\n'
		calls = []

		def fake_run(cmd, cwd, timeout=None):
			calls.append(cmd[-1])
			if "--exportbuild" in cmd:
				open(os.path.join(cwd, cmd[cmd.index("--exportbuild") + 1]), "w").close()
			if cmd[-1] == "toy.props":
				self.assertLess(timeout, 60)
				raise subprocess.TimeoutExpired(cmd, timeout, size + slow, "")
			return subprocess.CompletedProcess(cmd, 0, size + (goal if cmd[-1] == "goal" else ""), "")
		with mock.patch.object(self.s, "run_tool", side_effect=fake_run), mock.patch.object(self.s, "STORM_DIRECT", True), \
				mock.patch.object(self.s.shutil, "which", return_value="storm"):
			r = self.s.make_umb(self.work, "toy.jani", "p=0.5", "t.umb", "toy.props")
		self.assertEqual(calls[2:], ["toy.props", "goal", "goal"])  # the file again without the slow one, then the JANI file
		self.assertEqual(r["properties"], ["goal", "slow"])
		self.assertIn("the same exact values as the JANI file for goal; slow only uses labels", r["props-note"])
		self.assertTrue(r["conversion"]["check"].endswith("--prop toy.props goal"))

	def test_labels_of_a_made_umb(self):
		"""The helper adds the labels the properties need; if that fails, the file is kept and the page is told."""
		from unittest import mock
		with open(os.path.join(self.dir, "g.prism"), "w", encoding="utf-8") as f:
			f.write("smg\nmodule m\n v : [0..9];\nendmodule")
		with open(os.path.join(self.dir, "g.props"), "w", encoding="utf-8") as f:
			f.write('"high": <<1>> Pmax=? [ F v>5 ];')
		labels, jobs = {"init"}, []

		def add(job, source, target, folder, popen):
			jobs.append(job)
			if job["command"] == "fails":
				raise ValueError("Storm did not finish within 600 s")
			open(target, "w").close()
			labels.update(job["labels"])
		with open(os.path.join(self.dir, "g.umb"), "w"):
			pass
		with mock.patch.object(self.s.label_umb, "worker", side_effect=add), mock.patch.object(self.s.umb_properties, "signature",
				side_effect=lambda path: {"labels": set(labels), "rewards": {}, "single-initial": True}):
			added, good, why = self.s.labelled(self.work, "g.prism", "g.umb", "g.umb", "g.props", "fails")
			self.assertEqual((added, good), ([], []))
			self.assertRegex(why, "high needs a label for v.*did not finish within 600 s")
			d = dict(self.draft(), files=[{"file": "g.umb", "format": "umb", "property-files": [{"file": "g.props", "language": "prism"}],
				"conversion": {"command": "storm --prism g.prism", "inputs": ["g.prism"]}}], instances=[{"id": "g", "files": ["g.umb"]}], properties=[{"name": "high"}])
			self.assertEqual(self.s.label_warnings(self.work, d), ["g.umb has no label or reward for some properties (v_gt_5): make it again"])
			self.assertEqual(self.s.labelled(self.work, "g.prism", "g.umb", "g.umb", "g.props", "storm"), (["v_gt_5"], ["high"], ""))
			self.assertEqual(self.s.label_warnings(self.work, d), [])
			self.assertEqual(self.s.labelled(self.work, "g.prism", "g.umb", "g.umb", "g.props", "storm")[0], [])  # nothing left to add
		self.assertEqual(len(jobs), 2)

	def test_umb_from_prism(self):
		"""POMDPs, games and interval MDPs have no JANI type: the helper recognises them, refuses to convert them, and makes
		their UMB files from the PRISM file."""
		def info(text):
			with open(os.path.join(self.dir, "x.prism"), "w", encoding="utf-8") as f:
				f.write(text)
			return self.s.prism_info(os.path.join(self.dir, "x.prism"))
		self.assertEqual(info("// const int M;\nsmg\nconst int N;\nconst double p; const K; const int L = 3;\nconst bool b;"), {"formalism": "tsg",
			"constants": [{"name": "N", "type": "integer"}, {"name": "p", "type": "real"}, {"name": "K", "type": "integer"}, {"name": "b", "type": "Boolean"}],
			"fixed": [{"name": "L", "type": "integer", "value": 3}], "order": ["N", "p", "K", "L", "b"]})
		self.assertEqual(info("mdp\nconst double p=0.10; const int M = 2*N; const bool b = false;")["fixed"],
			[{"name": "p", "type": "real", "value": 0.1}, {"name": "b", "type": "Boolean", "value": False}])
		self.assertEqual(info("mdp\nmodule m\ns:[0..2];\n[a] s=0 -> 0.5:(s'=1) + 0.5:(s'=2);\nendmodule")["formalism"], "mdp")
		self.assertEqual(info("mdp\nmodule m\ns:[0..2];\n[a] s=0 -> [0.2,0.4]:(s'=1) + [0.6,0.8]:(s'=2);\nendmodule")["formalism"], "imdp")
		with self.assertRaisesRegex(ValueError, "no model type for interval MDPs.*make UMB files from the PRISM file"):
			self.s.convert_prism(self.work, "x.prism", "", "", "x.jani")
		export, read = self.s.umb_commands("p.prism", "", "p.umb", "p.props", "pomdp")
		self.assertEqual(export, ["storm", "--prism", "p.prism", "--exact", "--buildfull", "--buildchoicelab", "--exportbuild", "p.umb", "--compression", "xz"])
		self.assertEqual(read, ["storm", "--explicit-umb", "p.umb", "--exact", "--buildchoicelab", "--prop", "p.props"])
		out = ('Reward Models:  steps\nState Labels: \t2 labels\n   * init -> 1 item(s)\n   * goal -> 3 item(s)\n'
			'Model checking property "a": Pmax=? [F "goal"] ...\nERROR\nModel checking property "b": Pmax=? [F "bad"] ...\n'
			'Model checking property "c": R[exp]{"steps"}min=? [F "goal"] ...\n')
		self.assertEqual(self.s.readable_properties(out), ["a", "c"])

	def test_merge_during_a_run(self):
		"""Results go into the draft as they are computed: only what is new since the start, without a result entered by
		hand meanwhile being lost, without files of an unfinished run, and again if a page saves an older draft."""
		base = self.draft()
		self.work.save_draft(base)
		sdir = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, sdir)
		stage = type("Stage", (), {"model_dir": lambda _, mid, collection="benchmark": sdir})()
		run = "results/r.json"
		staged = dict(self.draft(), runs=[{"file": run, "instance": "toy-submit.0.5"}])
		staged["instances"][0]["reference-results"] = [{"property": "goal", "value": 0.5, "method": "exact", "run": run}]
		write_json(os.path.join(sdir, "model.json"), staged)
		write_json(os.path.join(sdir, "results", "r.json"), {"log": "r.txt"})
		for name in ("r.txt", "unfinished.txt"):
			with open(os.path.join(sdir, "results", name), "w") as f:
				f.write("log")
		edited = self.draft()
		hand = {"property": "steps", "value": 2, "method": "claimed"}
		edited["instances"][0]["reference-results"] = [hand]
		job = self.s.Job()
		job.source = (self.work, stage, "toy-submit", "benchmark", base)
		job.save_draft(self.work, edited, 0)
		job.merge()
		self.assertEqual((job.state["merges"], job.state["merged"]), (1, {"characteristics": 0, "reference-results": 1, "files": 0}))
		model = self.work.draft()
		self.assertEqual([r["property"] for r in model["instances"][0]["reference-results"]], ["steps", "goal"])
		self.assertEqual(model["runs"], staged["runs"])
		self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "results"))), ["r.json", "r.txt"])
		job.save_draft(self.work, edited, 0)  # a page that has not seen the result yet
		self.assertEqual(self.work.draft()["instances"], model["instances"])
		job.save_draft(self.work, edited, 1)  # one that has, and removed it
		self.assertEqual(self.work.draft()["instances"][0]["reference-results"], [hand])
		job.merge()  # nothing new: the page is not told
		self.assertEqual(job.state["merges"], 1)
		staged["instances"][0]["reference-results"].append({"property": "steps", "value": 3, "method": "exact", "run": run})
		write_json(os.path.join(sdir, "model.json"), staged)
		job.merge()  # a second result of the same instance: the page is told, although the number of instances is the same
		self.assertEqual((job.state["merges"], job.state["merged"]["reference-results"]), (2, 1))
		job.save_draft(self.work, edited, 2)
		with open(os.path.join(sdir, "model.json"), "w") as f:  # stopped while writing: what was merged stays
			f.write('{"id": ')
		job.merge()
		self.assertEqual(self.work.draft()["instances"][0]["reference-results"], [hand])

	def test_analyse(self):
		a = self.s.analyse(self.work)
		toy = next(j for j in a["jani"] if j["file"] == "toy.jani")
		self.assertEqual((toy["formalism"], toy["requires"], toy["constants"]), ("mdp", ["jani"], [{"name": "p", "type": "real"}]))
		self.assertEqual({p["name"]: p["type"] for p in toy["properties"]}, {"goal": "prob-reach", "steps": "exp-reward"})
		multi = next(j for j in a["jani"] if j["file"] == "toy.multi.jani")
		mo = next(p for p in multi["properties"] if p["name"] == "goal_vs_steps")
		self.assertEqual(mo["type"], "multi-objective")
		self.assertEqual([o["direction"] for o in mo["objectives"]], ["max", "min"])
		self.assertEqual(a["others"], [{"file": "toy.prism", "language": "PRISM", "originals-of": ["toy.jani", "toy.multi.jani"], "prism": {"formalism": "mdp", "constants": [], "fixed": [], "order": []}}])
		with open(os.path.join(self.dir, "toy.0.5.umb"), "wb") as f:
			f.write(b"x")
		self.assertEqual(self.s.analyse(self.work)["umb"], [{"file": "toy.0.5.umb", "derived-from": "toy.jani"}])

	def test_check_and_export(self):
		self.work.save_draft(self.draft())
		stage = self.s.Stage()
		try:
			result = self.s.check(self.space, stage, ".")
			self.assertEqual(result["errors"], [])
			# toy.multi.jani and toy.prism are not named in model.json
			self.assertEqual(len([w for w in result["warnings"] if "not named in model.json" in w]), 2)
			self.assertEqual(load_json(os.path.join(stage.root, "models", "index.json")), ["toy-submit"])
			staged = load_json(os.path.join(stage.root, "models", "toy-submit", "model.json"))
			self.assertIn("toy.jani", staged["file-sizes"])
			self.assertTrue(all("shape" in p for p in staged["properties"]))
		finally:
			shutil.rmtree(stage.dir)
		import zipfile
		with zipfile.ZipFile(io.BytesIO(self.s.export_zip(self.space))) as z:
			self.assertEqual(sorted(z.namelist()), ["qvbs/models/toy-submit/model.json", "qvbs/models/toy-submit/toy.jani"])
			exported = json.loads(z.read("qvbs/models/toy-submit/model.json"))
			self.assertEqual(list(exported["file-sizes"]), ["toy.jani"])  # only the exported files, not toy.prism

	def test_check_reports_errors(self):
		m = self.draft()
		del m["description"]
		m["groups"] = ["domain:no-such-group"]
		self.work.save_draft(m)
		stage = self.s.Stage()
		try:
			errors = self.s.check(self.space, stage, ".")["errors"]
			os.mkdir(os.path.join(self.dir, "empty"))
			empty = self.s.check(self.space, stage, "empty")
			self.assertIn("model.json: no model id yet", empty["errors"])
			self.assertFalse(empty["staged"])
			self.assertEqual({empty["steps"][e] for e in empty["errors"]}, {"files", "model"})
		finally:
			shutil.rmtree(stage.dir)
		self.assertTrue(any("description" in e for e in errors), errors)

	def test_fixed_fields(self):
		self.assertEqual(self.s.fixed_problems(self.draft()), [])
		self.assertEqual(len(self.s.fixed_problems(dict(self.draft(), version=2, license="MIT"))), 2)

	def test_check_of_a_draft(self):
		"""The files are checked before the later steps are filled in, and each message names the step that corrects it."""
		m = self.draft()
		m.update(name="", description="", authors=[{"name": ""}], groups=["domain:no-such-group"])
		m["files"][0]["requires"] = ["umb"]
		m["properties"][0]["type"] = ""
		self.work.save_draft(m)
		stage = self.s.Stage()
		try:
			result = self.s.check(self.space, stage, ".")
			self.assertFalse(result["staged"])
			by_step = {}
			for e in result["errors"]:
				by_step.setdefault(result["steps"][e], []).append(e)
			self.assertEqual(len(by_step["files"]), 2, by_step)  # the type of the property, too
			self.assertIn("model.json: JANI file toy.jani must require 'jani'", by_step["files"])
			self.assertIn("model.json: unknown group domain:no-such-group", by_step["model"])
			self.assertIn("model.json: no description yet", by_step["model"])
			self.assertEqual(len(by_step["model"]), 4, by_step)  # and the name and the author
			m = self.draft()
			del m["instances"][0]["parameters"]["p"]
			self.work.save_draft(m)
			result = self.s.check(self.space, stage, ".")
			self.assertEqual([(e.split(": ", 1)[1], result["steps"][e]) for e in result["errors"] if "not set" in e], [("parameters not set: p", "files")])
		finally:
			shutil.rmtree(stage.dir)

	def test_place(self):
		for message, step in (("model.json: file conversion.jani does not exist", "files"),
				("model.json: schema: at parameters/0: 'type' is a required property", "files"),
				("model.json: schema: 'files' is a required property", "files"),
				("model.json: schema: at instances/0/reference-results/1/method: '' is not one of [...]", "references"),
				("model.json: schema: at instances/0/characteristics/0/tool: '' should be non-empty", "characteristics"),
				("model.json: schema: at authors/0/name: '' should be non-empty", "model"),
				("model.json instance toy.1: reference result for unknown property x", "references"),
				("model.json instance toy.1: run results/x.json does not exist", "references"),
				("model.json: toy.jani has JANI type mdp, model formalism is dtmc", "model"),
				("model.json: property a: objective b is not a property of this model", "files"),
				("model.json: toy.jani does not contain property a", "files"),
				("catalogue.json (as built from the models): schema: something", "preview")):
			self.assertEqual(self.s.place(message), step, message)

	def test_workspace(self):
		self.assertEqual(self.space.folders(), ["."])  # the files of the first version: the workspace is one model
		self.assertEqual(self.space.folder_warning(), "")
		self.work.save_draft(self.draft())
		self.assertEqual(self.space.new_model("toy-two", copy_from="."), "toy-two")
		two = self.space.work("toy-two").draft()
		self.assertEqual((two["id"], two["authors"], two["license"]), ("toy-two", [{"name": "A. Author"}], "CC-BY-4.0"))
		self.assertEqual(self.space.folders(), [".", "toy-two"])
		self.assertEqual([m["id"] for m in self.space.models()], ["toy-submit", "toy-two"])
		for bad in ("toy-two", "toy-submit", "results", "a/b", ""):
			with self.assertRaises(ValueError):
				self.space.new_model(bad)
		with self.assertRaises(ValueError):
			self.space.work("nope")
		with self.assertRaises(ValueError):  # two models: the folder must be named
			self.space.work("")
		os.mkdir(os.path.join(self.dir, "qvbs"))
		self.assertIn("clone of the QVBS repository", self.space.folder_warning())
		self.assertEqual(self.space.folders(), [])

	def test_new_groups(self):
		new = {"id": "suite:my-suite", "kind": "suite", "name": "My suite", "description": "Models of a paper."}
		self.space.save_new_groups([new])
		doc = self.space.groups(mark=True)
		self.assertIn(dict(new, new=True), doc["groups"])
		ids = [g["id"] for g in doc["groups"]]
		self.assertEqual(ids.index("suite:my-suite"), max(k for k, g in enumerate(doc["groups"]) if g["kind"] == "suite"))
		m = self.draft()
		m["groups"] = ["suite:my-suite"]
		self.work.save_draft(m)
		stage = self.s.Stage()
		try:
			result = self.s.check(self.space, stage, ".")
		finally:
			shutil.rmtree(stage.dir)
		self.assertEqual(result["errors"], [])
		import zipfile
		with zipfile.ZipFile(io.BytesIO(self.s.export_zip(self.space))) as z:
			groups = __import__("json").loads(z.read("qvbs/groups.json"))
		self.assertIn(new, groups["groups"])
		self.assertNotIn("new", next(g for g in groups["groups"] if g["id"] == "suite:my-suite"))
		self.space.save_new_groups([])
		self.assertFalse(os.path.exists(os.path.join(self.dir, "new-groups.json")))

	def test_two_models(self):
		self.work.save_draft(self.draft())
		self.space.new_model("toy-two", copy_from=".")
		two = self.space.work("toy-two")
		m = two.draft()
		shutil.copyfile(os.path.join(self.dir, "toy.jani"), os.path.join(two.path, "toy-two.jani"))
		m.update({k: v for k, v in self.draft().items() if k not in ("id", "files", "instances")})
		m["files"] = [dict(self.draft()["files"][0], file="toy-two.jani")]
		m["instances"] = [dict(i, id=i["id"].replace("toy-submit", "toy-two"), files=["toy-two.jani"]) for i in self.draft()["instances"]]
		two.save_draft(m)
		stage = self.s.Stage()
		try:
			self.assertEqual(self.s.check(self.space, stage, "toy-two")["errors"], [])
			self.assertEqual((os.path.isdir(stage.model_dir("toy-submit")), os.path.isdir(stage.model_dir("toy-two"))), (False, True))
			self.assertEqual(self.s.check(self.space, stage, ".")["errors"], [])
			# the root model's copy has no model folders in it
			self.assertFalse(os.path.exists(os.path.join(stage.model_dir("toy-submit"), "toy-two")))
		finally:
			shutil.rmtree(stage.dir)
		import zipfile
		with zipfile.ZipFile(io.BytesIO(self.s.export_zip(self.space))) as z:
			self.assertEqual(sorted(z.namelist()), ["qvbs/models/toy-submit/model.json", "qvbs/models/toy-submit/toy.jani",
				"qvbs/models/toy-two/model.json", "qvbs/models/toy-two/toy-two.jani"])
		with zipfile.ZipFile(io.BytesIO(self.s.export_zip(self.space, "toy-two"))) as z:
			self.assertEqual(sorted(z.namelist()), ["qvbs/models/toy-two/model.json", "qvbs/models/toy-two/toy-two.jani"])

	def test_file_names(self):
		for bad in ("../x.jani", ".hidden", "model.json", "a/b.jani", ""):
			with self.assertRaises(ValueError):
				self.work.file_path(bad)
		self.assertEqual(self.work.file_path("toy.2-3.jani"), os.path.join(self.dir, "toy.2-3.jani"))

	def test_draft_warnings(self):
		m = self.draft()
		self.assertEqual(len(self.s.draft_warnings(m)), 1)  # no reference result
		m["instances"][0]["reference-results"] = [{"property": "goal", "value": 0.5}]
		m["parameters"][0]["type"] = " "
		self.assertEqual(self.s.draft_warnings(m), ["model.json: parameter p has no type, e.g. positive integer"])
		self.work.save_draft(self.draft())
		stage = self.s.Stage()
		try:
			warnings = self.s.check(self.space, stage, ".")["warnings"]
		finally:
			shutil.rmtree(stage.dir)
		self.assertIn("model.json: no reference result yet: a submission needs at least one", warnings)

	def test_analyse_matches_originals(self):
		"""An original belongs to the JANI files whose names start with its own; a UMB file to the JANI file it extends."""
		for n in ("beb.3.modest", "beb.4.modest", "beb.3-4.umb.txt", "beb.3-4-3.umb", "notes.txt"):
			open(os.path.join(self.dir, n), "w").close()
		for n in ("beb.3-4.jani", "beb.3-5.jani", "beb.4-8.jani"):
			shutil.copy(os.path.join(self.dir, "toy.jani"), os.path.join(self.dir, n))
		a = self.s.analyse(self.work)
		of = {o["file"]: o["originals-of"] for o in a["others"]}
		self.assertEqual((of["beb.3.modest"], of["beb.4.modest"], of["notes.txt"]), (["beb.3-4.jani", "beb.3-5.jani"], ["beb.4-8.jani"], []))
		self.assertEqual(a["umb"], [{"file": "beb.3-4-3.umb", "derived-from": "beb.3-4.jani"}])

	def test_outdated_files(self):
		for n, at in (("m.prism", 200), ("m.jani", 100), ("m.umb", 300)):
			p = os.path.join(self.dir, n)
			open(p, "w").close()
			os.utime(p, (at, at))
		made = {"environment": "Docker image qvbs-submit:1"}
		model = {"files": [{"file": "m.jani", "conversion": dict(made, inputs=["m.prism"])}, {"file": "m.umb", "conversion": dict(made, inputs=["m.jani"])},
			{"file": "m.jani", "conversion": {"inputs": ["m.prism"]}}]}
		self.assertEqual(self.s.file_warnings(self.work, model), ["m.jani is older than m.prism, which it was made from: make it again"])

	def test_file_warnings(self):
		model = {"parameters": [{"name": "N", "kind": "open"}], "instances": [{"id": "m.1", "files": ["a.umb", "b.umb"]}],
			"files": [{"file": "a.umb", "format": "umb", "file-parameter-values": {"N": 1}}, {"file": "b.umb", "format": "umb"},
				{"file": "m.jani", "format": "jani", "original": {"files": ["m.prism"]}}]}
		w = self.s.file_warnings(self.work, model)
		self.assertEqual(len(w), 3)
		self.assertIn("several UMB files", w[0])
		self.assertIn("no value for N", w[1])
		self.assertIn("say how it was made", w[2])
		self.assertEqual(len(self.s.file_warnings(self.work, model, ["m.jani"])), 2)

	def test_made_while_away(self):
		"""The record of a file that was made is kept until model.json has it; a file gets the time of its newest input as it
		was at the start, so that an input replaced meanwhile is newer."""
		src = os.path.join(self.dir, "toy.prism")
		os.utime(src, (100, 100))

		def run(work):
			hidden, at = self.s.begin(work, ["toy.prism"], "x.jani")
			self.assertNotIn(hidden, [f["name"] for f in work.files()])
			self.assertEqual(self.space.unrecorded(".")["making"], ["x.jani"])
			with self.assertRaises(ValueError):  # not twice at once
				self.space.make(".", "x.jani", {}, run)
			shutil.copyfile(os.path.join(self.dir, "toy.jani"), os.path.join(self.dir, hidden))
			os.utime(src, (200, 200))  # replaced
			self.s.finish(work, hidden, "x.jani", at)
			return {"conversion": {"tool": "t"}, "files": work.files()}
		self.space.make(".", "x.jani", {"model": "toy.prism"}, run)
		times = {f["name"]: f["mtime"] for f in self.work.files()}
		self.assertLess(times["x.jani"], times["toy.prism"])
		d = self.space.unrecorded(".")
		self.assertEqual((d["making"], [(m["file"], m["request"], m["result"]) for m in d["made"]]),
			([], [("x.jani", {"model": "toy.prism"}, {"conversion": {"tool": "t"}})]))
		with open(os.path.join(self.dir, "x.jani"), "a") as f:  # replaced by hand: the record is not of this file
			f.write(" ")
		self.assertEqual(self.space.unrecorded(".")["made"], [])

	def test_analyse_lists_files(self):
		with open(os.path.join(self.dir, "copied.prism"), "w", encoding="utf-8") as f:  # copied in outside the helper
			f.write("dtmc\n")
		self.assertIn("copied.prism", [f["name"] for f in self.s.analyse(self.work)["files"]])

	def test_convert_prism(self):
		from unittest import mock
		with open(os.path.join(self.dir, "toy.props"), "w", encoding="utf-8") as f:
			f.write('"goal": Pmax=? [F s=1];\n')
		self.assertEqual(self.s.conversion_command("toy.prism", "toy.props", "N=3", "toy.3.jani"),
			["storm-conv", "--prism", "toy.prism", "--prop", "toy.props", "--constants", "N=3", "--tojani", "toy.3.jani"])
		for bad in ({"output": "toy.json"}, {"output": "../x.jani"}, {"model": "missing.prism"}, {"constants": "N=3;rm"},
				{"output": "toy.prism"}):
			args = dict({"model": "toy.prism", "props": "toy.props", "constants": "", "output": "new.jani"}, **bad)
			with self.assertRaises(ValueError):
				self.s.convert_prism(self.work, **args)
		with mock.patch.object(self.s, "converter", return_value=None), self.assertRaises(ValueError) as e:
			self.s.convert_prism(self.work, "toy.prism", "toy.props", "", "new.jani")
		self.assertIn("Docker image", str(e.exception))

		def fake_run(cmd, cwd=None, **kw):
			if "--version" in cmd:
				return subprocess.CompletedProcess(cmd, 0, "Storm-conv 2.0.0\n", "")
			shutil.copyfile(os.path.join(cwd, "toy.jani"), os.path.join(cwd, cmd[cmd.index("--tojani") + 1]))
			return subprocess.CompletedProcess(cmd, 0, "", "")
		with mock.patch.object(self.s, "converter", return_value="/usr/bin/storm-conv"), \
				mock.patch.object(self.s, "run_tool", side_effect=fake_run), mock.patch.object(self.s.subprocess, "run", side_effect=fake_run):
			r = self.s.convert_prism(self.work, "toy.prism", "toy.props", "N = 3", "new.jani")
		self.assertEqual(r["conversion"], {"tool": "Storm-conv", "url": "https://www.stormchecker.org", "version": "2.0.0",
			"command": "storm-conv --prism toy.prism --prop toy.props --constants N=3 --tojani new.jani",
			"inputs": ["toy.prism", "toy.props"]})
		self.assertIn("new.jani", [f["name"] for f in r["files"]])

		def failing_run(cmd, cwd=None, **kw):
			return subprocess.CompletedProcess(cmd, 1, "", "ERROR (PrismParser.cpp:42): Parsing error in line 1.\n")
		with mock.patch.object(self.s, "converter", return_value="/usr/bin/storm-conv"), \
				mock.patch.object(self.s, "run_tool", side_effect=failing_run), self.assertRaises(ValueError) as e:
			self.s.convert_prism(self.work, "toy.prism", "", "", "other.jani")
		self.assertIn("Parsing error", str(e.exception))

	def test_stop_making(self):
		"""A conversion or export can be stopped: its process ends, nothing is kept, and it can be started again."""
		import threading
		started, result = threading.Event(), []

		def run(work):
			hidden, _ = self.s.begin(work, ["toy.prism"], "slow.umb")
			with open(os.path.join(work.path, hidden), "w"):
				started.set()
			self.s.run_tool([sys.executable, "-c", "import time; time.sleep(60)"], work.path)

		def make():
			try:
				self.space.make(".", "slow.umb", {}, run)
			except self.s.Stopped:
				result.append("stopped")
		for _ in range(2):
			started.clear()
			th = threading.Thread(target=make)
			th.start()
			started.wait(10)
			self.assertFalse(self.space.stop_making(".", "other.umb"))
			self.assertTrue(self.space.stop_making(".", "slow.umb"))
			th.join(10)
			self.assertFalse(th.is_alive())
		self.assertEqual(result, ["stopped"] * 2)
		self.assertFalse([n for n in os.listdir(self.dir) if "slow" in n])
		self.assertEqual(self.space.unrecorded("."), {"made": [], "making": []})
		p = self.s.run_tool([sys.executable, "-c", "print('x')"], self.dir)  # outside make(), e.g. from a script
		self.assertEqual((p.returncode, p.stdout.strip()), (0, "x"))

	def test_front_warnings(self):
		m = self.draft()
		m["properties"].append({"name": "mo", "type": "multi-objective", "description": "",
			"objectives": [{"property": "goal", "direction": "max"}, {"property": "steps", "direction": "min"}]})
		m["instances"][0]["reference-results"] = [{"property": "goal", "value": 0.5}, {"property": "steps", "value": 3},
			{"property": "mo", "value": {"points": [[0.5, 3], [0.4, 2.5]]}}]
		self.assertEqual(len(self.s.front_warnings(m)), 1)  # 2.5 steps is below the minimum of 3
		m["instances"][0]["reference-results"][2]["value"] = {"points": [[0.5, 3], [0.4, 4]]}
		self.assertEqual(self.s.front_warnings(m), [])

	def test_direct_command(self):
		from qvbs_common import direct_command
		cmd = ["docker", "run", "--rm", "--memory", "4g", "-v", "/host/models/x:/model:ro", "-v", "/host/q:/qvbs:ro", "img",
			"timeout", "60", "sh", "-c", "cd /model && storm --jani /model/x.jani --prop /models/y"]
		self.assertEqual(direct_command(cmd), ["timeout", "60", "sh", "-c", "cd /host/models/x && storm --jani /host/models/x/x.jani --prop /models/y"])
		self.assertEqual(direct_command(["docker", "run", "--rm", "img", "python3", "/qvbs/scripts/w.py"]), ["python3", "/qvbs/scripts/w.py"])

	def test_publish_command(self):
		import publish_submit_image as p
		local = p.build_command("ghcr.io/x/qvbs-submit", "2.0.0", "abc", None, False)
		self.assertEqual(local[:3], ["docker", "buildx", "build"])
		self.assertIn("IMAGE_NAME=ghcr.io/x/qvbs-submit:2.0.0", local)
		self.assertIn("--load", local)
		self.assertNotIn("--push", local)
		self.assertEqual(local[-1], QVBS_ROOT)
		pushed = p.build_command("ghcr.io/x/qvbs-submit", "2.0.0", "abc", "linux/amd64,linux/arm64", True)
		self.assertEqual(pushed[pushed.index("--platform") + 1], "linux/amd64,linux/arm64")
		self.assertNotIn("--load", pushed)
		self.assertIn("--push", pushed)
		self.assertIn("ghcr.io/x/qvbs-submit:latest", pushed)

	def test_http(self):
		import json as _json
		import threading
		import urllib.request
		server = self.s.make_server(self.dir, port=0)
		threading.Thread(target=server.serve_forever, daemon=True).start()
		base = "http://127.0.0.1:%d" % server.server_address[1]

		def call(method, path, body=None):
			req = urllib.request.Request(base + path, data=body, method=method)
			with urllib.request.urlopen(req) as r:
				return r.read()
		try:
			self.assertIn(b"Submit a model", call("GET", "/"))
			call("PUT", "/api/draft", _json.dumps(self.draft()).encode())
			self.assertEqual(_json.loads(call("GET", "/api/draft"))["model"]["id"], "toy-submit")
			files = _json.loads(call("POST", "/api/upload?name=extra.txt", b"hello"))["files"]
			self.assertIn(("extra.txt", 5), [(f["name"], f["size"]) for f in files])
			with self.assertRaises(urllib.error.HTTPError) as e:
				call("POST", "/api/upload?name=..%2Fescape.txt", b"x")
			self.assertEqual(e.exception.code, 400)
			self.assertEqual(_json.loads(call("POST", "/api/check"))["errors"], [])
			models = _json.loads(call("POST", "/api/models", b'{"name": "second", "copy_from": "."}'))["models"]
			self.assertEqual([m["folder"] for m in models], [".", "second"])
			self.assertEqual(_json.loads(call("GET", "/api/draft?model=second"))["model"]["submitter"], {"name": "A. Author"})
			with self.assertRaises(urllib.error.HTTPError) as e:  # two models: the page must say which
				call("GET", "/api/draft")
			self.assertEqual(e.exception.code, 400)
			groups = _json.loads(call("PUT", "/api/groups", b'[{"id": "family:toys", "kind": "family", "name": "Toys"}]'))["groups"]
			self.assertIn({"id": "family:toys", "kind": "family", "name": "Toys", "new": True}, groups["groups"])
			self.assertIn(b"toy-submit", call("GET", "/preview/models/index.json"))
			call("POST", "/api/check?model=.")
			with self.assertRaises(urllib.error.HTTPError) as e:  # no Storm outside the image
				call("POST", "/api/job", b'{"kind": "references", "memory": "4g"}')
			self.assertEqual(e.exception.code, 400)
		finally:
			server.shutdown()
			server.server_close()
			shutil.rmtree(server.RequestHandlerClass.stage.dir, ignore_errors=True)


@unittest.skipUnless(os.path.isdir(os.path.join(QVBS_ROOT, "models")), "no migrated data")
class SubmitCloneTest(unittest.TestCase):
	"""submit_server.py started in the top folder of a clone (clone mode): models go into qvbs/models/<id>, the model list
	and groups.json of the clone, and nothing else is touched."""

	def setUp(self):
		import submit_server
		self.s = submit_server
		self.tmp = tempfile.mkdtemp()
		self.clone = os.path.join(self.tmp, "qcomp")
		self.qvbs = os.path.join(self.clone, "qvbs")
		shutil.copytree(FIXTURES, self.qvbs)
		refresh(self.qvbs)
		write_json(os.path.join(self.qvbs, "groups.json"), load_json(os.path.join(self.qvbs, "groups.json")))  # as in the repository
		os.makedirs(os.path.join(self.clone, ".git", "info"))
		self.space = submit_server.Workspace(self.clone)

	def tearDown(self):
		shutil.rmtree(self.tmp)

	def draft(self, mid="toy-submit"):
		return {"qvbs-schema": "model/2", "id": mid, "name": "Toy", "formalism": "mdp", "version": 1, "date": "2026-12-11",
			"authors": [{"name": "A. Author"}], "submitter": {"name": "A. Author"}, "description": "A toy with parameter `p´.",
			"groups": ["family:toy"], "license": "CC-BY-4.0",
			"parameters": [{"name": "p", "kind": "open", "type": "probability", "description": "Success probability"}],
			"properties": [{"name": "goal", "type": "prob-reach", "description": "Goal."}],
			"files": [{"file": "toy.jani", "format": "jani", "requires": ["jani"], "properties": ["goal"]}],
			"instances": [{"id": mid + ".0.5", "parameters": {"p": 0.5}, "files": ["toy.jani"],
				"reference-results": [{"property": "goal", "value": 0.5, "method": "claimed"}]}]}

	def add_model(self, mid="toy-submit"):
		self.space.new_model(mid)
		folder = os.path.join(self.qvbs, "models", mid)
		shutil.copyfile(os.path.join(FIXTURES, "models", "toy", "toy.jani"), os.path.join(folder, "toy.jani"))
		self.space.work(mid).save_draft(self.draft(mid))
		return folder

	def test_mode_and_new_model(self):
		self.assertEqual((self.space.mode(), self.space.folder_warning()), ("clone", ""))
		self.assertEqual(self.space.folders(), [])  # the models already in the clone are not the helper's
		folder = self.add_model()
		self.assertTrue(os.path.isfile(os.path.join(folder, "model.json")))
		self.assertEqual(load_json(os.path.join(self.qvbs, "models", "index.json")), ["explicit-toy", "toy"])  # until it is submitted
		self.assertEqual(load_json(os.path.join(self.qvbs, ".submit-helper.json"))["models"], ["toy-submit"])
		self.assertEqual([m["folder"] for m in self.space.models()], ["toy-submit"])
		with self.assertRaises(ValueError):
			self.space.new_model("toy")  # a model of the benchmark set
		with self.assertRaises(ValueError):  # the id is the folder's name
			self.space.check_id("toy-submit", self.draft("renamed"))

	def test_check_writes_a_model_ready_to_commit(self):
		folder = self.add_model()
		result = self.s.check(self.space, self.s.Stage(), "toy-submit")
		self.assertEqual(result["errors"], [])
		m = load_json(os.path.join(folder, "model.json"))
		self.assertEqual(m["file-sizes"], {"toy.jani": update_derived.published_size(os.path.join(folder, "toy.jani"))})
		self.assertIn("shape", m["properties"][0])
		# The form's next autosave, without the derived fields or with old ones, keeps those of the check.
		self.space.work("toy-submit").save_draft(dict(self.draft(), **{"file-sizes": {"toy.jani": 1}}))
		self.assertEqual(load_json(os.path.join(folder, "model.json"))["file-sizes"], m["file-sizes"])
		self.assertEqual(load_json(os.path.join(folder, "model.json"))["properties"][0]["shape"], m["properties"][0]["shape"])
		self.assertEqual(self.space.submit_files("toy-submit"), ["qvbs/models/toy-submit", "qvbs/models/index.json"])
		c = validate.Checker(self.qvbs, deep=True, check_links=False)  # the clone as the maintainers check it
		c.run()
		self.assertEqual(c.errors, [])

	def regression_setup(self):
		"""The clone with a challenge group, an empty regression model list and a test of the benchmark instance toy.0.5,
		written by hand (lists on one line)."""
		groups = load_json(os.path.join(self.qvbs, "groups.json"))
		groups["kinds"].append({"id": "challenge", "name": "Challenge", "description": "..."})
		groups["groups"].append({"id": "challenge:x", "kind": "challenge", "name": "X"})
		write_json(os.path.join(self.qvbs, "groups.json"), groups)
		os.makedirs(os.path.join(self.qvbs, "regression", "models"))
		write_json(os.path.join(self.qvbs, "regression", "models", "index.json"), [])
		text = ('{\n\t"qvbs-schema": "regression/1",\n\t"tests": [\n\t\t{\n\t\t\t"id": "existing",\n\t\t\t"name": "Existing",\n'
			'\t\t\t"challenges": ["challenge:x"],\n\t\t\t"instance": "toy.0.5",\n\t\t\t"property": "goal",\n\t\t\t"checks": "...",\n'
			'\t\t\t"submitter": { "name": "Ann Tester" },\n\t\t\t"added": "2026-12-10"\n\t\t}\n\t]\n}\n')
		self.tests_path = os.path.join(self.qvbs, "regression", "tests.json")
		with open(self.tests_path, "w", encoding="utf-8", newline="") as f:
			f.write(text)
		return text

	def add_regression_model(self, mid="tiny", method="exact"):
		self.space.new_model(mid, collection="regression")
		folder = os.path.join(self.qvbs, "regression", "models", mid)
		shutil.copyfile(os.path.join(FIXTURES, "models", "toy", "toy.jani"), os.path.join(folder, "toy.jani"))
		d = self.draft(mid)
		d["groups"] = ["challenge:x"]
		d["instances"][0]["reference-results"] = [{"property": "goal", "value": {"num": "1", "den": "2", "approx": 0.5}, "method": method, "tool": {"name": "Storm"}}]
		self.space.work(mid).save_draft(d)
		return folder

	@staticmethod
	def new_test(tid, instance, **kw):
		return dict({"id": tid, "name": tid, "challenges": ["challenge:x"], "instance": instance, "property": "goal", "checks": "...",
			"submitter": {"name": "A. Author"}, "added": "2026-12-11"}, **kw)

	def test_regression_model_and_tests(self):
		before = self.regression_setup()
		folder = self.add_regression_model()
		self.assertTrue(os.path.isfile(os.path.join(folder, "model.json")))
		self.assertEqual(load_json(os.path.join(self.qvbs, "regression", "models", "index.json")), [])  # until it is submitted
		self.assertEqual(load_json(os.path.join(self.qvbs, "models", "index.json")), ["explicit-toy", "toy"])
		self.assertEqual([(m["folder"], m["collection"]) for m in self.space.models()], [("tiny", "regression")])
		with self.assertRaises(ValueError):
			self.space.new_model("toy", collection="regression")  # model ids are unique over both collections
		tests = [self.new_test("tiny-goal", "tiny.0.5", pitfalls=[{"value": 0, "cause": "..."}]), self.new_test("toy-goal", "toy.0.5")]
		self.space.save_tests(tests)
		with open(self.tests_path, encoding="utf-8", newline="") as f:
			self.assertEqual(f.read(), before)  # kept in the state file until the model is submitted
		self.assertEqual(self.space.tests(), tests)
		with self.assertRaises(ValueError):
			self.space.save_tests([self.new_test("existing", "tiny.0.5")])  # the id of a test that is not the helper's
		result = self.s.check(self.space, self.s.Stage(), "tiny")
		self.assertEqual((result["errors"], result["test_errors"]), ([], []))
		self.assertIn("shape", load_json(os.path.join(folder, "model.json"))["properties"][0])  # derived, in the clone
		# A second model, not submitted: the submission of tiny leaves it out of the shared files.
		self.add_regression_model("small")
		self.space.save_new_groups([{"id": "challenge:y", "kind": "challenge", "name": "Y"}, {"id": "challenge:z", "kind": "challenge", "name": "Z"}])
		tests[0]["challenges"] = ["challenge:x", "challenge:y"]
		self.space.save_tests(tests + [self.new_test("small-goal", "small.0.5", challenges=["challenge:z"])])
		paths = self.space.submit_files("tiny")
		self.assertEqual(paths, ["qvbs/regression/models/tiny", "qvbs/regression/models/index.json", "qvbs/regression/tests.json", "qvbs/groups.json"])
		self.assertEqual(load_json(os.path.join(self.qvbs, "regression", "models", "index.json")), ["tiny"])
		with open(self.tests_path, encoding="utf-8", newline="") as f:
			after = f.read()
		self.assertTrue(after.startswith(before[:before.index("\n\t\t}") + 4]))  # the other tests keep their text
		self.assertEqual([t["id"] for t in load_json(self.tests_path)["tests"]], ["existing", "tiny-goal", "toy-goal"])  # not small-goal
		self.assertIn('\t\t\t"challenges": ["challenge:x", "challenge:y"],\n', after[len(before) - 10:])  # in the style of the file
		group_ids = [g["id"] for g in load_json(os.path.join(self.qvbs, "groups.json"))["groups"]]
		self.assertIn("challenge:y", group_ids)
		self.assertNotIn("challenge:z", group_ids)  # used only by the model not submitted
		self.assertEqual(self.space.submit_files("tiny"), paths)  # again (e.g. after review comments): the same
		self.assertEqual([t["id"] for t in load_json(self.tests_path)["tests"]], ["existing", "tiny-goal", "toy-goal"])
		shutil.rmtree(os.path.join(self.qvbs, "regression", "models", "small"))
		self.space.save_tests(tests)
		c = validate.Checker(self.qvbs, deep=True, check_links=False)  # the clone as the maintainers check it
		c.run()
		self.assertEqual(c.errors, [])
		# The export has the regression model and its tests.
		with zipfile.ZipFile(io.BytesIO(self.s.export_zip(self.space, "tiny"))) as z:
			self.assertIn("qvbs/regression/models/tiny/model.json", z.namelist())
			self.assertEqual([t["id"] for t in json.loads(z.read("qvbs/regression/new-tests.json"))["tests"]], ["tiny-goal", "toy-goal"])

	def test_old_state_with_test_ids(self):
		"""A state file of before 2026-12-16 lists the ids of the helper's tests in regression/tests.json."""
		self.regression_setup()
		self.add_regression_model()
		state = load_json(self.space.state_path())
		write_json(self.space.state_path(), dict(state, tests=["existing"]))
		self.assertEqual([t["id"] for t in self.space.tests()], ["existing"])
		self.assertEqual(self.space.tests()[0]["instance"], "toy.0.5")

	def test_regression_test_problems(self):
		self.regression_setup()
		self.add_regression_model(method="claimed")
		self.space.save_tests([self.new_test("tiny-goal", "tiny.0.5"), self.new_test("toy-goal", "toy.0.5")])
		shutil.rmtree(os.path.join(self.qvbs, "models", "toy"))  # a sparse clone without the benchmark model
		result = self.s.check(self.space, self.s.Stage(), "tiny")
		self.assertTrue(any("tiny-goal" in e and "not exact" in e for e in result["test_errors"]), result["test_errors"])
		self.assertTrue(any("toy-goal" in e and "git sparse-checkout add qvbs/models/toy" in e for e in result["test_errors"]), result["test_errors"])
		self.assertFalse(any("tests.json" in e for e in result["errors"]))

	def test_regression_in_folder_mode(self):
		work = os.path.join(self.tmp, "work")
		os.makedirs(work)
		space = self.s.Workspace(work)
		space.new_model("tiny", collection="regression")
		shutil.copyfile(os.path.join(FIXTURES, "models", "toy", "toy.jani"), os.path.join(work, "tiny", "toy.jani"))
		d = self.draft("tiny")
		d["groups"] = ["challenge:end-components"]  # folder mode: the groups of the repository
		d["instances"][0]["reference-results"] = [{"property": "goal", "value": {"num": "1", "den": "2", "approx": 0.5}, "method": "exact", "tool": {"name": "Storm"}}]
		space.work("tiny").save_draft(d)
		tests = [self.new_test("tiny-goal", "tiny.0.5"), self.new_test("toy-goal", "toy.0.5")]
		space.save_tests(tests)
		self.assertEqual(load_json(os.path.join(work, "regression.json")), {"models": ["tiny"], "tests": tests})
		self.assertEqual([(m["folder"], m["collection"]) for m in space.models()], [("tiny", "regression")])
		stage = self.s.Stage()
		result = self.s.check(space, stage, "tiny")
		self.assertEqual(result["errors"], [])  # no benchmark model is staged, and that is fine
		self.assertTrue(any("toy-goal" in e and "clone" in e for e in result["test_errors"]), result["test_errors"])
		self.assertTrue(os.path.isfile(os.path.join(stage.root, "regression", "models", "tiny", "model.json")))
		with zipfile.ZipFile(io.BytesIO(self.s.export_zip(space))) as z:
			names = z.namelist()
			self.assertIn("qvbs/regression/models/tiny/model.json", names)
			self.assertNotIn("qvbs/regression/models/tiny/regression.json", names)
			self.assertEqual(json.loads(z.read("qvbs/regression/new-tests.json"))["tests"], tests)

	def test_jani_fields(self):
		a = self.s.analyse_jani(os.path.join(FIXTURES, "models", "toy", "toy.jani"))
		self.assertEqual(a["formalisms"], ["mdp", "pmdp"])
		self.assertEqual({p["name"]: p["types"] for p in a["properties"]}["goal"], ["prob-reach"])
		reward = {"op": "filter", "fun": "values", "states": {"op": "initial"}, "values": {"op": "Emin", "exp": "r", "reach": "goal"}}
		shape = self.s.jani_shape(reward, "mdp")
		self.assertEqual(self.s.fitting_types(reward, shape), ["exp-reward", "exp-time", "exp-steps"])

	def test_new_groups_go_into_groups_json(self):
		path = os.path.join(self.qvbs, "groups.json")
		with open(path, "rb") as f:
			before = f.read()
		self.space.save_new_groups([{"id": "family:toys", "kind": "family", "name": "Toys"}])
		with open(path, "rb") as f:
			self.assertEqual(f.read(), before)  # until a model that uses it is submitted
		self.assertEqual(self.space.new_groups(), [{"id": "family:toys", "kind": "family", "name": "Toys"}])
		ids = ["family:toy", "family:toys", "suite:fixtures", "suite:fixtures-explicit"]
		self.assertEqual([g["id"] for g in self.space.groups()["groups"]], ids)
		folder = self.add_model()
		self.space.work("toy-submit").save_draft(dict(self.draft(), groups=["family:toys"]))
		self.assertIn("qvbs/groups.json", self.space.submit_files("toy-submit"))
		self.assertEqual([g["id"] for g in load_json(path)["groups"]], ids)

	def test_sparse_clone_without_qvbs(self):
		top = os.path.join(self.tmp, "fresh")  # git clone --sparse, before git sparse-checkout set
		os.makedirs(os.path.join(top, ".git", "info"))
		with open(os.path.join(top, ".git", "info", "sparse-checkout"), "w") as f:
			f.write("/*\n!/*/\n")
		warning = self.s.Workspace(top).folder_warning()
		self.assertIn("git sparse-checkout set qvbs/models/new-model qvbs/regression/models/new-model", warning)

	def test_sparse_clone(self):
		os.remove(os.path.join(self.qvbs, "models", "index.json"))  # a sparse clone without any model folder
		with self.assertRaises(ValueError) as e:
			self.space.new_model("toy-submit")
		self.assertIn("git sparse-checkout add qvbs/models/new-model qvbs/regression/models/new-model", str(e.exception))
		write_json(os.path.join(self.qvbs, "models", "index.json"), ["explicit-toy", "toy"])
		with open(os.path.join(self.clone, ".git", "info", "sparse-checkout"), "w") as f:
			f.write("/*\n!/*/\n/qvbs/\n!/qvbs/*/\n/qvbs/models/\n!/qvbs/models/*/\n/qvbs/models/other/\n")
		self.add_model()
		self.assertTrue(self.space.models()[0]["outside_sparse"])
		with open(os.path.join(self.clone, ".git", "info", "sparse-checkout"), "a") as f:
			f.write("/qvbs/models/toy-submit/\n")
		self.assertFalse(self.space.models()[0]["outside_sparse"])

	def test_wrong_folders(self):
		self.assertIn("one folder up", self.s.Workspace(self.qvbs).folder_warning())
		self.assertEqual(self.s.Workspace(self.qvbs).folders(), [])
		other = os.path.join(self.tmp, "other-repo")
		os.makedirs(os.path.join(other, ".git"))
		self.assertIn("top folder", self.s.Workspace(other).folder_warning())  # another repository
		self.assertEqual(self.s.Workspace(other).folders(), [])
		empty = os.path.join(self.tmp, "empty")
		self.assertEqual((self.s.Workspace(empty).mode(), self.s.Workspace(empty).folder_warning()), ("folder", ""))


class RealDataTest(unittest.TestCase):
	def test_benchmark_set_is_valid(self):
		c = validate.Checker(QVBS_ROOT, deep=False, check_links=False)
		c.run()
		self.assertEqual(c.errors, [])


if __name__ == "__main__":
	unittest.main()
