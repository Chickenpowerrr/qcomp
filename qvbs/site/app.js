/* QVBS 2 website: an overview of all models (filterable) and a page per model.
 * Reads catalogue.json once; a model page additionally reads models/<id>/model.json.
 * Routing: index.html?<filters> shows the overview, index.html#<model id> a model
 * (the same anchors QVBS 1 used). No libraries, no build step. */
"use strict";

// ------------------------------------------------------------ constants

// "none" is shown as the red Missing badge: no reference result, or only one from an unsound method.
const MEDALS = ["platinum", "gold", "silver", "bronze", "none"];
const MEDAL_INFO = {
	platinum: ["Platinum", "A formally verified checker accepted a certificate for the value. It proves the value for the explicit model that the model checker built; building that model from the model file is still done by unverified code"],
	gold: ["Gold", "No numerical error: exact arithmetic, or a sound method with safe rounding"],
	silver: ["Silver", "Sound method (e.g. interval iteration) in floating point, without safe rounding"],
	bronze: ["Bronze", "Claimed by the modeller based on how the model was constructed (analytical)"],
	none: ["Missing", "No reference result yet, or only a value from an unsound method (e.g. value iteration with a convergence criterion) or simulation"],
};
const isReference = p => p.reference && p.reference.medal !== "none";
const METHOD_NAMES = {
	"exact": "exact arithmetic", "interval-safe-rounding": "sound, safe rounding",
	"interval-float": "sound, floating point", "iterative-unsound": "unsound iteration", "simulation": "simulation",
	"analytical": "analytical", "claimed": "claimed", "unknown": "unknown",
};
const FORMALISMS = {
	dtmc: "Discrete-time Markov chain", ctmc: "Continuous-time Markov chain", mdp: "Markov decision process",
	ctmdp: "Continuous-time MDP", ma: "Markov automaton", pta: "Probabilistic timed automaton",
	sta: "Stochastic timed automaton", ha: "Hybrid automaton", pha: "Probabilistic hybrid automaton",
	sha: "Stochastic hybrid automaton", pomdp: "Partially observable MDP", tsg: "Turn-based stochastic game",
	imdp: "Interval MDP", pdtmc: "Parametric DTMC", pmdp: "Parametric MDP",
};
/* Structural features derived from computed characteristics, used as an overview filter. */
const STRUCTURE = {
	"nontrivial-ecs": ["Exitable end components", "Some instance has a maximal end component that a choice can leave (for instances analysed before this field existed: one with more than one state)",["mdp", "ma", "ctmdp", "pta", "sta", "pomdp", "tsg", "imdp", "pmdp"]],
	"small-probs": ["Small probabilities", "Some instance has a branch probability below 10⁻⁴"],
	"stiff": ["Stiff", "Some instance has exit rates differing by a factor of more than 10⁴", ["ctmc", "ma", "ctmdp"]],
	"large-scc": ["Large SCCs", "Some instance has a strongly connected component with more than 10⁴ states"],
};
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
	{ key: "rewards", label: "Rewards", group: "Rewards", desc: "Number of rewards in the built model (UMB: reward annotations; PRISM: reward structures)" },
	{ key: "min-nonzero-reward", label: "Min. reward", group: "Rewards", real: true, desc: "Smallest non-zero reward magnitude over all rewards (state, choice and branch rewards)" },
	{ key: "max-reward", label: "Max. reward", group: "Rewards", real: true, desc: "Largest reward magnitude over all rewards" },
	{ key: "reward-ratio", label: "Reward ratio", group: "Rewards", real: true, desc: "Largest ratio of the largest to the smallest non-zero reward within one reward. Large ratios make expected-reward computations numerically harder, like small probabilities do for reachability" },
	{ key: "relaxation-time", label: "Relaxation time", group: "Convergence", real: true, types: ["dtmc", "ctmc"], desc: "1 / (1 − λ₂), in steps (CTMC: of the uniformised chain), where λ₂ is the largest eigenvalue modulus below 1 of the transition matrix after removing every eigenvalue 1 (and the roots of unity of periodic bottom SCCs). The time scale on which the distribution converges, from any start: large means slow. The mixing time lies between about (relaxation time − 1)·ln(1/2ε) and relaxation time·ln(1/(ε·π_min)). Computed up to 500,000 states" },
	{ key: "mixing-time", label: "Mixing time", group: "Convergence", types: ["dtmc", "ctmc"], desc: "Steps (CTMC: of the uniformised chain) until the distribution from the initial states is within total variation distance 10⁻⁶ of its limit; computed up to 200,000 states, and not given when it exceeds the step limit or a reached bottom SCC is periodic" },
	{ key: "initial-states", label: "Initial states", group: "Shape", desc: "Number of initial states" },
	{ key: "max-branching", label: "Max. branching", group: "Shape", desc: "Largest number of successors of a single choice" },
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

/* Model types the characteristics views are about: the selected types, or every type in the set. */
function statTypes() {
	return S.filters && S.filters.type.size ? [...S.filters.type] : [...new Set(S.models.map(m => m.formalism))];
}

/* Characteristics that apply to at least one of those types. */
function visibleStatFields() {
	const types = statTypes();
	return STAT_FIELDS.filter(f => types.some(t => statApplies(f, t)));
}

function appliesNote(field) {
	return field.types ? ` (${[...new Set(field.types.filter(t => S.models.some(m => m.formalism === t)).map(typeName))].join(", ")} only)` : "";
}
// Few default columns, so the table stays readable; the Columns menu adds more.
const DEFAULT_COLS = ["states", "choices", "branches", "max-scc-size"];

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

/* Parse a filter bound such as 1000, 1e4, 10^6, 2·10^5 or 50k. Returns null for empty input and NaN for invalid input. */
function parseBound(s) {
	s = String(s || "").trim().replace(/\s+/g, "").replace(/,/g, "");
	if (!s) return null;
	s = s.replace(/^(\d*\.?\d*)[·x*×]10\^(-?\d+)$/i, (all, m, e) => `${m || 1}e${e}`).replace(/^10\^(-?\d+)$/, "1e$1");
	const suffix = { k: 1e3, m: 1e6, g: 1e9 }[s.slice(-1).toLowerCase()];
	const n = suffix ? Number(s.slice(0, -1)) * suffix : Number(s);
	return Number.isFinite(n) ? n : NaN;
}

const PTYPES = {
	P: "Probabilistic reachability", Pb: "Bounded probabilistic reachability", E: "Expected reward or time",
	Eb: "Bounded expected reward", Ei: "Instantaneous expected reward", S: "Steady-state",
	MO: "Multi-objective", LTL: "LTL",
};

/* The Property types filter, over the property shapes in the catalogue (scripts/property_shapes.py). Each measure is a
 * chip; its rows of sub-chips narrow it down along one dimension of the shape. Chip values: "P", "P:time", and for the
 * objectives of multi-objective properties "MO:E", "MO:E:total". */
const MEASURE_ABBREV = { probability: "P", expectation: "E", "long-run": "S", ltl: "LTL", "multi-objective": "MO" };
const PROP_FILTER = {
	P: { label: "Probability", title: "Probability of reaching a target or of a path formula (P in the tables)", rows: {
		bounds: { label: "Bound", values: s => s.bounds || ["unbounded"], chips: {
			unbounded: ["Unbounded", "No bound on time, steps or reward"],
			time: ["Time-bounded", "Within a time bound"], step: ["Step-bounded", "Within a number of steps"],
			reward: ["Reward-bounded", "Within a bound on an accumulated reward"] } } } },
	E: { label: "Expected reward", title: "Expected accumulated reward, time or number of steps (E in the tables)", rows: {
		horizon: { label: "Reward", values: s => [s.horizon], chips: {
			reach: ["Reachability", "Reachability reward: accumulated until a target is reached"],
			total: ["Total", "Total reward: accumulated over the whole run, without a target"],
			cumulative: ["Cumulative", "Cumulative reward: accumulated up to a time or step bound"],
			instant: ["Instantaneous", "Instantaneous reward: the reward at a time or step instant"] } } } },
	S: { label: "Long-run average", title: "Long-run average reward or steady-state probability (S in the tables)", rows: {} },
	LTL: { label: "LTL", title: "Probability of an LTL formula", rows: {} },
	MO: { label: "Multi-objective", title: "Several objectives at once (MO in the tables)", rows: {
		query: { label: "Query", values: s => [s.query], chips: {
			pareto: ["Pareto", "Pareto query: the Pareto front, the optimal tradeoffs between two or more optimised objectives"],
			numerical: ["Numerical", "Numerical query: the optimum of one objective while the others meet their bounds"],
			achievability: ["Achievability", "Achievability query: whether one strategy meets the bounds of all objectives (yes or no)"] } },
		objectives: { label: "Objectives", objectives: ["P", "E", "S"] } } },
};

/* All filter values a shape has: its measure, its value in every row, and those of its objectives. */
function shapeTokens(shape, prefix = "") {
	const top = prefix + MEASURE_ABBREV[shape.measure];
	const out = [top];
	for (const [rk, row] of Object.entries(PROP_FILTER[MEASURE_ABBREV[shape.measure]].rows)) {
		if (row.objectives) for (const o of shape.objectives || []) out.push(...shapeTokens(o, top + ":"));
		else for (const v of row.values(shape)) if (v) out.push(top + ":" + v);
	}
	return out;
}

/* Whether a shape fits the selection. A selected measure takes all its properties; otherwise every row with selected
 * chips must fit: "uses" mode, the shape has a selected value in that row (an objective of a selected kind);
 * "only" mode, all its values in that row are selected (all objectives fit). Rows combine with "and". */
function shapeMatches(shape, sel, only, prefix = "") {
	const M = MEASURE_ABBREV[shape.measure], top = prefix + M;
	if (!M) return false;
	if (sel.has(top)) return true;
	let constrained = false;
	for (const [rk, row] of Object.entries(PROP_FILTER[M].rows)) {
		if (row.objectives) {
			if (![...sel].some(v => row.objectives.some(o => v === top + ":" + o || v.startsWith(top + ":" + o + ":")))) continue;
			const objs = shape.objectives || [];
			const fits = o => shapeMatches(o, sel, only, top + ":");
			if (!(only ? objs.length && objs.every(fits) : objs.some(fits))) return false;
		} else {
			const chosen = Object.keys(row.chips).filter(c => sel.has(top + ":" + c));
			if (!chosen.length) continue;
			const have = row.values(shape);
			if (!(only ? have.every(v => chosen.includes(v)) : have.some(v => chosen.includes(v)))) return false;
		}
		constrained = true;
	}
	return constrained;
}

/* Whether a model fits the Property types filter: it has a property that fits. "uses": the property has a selected
 * value in each row with selected chips; "only": all its values are selected (like a file that needs only the selected
 * formats), so ticking what a tool supports shows the models with a property it can check. */
function propMatch(m, sel, mode) {
	if (!sel.size) return true;
	return m._shapes.some(s => shapeMatches(s, sel, mode === "only"));
}

/* The chips of the Property types filter as a tree for facetHtml; 'row' names the row a chip is in ("MO|query"). */
function propFilterOptions(used) {
	const out = [];
	const add = (abbrev, prefix, parent, row, section) => {
		const def = PROP_FILTER[abbrev], top = prefix + abbrev;
		if (!used.has(top)) return;
		out.push({ value: top, label: def.label, title: def.title, parent, row, section });
		for (const [rk, r] of Object.entries(def.rows)) {
			if (r.objectives) for (const o of r.objectives) add(o, top + ":", top, top + "|" + rk, r.label);
			else for (const [c, [label, title]] of Object.entries(r.chips)) {
				if (used.has(top + ":" + c)) out.push({ value: top + ":" + c, label, title, parent: top, row: top + "|" + rk, section: r.label });
			}
		}
	};
	for (const k of Object.keys(PROP_FILTER)) add(k, "", null, null, undefined);
	return out;
}

/* Old chip values (QVBS 2 before property shapes) in links. */
const LEGACY_PROP = { Pb: ["P:time", "P:step", "P:reward"], Eb: ["E:cumulative"], Ei: ["E:instant"] };

const HORIZON_TEXT = { reach: "reachability", total: "total", cumulative: "cumulative", instant: "instantaneous" };
const QUERY_TEXT = { threshold: "threshold", pareto: "Pareto query", numerical: "numerical query", achievability: "achievability query",
	"solution-function": "solution function", feasibility: "feasibility", verification: "verification" };

/* A bound such as "> 5e-08" with powers of ten written out: "> 5·10⁻⁸". */
function boundText(b) {
	const sup = t => [...t].map(c => "⁰¹²³⁴⁵⁶⁷⁸⁹"["0123456789".indexOf(c)] || (c === "-" ? "⁻" : "")).join("");
	return b.replace(/(\d+(?:\.\d+)?)e([+-]?)0*(\d+)/g, (all, m, sign, e) => `${m === "1" ? "" : m + "·"}10${sup((sign === "-" ? "-" : "") + e)}`);
}

/* A shape in words, e.g. "max probability, time-bounded". */
function shapeText(s) {
	if (s.measure === "multi-objective") {
		const n = (s.objectives || []).length;
		return [QUERY_TEXT[s.query] || "multi-objective", n ? `${n} objectives` : ""].filter(Boolean).join(" with ");
	}
	// Literature names: "max expected reachability reward", "time-bounded probability", "long-run average".
	const what = { probability: "probability", expectation: `expected ${s.horizon ? HORIZON_TEXT[s.horizon] + " " : ""}reward`, "long-run": "long-run average", ltl: "LTL probability" }[s.measure];
	const bits = [[s.opt, what].filter(Boolean).join(" ")];
	if (s.bounds) bits.push(s.bounds.join("/") + "-bounded");
	// A threshold query asks whether the value meets the bound; an objective with a bound is a constraint.
	if (s.bound) bits.push((s.query ? "threshold " : "constraint ") + boundText(s.bound));
	if (s.query && s.query !== "value" && !(s.query === "threshold" && s.bound)) bits.push(QUERY_TEXT[s.query] || s.query);
	return bits.join(", ");
}

// ------------------------------------------------------------ state

const S = {
	cat: null,
	models: [], modelById: {}, instById: {}, groupById: {}, kinds: [],
	filters: null,
	sort: { key: "name", dir: 1 },
	view: "models",               // "models" or "instances"
	openFamilies: new Set(),     // families expanded in the model table
	facetsOpen: new Set(),       // filters (details.facet) open before the filters were last drawn
	subgroups: {},               // group id -> true/false: its subgroups shown in the filters (default: if one is selected)
	cols: DEFAULT_COLS.slice(),   // statistic columns of the instance view
	isort: { key: "id", dir: 1 }, // sort of the instance view
	charsHelp: false,             // the explanation of the characteristics is open
	modelCache: {},
	overviewScroll: 0,
	presets: [],                  // tool presets (site/presets.js)
	appliedPreset: null,          // the preset chosen last, to offer choosing it again after changes
};

const app = () => document.getElementById("app");

// ------------------------------------------------------------ helpers

function esc(s) {
	return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function isUrl(s) { return /^https?:\/\//.test(s); }

function linkify(s) {
	return isUrl(s) ? `<a href="${esc(s)}">${esc(s)}</a>` : esc(s);
}

/* Description markup: `X´ is a parameter name, [0] cites the source, [n] the n-th reference. */
function formatText(text, model) {
	let html = esc(text).replace(/`([^´`]*)´/g, "<code>$1</code>");
	if (model) {
		html = html.replace(/\[(\d+)\]/g, (all, n) => {
			const target = n === "0" ? model.source : (model.references || [])[Number(n) - 1];
			return target && isUrl(target) ? `<a href="${esc(target)}">[${n}]</a>` : all;
		});
	}
	return html;
}

function ptypeAbbrev(t) {
	if (t === "multi-objective" || t === "pareto") return "MO";
	if (t === "ltl") return "LTL";
	if (t.startsWith("steady-state")) return "S";
	const bounded = /-(time|step|reward)-bounded$/.test(t), instant = /-instant$/.test(t);
	if (t.startsWith("prob-reach")) return bounded || instant ? "Pb" : "P";
	return instant ? "Ei" : bounded ? "Eb" : "E";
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

/* File size in bytes as "812 B", "53.2 kB", "4.42 MB" (decimal units). */
function fmtBytes(n) {
	if (n < 1000) return `${n} B`;
	const units = ["kB", "MB", "GB", "TB"];
	let v = n / 1000, u = 0;
	while (v >= 1000 && u < units.length - 1) { v /= 1000; u++; }
	return `${v < 10 ? v.toFixed(2) : v < 100 ? v.toFixed(1) : Math.round(v)} ${units[u]}`;
}

function sizeTag(n) {
	return typeof n === "number" ? ` <span class="fsize" title="${n.toLocaleString("en-US")} bytes">${fmtBytes(n)}</span>` : "";
}

/* Download link to a file of the model folder, followed by its size (from catalogue.json). */
function dlLink(m, name, label, cls = "mono") {
	return `<a href="${fileHref(m, name)}" download${cls ? ` class="${cls}"` : ""}>${esc(label === undefined ? name : label)}</a>${sizeTag((m["file-sizes"] || {})[name])}`;
}

function fmtCount(n) {
	if (n === "∞") return "∞";
	if (n < 1e5) return n.toLocaleString("en-US");
	const e = Math.floor(Math.log10(n));
	const m = n / Math.pow(10, e);
	return `${m.toFixed(1).replace(/\.0$/, "")}·10<sup>${e}</sup>`;
}

/* Shortest precision at which the interval bounds differ. */
function fmtInterval(l, u) {
	let p = 6;
	while (p < 17 && l.toPrecision(p) === u.toPrecision(p)) p++;
	return `[${Number(l.toPrecision(p))}, ${Number(u.toPrecision(p))}]`;
}

function fmtValue(v) {
	if (v === null || v === undefined) return "—";
	if (typeof v === "boolean") return v ? "true" : "false";
	if (typeof v === "number") return fmtNumber(v);
	if (typeof v === "string") return esc(v);
	if ("num" in v) return `${fmtNumber(v.approx)}`;
	if ("lower" in v) return fmtInterval(v.lower, v.upper);
	if ("points" in v) return `Pareto curve (${v.points.length} ${v.points.length === 1 ? "point" : "points"})`;
	if ("function" in v) return v.function.length <= 40 ? `<span class="mono">${esc(v.function)}</span>` : `rational function (${v.function.length} chars)`;
	return esc(JSON.stringify(v));
}

/* A row of the property table of a model page: type and shape, description, objectives and extras. */
function propertyRow(p, shape) {
	const objs = (p.objectives || []).map((o, k) => {
		const so = shape && shape.objectives && shape.objectives[k];
		const name = o.property ? `<code>${esc(o.property)}</code>` : esc(o.description || "");
		const how = so ? shapeText(so) : o.direction ? (o.direction === "max" ? "maximise" : "minimise") : "";
		return `<li>${name}${how ? ` <span class="muted">${esc(how)}</span>` : ""}${o.bound ? " " + esc(o.bound) : ""}</li>`;
	});
	const fromType = shape && shape.source === "type" ? " (from the type: no JANI file has this property)" : "";
	return `<tr><td><code>${esc(p.name)}</code></td>
		<td><span class="ptype" title="${esc(PTYPES[ptypeAbbrev(p.type)])}">${ptypeAbbrev(p.type)}</span> <span class="sub nowrap">${esc(p.type)}</span>${shape ? `<div class="sub" title="What the property asks${esc(fromType)}">${esc(shapeText(shape))}</div>` : ""}</td>
		<td>${formatText(p.description)}${objs.length ? `<div class="sub">Objectives:</div><ul class="objectives sub">${objs.join("")}</ul>` : ""}${propertyExtras(p)}</td></tr>`;
}

const QUERY_NAMES = { "solution-function": "Solution function", feasibility: "Feasibility", verification: "Verification" };

/* Parametric query and game coalition of a property, as a sub-line. */
function propertyExtras(p) {
	const out = [];
	const q = p.query;
	if (q) {
		const bits = [QUERY_NAMES[q.kind] || q.kind];
		if (q.threshold) bits.push(`threshold <code>${esc(q.threshold)}</code>`);
		if (q.region) bits.push("region " + Object.entries(q.region).map(([k, [lo, hi]]) => `<code>${esc(k)}</code> ∈ [${esc(lo)}, ${esc(hi)}]`).join(", "));
		if (q["graph-preserving"]) bits.push("graph-preserving parameters");
		out.push(`Parametric query: ${bits.join(" · ")}`);
	}
	if (p.coalition) out.push(`Coalition: ${p.coalition.length ? p.coalition.map(c => `<code>${esc(c)}</code>`).join(", ") : `<span class="muted">empty</span>`}`);
	return out.map(t => `<div class="sub">${t}</div>`).join("");
}

/* ------------------------------------------------------------ Pareto curves */

/* Axis labels for a multi-objective property: the objective's property or description, and its direction. */
function objectiveLabels(full, propName, dims) {
	const p = ((full && full.properties) || []).find(x => x.name === propName);
	const objs = (p && p.objectives) || [];
	return Array.from({ length: dims }, (_, k) => {
		const o = objs[k] || {};
		return { name: o.property || o.description || `Objective ${k + 1}`, dir: o.direction || null };
	});
}

function dirText(o) { return o.dir === "max" ? " (max)" : o.dir === "min" ? " (min)" : ""; }

/* Points are listed in a table (filled when opened); two-dimensional curves are also plotted, with the bound that an
 * absolute precision gives (eps) when the objectives' directions are known. */
const PARETO = new Map();
function paretoHtml(points, labels, eps) {
	const key = "p" + PARETO.size;
	const sorted = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
	PARETO.set(key, { points: sorted, labels });
	const n = sorted.length;
	const plot = labels.length === 2 ? paretoPlot(key, sorted, labels, eps) : "";
	return `<div class="pareto">${plot}<details class="pareto-points" data-pareto="${key}"${n <= 8 ? " open" : ""}>
		<summary class="sub">${n} Pareto-optimal point${n === 1 ? "" : "s"}${labels.length !== 2 ? ` · ${labels.length} objectives` : ""}</summary>
		<div class="pareto-table"></div></details></div>`;
}

function niceTicks(lo, hi, count = 4) {
	const span = hi - lo, mag = Math.pow(10, Math.floor(Math.log10(span / count)));
	const step = [1, 2, 2.5, 5, 10].map(f => f * mag).find(st => span / st <= count) || 10 * mag;
	const ticks = [];
	for (let t = Math.ceil(lo / step) * step; t <= hi + step * 1e-9; t += step) ticks.push(Number(t.toPrecision(12)));
	return ticks;
}

function plainNumber(x) {
	const a = Math.abs(x);
	return a !== 0 && (a >= 1e6 || a < 1e-3) ? x.toExponential(1) : String(Number(x.toPrecision(4)));
}

/* The bound of an approximate front: the points are achievable, and the true front lies at most the absolute precision
 * eps beyond them, so it lies below the points moved by eps in each optimised direction (+eps for max, -eps for min).
 * This holds whether the precision is measured along weight vectors summing to 1 (as in fronts_agree) or of length 1. */
function paretoBound(pts, labels, eps) {
	if (!(eps > 0) || labels.some(o => o.dir !== "max" && o.dir !== "min")) return null;
	return pts.map(p => p.map((x, k) => x + (labels[k].dir === "max" ? eps : -eps)));
}

function paretoPlot(key, pts, labels, eps) {
	const W = 440, H = 280, L = 58, R = 16, T = 14, B = 44;
	const bound = paretoBound(pts, labels, eps), all = bound ? pts.concat(bound) : pts;
	const range = k => {
		let lo = Math.min(...all.map(p => p[k])), hi = Math.max(...all.map(p => p[k]));
		if (hi - lo < 1e-12 * Math.max(1, Math.abs(hi))) { const d = Math.abs(hi) * 0.1 || 1; lo -= d; hi += d; }
		const pad = (hi - lo) * 0.06;
		return [lo - pad, hi + pad];
	};
	const [x0, x1] = range(0), [y0, y1] = range(1);
	const sx = x => L + (x - x0) / (x1 - x0) * (W - L - R), sy = y => H - B - (y - y0) / (y1 - y0) * (H - T - B);
	const grid = niceTicks(x0, x1).map(t => `<line class="grid" x1="${sx(t)}" x2="${sx(t)}" y1="${T}" y2="${H - B}"/><text class="tick" x="${sx(t)}" y="${H - B + 16}" text-anchor="middle">${plainNumber(t)}</text>`).join("")
		+ niceTicks(y0, y1).map(t => `<line class="grid" x1="${L}" x2="${W - R}" y1="${sy(t)}" y2="${sy(t)}"/><text class="tick" x="${L - 6}" y="${sy(t) + 4}" text-anchor="end">${plainNumber(t)}</text>`).join("");
	const line = pts.length > 1 ? `<polyline class="front" points="${pts.map(p => `${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join(" ")}"/>` : "";
	const dots = pts.map(p => `<circle class="pt" cx="${sx(p[0]).toFixed(1)}" cy="${sy(p[1]).toFixed(1)}" r="4"/>`).join("");
	// The band between the computed front and its bound, where the true front lies.
	const xy = list => list.map(p => `${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join(" ");
	let band = "", caption = "";
	if (bound) {
		band = pts.length > 1
			? `<polygon class="bound-band" points="${xy(pts)} ${xy(bound.slice().reverse())}"/><polyline class="bound" points="${xy(bound)}"/>`
			: `<line class="bound" x1="${sx(pts[0][0]).toFixed(1)}" y1="${sy(pts[0][1]).toFixed(1)}" x2="${sx(bound[0][0]).toFixed(1)}" y2="${sy(bound[0][1]).toFixed(1)}"/><circle class="bound-pt" cx="${sx(bound[0][0]).toFixed(1)}" cy="${sy(bound[0][1]).toFixed(1)}" r="3"/>`;
		const px = Math.max(eps / (x1 - x0) * (W - L - R), eps / (y1 - y0) * (H - T - B));
		caption = `<figcaption class="sub">Dashed: the bound of the true front, the points plus the precision ${esc(plainNumber(eps))} in each optimised direction${px < 1 ? " (within a pixel of the points here)" : ""}.</figcaption>`;
	}
	const title = `Pareto curve: ${labels[0].name} against ${labels[1].name}`;
	return `<figure class="pareto-plot" data-pareto="${key}">
		<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)}"><title>${esc(title)}</title>
			${grid}
			<line class="axis" x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}"/><line class="axis" x1="${L}" x2="${L}" y1="${T}" y2="${H - B}"/>
			<text class="axis-label" x="${(L + W - R) / 2}" y="${H - 8}" text-anchor="middle">${esc(labels[0].name + dirText(labels[0]))}</text>
			<text class="axis-label" transform="translate(14 ${(T + H - B) / 2}) rotate(-90)" text-anchor="middle">${esc(labels[1].name + dirText(labels[1]))}</text>
			${band}${line}${dots}
			<circle class="pt-hover" r="7" visibility="hidden"/>
			<rect class="hit" x="0" y="0" width="${W}" height="${H}"/>
		</svg>
		${caption}
		<div class="pareto-tip" hidden></div>
	</figure>`;
}

function paretoTableHtml({ points, labels }) {
	return `<table class="pareto-tbl"><thead><tr><th class="num">#</th>${labels.map(o => `<th class="num">${esc(o.name)}${o.dir ? ` <span class="sub">${o.dir}</span>` : ""}</th>`).join("")}</tr></thead>
		<tbody>${points.map((p, i) => `<tr data-i="${i}"><td class="num sub">${i + 1}</td>${p.map(v => `<td class="num mono">${fmtNumber(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

/* Fill tables when opened; nearest-point hover on plots, which also marks the point's row in the table. */
function wirePareto(root) {
	root.querySelectorAll("details.pareto-points").forEach(d => {
		const fill = () => { const box = d.querySelector(".pareto-table"); if (!box.firstChild) box.innerHTML = paretoTableHtml(PARETO.get(d.dataset.pareto)); };
		if (d.open) fill();
		d.addEventListener("toggle", () => { if (d.open) fill(); });
	});
	root.querySelectorAll("figure.pareto-plot").forEach(fig => {
		const { points, labels } = PARETO.get(fig.dataset.pareto);
		const svg = fig.querySelector("svg"), ring = fig.querySelector(".pt-hover"), tip = fig.querySelector(".pareto-tip");
		const dots = [...fig.querySelectorAll("circle.pt")].map(c => [Number(c.getAttribute("cx")), Number(c.getAttribute("cy"))]);
		const rows = () => fig.closest(".pareto").querySelectorAll(".pareto-tbl tr.hl");
		const clear = () => { ring.setAttribute("visibility", "hidden"); tip.hidden = true; rows().forEach(r => r.classList.remove("hl")); };
		fig.querySelector(".hit").addEventListener("pointermove", e => {
			const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
			const loc = pt.matrixTransform(svg.getScreenCTM().inverse());
			let best = 0, bd = Infinity;
			dots.forEach(([x, y], i) => { const dd = (x - loc.x) ** 2 + (y - loc.y) ** 2; if (dd < bd) { bd = dd; best = i; } });
			if (bd > 40 * 40) return clear();
			ring.setAttribute("cx", dots[best][0]); ring.setAttribute("cy", dots[best][1]); ring.setAttribute("visibility", "visible");
			tip.innerHTML = `<div class="sub">Point ${best + 1} of ${points.length}</div>` + labels.map((o, k) => `<div>${esc(o.name)}: <strong class="mono">${fmtNumber(points[best][k])}</strong></div>`).join("");
			tip.hidden = false;
			const box = fig.getBoundingClientRect(), r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
			const px = r.left - box.left + dots[best][0] / vb.width * r.width, py = r.top - box.top + dots[best][1] / vb.height * r.height;
			tip.style.left = Math.max(0, Math.min(px + 12, box.width - tip.offsetWidth - 4)) + "px";
			tip.style.top = Math.max(py - tip.offsetHeight - 10, 0) + "px";
			rows().forEach(row => row.classList.remove("hl"));
			const row = fig.closest(".pareto").querySelector(`.pareto-tbl tr[data-i="${best}"]`);
			if (row) row.classList.add("hl");
		});
		fig.querySelector(".hit").addEventListener("pointerleave", clear);
	});
}

function valueKind(v) {
	if (v && typeof v === "object") return "num" in v ? "exact rational" : "lower" in v ? "interval" : "points" in v ? "Pareto curve" : "function" in v ? "rational function" : "";
	return "";
}

function medalBadge(medal, text) {
	const [name, desc] = MEDAL_INFO[medal] || MEDAL_INFO.none;
	return `<span class="medal medal-${esc(medal)}" title="${esc(name + ": " + desc)}">${text === undefined ? esc(name) : text}</span>`;
}

// The long name, only when it says more than the short name (the model id) that papers use.
function longName(m) { return m.name && m.name.toLowerCase() !== m.id.toLowerCase() ? m.name : ""; }

function groupName(id) { return (S.groupById[id] || {}).name || id; }
function kindOf(id) { return id.split(":")[0]; }

function fmtParams(params) {
	const entries = Object.entries(params || {});
	if (!entries.length) return `<span class="muted">none</span>`;
	return entries.map(([k, v]) => `<span class="nowrap"><code>${esc(k)}</code>=${esc(typeof v === "boolean" ? String(v) : v)}</span>`).join(", ");
}

/* The range of state counts, abbreviated, with the full numbers as tooltip. */
function fmtStatesRange(m) {
	const range = (fmt, max) => m._min === null ? "∞" : m._inf ? `${fmt(m._min)} – ∞` : m._min === max ? fmt(m._min) : `${fmt(m._min)} – ${fmt(max)}`;
	if (!m._inf && m._min === null) return `<span class="muted">—</span>`;
	return `<span title="${range(n => n.toLocaleString("en-US"), m._max)}">${range(fmtCount, m._max)}</span>`;
}

async function fetchJson(path) {
	// "no-cache": always ask the server whether the file changed (a cheap 304 if not). Servers without Cache-Control
	// headers otherwise let browsers reuse an old model.json for weeks.
	const r = await fetch(path, { cache: "no-cache" });
	if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
	return r.json();
}

// ------------------------------------------------------------ data preparation

function prepare(cat) {
	S.cat = cat;
	for (const g of cat.groups) S.groupById[g.id] = g;
	for (const i of cat.instances) S.instById[i.id] = i;
	S.kinds = cat.kinds;
	S.models = cat.models.map(m => {
		const insts = m.instances.map(id => S.instById[id]);
		let min = null, max = null, inf = false;
		const medals = {}, ptypes = {};
		let refs = 0, props = 0;
		for (const i of insts) {
			for (const s of i.characteristics || []) {
				if (s.states === "∞") inf = true;
				else if (typeof s.states === "number") {
					min = min === null ? s.states : Math.min(min, s.states);
					max = max === null ? s.states : Math.max(max, s.states);
				}
			}
			for (const p of i.properties) {
				props++;
				const medal = isReference(p) ? p.reference.medal : "none";
				if (medal !== "none") refs++;
				medals[medal] = (medals[medal] || 0) + 1;
			}
		}
		for (const p of m.properties) { const a = ptypeAbbrev(p.type); ptypes[a] = (ptypes[a] || 0) + 1; }
		const shapes = m.properties.map(p => p.shape).filter(s => s && MEASURE_ABBREV[s.measure]);
		const structure = {};
		for (const i of insts) {
			const c = computedStats(i);
			if (!c) continue;
			if (c["exitable-mecs"] !== undefined ? c["exitable-mecs"] > 0 : c["max-mec-size"] > 1) structure["nontrivial-ecs"] = true;
			if (c["min-nonzero-probability"] < 1e-4) structure["small-probs"] = true;
			if (c["rate-ratio"] > 1e4) structure["stiff"] = true;
			if (c["max-scc-size"] > 1e4) structure["large-scc"] = true;
		}
		const search = [m.id, m.name, m.notes, m.challenge, m.original, m.formalism, ...m.groups.map(groupName)].filter(Boolean).join(" ").toLowerCase();
		return Object.assign({}, m, { _insts: insts, _min: min, _max: max, _inf: inf, _medals: medals, _refs: refs, _props: props, _ptypes: ptypes, _shapes: shapes, _shapeTokens: new Set(shapes.flatMap(s => shapeTokens(s))), _structure: structure, _search: search });
	});
	for (const m of S.models) {
		S.modelById[m.id] = m;
		// The distinct requirement lists of the model's files, e.g. ["jani", "jani:derived-operators"].
		const seen = new Map();
		for (const i of m._insts) for (const f of i.files) seen.set(f.requires.join(" "), f.requires);
		m._reqSets = [...seen.values()];
	}
	S.requirements = [...new Set(S.models.flatMap(m => m._reqSets.flat()))].sort((a, b) => reqOrder(a) - reqOrder(b) || a.localeCompare(b));
	// Per instance: computed statistics (falling back to earlier state counts) and the medals of its best reference results.
	for (const i of cat.instances) {
		const c = computedStats(i) || {};
		const stats = Object.assign({}, c);
		if (stats.states === undefined) {
			const known = (i.characteristics || []).map(s => s.states).filter(v => v !== undefined);
			if (known.includes("∞")) stats.states = "∞";
			else if (known.length) stats.states = Math.max(...known);
		}
		i._stats = stats;
		i._reqSets = i.files.map(f => f.requires);
		i._medals = {};
		for (const p of i.properties) { const medal = isReference(p) ? p.reference.medal : "none"; i._medals[medal] = (i._medals[medal] || 0) + 1; }
	}
}

/* ------------------------------------------------------------ formats and extensions */

// File formats first (JANI, then UMB, then others), then the JANI extensions.
function reqOrder(r) {
	return r === "jani" ? 0 : r === "umb" ? 1 : r.startsWith("jani:") ? 3 : 2;
}

function reqLabel(r) {
	if (r.startsWith("jani:")) return r.slice(5);
	return { jani: "JANI", umb: "UMB", prism: "PRISM", "prism-games": "PRISM-games", modest: "Modest" }[r] || r;
}

const REQ_INFO = {
	jani: "JANI model files (jani-spec.org)",
	umb: "UMB files: explicit-state models in the unified Markov binary format",
	"jani:arrays": "Array types, values and accesses",
	"jani:datatypes": "Complex data types (records)",
	"jani:hyperbolic-functions": "Hyperbolic functions such as sinh and cosh",
	"jani:named-expressions": "Named expressions defined once and used in several places",
	"jani:trigonometric-functions": "Trigonometric functions such as sin and cos",
	"jani:derived-operators": "Derived operators such as implication, min, max, abs and floor",
	"jani:functions": "Function definitions in the model",
	"jani:multi-objective-properties": "Multi-objective and Pareto queries",
	"jani:nondet-selection": "Expressions that select a value nondeterministically",
	"jani:state-exit-rewards": "Rewards collected when leaving a state (e.g. PRISM state rewards in long-run averages)",
};

function reqTitle(r) {
	const info = REQ_INFO[r];
	return r.startsWith("jani:") ? `JANI extension "${r.slice(5)}"${info ? ": " + info : ""}` : info || r;
}

/* Filters with a mode: "uses" (any of the selected chips) or "only" (nothing beyond the selected chips). */
const MODE_FACETS = ["req", "prop", "medal"];

/* Whether a set of values (e.g. a model's property types) fits the selection:
 * "uses": it contains any selected value; "only": it is not empty and contains nothing that is not selected. */
function setMatch(have, selected, mode) {
	if (!selected.size) return true;
	return mode === "only" ? have.length > 0 && have.every(x => selected.has(x)) : have.some(x => selected.has(x));
}

/* Whether some file (given by its requirement list) fits the Formats & extensions selection. The formats are chips
 * (JANI, UMB); the JANI extensions are sub-chips of JANI, plus "jani:none" (No extensions). JANI selected: every JANI
 * file. Otherwise selected extensions narrow JANI down: "uses", JANI files that use one of them (or none, for No
 * extensions); "only", JANI files that need nothing beyond them (what a tool supporting exactly these can read). */
function reqMatch(reqSets, selected, mode) {
	if (!selected.size) return true;
	const exts = [...selected].filter(r => r.startsWith("jani:"));
	return reqSets.some(rs => {
		const format = rs.find(r => !r.includes(":"));
		if (selected.has(format)) return true;
		if (format !== "jani" || !exts.length) return false;
		const uses = rs.filter(r => r.startsWith("jani:"));
		return mode === "only" ? uses.every(r => selected.has(r)) : uses.some(r => selected.has(r)) || (!uses.length && selected.has("jani:none"));
	});
}

/* The Formats & extensions selection with chip r added: JANI and its sub-chips exclude each other (JANI takes all JANI files). */
function reqWith(selected, r) {
	const out = new Set(selected);
	if (r === "jani") for (const x of selected) { if (x.startsWith("jani:")) out.delete(x); }
	if (r.startsWith("jani:")) out.delete("jani");
	out.add(r);
	return out;
}

/* Numeric value of a statistic for sorting and range filters (∞ counts as Infinity). */
function statValue(i, key) {
	const v = i._stats[key];
	return v === "∞" ? Infinity : typeof v === "string" ? Number(v) : v;
}

// ------------------------------------------------------------ filters (stored in the query string)

function readFilters() {
	const p = new URLSearchParams(location.search);
	const set = k => new Set((p.get(k) || "").split(",").filter(Boolean));
	S.filters = { q: p.get("q") || "", type: set("type"), prop: set("prop"), req: set("req"), medal: set("medal"), struct: set("struct"), g: set("g"), ranges: {} };
	for (const [old, now] of Object.entries(LEGACY_PROP)) if (S.filters.prop.delete(old)) now.forEach(v => S.filters.prop.add(v));
	// Older links select JANI together with the extensions a tool supports: the extensions alone mean that now.
	if ([...S.filters.req].some(r => r.startsWith("jani:"))) S.filters.req.delete("jani");
	// The medals are a range: older links with gaps (e.g. Gold and Bronze) take the range they span.
	const medals = MEDALS.filter(k => S.filters.medal.has(k));
	S.filters.medal = new Set(medals.length ? MEDALS.slice(MEDALS.indexOf(medals[0]), MEDALS.indexOf(medals[medals.length - 1]) + 1) : []);
	S.modes = Object.fromEntries(MODE_FACETS.map(f => [f, p.get(f + "mode") === "only" ? "only" : "uses"]));
	for (const f of STAT_FIELDS) {
		const lo = parseBound(p.get("min." + f.key)), hi = parseBound(p.get("max." + f.key));
		if ((lo !== null && !Number.isNaN(lo)) || (hi !== null && !Number.isNaN(hi))) {
			S.filters.ranges[f.key] = { min: Number.isNaN(lo) ? null : lo, max: Number.isNaN(hi) ? null : hi, minText: p.get("min." + f.key) || "", maxText: p.get("max." + f.key) || "" };
		}
	}
	const sort = p.get("sort");
	if (sort) S.sort = { key: sort.replace(/^-/, ""), dir: sort.startsWith("-") ? -1 : 1 };
	S.view = p.get("view") === "instances" ? "instances" : "models";
	const cols = (p.get("cols") || "").split(",").filter(k => STAT_BY_KEY[k]);
	S.cols = cols.length ? cols : DEFAULT_COLS.slice();
	const isort = p.get("isort");
	if (isort) S.isort = { key: isort.replace(/^-/, ""), dir: isort.startsWith("-") ? -1 : 1 };
}

function writeFilters() {
	// The preset chosen last is not part of the link, but survives a reload of this tab (for "Back to …").
	try { if (S.appliedPreset) sessionStorage.setItem(APPLIED_KEY, S.appliedPreset); else sessionStorage.removeItem(APPLIED_KEY); } catch (e) { /* storage blocked */ }
	const F = S.filters, p = new URLSearchParams();
	if (S.view !== "models") p.set("view", S.view);
	if (F.q) p.set("q", F.q);
	for (const k of ["type", "prop", "req", "medal", "struct", "g"]) if (F[k].size) p.set(k, [...F[k]].join(","));
	for (const f of MODE_FACETS) if (F[f].size && S.modes[f] === "only") p.set(f + "mode", "only");
	for (const [k, r] of Object.entries(F.ranges)) {
		if (r.minText) p.set("min." + k, r.minText);
		if (r.maxText) p.set("max." + k, r.maxText);
	}
	if (S.view === "models" && (S.sort.key !== "name" || S.sort.dir !== 1)) p.set("sort", (S.sort.dir < 0 ? "-" : "") + S.sort.key);
	if (S.view === "instances") {
		if (S.cols.join(",") !== DEFAULT_COLS.join(",")) p.set("cols", S.cols.join(","));
		if (S.isort.key !== "id" || S.isort.dir !== 1) p.set("isort", (S.isort.dir < 0 ? "-" : "") + S.isort.key);
	}
	const qs = p.toString().replace(/%2C/g, ",").replace(/%3A/g, ":");
	history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + location.hash);
}

function emptyFilters() {
	return { q: "", type: new Set(), prop: new Set(), req: new Set(), medal: new Set(), struct: new Set(), g: new Set(), ranges: {} };
}

function activeRanges() {
	return Object.entries(S.filters.ranges).filter(([, r]) => r.min !== null || r.max !== null);
}

function activeFilterCount() {
	const F = S.filters;
	const struct = S.view === "models" ? F.struct.size : 0;
	const ranges = S.view === "instances" ? activeRanges().length : 0;
	return (F.q ? 1 : 0) + F.type.size + F.prop.size + F.req.size + (F.medal.size ? 1 : 0) + struct + F.g.size + ranges;
}

/* skip: the facet whose own selection is ignored (to compute that facet's option counts).
 * In the instance view, medals are checked per instance (instanceMatches) and the structure chips do not apply. */
function matches(m, skip) {
	const F = S.filters, perModel = S.view === "models";
	if (skip !== "q" && F.q) {
		for (const term of F.q.toLowerCase().split(/\s+/).filter(Boolean)) if (!m._search.includes(term)) return false;
	}
	if (skip !== "type" && F.type.size && !F.type.has(m.formalism)) return false;
	if (skip !== "prop" && !propMatch(m, F.prop, S.modes.prop)) return false;
	if (perModel && skip !== "medal" && !setMatch(Object.keys(m._medals), F.medal, S.modes.medal)) return false;
	if (perModel && skip !== "req" && !reqMatch(m._reqSets, F.req, S.modes.req)) return false;
	if (perModel && skip !== "struct" && F.struct.size && ![...F.struct].some(x => m._structure[x])) return false;
	// Groups: OR within a kind, AND across kinds.
	const byKind = {};
	for (const g of F.g) (byKind[kindOf(g)] = byKind[kindOf(g)] || []).push(g);
	for (const [kind, ids] of Object.entries(byKind)) {
		if (skip === "g:" + kind) continue;
		if (!ids.some(id => m.groups.includes(id))) return false;
	}
	return true;
}

function instanceMatches(i, skip, ranges = activeRanges()) {
	if (!matches(S.modelById[i.model], skip)) return false;
	const F = S.filters;
	if (skip !== "medal" && !setMatch(Object.keys(i._medals), F.medal, S.modes.medal)) return false;
	if (skip !== "req" && !reqMatch(i._reqSets, F.req, S.modes.req)) return false;
	for (const [key, r] of ranges) {
		const v = statValue(i, key);
		if (v === undefined || (r.min !== null && v < r.min) || (r.max !== null && v > r.max)) return false;
	}
	return true;
}

function toggleFilter(facet, value) {
	if (facet === "medal") { S.filters.medal = medalClick(value); refresh(); return; }
	const set = facet === "g" ? S.filters.g : S.filters[facet];
	if (set.has(value)) set.delete(value);
	else if (facet === "req") S.filters.req = reqWith(set, value);
	else set.add(value);
	if (facet === "type") {
		// Statistics, columns and structure filters depend on the selected model types.
		syncStatisticsToTypes();
		const structs = Object.entries(STRUCTURE).filter(([, v]) => v[2] && !statTypes().some(t => v[2].includes(t))).map(([k]) => k);
		for (const k of structs) S.filters.struct.delete(k);
	}
	refresh();
}

function refresh() {
	writeFilters();
	renderFacets();
	renderTable();
}

// ------------------------------------------------------------ overview

function renderOverview() {
	document.title = "QVBS – Quantitative Verification Benchmark Set";
	const cat = S.cat;
	const medalTotals = {};
	let refTotal = 0;
	for (const m of S.models) for (const [k, n] of Object.entries(m._medals)) { medalTotals[k] = (medalTotals[k] || 0) + n; if (k !== "none") refTotal += n; }

	app().innerHTML = `
		<section class="intro">
			<h1>Quantitative Verification Benchmark Set</h1>
			<p>Probabilistic models and properties with reference results, for benchmarking and testing quantitative verification tools.
			Tools can read everything from one file: see <a href="tools.html">For tool authors</a>.
			<span class="muted">Version ${esc(cat["qvbs-version"])}.</span></p>
			<div class="stats">
				<div class="stat"><div class="stat-value">${S.models.length}</div><div class="stat-label">models</div></div>
				<div class="stat"><div class="stat-value">${cat.instances.length}</div><div class="stat-label">instances</div></div>
				<div class="stat"><div class="stat-value">${refTotal}</div><div class="stat-label">reference results <span class="sub">for ${refTotal + (medalTotals.none || 0)} properties of instances</span></div>
					<div class="stat-medals">${MEDALS.filter(k => medalTotals[k]).map(k => medalBadge(k, `${MEDAL_INFO[k][0]} ${medalTotals[k]}`)).join("")}</div></div>
			</div>
		</section>
		<div class="layout">
			<aside class="filters" aria-label="Filters">
				<button class="filters-toggle" type="button" aria-expanded="true">Filters</button>
				<div class="filters-body">
					<input class="search" type="search" placeholder="Search models…" aria-label="Search models" value="${esc(S.filters.q)}">
					<div class="filters-head"><span id="active-count"></span><button class="linkbutton" type="button" id="clear">Clear all</button></div>
					<div id="ranges"></div>
					<div id="facets"></div>
				</div>
			</aside>
			<section aria-label="${S.view === "models" ? "Models" : "Instances"}">
				<div class="view-tabs" role="tablist" aria-label="View">
					<button type="button" role="tab" data-view="models" aria-selected="${S.view === "models"}">Models</button>
					<button type="button" role="tab" data-view="instances" aria-selected="${S.view === "instances"}">Instances</button>
				</div>
				<div class="toolbar">
					<span class="toolbar-links"><span class="count" id="result-count"></span></span>
					<span class="toolbar-links">
						${S.view === "instances" ? `<button type="button" class="help-link" id="chars-help-toggle" aria-expanded="${S.charsHelp}" aria-controls="chars-help">What do the characteristics mean?</button>` : ""}
						<details class="legend"><summary class="help-link">What do the medals mean?</summary>
							<dl>${MEDALS.map(k => `<dt>${medalBadge(k)}</dt><dd>${esc(MEDAL_INFO[k][1])}</dd>`).join("")}</dl>
						</details>
						${S.view === "instances" ? `<details class="menu" id="columns-menu"><summary>Columns</summary><div class="menu-body">${columnsMenuHtml()}</div></details>` : ""}
					</span>
				</div>
				${S.view === "instances" ? charsHelpHtml() : ""}
				<div class="table-scroll"><table class="${S.view === "models" ? "models" : "instances-table"}" id="models"></table></div>
			</section>
		</div>`;

	const filters = app().querySelector(".filters");
	if (window.matchMedia("(max-width: 900px)").matches && !activeFilterCount()) {
		filters.classList.add("collapsed");
		filters.querySelector(".filters-toggle").setAttribute("aria-expanded", "false");
	}
	filters.querySelector(".filters-toggle").addEventListener("click", e => {
		const collapsed = filters.classList.toggle("collapsed");
		e.currentTarget.setAttribute("aria-expanded", String(!collapsed));
	});
	filters.querySelector(".search").addEventListener("input", e => {
		S.filters.q = e.target.value.trim();
		writeFilters(); renderFacets(); renderTable();
	});
	filters.querySelector("#clear").addEventListener("click", () => {
		S.filters = emptyFilters();
		S.modes = Object.fromEntries(MODE_FACETS.map(f => [f, "uses"]));
		S.appliedPreset = null;
		filters.querySelector(".search").value = "";
		syncStatisticsToTypes();
		refresh();
	});
	filters.querySelector("#ranges").addEventListener("input", e => {
		const input = e.target.closest("input[data-range]");
		if (!input) return;
		const key = input.dataset.range, side = input.dataset.side;
		const value = parseBound(input.value);
		input.classList.toggle("invalid", Number.isNaN(value));
		const r = S.filters.ranges[key] || (S.filters.ranges[key] = { min: null, max: null, minText: "", maxText: "" });
		r[side] = Number.isNaN(value) ? null : value;
		r[side + "Text"] = Number.isNaN(value) ? "" : input.value.trim();
		if (r.min === null && r.max === null) delete S.filters.ranges[key];
		refresh();
	});
	const menu = app().querySelector("#columns-menu");
	if (menu) menu.addEventListener("change", e => {
		const chosen = new Set([...menu.querySelectorAll("input[data-col]:checked")].map(c => c.dataset.col));
		S.cols = STAT_FIELDS.map(f => f.key).filter(k => chosen.has(k));
		writeFilters();
		renderTable();
	});
	renderRanges();
	renderFacets();
	renderTable();
	window.scrollTo(0, S.overviewScroll);
}

/* Explanation of every characteristic, grouped as in the Columns menu. */
function charsHelpHtml() {
	const typesOf = f => f.types ? "Only " + [...new Set(f.types.map(typeName))].join(", ") : "All model types";
	return `<section class="panel chars-help" id="chars-help"${S.charsHelp ? "" : " hidden"} aria-label="What the characteristics mean">
		<div class="chars-help-head"><h2>Characteristics</h2><button type="button" class="linkbutton" id="chars-help-close">Close</button></div>
		<p class="sub">Structural properties of each instance's built model. They are computed with Storm 2.0.0 (through stormpy) and help to find instances that are large, have many end components, are stiff or converge slowly.
		<span class="muted">—</span> means not computed (the instance was too large or has not been analysed yet) and <span class="na">n/a</span> means the characteristic does not apply to the model type.
		Show or hide columns with <em>Columns</em>; filter on value ranges in the filter panel.</p>
		<p class="sub">Several characteristics follow studies of what makes convergence slow: in random graphs and small Markov chains, the number of states hardly mattered, while distances (diameter, radius, average distance) and the second-largest eigenvalue (here: the relaxation time) did
		(<a href="https://purl.utwente.nl/essays/91521">Huynh 2022</a>, <a href="https://purl.utwente.nl/essays/94341">Doychev 2023</a>; see also <a href="https://purl.utwente.nl/essays/100962">Adam 2024</a> and <a href="https://purl.utwente.nl/essays/105141">van der Most 2025</a> on graph entropy and structural metrics).</p>
		<div class="chars-help-groups">${STAT_GROUPS.map(g => `<div class="chars-help-group"><h3>${esc(g)}</h3><dl>${STAT_FIELDS.filter(f => f.group === g).map(f =>
			`<dt>${esc(f.label)}</dt><dd>${esc(f.desc)}.<span class="sub"> ${esc(typesOf(f))}.</span></dd>`).join("")}</dl></div>`).join("")}</div>
	</section>`;
}

function columnsMenuHtml() {
	const visible = visibleStatFields();
	return STAT_GROUPS.map(g => {
		const fields = visible.filter(f => f.group === g);
		return fields.length ? `<fieldset><legend>${g}</legend><div class="menu-cols">${fields.map(f =>
			`<label title="${esc(f.desc + appliesNote(f))}"><input type="checkbox" data-col="${f.key}"${S.cols.includes(f.key) ? " checked" : ""}> ${esc(f.label)}</label>`).join("")}</div></fieldset>` : "";
	}).join("") + `<p class="sub">${S.filters.type.size ? "Only characteristics that apply to the selected model types are listed." : "Select model types to see only the characteristics that apply to them."}</p>`;
}

/* After the model-type selection changes: drop range filters on statistics that no longer apply
 * and redraw the parts of the instance view that depend on the types. */
function syncStatisticsToTypes() {
	const visible = new Set(visibleStatFields().map(f => f.key));
	for (const key of Object.keys(S.filters.ranges)) if (!visible.has(key)) delete S.filters.ranges[key];
	renderRanges();
	const menu = document.querySelector("#columns-menu .menu-body");
	if (menu) menu.innerHTML = columnsMenuHtml();
}

/* Min/max filters for every statistic (instance view only). Rendered once per view, so typing keeps focus. */
function renderRanges() {
	const el = document.getElementById("ranges");
	if (!el) return;
	if (S.view !== "instances") { el.innerHTML = ""; return; }
	el.innerHTML = `<details class="facet" open><summary>Characteristics</summary>
		<p class="sub">Show instances with values in a range, e.g. <code>1e4</code> to <code>10^6</code> states, or at least <code>2</code> for “Largest MEC”.</p>
		${STAT_GROUPS.map(g => {
			const fields = visibleStatFields().filter(f => f.group === g);
			return fields.length ? `<div class="range-group"><div class="range-group-name">${g}</div>${fields.map(f => {
			const r = S.filters.ranges[f.key] || {};
			return `<div class="range-row" title="${esc(f.desc + appliesNote(f))}"><span>${esc(f.label)}</span>
				<input type="text" inputmode="decimal" data-range="${f.key}" data-side="min" placeholder="min" value="${esc(r.minText || "")}" aria-label="${esc(f.label)} at least">
				<input type="text" inputmode="decimal" data-range="${f.key}" data-side="max" placeholder="max" value="${esc(r.maxText || "")}" aria-label="${esc(f.label)} at most"></div>`;
		}).join("")}</div>` : "";
		}).join("")}
		<p class="sub">${S.filters.type.size ? "Only characteristics that apply to the selected model types are listed. " : "Select model types to see only the characteristics that apply to them. "}Instances without the characteristic are hidden when its range is set. Characteristics are computed with Storm 2.0.0; instances that were not analysed only have a state count.</p>
	</details>`;
}

/* The toolbar's popups (medal legend, Columns menu) close on a click elsewhere, on opening the other one, and on Escape. */
function closeToolbarPopups(except) {
	document.querySelectorAll(".toolbar details[open]").forEach(d => { if (d !== except) d.open = false; });
}
document.addEventListener("click", e => closeToolbarPopups(e.target.closest(".toolbar details")));
document.addEventListener("keydown", e => { if (e.key === "Escape") closeToolbarPopups(null); });
// Sortable headers sort with Enter or Space too; the table is redrawn, so focus moves to the same header in the new one.
document.addEventListener("keydown", e => {
	const th = e.target.closest && e.target.closest("th.sortable");
	if (!th || (e.key !== "Enter" && e.key !== " ")) return;
	e.preventDefault();
	const attr = ["data-sort", "data-isort", "data-isort-model"].find(a => th.hasAttribute(a));
	const table = th.closest("table"), tableId = table && table.id;
	th.click();
	const again = (tableId && document.getElementById(tableId) || document).querySelector(`th[${attr}="${CSS.escape(th.getAttribute(attr))}"]`);
	if (again) again.focus();
});

function onOverviewClick(e) {
	if (e.target.closest("[data-tool-settings]")) return openToolSettings();
	const presetEdit = e.target.closest("[data-preset-edit]");
	if (presetEdit) return openPresetDialog(presetEdit.dataset.presetEdit);
	if (e.target.closest("[data-preset-new]")) return openPresetDialog(null);
	const presetApply = e.target.closest("[data-preset-apply]");
	if (presetApply) return applyPreset(presetApply.dataset.presetApply);
	const presetUpdate = e.target.closest("[data-preset-update]");
	if (presetUpdate) return updatePreset(presetUpdate.dataset.presetUpdate);
	const build = e.target.closest("button.jb-open[data-build]");
	if (build) {
		const { id } = parseHash();
		if (S.modelById[id] && S.modelCache[id]) openJaniDialog(S.modelById[id], S.modelCache[id], build.dataset.build);
		return;
	}
	const tab = e.target.closest("[data-view]");
	if (tab && document.getElementById("models")) {
		if (S.view !== tab.dataset.view) {
			S.view = tab.dataset.view;
			writeFilters();
			S.overviewScroll = window.scrollY;
			renderOverview();
		}
		return;
	}
	if (e.target.closest("#chars-help-toggle, #chars-help-close")) {
		S.charsHelp = !S.charsHelp;
		document.getElementById("chars-help").hidden = !S.charsHelp;
		document.getElementById("chars-help-toggle").setAttribute("aria-expanded", String(S.charsHelp));
		if (S.charsHelp) document.getElementById("chars-help").scrollIntoView({ block: "nearest" });
		return;
	}
	const modeButton = e.target.closest("[data-mode]");
	if (modeButton) {
		S.modes[modeButton.dataset.facet] = modeButton.dataset.mode;
		refresh();
		return;
	}
	const ith = e.target.closest("th[data-isort]");
	if (ith) {
		const key = ith.dataset.isort;
		S.isort = { key, dir: S.isort.key === key ? -S.isort.dir : (key === "id" || key === "model" ? 1 : -1) };
		writeFilters();
		renderTable();
		return;
	}
	const sub = e.target.closest("[data-subgroups]");
	if (sub) {
		S.subgroups[sub.dataset.subgroups] = sub.getAttribute("aria-expanded") !== "true";
		renderFacets();
		const again = document.querySelector(`[data-subgroups="${CSS.escape(sub.dataset.subgroups)}"]`);
		if (again) again.focus();
		return;
	}
	const fam = e.target.closest(".fam-toggle");
	if (fam) {
		const id = fam.dataset.family, open = !S.openFamilies.has(id);
		if (open) S.openFamilies.add(id); else S.openFamilies.delete(id);
		fam.setAttribute("aria-expanded", String(open));
		for (const row of document.querySelectorAll(`tr[data-member-of="${CSS.escape(id)}"]`)) row.hidden = !open;
		return;
	}
	const chip = e.target.closest("[data-facet]");
	if (chip && app().contains(chip) && document.getElementById("models")) {
		e.preventDefault();
		toggleFilter(chip.dataset.facet, chip.dataset.value);
		return;
	}
	const th = e.target.closest("th[data-sort]");
	if (th) {
		const key = th.dataset.sort;
		S.sort = { key, dir: S.sort.key === key ? -S.sort.dir : (key === "name" || key === "type" ? 1 : -1) };
		writeFilters();
		renderTable();
	}
}

function facetHtml(title, facet, options, open = true, extra = "") {
	// options: [{value, label, title?, section?, parent?}]; a new section starts a new labelled row of chips. With
	// 'parent' (null for top-level options) the options form a tree: an option with children gets a toggle that shows
	// them on a row of their own below it.
	const selected = facet.startsWith("g:") ? S.filters.g : S.filters[facet];
	const chip = o => {
		// Counts are models in the model view and instances in the instance view.
		const n = o.count ? o.count() : S.view === "models"
			? S.models.filter(m => matches(m, facet) && o.test(m)).length
			: S.cat.instances.filter(i => instanceMatches(i, facet) && (o.testInst ? o.testInst(i) : o.test(S.modelById[i.model]))).length;
		const on = selected.has(o.value);
		return `<button type="button" class="chip${on ? " on" : ""}" data-facet="${facet.startsWith("g:") ? "g" : facet}" data-value="${esc(o.value)}" aria-pressed="${on}"${o.title ? ` title="${esc(o.title)}"` : ""}${!n && !on ? " disabled" : ""}>${esc(o.label)}<span class="count">${n}</span></button>`;
	};
	const sections = [];
	for (const o of options) {
		if (!sections.length || sections[sections.length - 1].name !== o.section) sections.push({ name: o.section, options: [] });
		sections[sections.length - 1].options.push(o);
	}
	const kids = v => options.filter(o => o.parent === v);
	const below = o => kids(o.value).flatMap(c => [c, ...below(c)]);
	const tree = list => list.map(o => {
		const ch = kids(o.value);
		if (!ch.length) return chip(o);
		const open = S.subgroups[o.value] ?? below(o).some(c => selected.has(c.value));
		const what = ch.some(c => c.section) ? "ways to narrow down" : "parts of";
		const toggle = `<button type="button" class="subtoggle" data-subgroups="${esc(o.value)}" aria-expanded="${open}" title="${open ? "Hide" : "Show"} the ${ch.length} ${what} ${esc(o.label)}">${open ? "−" : "+" + ch.length}</button>`;
		// Children with a 'section' form labelled rows (e.g. "Bound", "Accumulated").
		const rows = [];
		for (const c of ch) {
			if (!rows.length || rows[rows.length - 1].name !== c.section) rows.push({ name: c.section, options: [] });
			rows[rows.length - 1].options.push(c);
		}
		return `<span class="chip-tree">${chip(o)}${toggle}</span>${open ? rows.map(r => `<div class="chips sub">${r.name ? `<span class="row-label">${esc(r.name)}</span>` : ""}${tree(r.options)}</div>`).join("") : ""}`;
	}).join("");
	const body = options.some(o => "parent" in o) ? `<div class="chips">${tree(kids(null))}</div>`
		: sections.map(s => `${s.name ? `<div class="facet-sub">${esc(s.name)}</div>` : ""}<div class="chips">${s.options.map(chip).join("")}</div>`).join("");
	const anyOn = options.some(o => selected.has(o.value));
	return `<details class="facet" data-facet-id="${esc(facet)}"${open || anyOn || S.facetsOpen.has(facet) ? " open" : ""}><summary>${esc(title)}</summary>${extra}${body}</details>`;
}

/* The "Uses any" / "Only these" switch of a filter. */
function modeHtml(facet, anyLabel, anyTitle, onlyTitle, onlyLabel = "Only these") {
	return `<div class="seg" role="group" aria-label="How the selection is used">
		<button type="button" data-facet="${facet}" data-mode="uses" aria-pressed="${S.modes[facet] === "uses"}" title="${esc(anyTitle)}">${anyLabel}</button>
		<button type="button" data-facet="${facet}" data-mode="only" aria-pressed="${S.modes[facet] === "only"}" title="${esc(onlyTitle)}">${onlyLabel}</button>
	</div>`;
}

/* The medals as a range on their scale (MEDALS runs from the best, Platinum, down to Missing). The filter keeps the
 * medals of the range as a set, so matching is setMatch: "uses", some property's best result is in the range;
 * "only", every property's best result is. The full range is no filter (an empty set). */
function medalRange(lo, hi) {
	const range = MEDALS.slice(MEDALS.indexOf(hi), MEDALS.indexOf(lo) + 1);
	const present = MEDALS.filter(k => S.models.some(m => m._medals[k]));
	return new Set(present.every(k => range.includes(k)) ? [] : range);
}

/* A click on medal chip k, like picking dates: a first click selects one medal, a click on another
 * stretches the range to it; clicking an end of the range shrinks it, a medal inside it starts over from that one,
 * and clicking the only selected medal clears the filter. */
function medalClick(k) {
	const sel = MEDALS.filter(x => S.filters.medal.has(x)), i = MEDALS.indexOf(k);
	if (!sel.length) return new Set([k]);
	const hi = MEDALS.indexOf(sel[0]), lo = MEDALS.indexOf(sel[sel.length - 1]);
	if (sel.length === 1 && i === hi) return new Set();
	if (sel.length === 1 || i < hi || i > lo) return medalRange(MEDALS[Math.max(i, lo)], MEDALS[Math.min(i, hi)]);
	if (i === hi) return new Set(MEDALS.slice(hi + 1, lo + 1));
	if (i === lo) return new Set(MEDALS.slice(hi, lo));
	return new Set([k]);
}

function medalFacetHtml(unit) {
	const present = MEDALS.filter(k => S.models.some(m => m._medals[k]));
	if (!present.length) return "";
	const mode = S.modes.medal;
	// A chip's count is the result of clicking it.
	const count = sel => S.view === "models"
		? S.models.filter(m => matches(m, "medal") && setMatch(Object.keys(m._medals), sel, mode)).length
		: S.cat.instances.filter(i => instanceMatches(i, "medal") && setMatch(Object.keys(i._medals), sel, mode)).length;
	const chips = present.map(k => {
		const on = S.filters.medal.has(k);
		return `<button type="button" class="chip${on ? " on" : ""}" data-facet="medal" data-value="${k}" aria-pressed="${on}" title="${esc(MEDAL_INFO[k][0] + ": " + MEDAL_INFO[k][1])}"><span class="medal-dot medal-${k}"></span>${esc(MEDAL_INFO[k][0])}<span class="count">${count(medalClick(k))}</span></button>`;
	}).join("");
	const what = S.view === "models" ? "a property of one of its instances" : "a property";
	return `<details class="facet" data-facet-id="medal" open><summary>Reference results</summary>
		<p class="sub facet-help">By the medal of the best result per property of each instance. Click a medal, then another to select the range between them.</p>
		${modeHtml("medal", "Some property", `${unit} where ${what} has a best result in the range`,
			`${unit} where every property${S.view === "models" ? " of every instance" : ""} has a best result in the range, e.g. Platinum to Gold for reliable benchmarks`, "Every property")}
		<div class="chips medal-chips">${chips}</div>
	</details>`;
}

function renderFacets() {
	// Filters the user has opened stay open when they are drawn again.
	S.facetsOpen = new Set([...document.querySelectorAll("#facets details.facet[open]")].map(d => d.dataset.facetId));
	const used = f => S.models.some(f);
	const html = [presetFacetHtml()];
	const types = Object.keys(FORMALISMS).filter(t => used(m => m.formalism === t));
	// In the instance view, selecting a type drops statistic filters that do not apply to it, so count accordingly.
	const typeCount = t => () => {
		const next = new Set(S.filters.type);
		next.add(t);
		const ranges = activeRanges().filter(([k]) => [...next].some(x => statApplies(STAT_BY_KEY[k], x)));
		return S.cat.instances.filter(i => i.formalism === t && instanceMatches(i, "type", ranges)).length;
	};
	html.push(facetHtml("Model type", "type", types.map(t => ({ value: t, label: typeName(t), title: FORMALISMS[t], test: m => m.formalism === t,
		count: S.view === "instances" ? typeCount(t) : undefined }))));
	const unit = S.view === "models" ? "Models" : "Instances";
	const ofModels = S.view === "models" ? "Models" : "Instances of models";
	// Counts: in "Uses any" mode the matches having that chip; in "Only these" mode the result if that chip were added.
	const withOpt = (facet, v) => new Set([...S.filters[facet], v]);
	// Counts, "Has any": the models with a property of that kind, within what the other selected rows of the same
	// measure ask (e.g. Pareto properties with a total-reward objective); "Only these": the result if the chip were added.
	const propOpts = propFilterOptions(new Set(S.models.flatMap(m => [...m._shapeTokens])));
	const optOf = Object.fromEntries(propOpts.map(o => [o.value, o]));
	const ancestors = v => { const out = []; for (let o = optOf[v]; o && o.parent; o = optOf[o.parent]) out.push(o.parent); return out; };
	const inRow = (v, row) => [v, ...ancestors(v)].some(x => optOf[x] && optOf[x].row === row);
	const propSel = o => {
		if (S.modes.prop === "only") return withOpt("prop", o.value);
		const root = [o.value, ...ancestors(o.value)].pop(), anc = new Set(ancestors(o.value));
		return new Set([o.value, ...[...S.filters.prop].filter(v => v.startsWith(root + ":") && !anc.has(v) && !(o.row && inRow(v, o.row)))]);
	};
	html.push(facetHtml("Property types", "prop", propOpts.map(o => Object.assign(o, { test: m => propMatch(m, propSel(o), S.modes.prop) })), true,
		modeHtml("prop", "Has any", `${ofModels} with a property of any selected kind`,
			`${ofModels} with a property of only the selected kinds (all its objectives too): tick what a tool supports to see what it can check`)));
	if (S.requirements.length > 1) {
		// Counts show the result if that chip were added to the selection.
		const mode = modeHtml("req", "Uses any", `${unit} with a file in a selected format; JANI extensions narrow JANI down to the files that use one of them`,
			`${unit} with a file in a selected format; JANI extensions narrow JANI down to the files that need nothing beyond them: tick the extensions a tool supports to see what it can read`);
		const opts = S.requirements.filter(r => !r.startsWith("jani:")).map(r => ({ value: r, label: reqLabel(r), title: reqTitle(r), parent: null }));
		if (S.requirements.some(r => r.startsWith("jani:"))) {
			opts.push({ value: "jani:none", label: "No extensions", title: "JANI files that need no extension", parent: "jani", section: "Extensions" });
			for (const r of S.requirements.filter(x => x.startsWith("jani:"))) opts.push({ value: r, label: reqLabel(r), title: reqTitle(r), parent: "jani", section: "Extensions" });
		}
		html.push(facetHtml("Formats & extensions", "req", opts.map(o => Object.assign(o, {
			test: m => reqMatch(m._reqSets, reqWith(S.filters.req, o.value), S.modes.req),
			testInst: i => reqMatch(i._reqSets, reqWith(S.filters.req, o.value), S.modes.req),
		})), true, mode));
	}
	html.push(medalFacetHtml(unit));
	const selectedTypes = statTypes();
	const structs = Object.keys(STRUCTURE).filter(k => used(m => m._structure[k]) && (!STRUCTURE[k][2] || selectedTypes.some(t => STRUCTURE[k][2].includes(t))));
	if (structs.length && S.view === "models") html.push(facetHtml("Structure", "struct", structs.map(k => ({ value: k, label: STRUCTURE[k][0], title: STRUCTURE[k][1], test: m => !!m._structure[k] })), false));
	// Group filters: application domain and suite last, all collapsed unless a chip in them is selected.
	const kindOrder = k => k.id === "suite" ? 2 : k.id === "domain" ? 1 : 0;
	for (const kind of S.kinds.slice().sort((a, b) => kindOrder(a) - kindOrder(b))) {
		if (kind.id === "family") continue;  // families are rows of the model table, not a filter
		const groups = S.cat.groups.filter(g => g.kind === kind.id && used(m => m.groups.includes(g.id)));
		if (!groups.length) continue;
		// A tree: subgroups (e.g. the QComp editions) are folded under their parent group.
		const shownParent = g => g.parent && groups.some(p => p.id === g.parent) ? g.parent : null;
		html.push(facetHtml(kind.name, "g:" + kind.id, groups.slice().sort((a, b) => a.name.localeCompare(b.name)).map(g => ({
			value: g.id, label: g.name, title: g.description, parent: shownParent(g), test: m => m.groups.includes(g.id),
		})), S.kinds.length < 4));
	}
	document.getElementById("facets").innerHTML = html.join("");
	const n = activeFilterCount();
	document.getElementById("active-count").textContent = n ? `${n} filter${n > 1 ? "s" : ""} active` : "No filters";
	document.getElementById("clear").hidden = !n;
}

function sortValue(m, key) {
	switch (key) {
		case "type": return m.formalism;
		case "language": return m.original || "";
		case "instances": return m._insts.length;
		case "states": return m._inf ? Infinity : m._max === null ? -1 : m._max;
		case "props": return m.properties.length;
		case "refs": return m._refs;
		default: return m.id.toLowerCase();
	}
}

function instanceSortValue(i, key) {
	switch (key) {
		case "id": return i.id;
		case "type": return i.formalism;
		case "refs": return Object.values(i._medals).reduce((a, b) => a + b, 0);
		default: { const v = statValue(i, key); return v === undefined ? null : v; }
	}
}

function renderInstanceTable() {
	const rows = S.cat.instances.filter(i => instanceMatches(i));
	const { key, dir } = S.isort;
	rows.sort((a, b) => {
		const x = instanceSortValue(a, key), y = instanceSortValue(b, key);
		if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1; // missing values last
		const c = typeof x === "string" ? x.localeCompare(y, undefined, { numeric: true }) : x - y;
		return (c || a.id.localeCompare(b.id, undefined, { numeric: true })) * dir;
	});
	const th = (k, label, cls = "", title = "") => `<th tabindex="0" class="sortable ${cls}" data-isort="${k}"${title ? ` title="${esc(title)}"` : ""}${key === k ? ` aria-sort="${dir > 0 ? "ascending" : "descending"}"` : ""} scope="col">${label}</th>`;
	const visible = new Set(visibleStatFields().map(f => f.key));
	const cols = S.cols.filter(k => visible.has(k)).map(k => STAT_BY_KEY[k]);
	const cell = (f, i) => statApplies(f, i.formalism)
		? fmtStat(f, i._stats[f.key])
		: `<span class="na" title="${esc(f.label)} does not apply to ${esc(typeName(i.formalism))}s">n/a</span>`;
	const body = rows.map(i => {
		const m = S.modelById[i.model];
		const medals = MEDALS.filter(k => i._medals[k]).map(k => medalBadge(k, String(i._medals[k]))).join(" ");
		const params = Object.entries(i.parameters).map(([k, v]) => `${k}=${v}`).join(", ");
		return `<tr>
			<td class="nowrap"><a class="mono" href="#${esc(m.id)}" title="${esc(m.name + (params ? " · " + params : ""))}">${esc(i.id)}</a>${i.files.some(f => f.format === "jani" && f.path) ? ` <a class="jb-open" href="#${esc(m.id)}?build=${encodeURIComponent(i.id)}" title="Build one ready-to-run JANI file for this instance">Build JANI</a>` : ""}${umbLinks(i)}</td>
			<td>${esc(typeName(i.formalism))}</td>
			${cols.map(f => `<td class="num nowrap">${cell(f, i)}</td>`).join("")}
			<td>${medals || `<span class="muted">—</span>`}</td>
		</tr>`;
	}).join("");
	document.getElementById("models").innerHTML = `
		<thead><tr>${th("id", "Instance")}${th("type", "Type")}${cols.map(f => th(f.key, esc(f.label), "num", f.desc + appliesNote(f))).join("")}${th("refs", "Reference results")}</tr></thead>
		<tbody>${body || `<tr><td colspan="${cols.length + 3}" class="muted">No instances match these filters.</td></tr>`}</tbody>`;
	const shown = new Set(rows.map(i => i.model));
	document.getElementById("result-count").innerHTML = `${rows.length} of ${S.cat.instances.length} instances <span class="sub">(${shown.size} models)</span>`;
}

function renderTable() {
	if (S.view === "instances") return renderInstanceTable();
	const rows = S.models.filter(m => matches(m));
	const { key, dir } = S.sort;
	rows.sort((a, b) => {
		const x = sortValue(a, key), y = sortValue(b, key);
		return (x < y ? -1 : x > y ? 1 : a.id.localeCompare(b.id)) * dir;
	});
	const th = (k, label, cls = "") => `<th tabindex="0" class="sortable ${cls}" data-sort="${k}"${key === k ? ` aria-sort="${dir > 0 ? "ascending" : "descending"}"` : ""} scope="col">${label}</th>`;
	const tagsOf = groups => groups.filter(g => kindOf(g) === "challenge" && !groups.some(o => S.groupById[o] && S.groupById[o].parent === g))
		.map(g => `<button type="button" class="tag" data-facet="g" data-value="${esc(g)}" title="${esc(kindOf(g))}: filter by this group">${esc(groupName(g))}</button>`).join("");
	const ptypeHtml = counts => Object.keys(PTYPES).filter(t => counts[t]).map(t => `<span class="ptype" title="${esc(PTYPES[t])}">${counts[t] > 1 ? counts[t] + "×" : ""}${t}</span>`).join("");
	const medalHtml = counts => MEDALS.filter(k => counts[k]).map(k => medalBadge(k, String(counts[k]))).join(" ") || `<span class="muted">—</span>`;
	const modelRow = (m, family, open) => `<tr${family ? ` class="family-member" data-member-of="${esc(family)}"${open ? "" : " hidden"}` : ""}>
			<td data-label="Model"><a class="model-name mono" href="#${esc(m.id)}">${esc(m.id)}</a>${longName(m) ? `<div class="sub">${esc(longName(m))}</div>` : ""}</td>
			<td data-label="Type"><span title="${esc(FORMALISMS[m.formalism] || "")}">${esc(typeName(m.formalism))}</span></td>
			<td data-label="Original">${esc(m.original || "")}</td>
			<td data-label="Instances" class="num">${m._insts.length}</td>
			<td data-label="States" class="num nowrap">${fmtStatesRange(m)}</td>
			<td data-label="Properties">${ptypeHtml(m._ptypes)}</td>
			<td data-label="Reference results">${medalHtml(m._medals)}</td>
			<td data-label="Challenges">${tagsOf(m.groups)}</td>
		</tr>`;
	// Models of one family are shown as one collapsed row, where its first member would be (by short name when sorting by model).
	const blocks = [], byFamily = new Map();
	for (const m of rows) {
		const f = m.groups.find(g => kindOf(g) === "family");
		if (!f) { blocks.push({ label: m.id, models: [m] }); continue; }
		if (!byFamily.has(f)) { const b = { family: f, label: f.slice(f.indexOf(":") + 1), models: [] }; byFamily.set(f, b); blocks.push(b); }
		byFamily.get(f).models.push(m);
	}
	// A family row shows its members' totals (states: the largest), so it is sorted by those; by type and original it keeps its first member's place.
	const blockValue = b => {
		if (b.models.length === 1) return sortValue(b.models[0], key);
		const ms = b.models, total = f => ms.reduce((n, m) => n + f(m), 0);
		switch (key) {
			case "name": return b.label.toLowerCase();
			case "instances": return total(m => m._insts.length);
			case "states": return Math.max(...ms.map(m => sortValue(m, "states")));
			case "props": return total(m => m.properties.length);
			case "refs": return total(m => m._refs);
			default: return null;
		}
	};
	if (key !== "type" && key !== "language") {
		const value = new Map(blocks.map(b => [b, blockValue(b)]));
		blocks.sort((a, b) => {
			const x = value.get(a), y = value.get(b);
			return (x < y ? -1 : x > y ? 1 : a.label.localeCompare(b.label)) * dir;
		});
	}
	const body = blocks.map(b => {
		if (!b.family || b.models.length === 1) return modelRow(b.models[0]);
		const ms = b.models, open = S.openFamilies.has(b.family);
		const total = S.models.filter(m => m.groups.includes(b.family)).length;
		const sum = field => ms.reduce((acc, m) => { for (const [k, v] of Object.entries(m[field])) acc[k] = (acc[k] || 0) + v; return acc; }, {});
		const distinct = vals => [...new Set(vals.filter(Boolean))];
		const range = { _inf: ms.some(m => m._inf), _min: null, _max: null };
		for (const m of ms) {
			if (m._min !== null && (range._min === null || m._min < range._min)) range._min = m._min;
			if (m._max !== null && (range._max === null || m._max > range._max)) range._max = m._max;
		}
		const g = S.groupById[b.family] || {};
		return `<tr class="family-row">
			<td data-label="Family"><button type="button" class="fam-toggle" data-family="${esc(b.family)}" aria-expanded="${open}" title="${esc(g.description || "")}"><span class="mono">${esc(b.label)}</span></button>
				<div class="sub">${esc(g.name || "")} · family of ${ms.length < total ? `${ms.length} of ${total}` : ms.length} models</div></td>
			<td data-label="Type">${distinct(ms.map(m => m.formalism)).map(t => `<span title="${esc(FORMALISMS[t] || "")}">${esc(typeName(t))}</span>`).join(", ")}</td>
			<td data-label="Original">${esc(distinct(ms.map(m => m.original)).join(", "))}</td>
			<td data-label="Instances" class="num">${ms.reduce((n, m) => n + m._insts.length, 0)}</td>
			<td data-label="States" class="num nowrap">${fmtStatesRange(range)}</td>
			<td data-label="Properties">${ptypeHtml(sum("_ptypes"))}</td>
			<td data-label="Reference results">${medalHtml(sum("_medals"))}</td>
			<td data-label="Challenges">${tagsOf(distinct(ms.flatMap(m => m.groups)))}</td>
		</tr>` + ms.map(m => modelRow(m, b.family, open)).join("");
	}).join("");
	document.getElementById("models").innerHTML = `
		<thead><tr>${th("name", "Model")}${th("type", "Type")}${th("language", "Original")}${th("instances", "Instances", "num")}${th("states", "States", "num")}${th("props", "Properties")}${th("refs", "Reference results")}<th scope="col">Challenges</th></tr></thead>
		<tbody>${body || `<tr><td colspan="8" class="muted">No models match these filters.</td></tr>`}</tbody>`;
	document.getElementById("result-count").textContent = `${rows.length} of ${S.models.length} models`;
}

// ------------------------------------------------------------ model page

async function renderModel(id, params = new URLSearchParams()) {
	const m = S.modelById[id];
	if (!m) {
		app().innerHTML = `<a class="back" href="#">← All models</a><p class="status">There is no model called <code>${esc(id)}</code>.</p>`;
		return;
	}
	document.title = `${m.id} – QVBS`;
	app().innerHTML = `<a class="back" href="#">← All models</a><p class="status">Loading ${esc(m.id)}…</p>`;
	window.scrollTo(0, 0);
	let full;
	try {
		full = S.modelCache[id] || (S.modelCache[id] = await fetchJson(`${m.path}/model.json`));
	} catch (err) {
		app().innerHTML = `<a class="back" href="#">← All models</a><p class="status">Could not load ${esc(m.path)}/model.json: ${esc(err.message)}</p>`;
		return;
	}
	if (parseHash().id !== id) return; // navigated away meanwhile
	app().innerHTML = modelHtml(m, full);
	app().querySelector("#instances").addEventListener("click", e => {
		if (e.target.closest(".jb-open")) return; // opens the Build JANI dialog (onOverviewClick)
		const row = e.target.closest(".instance-row");
		if (!row || e.target.closest("a")) return;
		toggleInstance(row, m, full);
		setInstanceHash(m, row.getAttribute("aria-expanded") === "true" ? row.dataset.id : null);
	});
	app().querySelector("#instances").addEventListener("keydown", e => {
		const row = e.target.closest(".instance-row");
		if (!row || e.target.closest("a, button, input, select, textarea") || (e.key !== "Enter" && e.key !== " ")) return; // links in the row (e.g. UMB downloads) keep their own keys
		e.preventDefault();
		toggleInstance(row, m, full);
		setInstanceHash(m, row.getAttribute("aria-expanded") === "true" ? row.dataset.id : null);
	});
	const filesTable = app().querySelector("#files");
	if (filesTable) filesTable.addEventListener("click", e => {
		const toggle = e.target.closest(".gen-toggle");
		if (toggle) {
			const row = document.getElementById(toggle.getAttribute("aria-controls"));
			const open = toggle.getAttribute("aria-expanded") !== "true";
			toggle.setAttribute("aria-expanded", String(open));
			row.hidden = !open;
			return;
		}
		const copy = e.target.closest(".gen-copy");
		if (copy) {
			const done = ok => { copy.textContent = ok ? "Copied" : "Copy failed"; setTimeout(() => { copy.textContent = "Copy"; }, 1500); };
			try { navigator.clipboard.writeText(copy.dataset.copy).then(() => done(true), () => done(false)); } catch (err) { done(false); }
		}
	});
	const runs = app().querySelector("details.runs");
	if (runs) runs.addEventListener("toggle", () => { if (runs.open) loadRuns(runs, m, full); }, { once: false });
	if (params.get("inst")) {
		const row = app().querySelector(`.instance-row[data-id="${CSS.escape(params.get("inst"))}"]`);
		if (row) { toggleInstance(row, m, full); row.scrollIntoView({ block: "start" }); }
	}
	if (params.get("build")) openJaniDialog(m, full, params.get("build"), { props: params.get("props"), fill: params.get("fill"), ext: params.get("ext") });
	wireInstanceSort(m, full);
}

/* Download links for an instance's UMB files (explicit-state models: one file per instance). */
function umbLinks(cinst) {
	return cinst.files.filter(f => f.format === "umb").map(f => {
		const href = f.path || f.url;
		const props = (f["property-files"] || []).map(pf => pf.path.split("/").pop()).join(", ");
		const title = `Explicit-state UMB file of this instance${typeof f.size === "number" ? ", " + fmtBytes(f.size) : ""}${props ? `; the properties are in ${props}` : f.properties.length ? "" : "; the model only, without properties"}`;
		return ` <a class="jb-open" href="${esc(href)}"${f.path ? " download" : ""} title="${esc(title)}">UMB ⤓${f.url ? " ↗" : ""}</a>`;
	}).join("");
}

/* Files that serve every instance of the model, shown at the top of the model page: a JANI file with the instances'
 * parameters open (several if extension files exist), and the property files that UMB files need. */
function sharedFilesHtml(m, full) {
	const n = full.instances.length;
	const jani = full.files.filter(f => f.file && f.format === "jani" && full.instances.every(i => i.files.includes(f.file)))
		.sort((a, b) => a.requires.length - b.requires.length || a.file.localeCompare(b.file));
	const umb = full.files.filter(f => f.format === "umb");
	const propFiles = [...new Map(umb.flatMap(f => f["property-files"] || []).map(pf => [pf.file, pf])).values()];
	if (!jani.length && !umb.length) return "";
	const open = full.parameters.filter(p => p.kind === "open").map(p => `<code>${esc(p.name)}</code>`);
	const rows = [];
	if (jani.length) {
		const main = jani[0];
		const extra = r => r.requires.filter(x => !main.requires.includes(x));
		rows.push(`<div class="mf-row"><a class="mf-main" href="${fileHref(m, main.file)}" download>⤓ ${esc(main.file)}</a>${sizeTag((m["file-sizes"] || {})[main.file])}
			<span class="sub">JANI · ${n === 1 ? "the instance" : `all ${n} instances`}${open.length ? `, with the parameters ${open.join(", ")} set by your tool` : ""} · requires ${main.requires.map(r => esc(reqLabel(r))).join(", ")}</span></div>`);
		for (const f of jani.slice(1)) rows.push(`<div class="mf-row sub">also ${dlLink(m, f.file)}, which adds properties${extra(f).length ? " that need " + extra(f).map(r => esc(reqLabel(r))).join(", ") : ""}</div>`);
	}
	if (umb.length) rows.push(`<div class="mf-row sub">UMB: one explicit-state file per instance (<span class="jb-open-sample">UMB ⤓</span> under Instances)${propFiles.length ? `; properties in ${propFiles.map(pf => `${dlLink(m, pf.file)} <span class="sub">(${esc(pf.language === "prism" ? "PRISM" : pf.language === "modest" ? "Modest" : pf.language)})</span>`).join(", ")}` : ""}</div>`);
	return `<div class="model-files">${rows.join("")}</div>`;
}

/* The instances of a model that have a local JANI file (the ones Build JANI works for). */
function janiInstances(full) {
	return full.instances.filter(i => janiFilesOf(i, full).length);
}

function person(p) {
	return p.email ? `<a href="mailto:${esc(p.email)}">${esc(p.name)}</a>` : esc(p.name);
}

function modelHtml(m, full) {
	const groupsByKind = {};
	for (const g of m.groups) (groupsByKind[kindOf(g)] = groupsByKind[kindOf(g)] || []).push(g);
	const tags = S.kinds.filter(k => groupsByKind[k.id]).map(k =>
		`<span class="tag-kind sub">${esc(k.name)}:</span> ` + groupsByKind[k.id].map(g => `<a class="tag" href="./?g=${encodeURIComponent(g)}" title="${esc((S.groupById[g] || {}).description || "Show all models in this group")}">${esc(groupName(g))}</a>`).join("")
	).join(" &nbsp; ");

	const facts = [];
	facts.push(["Authors", full.authors.map(person).join(", ")]);
	facts.push(["Submitted by", person(full.submitter)]);
	if (full.source) facts.push(["First presented in", `[0] ${linkify(full.source)}`]);
	if ((full.references || []).length) facts.push(["References", `<ol class="refs">${full.references.map((r, i) => `<li>[${i + 1}] ${linkify(r)}</li>`).join("")}</ol>`]);
	if (full.notes) facts.push(["Notes", esc(full.notes)]);
	if (full.challenge) facts.push(["Challenge", esc(full.challenge)]);
	facts.push(["License", esc(full.license)]);

	const params = full.parameters.length ? `<div class="table-scroll"><table>
		<thead><tr><th>Name</th><th>Kind</th><th>Type</th><th>Description</th></tr></thead>
		<tbody>${full.parameters.map(p => `<tr><td><code>${esc(p.name)}</code></td><td>${p.kind === "open" ? "open" : p.kind === "symbolic" ? `<span title="Stays a parameter in the model; queries are about all its values">symbolic</span>` : "fixed per file"}</td><td>${esc(p.type)}</td><td>${formatText(p.description)}</td></tr>`).join("")}</tbody>
	</table></div>` : `<p class="muted">This model has no parameters.</p>`;

	const shapeOf = Object.fromEntries(m.properties.map(p => [p.name, p.shape]));
	const props = `<div class="table-scroll"><table>
		<thead><tr><th>Name</th><th>Type</th><th>Description</th></tr></thead>
		<tbody>${full.properties.map(p => propertyRow(p, shapeOf[p.name])).join("")}</tbody>
	</table></div>`;

	const files = `<div class="table-scroll"><table id="files">
		<thead><tr><th>File</th><th>Format</th><th>Requires</th><th>Fixed parameters</th><th>Origin</th></tr></thead>
		<tbody>${full.files.map((f, i) => fileRow(m, f, i)).join("")}</tbody>
	</table></div>`;

	const history = (full["version-history"] || []).slice().reverse().map(h => `<li><strong>v${h.version}</strong> <span class="muted">${esc(h.date)}</span> – ${esc(h.notes)}</li>`).join("");
	const runCount = (full.runs || []).length;

	return `
		<a class="back" href="#">← All models</a>
		<div class="model-head">
			<h1><span class="mono">${esc(m.id)}</span>${longName(m) ? `<span class="long-name">${esc(longName(m))}</span>` : ""}</h1>
			<div class="meta">
				<span title="${esc(FORMALISMS[m.formalism] || "")}">${esc(typeName(m.formalism))} · ${esc(FORMALISMS[m.formalism] || "")}</span>
				${full.original ? `<span>Originally in ${esc(full.original.language)}</span>` : ""}
				<span>Version ${full.version} (${esc(full.date)})</span>
				<span><a href="${esc(m.path)}/model.json">model.json</a></span>
				${janiInstances(full).length ? toolLineHtml() : ""}
			</div>
			<div class="tags">${tags}</div>
			${sharedFilesHtml(m, full)}
		</div>
		<div class="panel">
			<div class="description"><p>${formatText(full.description, full)}</p></div>
			<dl class="facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>
		</div>
		<div class="two-col">
			<section class="panel"><h2>Parameters</h2>${params}</section>
			<section class="panel"><h2>Properties</h2>${props}</section>
		</div>
		<section class="panel"><h2>Instances (${m._insts.length})</h2>
			${janiInstances(full).length ? `<p class="jb-callout">Need one ready-to-run JANI file for one instance? Use <span class="jb-open-sample">Build JANI</span> next to it: choose the properties, fill in the parameter values, and download.</p>` : ""}
			<p class="sub">Click an instance for its files, characteristics and how the reference values were obtained.</p>
			<div class="table-scroll">${instancesTable(m, full)}</div>
		</section>
		${structureHtml(m)}
		<section class="panel"><details class="fold stored-files"><summary>Stored files (${full.files.length})</summary>
			<p class="sub">The files as kept in the benchmark set. A JANI file can serve several instances: your tool sets their open parameters.${janiInstances(full).length ? ` For one ready-to-run file for one instance, use <span class="jb-open-sample">Build JANI</span> next to it under Instances.` : ""}</p>
			${files}</details></section>
		${runCount ? `<section class="panel"><details class="fold runs"><summary>Reference runs (${runCount})</summary><div class="runs-body"><p class="status">Loading reference runs…</p></div></details></section>` : ""}
		${history ? `<section class="panel"><h2>Version history</h2><ul>${history}</ul></section>` : ""}`;
}

/* Per-instance characteristics computed with a pinned Storm version (scripts/compute_characteristics.py). */
function structureHtml(m) {
	const rows = m._insts.map(i => [i, computedStats(i)]).filter(([, c]) => c);
	if (!rows.length) return "";
	// Only statistics that some instance of this model has (e.g. MECs for MDPs, BSCCs for Markov chains).
	const cols = STAT_FIELDS.filter(f => f.key !== "initial-states" && rows.some(([, c]) => c[f.key] !== undefined))
		.map(f => [esc(f.label), c => fmtStat(f, c[f.key]), f.desc]);
	const tool = rows[0][1];
	const missing = m._insts.length - rows.length;
	return `<section class="panel"><h2>Structure</h2>
		<p class="sub">Computed with ${esc(tool.tool)} (${esc(tool.version || "")}, ${esc(tool.date || "")}).${missing ? ` ${missing} instance${missing > 1 ? "s were" : " was"} too large or not supported.` : ""} A dash means the analysis was skipped because the state space is too large.</p>
		<div class="table-scroll"><table>
			<thead><tr><th>Instance</th>${cols.map(([h, , t]) => `<th class="num"${t ? ` title="${esc(t)}"` : ""}>${h}</th>`).join("")}</tr></thead>
			<tbody>${rows.map(([i, c]) => `<tr><td class="mono nowrap">${esc(i.id)}</td>${cols.map(([, f]) => `<td class="num nowrap">${f(c)}</td>`).join("")}</tr>`).join("")}</tbody>
		</table></div></section>`;
}

function fileHref(m, f) { return `${m.path}/${encodeURIComponent(f)}`; }

function fileRow(m, f, index) {
	let name;
	if (f.file) name = dlLink(m, f.file);
	else {
		const host = (() => { try { return new URL(f.link.url).host; } catch (e) { return f.link.url; } })();
		name = `<a href="${esc(f.link.url)}" class="mono">${esc(f.link.url.split("/").pop())}</a>${sizeTag(f.link.size)} <span class="sub">↗ ${esc(host)}</span>`
			+ (f.link.sha256 ? `<div class="sub mono" title="SHA-256">sha256 ${esc(f.link.sha256.slice(0, 12))}…</div>` : "");
	}
	const gen = f.conversion ? `gen-${index}` : null;
	if (gen) name += ` <button type="button" class="gen-toggle" aria-expanded="false" aria-controls="${gen}" title="Show the command and input files that generated this file">How generated</button>`;
	if (f["property-files"]) name += `<div class="sub">Properties: ${f["property-files"].map(pf => dlLink(m, pf.file, pf.language, "")).join(", ")}</div>`;
	const req = f.requires.map(r => `<span class="ptype">${esc(r)}</span>`).join("");
	const fixed = f["file-parameter-values"] ? fmtParams(f["file-parameter-values"]) : `<span class="muted">—</span>`;
	const origin = [];
	if (f.original) origin.push(`from ${f.original.files.map(o => dlLink(m, o)).join(", ")}`);
	if (f.conversion) origin.push(`<span title="${esc(f.conversion.command || "")}">via ${esc(f.conversion.tool)}${f.conversion.version ? " " + esc(f.conversion.version) : ""}</span>`);
	if (f["derived-from"]) origin.push(`derived from <span class="mono">${esc(f["derived-from"])}</span>`);
	if (f.compression) origin.push(`${esc(f.compression)}-compressed`);
	if (f.note) origin.push(`<span class="muted">${esc(f.note)}</span>`);
	return `<tr><td>${name}</td><td>${esc(f.format)}</td><td>${req}</td><td>${fixed}</td><td class="sub">${origin.join("<br>") || "—"}</td></tr>`
		+ (gen ? `<tr class="gen-row" id="${gen}" hidden><td colspan="5">${generationHtml(m, f)}</td></tr>` : "");
}

/* How a file was generated: tool, environment, input files, the exact command and the check of the result. */
function generationHtml(m, f) {
	const c = f.conversion;
	const fileLinks = names => names.map(o => dlLink(m, o)).join(", ");
	const cmd = (label, text) => `<dt>${label}</dt><dd><div class="gen-cmd"><pre><code>${esc(text)}</code></pre>`
		+ `<button type="button" class="gen-copy" data-copy="${esc(text)}">Copy</button></div></dd>`;
	const tool = esc(c.tool) + (c.version ? " " + esc(c.version) : "");
	const rows = [`<dt>Tool</dt><dd>${c.url ? `<a href="${esc(c.url)}">${tool}</a>` : tool}</dd>`];
	if (c.environment) rows.push(`<dt>Ran in</dt><dd>${esc(c.environment)}</dd>`);
	if (c.inputs) rows.push(`<dt>Input files</dt><dd>${fileLinks(c.inputs)}</dd>`);
	else if (f.original) rows.push(`<dt>Original files</dt><dd>${fileLinks(f.original.files)}</dd>`);
	if (f["derived-from"]) rows.push(`<dt>Derived from</dt><dd class="mono">${esc(f["derived-from"])}</dd>`);
	if (c.command) rows.push(cmd(c.inputs ? "Command <span class=\"sub\">(in the model's folder)</span>" : "Command", c.command));
	if (c.check) rows.push(cmd("Checked with", c.check));
	if (c.note) rows.push(`<dt>Note</dt><dd>${esc(c.note)}</dd>`);
	return `<dl class="gen">${rows.join("")}</dl>`;
}

function instancesTable(m, full) {
	const props = full.properties.map(p => p.name);
	const head = `<tr><th tabindex="0" class="sortable" data-isort-model="id" scope="col">Instance</th><th>Parameters</th><th tabindex="0" class="sortable num" data-isort-model="states" scope="col" title="Sort by the number of states">States</th>${props.map(p => `<th>${esc(p)}</th>`).join("")}</tr>`;
	const body = m._insts.map(inst => {
		const cells = props.map(name => {
			const p = inst.properties.find(x => x.name === name);
			if (!p) return `<td class="na" title="Not contained in this instance's files">n/a</td>`;
			if (!p.reference) return `<td>${medalBadge("none", "—")}</td>`;
			const r = p.reference;
			const how = `${METHOD_NAMES[r.method] || r.method}${r.tool ? ", " + r.tool : ""}`;
			const title = r.medal === "platinum" ? `Platinum: certificate accepted by a formally verified checker, for the model that ${r.tool || "the tool"} built (unverified model building); value computed with ${METHOD_NAMES[r.method] || r.method}` : `${MEDAL_INFO[r.medal][0]}: ${how}`;
			return `<td class="cell-value" title="${esc(title)}">${medalBadge(r.medal, fmtValue(r.value))}</td>`;
		}).join("");
		// The computed count, as under Structure; without one, the counts given by the model's sources, one per tool.
		const comp = computedStats(inst);
		const shown = comp && comp.states !== undefined ? [comp] : (inst.characteristics || []).filter(s => s.states !== undefined);
		const states = shown.map(s => `<div class="nowrap" title="${s.states === "∞" ? "∞" : s.states.toLocaleString("en-US")}">${fmtCount(s.states)}${shown.length > 1 ? ` <span class="sub">${esc(s.tool)}</span>` : ""}</div>`).join("") || `<span class="muted">—</span>`;
		const st = inst._stats && inst._stats.states;
		return `<tr class="instance-row" data-id="${esc(inst.id)}" data-states="${st === "∞" ? "Infinity" : st === undefined ? "" : esc(String(st))}" tabindex="0" aria-expanded="false">
			<td class="mono nowrap">${esc(inst.id)}${janiFilesOf(full.instances.find(i => i.id === inst.id) || { files: [] }, full).length ? ` <button type="button" class="jb-open" data-build="${esc(inst.id)}" title="Build one ready-to-run JANI file for this instance">Build JANI</button>` : ""}${umbLinks(inst)}</td><td>${fmtParams(inst.parameters)}</td><td class="num">${states}</td>${cells}</tr>`;
	}).join("");
	return `<table id="instances"><thead>${head}</thead><tbody>${body}</tbody></table>`;
}

function toggleInstance(row, m, full) {
	const open = row.getAttribute("aria-expanded") === "true";
	const next = row.nextElementSibling;
	if (open) {
		row.setAttribute("aria-expanded", "false");
		if (next && next.classList.contains("instance-detail")) next.remove();
		return;
	}
	row.setAttribute("aria-expanded", "true");
	const inst = full.instances.find(i => i.id === row.dataset.id);
	const cinst = S.instById[row.dataset.id];
	const detail = document.createElement("tr");
	detail.className = "instance-detail";
	detail.innerHTML = `<td colspan="${row.children.length}"><div class="detail-inner">${instanceDetailHtml(m, inst, cinst, full)}</div></td>`;
	row.after(detail);
	// Keep the details as wide as the visible part of the (possibly wide, scrolling) table.
	const scroller = row.closest(".table-scroll");
	if (scroller) detail.querySelector(".detail-inner").style.maxWidth = Math.max(280, scroller.clientWidth - 28) + "px";
	wirePareto(detail);
}

/* Sorting the instance table of a model page by instance id or number of states; open details move with their row. */
function wireInstanceSort(m, full) {
	const table = app().querySelector("#instances");
	if (!table) return;
	let state = { key: null, dir: 1 };
	table.querySelector("thead").addEventListener("click", e => {
		const th = e.target.closest("[data-isort-model]");
		if (!th) return;
		const key = th.dataset.isortModel;
		state = { key, dir: state.key === key ? -state.dir : 1 };
		const tbody = table.querySelector("tbody");
		const rows = [...tbody.querySelectorAll(".instance-row")];
		const value = r => key === "id" ? r.dataset.id : r.dataset.states === "" ? null : Number(r.dataset.states);
		rows.sort((a, b) => {
			const x = value(a), y = value(b);
			if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
			return (typeof x === "string" ? x.localeCompare(y, undefined, { numeric: true }) : x - y) * state.dir;
		});
		for (const r of rows) {
			const detail = r.nextElementSibling && r.nextElementSibling.classList.contains("instance-detail") ? r.nextElementSibling : null;
			tbody.appendChild(r);
			if (detail) tbody.appendChild(detail);
		}
		for (const h of table.querySelectorAll("[data-isort-model]")) h.removeAttribute("aria-sort");
		th.setAttribute("aria-sort", state.dir > 0 ? "ascending" : "descending");
	});
}

/* Open instance details are part of the URL: #csma?inst=csma.3-4. */
function setInstanceHash(m, id) {
	const { params } = parseHash();
	if (id) params.set("inst", id); else params.delete("inst");
	params.delete("build"); params.delete("props"); params.delete("ext"); params.delete("fill");
	const q = params.toString();
	history.replaceState(null, "", location.pathname + location.search + "#" + encodeURIComponent(m.id) + (q ? "?" + q : ""));
}

function instanceDetailHtml(m, inst, cinst, full) {
	const files = cinst.files.map(f => {
		const label = (f.path ? `<a href="${esc(f.path)}" download class="mono">${esc(f.path.split("/").pop())}</a>` : `<a href="${esc(f.url)}" class="mono">${esc(f.url)}</a>`) + sizeTag(f.size);
		const open = cinst["open-parameters"] && f.format === "jani" ? ` <span class="sub">set ${fmtParams(cinst["open-parameters"])}</span>` : "";
		return `<li>${label} <span class="sub">${esc(f.format)} · requires ${f.requires.map(esc).join(", ")}</span>${open}</li>`;
	}).join("");
	const results = (inst["reference-results"] || []).map(r => {
		const medal = medalOfResult(r);
		const parts = [`<code>${esc(r.property)}</code> = <strong>${fmtValue(r.value)}</strong>`, medalBadge(medal), esc(METHOD_NAMES[r.method] || r.method)];
		if (r.tool) parts.push(`${esc(r.tool.name)}${r.tool.version ? " " + esc(r.tool.version) : ""}${r.tool.variant ? ` <span class="sub">(${r.tool.variant.map(esc).join(", ")})</span>` : ""}`);
		if (r.date) parts.push(`<span class="sub">${esc(r.date)}</span>`);
		if (r.precision) parts.push(`<span class="sub">precision ${esc(Object.entries(r.precision).map(([k, v]) => `${k} ${v}`).join(", "))}</span>`);
		if (r.run) parts.push(`<a href="${m.path}/${esc(r.run)}">run</a>`);
		if (r.certificate) {
			const c = r.certificate, checker = c.checker.url ? `<a href="${esc(c.checker.url)}">${esc(c.checker.name)}</a>` : esc(c.checker.name);
			const where = c.file ? ` <a href="${m.path}/${esc(c.file)}">certificate</a>` : c.link ? ` <a href="${esc(c.link.url)}">certificate</a>` : c.log ? ` <a href="${esc(c.log.url)}" title="${esc(c.log.description || "")}">checker log</a>` : "";
			parts.push(`<span class="sub">certificate accepted by ${checker}${c.checker.verified ? " (formally verified), for the model the tool built" : ""}</span>${where}`);
		}
		if (r["needs-review"]) parts.push(`<span class="sub">needs review: ${esc(r["needs-review"])}</span>`);
		if (r.witness) parts.push(`<span class="sub">witness ${fmtParams(r.witness)}</span>`);
		let extra = "";
		if (r.value && typeof r.value === "object" && "function" in r.value && r.value.function.length > 40)
			extra = `<details><summary class="sub">solution function</summary><div class="exact">${esc(r.value.function)}</div></details>`;
		if (r.value && typeof r.value === "object" && "points" in r.value && r.value.points.length)
			extra = paretoHtml(r.value.points, objectiveLabels(full, r.property, r.value.points[0].length), (r.precision || {}).absolute);
		if (r.value && typeof r.value === "object" && "num" in r.value) {
			const frac = `${r.value.num}/${r.value.den}`;
			extra = frac.length < 60 ? ` <span class="sub mono">= ${esc(frac)}</span>` : `<details><summary class="sub">exact value (${r.value.num.length} / ${r.value.den.length} digits)</summary><div class="exact">${esc(frac)}</div></details>`;
		}
		return `<div class="result-line">${parts.join(" · ")}${extra}${r.note ? ` <span class="sub">(${esc(r.note)})</span>` : ""}</div>`;
	}).join("");
	const hasJani = janiFilesOf(inst, full).length > 0;
	return `<h3>Stored files</h3>
		<p class="sub">As kept in the benchmark set.${hasJani ? ` <button type="button" class="jb-open" data-build="${esc(inst.id)}">Build JANI</button> makes one ready-to-run file for this instance instead.` : ""}</p>
		<ul>${files}</ul>
		${statsGridHtml(inst)}
		<h3>Reference results</h3>${results || `<p class="muted">No reference results yet.</p>`}`;
}

/* The rewards of an instance, one row each. */
function rewardRangesHtml(list) {
	if (!list || !list.length) return "";
	const num = v => v === undefined ? `<span class="muted">—</span>` : fmtSig(v);
	return `<div class="table-scroll"><table class="reward-table"><thead><tr><th>Reward</th><th class="num">Min. non-zero</th><th class="num">Max.</th><th class="num">Ratio</th></tr></thead>
		<tbody>${list.map(r => `<tr><td><code>${esc(r.name || "(unnamed)")}</code>${r.negative ? ` <span class="sub">has negative rewards</span>` : ""}${r.parametric ? ` <span class="sub">parametric rewards left out</span>` : ""}</td><td class="num">${num(r.min)}</td><td class="num">${num(r.max)}</td><td class="num">${num(r.ratio)}</td></tr>`).join("")}</tbody></table></div>`;
}

/* Characteristics of one instance as labelled cards per group, with where they came from. */
function statsGridHtml(inst) {
	const all = inst.characteristics || [];
	if (!all.length) return "";
	const comp = all.find(s => s.note === COMPUTED);
	const others = all.filter(s => s !== comp);
	let html = `<h3>Characteristics</h3>`;
	if (comp) {
		html += `<div class="stat-groups">${STAT_GROUPS.map(g => {
			const fields = STAT_FIELDS.filter(f => f.group === g && comp[f.key] !== undefined);
			if (!fields.length) return "";
			return `<div class="stat-group"><div class="stat-group-name">${g}</div><dl>${fields.map(f =>
				`<div title="${esc(f.desc)}"><dt>${esc(f.label)}</dt><dd>${fmtStat(f, comp[f.key])}</dd></div>`).join("")}</dl></div>`;
		}).join("")}</div>
		${rewardRangesHtml(comp["reward-ranges"])}
		<p class="sub">Computed with ${esc(comp.tool)} (${esc(comp.version || "")}) on ${esc(comp.date || "")}.${comp.sccs === undefined ? " Component and graph analyses were skipped because the state space is too large." : ""}</p>`;
	} else {
		html += `<p class="sub">Not analysed yet.</p>`;
	}
	if (others.length) {
		html += `<p class="sub">Earlier state counts: ${others.map(s => `${s.states === undefined ? "—" : fmtCount(s.states)} (${esc(s.note || s.tool)})`).join(", ")}.</p>`;
	}
	return html;
}

// As qvbs_common.medal_of: Platinum for a certificate accepted by a formally verified checker, else by the method.
function medalOfResult(r) {
	return r.certificate && r.certificate.checker && r.certificate.checker.verified ? "platinum" : medalOfMethod(r.method);
}

function medalOfMethod(method) {
	return ({ exact: "gold", "interval-safe-rounding": "gold", "interval-float": "silver",
		analytical: "bronze", claimed: "bronze" })[method] || "none";
}

async function loadRuns(details, m, full) {
	const body = details.querySelector(".runs-body");
	if (body.dataset.loaded) return;
	body.dataset.loaded = "1";
	const runs = await Promise.all(full.runs.map(async r => {
		try { return { r, d: await fetchJson(`${m.path}/${r.file}`) }; } catch (e) { return { r, d: null }; }
	}));
	runs.sort((a, b) => a.r.instance.localeCompare(b.r.instance, undefined, { numeric: true }) || a.r.file.localeCompare(b.r.file));
	// The properties whose reference values each run computed.
	const computed = {};
	for (const inst of full.instances) for (const ref of inst["reference-results"] || []) if (ref.run) (computed[ref.run] = computed[ref.run] || new Set()).add(ref.property);
	body.innerHTML = `<p class="sub">The tool runs that computed this model's reference results, with their logs. Only these runs are stored.</p><div class="table-scroll"><table>
		<thead><tr><th>Instance</th><th>Reference results</th><th>Tool</th><th>Date</th><th class="num">Time (s)</th><th class="num">Memory (MB)</th><th>System</th><th>Files</th></tr></thead>
		<tbody>${runs.map(({ r, d }) => {
			if (!d) return `<tr><td>${esc(r.instance || "—")}</td><td colspan="7" class="muted">Could not load ${esc(r.file)}</td></tr>`;
			const tool = `${esc(d.tool.name)} ${esc(d.tool.version)}${d.tool.variant && d.tool.variant.length ? ` <span class="sub">(${d.tool.variant.map(esc).join(", ")})</span>` : ""}`;
			const mem = typeof d.memory === "number" ? (d.memory / 1048576).toFixed(0) : "—";
			const log = d.log ? ` · <a href="${m.path}/results/${encodeURIComponent(d.log)}">log</a>` : "";
			return `<tr><td class="mono nowrap">${esc(r.instance)}</td><td>${[...(computed[r.file] || [])].map(p => `<code>${esc(p)}</code>`).join(", ")}</td><td>${tool}</td><td class="nowrap">${esc(d.date)}</td><td class="num">${esc(d.time)}</td><td class="num">${mem}</td><td class="sub">${esc(d.system.cpu)}, ${esc(d.system.ram)} GB</td><td class="nowrap"><a href="${m.path}/${esc(r.file)}">json</a>${log}</td></tr>`;
		}).join("")}</tbody></table></div>`;
}

// ------------------------------------------------------------ routing

/* The location hash: a model id, optionally with settings of the Build JANI dialog (#brp?build=brp.16-2&props=p1). */
function parseHash() {
	const h = location.hash.slice(1), q = h.indexOf("?");
	return { id: decodeURIComponent(q < 0 ? h : h.slice(0, q)), params: new URLSearchParams(q < 0 ? "" : h.slice(q + 1)) };
}

function route() {
	const { id, params } = parseHash();
	const dialog = document.getElementById("jb-dialog");
	if (dialog && dialog.open) dialog.close();
	if (id) {
		if (document.getElementById("models")) S.overviewScroll = window.scrollY;
		renderModel(id, params);
	} else {
		readFilters();
		renderOverview();
	}
}

async function init() {
	try {
		const [cat, presets] = await Promise.all([fetchJson("catalogue.json"), fetchJson("presets.json").catch(() => null)]);
		prepare(cat);
		initPresets(presets);
	} catch (err) {
		app().innerHTML = `<p class="status">Could not load catalogue.json (${esc(err.message)}). If you opened this file directly from disk, serve the folder over HTTP instead, e.g. <code>python -m http.server</code> in the repository root.</p>`;
		return;
	}
	readFilters();
	try { const id = sessionStorage.getItem(APPLIED_KEY); if (id && presetById(id)) S.appliedPreset = id; } catch (e) { /* storage blocked */ }
	writeFilters();  // the link in its current form: options the site no longer knows (e.g. medalui) are dropped
	app().addEventListener("click", onOverviewClick);
	window.addEventListener("hashchange", route);
	route();
}

init();
