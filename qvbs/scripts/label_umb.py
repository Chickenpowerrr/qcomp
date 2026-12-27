"""Adds the labels and rewards that properties need to the UMB files.

Usage: python qvbs/scripts/label_umb.py [--models a,b] [--min-states N] [--max-states N] [--jobs 3] [--memory 8g]
                                        [--timeout 3600] [--dry-run]

A property about a condition on variables, e.g. s=5, can only be asked of a UMB file that has a label for it. So every
such property has its own label, and a reward the file lacks is added too; umb_properties.py says which ones and names
them. Files that have everything are skipped, so a run can be repeated or continued.

For each file, in the Docker image that made it (see compute_characteristics.py):
- The command in the file's 'conversion' is run again on a temporary copy of the JANI file in which each new label is a
  transient Boolean variable, as Storm itself writes labels in JANI, and once more per new reward.
- Everything in the new export must equal the published file byte for byte, except the new labels and rewards: so the
  states have the same numbers. Otherwise the file is left as it is and reported.
- Only the new labels and rewards are added. A reward counts only where its property counts it.
For a file exported from a PRISM model (POMDPs, games), the labels are added to a copy of the PRISM file. A label that Storm named after a condition, e.g. "(v > 5)", is only renamed (to
v_gt_5): tools cannot read the old name in a property.
Then run update_derived.py, which writes the texts of the properties.
compute_characteristics.py --umb does all this itself, for new files and for those that still lack something.
The submission helper adds the labels itself when it makes a UMB file (labelled() in submit_server.py).
"""

import argparse
import concurrent.futures
import copy
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

IMAGE = "qvbs-characteristics:2"
BLOCK = 1 << 20


SOURCE = re.compile(r"[^\s']+\.(?:jani|prism|pm|nm|sm)\b")  # the model file in a command


# ---------------------------------------------------------------- in the container

def variables_of(e):
	if isinstance(e, str):
		return {e}
	if isinstance(e, dict):
		return set().union(*(variables_of(v) for k, v in e.items() if k not in ("op", "fun")), set())
	return set().union(*map(variables_of, e)) if isinstance(e, list) else set()


def replaced(e, names):
	if isinstance(e, str):
		return names.get(e, e)
	if isinstance(e, dict):
		return {k: v if k in ("op", "fun") else replaced(v, names) for k, v in e.items()}
	return [replaced(x, names) for x in e] if isinstance(e, list) else e


def with_prism_labels(text, labels):
	"""A PRISM model with these labels: name -> condition as in the property file, e.g. v>5."""
	return text + "".join('\nlabel "%s" = %s;' % x for x in labels.items()) + "\n"


def with_labels(jani, labels):
	"""The JANI model with a transient Boolean variable per label that has its value in every location. The properties
	stay: moconv makes the rewards of a digital-clocks MDP from them."""
	jani = copy.deepcopy(jani)
	transient = {v["name"]: v for v in jani.get("variables", []) if v.get("transient")}
	defined = {}  # the values of the transient variables that a label uses, e.g. the labels of a PRISM model
	for name in set().union(*(variables_of(e) for e in labels.values())) & set(transient):
		values = [(a, t["value"]) for a in jani["automata"] for l in a["locations"] for t in l.get("transient-values", []) if t["ref"] == name]
		if len(values) != 1 or len(values[0][0]["locations"]) != 1:
			raise ValueError("the value of the transient variable %s depends on the location" % name)
		defined[name] = values[0][1]
	for label, e in labels.items():
		if label in {v["name"] for v in jani["variables"]}:
			raise ValueError("the model has a variable %s" % label)
		jani["variables"].append({"name": label, "type": "bool", "transient": True, "initial-value": False})
		for location in jani["automata"][0]["locations"]:
			location.setdefault("transient-values", []).append({"ref": label, "value": replaced(e, defined)})
	return jani


def with_reward(jani, e, counts):
	"""The JANI model with one property about an expression as reward, so that Storm exports it as a reward."""
	jani = copy.deepcopy(jani)
	jani["properties"] = [{"name": "reward", "expression": {"op": "filter", "fun": "max", "states": {"op": "initial"},
		"values": {"op": "Emax", "exp": e, "accumulate": ["exit" if counts == "states" else "steps"], "reach": False}}}]
	return jani


def export(command, model, folder, timeout, reward=False, popen=subprocess.Popen):
	"""Runs the command of the conversion on a JANI model (or the text of a PRISM model); the path of the uncompressed
	UMB file."""
	command = command.split(" && ")
	source = SOURCE.search(command[0]).group(0)
	with open(os.path.join(folder, source), "w", encoding="utf-8") as f:
		f.write(model if isinstance(model, str) else json.dumps(model, ensure_ascii=False))
	out = os.path.join(folder, "new.umb")
	if os.path.exists(out):
		os.remove(out)
	for c in command:
		args = shlex.split(c)
		if args[0] == "storm":
			if "--prop" in args:  # the property file is not in the folder; the published file has its labels
				i = args.index("--prop")
				del args[i:i + 2]
			args[args.index("--exportbuild") + 1] = out
			i = args.index("--compression")
			args[i:i + 2] = ["--compression", "none"]
			if reward:
				args += ["--janiproperty", "reward"]
		log, late = "", threading.Event()
		p = popen(args, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

		def stop(p=p, late=late):
			late.set()
			p.kill()
		timer = threading.Timer(timeout, stop)
		timer.start()
		try:
			for line in p.stdout:
				log += line
				if line.startswith("Time for model export"):  # do not check the property
					p.kill()
			p.wait()
		finally:
			timer.cancel()
			p.stdout.close()
		if late.is_set() and "Time for model export" not in log:
			raise ValueError("Storm did not finish within %d s" % timeout)
	if p.returncode < 0 and "Time for model export" not in log:
		raise ValueError("Storm was stopped by signal %d; out of memory?" % -p.returncode)
	if not os.path.exists(out) or "Time for model export" not in log and "ERROR" in log:
		raise ValueError("no export: " + log[-400:])
	return out


def contents(path):
	"""index.json of a UMB file, and the SHA-256 of each other file in it."""
	index, hashes = None, {}
	with tarfile.open(path, "r|*") as t:
		for entry in t:
			if entry.name == "index.json":
				index = json.load(t.extractfile(entry))
			elif entry.isfile():
				h, f = hashlib.sha256(), t.extractfile(entry)
				for block in iter(lambda: f.read(BLOCK), b""):
					h.update(block)
				hashes[entry.name] = h.hexdigest()
	return index, hashes


def compared(old, new):
	"""Raises an error unless the new export has all files of the old one, unchanged."""
	different = sorted(n for n, h in old[1].items() if new[1].get(n) != h)
	if different or old[0]["transition-system"] != new[0]["transition-system"]:
		raise ValueError("the new export differs: %s" % (", ".join(different[:5]) or "transition system"))


def by_alias(index, kind):
	return {v.get("alias", k): k for k, v in index["annotations"].get(kind, {}).items()}


def worker(job, source, target, model, popen=subprocess.Popen):
	"""Writes the UMB file source with the labels and rewards of the job to target; model: the model's folder."""
	folder = tempfile.mkdtemp()
	try:
		add_missing(job, source, target, model, popen, folder)
	finally:
		shutil.rmtree(folder, ignore_errors=True)


def add_missing(job, source, target, model, popen, folder):
	def load(name):
		with open(os.path.join(model, name), encoding="utf-8-sig") as f:
			return json.load(f) if name.endswith(".jani") else f.read()

	base = (SOURCE.search(job["command"]) or [None])[0]
	old = contents(source)
	index, drop, add = copy.deepcopy(old[0]), set(), []  # add: (UMB file, name in it[, new name])
	notes = index.setdefault("annotations", {})

	for old_name, name in job.get("renames", {}).items():
		key = by_alias(old[0], "aps")[old_name]
		notes["aps"][name] = dict(notes["aps"].pop(key), alias=name)
		drop.add("annotations/aps/%s" % key)
		add.append((source, "annotations/aps/%s/states/values.bin" % key, "annotations/aps/%s/states/values.bin" % name))

	if job["labels"]:
		add_to = with_labels if base.endswith(".jani") else with_prism_labels
		new = export(job["command"], add_to(load(base), job["labels"]), folder, job["timeout"], popen=popen)
		found = contents(new)
		compared(old, found)
		kept = os.path.join(folder, "labels.umb")
		os.rename(new, kept)
		keys = by_alias(found[0], "aps")
		for label in job["labels"]:
			key = keys[label]
			if found[0]["annotations"]["aps"][key]["applies-to"] != ["states"]:
				raise ValueError("label %s is not on the states" % label)
			notes.setdefault("aps", {})[key] = found[0]["annotations"]["aps"][key]
			add.append((kept, "annotations/aps/%s/states/values.bin" % key))

	for k, (name, r) in enumerate(job["rewards"].items()):
		new = export(job["command"].replace(base, r["file"]), with_reward(load(r["file"]), r["exp"], r["counts"]), folder, job["timeout"], True, popen)
		found = contents(new)
		compared((old[0], {n: h for n, h in old[1].items() if not n.startswith("annotations/")}), found)
		kept = os.path.join(folder, "reward%d.umb" % k)
		os.rename(new, kept)
		keys = by_alias(found[0], "rewards")
		variables = {v["name"] for v in load(r["file"])["variables"]}
		candidates = [r["exp"]] if isinstance(r["exp"], str) else [a for a in keys if a not in variables]
		if len(candidates) != 1 or candidates[0] not in keys:
			raise ValueError("reward %s is not in the new export" % name)
		key, entry = keys[candidates[0]], copy.deepcopy(found[0]["annotations"]["rewards"][keys[candidates[0]]])
		if r["counts"] not in entry["applies-to"]:
			raise ValueError("reward %s does not count on the %s" % (name, r["counts"]))
		entry.update({"alias": name, "applies-to": [r["counts"]]})
		own = key if isinstance(r["exp"], str) else "".join(c if re.match(r"[a-z0-9_-]", c) else "0x%02x" % ord(c) for c in name)
		notes.setdefault("rewards", {})[own] = entry
		drop.add("annotations/rewards/%s" % own)
		add.append((kept, "annotations/rewards/%s/%s/values.bin" % (key, r["counts"]), "annotations/rewards/%s/%s/values.bin" % (own, r["counts"])))

	def dropped(name):
		return any(name.rstrip("/") == d or name.startswith(d + "/") for d in drop)

	plain = os.path.join(folder, "out.umb")
	with tarfile.open(source, "r|*") as t, tarfile.open(plain, "w", format=tarfile.USTAR_FORMAT) as out:
		for entry in t:
			if entry.name == "index.json":
				data = json.dumps(index, indent=4).encode()
				entry.size = len(data)
				out.addfile(entry, io.BytesIO(data))
			elif not dropped(entry.name):
				out.addfile(entry, t.extractfile(entry) if entry.isfile() else None)
		for path, name, *renamed in add:
			with tarfile.open(path, "r:*") as s:
				entry = s.getmember(name)
				data = s.extractfile(entry)
				entry.name = renamed[0] if renamed else name
				out.addfile(entry, data)
	# the result has the old files, unchanged, and the new ones
	result = contents(plain)
	kept = {n: h for n, h in old[1].items() if not dropped(n)}
	if any(result[1].get(n) != h for n, h in kept.items()) or len(result[1]) != len(kept) + len(add):
		raise ValueError("the labelled file is not complete")
	with open(target, "wb") as f:
		subprocess.run(["xz", "-6", "-T%d" % job["threads"], "-c", plain], stdout=f, check=True)


# ---------------------------------------------------------------- on the host

ADDED = "Labels and rewards for the properties added with scripts/label_umb.py: %s."
NOTE = re.compile(r" ?(Only the model: Storm cannot check the JANI properties on it, as they refer to model variables\."
	r"|Only the model: the properties of the translation are not exported\.|Labels and rewards for the properties added with scripts/label_umb\.py: [^.]*\.)")


def missing(folder, m, timeout, threads=2):
	"""What the UMB files of a model lack: instance id -> job for run(), without the instances that lack nothing."""
	from umb_properties import condition_name, signature, umb_texts
	wishes, out = {}, {}
	umb_texts(folder, m, wishes)
	files = {f["file"]: f for f in m["files"] if f.get("file")}
	for i in m["instances"]:
		lacks = wishes.get(i["id"], {})
		umb = next((files[n] for n in i["files"] if n in files and files[n]["format"] == "umb"), None)
		command = (umb or {}).get("conversion", {}).get("command", "")
		renames = {}
		if ".prism" in command:
			renames = {l: condition_name(l) for l in signature(os.path.join(folder, umb["file"]))["labels"] if l.startswith("(")}
		if (lacks.get("labels") or lacks.get("rewards") or renames) and SOURCE.search(command):
			out[i["id"]] = {"file": umb["file"], "command": command, "renames": renames, "labels": lacks.get("labels", {}),
				"rewards": lacks.get("rewards", {}), "timeout": timeout, "threads": threads}
	return out


def jobs(args):
	from qvbs_common import QVBS_ROOT, load_json, model_ids
	for mid in model_ids(QVBS_ROOT):
		if args.models and mid not in args.models.split(","):
			continue
		folder = os.path.join(QVBS_ROOT, "models", mid)
		m = load_json(os.path.join(folder, "model.json"))
		found = missing(folder, m, args.timeout, args.threads)
		for i in m["instances"]:
			states = max([c.get("states") or 0 for c in i.get("characteristics", [])] or [0])
			if i["id"] in found and args.min_states <= states <= args.max_states:
				yield states, folder, found[i["id"]]


def names(job):
	return sorted([*job["labels"], *job["rewards"], *job["renames"].values()])


def run(folder, job, memory, max_size=float("inf"), cpus=None):
	"""Labels one file; an error message (then the file is as before) or None. cpus: the cores to use (default: all)."""
	tmp = tempfile.mkdtemp()
	try:
		with open(os.path.join(tmp, "job.json"), "w", encoding="utf-8") as f:
			json.dump(job, f)
		p = subprocess.run(["docker", "run", "--rm", "-i", "--memory", memory, "--memory-swap", memory] + (
			["--cpuset-cpus", ",".join(map(str, cpus))] if cpus else []) + ["--entrypoint", "python3",
			"-v", "%s:/model:ro" % folder, "-v", "%s:/out" % tmp, "-v", "%s:/label_umb.py:ro" % os.path.abspath(__file__),
			IMAGE, "/label_umb.py", "--worker"], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
			env=dict(os.environ, MSYS_NO_PATHCONV="1"))
		if p.returncode != 0 or p.stdout.strip() != "ok":
			return ((p.stderr or p.stdout).strip().splitlines() or ["out of memory?" if p.returncode == 137 else "exit code %d" % p.returncode])[-1]
		if os.path.getsize(os.path.join(tmp, job["file"])) >= max_size:
			return "the file with labels is too large"
		target = os.path.join(folder, job["file"])
		shutil.copyfile(os.path.join(tmp, job["file"]), target + ".new")
		os.replace(target + ".new", target)
	finally:
		shutil.rmtree(tmp, ignore_errors=True)


def note(m, job):
	"""Says in the 'conversion' of the file which labels and rewards were added."""
	for f in m["files"]:
		if f.get("file") == job["file"]:
			f["conversion"]["note"] = "%s %s" % (NOTE.sub("", f["conversion"].get("note", "")).strip(), ADDED % ", ".join(names(job)))


def main():
	if "--worker" in sys.argv:
		with open("/out/job.json", encoding="utf-8") as f:
			job = json.load(f)
		worker(job, "/model/" + job["file"], "/out/" + job["file"], "/model")
		return print("ok")
	ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	ap.add_argument("--models")
	ap.add_argument("--min-states", type=float, default=0)
	ap.add_argument("--max-states", type=float, default=float("inf"))
	ap.add_argument("--jobs", type=int, default=3)
	ap.add_argument("--threads", type=int, default=2, help="for the compression of one file")
	ap.add_argument("--memory", default="8g")
	ap.add_argument("--timeout", type=float, default=3600)
	ap.add_argument("--dry-run", action="store_true")
	args = ap.parse_args()
	todo = sorted(jobs(args), key=lambda j: j[0])
	print("%d files, %.0f million states" % (len(todo), sum(j[0] for j in todo) / 1e6), flush=True)
	if args.dry_run:
		for states, _, job in todo:
			print(job["file"], states, ", ".join(names(job)))
		return
	from qvbs_common import load_json, write_json
	failed = []
	start = time.time()
	with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
		running = {pool.submit(run, j[1], j[2], args.memory): j for j in todo}
		for n, future in enumerate(concurrent.futures.as_completed(running), 1):
			_, folder, job = running[future]
			error = str(future.exception()) if future.exception() else future.result()
			if error:
				failed.append(job["file"])
			else:
				# written at once, so that a stopped run leaves model.json and the files in agreement
				path = os.path.join(folder, "model.json")
				m = load_json(path)
				note(m, job)
				write_json(path, m)
			print("[%d/%d, %.0f s] %s: %s" % (n, len(todo), time.time() - start, job["file"], error or "labels added"), flush=True)
	print("%d files labelled, %d failed%s" % (len(todo) - len(failed), len(failed), ": " + ", ".join(failed) if failed else ""))
	print("Now run update_derived.py")
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
