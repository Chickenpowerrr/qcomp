"""Tests for the QVBS 2 scripts.

Run from the repository root:  python -m unittest discover -s qvbs/scripts/tests -v
Needs the 'jsonschema' package (qvbs/scripts/requirements.txt).
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import build_catalogue  # noqa: E402
import validate  # noqa: E402
from qvbs_common import QVBS_ROOT, load_json, write_json, values_agree  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")


class FixtureTest(unittest.TestCase):
	"""Each test works on a fresh copy of the fixture root with a freshly built catalogue."""

	def setUp(self):
		self.tmp = tempfile.mkdtemp()
		self.root = os.path.join(self.tmp, "qvbs")
		shutil.copytree(FIXTURES, self.root)
		build_catalogue.main(["--root", self.root])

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
		build_catalogue.main(["--root", self.root])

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
		self.assertEqual(inst["toy.0.5"]["files"][1]["requires"], ["jani", "jani:tradeoff-properties"])

		# A UMB-only model hosted elsewhere.
		f = inst["explicit-toy"]["files"][0]
		self.assertEqual((f["format"], f["url"], "path" in f), ("umb", "https://zenodo.org/records/0000000/files/explicit-toy.umb", False))
		self.assertEqual([pf["language"] for pf in f["property-files"]], ["prism", "modest"])

		# Ancestor groups are included.
		self.assertIn("suite:fixtures", inst["explicit-toy"]["groups"])

		props = {p["name"]: p for p in inst["toy.0.5"]["properties"]}
		self.assertEqual(props["goal"]["reference"]["medal"], "gold")
		self.assertTrue(props["goal"]["cross-validated"])  # ToolA exact and ToolB agree within 1e-6
		self.assertEqual(props["steps"]["reference"]["medal"], "claimed")
		self.assertTrue(props["steps"]["claimed"])
		self.assertIn("goal_vs_steps", props)
		self.assertNotIn("reference", props["goal_vs_steps"])

		goal25 = {p["name"]: p for p in inst["toy.0.25"]["properties"]}["goal"]
		self.assertEqual(goal25["reference"]["medal"], "silver")
		self.assertFalse(goal25["cross-validated"])
		self.assertEqual(inst["explicit-toy"]["properties"][0]["reference"]["medal"], "platinum")

	def test_values_agree(self):
		self.assertTrue(values_agree({"num": "1", "den": "2", "approx": 0.5}, {"num": "2", "den": "4", "approx": 0.5}))
		self.assertFalse(values_agree({"num": "1", "den": "3", "approx": 0.333}, {"num": "1", "den": "2", "approx": 0.5}))
		self.assertTrue(values_agree({"lower": 0.1, "upper": 0.2}, 0.15))
		self.assertFalse(values_agree({"lower": 0.1, "upper": 0.2}, 0.3))
		self.assertTrue(values_agree("∞", "∞"))
		self.assertFalse(values_agree(True, 1))

	# ------------------------------------------------------------ errors are caught

	def test_derived_jani_model_must_match(self):
		path = os.path.join(self.root, "models", "toy", "toy.multi.jani")
		j = load_json(path)
		j["variables"][0]["type"]["upper-bound"] = 3
		write_json(path, j)
		self.assertError(self.check(), "model part differs")

	def test_stale_catalogue(self):
		path = os.path.join(self.root, "models", "toy", "model.json")
		m = load_json(path)
		m["name"] = "Renamed"
		write_json(path, m)
		self.assertError(self.check(), "out of date")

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


class MigrationRulesTest(unittest.TestCase):
	"""The classification of QVBS 1 notes agreed by the maintainers."""

	def test_classify(self):
		from migrate_v1 import classify
		interval = {"lower": 0.1, "upper": 0.2}
		cases = [
			("Storm/exact", 0.5, "exact"),
			("Storm/dd/bisim/exact", 0.5, "exact"),
			("Storm/exact/vi", 0.5, "iterative-unsound"),
			("Storm/sound", 0.5, "interval-float"),
			("Storm", interval, "interval-float"),
			("mcsta", interval, "interval-float"),
			("Storm", 0.5, "iterative-unsound"),
			("PRISM", 0.5, "iterative-unsound"),
		]
		for note, value, method in cases:
			tool, got, review = classify(note, value)
			self.assertEqual((note, got, review), (note, method, None))


@unittest.skipUnless(os.path.isdir(os.path.join(QVBS_ROOT, "models")), "no migrated data")
class RealDataTest(unittest.TestCase):
	def test_benchmark_set_is_valid(self):
		c = validate.Checker(QVBS_ROOT, deep=False, check_links=False)
		c.run()
		self.assertEqual(c.errors, [])


if __name__ == "__main__":
	unittest.main()
