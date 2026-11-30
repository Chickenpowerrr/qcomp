"""Add a property to a JANI file, or convert a PRISM model with a property to JANI, and compute the property's
exact value with Storm.

Runs INSIDE the stormpy Docker image (called by import_lra.py and similar importers):
  python3 prop_worker.py add     --jani IN.jani  --prop 'R{"r"}max=? [ S ]' --name lra_r_max --out OUT.jani [--constants K=5]
  python3 prop_worker.py convert --prism IN.prism --prop '...'              --name lra_r_max --out OUT.jani [--constants K=5]
'add' appends the property, as Storm writes it in JANI, to the JANI file (the model part is unchanged).
Prints one JSON object: {"ok", "value"?, "approx"?, "states"?, "error"?}. The value is computed with
'storm --exact'; rationals are given as "num/den" strings.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile

import stormpy


def exact_value(jani, name, constants, timeout):
	cmd = ["storm", "--jani", jani, "--janiproperty", name, "--exact"]
	if constants:
		cmd += ["--constants", constants]
	try:
		out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
	except subprocess.TimeoutExpired:
		return {"value-error": "timeout after %d s" % timeout}
	res = {}
	m = re.search(r"Result \(for initial states\): (\S+)(?: \(approx\. ([^)]+)\))?", out)
	if not m:
		err = re.search(r"ERROR[^\n]*", out)
		return {"value-error": err.group(0)[:300] if err else "no result"}
	res["value"] = m.group(1)
	if m.group(2):
		res["approx"] = m.group(2)
	st = re.search(r"States:\s+(\d+)", out)
	if st:
		res["states"] = int(st.group(1))
	return res


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("mode", choices=["add", "convert"])
	ap.add_argument("--jani")
	ap.add_argument("--prism")
	ap.add_argument("--prop", required=True)
	ap.add_argument("--name", required=True)
	ap.add_argument("--out", required=True)
	ap.add_argument("--constants", default="")
	ap.add_argument("--timeout", type=int, default=600)
	args = ap.parse_args()
	out = {"ok": False}
	try:
		if args.mode == "convert":
			prog = stormpy.parse_prism_program(args.prism)
			props = stormpy.parse_properties('"%s": %s' % (args.name, args.prop), prog)
			jani, jprops = prog.to_jani(props)
			stormpy.io.export_jani_to_file(args.out, jani, jprops, check_valid=False, compact=False)
		else:
			prog, _ = stormpy.parse_jani_model(args.jani)
			props = stormpy.parse_properties('"%s": %s' % (args.name, args.prop), prog)
			tmp = tempfile.mktemp(suffix=".jani")
			stormpy.io.export_jani_to_file(tmp, prog, props, check_valid=False, compact=False)
			exported = json.load(open(tmp))
			original = json.load(open(args.jani, encoding="utf-8-sig"))
			prop = next(p for p in exported["properties"] if p["name"] == args.name)
			original["properties"] = [p for p in original.get("properties", []) if p["name"] != args.name] + [prop]
			needed = [f for f in exported.get("features", []) if f not in original.get("features", [])]
			if needed:
				out["features-added"] = needed
				original["features"] = original.get("features", []) + needed
			with open(args.out, "w", encoding="utf-8") as f:
				json.dump(original, f, ensure_ascii=False, indent="\t")
		out.update(exact_value(args.out, args.name, args.constants, args.timeout))
		out["ok"] = True
	except Exception as e:  # report instead of crashing
		out["error"] = "%s: %s" % (type(e).__name__, str(e)[:400])
	print(json.dumps(out))


if __name__ == "__main__":
	main()
