#!/usr/bin/env python3
"""Import the certified values of the TACAS 2025 artifact "Fixed Point Certificates for Reachability and Expected Rewards
in MDPs" (Chatterjee, Quatmann, Schaeffeler, Weininger, Winkler, Zilken; https://doi.org/10.5281/zenodo.14626585) as
Platinum reference results.

The artifact ran a modified Storm 1.9.0 on QComp benchmarks with '--exact --certificate' in two ways: exact policy
iteration ('ex-pi', an exact value) and rounded interval iteration ('fp-roundii 0.05', an interval). Storm exported the
model it built and the certificate, and the formally verified checker Cert (Isabelle/HOL) checked the certificate.
The artifact contains the logs of both, but not the certificates or the exported models.

For each instance and property, the value of a certificate that Cert accepted is imported: the exact one if there is
one, else the interval (rounded outward to floats). It replaces the earlier reference result, with which it is
compared; a reference run that no result names any more is removed. A value that contradicts the earlier result is not
imported but listed in the report. What Platinum means here is in DESIGN.md: the value is proved for the explicit model
Storm built; building that model from the PRISM or JANI file is not verified.

The logs are read from --logs (the folder reachcert/original/logs of the unpacked archive) or, by default, downloaded
from Zenodo with HTTP range requests (about 13 MB of the 429 MB archive).

	python qvbs/scripts/import_reachcert.py [--logs DIR] [--dry-run]
"""
import argparse
import io
import math
import os
import re
import sys
import urllib.request
import zipfile
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qvbs_common import QVBS_ROOT, load_json, write_json, write_report, model_ids, value_as_fraction, value_as_float, best_result, medal_of  # noqa: E402
import update_derived  # noqa: E402

sys.set_int_max_str_digits(0)

MARKER = "import_reachcert.py"
DOI = "https://doi.org/10.5281/zenodo.14626585"
ZIP_URL = "https://zenodo.org/records/14626586/files/reachcert.zip"
RECORD_URL = "https://zenodo.org/records/14626586"
LOG_DIR = "reachcert/original/logs/"
METHODS = [("topoexpi", "ex-pi"), ("topofproundii05", "fp-roundii 0.05")]  # preferred first
CHECKER = {"name": "Cert (reachcert)", "version": "TACAS 2025 artifact", "url": DOI, "verified": True}
LOG_PATTERN = re.compile(r"(cert|Storm\.exprt-)\.?(topoexpi|topofproundii05)\.(.+)\.run1\.log$")


class RangeFile(io.RawIOBase):
	"""A remote file read with HTTP range requests; one span can be fetched at once and is then served from memory."""
	def __init__(self, url):
		with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as r:
			self.size, self.url = int(r.headers["Content-Length"]), r.url
		self.pos, self.span, self.data = 0, 0, b""

	def fetch(self, start, end):
		req = urllib.request.Request(self.url, headers={"Range": "bytes=%d-%d" % (start, end - 1)})
		with urllib.request.urlopen(req, timeout=600) as r:
			return r.read()

	def preload(self, start, end):
		self.span, self.data = start, self.fetch(start, min(end, self.size))

	def seekable(self):
		return True

	def readable(self):
		return True

	def tell(self):
		return self.pos

	def seek(self, off, whence=0):
		self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
		return self.pos

	def readinto(self, b):
		n = min(len(b), self.size - self.pos)
		if n <= 0:
			return 0
		if self.span <= self.pos and self.pos + n <= self.span + len(self.data):
			d = self.data[self.pos - self.span:self.pos - self.span + n]
		else:
			d = self.fetch(self.pos, self.pos + n)
		b[:len(d)] = d
		self.pos += len(d)
		return len(d)


def download_logs():
	"""{file name: text} of the Cert and Storm logs of both methods, read from the archive on Zenodo."""
	f = RangeFile(ZIP_URL)
	z = zipfile.ZipFile(io.BufferedReader(f, buffer_size=1 << 16))
	members = [i for i in z.infolist() if i.filename.startswith(LOG_DIR) and LOG_PATTERN.match(os.path.basename(i.filename))]
	f.preload(min(i.header_offset for i in members),
		max(i.header_offset + 30 + len(i.filename) + 1024 + i.compress_size for i in members))
	return {os.path.basename(i.filename): z.read(i).decode("utf-8", "replace") for i in members}


def read_logs(folder):
	logs = {}
	for name in os.listdir(folder):
		if LOG_PATTERN.match(name):
			with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
				logs[name] = f.read()
	return logs


def round_float(x, down):
	"""x (a Fraction) as a float, rounded down or up."""
	f = float(x)
	if down and Fraction(f) > x:
		f = math.nextafter(f, -math.inf)
	if not down and Fraction(f) < x:
		f = math.nextafter(f, math.inf)
	return f


def certified(logs, bid, method):
	"""The certified result of benchmark 'bid' with one method, or None if Cert did not accept a certificate."""
	cert, storm = logs.get("cert.%s.%s.run1.log" % (method, bid)), logs.get("Storm.exprt-%s.%s.run1.log" % (method, bid))
	if not cert or not storm or "Certificate valid!" not in cert:
		return None
	value = re.search(r"Certified reachability (?:probability|reward): \[([^,\]]+), ([^\]]+)\]", storm)
	command = re.search(r"^Command:\s*(.*)$", storm, re.M)
	date = re.search(r"^Date: \w+ (\w+) +(\d+) [\d:]+ (\d{4})", storm, re.M)
	version = re.search(r"^Storm (\S+)", storm, re.M)
	checked = re.search(r"^Wallclock time:\s*([\d.]+)", cert, re.M)
	if not (value and command and date and version):
		return None
	months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
	return {"lower": value.group(1).strip(), "upper": value.group(2).strip(), "command": command.group(1).strip(),
		"date": "%s-%02d-%02d" % (date.group(3), months.index(date.group(1)) + 1, int(date.group(2))),
		"version": version.group(1), "checked": float(checked.group(1)) if checked else None}


def reference_value(lower, upper):
	"""The reference value of certified bounds: exact if they coincide, else an interval rounded outward; None for
	unbounded intervals."""
	if lower == "inf" and upper == "inf":
		return "∞"
	if "inf" in (lower, upper):
		return None
	lo, hi = Fraction(lower), Fraction(upper)
	if lo == hi:
		return lo.numerator if lo.denominator == 1 else {"num": str(lo.numerator), "den": str(lo.denominator), "approx": float(lo)}
	return {"lower": round_float(lo, True), "upper": round_float(hi, False)}


def contradicts(lower, upper, other):
	"""Whether an earlier reference value lies outside the certified bounds (floats with a relative margin of 1e-6)."""
	if other == "∞" or "inf" in (lower, upper):
		return (other == "∞") != (lower == upper == "inf")
	lo, hi = Fraction(lower), Fraction(upper)
	exact = value_as_fraction(other)
	if exact is not None or isinstance(other, int) and not isinstance(other, bool):
		exact = exact if exact is not None else Fraction(other)
		return not lo <= exact <= hi
	if isinstance(other, dict) and "lower" in other:
		return other["upper"] < float(lo) * (1 - 1e-6) - 1e-12 or other["lower"] > float(hi) * (1 + 1e-6) + 1e-12
	v = value_as_float(other)
	return v is None or not float(lo) - 1e-6 * abs(float(lo)) - 1e-12 <= v <= float(hi) + 1e-6 * abs(float(hi)) + 1e-12


def short_command(command):
	"""The command without the artifact's installation paths."""
	command = command.replace("$REACH_CERT/bin/storm", "storm")
	return re.sub(r"\$REACH_CERT/qcomp/benchmarks/[^/ ]+/[^/ ]+/", "", command)


def input_note(command):
	m = re.search(r"--(prism|jani) (\S+)", command)
	if not m:
		return "the model file"
	name = os.path.basename(m.group(2))
	if name.startswith("converted_"):
		return "%s, a digital-clocks translation of the PTA made for the artifact (not part of QVBS)" % name
	return ("the PRISM file %s" if m.group(1) == "prism" else "the JANI file %s") % name


def canonical(instance_id):
	"""Instance ids of the artifact write some parameters as decimals (intercept-mdp.20-0.0)."""
	return re.sub(r"(?<=[.-])(\d+)\.0(?=$|-)", r"\1", instance_id)


def remove_run(mdir, run):
	path = os.path.join(mdir, run)
	if os.path.exists(path):
		log = load_json(path).get("log")
		os.remove(path)
		if log and os.path.exists(os.path.join(os.path.dirname(path), log)):
			os.remove(os.path.join(os.path.dirname(path), log))


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--logs", help="the folder reachcert/original/logs of the unpacked archive (default: download)")
	ap.add_argument("--dry-run", action="store_true", help="report only, change nothing")
	args = ap.parse_args(argv)
	logs = read_logs(args.logs) if args.logs else download_logs()
	bids = sorted({LOG_PATTERN.match(n).group(3) for n in logs})
	print("%d logs of %d benchmarks" % (len(logs), len(bids)))

	models, instances = {}, {}
	for mid in model_ids(QVBS_ROOT):
		models[mid] = load_json(os.path.join(QVBS_ROOT, "models", mid, "model.json"))
		for inst in models[mid]["instances"]:
			instances[canonical(inst["id"])] = (mid, inst)

	imported, skipped, contradictions, removed, changed = [], [], [], [], set()
	for bid in bids:
		found = [(variant, certified(logs, bid, method)) for method, variant in METHODS]
		found = [(variant, c) for variant, c in found if c]
		if not found:
			skipped.append((bid, "no certificate accepted by Cert"))
			continue
		inst_id, prop = bid.rsplit(".", 1)
		if canonical(inst_id) not in instances:
			skipped.append((bid, "instance not in QVBS"))
			continue
		mid, inst = instances[canonical(inst_id)]
		if prop not in {p["name"] for p in models[mid].get("properties", [])}:
			skipped.append((bid, "property not in QVBS"))
			continue
		variant, c = found[0]
		value = reference_value(c["lower"], c["upper"])
		if value is None:
			skipped.append((bid, "unbounded interval [%s, %s]" % (c["lower"], c["upper"])))
			continue
		results = inst.setdefault("reference-results", [])
		earlier = [r for r in results if r["property"] == prop and not r.get("note", "").startswith(MARKER)]
		bad = [r for r in earlier if contradicts(c["lower"], c["upper"], r["value"])]
		if bad:
			contradictions.append("`%s` %s: certified [%s, %s], %s (%s) has %s" % (inst["id"], prop, c["lower"][:40],
				c["upper"][:40], bad[0].get("tool", {}).get("name", "?"), bad[0]["method"], str(bad[0]["value"])[:80]))
			continue
		method = "exact" if isinstance(value, int) or "num" in value or value == "∞" else "interval-float"
		log = "%scert.%s.%s.run1.log" % (LOG_DIR, dict((v, m) for m, v in METHODS)[variant], bid)
		entry = {"property": prop, "value": value, "method": method,
			"tool": {"name": "Storm", "version": "%s (reachcert)" % c["version"],
				"variant": ["exact", "certificate", variant.split()[0], "topological"], "command": short_command(c["command"])},
			"date": c["date"],
			"certificate": {"format": "reachcert", "checker": dict(CHECKER),
				"log": {"url": RECORD_URL, "description": "%s in reachcert.zip; Storm's log is %s. The certificate and the "
					"exported model are not in the artifact." % (log, log.replace("/cert.", "/Storm.exprt-"))}},
			"note": "%s: certified for the explicit model Storm built from %s%s" % (MARKER, input_note(c["command"]),
				"; Cert took %.1f s" % c["checked"] if c["checked"] is not None else "")}
		keep = best_result([entry] + earlier)
		if keep is not entry:
			skipped.append((bid, "the earlier result is better"))
			continue
		again = any(r["property"] == prop and r.get("note", "").startswith(MARKER) for r in results)
		imported.append((inst["id"], prop, variant, "upgrade from " + medal_of(best_result(earlier)) if earlier
			else "already imported" if again else "new"))
		at = next((k for k, r in enumerate(results) if r["property"] == prop), len(results))
		results[:] = [r for r in results if r["property"] != prop]
		results.insert(at, entry)
		changed.add(mid)

	for mid in sorted(changed):
		model, mdir = models[mid], os.path.join(QVBS_ROOT, "models", mid)
		named = {r.get("run") for i in model["instances"] for r in i.get("reference-results", [])}
		unused = [r["file"] for r in model.get("runs", []) if r["file"] not in named]
		model["runs"] = [r for r in model.get("runs", []) if r["file"] in named]
		if not model["runs"]:
			del model["runs"]
		removed.extend("%s/%s" % (mid, f) for f in unused)
		if not args.dry_run:
			for f in unused:
				remove_run(mdir, f)
			write_json(os.path.join(mdir, "model.json"), model)

	upgrades = sum(1 for i in imported if i[3].startswith("upgrade"))
	again = sum(1 for i in imported if i[3] == "already imported")
	lines = ["# Import of the certified values of the reachcert artifact", "",
		"Generated by `scripts/import_reachcert.py` from %s (the logs in `%s`)." % (DOI, LOG_DIR), "",
		"- benchmarks in the artifact: %d" % len(bids),
		"- imported as Platinum: %d (%d new, %d replacing an earlier result, %d imported before); exact: %d, intervals: %d" % (
			len(imported), len(imported) - upgrades - again, upgrades, again, sum(1 for i in imported if i[2] == "ex-pi"), sum(1 for i in imported if i[2] != "ex-pi")),
		"- contradicting an earlier result (not imported): %d" % len(contradictions),
		"- skipped: %d" % len(skipped),
		"- reference runs removed (no result names them any more): %d" % len(removed), ""]
	if contradictions:
		lines += ["## Contradictions", ""] + ["- " + c for c in contradictions] + [""]
	lines += ["## Imported", "", "| instance | property | certificate | |", "|---|---|---|---|"]
	lines += ["| `%s` | %s | %s | %s |" % i for i in imported]
	reasons = {}
	for bid, why in skipped:
		reasons.setdefault(why, []).append(bid)
	lines += ["", "## Skipped", ""]
	for why, items in sorted(reasons.items()):
		lines += ["- %s (%d): %s" % (why, len(items), ", ".join("`%s`" % b for b in items))]
	lines += ["", "## Removed reference runs", ""] + ["- `%s`" % r for r in removed]
	print("\n".join(lines[4:10]))
	if not args.dry_run:
		write_report("import-reachcert-report.md", lines)
		update_derived.update_models()  # file sizes of the certificates' files
	return 0


if __name__ == "__main__":
	sys.exit(main())
