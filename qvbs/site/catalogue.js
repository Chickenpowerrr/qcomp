/* QVBS 2: the catalogue, built in the browser from the model folders (DESIGN.md, "The model list").
 * models/index.json lists the model ids; each models/<id>/model.json describes one model, with its derived fields
 * (property shapes, file sizes) written by scripts/update_derived.py. buildCatalogue and buildRegression do what
 * build_catalogue() and build_regression() of scripts/build_catalogue.py do, so the website sees the same structure
 * a tool gets from that script's local export. Used by app.js (overview, model pages) and regression.js. */
"use strict";

const COLLECTION_PATHS = { benchmark: "models", regression: "regression/models" };

async function fetchText(path) {
	const r = await fetch(path, { cache: "no-cache" });
	if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
	return r.text();
}

/* The version of the benchmark set (the file VERSION), "unversioned" without one. */
async function loadVersion() {
	try { return (await fetchText("VERSION")).trim() || "unversioned"; } catch (e) { return "unversioned"; }
}

/* The model.json of every model in a collection's list (index.json), in list order. onProgress(done, total) is
 * called as they arrive. */
async function loadCollection(collection, onProgress) {
	const base = COLLECTION_PATHS[collection];
	const ids = await fetchJson(`${base}/index.json`);
	let done = 0;
	return Promise.all(ids.map(id => fetchJson(`${base}/${encodeURIComponent(id)}/model.json`).then(m => {
		if (onProgress) onProgress(++done, ids.length);
		return m;
	})));
}

/* As qvbs_common.expand_groups: the groups with all their ancestors, in a stable order. */
function expandGroups(ids, groupById) {
	const out = [];
	for (let g of ids) {
		while (g && !out.includes(g)) {
			out.push(g);
			g = (groupById[g] || {}).parent;
		}
	}
	return out;
}

const fileKey = f => f.file !== undefined ? f.file : f.link.url;

function catalogueFileEntry(path, f, sizes) {
	const e = {};
	if (f.file !== undefined) {
		e.path = `${path}/${f.file}`;
		if (sizes[f.file] !== undefined) e.size = sizes[f.file];
	} else {
		e.url = f.link.url;
		for (const k of ["sha256", "size"]) if (f.link[k] !== undefined) e[k] = f.link[k];
	}
	e.format = f.format;
	if (f.compression) e.compression = f.compression;
	e.requires = f.requires;
	e.properties = f.properties;
	if (f.translation) e.translation = f.translation;
	if (f["property-files"]) e["property-files"] = f["property-files"].map(pf => ({ path: `${path}/${pf.file}`, language: pf.language }));
	return e;
}

/* As qvbs_common.summarize_reference_results. validate.py allows one reference result per property; of several, the
 * best medal is kept, then the first. */
function referenceSummary(results) {
	if (!results.length) return null;
	const best = results.slice().sort((a, b) => MEDALS.indexOf(medalOfResult(a)) - MEDALS.indexOf(medalOfResult(b)))[0];
	const s = { value: best.value, medal: medalOfResult(best), method: best.method };
	if (best.tool) s.tool = best.tool.name;
	return { reference: s };
}

/* The catalogue of a collection's models (as build_catalogue.build): models (summaries) and instances. */
function buildCatalogue(groupsDoc, version, models, collection = "benchmark") {
	const groupById = {};
	for (const g of groupsDoc.groups) groupById[g.id] = g;
	const summaries = [], instances = [];
	for (const m of models) {
		const path = `${COLLECTION_PATHS[collection]}/${m.id}`;
		const groups = expandGroups(m.groups, groupById);
		const open = new Set(m.parameters.filter(p => p.kind === "open").map(p => p.name));
		const types = Object.fromEntries(m.properties.map(p => [p.name, p.type]));
		const filesByKey = Object.fromEntries(m.files.map(f => [fileKey(f), f]));
		const sizes = m["file-sizes"] || {};
		const s = { id: m.id, name: m.name, formalism: m.formalism, version: m.version, date: m.date, path };
		if (m.original) s.original = m.original.language;
		s.groups = groups;
		for (const k of ["notes", "challenge"]) if (m[k] !== undefined) s[k] = m[k];
		if (m.submitter === null) s.unclaimed = true;
		if (m["ai-assistance"]) s["ai-assistance"] = m["ai-assistance"];
		s.parameters = m.parameters;
		s.properties = m.properties;
		s.instances = m.instances.map(i => i.id);
		s["file-sizes"] = sizes;
		summaries.push(s);
		for (const inst of m.instances) {
			const ifiles = inst.files.map(k => filesByKey[k]);
			const available = [];
			for (const f of ifiles) for (const p of f.properties) if (!available.includes(p)) available.push(p);
			const props = m.properties.filter(p => available.includes(p.name)).map(p => {
				const entry = { name: p.name, type: types[p.name] };
				return Object.assign(entry, referenceSummary((inst["reference-results"] || []).filter(r => r.property === p.name)) || {});
			});
			const e = { id: inst.id, model: m.id, formalism: m.formalism, groups, parameters: inst.parameters };
			const opv = Object.fromEntries(Object.entries(inst.parameters).filter(([k]) => open.has(k)));
			if (Object.keys(opv).length) e["open-parameters"] = opv;
			e.files = ifiles.map(f => catalogueFileEntry(path, f, sizes));
			if (inst.characteristics && inst.characteristics.length) e.characteristics = inst.characteristics;
			e.properties = props;
			instances.push(e);
		}
	}
	return { "qvbs-schema": "catalogue/2", "qvbs-version": version, kinds: groupsDoc.kinds, groups: groupsDoc.groups, models: summaries, instances };
}

/* The regression tests (as build_catalogue.build_regression), from regression/tests.json, the regression models and
 * the benchmark models the tests use (full model.json files, by id). The drawing of a test's model is not looked up
 * here: the test page loads regression/graphs/<instance>.json. */
function buildRegression(testsDoc, groupsDoc, version, regressionModels, benchmarkModels) {
	const groupById = {};
	for (const g of groupsDoc.groups) groupById[g.id] = g;
	const regression = buildCatalogue(groupsDoc, version, regressionModels, "regression");
	const benchmark = buildCatalogue(groupsDoc, version, benchmarkModels, "benchmark");
	const full = {}, instances = {};
	for (const m of [...regressionModels, ...benchmarkModels]) full[m.id] = m;
	for (const [collection, cat] of [["benchmark", benchmark], ["regression", regression]]) {
		const models = Object.fromEntries(cat.models.map(m => [m.id, m]));
		for (const i of cat.instances) instances[i.id] = [collection, i, models[i.model]];
	}
	const tests = [];
	for (const t of testsDoc.tests) {
		if (!instances[t.instance]) continue;  // validate.py reports it
		const [collection, inst, model] = instances[t.instance];
		const prop = model.properties.find(p => p.name === t.property);
		const summary = inst.properties.find(p => p.name === t.property);
		if (!prop || !summary) continue;
		const e = {};
		for (const k of ["id", "name", "checks", "submitter", "ai-assistance"]) if (t[k] !== undefined) e[k] = t[k];
		e.challenges = expandGroups(t.challenges, groupById);
		const characteristic = (inst.characteristics || []).find(c => c.states !== undefined);
		Object.assign(e, { collection, model: model.id, "model-authors": full[model.id].authors, "model-submitter": full[model.id].submitter,
			instance: inst.id, formalism: inst.formalism, parameters: inst.parameters, original: model.original,
			states: characteristic ? characteristic.states : null });
		if (inst["open-parameters"]) e["open-parameters"] = inst["open-parameters"];
		e.property = {};
		for (const k of ["name", "type", "description", "shape", "objectives"]) if (prop[k] !== undefined) e.property[k] = prop[k];
		if (summary.reference) e.expected = summary.reference;
		e.files = inst.files.filter(f => f.properties.includes(t.property) && !f.translation);
		for (const k of ["pitfalls", "semantics", "origin", "added"]) if (t[k] !== undefined) e[k] = t[k];
		tests.push(e);
	}
	return {
		"qvbs-schema": "regression-catalogue/1", "qvbs-version": version,
		kinds: groupsDoc.kinds.filter(k => k.id === "challenge"),
		groups: groupsDoc.groups.filter(g => tests.some(e => e.challenges.includes(g.id))),
		tests, models: regression.models,
	};
}

/* The model of an instance id, of the given model ids: instance ids are the model id, or the model id, a dot and the
 * parameter values (validate.py checks this). The longest match wins, as model ids may contain dots. */
function modelOfInstance(iid, ids) {
	return ids.filter(m => iid === m || iid.startsWith(m + ".")).sort((a, b) => b.length - a.length)[0];
}
