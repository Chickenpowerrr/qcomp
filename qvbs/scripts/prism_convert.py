"""Convert PRISM and PRISM-games models into the formats tools read: JANI (parametric models) or UMB (POMDPs, games).

Runs INSIDE the stormpy Docker image (called by convert_prism.py):
  python3 prism_convert.py JOBS.json
JOBS.json is a list of jobs; all paths are inside the container:
  {"kind": "jani", "src": "m.pm", "props": "m.props", "dst": "m.jani", "check": [{"constants": "N=3", "properties": ["p1"]}, ...]}
      storm-conv to JANI. Checked with storm-pars for each entry of "check": the PRISM and the JANI file must give the
      same model information (states, transitions, choices, rewards, labels) and the same solution functions for its
      "properties" (unbounded =? properties of pMCs).
  {"kind": "umb", "src": "m.prism", "props": "m.props", "dst": "m.umb", "constants": "N=3", "choice-labels": false}
      storm --buildfull --exact --exportbuild. Checked by reading the UMB file back: same model information.
Prints one JSON line per job: {"dst", "ok", "states", "transitions", "choices", "storm", "error"?}.
"""

import json
import re
import subprocess
import sys

TIMEOUT = 1800


def run(cmd):
	p = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
	fatal = [l for l in (p.stdout + p.stderr).splitlines() if "terminate" in l]
	if p.returncode != 0 or fatal:
		raise RuntimeError((fatal or ["%s exited with %d" % (cmd[0], p.returncode)])[-1].strip())
	return p.stdout


def reward_line(line):
	"""Reward model names in a fixed order. PRISM's unnamed reward model is "default" in UMB and "default_reward_model" after storm-conv."""
	names = sorted({"(default)": "default", "default_reward_model": "default"}.get(n.strip(), n.strip()) for n in line.split(":", 1)[1].split(","))
	return "Reward Models:  " + ", ".join(names)


def info(out):
	"""Model information block and result lines, without timings."""
	start = out.find("Model type:")
	end = out.find("---", start + 1) if start >= 0 else -1
	block = out[start:end].strip() if start >= 0 else ""
	# Labels are listed in no fixed order; UMB names PRISM's unnamed reward model "default".
	lines = [reward_line(l) if l.startswith("Reward Models:") else l for l in block.splitlines()]
	block = "\n".join([l for l in lines if not l.startswith("   * ")] + sorted(l for l in lines if l.startswith("   * ")))
	return block, re.findall(r"^Result \(initial states\): (.*)$|^Result \(for initial states\): (.*)$", out, re.M)


def count(block, key):
	m = re.search(r"^%s:\s*(\d+)" % key, block, re.M)
	return int(m.group(1)) if m else None


def jani_job(job):
	run(["storm-conv", "--prism", job["src"], "--prop", job["props"], "--tojani", job["dst"]])
	first = None
	for chk in job.get("check") or [{"constants": "", "properties": []}]:
		if isinstance(chk, str):  # older job format: a constant definition, with "check-properties" for all of them
			chk = {"constants": chk, "properties": job.get("check-properties", [])}
		consts, names = chk["constants"], ",".join(chk["properties"])
		c = (["--constants", consts] if consts else []) + ["--buildfull", "--mode", "solutionfunction"]
		a = info(run(["storm-pars", "--prism", job["src"]] + (["--prop", job["props"], names] if names else []) + c))
		b = info(run(["storm-pars", "--jani", job["dst"]] + (["--janiproperty", names] if names else []) + c))
		if a[0] != b[0]:
			return {"ok": False, "error": "model information differs for %s" % (consts or "the model"), "prism": a[0], "jani": b[0]}
		if a[1] != b[1]:
			return {"ok": False, "error": "results differ for %s" % (consts or "the model")}
		if not a[0]:
			return {"ok": False, "error": "no model information for %s" % (consts or "the model")}
		first = first or a[0]
	return {"ok": True, "states": count(first, "States"), "transitions": count(first, "Transitions"), "choices": count(first, "Choices")}


def umb_job(job):
	extra = ["--buildchoicelab"] if job.get("choice-labels") else []
	consts = ["--constants", job["constants"]] if job.get("constants") else []
	a = info(run(["storm", "--prism", job["src"], "--prop", job["props"], "--buildfull", "--exact", "--exportbuild", job["dst"]] + consts + extra))
	b = info(run(["storm", "--explicit-umb", job["dst"], "--exact"] + extra))
	if not a[0] or a[0] != b[0]:
		return {"ok": False, "error": "UMB file read back with different model information", "prism": a[0], "umb": b[0]}
	return {"ok": True, "states": count(a[0], "States"), "transitions": count(a[0], "Transitions"), "choices": count(a[0], "Choices")}


def main(path):
	version = re.search(r"Storm\s+(\S+)", subprocess.run(["storm", "--version"], capture_output=True, text=True).stdout)
	for job in json.load(open(path)):
		out = {"dst": job["dst"], "storm": version.group(1) if version else None}
		try:
			out.update(jani_job(job) if job["kind"] == "jani" else umb_job(job))
		except Exception as e:  # report and continue with the next job
			out.update(ok=False, error="%s: %s" % (type(e).__name__, str(e)[:300]))
		print(json.dumps(out), flush=True)


if __name__ == "__main__":
	main(sys.argv[1])
