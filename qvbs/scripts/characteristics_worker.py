"""Compute structural statistics of one model instance with stormpy.

Runs INSIDE the Docker image qvbs-characteristics (stormpy plus numpy and scipy, see Dockerfile.characteristics);
compute_characteristics.py calls it:
  python3 characteristics_worker.py --file /qvbs/models/brp/brp.jani --constants N=16,MAX=2 [--graph-limit 2000000]
Prints one JSON object on stdout. The characteristics are computed in groups, one function each:
- size_characteristics: counts that need no graph analysis (always given);
- reward_characteristics, branch_characteristics, component_characteristics: one pass over the rewards and the
  branches, then strongly connected components and distances (skipped above --graph-limit states);
- convergence_characteristics: relaxation and mixing time of DTMCs and CTMCs (see spectral() and mixing()), up to
  --spectral-limit states and within --spectral-budget seconds, the mixing time up to --mixing-limit states and within
  --mixing-budget seconds;
- mec_characteristics: maximal end components of nondeterministic models.
--only rewards,branches,components,convergence,mecs,distances computes only some of the groups (CHARACTERISTIC_GROUPS
in qvbs_common.py lists their fields; bfs_distances gives "distances").
"""

import argparse
import decimal
import fractions
import gzip
import itertools
import json
import math
import multiprocessing
import os
import shutil
import sys
import tempfile
import time

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla
from scipy.sparse.csgraph import connected_components
import stormpy

from qvbs_common import CHARACTERISTIC_GROUPS, size_means  # beside this file (standard library only)

GROUPS = tuple(g for g in CHARACTERISTIC_GROUPS if g != "size")  # what --only can select
RESOLUTION = 1e-12  # closer to 1 than this cannot be told apart from 1 in floating point
MIXING_EPSILON = 1e-6


# ---------------------------------------------------------------- graph helpers

def strongly_connected_components(succ):
	"""Returns (number of SCCs, size of the largest, list of component ids per state)."""
	n = len(succ)
	lengths = np.fromiter(map(len, succ), dtype=np.int64, count=n)
	indptr = np.concatenate(([0], np.cumsum(lengths)))
	indices = np.fromiter(itertools.chain.from_iterable(succ), dtype=np.int64, count=int(indptr[-1]))
	graph = sp.csr_matrix((np.ones(len(indices), dtype=np.int8), indices, indptr), shape=(n, n))
	ncomp, comp = connected_components(graph, directed=True, connection="strong")
	return int(ncomp), int(np.bincount(comp).max()) if n else 0, comp.tolist()


def bfs_distances(succ, initial):
	"""Breadth-first search from the initial states: (largest distance, mean distance over the reached states)."""
	dist = {s: 0 for s in initial}
	frontier, depth, total = list(initial), 0, 0
	while frontier:
		nxt = []
		for v in frontier:
			for w in succ[v]:
				if w not in dist:
					dist[w] = depth + 1
					total += depth + 1
					nxt.append(w)
		if nxt:
			depth += 1
		frontier = nxt
	return depth, total / len(dist) if dist else 0.0


def component_shapes(succ, comp, ncomp):
	"""Per SCC: its size, whether it is bottom (no transition leaves it) and whether it has a cycle
	(at least 2 states, or a self-loop)."""
	size, bottom, loop = [0] * ncomp, [True] * ncomp, [False] * ncomp
	for v, targets in enumerate(succ):
		size[comp[v]] += 1
		for w in targets:
			if comp[w] != comp[v]:
				bottom[comp[v]] = False
			elif w == v:
				loop[comp[v]] = True
	cyclic = [size[c] > 1 or loop[c] for c in range(ncomp)]
	return size, bottom, cyclic


def bottom_blocks(comp, leaves):
	"""The states of each bottom SCC."""
	blocks = {}
	for v, c in enumerate(comp):
		if leaves[c]:
			blocks.setdefault(c, []).append(v)
	return list(blocks.values())


def bscc_period(states, succ):
	"""Period of an irreducible block: gcd of level(u) + 1 - level(v) over its edges, levels from a BFS."""
	inside = set(states)
	level = {states[0]: 0}
	queue = [states[0]]
	for u in queue:
		for v in succ[u]:
			if v in inside and v not in level:
				level[v] = level[u] + 1
				queue.append(v)
	d = 0
	for u in states:
		for v in succ[u]:
			if v in inside:
				d = math.gcd(d, abs(level[u] + 1 - level[v]))
	return d or 1


def within(seconds, fn, *args):
	"""fn(*args) in a forked child process, stopped after 'seconds' of wall time. Returns ("ok", result),
	("error", message) or ("timeout", None). A direct sparse solve or ARPACK cannot be interrupted otherwise, and both
	can take hours on some chains (e.g. the 39,201 transient states of philosophers.12-1)."""
	ctx = multiprocessing.get_context("fork")
	receive, send = ctx.Pipe(duplex=False)

	def child():
		try:
			send.send(("ok", fn(*args)))
		except Exception as e:
			send.send(("error", "failed: %s" % str(e)[:200]))

	p = ctx.Process(target=child)
	p.start()
	send.close()
	try:
		out = receive.recv() if receive.poll(seconds) else ("timeout", None)
	except EOFError:  # the child died without an answer, e.g. killed for lack of memory
		out = ("error", "failed: the analysis process ended with code %s" % p.exitcode)
	if p.is_alive():
		p.kill()
	p.join()
	return out


# ---------------------------------------------------------------- numbers

def branching_entropy(probs):
	"""Shannon entropy in bits of one successor distribution."""
	return -sum(p * math.log2(p) for p in probs if p > 0)


def decimal_text(v):
	"""A probability below the double range as a decimal string with 6 significant digits, e.g. "6.75018e-326"."""
	q = fractions.Fraction(str(v))
	with decimal.localcontext() as ctx:
		ctx.prec = 6
		d = decimal.Decimal(q.numerator) / decimal.Decimal(q.denominator)
		mant, exp = format(d, ".5e").split("e")
	return "%se%d" % (mant.rstrip("0").rstrip("."), int(exp))


def reward_summary(values):
	"""Magnitudes of one reward's non-zero values: smallest, largest, their ratio, and whether any is negative.
	values: the state, choice and branch rewards (Storm: state, state-action and transition rewards) as floats."""
	nonzero = [abs(v) for v in values if v != 0]
	out = {"max": float("%.12g" % max(nonzero, default=0.0)), "negative": any(v < 0 for v in values)}
	if nonzero:
		out["min"] = float("%.12g" % min(nonzero))
		out["ratio"] = float("%.6g" % (max(nonzero) / min(nonzero)))
	return out


def top_moduli(M, k):
	"""The k largest eigenvalue moduli of a sparse square matrix, in decreasing order."""
	n = M.shape[0]
	if n <= 1500 or k >= n - 1:
		vals = np.linalg.eigvals(M.toarray())
	else:
		vals = sla.eigs(M, k=k, which="LM", tol=1e-12, maxiter=20 * n, return_eigenvectors=False)
	return sorted((abs(complex(v)) for v in vals), reverse=True)[:k]


# ---------------------------------------------------------------- characteristics, one group per function

def size_characteristics(model, mtype, nondet, parametric):
	"""Counts that need no graph analysis."""
	n = model.nr_states
	s = {"states": n}
	if nondet:
		s["choices"] = model.nr_choices
	s["branches"] = model.nr_transitions  # UMB's branches: non-zero entries of the matrix, over all choices
	s.update(size_means(s))
	s["initial-states"] = len(model.initial_states)
	if mtype == "ma":
		s["markovian-states"] = sum(1 for i in range(n) if model.markovian_states.get(i))
	if mtype == "pomdp":
		s["observations"] = model.nr_observations
		sizes = {}
		for o in model.observations:
			sizes[o] = sizes.get(o, 0) + 1
		s["max-observation-size"] = max(sizes.values()) if sizes else 0
	if mtype == "tsg":
		s["players"] = len(set(model.get_state_player_indications()))
	if parametric:
		s["parameters"] = len(model.collect_all_parameters())
	return s


def reward_characteristics(model):
	"""Rewards of the built model (Storm: reward models): per reward the smallest and largest non-zero magnitude and their
	ratio, plus a summary over all rewards. Rewards that depend on a parameter are left out."""
	ranges = []
	for name, rm in sorted(model.reward_models.items()):
		values, parametric = [], [False]

		def add(v):
			if hasattr(v, "is_constant"):  # parametric models: rewards are rational functions
				if not v.is_constant():
					parametric[0] = True
					return
				v = v.constant_part()
			values.append(float(v))
		if rm.has_state_rewards:
			for v in rm.state_rewards:
				add(v)
		if rm.has_state_action_rewards:
			for v in rm.state_action_rewards:
				add(v)
		if rm.has_transition_rewards:
			matrix = rm.transition_rewards
			for row in range(matrix.nr_rows):
				for e in matrix.get_row(row):
					add(e.value)
		entry = {"name": name}
		entry.update(reward_summary(values))
		if parametric[0]:
			entry["parametric"] = True
		ranges.append(entry)
	out = {"rewards": len(ranges)}
	if ranges:
		out["reward-ranges"] = ranges
		mins = [r["min"] for r in ranges if "min" in r]
		if mins:
			out["min-nonzero-reward"] = min(mins)
			out["max-reward"] = max(r["max"] for r in ranges)
			out["reward-ratio"] = max(r["ratio"] for r in ranges if "ratio" in r)
	return out


def branch_characteristics(model, nondet, parametric, exit_rates, markovian, keep_entries):
	"""One pass over the transition matrix: branching, probabilities and their entropy, rates. Returns
	(characteristics, successor list per state, the matrix entries (rows, cols, values) if keep_entries, else None).
	CTMC rows hold rates; they are turned into probabilities. Parametric models only get graph statistics."""
	m = model.transition_matrix
	n = model.nr_states
	succ = [None] * n
	entries_out = ([], [], []) if keep_entries else None
	probs = set()
	min_prob, max_branching, tiny = 1.0, 0, None
	entropy_sum, entropy_max, entropy_rows, max_self_loop = 0.0, 0.0, 0, 0.0
	max_choices, nondet_states, param_trans = 0, 0, 0
	for state in range(n):
		targets = set()
		start, end = m.get_row_group_start(state), m.get_row_group_end(state)
		max_choices = max(max_choices, end - start)
		nondet_states += end - start > 1
		for row in range(start, end):
			raw = [(e.column, e.value) for e in m.get_row(row) if parametric or e.value != 0]
			max_branching = max(max_branching, len(raw))
			targets.update(c for c, _ in raw)
			if parametric:
				param_trans += sum(1 for _, v in raw if not v.is_constant())
				continue
			entries = [(c, float(v)) for c, v in raw]  # exact UMB files give rationals
			if keep_entries:
				for c, v in entries:
					entries_out[0].append(state)
					entries_out[1].append(c)
					entries_out[2].append(v)
			for (_, v), (_, f) in zip(raw, entries):
				if f == 0 and (tiny is None or v < tiny):
					tiny = v  # below the double range
			total = sum(v for _, v in entries)
			scale = total if total > 0 and abs(total - 1.0) > 1e-9 else 1.0  # rows that sum to 1 are probabilities
			row_probs = [v / scale for _, v in entries]
			for (col, _), p in zip(entries, row_probs):
				min_prob = min(min_prob, p)
				probs.add(float("%.12g" % p))
				if col == state and p < 1 - 1e-12:
					max_self_loop = max(max_self_loop, p)
			h = branching_entropy(row_probs)
			entropy_sum += h
			entropy_rows += 1
			entropy_max = max(entropy_max, h)
		succ[state] = list(targets)
	s = {"max-branching": max_branching}
	if nondet:
		s["max-choices"] = max_choices
		s["nondeterministic-states"] = nondet_states
	if parametric:
		s["parametric-branches"] = param_trans
	if probs:
		s["min-nonzero-probability"] = decimal_text(tiny) if tiny is not None else float("%.12g" % min_prob)
		s["distinct-probabilities"] = len(probs)
		s["mean-branching-entropy"] = float("%.6g" % (entropy_sum / entropy_rows)) if entropy_rows else 0.0
		s["max-branching-entropy"] = float("%.6g" % entropy_max)
		s["max-self-loop-probability"] = float("%.12g" % max_self_loop)
	if exit_rates is not None:
		rates = [r for i, r in enumerate(exit_rates) if r > 0 and (markovian is None or markovian.get(i))]
		if rates:
			s["rate-ratio"] = max(rates) / min(rates)
	return s, succ, entries_out


def component_characteristics(succ, nondet):
	"""Strongly connected components. Cycles outside bottom SCCs are what slow down value iteration.
	Returns (characteristics, component id per state, whether each component is bottom)."""
	ncomp, largest, comp = strongly_connected_components(succ)
	sizes, leaves, cyclic = component_shapes(succ, comp, ncomp)
	transient_cycles = [c for c in range(ncomp) if cyclic[c] and not leaves[c]]
	s = {"sccs": ncomp, "max-scc-size": largest, "cyclic-sccs": len(transient_cycles),
		"states-in-cyclic-sccs": sum(sizes[c] for c in transient_cycles)}
	if not nondet:
		s["bsccs"] = sum(leaves)
		s["nontrivial-bsccs"] = sum(1 for c in range(ncomp) if leaves[c] and sizes[c] > 1)
	return s, comp, leaves


def chain_matrix(n, rows, cols, vals, rates):
	"""Sparse transition matrix of a DTMC, or the uniformised DTMC of a CTMC (P = I + Q/q, q the largest exit rate)."""
	P = sp.csr_matrix((np.asarray(vals, dtype=float), (np.asarray(rows), np.asarray(cols))), shape=(n, n))
	if rates:
		q = max(rates)
		exit_ = np.asarray(P.sum(axis=1)).ravel()
		P = (sp.identity(n, format="csr") + (P - sp.diags(exit_)) / q).tocsr()
		P.eliminate_zeros()  # the diagonal of states with the largest exit rate
	return P


def matrix_successors(P):
	"""Successor lists of a sparse matrix. For a uniformised CTMC they include the self-loops that uniformisation adds,
	which matter for periods: a bottom SCC with such a self-loop is aperiodic."""
	return [P.indices[P.indptr[v]:P.indptr[v + 1]].tolist() for v in range(P.shape[0])]


def spectral(P, comp, leaves, succ):
	"""Spectral statistics of a DTMC, or of the uniformised DTMC of a CTMC (P = I + Q/q, q the largest exit rate).

	The spectrum of P is the union of the spectra of its diagonal blocks: one per bottom SCC, plus the transient
	states. A bottom SCC with period d has exactly d eigenvalues of modulus 1 (the d-th roots of unity, eigenvalue 1
	among them); all eigenvalues of the transient block have modulus below 1. So:
	- relaxation-time: 1 / (1 - λ2), where λ2 is the largest eigenvalue modulus below 1, i.e. after removing all copies
	  of eigenvalue 1 (and the other roots of unity of periodic bottom SCCs): the maximum of the transient spectral
	  radius and, for every bottom SCC, its (d+1)-th largest eigenvalue modulus. It is the time scale (in steps) on
	  which the transient distribution converges; 1 if there is no eigenvalue below 1 other than 0 (e.g. only
	  absorbing states). λ2 itself is not stored: the relaxation time holds the same information.
	- transient-spectral-radius: the spectral radius of the transient block. It governs value iteration for
	  reachability: the error shrinks by about this factor per iteration. It is 0 when the transient states are acyclic.
	Values within RESOLUTION of 1 are left out: floating point cannot tell them apart from 1."""
	n = P.shape[0]
	out, notes = {}, []
	below_one = []  # per block: the largest eigenvalue modulus below 1

	transient = [v for v in range(n) if not leaves[comp[v]]]
	if transient:
		comp_size = {}
		for v in transient:
			comp_size[comp[v]] = comp_size.get(comp[v], 0) + 1
		cyclic = any(c > 1 for c in comp_size.values()) or any(v in succ[v] for v in transient)
		if not cyclic:
			rho = 0.0
		else:
			idx = np.asarray(transient)
			rho = top_moduli(P[idx][:, idx], 3)[0]
		if rho > 1 - RESOLUTION:
			notes.append("transient spectral radius within %g of 1" % RESOLUTION)
		else:
			out["transient-spectral-radius"] = float("%.10g" % rho)
		below_one.append(rho)

	for states in bottom_blocks(comp, leaves):
		if len(states) == 1:
			continue  # an absorbing state: only eigenvalue 1
		d = bscc_period(states, succ)
		if d >= len(states):
			continue  # a pure cycle: only roots of unity
		if len(states) > 1500 and d + 1 > 20:
			notes.append("bottom SCC with %d states and period %d skipped" % (len(states), d))
			continue
		idx = np.asarray(states)
		moduli = top_moduli(P[idx][:, idx], d + 1)
		below_one.append(moduli[d] if len(moduli) > d else 0.0)

	second = max(below_one, default=0.0)
	if second > 1 - RESOLUTION:
		notes.append("second eigenvalue within %g of 1" % RESOLUTION)
	elif not any("skipped" in x for x in notes):
		out["relaxation-time"] = float("%.6g" % (1.0 / (1.0 - second)))
	if notes:
		out["spectral-analysis"] = "; ".join(notes)
	return out


def mixing(P, comp, leaves, succ, initial, limit, budget):
	"""Mixing time from the initial distribution (uniform over the initial states): the number of steps t until the
	total variation distance between the distribution after t steps and its limit is at most MIXING_EPSILON.
	The limit is computed exactly per bottom SCC: the probability of reaching it (a linear system over the transient
	states) times its stationary distribution. A periodic bottom SCC that is reached has no limit. 'budget' (seconds)
	bounds the iteration, counted from the start (the linear systems included). Returns (fields, note)."""
	start = time.time()
	n = P.shape[0]
	x0 = np.zeros(n)
	x0[initial] = 1.0 / len(initial)
	transient = np.asarray([v for v in range(n) if not leaves[comp[v]]], dtype=int)
	if len(transient) > limit:
		return {}, "mixing time skipped: more than %d transient states" % limit
	mass = x0.copy()  # probability of first entering the bottom SCCs at each state
	if len(transient):
		A = (sp.identity(len(transient), format="csr") - P[transient][:, transient]).T.tocsc()
		visits = sla.spsolve(A, x0[transient])
		mass += P[transient].T @ visits
		mass[transient] = 0.0
	limit_dist = np.zeros(n)
	for states in bottom_blocks(comp, leaves):
		reach = float(mass[states].sum())
		if reach <= 0:
			continue
		if len(states) == 1:
			limit_dist[states[0]] += reach
			continue
		if bscc_period(states, succ) > 1:
			return {}, "no mixing time: a periodic bottom SCC is reached"
		if len(states) > limit:
			return {}, "mixing time skipped: bottom SCC with more than %d states" % limit
		idx = np.asarray(states)
		A = (P[idx][:, idx].T - sp.identity(len(states), format="csr")).tolil()
		A[len(states) - 1, :] = 1.0
		b = np.zeros(len(states))
		b[-1] = 1.0
		limit_dist[idx] += reach * sla.spsolve(A.tocsc(), b)
	PT = P.T.tocsr()
	max_steps = max(1, min(10 ** 6, int(2e9 / max(1, P.nnz))))
	x, t = x0, 0
	while 0.5 * np.abs(x - limit_dist).sum() > MIXING_EPSILON:
		if t >= max_steps or time.time() - start > budget:
			return {}, "mixing time above %d steps (not computed further)" % t
		x = PT @ x
		t += 1
	return {"mixing-time": t}, None


def convergence_characteristics(n, entries, rates, comp, leaves, initial, mixing_limit, mixing_budget, spectral_budget):
	"""Relaxation time and transient spectral radius (spectral()) and mixing time (mixing()) of a DTMC or CTMC, each
	within its time budget (see within()). A failure (e.g. no ARPACK convergence) or a budget that runs out leaves the
	values out and says why."""
	try:
		P = chain_matrix(n, *entries, rates)
		succ = matrix_successors(P)
	except Exception as e:
		return {"spectral-analysis": "failed: %s" % str(e)[:200]}
	status, s = within(spectral_budget, spectral, P, comp, leaves, succ)
	if status != "ok":
		s = {"spectral-analysis": s or "not finished within %g s" % spectral_budget}
	if n <= mixing_limit:
		# mixing() stops its iteration itself when the budget runs out; the margin is for that last step.
		status, out = within(mixing_budget + 30, mixing, P, comp, leaves, succ, initial, mixing_limit, mixing_budget)
		if status == "ok":
			fields, note = out
			s.update(fields)
			if note:
				s["mixing-analysis"] = note
		else:
			s["mixing-analysis"] = out or "limit distribution not computed within %g s" % mixing_budget
	return s


def mec_characteristics(model):
	"""Maximal end components. A MEC can be left if one of its states has a choice outside the MEC (all choices that
	stay inside belong to it)."""
	m = model.transition_matrix
	mec_sizes, exitable = [], []
	for mec in stormpy.analysis.get_maximal_end_components(model):
		states, leaves_mec = 0, False
		for state, choices in mec:
			states += 1
			if len(list(choices)) < m.get_row_group_end(state) - m.get_row_group_start(state):
				leaves_mec = True
		mec_sizes.append(states)
		exitable.append(leaves_mec)
	return {
		"mecs": len(mec_sizes),
		"max-mec-size": max(mec_sizes) if mec_sizes else 0,
		"states-in-mecs": sum(mec_sizes),
		"nontrivial-mecs": sum(1 for k in mec_sizes if k > 1),
		"states-in-nontrivial-mecs": sum(k for k in mec_sizes if k > 1),
		"exitable-mecs": sum(exitable),
		"states-in-exitable-mecs": sum(k for k, e in zip(mec_sizes, exitable) if e),
	}


def analyse(model, graph_limit, spectral_limit=500000, mixing_limit=200000, mixing_budget=300.0, groups=GROUPS,
		spectral_budget=600.0):
	"""The characteristics of the given groups (see CHARACTERISTIC_GROUPS); "size" is always included. Groups that
	another one needs are computed too, but only the requested ones are returned."""
	mtype = str(model.model_type).split(".")[-1].lower()
	nondet = model.is_nondeterministic_model or model.nr_choices != model.nr_states  # stormpy says False for games
	parametric = "RationalFunction" in type(model).__name__
	n = model.nr_states
	s = size_characteristics(model, mtype, nondet, parametric)
	if n > graph_limit:
		s["graph-analysis"] = "skipped: more than %d states" % graph_limit
		return s
	if "rewards" in groups:
		s.update(reward_characteristics(model))
	chain = not nondet and not parametric and mtype in ("dtmc", "ctmc") and n <= spectral_limit
	convergence = chain and "convergence" in groups
	if convergence or {"branches", "components", "distances"} & set(groups):
		exit_rates = list(model.exit_rates) if mtype in ("ctmc", "ma") else None
		markovian = model.markovian_states if mtype == "ma" else None
		trans, succ, entries = branch_characteristics(model, nondet, parametric, exit_rates, markovian, convergence)
		if "branches" in groups:
			s.update(trans)
		initial = list(model.initial_states)
		if convergence or "components" in groups:
			comps, comp, leaves = component_characteristics(succ, nondet)
			if "components" in groups:
				s.update(comps)
		if convergence:
			s.update(convergence_characteristics(n, entries, exit_rates if mtype == "ctmc" else None, comp, leaves,
				initial, mixing_limit, mixing_budget, spectral_budget))
	if nondet and not parametric and "mecs" in groups:  # stormpy has no end-component analysis for parametric models
		s.update(mec_characteristics(model))
	if "distances" in groups:
		s["bfs-depth"], mean_distance = bfs_distances(succ, initial)
		s["mean-distance"] = float("%.6g" % mean_distance)
	return s


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("--file", required=True, help="JANI (.jani, .jani.gz, parametric too), UMB (.umb) or DRN (.drn, .drn.gz) file")
	ap.add_argument("--constants", default="")
	ap.add_argument("--graph-limit", type=int, default=2000000)
	ap.add_argument("--spectral-limit", type=int, default=500000, help="largest chain (states) for the eigenvalues")
	ap.add_argument("--spectral-budget", type=float, default=600.0, help="seconds for the eigenvalues")
	ap.add_argument("--mixing-limit", type=int, default=200000, help="largest chain (states) for the mixing time")
	ap.add_argument("--mixing-budget", type=float, default=300.0, help="seconds for the mixing time")
	ap.add_argument("--parametric", action="store_true", help="build a parametric model: undefined constants stay symbols")
	ap.add_argument("--only", default=",".join(GROUPS), help="comma-separated groups to compute (size is always included)")
	args = ap.parse_args()
	groups = [g for g in args.only.split(",") if g]
	unknown = [g for g in groups if g not in GROUPS]
	if unknown:
		ap.error("unknown groups %s (known: %s)" % (", ".join(unknown), ", ".join(GROUPS)))
	t0 = time.time()
	path = args.file
	tmpdir = None
	try:
		if path.endswith(".gz"):
			tmpdir = tempfile.mkdtemp()
			plain = os.path.join(tmpdir, os.path.basename(path)[:-3])
			with gzip.open(path, "rb") as src, open(plain, "wb") as dst:
				shutil.copyfileobj(src, dst)
			path = plain
		if path.endswith(".umb"):
			model = stormpy.build_model_from_umb(path)
		elif path.endswith(".drn"):
			model = stormpy.build_model_from_drn(path)
		else:
			prog, _ = stormpy.parse_jani_model(path)
			if args.constants:
				prog, _ = stormpy.instantiate_constants(prog, args.constants)
			# Parametric models keep undefined (symbolic) constants.
			model = stormpy.build_model[stormpy.RationalFunction](prog) if args.parametric else stormpy.build_model(prog)
		build_time = time.time() - t0
		stats = analyse(model, args.graph_limit, args.spectral_limit, args.mixing_limit, args.mixing_budget, groups,
			args.spectral_budget)
		out = {"ok": True, "model-type": str(model.model_type).split(".")[-1].lower(), "characteristics": stats,
			"build-time": round(build_time, 3), "total-time": round(time.time() - t0, 3), "stormpy": stormpy.__version__}
	except Exception as e:  # report instead of crashing, so the driver can record why
		out = {"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:500]), "stormpy": stormpy.__version__}
	finally:
		if tmpdir:
			shutil.rmtree(tmpdir, ignore_errors=True)
	print(json.dumps(out))


if __name__ == "__main__":
	sys.exit(main())
