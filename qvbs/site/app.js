/* QVBS 2 website: an overview of all models (filterable) and a page per model.
 * Reads catalogue.json once; a model page additionally reads models/<id>/model.json.
 * Routing: index.html?<filters> shows the overview, index.html#<model id> a model
 * (the same anchors QVBS 1 used). No libraries, no build step. */
"use strict";

// ------------------------------------------------------------ constants

const MEDALS = ["platinum", "gold", "silver", "bronze", "claimed"];
const MEDAL_INFO = {
	platinum: ["Platinum", "Formally guaranteed: a certificate checked by a verified checker, or a verified pipeline"],
	gold: ["Gold", "No numerical error: exact arithmetic, or a sound method with safe rounding"],
	silver: ["Silver", "Sound method (e.g. interval iteration) in floating point, without safe rounding"],
	bronze: ["Bronze", "Unsound method (e.g. value iteration with a convergence criterion) or simulation"],
	claimed: ["Claimed", "Claimed by the modeller based on how the model was constructed"],
	none: ["None", "Method unknown"],
};
const METHOD_NAMES = {
	"verified-pipeline": "verified pipeline", "exact": "exact arithmetic", "interval-safe-rounding": "sound, safe rounding",
	"interval-float": "sound, floating point", "iterative-unsound": "unsound iteration", "simulation": "simulation",
	"analytical": "analytical", "claimed": "claimed", "unknown": "unknown",
};
const FORMALISMS = {
	dtmc: "Discrete-time Markov chain", ctmc: "Continuous-time Markov chain", mdp: "Markov decision process",
	ctmdp: "Continuous-time MDP", ma: "Markov automaton", pta: "Probabilistic timed automaton",
	sta: "Stochastic timed automaton", ha: "Hybrid automaton", pha: "Probabilistic hybrid automaton",
	sha: "Stochastic hybrid automaton", pomdp: "Partially observable MDP", smg: "Stochastic game",
	imdp: "Interval MDP", pmc: "Parametric Markov chain",
};
const PTYPES = {
	P: "Probabilistic reachability", Pb: "Bounded probabilistic reachability", E: "Expected reward or time",
	Eb: "Bounded expected reward", Ei: "Instantaneous expected reward", S: "Steady-state",
	MO: "Multi-objective", LTL: "LTL",
};

// ------------------------------------------------------------ state

const S = {
	cat: null,
	models: [], modelById: {}, instById: {}, groupById: {}, kinds: [],
	filters: null,
	sort: { key: "name", dir: 1 },
	modelCache: {},
	overviewScroll: 0,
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
	if ("points" in v) return `Pareto curve (${v.points.length} points)`;
	return esc(JSON.stringify(v));
}

function valueKind(v) {
	if (v && typeof v === "object") return "num" in v ? "exact rational" : "lower" in v ? "interval" : "points" in v ? "Pareto curve" : "";
	return "";
}

function medalBadge(medal, text) {
	const [name, desc] = MEDAL_INFO[medal] || MEDAL_INFO.none;
	return `<span class="medal medal-${esc(medal)}" title="${esc(name + ": " + desc)}">${text === undefined ? esc(name) : text}</span>`;
}

function groupName(id) { return (S.groupById[id] || {}).name || id; }
function kindOf(id) { return id.split(":")[0]; }

function fmtParams(params) {
	const entries = Object.entries(params || {});
	if (!entries.length) return `<span class="muted">none</span>`;
	return entries.map(([k, v]) => `<span class="nowrap"><code>${esc(k)}</code>=${esc(typeof v === "boolean" ? String(v) : v)}</span>`).join(", ");
}

function fmtStatesRange(m) {
	if (m._inf) return m._min === null ? "∞" : `${fmtCount(m._min)} – ∞`;
	if (m._min === null) return `<span class="muted">—</span>`;
	return m._min === m._max ? fmtCount(m._min) : `${fmtCount(m._min)} – ${fmtCount(m._max)}`;
}

async function fetchJson(path) {
	const r = await fetch(path);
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
			for (const s of i.statistics || []) {
				if (s.states === "∞") inf = true;
				else if (typeof s.states === "number") {
					min = min === null ? s.states : Math.min(min, s.states);
					max = max === null ? s.states : Math.max(max, s.states);
				}
			}
			for (const p of i.properties) {
				props++;
				if (p.reference) { refs++; medals[p.reference.medal] = (medals[p.reference.medal] || 0) + 1; }
			}
		}
		for (const p of m.properties) { const a = ptypeAbbrev(p.type); ptypes[a] = (ptypes[a] || 0) + 1; }
		const search = [m.id, m.name, m.notes, m.challenge, m.original, m.formalism, ...m.groups.map(groupName)].filter(Boolean).join(" ").toLowerCase();
		return Object.assign({}, m, { _insts: insts, _min: min, _max: max, _inf: inf, _medals: medals, _refs: refs, _props: props, _ptypes: ptypes, _search: search });
	});
	for (const m of S.models) S.modelById[m.id] = m;
}

// ------------------------------------------------------------ filters (stored in the query string)

function readFilters() {
	const p = new URLSearchParams(location.search);
	const set = k => new Set((p.get(k) || "").split(",").filter(Boolean));
	S.filters = { q: p.get("q") || "", type: set("type"), prop: set("prop"), medal: set("medal"), g: set("g") };
	const sort = p.get("sort");
	if (sort) S.sort = { key: sort.replace(/^-/, ""), dir: sort.startsWith("-") ? -1 : 1 };
}

function writeFilters() {
	const F = S.filters, p = new URLSearchParams();
	if (F.q) p.set("q", F.q);
	for (const k of ["type", "prop", "medal", "g"]) if (F[k].size) p.set(k, [...F[k]].join(","));
	if (S.sort.key !== "name" || S.sort.dir !== 1) p.set("sort", (S.sort.dir < 0 ? "-" : "") + S.sort.key);
	const qs = p.toString().replace(/%2C/g, ",").replace(/%3A/g, ":");
	history.replaceState(null, "", location.pathname + (qs ? "?" + qs : ""));
}

function activeFilterCount() {
	const F = S.filters;
	return (F.q ? 1 : 0) + F.type.size + F.prop.size + F.medal.size + F.g.size;
}

/* skip: the facet whose own selection is ignored (to compute that facet's option counts). */
function matches(m, skip) {
	const F = S.filters;
	if (skip !== "q" && F.q) {
		for (const term of F.q.toLowerCase().split(/\s+/).filter(Boolean)) if (!m._search.includes(term)) return false;
	}
	if (skip !== "type" && F.type.size && !F.type.has(m.formalism)) return false;
	if (skip !== "prop" && F.prop.size && ![...F.prop].some(t => m._ptypes[t])) return false;
	if (skip !== "medal" && F.medal.size && ![...F.medal].some(x => m._medals[x])) return false;
	// Groups: OR within a kind, AND across kinds.
	const byKind = {};
	for (const g of F.g) (byKind[kindOf(g)] = byKind[kindOf(g)] || []).push(g);
	for (const [kind, ids] of Object.entries(byKind)) {
		if (skip === "g:" + kind) continue;
		if (!ids.some(id => m.groups.includes(id))) return false;
	}
	return true;
}

function toggleFilter(facet, value) {
	const set = facet === "g" ? S.filters.g : S.filters[facet];
	if (set.has(value)) set.delete(value); else set.add(value);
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
	for (const m of S.models) for (const [k, n] of Object.entries(m._medals)) { medalTotals[k] = (medalTotals[k] || 0) + n; refTotal += n; }
	const formalisms = new Set(S.models.map(m => m.formalism));

	app().innerHTML = `
		<section class="intro">
			<h1>Quantitative Verification Benchmark Set</h1>
			<p>Probabilistic models and properties with reference results, for benchmarking and testing quantitative verification tools.
			Tools can read everything from <a href="catalogue.json" download>catalogue.json</a>; see the <a href="DESIGN.md">design document</a> for the format.
			<span class="muted">Version ${esc(cat["qvbs-version"])}.</span></p>
			<div class="stats">
				<div class="stat"><div class="stat-value">${S.models.length}</div><div class="stat-label">models</div></div>
				<div class="stat"><div class="stat-value">${cat.instances.length}</div><div class="stat-label">instances</div></div>
				<div class="stat"><div class="stat-value">${formalisms.size}</div><div class="stat-label">model types</div></div>
				<div class="stat"><div class="stat-value">${refTotal}</div><div class="stat-label">reference results</div>
					<div class="stat-medals">${MEDALS.filter(k => medalTotals[k]).map(k => medalBadge(k, `${MEDAL_INFO[k][0]} ${medalTotals[k]}`)).join("")}</div></div>
			</div>
		</section>
		<div class="layout">
			<aside class="filters" aria-label="Filters">
				<button class="filters-toggle" type="button" aria-expanded="true">Filters</button>
				<div class="filters-body">
					<input class="search" type="search" placeholder="Search models…" aria-label="Search models" value="${esc(S.filters.q)}">
					<div class="filters-head"><span id="active-count"></span><button class="linkbutton" type="button" id="clear">Clear all</button></div>
					<div id="facets"></div>
				</div>
			</aside>
			<section aria-label="Models">
				<div class="toolbar">
					<span class="toolbar-links"><span class="count" id="result-count"></span><a id="compare-link" href="results.html">Compare tool runs of these models</a></span>
					<details class="legend"><summary>What do the medals mean?</summary>
						<dl>${MEDALS.map(k => `<dt>${medalBadge(k)}</dt><dd>${esc(MEDAL_INFO[k][1])}</dd>`).join("")}
						<dt><span class="xval">✓</span></dt><dd>Cross-validated: at least two different tools agree</dd></dl>
					</details>
				</div>
				<div class="table-scroll"><table class="models" id="models"></table></div>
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
		S.filters = { q: "", type: new Set(), prop: new Set(), medal: new Set(), g: new Set() };
		filters.querySelector(".search").value = "";
		writeFilters(); renderFacets(); renderTable();
	});
	renderFacets();
	renderTable();
	window.scrollTo(0, S.overviewScroll);
}

function onOverviewClick(e) {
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

function facetHtml(title, facet, options, open = true) {
	// options: [{value, label, title?, child?}]
	const selected = facet.startsWith("g:") ? S.filters.g : S.filters[facet];
	const chips = options.map(o => {
		const n = S.models.filter(m => matches(m, facet) && o.test(m)).length;
		const on = selected.has(o.value);
		return `<button type="button" class="chip${on ? " on" : ""}${o.child ? " child" : ""}" data-facet="${facet.startsWith("g:") ? "g" : facet}" data-value="${esc(o.value)}" aria-pressed="${on}"${o.title ? ` title="${esc(o.title)}"` : ""}${!n && !on ? " disabled" : ""}>${esc(o.label)}<span class="count">${n}</span></button>`;
	}).join("");
	const anyOn = options.some(o => selected.has(o.value));
	return `<details class="facet"${open || anyOn ? " open" : ""}><summary>${esc(title)}</summary><div class="chips">${chips}</div></details>`;
}

function renderFacets() {
	const used = f => S.models.some(f);
	const html = [];
	const types = Object.keys(FORMALISMS).filter(t => used(m => m.formalism === t));
	html.push(facetHtml("Model type", "type", types.map(t => ({ value: t, label: t.toUpperCase(), title: FORMALISMS[t], test: m => m.formalism === t }))));
	const ptypes = Object.keys(PTYPES).filter(t => used(m => m._ptypes[t]));
	html.push(facetHtml("Property types", "prop", ptypes.map(t => ({ value: t, label: t, title: PTYPES[t], test: m => !!m._ptypes[t] }))));
	const medals = MEDALS.filter(k => used(m => m._medals[k]));
	html.push(facetHtml("Reference results", "medal", medals.map(k => ({ value: k, label: MEDAL_INFO[k][0], title: MEDAL_INFO[k][1], test: m => !!m._medals[k] }))));
	for (const kind of S.kinds) {
		const groups = S.cat.groups.filter(g => g.kind === kind.id && used(m => m.groups.includes(g.id)));
		if (!groups.length) continue;
		// Parents first, each followed by its children.
		const ordered = [];
		const roots = groups.filter(g => !g.parent || !groups.some(p => p.id === g.parent));
		const visit = (g, depth) => { ordered.push({ g, depth }); groups.filter(c => c.parent === g.id).sort((a, b) => a.name.localeCompare(b.name)).forEach(c => visit(c, depth + 1)); };
		roots.sort((a, b) => a.name.localeCompare(b.name)).forEach(g => visit(g, 0));
		html.push(facetHtml(kind.name, "g:" + kind.id, ordered.map(({ g, depth }) => ({
			value: g.id, label: g.name, title: g.description, child: depth > 0, test: m => m.groups.includes(g.id),
		})), ["family", "suite", "collection"].includes(kind.id) || S.kinds.length < 4));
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
		default: return m.name.toLowerCase();
	}
}

function renderTable() {
	const rows = S.models.filter(m => matches(m));
	const { key, dir } = S.sort;
	rows.sort((a, b) => {
		const x = sortValue(a, key), y = sortValue(b, key);
		return (x < y ? -1 : x > y ? 1 : a.name.localeCompare(b.name)) * dir;
	});
	const th = (k, label, cls = "") => `<th class="sortable ${cls}" data-sort="${k}"${key === k ? ` aria-sort="${dir > 0 ? "ascending" : "descending"}"` : ""} scope="col">${label}</th>`;
	const body = rows.map(m => {
		const ptypes = Object.keys(PTYPES).filter(t => m._ptypes[t]).map(t => `<span class="ptype" title="${esc(PTYPES[t])}">${m._ptypes[t] > 1 ? m._ptypes[t] + "×" : ""}${t}</span>`).join("");
		const medals = MEDALS.filter(k => m._medals[k]).map(k => medalBadge(k, String(m._medals[k]))).join(" ");
		const tags = m.groups.filter(g => ["family", "challenge"].includes(kindOf(g)) && !m.groups.some(o => S.groupById[o] && S.groupById[o].parent === g))
			.map(g => `<button type="button" class="tag" data-facet="g" data-value="${esc(g)}" title="${esc(kindOf(g))}: filter by this group">${esc(groupName(g))}</button>`).join("");
		return `<tr>
			<td data-label="Model"><a class="model-name" href="#${esc(m.id)}">${esc(m.name)}</a><div class="sub mono">${esc(m.id)}</div></td>
			<td data-label="Type"><span title="${esc(FORMALISMS[m.formalism] || "")}">${esc(m.formalism.toUpperCase())}</span></td>
			<td data-label="Original">${esc(m.original || "")}</td>
			<td data-label="Instances" class="num">${m._insts.length}</td>
			<td data-label="States" class="num nowrap">${fmtStatesRange(m)}</td>
			<td data-label="Properties">${ptypes}</td>
			<td data-label="Reference results">${medals || `<span class="muted">—</span>`}</td>
			<td data-label="Groups">${tags}</td>
		</tr>`;
	}).join("");
	document.getElementById("models").innerHTML = `
		<thead><tr>${th("name", "Model")}${th("type", "Type")}${th("language", "Original")}${th("instances", "Instances", "num")}${th("states", "States", "num")}${th("props", "Properties")}${th("refs", "Reference results")}<th scope="col">Family / challenges</th></tr></thead>
		<tbody>${body || `<tr><td colspan="8" class="muted">No models match these filters.</td></tr>`}</tbody>`;
	document.getElementById("result-count").textContent = `${rows.length} of ${S.models.length} models`;
	const compare = document.getElementById("compare-link");
	compare.href = `results.html?models=${rows.map(m => encodeURIComponent(m.id)).join(",")}`;
	compare.hidden = !rows.length || rows.length === S.models.length;
}

// ------------------------------------------------------------ model page

async function renderModel(id) {
	const m = S.modelById[id];
	if (!m) {
		app().innerHTML = `<a class="back" href="#">← All models</a><p class="status">There is no model called <code>${esc(id)}</code>.</p>`;
		return;
	}
	document.title = `${m.name} – QVBS`;
	app().innerHTML = `<a class="back" href="#">← All models</a><p class="status">Loading ${esc(m.name)}…</p>`;
	window.scrollTo(0, 0);
	let full;
	try {
		full = S.modelCache[id] || (S.modelCache[id] = await fetchJson(`${m.path}/model.json`));
	} catch (err) {
		app().innerHTML = `<a class="back" href="#">← All models</a><p class="status">Could not load ${esc(m.path)}/model.json: ${esc(err.message)}</p>`;
		return;
	}
	if (location.hash.slice(1) !== id) return; // navigated away meanwhile
	app().innerHTML = modelHtml(m, full);
	app().querySelector("#instances").addEventListener("click", e => {
		const row = e.target.closest(".instance-row");
		if (!row || e.target.closest("a")) return;
		toggleInstance(row, m, full);
	});
	app().querySelector("#instances").addEventListener("keydown", e => {
		const row = e.target.closest(".instance-row");
		if (row && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggleInstance(row, m, full); }
	});
	const runs = app().querySelector("details.runs");
	if (runs) runs.addEventListener("toggle", () => { if (runs.open) loadRuns(runs, m, full); }, { once: false });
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
		<tbody>${full.parameters.map(p => `<tr><td><code>${esc(p.name)}</code></td><td>${p.kind === "open" ? "open" : "fixed per file"}</td><td>${esc(p.type)}</td><td>${formatText(p.description)}</td></tr>`).join("")}</tbody>
	</table></div>` : `<p class="muted">This model has no parameters.</p>`;

	const props = `<div class="table-scroll"><table>
		<thead><tr><th>Name</th><th>Type</th><th>Description</th></tr></thead>
		<tbody>${full.properties.map(p => `<tr><td><code>${esc(p.name)}</code></td><td><span class="ptype" title="${esc(PTYPES[ptypeAbbrev(p.type)])}">${ptypeAbbrev(p.type)}</span> <span class="sub nowrap">${esc(p.type)}</span></td><td>${formatText(p.description)}${p.objectives ? `<div class="sub">Objectives: ${p.objectives.map(o => `<code>${esc(o.property)}</code>${o.bound ? " " + esc(o.bound) : ""}`).join(", ")}</div>` : ""}</td></tr>`).join("")}</tbody>
	</table></div>`;

	const files = `<div class="table-scroll"><table>
		<thead><tr><th>File</th><th>Format</th><th>Requires</th><th>Fixed parameters</th><th>Origin</th></tr></thead>
		<tbody>${full.files.map(f => fileRow(m, f)).join("")}</tbody>
	</table></div>`;

	const history = (full["version-history"] || []).slice().reverse().map(h => `<li><strong>v${h.version}</strong> <span class="muted">${esc(h.date)}</span> – ${esc(h.notes)}</li>`).join("");
	const runCount = (full.runs || []).length;

	return `
		<a class="back" href="#">← All models</a>
		<div class="model-head">
			<h1>${esc(m.name)}<span class="mono">${esc(m.id)}</span></h1>
			<div class="meta">
				<span title="${esc(FORMALISMS[m.formalism] || "")}">${esc(m.formalism.toUpperCase())} · ${esc(FORMALISMS[m.formalism] || "")}</span>
				${full.original ? `<span>Originally in ${esc(full.original.language)}</span>` : ""}
				<span>Version ${full.version} (${esc(full.date)})</span>
				<span><a href="${esc(m.path)}/model.json">model.json</a></span>
				${(full.runs || []).length ? `<span><a href="results.html?models=${encodeURIComponent(m.id)}">Compare tool runs</a></span>` : ""}
			</div>
			<div class="tags">${tags}</div>
		</div>
		<div class="panel">
			<div class="description"><p>${formatText(full.description, full)}</p></div>
			<dl class="facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>
		</div>
		<div class="two-col">
			<section class="panel"><h2>Parameters</h2>${params}</section>
			<section class="panel"><h2>Properties</h2>${props}</section>
		</div>
		<section class="panel"><h2>Files</h2>${files}</section>
		<section class="panel"><h2>Instances (${m._insts.length})</h2>
			<p class="sub">Click an instance for all reference results, files and how the values were obtained.</p>
			<div class="table-scroll">${instancesTable(m, full)}</div>
		</section>
		${runCount ? `<section class="panel"><details class="runs"><summary>Tool runs (${runCount})</summary><div class="runs-body"><p class="status">Loading runs…</p></div></details></section>` : ""}
		${history ? `<section class="panel"><h2>Version history</h2><ul>${history}</ul></section>` : ""}`;
}

function fileHref(m, f) { return `${m.path}/${encodeURIComponent(f)}`; }

function fileRow(m, f) {
	let name;
	if (f.file) name = `<a href="${fileHref(m, f.file)}" download class="mono">${esc(f.file)}</a>`;
	else {
		const host = (() => { try { return new URL(f.link.url).host; } catch (e) { return f.link.url; } })();
		name = `<a href="${esc(f.link.url)}" class="mono">${esc(f.link.url.split("/").pop())}</a> <span class="sub">↗ ${esc(host)}</span>`
			+ (f.link.sha256 ? `<div class="sub mono" title="SHA-256">sha256 ${esc(f.link.sha256.slice(0, 12))}…</div>` : "");
	}
	if (f["property-files"]) name += `<div class="sub">Properties: ${f["property-files"].map(pf => `<a href="${fileHref(m, pf.file)}" download>${esc(pf.language)}</a>`).join(", ")}</div>`;
	const req = f.requires.map(r => `<span class="ptype">${esc(r)}</span>`).join("");
	const fixed = f["file-parameter-values"] ? fmtParams(f["file-parameter-values"]) : `<span class="muted">—</span>`;
	const origin = [];
	if (f.original) origin.push(`from ${f.original.files.map(o => `<a href="${fileHref(m, o)}" download class="mono">${esc(o)}</a>`).join(", ")}`);
	if (f.conversion) origin.push(`<span title="${esc(f.conversion.command || "")}">via ${esc(f.conversion.tool)}${f.conversion.version ? " " + esc(f.conversion.version) : ""}</span>`);
	if (f["derived-from"]) origin.push(`derived from <span class="mono">${esc(f["derived-from"])}</span>`);
	if (f.compression) origin.push(`${esc(f.compression)}-compressed`);
	if (f.note) origin.push(`<span class="muted">${esc(f.note)}</span>`);
	return `<tr><td>${name}</td><td>${esc(f.format)}</td><td>${req}</td><td>${fixed}</td><td class="sub">${origin.join("<br>") || "—"}</td></tr>`;
}

function instancesTable(m, full) {
	const props = full.properties.map(p => p.name);
	const head = `<tr><th>Instance</th><th>Parameters</th><th class="num">States</th>${props.map(p => `<th>${esc(p)}</th>`).join("")}</tr>`;
	const body = m._insts.map(inst => {
		const cells = props.map(name => {
			const p = inst.properties.find(x => x.name === name);
			if (!p) return `<td class="na" title="Not contained in this instance's files">n/a</td>`;
			if (!p.reference) return `<td class="na">—</td>`;
			const r = p.reference;
			const title = `${MEDAL_INFO[r.medal][0]}: ${METHOD_NAMES[r.method] || r.method}${r.tool ? ", " + r.tool : ""}${p["cross-validated"] ? "; cross-validated" : ""}`;
			return `<td class="cell-value" title="${esc(title)}">${medalBadge(r.medal, fmtValue(r.value))}${p["cross-validated"] ? `<span class="xval" title="Cross-validated by at least two tools">✓</span>` : ""}</td>`;
		}).join("");
		const states = (inst.statistics || []).filter(s => s.states !== undefined)
			.map(s => `<div class="nowrap" title="${esc(s.note || s.tool)}">${fmtCount(s.states)}${(inst.statistics.length > 1) ? ` <span class="sub">${esc(s.tool)}</span>` : ""}</div>`).join("") || `<span class="muted">—</span>`;
		return `<tr class="instance-row" data-id="${esc(inst.id)}" tabindex="0" aria-expanded="false">
			<td class="mono nowrap">${esc(inst.id)}</td><td>${fmtParams(inst.parameters)}</td><td class="num">${states}</td>${cells}</tr>`;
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
	detail.innerHTML = `<td colspan="${row.children.length}">${instanceDetailHtml(m, inst, cinst)}</td>`;
	row.after(detail);
}

function instanceDetailHtml(m, inst, cinst) {
	const files = cinst.files.map(f => {
		const label = f.path ? `<a href="${esc(f.path)}" download class="mono">${esc(f.path.split("/").pop())}</a>` : `<a href="${esc(f.url)}" class="mono">${esc(f.url)}</a>`;
		const open = cinst["open-parameters"] && f.format === "jani" ? ` <span class="sub">set ${fmtParams(cinst["open-parameters"])}</span>` : "";
		return `<li>${label} <span class="sub">${esc(f.format)} · requires ${f.requires.map(esc).join(", ")}</span>${open}</li>`;
	}).join("");
	const results = (inst["reference-results"] || []).map(r => {
		const medal = r.certificate && r.certificate.checker && r.certificate.checker.verified ? "platinum" : medalOfMethod(r.method);
		const parts = [`<code>${esc(r.property)}</code> = <strong>${fmtValue(r.value)}</strong>`, medalBadge(medal), esc(METHOD_NAMES[r.method] || r.method)];
		if (r.tool) parts.push(`${esc(r.tool.name)}${r.tool.version ? " " + esc(r.tool.version) : ""}${r.tool.variant ? ` <span class="sub">(${r.tool.variant.map(esc).join(", ")})</span>` : ""}`);
		if (r.date) parts.push(`<span class="sub">${esc(r.date)}</span>`);
		if (r.precision) parts.push(`<span class="sub">precision ${esc(Object.entries(r.precision).map(([k, v]) => `${k} ${v}`).join(", "))}</span>`);
		if (r.run) parts.push(`<a href="${m.path}/${esc(r.run)}">run</a>`);
		if (r.certificate) parts.push(`<span class="sub">certificate checked by ${esc(r.certificate.checker.name)}${r.certificate.checker.verified ? " (verified)" : ""}</span>`);
		if (r["needs-review"]) parts.push(`<span class="sub">needs review: ${esc(r["needs-review"])}</span>`);
		let extra = "";
		if (r.value && typeof r.value === "object" && "num" in r.value) {
			const frac = `${r.value.num}/${r.value.den}`;
			extra = frac.length < 60 ? ` <span class="sub mono">= ${esc(frac)}</span>` : `<details><summary class="sub">exact value (${r.value.num.length} / ${r.value.den.length} digits)</summary><div class="exact">${esc(frac)}</div></details>`;
		}
		return `<div class="result-line">${parts.join(" · ")}${extra}${r.note ? ` <span class="sub">(${esc(r.note)})</span>` : ""}</div>`;
	}).join("");
	const stats = (inst.statistics || []).map(s => `<li>${Object.entries(s).filter(([k]) => !["tool", "version", "date", "note"].includes(k)).map(([k, v]) => `${esc(k)} ${typeof v === "number" ? fmtCount(v) : esc(v)}`).join(", ")} <span class="sub">(${esc(s.tool)}${s.version ? " " + esc(s.version) : ""}${s.note && s.note !== s.tool ? "; " + esc(s.note) : ""})</span></li>`).join("");
	return `<h3>Files</h3><ul>${files}</ul>
		${stats ? `<h3>Statistics</h3><ul>${stats}</ul>` : ""}
		<h3>Reference results</h3>${results || `<p class="muted">No reference results yet.</p>`}`;
}

function medalOfMethod(method) {
	return ({ "verified-pipeline": "platinum", exact: "gold", "interval-safe-rounding": "gold", "interval-float": "silver",
		"iterative-unsound": "bronze", simulation: "bronze", analytical: "claimed", claimed: "claimed" })[method] || "none";
}

async function loadRuns(details, m, full) {
	const body = details.querySelector(".runs-body");
	if (body.dataset.loaded) return;
	body.dataset.loaded = "1";
	const runs = await Promise.all(full.runs.map(async r => {
		try { return { r, d: await fetchJson(`${m.path}/${r.file}`) }; } catch (e) { return { r, d: null }; }
	}));
	// Runs without an instance go last.
	runs.sort((a, b) => (a.r.instance || "￿").localeCompare(b.r.instance || "￿", undefined, { numeric: true }) || a.r.file.localeCompare(b.r.file));
	body.innerHTML = `<div class="table-scroll"><table>
		<thead><tr><th>Instance</th><th>Tool</th><th>Date</th><th class="num">Time (s)</th><th class="num">Memory (MB)</th><th>System</th><th>Files</th></tr></thead>
		<tbody>${runs.map(({ r, d }) => {
			if (!d) return `<tr><td>${esc(r.instance || "—")}</td><td colspan="6" class="muted">Could not load ${esc(r.file)}</td></tr>`;
			const tool = `${esc(d.tool.name)} ${esc(d.tool.version)}${d.tool.variant ? ` <span class="sub">(${d.tool.variant.map(esc).join(", ")})</span>` : ""}`;
			const mem = typeof d.memory === "number" ? (d.memory / 1048576).toFixed(0) : "—";
			const log = d.log ? ` · <a href="${m.path}/results/${encodeURIComponent(d.log)}">log</a>` : "";
			return `<tr><td class="mono nowrap">${esc(r.instance || "—")}${r.reference ? ` <span class="sub" title="Marked as reference run in QVBS 1">★</span>` : ""}</td><td>${tool}</td><td class="nowrap">${esc(d.date)}</td><td class="num">${esc(d.time)}</td><td class="num">${mem}</td><td class="sub">${esc(d.system.cpu)}, ${esc(d.system.ram)} GB</td><td class="nowrap"><a href="${m.path}/${esc(r.file)}">json</a>${log}</td></tr>`;
		}).join("")}</tbody></table></div>`;
}

// ------------------------------------------------------------ routing

function route() {
	const id = decodeURIComponent(location.hash.slice(1));
	if (id) {
		if (document.getElementById("models")) S.overviewScroll = window.scrollY;
		renderModel(id);
	} else {
		readFilters();
		renderOverview();
	}
}

async function init() {
	try {
		prepare(await fetchJson("catalogue.json"));
	} catch (err) {
		app().innerHTML = `<p class="status">Could not load catalogue.json (${esc(err.message)}). If you opened this file directly from disk, serve the folder over HTTP instead, e.g. <code>python -m http.server</code> in the repository root.</p>`;
		return;
	}
	readFilters();
	app().addEventListener("click", onOverviewClick);
	window.addEventListener("hashchange", route);
	route();
}

init();
