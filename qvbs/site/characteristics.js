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
const CHAIN_TYPES = ["dtmc", "ctmc", "pdtmc"];
const RATE_TYPES = ["ctmc", "ma", "ctmdp"];

/* All characteristics fields, in display order, with the group they are shown under and the model types they apply to. */
const STAT_GROUPS = ["Size", "Components", "Probabilities", "Rewards", "Convergence", "Distances", "Shape"];
const STAT_FIELDS = [
	{ key: "states", label: "States", group: "Size", desc: "Reachable states" },
	{ key: "choices", label: "Choices", group: "Size", types: NONDET_TYPES, desc: "Nondeterministic choices" },
	{ key: "branches", label: "Branches", group: "Size", desc: "Probabilistic branches of all choices together: the non-zero entries of the transition matrix" },
	{ key: "markovian-states", label: "Markovian states", group: "Size", types: ["ma"], desc: "States with exponentially timed transitions" },
	{ key: "observations", label: "Observations", group: "Size", types: ["pomdp"], desc: "Number of observations" },
	{ key: "max-observation-size", label: "Largest observation", group: "Size", types: ["pomdp"], desc: "Largest number of states that share an observation" },
	{ key: "players", label: "Players", group: "Size", types: ["tsg"], desc: "Number of players" },
	{ key: "clocks", label: "Clocks", group: "Size", types: ["pta"], desc: "Clock variables of the PTA itself, read from its JANI file (the other characteristics are those of its digital-clocks MDP)" },
	{ key: "max-clock-constant", label: "Max. clock constant", group: "Size", types: ["pta"], desc: "Largest constant a clock is compared with in this instance, read from the PTA's JANI file; not given when a clock is compared with an expression over state variables. In the digital-clocks MDP a clock takes the integer values from 0 to this + 1, so the state space grows with it" },
	{ key: "parameters", label: "Parameters", group: "Size", types: ["pdtmc", "pmdp"], desc: "Parameters occurring in the built model" },
	{ key: "parametric-branches", label: "Parametric branches", group: "Size", types: ["pdtmc", "pmdp"], desc: "Branches whose probability depends on a parameter" },
	{ key: "sccs", label: "SCCs", group: "Components", desc: "Strongly connected components of the state graph" },
	{ key: "max-scc-size", label: "Largest SCC", group: "Components", desc: "States in the largest strongly connected component" },
	{ key: "bsccs", label: "BSCCs", group: "Components", types: CHAIN_TYPES, desc: "Bottom strongly connected components" },
	{ key: "nontrivial-bsccs", label: "Nontrivial BSCCs", group: "Components", types: CHAIN_TYPES, desc: "Bottom strongly connected components with at least 2 states (they matter for steady-state analysis)" },
	{ key: "mecs", label: "MECs", group: "Components", types: NONDET_TYPES, desc: "Maximal end components" },
	{ key: "max-mec-size", label: "Largest MEC", group: "Components", types: NONDET_TYPES, desc: "States in the largest maximal end component" },
	{ key: "states-in-mecs", label: "States in MECs", group: "Components", types: NONDET_TYPES, desc: "States that belong to some maximal end component" },
	{ key: "nontrivial-mecs", label: "Nontrivial MECs", group: "Components", types: NONDET_TYPES, desc: "Maximal end components with at least 2 states" },
	{ key: "states-in-nontrivial-mecs", label: "States in nontrivial MECs", group: "Components", types: NONDET_TYPES, desc: "States in maximal end components with at least 2 states" },
	{ key: "exitable-mecs", label: "Exitable MECs", group: "Components", types: NONDET_TYPES, desc: "Maximal end components that some choice leaves, so a scheduler can stay in them forever or leave. These are the ones value iteration and interval iteration have to deal with (e.g. by collapsing them); end components that cannot be left behave like bottom SCCs" },
	{ key: "states-in-exitable-mecs", label: "States in exitable MECs", group: "Components", types: NONDET_TYPES, desc: "States in maximal end components that some choice leaves" },
	{ key: "cyclic-sccs", label: "Cyclic transient SCCs", group: "Components", desc: "Strongly connected components with a cycle (at least 2 states, or a self-loop) that the model can leave. Cycles outside bottom components are what slow down value iteration" },
	{ key: "states-in-cyclic-sccs", label: "States in cyclic transient SCCs", group: "Components", desc: "States in strongly connected components with a cycle that the model can leave" },
	{ key: "min-nonzero-probability", label: "Min. probability", group: "Probabilities", real: true, desc: "Smallest non-zero branch probability" },
	{ key: "distinct-probabilities", label: "Distinct prob.", group: "Probabilities", desc: "Number of distinct branch probabilities" },
	{ key: "rate-ratio", label: "Rate ratio", group: "Probabilities", real: true, types: RATE_TYPES, desc: "Largest exit rate divided by the smallest: a stiffness indicator" },
	{ key: "mean-branching-entropy", label: "Mean branching entropy", group: "Probabilities", real: true, desc: "Shannon entropy −Σ p·log₂ p in bits of a choice's successor distribution, averaged over all choices (CTMC: of the embedded DTMC). 0 when every step is deterministic, log₂ k for k equally likely successors: how random a step is" },
	{ key: "max-branching-entropy", label: "Max. branching entropy", group: "Probabilities", real: true, desc: "Largest Shannon entropy in bits of a choice's successor distribution" },
	{ key: "max-self-loop-probability", label: "Max. self-loop prob.", group: "Probabilities", real: true, nearOne: true, desc: "Largest self-loop probability below 1 (CTMC: of the embedded DTMC); 0 if there is none. Close to 1, value iteration makes little progress per step" },
	{ key: "transient-spectral-radius", label: "Transient spectral radius", group: "Convergence", real: true, nearOne: true, types: ["dtmc", "ctmc"], desc: "Spectral radius of the transition matrix on the states outside bottom SCCs (CTMC: uniformised): the error of value iteration for reachability shrinks by about this factor per step; 0 if those states are acyclic" },
	{ key: "rewards", label: "Reward structures", group: "Rewards", desc: "Number of reward structures in the built model (UMB: rewards; Storm: reward models)" },
	{ key: "min-nonzero-reward", label: "Min. reward", group: "Rewards", real: true, desc: "Smallest non-zero reward magnitude over all rewards (state, choice and branch rewards)" },
	{ key: "max-reward", label: "Max. reward", group: "Rewards", real: true, desc: "Largest reward magnitude over all rewards" },
	{ key: "reward-ratio", label: "Reward ratio", group: "Rewards", real: true, desc: "Largest ratio of the largest to the smallest non-zero reward within one reward. Large ratios make expected-reward computations numerically harder, like small probabilities do for reachability" },
	{ key: "relaxation-time", label: "Relaxation time", group: "Convergence", real: true, types: ["dtmc", "ctmc"], desc: "1 / (1 − λ₂), in steps (CTMC: of the uniformised chain), where λ₂ is the largest eigenvalue modulus below 1 of the transition matrix after removing every eigenvalue 1 (and the roots of unity of periodic bottom SCCs). The time scale on which the distribution converges, from any start: large means slow. The mixing time lies between about (relaxation time − 1)·ln(1/2ε) and relaxation time·ln(1/(ε·π_min)). Computed up to 500,000 states" },
	{ key: "mixing-time", label: "Mixing time", group: "Convergence", types: ["dtmc", "ctmc"], desc: "Steps (CTMC: of the uniformised chain) until the distribution from the initial states is within total variation distance 10⁻⁶ of its limit; computed up to 200,000 states, and not given when it exceeds the step limit or a reached bottom SCC is periodic" },
	{ key: "initial-states", label: "Initial states", group: "Shape", desc: "Number of initial states" },
	{ key: "mean-branching", label: "Mean branching", group: "Shape", real: true, desc: "Successors per choice on average: branches / choices (Markov chains: branches / states)" },
	{ key: "max-branching", label: "Max. branching", group: "Shape", desc: "Largest number of successors of a single choice" },
	{ key: "mean-choices", label: "Mean choices", group: "Shape", real: true, types: NONDET_TYPES, desc: "Choices per state on average: choices / states" },
	{ key: "max-choices", label: "Max. choices", group: "Shape", types: NONDET_TYPES, desc: "Largest number of choices of a single state" },
	{ key: "nondeterministic-states", label: "Nondet. states", group: "Shape", types: NONDET_TYPES, desc: "States with more than one choice" },
	{ key: "bfs-depth", label: "BFS depth", group: "Distances", desc: "Longest shortest path from an initial state (the eccentricity of the initial state)" },
	{ key: "mean-distance", label: "Mean distance", group: "Distances", real: true, desc: "Mean shortest-path distance from the initial states over all states. Distances predicted convergence speed much better than the number of states in the studies cited below" },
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
