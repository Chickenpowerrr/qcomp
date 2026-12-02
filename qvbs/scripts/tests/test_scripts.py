"""Tests for the QVBS 2 scripts.

Run from the repository root:  python -m unittest discover -s qvbs/scripts/tests -v
Needs the 'jsonschema' package (qvbs/scripts/requirements.txt); the tests of characteristics_worker.py also need numpy
and scipy, as in the Docker image qvbs-characteristics, and are skipped without them.
"""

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
		self.assertEqual(inst["toy.0.5"]["files"][1]["requires"], ["jani", "jani:multi-objective-properties"])

		# A UMB-only model hosted elsewhere.
		f = inst["explicit-toy"]["files"][0]
		self.assertEqual((f["format"], f["url"], "path" in f), ("umb", "https://zenodo.org/records/0000000/files/explicit-toy.umb", False))
		self.assertEqual([pf["language"] for pf in f["property-files"]], ["prism", "modest"])

		# Ancestor groups are included.
		self.assertIn("suite:fixtures", inst["explicit-toy"]["groups"])

		props = {p["name"]: p for p in inst["toy.0.5"]["properties"]}
		self.assertEqual(props["goal"]["reference"]["medal"], "gold")
		self.assertTrue(props["goal"]["cross-validated"])  # ToolA exact and ToolB agree within 1e-6
		self.assertEqual(props["steps"]["reference"]["medal"], "bronze")  # a modeller's claim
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
			m["instances"][0]["reference-results"].append({"property": "goal", "value": {"function": "q/(1+q)"}, "method": "exact",
				"witness": {"q": 0.5}, "tool": {"name": "ToolA"}})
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
		self.assertError(self.check(deep=False), "catalogue.json: out of date")  # it lists the sizes of the model's files
		build_catalogue.main(["--root", self.root])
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
			self.assertEqual(build_catalogue.file_sizes(tmp), {"bin.umb": 7, "crlf.txt": 4, "lf.txt": 4})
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
		# Two states, 0 -> 1 with a = 0.2 and 1 -> 0 with b = 0.3: eigenvalues 1 and 1 - a - b = 0.5, so the relaxation
		# time is 1 / (a + b) = 2. The limit is (b, a) / (a + b) = (0.6, 0.4); from state 0 the distance after t steps is
		# 0.4 * 0.5^t, which is at most 1e-6 from t = 19 on.
		P, comp, leaves, succ = self.chain([[0.8, 0.2], [0.3, 0.7]])
		self.assertEqual(self.w.spectral(P, comp, leaves, succ), {"relaxation-time": 2.0})
		self.assertEqual(self.w.mixing(P, comp, leaves, succ, [0], 1000, 10), ({"mixing-time": 19}, None))

	def test_transient_states(self):
		# 0 stays with 1/2 and moves to the absorbing state 1 otherwise: transient spectral radius 1/2, relaxation time 2,
		# and the distance 0.5^t is at most 1e-6 from t = 20 on.
		P, comp, leaves, succ = self.chain([[0.5, 0.5], [0, 1]])
		self.assertEqual(self.w.spectral(P, comp, leaves, succ), {"transient-spectral-radius": 0.5, "relaxation-time": 2.0})
		self.assertEqual(self.w.mixing(P, comp, leaves, succ, [0], 1000, 10), ({"mixing-time": 20}, None))

	def test_periodic_chain_has_no_mixing_time(self):
		P, comp, leaves, succ = self.chain([[0, 1], [1, 0]])
		self.assertEqual(self.w.spectral(P, comp, leaves, succ), {"relaxation-time": 1.0})  # only roots of unity
		self.assertEqual(self.w.mixing(P, comp, leaves, succ, [0], 1000, 10), ({}, "no mixing time: a periodic bottom SCC is reached"))

	def test_uniformised_ctmc(self):
		# Rates 0 -> 1: 2 and 1 -> 0: 3. Uniformised with q = 3: P = [[1/3, 2/3], [1, 0]], eigenvalues 1 and -2/3, so the
		# relaxation time is 1 / (1 - 2/3) = 3. The self-loop of state 0 makes the chain aperiodic.
		P = self.w.chain_matrix(2, [0, 1], [1, 0], [2.0, 3.0], [2.0, 3.0])
		self.assertEqual(P.toarray().round(12).tolist(), [[round(1 / 3, 12), round(2 / 3, 12)], [1.0, 0.0]])
		succ = self.w.matrix_successors(P)
		self.assertEqual(self.w.bscc_period([0, 1], succ), 1)
		self.assertEqual(self.w.spectral(P, [0, 0], [True], succ), {"relaxation-time": 3.0})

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

	def test_distances_and_entropy(self):
		succ = [[1, 2], [3], [3], [3]]
		depth, mean = self.w.bfs_distances(succ, [0])
		self.assertEqual((depth, mean), (2, (0 + 1 + 1 + 2) / 4))
		self.assertEqual(self.w.branching_entropy([1.0]), 0)
		self.assertAlmostEqual(self.w.branching_entropy([0.25] * 4), 2.0)
		self.assertAlmostEqual(self.w.branching_entropy([0.5, 0.5, 0.0]), 1.0)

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

	def test_known_states(self):
		from qvbs_common import known_states
		self.assertEqual(known_states({"characteristics": [{"states": 10}, {"states": 12}]}), 12)
		self.assertEqual(known_states({"characteristics": [{"states": "∞"}]}), float("inf"))
		self.assertIsNone(known_states({}))


class CertificationTest(unittest.TestCase):
	DRN = """// Exported by storm
@type: MDP
@value_type: rational
@parameters

@reward_models
cost
@nr_states
3
@nr_choices
4
@model
state 0 [1] init
	action 0 [0]
		1 : 1/2
		2 : 1/2
	action 1 [2]
		2 : 1
state 1 [0] goal
	action 0 [0]
		1 : 1
state 2 [0] goal
	action 0 [0]
		2 : 1
"""

	def setUp(self):
		self.tmp = tempfile.mkdtemp()
		self.drn = os.path.join(self.tmp, "m.drn")
		with open(self.drn, "w") as f:
			f.write(self.DRN)

	def tearDown(self):
		shutil.rmtree(self.tmp)

	def cert(self, **changes):
		c = {"kind": "reachability-reward", "direction": "min", "reward-model": "cost",
			"target": {"label": '"goal"', "states": [1, 2]}, "choice-rewards": ["1", "3", "0", "0"],
			"lower": {"values": ["1", "0", "0"], "ranks": ["inf", "inf", "inf"]},
			"upper": {"values": ["1", "0", "0"], "ranks": [1, 0, 0]}}
		c.update(changes)
		return c

	def convert(self, cert):
		import cert_worker
		cem, txt = os.path.join(self.tmp, "m.cem"), os.path.join(self.tmp, "c.txt")
		init, choices = cert_worker.convert(cert_worker.parse_drn(self.drn), cert, cem, txt)
		with open(cem) as f1, open(txt) as f2:
			return init, choices, f1.read().splitlines(), f2.read().splitlines()

	def test_conversion_to_checker_formats(self):
		init, choices, cem, txt = self.convert(self.cert())
		self.assertEqual((init, choices), (0, 4))
		# state reward + action reward per choice, successors with exact probabilities
		self.assertEqual(cem, ["3 4", "0 0 (1 1/2) (2 1/2) 1", "0 1 (2 1) 3", "1 0 (1 1) 0", "2 0 (2 1) 0"])
		self.assertEqual(txt, ["reachrew min 2 1 2 vectors", "0 1 inf 1 1", "1 0 inf 0 0", "2 0 inf 0 0"])

	def test_rewards_and_targets_come_from_the_model(self):
		with self.assertRaises(ValueError):
			self.convert(self.cert(**{"choice-rewards": ["0", "0", "0", "0"]}))
		with self.assertRaises(ValueError):
			self.convert(self.cert(target={"label": '"goal"', "states": [1]}))
		# targets given by a variable expression cannot be recomputed from labels: Storm's states are used
		self.assertEqual(self.convert(self.cert(target={"label": "(x = 1)", "states": [1, 2]}))[3][0], "reachrew min 2 1 2 vectors")

	def test_until_and_steps(self):
		# P(a U goal) with a only in state 0: nothing to make absorbing here, but with a = {} state 0 is absorbing
		reach = {"kind": "reachability-probability", "direction": "max", "target": {"label": '"goal"', "states": [1, 2]},
			"lower": {"values": ["1", "1", "1"], "ranks": [1, 0, 0]}, "upper": {"values": ["1", "1", "1"]}}
		cem = self.convert(dict(reach, constraint={"label": "(x = 1)", "states": [0]}))[2]
		self.assertEqual(cem[1:3], ["0 0 (1 1/2) (2 1/2) 0", "0 1 (2 1) 0"])
		cem = self.convert(dict(reach, constraint={"label": "(x = 2)", "states": []}))[2]
		self.assertEqual(cem[0:2], ["3 3", "0 0 (0 1) 0"])
		# a label that occurs in no state cannot be evaluated: Storm's states are used
		self.convert(dict(reach, constraint={"label": '!"unknown"', "states": [0]}))
		# expected steps: Storm's implicit reward model "time" with reward 1 per choice
		cem = self.convert(self.cert(**{"reward-model": "time", "choice-rewards": ["1", "1", "1", "1"]}))[2]
		self.assertEqual([l.split()[-1] for l in cem[1:]], ["1", "1", "1", "1"])
		with self.assertRaises(ValueError):
			self.convert(self.cert(**{"reward-model": "time", "choice-rewards": ["2", "1", "1", "1"]}))

	def test_label_expressions(self):
		from cert_worker import eval_label_expression as ev
		self.assertTrue(ev('"a" & !"b"', {"a"}))
		self.assertTrue(ev('("a" | "b") & true', {"b"}))
		self.assertFalse(ev('!("a")', {"a"}))
		with self.assertRaises(ValueError):
			ev("(s = 5)", set())

	def test_certified_values(self):
		from certify import certified_value, contradicts
		self.assertEqual(certified_value("75", "75"), 75)
		self.assertEqual(certified_value("49/128", "49/128"), {"num": "49", "den": "128", "approx": 0.3828125})
		self.assertEqual(certified_value("inf", "inf"), "∞")
		self.assertIsNone(certified_value("1", "inf"))
		v = certified_value("1/3", "2/3")
		from fractions import Fraction
		self.assertLessEqual(Fraction(v["lower"]), Fraction(1, 3))  # rounded outward
		self.assertGreaterEqual(Fraction(v["upper"]), Fraction(2, 3))
		self.assertFalse(contradicts("49/128", "49/128", {"num": "49", "den": "128", "approx": 0.3828125}))
		self.assertTrue(contradicts("49/128", "49/128", {"num": "50", "den": "128", "approx": 0.39}))
		self.assertFalse(contradicts("1/3", "1/3", 0.3333333333))
		self.assertTrue(contradicts("1/3", "1/3", 0.34))
		self.assertFalse(contradicts("1/3", "1/2", {"lower": 0.4, "upper": 0.6}))
		self.assertTrue(contradicts("inf", "inf", 5))


@unittest.skipUnless(os.path.isdir(os.path.join(QVBS_ROOT, "models")), "no migrated data")
class RealDataTest(unittest.TestCase):
	def test_benchmark_set_is_valid(self):
		c = validate.Checker(QVBS_ROOT, deep=False, check_links=False)
		c.run()
		self.assertEqual(c.errors, [])


if __name__ == "__main__":
	unittest.main()
