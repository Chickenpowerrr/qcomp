"""Convert explicit-state DRN files to UMB with exact (rational) values, using the storm command-line tool.

Runs INSIDE the stormpy Docker image (called by import_pguide.py):
  python3 drn_to_umb.py [--prop PROPERTY] SRC1.drn[.gz] DST1.umb [SRC2 DST2 ...]
Prints one JSON line per file: {"src", "dst", "ok", "states", "transitions", "choices", "labels", "storm", "error"?}.

Each conversion is checked by reading the UMB file back with --exact: the model information (states, transitions,
choices, reward models, labels) must equal that of the DRN file, and so must the exact result of PROPERTY, if given.
stormpy 2.0.0 cannot write rational values to UMB, but the storm CLI can (--exact --exportbuild). Doubles are
not an option anyway: tiny probabilities (e.g. 1e-313 in airportA) underflow and give invalid UMB files.
"""

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

TIMEOUT = 1800


def storm(args):
	p = subprocess.run(["storm"] + args, capture_output=True, text=True, timeout=TIMEOUT)
	if p.returncode != 0 or "ERROR" in p.stdout:
		err = [l for l in (p.stdout + p.stderr).splitlines() if "ERROR" in l or "xception" in l]
		raise RuntimeError((err or ["storm exited with %d" % p.returncode])[-1].strip())
	return p.stdout


def model_info(out):
	"""The model information block Storm prints, plus the result line, without timings."""
	start = out.find("Model type:")
	end = out.find("---", start + 1) if start >= 0 else -1
	info = out[start:end] if start >= 0 else ""
	result = re.findall(r"^Result \(for initial states\): (.*)$", out, re.M)
	return info.strip(), (result[0].strip() if result else None)


def count(info, key):
	m = re.search(r"^%s:\s*(\d+)" % key, info, re.M)
	return int(m.group(1)) if m else None


def convert(src, dst, prop, tmp):
	if src.endswith(".gz"):
		plain = os.path.join(tmp, os.path.basename(src)[:-3])
		with gzip.open(src, "rb") as s, open(plain, "wb") as d:
			shutil.copyfileobj(s, d)
		src = plain
	extra = ["--prop", prop] if prop else []
	before = model_info(storm(["--explicit-drn", src, "--exact", "--exportbuild", dst] + extra))
	after = model_info(storm(["--explicit-umb", dst, "--exact"] + extra))
	out = {"ok": before == after, "states": count(before[0], "States"), "transitions": count(before[0], "Transitions"),
		"choices": count(before[0], "Choices"), "labels": re.findall(r"^\s+\*\s+(\S+)", before[0], re.M)}
	if before[0] != after[0]:
		out["error"] = "UMB file read back with different model information"
	elif before[1] != after[1]:
		out["error"] = "UMB file gives a different exact result"
	return out


def main(args):
	prop = None
	if args[:1] == ["--prop"]:
		prop, args = args[1], args[2:]
	version = re.search(r"Storm\s+(\S+)", subprocess.run(["storm", "--version"], capture_output=True, text=True).stdout)
	for src, dst in zip(args[0::2], args[1::2]):
		out = {"src": src, "dst": dst, "storm": version.group(1) if version else None}
		tmp = tempfile.mkdtemp()
		try:
			out.update(convert(src, dst, prop, tmp))
		except Exception as e:  # report and continue with the next file
			out.update(ok=False, error="%s: %s" % (type(e).__name__, str(e)[:300]))
		finally:
			shutil.rmtree(tmp, ignore_errors=True)
		print(json.dumps(out), flush=True)


if __name__ == "__main__":
	main(sys.argv[1:])
