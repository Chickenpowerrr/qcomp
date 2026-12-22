/* QVBS 2: the regression tests page (regression.html), drawn from regression/tests.json and the models' model.json,
 * combined by buildRegression (site/catalogue.js) as scripts/build_catalogue.py does (DESIGN.md, "Regression tests").
 *
 * Laid out like the benchmark overview and its model pages (app.js): a list of the tests with the overview's filters
 * (search, Presets, Model type, Property types, Formats & extensions, Challenge; see testsAsModels), kept in the
 * address with the overview's parameters (e.g. ?type=mdp&prop=E&req=umb&g=challenge:step-bounded), and a page per test
 * (#<test id>) with its description and expected value, its model and property, and a visualisation of the model. A
 * tool preset selects the chips of Model type, Property types and Formats & extensions, as on the overview. Tools
 * that fail a test are never named. "one zip file" packs tests.json, the models' model.json and every file the tests use into one zip
 * file (stored, not compressed), built in the browser. The visualisation comes from regression/graphs/<instance>.json
 * (scripts/export_graphs.py, which has Graphviz lay it out), highlighting the states with the labels the property uses.
 *
 * Uses the state and helpers of app.js (S, the filters named in testsAsModels, esc, formatText, fmtNumber, fmtValue,
 * ptypeAbbrev, shapeText, reqLabel, sizeTag, medalBadge, person, fetchJson, PTYPES, FORMALISMS, MEDALS, MEDAL_INFO),
 * typeName and NONDET_TYPES of characteristics.js, and presets.js. */

const R = { doc: null, models: {}, scroll: 0 };
const regEl = () => document.getElementById("regression");

/* ------------------------------------------------------------ exact values */

const TEN = 10n;

/* A positive fraction n/d (BigInts) as a decimal with 'digits' significant digits, written like fmtNumber. */
function fractionDecimal(n, d, digits = 6) {
	if (n === 0n) return "0";
	let e = n.toString().length - d.toString().length;
	const scaled = k => (k >= 0 ? n * TEN ** BigInt(k) / d : n / (d * TEN ** BigInt(-k)));
	let q = scaled(digits - 1 - e);
	if (q >= TEN ** BigInt(digits)) { e++; q = scaled(digits - 1 - e); }
	else if (q < TEN ** BigInt(digits - 1)) { e--; q = scaled(digits - 1 - e); }
	const s = q.toString().replace(/0+$/, "") || "0";
	if (e >= 0 && e < 7) {
		const whole = s.slice(0, e + 1).padEnd(e + 1, "0"), frac = s.slice(e + 1);
		return whole + (frac ? "." + frac : "");
	}
	if (e < 0 && e >= -4) return "0." + "0".repeat(-e - 1) + s;
	return `${s[0]}${s.length > 1 ? "." + s.slice(1) : ""}·10<sup>${e}</sup>`;
}

/* 2^k if x is a power of two, else -1. */
function powerOfTwo(x) {
	return x > 0n && (x & (x - 1n)) === 0n ? x.toString(2).length - 1 : -1;
}

/* An exact value as HTML: the fraction (or power of two) and, where it says more, its decimal value. */
function exactValueHtml(v) {
	const [exact, approx] = exactParts(v);
	return approx ? `${exact} <span class="muted">≈ ${approx}</span>` : exact;
}

/* An exact value as [the value as HTML, its decimal value as HTML or null if the value says as much]. */
function exactParts(v) {
	if (v === null || v === undefined) return [`<span class="muted">—</span>`, null];
	if (typeof v === "boolean") return [v ? "true" : "false", null];
	// Numbers keep all their digits (a wrong answer such as 0.5000007629 is recognised by them), up to 12 significant ones.
	if (typeof v === "number") return [Number.isInteger(v) || Math.abs(v) < 1e-4 || Math.abs(v) >= 1e7 ? fmtNumber(v) : String(Number(v.toPrecision(12))), null];
	if (typeof v === "string") return [esc(v), null];
	if (!("num" in v)) return [fmtValue(v), null];
	const neg = v.num.startsWith("-"), n = BigInt(neg ? v.num.slice(1) : v.num), d = BigInt(v.den), sign = neg ? "−" : "";
	if (d === 1n) return [sign + (v.num.length <= 12 ? esc(v.num.replace("-", "")) : fractionDecimal(n, 1n, 10)), null];
	const p = powerOfTwo(d);
	let exact;
	if (n === 1n && p > 0 && v.den.length > 12) exact = `2<sup>−${p}</sup>`;
	else if (v.num.length + v.den.length <= 24) exact = `${esc(n.toString())}/${esc(v.den)}`;
	else exact = `<span title="${esc(v.num + "/" + v.den)}">a fraction of ${n.toString().length} / ${v.den.length} digits</span>`;
	return [sign + exact, sign + fractionDecimal(n, d)];
}

/* ------------------------------------------------------------ the tests as the overview's models */

/* The list uses the overview's filters as they are (app.js: S.filters and S.modes, matches, facetHtml, modeHtml,
 * toggleFilter, readFilters and writeFilters; presets.js: presetFacetHtml, applyPreset and the preset dialog). For
 * that, each test becomes a "model" of S.models with the fields they read: its model type, the shape of its property,
 * the requirements of its files, its medal, its challenges as groups, and its search text; and an "instance" of
 * S.cat.instances, with its files, by which presets are ordered (supportedCount). app.js's refresh() is rebound to
 * this page's, so that everything that changes the filters redraws this page. */
function testsAsModels(doc) {
	S.models = doc.tests.map(t => {
		const shape = t.property.shape && MEASURE_ABBREV[t.property.shape.measure] ? t.property.shape : null;
		const seen = new Map();
		for (const f of t.files) seen.set(f.requires.join(" "), f.requires);
		const search = [t.id, t.name, t.checks, t.model, t.instance, t.property.name, t.formalism, t.original, ...t.challenges.map(groupName)]
			.filter(Boolean).join(" ").toLowerCase();
		return { id: t.id, formalism: t.formalism, groups: t.challenges, properties: [{ name: t.property.name, shape }],
			_shapes: shape ? [shape] : [], _shapeTokens: new Set(shape ? shapeTokens(shape) : []), _reqSets: [...seen.values()],
			_medals: { [t.expected ? t.expected.medal : "none"]: 1 }, _structure: {}, _search: search, _test: t };
	});
	for (const m of S.models) S.modelById[m.id] = m;
	S.requirements = [...new Set(S.models.flatMap(m => m._reqSets.flat()))].sort((x, y) => reqOrder(x) - reqOrder(y) || x.localeCompare(y));
	S.cat = { groups: doc.groups, kinds: doc.kinds,
		instances: doc.tests.map(t => ({ id: t.id, model: t.id, formalism: t.formalism, files: t.files, properties: [{ name: t.property.name }] })) };
}

/* ------------------------------------------------------------ the list of tests */

/* The filters, as the overview's renderFacets draws them for models: Presets, Model type, Property types, Formats &
 * extensions, Medals and the challenges, each only where the tests differ in it (Model type always, as there). */
function renderRegFacets() {
	const used = f => S.models.some(f);
	const html = [presetFacetHtml()];
	const types = Object.keys(FORMALISMS).filter(t => used(m => m.formalism === t));
	html.push(facetHtml("Model type", "type", types.map(t => ({ value: t, label: typeName(t), title: FORMALISMS[t], test: m => m.formalism === t }))));
	const withOpt = (facet, v) => new Set([...S.filters[facet], v]);
	const propOpts = propFilterOptions(new Set(S.models.flatMap(m => [...m._shapeTokens])));
	const optOf = Object.fromEntries(propOpts.map(o => [o.value, o]));
	const ancestors = v => { const out = []; for (let o = optOf[v]; o && o.parent; o = optOf[o.parent]) out.push(o.parent); return out; };
	const inRow = (v, row) => [v, ...ancestors(v)].some(x => optOf[x] && optOf[x].row === row);
	const propSel = o => {
		if (S.modes.prop === "only") return withOpt("prop", o.value);
		const root = [o.value, ...ancestors(o.value)].pop(), anc = new Set(ancestors(o.value));
		return new Set([o.value, ...[...S.filters.prop].filter(v => v.startsWith(root + ":") && !anc.has(v) && !(o.row && inRow(v, o.row)))]);
	};
	if (propOpts.length > 1)
		html.push(facetHtml("Property types", "prop", propOpts.map(o => Object.assign(o, { test: m => propMatch(m, propSel(o), S.modes.prop) })), true,
			modeHtml("prop", "Has any", "Tests of a property of any selected kind",
				"Tests of a property of only the selected kinds (all its objectives too): tick what a tool supports to see what it can check")));
	if (S.requirements.length > 1) {
		const mode = modeHtml("req", "Uses any", "Tests with a file in a selected format; JANI extensions narrow JANI down to the files that use one of them",
			"Tests with a file in a selected format; JANI extensions narrow JANI down to the files that need nothing beyond them: tick the extensions a tool supports to see what it can read");
		const opts = S.requirements.filter(r => !r.startsWith("jani:")).map(r => ({ value: r, label: reqLabel(r), title: reqTitle(r), parent: null }));
		if (S.requirements.some(r => r.startsWith("jani:"))) {
			opts.push({ value: "jani:none", label: "No extensions", title: "JANI files that need no extension", parent: "jani", section: "Extensions" });
			for (const r of S.requirements.filter(x => x.startsWith("jani:"))) opts.push({ value: r, label: reqLabel(r), title: reqTitle(r), parent: "jani", section: "Extensions" });
		}
		html.push(facetHtml("Formats & extensions", "req", opts.map(o => Object.assign(o, { test: m => reqMatch(m._reqSets, reqWith(S.filters.req, o.value), S.modes.req) })), true, mode));
	}
	if (MEDALS.filter(k => used(m => m._medals[k])).length > 1) html.push(medalFacetHtml("Tests"));
	for (const kind of S.kinds) {
		const groups = S.cat.groups.filter(g => g.kind === kind.id && used(m => m.groups.includes(g.id)));
		if (!groups.length) continue;
		const shownParent = g => g.parent && groups.some(x => x.id === g.parent) ? g.parent : null;
		html.push(facetHtml(kind.name, "g:" + kind.id, groups.slice().sort((x, y) => x.name.localeCompare(y.name)).map(g => ({
			value: g.id, label: g.name, title: g.description, parent: shownParent(g), test: m => m.groups.includes(g.id) }))));
	}
	document.getElementById("facets").innerHTML = html.join("");
	const n = activeFilterCount();
	document.getElementById("active-count").textContent = n ? `${n} filter${n > 1 ? "s" : ""} active` : "No filters";
}

function regSortValue(t, key) {
	switch (key) {
		case "name": return t.id;
		case "type": return Object.keys(FORMALISMS).indexOf(t.formalism);
		case "language": return t.original || "";
		case "states": return t.states ?? -1;
		case "props": return ptypeAbbrev(t.property.type);
		case "refs": return MEDALS.indexOf(t.expected ? t.expected.medal : "none");
		default: return 0;
	}
}

/* The expected value as the overview shows reference results: in its medal, with the decimal value next to it. */
function referenceCell(t) {
	if (!t.expected) return `<span class="muted">—</span>`;
	const [exact, approx] = exactParts(t.expected.value);
	return medalBadge(t.expected.medal, exact) + (approx ? ` <span class="sub">≈ ${approx}</span>` : "");
}

/* The table of tests, with the columns of the model table of the overview where a test has them. */
function renderRegTable() {
	const rows = S.models.filter(m => matches(m)).map(m => m._test);
	const { key, dir } = S.sort;
	rows.sort((a, b) => {
		const x = regSortValue(a, key), y = regSortValue(b, key);
		return (x < y ? -1 : x > y ? 1 : a.id.localeCompare(b.id)) * dir;
	});
	const th = (k, label, cls = "") => `<th tabindex="0" class="sortable ${cls}" data-sort="${k}"${key === k ? ` aria-sort="${dir > 0 ? "ascending" : "descending"}"` : ""} scope="col">${label}</th>`;
	const tagsOf = groups => groups.filter(g => !groups.some(o => S.groupById[o] && S.groupById[o].parent === g))
		.map(g => `<button type="button" class="tag" data-facet="g" data-value="${esc(g)}" title="${esc(kindOf(g))}: filter by this group">${esc(groupName(g))}</button>`).join("");
	const row = t => {
		const a = ptypeAbbrev(t.property.type);
		return `<tr>
			<td data-label="Test"><a class="model-name mono" href="#${esc(t.id)}">${esc(t.id)}</a><div class="sub">${esc(t.name)}</div></td>
			<td data-label="Type"><span title="${esc(FORMALISMS[t.formalism] || "")}">${esc(typeName(t.formalism))}</span></td>
			<td data-label="Original">${esc(t.original || "")}</td>
			<td data-label="States" class="num nowrap">${t.states === null || t.states === undefined ? `<span class="muted">—</span>` : fmtNumber(t.states)}</td>
			<td data-label="Property"><span class="ptype" title="${esc(PTYPES[a] || "")}">${a}</span></td>
			<td data-label="Reference result" class="nowrap">${referenceCell(t)}</td>
			<td data-label="Challenges">${tagsOf(t.challenges)}</td>
		</tr>`;
	};
	document.getElementById("reg-table").innerHTML = `
		<thead><tr>${th("name", "Test")}${th("type", "Type")}${th("language", "Original")}${th("states", "States", "num")}${th("props", "Property")}${th("refs", "Reference result")}<th scope="col">Challenges</th></tr></thead>
		<tbody>${rows.map(row).join("") || `<tr><td colspan="7" class="muted">No tests match these filters.</td></tr>`}</tbody>`;
	document.getElementById("reg-count").textContent = `${rows.length} of ${S.models.length} tests`;
}

function refreshRegression() {
	writeFilters();
	renderRegFacets();
	renderRegTable();
}

function renderList() {
	document.title = "Regression tests – QVBS";
	showAbout(true);
	const doc = R.doc, models = new Set(doc.tests.map(t => t.model)), medals = {};
	for (const t of doc.tests) if (t.expected) medals[t.expected.medal] = (medals[t.expected.medal] || 0) + 1;
	regEl().innerHTML = `
		<section class="intro">
			<h1>Regression tests</h1>
			<p>Small tests of correctness. Each one checks a single thing that model checkers are known to get wrong, such as end components,
			infinite expected rewards or numerical precision, and has an exact expected value: the reference result of its instance. They are kept
			apart from the benchmark set and do not count as benchmarks: they run in a moment, so a tool can run all of them after every change.
			Tools can read all tests from <a href="regression/tests.json">regression/tests.json</a> and the models' <code>model.json</code>, or get them with their files as
			<button type="button" class="linkbutton" id="reg-zip">one zip file</button>; see <a href="#run">How to run them</a>.</p>
			<div class="stats">
				<div class="stat"><div class="stat-value">${doc.tests.length}</div><div class="stat-label">tests</div></div>
				<div class="stat"><div class="stat-value">${models.size}</div><div class="stat-label">models</div></div>
				<div class="stat"><div class="stat-value">${doc.tests.filter(t => t.expected).length}</div><div class="stat-label">reference results <span class="sub">all exact</span></div>
					<div class="stat-medals">${MEDALS.filter(k => medals[k]).map(k => medalBadge(k, `${MEDAL_INFO[k][0]} ${medals[k]}`)).join("")}</div></div>
			</div>
		</section>
		<div class="layout">
			<aside class="filters" aria-label="Filters">
				<button class="filters-toggle" type="button" aria-expanded="true">Filters</button>
				<div class="filters-body">
					<input class="search" type="search" placeholder="Search tests…" aria-label="Search tests" value="${esc(S.filters.q)}">
					<div class="filters-head"><span id="active-count"></span><button class="linkbutton" type="button" id="clear">Clear all</button></div>
					<div id="facets"></div>
				</div>
			</aside>
			<section aria-label="Tests">
				<div class="toolbar">
					<span class="toolbar-links"><span class="count" id="reg-count"></span></span>
					<span class="toolbar-links">
						<details class="legend"><summary class="help-link">What do the medals mean?</summary>
							<dl>${MEDALS.map(k => `<dt>${medalBadge(k)}</dt><dd>${esc(MEDAL_INFO[k][1])}</dd>`).join("")}</dl>
						</details>
					</span>
				</div>
				<div class="table-scroll"><table class="models" id="reg-table"></table></div>
			</section>
		</div>`;
	const filters = regEl().querySelector(".filters");
	if (window.matchMedia("(max-width: 900px)").matches && !activeFilterCount()) {
		filters.classList.add("collapsed");
		filters.querySelector(".filters-toggle").setAttribute("aria-expanded", "false");
	}
	filters.querySelector(".filters-toggle").addEventListener("click", e => {
		const collapsed = filters.classList.toggle("collapsed");
		e.currentTarget.setAttribute("aria-expanded", String(!collapsed));
	});
	filters.querySelector(".search").addEventListener("input", e => { S.filters.q = e.target.value.trim(); refreshRegression(); });
	filters.querySelector("#clear").addEventListener("click", () => {
		S.filters = emptyFilters();
		S.modes = Object.fromEntries(MODE_FACETS.map(f => [f, "uses"]));
		S.appliedPreset = null;
		filters.querySelector(".search").value = "";
		refreshRegression();
	});
	regEl().querySelector("#reg-zip").addEventListener("click", e => downloadAll(e.currentTarget));
	const sortBy = th => {
		const k = th.dataset.sort;
		S.sort = { key: k, dir: S.sort.key === k ? -S.sort.dir : 1 };
		writeFilters();
		renderRegTable();
	};
	regEl().querySelector("#reg-table").addEventListener("keydown", e => {
		const th = e.target.closest("th.sortable");
		if (th && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); sortBy(th); }
	});
	// The clicks the overview handles in onOverviewClick (app.js), on this page's elements.
	regEl().onclick = e => {
		const th = e.target.closest("th.sortable");
		if (th) return sortBy(th);
		const presetEdit = e.target.closest("[data-preset-edit]");
		if (presetEdit) return openPresetDialog(presetEdit.dataset.presetEdit);
		if (e.target.closest("[data-preset-new]")) return openPresetDialog(null);
		const presetApply = e.target.closest("[data-preset-apply]");
		if (presetApply) return applyPreset(presetApply.dataset.presetApply);
		const presetUpdate = e.target.closest("[data-preset-update]");
		if (presetUpdate) return updatePreset(presetUpdate.dataset.presetUpdate);
		const modeButton = e.target.closest("[data-mode]");
		if (modeButton) { S.modes[modeButton.dataset.facet] = modeButton.dataset.mode; return refreshRegression(); }
		const sub = e.target.closest("[data-subgroups]");
		if (sub) {
			S.subgroups[sub.dataset.subgroups] = sub.getAttribute("aria-expanded") !== "true";
			return renderRegFacets();
		}
		const chip = e.target.closest("[data-facet][data-value]");
		if (chip) toggleFilter(chip.dataset.facet, chip.dataset.value);
	};
	renderRegFacets();
	renderRegTable();
}

/* ------------------------------------------------------------ the page of a test */

function fileLinks(t) {
	const href = path => path.split("/").map(encodeURIComponent).join("/");
	return t.files.map(f => {
		const name = f.path ? f.path.split("/").pop() : f.url;
		const pf = (f["property-files"] || []).map(x => `<a class="mono" href="${esc(href(x.path))}" download>${esc(x.path.split("/").pop())}</a>`);
		return `<a class="mono" href="${esc(f.path ? href(f.path) : f.url)}" download>${esc(name)}</a>${sizeTag(f.size)}
			<span class="sub">${esc(f.requires.map(reqLabel).join(", "))}${pf.length ? ", with the property in " + pf.join(", ") : ""}</span>`;
	}).join("<br>");
}

/* The PRISM (or other original) files of a regression model, which the tests do not need but people may want to read. */
function originalLinks(t) {
	const m = R.models[t.model];
	if (!m) return "";
	const used = new Set(t.files.flatMap(f => [f.path, ...(f["property-files"] || []).map(x => x.path)]));
	const names = Object.keys(m["file-sizes"] || {}).filter(n => n !== "model.json" && !used.has(m.path + "/" + n) && !/\.(jani|umb)(\.gz)?$/.test(n));
	return names.map(n => `<a class="mono" href="${esc(m.path + "/" + encodeURIComponent(n))}">${esc(n)}</a>${sizeTag(m["file-sizes"][n])}`).join(", ");
}

function propertyHtml(t) {
	const p = t.property, a = ptypeAbbrev(p.type);
	return `<code>${esc(p.name)}</code> <span class="ptype" title="${esc(PTYPES[a] || "")}">${a}</span>
		${p.shape ? ` <span class="sub">${esc(shapeText(p.shape))}</span>` : ""}
		${p.description ? `<div class="sub">${formatText(p.description)}</div>` : ""}`;
}

function renderTest(t) {
	document.title = `${t.id} – Regression tests – QVBS`;
	showAbout(false);
	const m = R.models[t.model];
	const params = Object.entries(t.parameters || {}).map(([k, v]) => `<code>${esc(k)}</code>=${esc(v)}`).join(", ");
	const origin = t.origin ? (t.origin.url ? `<a href="${esc(t.origin.url)}">${formatText(t.origin.description)}</a>` : formatText(t.origin.description)) : "";
	const pitfalls = (t.pitfalls || []).map(x => `<li><strong>${exactValueHtml(x.value)}</strong>: ${formatText(x.cause)}</li>`).join("");
	const facts = [["Reference result", `<strong class="reg-value">${exactValueHtml(t.expected && t.expected.value)}</strong>${t.expected ? " " + medalBadge(t.expected.medal) : ""}`]];
	if (pitfalls) facts.push(["Typical wrong answers", `<ul class="reg-pitfalls">${pitfalls}</ul>`]);
	if (t.semantics) facts.push(["Convention", formatText(t.semantics)]);
	facts.push(["Submitted by", person(t.submitter) + aiMark(t["ai-assistance"], "submission")]);
	if (origin) facts.push(["Origin", origin]);
	const ai = m && m["ai-assistance"];
	const modelFacts = [
		["Model", t.collection === "benchmark" ? `<a class="mono" href="./#${encodeURIComponent(t.model)}">${esc(t.model)}</a> <span class="sub">of the benchmark set</span>`
			: `<span class="mono">${esc(t.model)}</span>${m && m.name && m.name.toLowerCase() !== m.id ? ` <span class="sub">${esc(m.name)}</span>` : ""}`],
		["Authors", (t["model-authors"] || []).map(person).join(", ") + aiMark(ai, "authoring")],
		["Submitted by", (t["model-submitter"] ? person(t["model-submitter"]) : `<span class="muted">No one yet</span>`) + aiMark(ai, "submission")],
		["Instance", `<span class="mono">${esc(t.instance)}</span>${params ? ` with ${params}` : ""}`]];
	const originals = originalLinks(t);
	if (originals) modelFacts.push(["Original", originals]);
	const dl = list => `<dl class="facts">${list.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>`;
	regEl().onclick = null;
	regEl().innerHTML = `
		<a class="back" href="#">← All regression tests</a>
		<div class="model-head">
			<h1><span class="mono">${esc(t.id)}</span><span class="long-name">${esc(t.name)}</span></h1>
			<div class="meta">
				<span title="${esc(FORMALISMS[t.formalism] || "")}">${esc(typeName(t.formalism))} · ${esc(FORMALISMS[t.formalism] || "")}</span>
				${t.original ? `<span>Originally in ${esc(t.original)}</span>` : ""}
				<span>Added ${esc(t.added || "")}</span>
				<span><a href="regression/tests.json">regression/tests.json</a></span>
			</div>
			<div class="tags"><span class="tag-kind sub">${esc(S.kinds.find(k => k.id === "challenge").name)}:</span> ${t.challenges.map(g => `<a class="tag" href="regression.html?g=${encodeURIComponent(g)}" title="${esc((S.groupById[g] || {}).description || "Show all tests in this group")}">${esc(groupName(g))}</a>`).join("")}</div>
		</div>
		<div class="panel">
			<div class="description"><p>${formatText(t.checks)}</p></div>
			${dl(facts)}
		</div>
		<div class="two-col">
			<section class="panel"><h2>Model</h2>${dl(modelFacts)}</section>
			<section class="panel"><h2>Property</h2>${dl([["Property", propertyHtml(t)], ["Files", fileLinks(t) || `<span class="muted">none</span>`],
				...(Object.keys(t["open-parameters"] || {}).length ? [["Set by your tool", Object.entries(t["open-parameters"]).map(([k, v]) => `<code>${esc(k)}</code>=${esc(v)}`).join(", ")]] : [])])}</section>
		</div>
		<section class="panel reg-graph-panel"><h2>Visualisation</h2><div class="reg-graph"><p class="status">Loading the visualisation …</p></div></section>`;
	drawGraph(t, regEl().querySelector(".reg-graph-panel"));
}

/* The texts below the list (How to run them, Contributing a test) belong to the list, not to the page of a test. */
function showAbout(show) {
	const about = document.getElementById("reg-about");
	if (about) about.hidden = !show;
}

/* ------------------------------------------------------------ drawings of the models */

const GRAPH_CACHE = {};
const PAD = 22;  // room for the arrows into initial states

/* "M x y C ..." through Graphviz's spline points (a start point, then three per cubic piece), to the arrow tip if any. */
function splinePath(e) {
	const p = e.path, f = q => `${q[0]} ${q[1]}`;
	let d = `M ${f(p[0])}`;
	for (let i = 1; i + 2 < p.length; i += 3) d += ` C ${f(p[i])}, ${f(p[i + 1])}, ${f(p[i + 2])}`;
	if (e.end) d += ` L ${f(e.end)}`;
	return d;
}

function stateTitle(s, g) {
	const bits = [`State ${s.id}` + (Object.keys(s.values).length ? ": " + Object.entries(s.values).map(([k, v]) => `${k}=${v}`).join(", ") : "")];
	if (s.labels.length) bits.push("labels: " + s.labels.join(", "));
	if (s.rewards) bits.push("rewards: " + Object.entries(s.rewards).map(([k, v]) => `${k} ${v}`).join(", "));
	if (s["exit-rate"]) bits.push("exit rate " + s["exit-rate"]);
	return bits.join("\n");
}

/* The drawing as SVG: states (highlighted if they have one of 'marked' labels; initial ones with an incoming arrow),
 * points for actions with several successors, and edges with their labels. */
function graphSvg(g, marked, key) {
	const [w, h] = g.size, arrow = `reg-arrow-${key}`;
	const text = (x, y, lines, cls) => `<text class="${cls}" x="${x}" y="${y - (lines.length - 1) * 6}" text-anchor="middle" dominant-baseline="central">${
		lines.map((l, i) => `<tspan x="${x}" dy="${i ? 12 : 0}">${esc(l)}</tspan>`).join("")}</text>`;
	const edges = g.edges.map(e => `<path class="g-edge" d="${splinePath(e)}"${e.end ? ` marker-end="url(#${arrow})"` : ""}/>`
		+ (e.label ? text(e["label-pos"][0], e["label-pos"][1], [e.label], "g-elabel") : ""));
	const states = g.states.map(s => {
		const [x, y] = s.pos, rx = s.size[0] / 2, ry = s.size[1] / 2, hl = s.labels.some(l => marked.includes(l));
		const init = s.labels.includes("init") ? `<path class="g-edge" d="M ${x - rx - 18} ${y} L ${x - rx} ${y}" marker-end="url(#${arrow})"/>` : "";
		return `<g class="g-state${hl ? " g-hl" : ""}"><title>${esc(stateTitle(s, g))}</title>${init}
			<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}"/>${text(x, y, s.text.split("\n"), "g-slabel")}</g>`;
	});
	const points = g.points.map(([x, y]) => `<circle class="g-point" cx="${x}" cy="${y}" r="2.5"/>`);
	return `<svg class="reg-svg" viewBox="${-PAD} ${-8} ${w + PAD + 8} ${h + 16}" width="${w + PAD + 8}" height="${h + 16}" role="img"
		aria-label="The model with ${g.states.length} states">
		<defs><marker id="${arrow}" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
			<path d="M 0 0 L 10 5 L 0 10 z" class="g-arrowhead"/></marker></defs>
		${edges.join("")}${points.join("")}${states.join("")}</svg>`;
}

function graphNote(t, g) {
	const marked = (g["property-labels"] || {})[t.property.name] || [];
	const bits = [];
	if (marked.length) bits.push(`Highlighted: the states labelled ${marked.map(l => `<code>${esc(l)}</code>`).join(", ")}, which <code>${esc(t.property.name)}</code> uses.`);
	if (g["drawing-parameters"]) {
		const params = Object.entries(g["drawing-parameters"]).map(([k, v]) => `<code>${esc(k)}</code>=${esc(v)}`).join(", ");
		bits.push(`Visualised with ${params}: the test's instance has too many states to show, and this smaller one has the same structure.`);
	}
	bits.push(g.formalism === "ctmc" ? "Edges are labelled with rates." : NONDET_TYPES.includes(g.formalism)  // characteristics.js
		? "Edges are labelled with actions (and their rewards); a point is an action with several successors, whose edges have the probabilities."
		: "Edges are labelled with probabilities.");
	bits.push("Hover over a state for its values, labels and rewards. Values are exact.");
	return { marked, html: `<p class="sub muted reg-graph-note">${bits.join(" ")}</p>` };
}

/* The drawing of a test's model, regression/graphs/<instance>.json (export_graphs.py). Models it could not draw
 * have no such file: then the panel goes. */
async function drawGraph(t, panel) {
	const box = panel.querySelector(".reg-graph"), path = `regression/graphs/${t.instance}.json`;
	try {
		if (!(path in GRAPH_CACHE)) {
			const r = await fetch(path, { cache: "no-cache" });
			if (r.status === 404) GRAPH_CACHE[path] = null;
			else if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
			else GRAPH_CACHE[path] = await r.json();
		}
		const g = GRAPH_CACHE[path];
		if (!g) { panel.remove(); return; }
		const n = g["state-count"];
		panel.querySelector("h2").textContent = `Visualisation (${n} ${n === 1 ? "state" : "states"})`;
		const note = graphNote(t, g);
		box.innerHTML = `<div class="reg-graph-scroll">${graphSvg(g, note.marked, t.id)}</div>${note.html}`;
	} catch (err) {
		box.innerHTML = `<p class="status">Could not load the visualisation (${esc(err.message)}).</p>`;
	}
}

/* ------------------------------------------------------------ download of all tests */

const CRC_TABLE = (() => {
	const t = new Uint32Array(256);
	for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
	return t;
})();

function crc32(bytes) {
	let c = 0xFFFFFFFF;
	for (let i = 0; i < bytes.length; i++) c = CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
	return (c ^ 0xFFFFFFFF) >>> 0;
}

/* A zip file of [{name, bytes}], stored without compression (the files are small text files). */
function zipStore(files) {
	const enc = new TextEncoder(), parts = [], central = [];
	let offset = 0;
	const header = (size, fields) => { const b = new DataView(new ArrayBuffer(size)); fields.forEach(([at, v, w]) => w === 4 ? b.setUint32(at, v, true) : b.setUint16(at, v, true)); return new Uint8Array(b.buffer); };
	const date = (46 << 9) | (12 << 5) | 10, time = 0;  // 2026-12-10 00:00 (DOS format), fixed so that the same files give the same zip
	for (const f of files) {
		const name = enc.encode(f.name), crc = crc32(f.bytes), n = f.bytes.length;
		const local = header(30, [[0, 0x04034b50, 4], [4, 20], [6, 0x0800], [8, 0], [10, time], [12, date], [14, crc, 4], [18, n, 4], [22, n, 4], [26, name.length], [28, 0]]);
		parts.push(local, name, f.bytes);
		central.push(header(46, [[0, 0x02014b50, 4], [4, 20], [6, 20], [8, 0x0800], [10, 0], [12, time], [14, date], [16, crc, 4], [20, n, 4], [24, n, 4],
			[28, name.length], [30, 0], [32, 0], [34, 0], [36, 0], [38, 0, 4], [42, offset, 4]]), name);
		offset += 30 + name.length + n;
	}
	const size = central.reduce((s, b) => s + b.length, 0);
	const end = header(22, [[0, 0x06054b50, 4], [4, 0], [6, 0], [8, files.length], [10, files.length], [12, size, 4], [16, offset, 4], [20, 0]]);
	return new Blob([...parts, ...central, end], { type: "application/zip" });
}

async function downloadAll(button) {
	const label = button, text = label.textContent;
	label.textContent = "Collecting the files …";
	try {
		// tests.json, the model.json of every model a test uses, and the files that contain the tests' properties.
		const modelFiles = R.doc.tests.map(t => `${COLLECTION_PATHS[t.collection]}/${t.model}/model.json`);
		const paths = [...new Set(["regression/tests.json", ...modelFiles,
			...R.doc.tests.flatMap(t => t.files.flatMap(f => [f.path, ...(f["property-files"] || []).map(x => x.path)])).filter(Boolean)])];
		const files = await Promise.all(paths.map(async p => {
			const r = await fetch(p.split("/").map(encodeURIComponent).join("/"), { cache: "no-cache" });
			if (!r.ok) throw new Error(`${p}: HTTP ${r.status}`);
			return { name: "qvbs/" + p, bytes: new Uint8Array(await r.arrayBuffer()) };
		}));
		const url = URL.createObjectURL(zipStore(files));
		const a = Object.assign(document.createElement("a"), { href: url, download: `qvbs-regression-${R.doc["qvbs-version"]}.zip` });
		document.body.append(a);
		a.click();
		a.remove();
		setTimeout(() => URL.revokeObjectURL(url), 10000);
		label.textContent = text;
	} catch (err) {
		label.textContent = `Could not collect the files (${err.message})`;
	}
}

/* ------------------------------------------------------------ start */

/* #<test id> is the page of a test; anything else (also #run) is the list, scrolled to that element if there is one. */
function routeRegression() {
	const id = decodeURIComponent(location.hash.slice(1));
	const t = id && R.doc.tests.find(x => x.id === id);
	const onList = !!document.getElementById("reg-table");
	if (t) {
		if (onList) R.scroll = window.scrollY;
		renderTest(t);
		window.scrollTo(0, 0);
		return;
	}
	if (!onList) renderList();
	const el = id && document.getElementById(id);
	if (el) el.scrollIntoView();
	else if (!onList) window.scrollTo(0, R.scroll);
}

async function initRegression() {
	try {
		const [testsDoc, groupsDoc, version, benchmarkIds, regressionModels, presets] = await Promise.all([
			fetchJson("regression/tests.json"), fetchJson("groups.json"), loadVersion(), fetchJson("models/index.json"),
			loadCollection("regression"), fetchJson("presets.json").catch(() => null)]);
		// The benchmark models whose instances tests use (the others are not needed here).
		const own = regressionModels.map(m => m.id);
		const used = [...new Set(testsDoc.tests.filter(t => !modelOfInstance(t.instance, own))
			.map(t => modelOfInstance(t.instance, benchmarkIds)).filter(Boolean))];
		const benchmarkModels = await Promise.all(used.map(id => fetchJson(`models/${encodeURIComponent(id)}/model.json`)));
		const doc = buildRegression(testsDoc, groupsDoc, version, regressionModels, benchmarkModels);
		R.doc = doc;
		for (const m of doc.models) R.models[m.id] = m;
		// The groups and their kinds, for groupName and facetHtml of app.js (the benchmark set is not loaded here).
		S.kinds = doc.kinds;
		for (const g of doc.groups) S.groupById[g.id] = g;
		testsAsModels(doc);
		initPresets(presets);
	} catch (err) {
		regEl().innerHTML = `<p class="status">Could not load the regression tests (${esc(err.message)}). If you opened this file directly from disk, serve the folder over HTTP instead, e.g. <code>python -m http.server</code> in the repository root.</p>`;
		return;
	}
	refresh = refreshRegression;  // app.js: what applyPreset, toggleFilter and the preset dialog call after a change
	readFilters();
	S.view = "models";
	routeRegression();
	window.addEventListener("hashchange", routeRegression);
}

initRegression();
