/* Characteristics of instances (scripts/compute_characteristics.py): the fields in display order, and how they are
 * formatted. Shared by the website (app.js, presets.js) and the submission helper (submit/submit.js); the functions
 * use the page's esc(). */
"use strict";

const COMPUTED = "compute_characteristics.py";

function computedStats(inst) {
	return (inst.characteristics || []).find(s => s.note === COMPUTED);
}

/* Model types a statistic makes sense for (undefined: all types). */
const NONDET_TYPES = ["mdp", "ma", "ctmdp", "pta", "sta", "pomdp", "tsg", "imdp", "pmdp"];
const RATE_TYPES = ["ctmc", "ma", "ctmdp"];

/* All characteristics fields, in display order, with the section they are shown under and the model types they apply
 * to. The sections differ from the computation groups of scripts/qvbs_common.py (CHARACTERISTIC_GROUPS); DESIGN.md, "Characteristics",
 * says how each one is computed. */
const STAT_GROUPS = ["Size", "Type-specific", "Shape", "Probabilities and rates", "Graph", "End components / BSCCs", "Rewards", "Convergence", "Symbolic"];
const NONPARAM_TYPES = ["dtmc", "ctmc", "mdp", "ma"];
const STAT_FIELDS = [
	{ key: "states", label: "States", group: "Size", desc: "Reachable states" },
	{ key: "choices", label: "Choices", group: "Size", types: NONDET_TYPES, desc: "Choices of all states together (rows of the transition matrix)" },
	{ key: "branches", label: "Branches", group: "Size", desc: "Probabilistic successors of all choices together (non-zero matrix entries)" },
	{ key: "markovian-states", label: "Markovian states", group: "Type-specific", types: ["ma"], desc: "States with exponentially timed transitions; the others choose immediately" },
	{ key: "observations", label: "Observations", group: "Type-specific", types: ["pomdp"], desc: "Number of observations" },
	{ key: "max-observation-size", label: "Largest observation", group: "Type-specific", types: ["pomdp"], desc: "Most states that share one observation" },
	{ key: "players", label: "Players", group: "Type-specific", types: ["tsg"], desc: "Number of players" },
	{ key: "clocks", label: "Clocks", group: "Type-specific", types: ["pta"], desc: "Clock variables of the PTA itself; the other characteristics are of its digital-clocks MDP" },
	{ key: "max-clock-constant", label: "Max. clock constant", group: "Type-specific", types: ["pta"], desc: "Largest constant a clock is compared with; in the digital-clocks MDP each clock ranges over 0 to this + 1. — if a clock is compared with a variable expression or another clock" },
	{ key: "parameters", label: "Parameters", group: "Type-specific", types: ["pdtmc", "pmdp"], desc: "Parameters in the built model" },
	{ key: "parametric-branches", label: "Parametric branches", group: "Type-specific", types: ["pdtmc", "pmdp"], desc: "Branches whose probability depends on a parameter" },
	{ key: "initial-states", label: "Initial states", group: "Shape", desc: "Number of initial states; tools differ in how they support more than one" },
	{ key: "mean-choices", label: "Mean choices", group: "Shape", real: true, types: NONDET_TYPES, desc: "Choices per state on average" },
	{ key: "max-choices", label: "Max. choices", group: "Shape", types: NONDET_TYPES, desc: "Most choices of one state" },
	{ key: "nondeterministic-states", label: "Nondet. states", group: "Shape", types: NONDET_TYPES, desc: "States with more than one choice" },
	{ key: "mean-branching", label: "Mean branching", group: "Shape", real: true, desc: "Branches per choice on average (Markov chains: per state)" },
	{ key: "max-branching", label: "Max. branching", group: "Shape", desc: "Most branches of one choice" },
	{ key: "min-nonzero-probability", label: "Min. probability", group: "Probabilities and rates", real: true, desc: "Smallest non-zero branch probability (CTMC: of the embedded DTMC); tiny values strain floating-point precision and slow convergence" },
	{ key: "distinct-probabilities", label: "Distinct prob.", group: "Probabilities and rates", desc: "Number of distinct branch probabilities; few favour MTBDDs and exact arithmetic" },
	{ key: "max-self-loop-probability", label: "Max. self-loop prob.", group: "Probabilities and rates", real: true, nearOne: true, desc: "Largest self-loop probability below 1 (CTMC: of the embedded DTMC), 0 if none; near 1, value iteration progresses slowly" },
	{ key: "max-exit-rate", label: "Max. exit rate", group: "Probabilities and rates", real: true, types: RATE_TYPES, desc: "Largest exit rate, the uniformisation rate: time-bounded analysis takes about this × the time bound steps" },
	{ key: "rate-ratio", label: "Rate ratio", group: "Probabilities and rates", real: true, types: RATE_TYPES, desc: "Largest exit rate divided by the smallest: how stiff the model is" },
	{ key: "max-scc-size", label: "Largest SCC", group: "Graph", desc: "States in the largest strongly connected component: the largest block an SCC-by-SCC solver handles at once" },
	{ key: "transient-cycle-states", label: "States on transient cycles", group: "Graph", desc: "States in SCCs that have a cycle and can be left; 0 means acyclic outside the bottom SCCs" },
	{ key: "bfs-depth", label: "BFS depth", group: "Graph", desc: "Longest shortest path from an initial state: the levels of a breadth-first exploration" },
	{ key: "nontrivial-mecs", label: "Nontrivial ECs/BSCCs", group: "End components / BSCCs", desc: "Maximal end components with at least 2 states (Markov chains: bottom SCCs)" },
	{ key: "max-mec-size", label: "Largest EC/BSCC", group: "End components / BSCCs", desc: "States in the largest maximal end component (Markov chains: the largest bottom SCC)" },
	{ key: "exitable-mecs", label: "Exitable ECs", group: "End components / BSCCs", types: NONDET_TYPES, desc: "Maximal end components that some choice leaves; value and interval iteration must treat them specially, e.g. by collapsing them" },
	{ key: "states-in-exitable-mecs", label: "States in exitable ECs", group: "End components / BSCCs", types: NONDET_TYPES, desc: "States in maximal end components that some choice leaves" },
	{ key: "rewards", label: "Reward structures", group: "Rewards", desc: "Reward structures in the built model" },
	{ key: "reward-ratio", label: "Reward ratio", group: "Rewards", real: true, desc: "Largest ratio of largest to smallest non-zero value within one reward structure; large ratios make expected rewards numerically harder" },
	{ key: "zero-reward-ec-states", label: "Zero-reward EC states", group: "Rewards", types: NONDET_TYPES, desc: "States in exitable end components where every state and choice has reward 0 (worst reward structure); they give expected-reward value iteration several fixed points" },
	{ key: "transient-relaxation-time", label: "Transient relaxation time", group: "Convergence", real: true, types: ["dtmc", "ctmc"], desc: "1 / (1 − ρ), with ρ the spectral radius outside the bottom SCCs (CTMC: uniformised): reachability value iteration needs about this × ln(1/ε) steps. 1 if there are no such states or they are acyclic; — if ρ is within 10⁻¹² of 1" },
	{ key: "bscc-relaxation-time", label: "BSCC relaxation time", group: "Convergence", real: true, types: ["dtmc", "ctmc"], desc: "1 / (1 − λ₂), with λ₂ the largest eigenvalue modulus below 1 in the bottom SCCs, roots of unity excluded (CTMC: uniformised): how fast the steady state is reached. 1 if all bottom SCCs are single states" },
	{ key: "mixing-time", label: "Mixing time", group: "Convergence", types: ["dtmc", "ctmc"], desc: "Steps until the distribution from the initial states is within total variation distance 10⁻⁶ of its limit (CTMC: uniformised); — above 200,000 states or if a periodic bottom SCC is reached" },
	{ key: "dd-variables", label: "DD variables", group: "Symbolic", types: NONPARAM_TYPES, desc: "Binary variables that encode a state in Storm's symbolic engine (from JANI files)" },
	{ key: "mtbdd-nodes", label: "MTBDD nodes", group: "Symbolic", types: NONPARAM_TYPES, desc: "Nodes of the transition MTBDD in Storm's symbolic engine (default variable order; from JANI files); few nodes per branch favour symbolic tools" },
];
const STAT_BY_KEY = Object.fromEntries(STAT_FIELDS.map(f => [f.key, f]));
const TYPE_NAMES = { pmdp: "pMDP", mdp: "MDP", ma: "MA", ctmdp: "CTMDP", pta: "PTA", sta: "STA", pomdp: "POMDP", tsg: "TSG", imdp: "IMDP", dtmc: "DTMC", ctmc: "CTMC", pdtmc: "pDTMC" };
const typeName = t => TYPE_NAMES[t] || t.toUpperCase();

function statApplies(field, formalism) {
	return !field.types || field.types.includes(formalism);
}

function fmtSig(x, digits = 3) {
	if (!Number.isFinite(x)) return fmtNumber(x);
	const a = Math.abs(x);
	if (a !== 0 && (a < 1e-3 || a >= 1e6)) {
		const [m, e] = x.toExponential(digits - 1).split("e");
		return `${String(Number(m))}·10<sup>${Number(e)}</sup>`;
	}
	return String(Number(x.toPrecision(digits)));
}

function fmtStat(field, v) {
	if (v === undefined || v === null) return `<span class="muted">—</span>`;
	if (v === "∞") return "∞";
	// Values below the double range are stored as decimal strings, e.g. "6.75e-326".
	const tiny = typeof v === "string" && /^([\d.]+)e(-\d+)$/i.exec(v);
	if (tiny) return `<span title="${esc(v)}">${Number(Number(tiny[1]).toPrecision(3))}·10<sup>${Number(tiny[2])}</sup></span>`;
	// Values close to 1 matter: show them as 1 − d.
	if (field.nearOne && v > 0.99 && v < 1) return `<span title="${esc(String(v))}">1 − ${fmtSig(1 - v, 2)}</span>`;
	const text = field.real ? fmtSig(v) : fmtCount(v);
	// Compact forms like 4.3·10⁵ show the exact value on hover.
	return text.includes("<sup>") ? `<span title="${esc(field.real ? String(v) : v.toLocaleString("en-US"))}">${text}</span>` : text;
}

function fmtNumber(x) {
	if (!Number.isFinite(x)) return x > 0 ? "∞" : x < 0 ? "-∞" : "NaN";
	if (Number.isInteger(x) && Math.abs(x) < 1e7) return String(x);
	const a = Math.abs(x);
	if (a !== 0 && (a >= 1e7 || a < 1e-4)) {
		const [m, e] = x.toExponential(4).split("e");
		return `${String(Number(m))}·10<sup>${Number(e)}</sup>`;
	}
	return String(Number(x.toPrecision(6)));
}

function fmtCount(n) {
	if (n === "∞") return "∞";
	if (n < 1e5) return n.toLocaleString("en-US");
	const e = Math.floor(Math.log10(n));
	const m = n / Math.pow(10, e);
	return `${m.toFixed(1).replace(/\.0$/, "")}·10<sup>${e}</sup>`;
}

/* A table of the computed characteristics of instances (rows), with a column for each characteristic some instance
 * has; "" if no instance has computed characteristics. */
function characteristicsTableHtml(instances) {
	const rows = instances.map(i => [i, computedStats(i)]).filter(([, c]) => c);
	if (!rows.length) return "";
	// Only statistics that some instance has (e.g. MECs for MDPs, BSCCs for Markov chains).
	const cols = STAT_FIELDS.filter(f => f.key !== "initial-states" && rows.some(([, c]) => c[f.key] !== undefined));
	return `<div class="table-scroll"><table>
		<thead><tr><th>Instance</th>${cols.map(f => `<th class="num" title="${esc(f.desc)}">${esc(f.label)}</th>`).join("")}</tr></thead>
		<tbody>${rows.map(([i, c]) => `<tr><td class="mono nowrap">${esc(i.id)}</td>${cols.map(f => `<td class="num nowrap">${fmtStat(f, c[f.key])}</td>`).join("")}</tr>`).join("")}</tbody>
	</table></div>`;
}
