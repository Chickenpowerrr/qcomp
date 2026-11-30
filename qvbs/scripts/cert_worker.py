"""Certify one property of one model instance; runs inside the qvbs-cert Docker image (see Dockerfile.cert).

Usage: python3 cert_worker.py (--jani FILE | --umb FILE --prop-file PRISM_PROPS) --property NAME [--constants C]
                              [--method "ex-pi"] --out DIR

1. Storm 2.0.0 checks the property with --exact --certificate and exports, in the same run, the built model (DRN,
   exact values) and the certificate (JSON). Exporting both from one run keeps their state numbering identical.
2. The model and the certificate are converted to the input formats of the formally verified checker Cert
   (cert-checker/README.md). Rewards and target states are taken from the exported model, not from the certificate,
   and compared with the certificate's own copies.
3. Cert checks the certificate. If it is valid, the bounds of the initial state are read from the certificate.

Prints one line "RESULT <json>" with status valid, invalid, unsupported or error.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from fractions import Fraction


def frac(s):
	return None if s == "inf" else Fraction(s)


def frac_text(x):
	return "inf" if x is None else (str(x.numerator) if x.denominator == 1 else "%d/%d" % (x.numerator, x.denominator))


def parse_drn(path):
	"""Returns type, reward model names, and per state: (rewards, labels, [(action rewards, [(succ, prob)])])."""
	typ, rewards, states = None, [], []
	section = None
	with open(path, encoding="utf-8") as f:
		for line in f:
			if line.startswith("//") or not line.strip():
				continue
			if line.startswith("@"):
				section, _, value = line.strip().partition(":")
				if section == "@type":
					typ = value.strip()
				continue
			if section == "@type":
				typ = line.strip()
			elif section == "@reward_models":
				rewards = line.split()
			elif section == "@model":
				s = line.strip()
				if line.startswith("state "):
					m = re.match(r"state (\d+)(?: !\S+)?(?: \[([^\]]*)\])?(.*)$", s)
					if not m or int(m.group(1)) != len(states):
						raise ValueError("unexpected state line: " + s)
					states.append(([Fraction(x) for x in m.group(2).split(",")] if m.group(2) else [], m.group(3).split(), []))
				elif s.startswith("action "):
					m = re.match(r"action \S+(?: \[([^\]]*)\])?$", s)
					if not m:
						raise ValueError("unexpected action line: " + s)
					states[-1][2].append(([Fraction(x) for x in m.group(1).split(",")] if m.group(1) else [], []))
				else:
					m = re.match(r"(\d+) : (\S+)$", s)
					if not m:
						raise ValueError("unexpected transition line: " + s)
					states[-1][2][-1][1].append((int(m.group(1)), Fraction(m.group(2))))
	return typ, rewards, states


def eval_label_expression(expr, labels, known=None):
	"""Evaluates Storm's target expression (quoted labels with &, |, !, parentheses, true, false) on a label set.
	Labels outside 'known' (if given) cannot be evaluated: an exported model only shows labels where they hold."""
	tokens = re.findall(r'"[^"]*"|\(|\)|&|\||!|true|false|\S', expr)
	pos = 0

	def peek():
		return tokens[pos] if pos < len(tokens) else None

	def take():
		nonlocal pos
		pos += 1
		return tokens[pos - 1]

	def disj():
		v = conj()
		while peek() == "|":
			take()
			v = conj() or v
		return v

	def conj():
		v = neg()
		while peek() == "&":
			take()
			v = neg() and v
		return v

	def neg():
		if peek() == "!":
			take()
			return not neg()
		return atom()

	def atom():
		t = take()
		if t == "(":
			v = disj()
			if take() != ")":
				raise ValueError("unbalanced parentheses in " + expr)
			return v
		if t in ("true", "false"):
			return t == "true"
		if t.startswith('"'):
			if known is not None and t[1:-1] not in known:
				raise ValueError("label %s does not occur in the exported model" % t)
			return t[1:-1] in labels
		raise ValueError("cannot evaluate target expression " + expr)

	v = disj()
	if pos != len(tokens):
		raise ValueError("cannot evaluate target expression " + expr)
	return v


def state_set(spec, states, what):
	"""States of a target or constraint. Storm states it as an expression; when the expression only uses labels, the
	states are recomputed from the exported model and compared. Otherwise (comparisons of variables) Storm's states
	are used, like the model itself."""
	result = sorted(spec["states"])
	if any(not 0 <= t < len(states) for t in result):
		raise ValueError("%s state out of range" % what)
	known = {l for _, labels, _ in states for l in labels}
	try:
		from_labels = [s for s, (_, labels, _) in enumerate(states) if eval_label_expression(spec["label"], set(labels), known)]
	except ValueError:
		from_labels = None
	if from_labels is not None and from_labels != result:
		raise ValueError("%s states of the certificate differ from the exported model" % what)
	return result


def convert(drn, cert, cem_path, txt_path):
	"""Writes the checker's input files. Returns (initial state, number of choices)."""
	typ, reward_names, states = drn
	if typ not in ("MDP", "DTMC"):
		raise NotImplementedError("model type %s" % typ)
	reward = cert["kind"] == "reachability-reward"
	ri, steps = None, False
	if reward:
		if cert["reward-model"] in reward_names:
			ri = reward_names.index(cert["reward-model"])
		elif cert["reward-model"] == "time" and all(Fraction(x) == 1 for x in cert.get("choice-rewards", ["0"])):
			steps = True  # Storm's implicit reward for expected steps (discrete time): 1 per choice
		else:
			raise ValueError("reward model %s is not in the exported model" % cert["reward-model"])
	target = state_set(cert["target"], states, "target")
	# P(a U b): states that are neither in a nor in b are made absorbing, which turns it into reachability of b
	stuck = set()
	if "constraint" in cert:
		constraint = set(state_set(cert["constraint"], states, "constraint"))
		stuck = set(range(len(states))) - constraint - set(target)
	lines, choice_rewards = [], []
	for s, (srew, labels, actions) in enumerate(states):
		if not actions:
			raise ValueError("state %d has no choices" % s)
		if s in stuck:
			lines.append("%d 0 (%d 1) 0" % (s, s))
			choice_rewards.append(None)
			continue
		for a, (arew, succ) in enumerate(actions):
			if not reward:
				r = Fraction(0)
			elif steps:
				r = Fraction(1)
			else:
				r = (srew[ri] if srew else 0) + (arew[ri] if arew else 0)
			choice_rewards.append(r)
			lines.append("%d %d %s %s" % (s, a, " ".join("(%d %s)" % (t, frac_text(p)) for t, p in succ), frac_text(r)))
	if "choice-rewards" in cert and not stuck and [Fraction(x) for x in cert["choice-rewards"]] != choice_rewards:
		raise ValueError("choice rewards of the certificate differ from the exported model")
	if not target:
		raise NotImplementedError("empty target set")
	init = [s for s, (_, labels, _) in enumerate(states) if "init" in labels]
	if len(init) != 1:
		raise NotImplementedError("%d initial states" % len(init))
	with open(cem_path, "w") as f:
		f.write("%d %d\n" % (len(states), len(lines)))
		f.write("\n".join(lines) + "\n")
	n = len(states)
	lo, hi = cert["lower"], cert["upper"]
	if any(len(v) != n for v in (lo["values"], hi["values"], lo["ranks"])) or (reward and len(hi["ranks"]) != n):
		raise ValueError("certificate vectors have the wrong length")
	direction = cert.get("direction", "max")
	with open(txt_path, "w") as f:
		f.write("%s %s %d %s vectors\n" % ("reachrew" if reward else "reach", direction, len(target), " ".join(map(str, target))))
		for s in range(n):
			row = [s, lo["values"][s], lo["ranks"][s], hi["values"][s]] + ([hi["ranks"][s]] if reward else [])
			f.write(" ".join(str(x) for x in row) + "\n")
	return init[0], len(lines)


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("--jani")
	ap.add_argument("--umb")
	ap.add_argument("--prop-file", help="PRISM property file for --umb")
	ap.add_argument("--property", required=True)
	ap.add_argument("--constants", default="")
	ap.add_argument("--method", default="ex-pi")
	ap.add_argument("--out", required=True)
	args = ap.parse_args()
	res = {"method": args.method}
	drn, cj = os.path.join(args.out, "model.drn"), os.path.join(args.out, "certificate.json")
	model = ["--jani", args.jani, "--janiproperty", args.property] if args.jani else ["--explicit-umb", args.umb, "--prop", args.prop_file, args.property]
	cmd = ["storm"] + model + ["--exact", "--certificate", "--cert:method"] + args.method.split() + [
		"--cert:topological", "--exportbuild", drn, "--exportresult", cj]
	if args.constants:
		cmd += ["--constants", args.constants]
	res["command"] = " ".join(cmd)
	t0 = time.time()
	p = subprocess.run(cmd, capture_output=True, text=True)
	res["storm-time"] = round(time.time() - t0, 2)
	out = p.stdout + p.stderr
	m = re.search(r"^Storm (\S+)", out, re.M)
	res["storm-version"] = m.group(1) if m else None
	m = re.search(r"Certificate validity check \.\.\. (\w+)", out)
	res["storm-check"] = m.group(1) if m else None
	if p.returncode != 0 or not os.path.exists(cj):
		err = [l for l in out.splitlines() if "ERROR" in l]
		res.update(status="unsupported" if any("NotSupported" in l or "not supported" in l.lower() or "unsupported" in l.lower() for l in err) else "error",
			detail=(err[-1] if err else "storm exited with %d" % p.returncode)[:300])
		print("RESULT " + json.dumps(res))
		return
	try:
		with open(cj) as f:
			cert = json.load(f)
		init, choices = convert(parse_drn(drn), cert, os.path.join(args.out, "model.cem"), os.path.join(args.out, "certificate.txt"))
	except NotImplementedError as e:
		res.update(status="unsupported", detail=str(e))
		print("RESULT " + json.dumps(res))
		return
	except Exception as e:
		res.update(status="error", detail="%s: %s" % (type(e).__name__, e))
		print("RESULT " + json.dumps(res))
		return
	res.update(kind=cert["kind"], direction=cert.get("direction"), states=len(cert["lower"]["values"]), choices=choices)
	t0 = time.time()
	c = subprocess.run(["Cert", os.path.join(args.out, "model.cem"), os.path.join(args.out, "certificate.txt")],
		capture_output=True, text=True)
	res["check-time"] = round(time.time() - t0, 2)
	res["checker-output"] = (c.stdout + c.stderr).strip()[-500:]
	if c.returncode == 0 and "Certificate valid!" in c.stdout:
		res.update(status="valid", lower=cert["lower"]["values"][init], upper=cert["upper"]["values"][init])
	else:
		res.update(status="invalid", detail=res["checker-output"].splitlines()[-1] if res["checker-output"] else "exit code %d" % c.returncode)
	print("RESULT " + json.dumps(res))


if __name__ == "__main__":
	sys.exit(main())
