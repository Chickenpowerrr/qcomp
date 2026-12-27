/* Step 1, "Files and instances", of the submission helper (submit.js; DESIGN.md "Submission helper").
 * The contributor adds files, says what the parameters mean, and gives the values of the instances. The rest follows from
 * the files: a PRISM model is converted to JANI, constants become parameters, and each instance gets the files that fit it.
 * Only files added or changed while the page is open are converted by themselves; for others, the page offers it. */
"use strict";

// ------------------------------------------------------------ what the page remembers per model, next to model.json

/* ignored: constants that are no parameters; skip: PRISM files not to convert; props: the property file chosen for a PRISM
 * file; values: what distinguishes files with the same constants; same: those that are versions of one model; hand: files
 * said to be made by hand. Kept by the server in the workspace (/api/answers). */
const memo = () => S.answers = Object.assign({ ignored: [], skip: [], props: {}, values: {}, same: [], hand: [] }, S.answers);
function remember(change) {
	change(memo());
	api("PUT", `/api/answers${mq()}`, S.answers).catch(e => { S.note = `<span class="bad">${esc(e.message)}</span>`; });
}

// ------------------------------------------------------------ files

const PRISM_MODEL = /\.(prism|pm|nm|sm)$/i, PRISM_PROPS = /\.(props|pctl|prctl|csl)$/i;
const prismFiles = () => S.files.map(f => f.name).filter(n => PRISM_MODEL.test(n));
const propsFiles = () => S.files.map(f => f.name).filter(n => PRISM_PROPS.test(n));
const stemOf = n => n.replace(/\.[^.]+$/, "");
const originalsOf = f => (f.original || {}).files || [];
const inputsOf = f => (f.conversion || {}).inputs || [];
const valuesOf = f => f["file-parameter-values"] || {};
const localFiles = () => S.model.files.filter(f => f.file);
const entryOf = name => S.model.files.find(f => f.file === name);
/* A file the helper made (Storm-conv in step 1, a UMB export in step 1 or 3): its conversion record names the helper's image. */
const helperMade = f => /qvbs-submit/.test((f.conversion || {}).environment || "");
/* What the helper read in a PRISM file; and the PRISM files of model types without a JANI type, from which UMB files are made. */
const prismInfo = file => ((S.analysis ? S.analysis.others : []).find(o => o.file === file) || {}).prism || { formalism: "", constants: [], fixed: [], order: [] };
const umbPrism = () => prismFiles().filter(n => S.info.umb.prism.includes(prismInfo(n).formalism));
const janiFrom = n => S.model.files.filter(f => f.format === "jani" && f.file && [...inputsOf(f), ...originalsOf(f)].includes(n));
const uploadedJani = () => localFiles().some(f => f.format === "jani" && !helperMade(f));

/* The property file of a PRISM model: {file} ("" for none, null if unknown), and whether there are several to choose from. */
function propsFor(n) {
	const all = propsFiles(), chosen = memo().props[n];
	if (chosen === "" || all.includes(chosen)) return { file: chosen };
	const used = janiFrom(n).filter(helperMade).flatMap(inputsOf).find(p => all.includes(p));
	const same = all.filter(p => stemOf(p) === stemOf(n)), near = all.filter(p => stemOf(n).startsWith(stemOf(p)) || stemOf(p).startsWith(stemOf(n)));
	const file = used || (same.length === 1 ? same[0] : all.length === 1 ? all[0] : near.length === 1 ? near[0] : null);
	return { file, choose: file === null && all.length > 1 };
}

const mtime = n => (S.files.find(f => f.name === n) || {}).mtime || 0;
/* Whether a file the helper made is older than what it was made from, or than a property file added since. */
function outdated(f) {
	if (!helperMade(f) || !f.file) return false;
	const prism = [...inputsOf(f), ...originalsOf(f)].find(n => PRISM_MODEL.test(n));
	return [...inputsOf(f), prism && propsFor(prism).file].some(n => n && mtime(n) > mtime(f.file));
}

/* Where a PRISM model stands: how it becomes a file that tools read. */
function prismState(n) {
	const kind = prismInfo(n).formalism;
	if (S.info.umb.prism.includes(kind)) return "umb";
	if (S.info.umb.no_jani.includes(kind)) return "unsupported";
	if (converting(n)) return "converting";
	if (S.failed[n]) return "failed";
	const made = janiFrom(n);
	if (made.some(f => helperMade(f) && (outdated(f) || misnamed(f)))) return "outdated";
	if (made.length) return "done";
	if (memo().skip.includes(n)) return "skipped";
	if (uploadedJani()) return "unmatched";
	if (clash().includes(n)) return "clash";
	const p = propsFor(n);
	return p.file !== null ? "todo" : p.choose ? "choose" : "waiting";
}

// ------------------------------------------------------------ parameters, from the constants of the files

/* The files the model starts from: the JANI files, and the PRISM files without one. Per file its open constants, the
 * constants with a literal value, and the names of all in declaration order. */
function roots() {
	const lit = list => Object.fromEntries((list || []).map(c => [c.name, c.value]));
	const jani = localFiles().filter(f => f.format === "jani" && janiOf(f.file)).map(f => {
		const j = janiOf(f.file), prism = [...inputsOf(f), ...originalsOf(f)].find(n => prismFiles().includes(n));
		return { name: f.file, entry: f, prism, open: j.constants, lit: lit(j.fixed), fixed: j.fixed, order: prism ? prismInfo(prism).order : j.order };
	});
	const prism = prismFiles().filter(n => umbPrism().includes(n) || !janiFrom(n).length && !uploadedJani() && !S.info.umb.no_jani.includes(prismInfo(n).formalism)).map(n => {
		const i = prismInfo(n);
		return { name: n, prism: n, umb: umbPrism().includes(n), open: i.constants, lit: lit(i.fixed), fixed: i.fixed, order: i.order };
	});
	return jani.concat(prism);
}
const isOpenIn = (r, name) => r.open.some(c => c.name === name);
/* The value a file has for a parameter: recorded, stated by a constant, or given to tell the files apart. */
function valueIn(r, name) {
	const stated = [valuesOf(r.entry || {})[name], r.lit[name], (memo().values[r.name] || {})[name], (memo().values[r.prism] || {})[name]].find(v => v !== undefined);
	if (stated !== undefined || r.entry || isOpenIn(r, name)) return stated;
	const made = new Set(localFiles().filter(f => originalsOf(f).includes(r.name)).map(f => valuesOf(f)[name]).filter(v => v !== undefined));
	return made.size === 1 ? [...made][0] : undefined;  // recorded with the UMB files made from it
}
/* Parameters whose value comes with a file, not those that the PRISM file of e.g. a POMDP leaves open. */
const fileParams = () => valued().filter(p => p.kind === "file" && !roots().some(r => r.umb && isOpenIn(r, p.name)));

function insertParameter(p, order) {
	const at = order.indexOf(p.name), list = S.model.parameters;
	const next = at < 0 ? -1 : list.findIndex(q => order.indexOf(q.name) > at);
	next < 0 ? list.push(p) : list.splice(next, 0, p);
}
const newParameter = (c, kind) => ({ name: c.name, kind, type: c.type === "Boolean" ? "Boolean" : "", description: "" });

const KNOWN_TYPES = new Set(["dtmc", "ctmc", "mdp", "ma", "pomdp", "pta", "tsg", "imdp", "idtmc"]);

/* Bring the parameters up to date with the constants of the files. fresh: files were added or changed. */
const damaged = () => prismFiles().some(n => !janiFrom(n).length && !KNOWN_TYPES.has(prismInfo(n).formalism));
function updateParameters(fresh, added, updated) {
	const m = S.model, rs = roots(), ignored = memo().ignored;
	for (const r of rs) for (const c of [...r.open, ...r.fixed]) S.janiTypes[c.name] = c.type;
	if (fresh && rs.length && !damaged() && !S.analysis.jani.some(j => j.error))
		for (const p of [...m.parameters]) {  // a constant that is gone, or no longer open
			const gone = p.kind !== "file" ? !rs.some(r => isOpenIn(r, p.name)) : rs.every(r => r.prism && valueIn(r, p.name) === undefined && !isOpenIn(r, p.name))
				&& !localFiles().some(f => !helperMade(f) && valuesOf(f)[p.name] !== undefined);
			if (!gone || !p.name || S.kept.has(`${S.folder}|${p.name}`)) continue;
			if ((p.type || p.description) && !confirm(`${p.name} is no longer a constant to set in the files. Remove this parameter, with its type, description and values?`)) { S.kept.add(`${S.folder}|${p.name}`); continue; }
			m.parameters.splice(m.parameters.indexOf(p), 1);
			for (const x of m.instances) delete (x.parameters || {})[p.name];
			for (const f of m.files) delete valuesOf(f)[p.name];
			updated.push(`parameter ${p.name} removed: no longer an open constant`);
		}
	for (const r of rs) for (const c of r.open) {
		const p = m.parameters.find(q => q.name === c.name);
		if (!p) { insertParameter(newParameter(c, r.umb ? "file" : "open"), r.order); added.push(`parameter ${c.name}`); }
		else if (!r.umb && !janiKinds().includes(p.kind)) { p.kind = "open"; updated.push(`kind of ${p.name}`); }
	}
	if (fresh && rs.length > 1) for (const c of rs[0].fixed)
		if (rs.every(r => r.lit[c.name] !== undefined) && new Set(rs.map(r => r.lit[c.name])).size > 1 && !ignored.includes(c.name) && !m.parameters.some(p => p.name === c.name)) {
			insertParameter(newParameter(c, "file"), rs[0].order);
			added.push(`parameter ${c.name} (${rs.map(r => r.lit[c.name]).join(", ")}, one value per file)`);
		}
	updateFileValues();
}

/* The values of each file: those its constants state, and for a UMB file those in its name. */
function updateFileValues() {
	const params = valued(), rs = roots();
	for (const r of rs.filter(r => r.entry)) for (const p of params) {
		const v = r.lit[p.name] ?? (valuesOf(r.entry)[p.name] === undefined ? valueIn(r, p.name) : undefined);
		if (v !== undefined) (r.entry["file-parameter-values"] = valuesOf(r.entry))[p.name] = v;
		else if (isOpenIn(r, p.name)) delete valuesOf(r.entry)[p.name];
	}
	for (const f of localFiles().filter(f => f.format === "umb" && !helperMade(f) && params.length && params.some(p => valuesOf(f)[p.name] === undefined))) {
		const vals = valuesFromName(f.file, params), from = valuesOf(entryOf(f["derived-from"]) || {});
		if (vals && Object.entries(from).every(([k, v]) => vals[k] === v)) f["file-parameter-values"] = Object.assign(vals, valuesOf(f));
	}
}
/* The parameters whose value in this file is not known: to be given in its details. */
function missingValues(f) {
	if (f.format === "umb") return valued().filter(p => valuesOf(f)[p.name] === undefined);
	const r = roots().find(x => x.entry === f);
	return r ? fileParams().filter(p => valueIn(r, p.name) === undefined && !isOpenIn(r, p.name)) : [];
}

/* The values in a file name <id>.<value>-<value>-….<ext>. */
function nameValues(f) {
	const stem = f.file.replace(/\.gz$/, "").replace(/(\.dc)?\.[^.]+$/, ""), id = S.model.id + ".";
	const rest = stem.startsWith(id) ? stem.slice(id.length) : (/\.(\d[\w.+]*(?:-\w[\w.+]*)*)$/.exec(stem) || [])[1] || "";
	return rest.split("-").filter(Boolean).map(parseValue);
}
/* Added files whose names have more values than there are parameters for them: [{file, values}], all with as many. */
function unnamedValues() {
	if (memo().ignored.includes("*names")) return [];
	const own = localFiles().filter(f => !helperMade(f)), jani = own.filter(f => f.format === "jani" && janiOf(f.file));
	const list = (jani.length ? jani : roots().length || valued().length ? [] : own.filter(f => f.format === "umb")).map(f => {
		const values = nameValues(f);
		for (const p of fileParams()) { const at = values.indexOf(valuesOf(f)[p.name]); if (at >= 0) values.splice(at, 1); }
		return { file: f, values };
	}).filter(x => x.values.length);
	return list.filter(x => x.values.length === list[0].values.length);
}

/* Name the values in the file names: file parameters, in the order of the names, before the open ones. */
function nameValuesAs(names) {
	const list = unnamedValues(), params = S.model.parameters;
	for (const x of list) x.file["file-parameter-values"] = Object.assign({}, valuesOf(x.file), Object.fromEntries(names.map((n, k) => [n, x.values[k]])));
	for (const n of names) if (!params.some(p => p.name === n)) params.push({ name: n, kind: "file", type: "", description: "" });
	const first = list[0].file, order = nameValues(first).map(v => fileParams().find(p => valuesOf(first)[p.name] === v)).filter(Boolean);
	const front = [...new Set([...fileParams().filter(p => !names.includes(p.name) && !order.includes(p)), ...order, ...fileParams()])];
	S.model.parameters = [...front, ...params.filter(p => !front.includes(p))];
	updateFileValues();
	updateInstances(localFiles().map(f => f.file));
}

/* Files that no parameter tells apart: [names], or []. */
function clash() {
	if (unnamedValues().length) return [];
	const byKey = new Map(), same = memo().same;
	for (const r of roots()) {
		const key = JSON.stringify(fileParams().map(p => valueIn(r, p.name)));
		byKey.set(key, (byKey.get(key) || []).concat(r.prism || r.name));
	}
	return [...byKey.values()].map(l => [...new Set(l)]).find(l => l.length > 1 && !l.every(n => same.includes(n))) || [];
}

/* Constants with the same literal value in every file, or that differ but are no parameter: perhaps parameters. */
function fixedConstants() {
	const rs = roots();
	return rs.length ? rs[0].fixed.filter(c => rs.every(r => r.lit[c.name] !== undefined) && !S.model.parameters.some(p => p.name === c.name))
		.map(c => ({ name: c.name, values: [...new Set(rs.map(r => r.lit[c.name]))] })) : [];
}
function makeParameter(name) {
	const r = roots()[0], c = r.fixed.find(x => x.name === name), linked = S.model.instances.flatMap(i => i.files || []);
	remember(m => { m.ignored = m.ignored.filter(n => n !== name); });
	insertParameter(newParameter(c, "file"), r.order);
	updateFileValues();
	S.rootValues = rootValues();
	return dropStale().then(() => { updateInstances(roots().map(x => x.name)); return dropUnused(linked); });
}

// ------------------------------------------------------------ instances

/* The values files have for a file parameter: what an instance can choose from. */
const valueOptions = p => [...new Set([...roots().map(r => valueIn(r, p.name)), ...localFiles().filter(f => f.format === "umb" && !helperMade(f)).map(f => valuesOf(f)[p.name])])]
	.filter(v => v !== undefined).sort((a, b) => a < b ? -1 : 1);
const sameValues = (a, b) => { const ka = Object.keys(a), kb = Object.keys(b); return ka.length === kb.length && ka.every(k => a[k] === b[k]); };
/* Whether an instance has a right value for every parameter. */
const complete = inst => valued().every(p => !valueProblem(p, inst.parameters[p.name]));
const newInstance = (parameters = {}) => ({ id: "", parameters, files: [] });

/* Give each instance the files that fit its values (and keep those chosen before that do not contradict them), and its id. */
function linkFiles() {
	const agrees = (f, inst) => Object.entries(valuesOf(f)).every(([k, v]) => inst.parameters[k] === v);
	for (const inst of S.model.instances) {
		inst.parameters = inst.parameters || {};
		const kept = (inst.files || []).filter(n => !entryOf(n) || agrees(entryOf(n), inst));
		const fit = localFiles().filter(f => agrees(f, inst) && !missingValues(f).length).map(f => f.file);
		inst.files = [...new Set([...kept, ...fit])];
		inst.id = autoInstanceId(inst);
	}
}

/* After the files changed: instances for new files (names), values that follow from the files, and the links. */
function updateInstances(fresh) {
	const m = S.model, all = valued(), choices = fileParams(), added = [];
	const known = new Set(all.map(p => p.name));
	for (const inst of m.instances) for (const k of known) if (inst.parameters[k] === undefined) {  // a parameter that was found since
		const vals = new Set((inst.files || []).map(n => valuesOf(entryOf(n) || {})[k]).filter(v => v !== undefined));
		if (vals.size === 1) inst.parameters[k] = [...vals][0];
	}
	const seeds = localFiles().filter(f => f.format === "umb" && !helperMade(f) && fresh.includes(f.file) && all.length && !missingValues(f).length).map(f => Object.assign({}, valuesOf(f)));
	const fits = (vals, inst) => Object.entries(vals).every(([k, v]) => inst[k] === v);
	for (const r of roots().filter(r => choices.length && (fresh.includes(r.name) || fresh.includes(r.prism)))) {
		const vals = Object.fromEntries(choices.map(p => [p.name, valueIn(r, p.name)]).filter(([, v]) => v !== undefined));
		if (Object.keys(vals).length === choices.length && !seeds.some(s => fits(vals, s))) seeds.push(vals);
	}
	const hasResults = i => (i["reference-results"] || []).length > 0 || (i.characteristics || []).length > 0;
	const todo = seeds.filter(s => {
		if (m.instances.some(i => fits(s, i.parameters))) return false;
		// an instance from before one of these parameters was there takes the values of a file that has no instance yet
		const old = m.instances.find(i => !hasResults(i) && Object.keys(i.parameters).length && Object.keys(s).some(k => i.parameters[k] === undefined) && Object.entries(s).every(([k, v]) => [undefined, v].includes(i.parameters[k])));
		if (old) Object.assign(old.parameters, s);
		return !old;
	});
	if (todo.length) m.instances = m.instances.filter(i => Object.keys(i.parameters || {}).length || hasResults(i));
	for (const vals of todo) { m.instances.push(newInstance(vals)); if (!valued().some(p => vals[p.name] === undefined)) added.push(autoInstanceId({ parameters: vals })); }
	if (!m.instances.length && (all.length || (roots().length || localFiles().length) && !unnamedValues().length && !S.analysis.jani.some(j => j.error))) m.instances.push(newInstance());
	linkFiles();
	return added;
}

/* The values of the file parameters per file the model starts from, to see that one was changed. */
const rootValues = () => Object.fromEntries(roots().map(r => [r.prism || r.name, Object.fromEntries(fileParams().map(p => [p.name, valueIn(r, p.name)]))]));
/* Files have other values than before (one, or several at once, e.g. 2 and 3 became 3 and 4): instances whose values no
 * file has any more get the new ones (with results only if agreed), the others stay. True if an instance or the values of a file changed. */
function moveInstances(updated) {
	const names = fileParams().map(p => p.name), old = S.rootValues, now = rootValues();
	if (!old || !names.length) return false;
	const key = vals => names.some(k => vals[k] === undefined) ? null : JSON.stringify(names.map(k => vals[k]));
	const before = Object.fromEntries(Object.entries(old).map(([f, v]) => [f, key(v)])), after = Object.fromEntries(Object.entries(now).map(([f, v]) => [f, key(v)]));
	const present = new Set([...Object.values(after), ...localFiles().filter(f => f.format === "umb" && !helperMade(f)).map(f => key(valuesOf(f)))]);
	const taken = new Set(S.model.instances.map(i => key(i.parameters))), targets = new Map();
	let moved = false;
	const free = k => k && !taken.has(k) && ![...targets.values()].includes(k);
	for (const inst of S.model.instances.slice()) {
		const from = key(inst.parameters);
		if (!from || present.has(from)) continue;
		if (!targets.has(from)) {
			let to = from;  // the new value of its file; if another file had that one before, the new value of that file, and so on
			for (let n = 0; to && !free(to) && n <= names.length + Object.keys(after).length; n++) to = after[Object.keys(before).find(f => before[f] === to && after[f] !== to)];
			targets.set(from, free(to) && present.has(to) ? to : Object.values(after).find(free) || null);
		}
		const to = targets.get(from);
		if (!to) continue;
		const vals = Object.fromEntries(names.map((k, n) => [k, JSON.parse(to)[n]])), text = names.filter(k => vals[k] !== inst.parameters[k]).map(k => `${k}=${vals[k]} instead of ${inst.parameters[k]}`).join(", ");
		const lost = losses(inst);
		if (lost.length && !confirm(`The files now have ${text}. Change ${inst.id} too? It has ${lost.join(", and ")}. The results are for the old value, and are removed.`)) continue;
		delete inst["reference-results"];
		delete inst.characteristics;
		Object.assign(inst.parameters, vals);
		moved = true;
		updated.push(`${inst.id}: ${text}`);
	}
	return moved || Object.keys(after).some(f => before[f] && after[f] !== before[f]);
}

/* What an instance has that is lost when its values change or it is removed. */
function losses(inst) {
	const tests = S.tests.filter(x => x.instance === inst.id).map(x => x.id);
	return [(inst["reference-results"] || []).length ? `${inst["reference-results"].length} reference result(s)` : "", (inst.characteristics || []).length ? "its characteristics" : "",
		tests.length ? `the regression test(s) ${tests.join(", ")}, which then name an instance that does not exist` : ""].filter(Boolean);
}

/* The values of an instance were edited, and the field left: results of the old values go, and so do its UMB files. */
async function commitInstance() {
	const before = S.before;
	S.before = null;
	if (!before || before.folder !== S.folder) return;
	const inst = S.model.instances[before.i];
	if (!inst || sameValues(before.inst.parameters, inst.parameters)) return;
	const lost = losses(before.inst);
	if (lost.length) {
		if (!confirm(`Change the values of ${before.inst.id}? It has ${lost.join(", and ")}. The results are for the old values, and are removed.`)) {
			S.model.instances[before.i] = before.inst;
			const el = document.activeElement, m = /^instances\.(\d+)\.parameters\.(.+)$/.exec((el.dataset || {}).path || "");
			if (m && Number(m[1]) === before.i) el.value = String(before.inst.parameters[m[2]] ?? "");  // drawing the page keeps what is typed
			linkFiles();
			save();
			return renderSoon();
		}
		delete inst["reference-results"];
		delete inst.characteristics;
	}
	save();
	if (await dropUnused(before.inst.files || [])) renderSoon();
}

/* Also without a change event, e.g. when the same text is typed again. Drawing the page may take the focus for a moment. */
document.addEventListener("focusout", e => {
	const path = (e.target.dataset || {}).path || "";
	if (S.before && /^instances\.\d+\.parameters\./.test(path)) setTimeout(() => { if (S.before && (document.activeElement.dataset || {}).path !== path) commitInstance(); }, 0);
});

/* Delete those of these files that the helper made for an instance that no longer uses them. */
async function dropUnused(names) {
	const unused = [...new Set(names)].filter(n => (entryOf(n) || {}).format === "umb" && helperMade(entryOf(n)) && !S.model.instances.some(i => (i.files || []).includes(n)));
	if (unused.length) await dropFiles(unused);
	return unused.length > 0;
}
async function dropFiles(names) {
	const q = mq("&");
	for (const n of names) {
		forgetFile(n);
		S.files = S.files.filter(f => f.name !== n);
	}
	save();
	for (const n of names) await api("DELETE", `/api/file?name=${encodeURIComponent(n)}${q}`).catch(() => {});  // e.g. deleted already
}

/* The parameters or their values changed: UMB files that the helper made for others are of no instance (their names say for
 * which values they were made), and JANI files get a name with their present values. True if files were deleted. */
async function dropStale() {
	const values = f => S.model.parameters.filter(p => p.kind !== "symbolic" && p.name).map(p => valuesOf(f)[p.name]);
	const stale = localFiles().filter(f => f.format === "umb" && helperMade(f) && (values(f).includes(undefined) || f.file.replace(/(\.dc)?\.umb$/, "") !== [S.model.id, values(f).join("-")].filter(Boolean).join("."))).map(f => f.file);
	for (const f of localFiles().filter(f => f.format === "jani" && helperMade(f))) {
		const base = [S.model.id, fileParams().map(p => valuesOf(f)[p.name]).filter(v => v !== undefined).join("-")].filter(Boolean).join(".");
		S.renames[f.file !== `${base}.jani` && !f.file.startsWith(`${base}-`) ? "add" : "delete"](`${S.folder}|${f.file}`);
	}
	if (stale.length) await dropFiles(stale);
	return stale;
}

/* The files the helper made from a file, directly or not. */
function madeFrom(name) {
	const direct = localFiles().filter(f => helperMade(f) && (inputsOf(f).includes(name) || f["derived-from"] === name)).map(f => f.file);
	return [...new Set([...direct, ...direct.flatMap(madeFrom)])];
}

// ------------------------------------------------------------ PRISM to JANI

const converting = n => S.converting && S.converting.folder === S.folder && S.converting.model === n;
/* The JANI file of a PRISM model: <id>.jani, or with the values of its file parameters <id>.<value>-….jani. */
function janiName(n, own) {
	const r = roots().find(x => x.prism === n) || { lit: {} };
	const vals = fileParams().map(p => valueIn(r, p.name)).filter(v => v !== undefined);
	const base = [S.model.id || stemOf(n), vals.join("-")].filter(Boolean).join(".");
	const taken = name => localFiles().some(f => f.file === name && f !== own) || S.files.some(f => f.name === name && !(own && own.file === name));
	return [base, `${base}-${slug(stemOf(n))}`].map(b => b + ".jani").find(x => !taken(x)) || `${base}-${slug(stemOf(n))}.jani`;
}
/* Converted before its file parameters or their values were as they are now: its name says something else. */
const misnamed = f => helperMade(f) && f.format === "jani" && !clash().some(n => inputsOf(f).includes(n))
	&& (S.renames.has(`${S.folder}|${f.file}`) || f.file === `${S.model.id}.jani` && fileParams().some(p => valuesOf(f)[p.name] !== undefined));

async function convertPrism(n, f = null) {
	const folder = S.folder, q = mq(), props = propsFor(n).file || "";
	const constants = f ? (/--constants (\S+)/.exec(f.conversion.command || "") || [])[1] || "" : "";
	const output = f && !misnamed(f) ? f.file : janiName(n, f);
	delete S.failed[n];
	S.converting = { folder, model: n, output };
	renderSoon();
	try {
		await flushSave();
		const d = await api("POST", `/api/convert${q}`, { model: n, props, constants, output, old: f && f.file !== output ? f.file : "" });
		if (d.stopped) { if (folder === S.folder) S.failed[n] = "stopped"; return; }
	} catch (e) {
		if (folder === S.folder) S.failed[n] = e.message;
		return;
	} finally { S.converting = null; }
	if (folder === S.folder) await readFiles([output]);  // it records the new file, or does so when the model is opened again
}
async function applyConversion({ file, request, result }) {
	const old = request.old && entryOf(request.old) ? request.old : "", linked = old ? madeFrom(old) : [];
	let f = entryOf(old || file) || entryOf(file);
	if (!f) S.model.files.push(f = { file, format: "jani", requires: [], properties: [] });
	f.original = { language: "PRISM", files: result.conversion.inputs.slice() };
	f.conversion = result.conversion;
	delete f["derived-from"];
	if (request.constants) f["file-parameter-values"] = Object.assign({}, valuesOf(f), parseConstants(request.constants));
	if (old) {
		f.file = file;
		S.renames.delete(`${S.folder}|${old}`);
		for (const i of S.model.instances) i.files = (i.files || []).map(n => n === old ? file : n);
		await dropFiles([...linked, old]);
	}
}

/* Convert the PRISM files that are ready for it, one after the other: after files were added or changed (S.auto). */
async function convertPending() {
	const times = {};  // each file a few times at most, e.g. if the clocks of the computer and of Docker differ
	while (S.info.convert && !S.converting && S.model && S.auto.has(S.folder)) {
		const ready = prismFiles().filter(x => ["todo", "outdated"].includes(prismState(x)) && (times[x] || 0) < 3);
		const again = x => janiFrom(x).find(f => helperMade(f) && (outdated(f) || misnamed(f))) || null, changed = x => !again(x) || outdated(again(x));
		// first those that were changed; then those that only get another name, if it is free
		const n = ready.find(changed) || ready.find(x => !janiName(x, again(x)).endsWith(`-${slug(stemOf(x))}.jani`)) || ready[0];
		if (!n) {
			S.auto.delete(S.folder);
			if (S.unsettled.size) { const folder = S.folder; await readFiles(); if (folder === S.folder && prismFiles().some(x => prismState(x) === "outdated" && !times[x])) { S.auto.add(folder); continue; } }
			break;
		}
		times[n] = (times[n] || 0) + 1;
		await convertPrism(n, again(n));
	}
	if (S.model) renderSoon();
}

// ------------------------------------------------------------ UMB files of instances

const umbSupported = () => S.info.storm && (S.info.umb.jani.includes(S.model.formalism) && localFiles().some(f => f.format === "jani") || umbPrism().length > 0);
/* What an instance's UMB file is made from: its JANI file, or the PRISM file with its values. Null if there is not one. */
function umbSourceOf(inst) {
	const jani = S.info.umb.jani.includes(S.model.formalism) ? localFiles().filter(f => f.format === "jani" && (inst.files || []).includes(f.file) && janiOf(f.file) && !janiOf(f.file).problems.length) : [];
	if (jani.length) {
		const prism = [...inputsOf(jani[0]), ...originalsOf(jani[0])].find(n => PRISM_MODEL.test(n)), props = originalsOf(jani[0]).filter(n => propsFiles().includes(n));
		return { file: jani[0].file, constants: janiOf(jani[0].file).constants, fixed: valuesOf(jani[0]), props: prism ? propsFor(prism).file || "" : props[0] || (propsFiles().length === 1 ? propsFiles()[0] : "") };
	}
	const prism = roots().filter(r => r.umb && prismInfo(r.name).formalism === S.model.formalism && fileParams().every(p => valueIn(r, p.name) === inst.parameters[p.name]));
	if (prism.length !== 1) return null;
	const r = prism[0];
	return { file: r.name, prism: true, constants: r.open, fixed: Object.fromEntries(fileParams().map(p => [p.name, valueIn(r, p.name)])), props: propsFor(r.name).file || "" };
}
const umbOf = inst => (inst.files || []).map(entryOf).find(f => f && f.format === "umb");
const needsUmb = inst => complete(inst) && !duplicate(inst) && !!umbSourceOf(inst) && (!umbOf(inst) || outdated(umbOf(inst)));
const duplicate = inst => S.model.instances.find(i => i !== inst && complete(i) && sameValues(i.parameters, inst.parameters));

/* Why the helper makes no UMB files of this model type. */
function noUmb() {
	const t = S.model.formalism;
	return t === "pta" ? "For a PTA, step 3 makes the UMB files, of its digital-clocks translation, if the Modest Toolset is there."
		: ["pdtmc", "pmdp"].includes(t) ? "Storm has no UMB export for parametric models."
		: `Storm has no UMB export for ${esc(t)}${S.info.umb.prism.includes(t) ? " from JANI: add the PRISM file" : ""}. You can add UMB files made with another tool.`;
}

const parseConstants = text => Object.fromEntries((text || "").split(",").filter(Boolean).map(kv => kv.split("=")).map(([k, v]) => [k.trim(), parseValue(v || "")]));
const constantString = vals => Object.entries(vals).map(([k, v]) => `${k}=${v}`).join(",");

/* Record a UMB file that was exported: what it was made from, its values, and the properties checked on it. */
function applyUmb({ file: output, request, result: d }) {
	const vals = request.values || {}, prism = PRISM_MODEL.test(request.source);
	let f = entryOf(output);
	if (!f) S.model.files.push(f = { file: output, format: "umb", requires: ["umb"], properties: [] });
	if (prism) {
		delete f["derived-from"];
		f.original = { language: S.model.formalism === "tsg" ? "PRISM-games" : "PRISM", files: [request.source].concat(d["property-file"] || []) };
		const described = descriptions();
		for (const name of d.properties) if (!S.model.properties.some(p => p.name === name)) S.model.properties.push({ name, type: "", description: described[name] || "" });
	} else f["derived-from"] = request.source;
	if (Object.keys(vals).length) f["file-parameter-values"] = vals; else delete f["file-parameter-values"];
	f.conversion = d.conversion;
	f.properties = d.properties;
	if (d["property-file"]) f["property-files"] = [{ file: d["property-file"], language: "prism" }]; else delete f["property-files"];
}

/* Stop the conversion or export that makes this file; nothing is kept of it. */
const stopMaking = (folder, output) => api("POST", `/api/make/stop?model=${encodeURIComponent(folder)}`, { output }).then(() => { if (folder === S.folder && !S.makingUmb && !S.converting) return refreshFiles(true); })
	.catch(e => { S.note = `<span class="bad">${esc(e.message)}</span>`; renderSoon(); });
function stopUmbs() {
	S.umbTodo = new Set([S.makingUmb]);  // the others are not started
	renderSoon();
	return stopMaking(S.umbFolder, S.makingUmb);
}

/* Make the UMB files of these instances, named after them. One that fails does not stop the others. */
async function makeUmbs(instances) {
	if (S.makingUmb) return;
	const folder = S.folder, q = mq(), notes = new Set();
	const jobs = instances.map(inst => {
		const src = umbSourceOf(inst), open = Object.fromEntries(src.constants.map(c => [c.name, inst.parameters[c.name]]));
		return { src, open, vals: Object.assign({}, src.fixed, open), output: autoInstanceId(inst) + ".umb" };
	});
	const there = jobs.map(j => j.output).filter(n => S.files.some(f => f.name === n) && !(entryOf(n) && helperMade(entryOf(n))));
	if (there.length && !confirm(`${there.join(", ")}: added by you. Replace with a new export?`)) return;
	S.makingUmb = jobs[0].output;
	S.umbStart = Date.now();
	S.umbFolder = folder;
	S.umbTodo = new Set(jobs.map(j => j.output));
	try {
		await flushSave();
		for (const j of jobs) {
			if (!S.umbTodo.has(j.output)) continue;  // "Stop all"
			S.makingUmb = j.output;
			S.umbStart = Date.now();
			delete S.umbErrors[j.output];
			renderSoon();
			try {
				const d = await api("POST", `/api/umb${q}`, { source: j.src.file, constants: constantString(j.open), output: j.output, props: j.src.props, values: j.vals });
				if (folder !== S.folder) return;  // recorded when the model is opened again
				if (d.stopped) { S.umbTodo.delete(j.output); continue; }
				S.knownFiles.add(j.output);
				await readFiles();
				if (d["labels-note"]) notes.add(esc(`${j.output}: ${d["labels-note"]}`));
				else if (d["props-note"] && !d.properties.length) notes.add(esc(d["props-note"]));
				await dropUnused([j.output]);  // its values were changed meanwhile
			} catch (e) {
				if (folder !== S.folder) return;
				S.umbErrors[j.output] = e.message;
			}
			S.umbTodo.delete(j.output);
		}
		if (notes.size) S.note = [...notes].join("; ") + ".";
	} finally {
		S.makingUmb = "";
		S.umbTodo = new Set();
		renderSoon();
	}
}

// ------------------------------------------------------------ reading the files

const descriptions = () => Object.assign({}, ...S.analysis.others.map(o => o.descriptions || {}));  // comments above the properties of PRISM property files

const ownWork = n => S.makingUmb === n || !!S.converting;
/* Read the files (/api/analyse): add what is new to model.json, and bring what the files determine up to date. changed:
 * the files that were added or changed since the last time (or null: when a model is opened; then nothing is guessed). */
async function readFiles(changed = null) {
	if (S.folder === null || !S.model) return;
	const folder = S.folder;
	let a = await api("POST", `/api/analyse${mq()}`);
	if (folder !== S.folder) return;
	S.analysis = a;
	S.files = a.files;
	const m = S.model, before = JSON.stringify(m), added = [], updated = [];
	const created = S.knownFiles;  // null for a model that is opened
	const fresh = new Set([...(changed || []), ...S.files.map(f => f.name).filter(n => created && !created.has(n))]);
	S.knownFiles = new Set(S.files.map(f => f.name));
	for (const x of a.made.filter(x => JSON.stringify((entryOf(x.file) || {}).conversion) !== JSON.stringify(x.result.conversion))) {
		if (x.request.source) applyUmb(x); else { await applyConversion(x); fresh.add(x.file); }
		if (folder !== S.folder) return;
	}
	if (a.jani.concat(a.umb).some(x => !S.files.some(f => f.name === x.file))) {  // a JANI file got another name
		a = await api("POST", `/api/analyse${mq()}`);
		if (folder !== S.folder) return;
		S.analysis = a;
		S.files = a.files;
	}
	S.making = a.making;
	if (S.making.some(n => !ownWork(n))) setTimeout(() => { if (folder === S.folder) refreshFiles(true); }, 2000);  // started before the page was reloaded
	const described = descriptions();
	for (const q of m.properties) if (!q.description && described[q.name]) { q.description = described[q.name]; updated.push(`description of ${q.name}`); }
	const allowed = allowedFormalisms();
	if (allowed.length && !allowed.includes(m.formalism)) {
		(m.formalism ? updated : added).push(`model type ${allowed[0]}`);
		m.formalism = allowed[0];
	}
	for (const j of a.jani.filter(j => !j.error)) {
		let f = entryOf(j.file);
		if (!f) {
			m.files.push(f = { file: j.file, format: "jani", requires: [], properties: [] });
			added.push(j.file);
		}
		f.requires = j.requires;
		f.properties = j.properties.map(p => p.name);
		if (!originalsOf(f).length && !helperMade(f)) {
			const origs = a.others.filter(o => o["originals-of"].includes(j.file) && (fresh.has(o.file) || fresh.has(j.file)));
			if (origs.length) f.original = { language: (f.original || {}).language || (origs.find(o => o.language) || {}).language || "", files: origs.map(o => o.file) };
		}
		for (const p of j.properties) {
			const q = m.properties.find(x => x.name === p.name);
			if (q) {
				if (p.types.length && !p.types.includes(q.type)) { q.type = p.type; updated.push(`type of ${p.name}`); }
				continue;
			}
			const prop = { name: p.name, type: p.type || "", description: p.description || described[p.name] || "" };
			if (p.objectives && p.objectives.length) prop.objectives = p.objectives.map((o, k) => Object.assign({ description: `objective ${k + 1}` }, o));
			m.properties.push(prop);
			added.push(`property ${p.name}`);
		}
	}
	for (const u of a.umb) {
		if (entryOf(u.file)) continue;
		const f = { file: u.file, format: "umb", requires: ["umb"], properties: [] };
		if (u["derived-from"]) f["derived-from"] = u["derived-from"];
		m.files.push(f);
		added.push(u.file);
	}
	const names = () => valued().map(p => p.name).join(), old = names();
	updateParameters(fresh.size > 0, added, updated);
	if (S.auto.has(folder) && S.info.convert && prismFiles().some(n => prismState(n) === "todo" || janiFrom(n).some(f => helperMade(f) && outdated(f)))) {
		for (const n of fresh) S.unsettled.add(n);  // the values are known when all files are converted
		if (JSON.stringify(m) !== before) save();
		S.news.push(...added.map(x => `+${x}`), ...updated);
		return;
	}
	for (const n of S.unsettled) fresh.add(n);
	S.unsettled.clear();
	const linked = m.instances.flatMap(i => i.files || []), moved = fresh.size ? moveInstances(updated) : false;
	S.rootValues = rootValues();
	if (names() !== old || moved) {
		const stale = await dropStale();
		if (stale.length) updated.push(`removed ${stale.join(", ")}, made for the old values`);
	}
	for (const id of updateInstances([...fresh])) added.push(`instance ${id}`);
	if (moved) await dropUnused(linked);
	if (JSON.stringify(m) !== before) save();
	S.news.push(...added.map(x => `+${x}`), ...updated);
}

/* Files were added or changed: read them, and convert what can be converted. */
async function filesChanged(changed, note = "") {
	S.news = [];
	const had = S.model.instances.some(i => (i["reference-results"] || []).length || (i.characteristics || []).length);
	const replaced = changed.filter(n => S.knownFiles && S.knownFiles.has(n));
	for (const n of replaced) {
		delete S.failed[n];
		const f = entryOf(n);
		if (f && helperMade(f) && !S.making.includes(n)) { delete f.conversion; delete f["property-files"]; f.properties = []; }  // now the contributor's own file: how it was made is theirs to say
	}
	if (changed.some(n => PRISM_PROPS.test(n))) remember(m => { for (const [k, v] of Object.entries(m.props)) if (v === "") delete m.props[k]; });
	S.auto.add(S.folder);
	const folder = S.folder;
	await readFiles(changed);
	S.note = note;
	renderSoon();
	await convertPending();
	if (folder !== S.folder) return;
	const added = [...new Set(S.news.filter(x => x[0] === "+").map(x => x.slice(1)))], updated = [...new Set(S.news.filter(x => x[0] !== "+"))];
	S.news = [];
	S.note = [note, added.length ? `Added: ${esc(added.join(", "))}.` : "", updated.length ? `Updated: ${esc(updated.join(", "))}.` : "",
		had && replaced.some(n => !PRISM_PROPS.test(n)) ? "The characteristics and reference results are of the old version: compute them again." : ""].filter(Boolean).join(" ");
	renderSoon();
}

async function upload(files) {
	const changed = [], errors = [], folder = S.folder;
	for (const f of files) {
		try {
			const d = await api("POST", `/api/upload?name=${encodeURIComponent(f.name)}${mq("&")}`, f, true);
			if (folder !== S.folder) return;
			S.files = d.files;
			if (!d.same) changed.push(f.name);
		} catch (e) { errors.push(`${esc(f.name)}: ${esc(e.message)}`); }
	}
	const note = errors.length ? `<span class="bad">${errors.join("; ")}</span>` : changed.length ? "" : "These files are here already, with the same content.";
	return filesChanged(changed, note).catch(e => { S.note = `<span class="bad">${esc(e.message)}</span>`; render(); });
}

/* Look again at the model folder: files may have been copied into it, or edited, outside the helper. */
async function refreshFiles(always = false) {
	if (S.folder === null || !S.model || S.converting || S.makingUmb || S.job && S.job.running) return;
	try {
		const d = await api("GET", `/api/draft${mq()}`), old = new Map(S.files.map(f => [f.name, f.mtime]));
		if (S.converting || S.makingUmb || JSON.stringify(d.files) === JSON.stringify(S.files) && !always) return;
		S.files = d.files;
		await filesChanged(d.files.filter(f => !f.name.startsWith("results/") && old.get(f.name) !== f.mtime).map(f => f.name));
	} catch (e) { /* keep the old list */ }
}

// ------------------------------------------------------------ the page

let pointerDown = false;
document.addEventListener("pointerdown", () => { pointerDown = true; }, true);
for (const ev of ["pointerup", "pointercancel"]) document.addEventListener(ev, () => { pointerDown = false; }, true);
/* Redraw step 1 after work in the background, but not between the press and release of a click, which would be lost. */
function renderSoon() {
	if (S.step !== "files") return renderNav();
	if (!pointerDown) return render();
	document.addEventListener("pointerup", () => setTimeout(renderSoon, 0), { once: true, capture: true });
}

/* Files that QVBS cannot take (numbers without an exact value, exact_numbers.py), right below the files: nothing on the
 * rest of the page can mend it. */
const UNUSABLE = /^model\.json: the file (\S+) cannot be used: (.*)$/s;
function unusableHtml() {
	const found = problemsOf("files").map(e => UNUSABLE.exec(e)).filter(Boolean);
	return found.map(m => `<p class="note warn"><strong class="bad">${esc(m[1])} cannot be used.</strong> ${esc(m[2])}.</p>`).join("");
}

function filesView() {
	const warn = S.info.folder_warning ? `<p class="note warn">${esc(S.info.folder_warning)}</p>` : "";
	return `<h1>Files and instances</h1>${warn}
		<h2>Files</h2>
		<p class="help">A PRISM model with its property file is enough. You can also add JANI or UMB files, with the files they were made from.</p>
		<div class="dropzone" id="dropzone"><input type="file" id="upload" multiple><label for="upload">Choose files</label> or drop them here.</div>
		${S.files.length ? fileTable() : ""}
		<div id="unusable">${unusableHtml()}</div>
		${S.files.length ? parametersHtml() + instancesHtml() + propertiesHtml() : ""}`;
}

/* How a PRISM model becomes a file that tools read, and what is needed for it. */
function prismStatus(n) {
	const state = prismState(n), p = propsFor(n);
	const convert = label => S.info.convert ? `<button type="button" class="secondary small" data-convert="${esc(n)}"${S.converting ? " disabled" : ""}>${label}</button>`
		: `Convert it with <code>storm-conv --prism ${esc(n)}${p.file ? ` --prop ${esc(p.file)}` : ""} --tojani ${esc(janiName(n))}</code> and add the JANI file.`;
	const choose = `<select class="inline" data-props-for="${esc(n)}" aria-label="Property file of ${esc(n)}"><option value="*" selected disabled>choose its property file</option>${propsFiles().map(x => `<option>${esc(x)}</option>`).join("")}<option value="">none</option></select>`;
	return { umb: `PRISM model (${esc(prismInfo(n).formalism)})${p.choose ? ` ${choose}` : p.file === null ? ` <span class="badge">add its property file</span>` : ""}`,
		unsupported: `<span class="bad">Neither JANI nor Storm's UMB export has this model type (${esc(prismInfo(n).formalism)}): add a file made with another tool.</span>`,
		converting: `Converting to JANI… <button type="button" class="linkbutton" data-stop-making="${esc((S.converting || {}).output)}" aria-label="Stop converting ${esc(n)}">Stop</button>`, failed: `<span class="bad">Not converted: ${esc(S.failed[n])}</span> ${convert("Try again")}`,
		outdated: `Changed since it was converted. ${convert("Convert again")}`, done: "PRISM model", skipped: `PRISM model, not used. ${convert("Convert to JANI")}`,
		unmatched: `Not used yet. ${originalSelect(n)} or ${convert("Convert to JANI")}`, clash: `Waiting for your answer under Parameters.`,
		todo: `PRISM model. ${convert("Convert to JANI")}`, choose: `PRISM model. ${choose}`,
		waiting: S.info.convert ? `Waiting for its property file. ${convert("Convert without")}` : convert("") }[state];
}
/* An original file that no JANI or UMB file names: whose original is it? */
const originalSelect = n => `<select class="inline" data-original-of="${esc(n)}" aria-label="Model file made from ${esc(n)}"><option value="" selected>original of…</option>${localFiles().filter(f => !helperMade(f)).map(f => `<option>${esc(f.file)}</option>`).join("")}</select>`;

/* The files as a tree: a file made from another one is shown below it. */
function fileTable() {
	const errors = Object.fromEntries((S.analysis ? S.analysis.jani : []).filter(j => j.error).map(j => [j.file, j.error]));
	const names = S.files.map(f => f.name).filter(n => !n.startsWith("results/")), runs = S.files.filter(f => f.name.startsWith("results/"));
	const parent = n => {
		const f = entryOf(n), from = f ? [f["derived-from"], ...inputsOf(f).filter(x => !PRISM_PROPS.test(x)), ...originalsOf(f).filter(x => !PRISM_PROPS.test(x))]
			: PRISM_PROPS.test(n) ? [usedBy(n).length === 1 ? usedBy(n)[0] : null, usedBy(n).length ? null : localFiles().filter(g => originalsOf(g).includes(n)).flatMap(originalsOf).find(x => x !== n && !PRISM_PROPS.test(x))] : [];
		return from.find(x => x && x !== n && names.includes(x)) || null;
	};
	const usedBy = n => prismFiles().filter(p => propsFor(p).file === n);
	const size = n => fmtSize((S.files.find(f => f.name === n) || {}).size);
	const remove = n => `<button type="button" class="linkbutton" data-delete-file="${esc(n)}" aria-label="Remove ${esc(n)}">Remove</button>`;
	const role = n => {
		const f = entryOf(n);
		if (errors[n]) return `<span class="bad">Not read: ${esc(errors[n])}. Fix the file and add it again.</span>`;
		if (f) return (f.format === "jani" ? "JANI" : f.format === "umb" ? "UMB" : esc(f.format)) + (helperMade(f) ? ", made by the helper" : "") + (outdated(f) && f.format === "umb" ? ` <span class="badge">outdated</span>` : "");
		if (PRISM_MODEL.test(n)) return prismStatus(n);
		if (usedBy(n).length > 1) return `Property file of ${usedBy(n).map(esc).join(", ")}`;
		if (localFiles().some(g => originalsOf(g).includes(n))) return PRISM_PROPS.test(n) ? "Property file" : "Original";
		return PRISM_PROPS.test(n) ? parent(n) || usedBy(n).length ? "Property file" : `Property file, not used${localFiles().some(g => !helperMade(g)) ? `: ${originalSelect(n)}` : ""}` : localFiles().some(g => !helperMade(g)) ? `Not used yet. ${originalSelect(n)}` : "Not used: add the JANI or UMB file made from it";
	};
	const rows = (n, depth) => {
		const f = entryOf(n), i = S.model.files.indexOf(f), below = names.filter(x => parent(x) === n);
		const many = below.filter(x => entryOf(x) && entryOf(x).format === "umb" && helperMade(entryOf(x)));
		return `<tr><td class="mono"${depth ? ` style="padding-left:${8 + 20 * depth}px"` : ""}>${depth ? `<span class="muted" aria-hidden="true">↳ </span>` : ""}${esc(n)}</td><td class="num">${size(n)}</td><td>${role(n)}</td><td>${remove(n)}</td></tr>
			${f ? `<tr class="subrow"><td colspan="4" style="padding-left:${8 + 20 * depth}px">${fileCard(f, i)}</td></tr>` : ""}${below.filter(x => !many.includes(x)).map(x => rows(x, depth + 1)).join("")}
			${many.length ? `<tr><td colspan="4" style="padding-left:${28 + 20 * depth}px">${umbGroup(n, many, size, remove)}</td></tr>` : ""}`;
	};
	const links = S.model.files.map((f, i) => f.file ? "" : `<tr><td class="mono">${esc((f.link || {}).url)}</td><td></td><td>Link</td><td><button type="button" class="linkbutton" data-remove="files.${i}">Remove</button></td></tr>
		<tr class="subrow"><td colspan="4">${fileCard(f, i)}</td></tr>`).join("");
	return `<table class="submit-table files"><thead><tr><th>File</th><th class="num">Size</th><th>What it is</th><th></th></tr></thead><tbody>${names.filter(n => !parent(n)).map(n => rows(n, 0)).join("")}${links}
		${runs.length ? `<tr><td colspan="3" class="muted">${runs.length} log(s) of reference runs, in results/</td><td></td></tr>` : ""}</tbody></table>`;
}

/* A card that is folded unless opened by hand, or open (what needs an answer). */
const card = (key, open, summary, body) => `<details class="filedetails" data-card="${esc(key)}"${S.openCards[key] ?? open ? " open" : ""}><summary>${summary}</summary><div>${body}</div></details>`;
const umbGroup = (n, list, size, remove) => card(`umb:${n}`, false, `${list.length} UMB file${list.length === 1 ? "" : "s"} of the instances, made by the helper${list.some(x => outdated(entryOf(x))) ? ` <span class="badge">outdated</span>` : ""}`,
	`<table class="submit-table">${list.map(x => `<tr><td class="mono">${esc(x)}</td><td class="num">${size(x)}</td><td>${card(x, false, "How it was made", madeByHelper(entryOf(x)))}</td><td>${remove(x)}</td></tr>`).join("")}</table>`);

/* How a file the helper made was made: its conversion record, as the website shows it. */
function madeByHelper(f) {
	const c = f.conversion, row = (k, v) => v ? `<tr><th>${k}</th><td>${v}</td></tr>` : "";
	return `<table class="submit-table record"><tbody>${row("Tool", esc([c.tool, c.version].filter(Boolean).join(" ")))}${row("Command", `<code>${esc(c.command)}</code>`)}${row("Environment", esc(c.environment))}
		${row("Check", c.check ? `<code>${esc(c.check)}</code>` : "")}${row("Note", esc(c.note || ""))}${row("Properties", codeList(f.properties))}</tbody></table>`;
}

/* Whether the contributor still has to say how a file was made from its original files. */
const unanswered = f => !helperMade(f) && !f.conversion && !S.withTool.has(f.file) && !memo().hand.includes(f.file) && (originalsOf(f).length > 0 || !!f["derived-from"]);

function fileCard(f, i) {
	const own = f.file || (f.link || {}).url, jani = janiOf(f.file), problems = (jani || {}).problems || [], noProps = jani && !(f.properties || []).length;
	const trouble = (problems.length ? `<div class="note warn">Not standard JANI, so tools may not read this file: <ul>${problems.map(p => `<li>${esc(p)}</li>`).join("")}</ul>Fix the file, or the tool that made it.</div>` : "")
		+ (noProps ? `<p class="note warn">This file has no properties: nothing to check on it. ${helperMade(f) ? "Add the PRISM property file." : "Add them to the file."}</p>` : "");
	if (helperMade(f)) return trouble + card(own, false, "How it was made", madeByHelper(f));
	const others = S.files.map(x => x.name).filter(n => n !== f.file && !/^results\/|\.(jani|umb)$/.test(n)), sources = localFiles().map(g => g.file).filter(n => n !== f.file);
	const boxes = (attr, list, chosen) => list.length ? list.map(n => `<label class="check"><input type="checkbox" ${attr}="${i}" value="${esc(n)}"${(chosen || []).includes(n) ? " checked" : ""}> ${esc(n)}</label>`).join(" ") : `<span class="muted">no other files</span>`;
	const hybrid = /^prism$/i.test((f.original || {}).language || "") && ["sta", "ha", "pha", "sha"].includes((jani || {}).formalism);
	const withTool = !!f.conversion || S.withTool.has(f.file), byHand = !withTool && memo().hand.includes(f.file), ask = unanswered(f);
	const r = roots().find(x => x.entry === f), lack = missingValues(f), conv = f.conversion || {};
	const values = unnamedValues().length ? [] : (f.format === "umb" ? valued() : fileParams()).filter(p => !(r && r.lit[p.name] !== undefined));
	const alike = localFiles().filter(g => g !== f && g.format === f.format && unanswered(g));
	const first = S.model.files.find(g => g.file && unanswered(g)) === f;
	return trouble + card(own, first || lack.length > 0, `${f["derived-from"] ? "How it was made" : "Original files and how it was made"}${ask || lack.length ? ` <span class="badge">to answer</span>` : ""}`, `
		${values.length ? `<div class="row">${values.map(p => field(`files.${i}.file-parameter-values.${p.name}`, { label: `${p.name} in this file`, type: "value", invalid: valuesOf(f)[p.name] === undefined })).join("")}</div>` : ""}
		${hybrid ? `<p class="note warn">PRISM has no ${esc(jani.formalism)} models: choose <em>another language…</em> and give its name.</p>` : ""}
		${f.format === "umb" && sources.length || f["derived-from"] ? field(`files.${i}.derived-from`, { label: "Made from another model file", type: "select", options: sources }) : ""}
		${f["derived-from"] && !originalsOf(f).length ? "" : `<div class="grid2">${languageField(f, i)}
			<div class="field"><span class="label">Original files</span><div>${boxes("data-original", others, originalsOf(f))}</div></div></div>`}
		${jani ? "" : `<div class="grid2">${field(`files.${i}.requires`, { label: "Requires", type: "list", help: "What a tool must support to read the file." })}
			${field(`files.${i}.properties`, { label: "Properties", type: "list", help: "Names of the properties defined for this file; often none." })}</div>`}
		<fieldset class="choice"><legend>How was it made?</legend>
			<label><input type="radio" name="made-${i}" data-made="${i}" value="tool"${withTool ? " checked" : ""}> By a tool (record the command, so that others can make it again)</label>
			<label><input type="radio" name="made-${i}" data-made="${i}" value="hand"${byHand ? " checked" : ""}> By hand</label></fieldset>
		${withTool ? `<div class="grid2">${field(`files.${i}.conversion.tool`, { label: "Tool", placeholder: "e.g. Storm-conv" })}${field(`files.${i}.conversion.version`, { label: "Version", placeholder: "e.g. 2.0.0" })}</div>
			${field(`files.${i}.conversion.command`, { label: "Command", placeholder: "e.g. storm-conv --prism model.prism --prop model.props --tojani model.jani", help: conv.command && S.suggested[f.file] === conv.command ? "Suggested: check that it is what you ran." : "" })}
			<div class="field"><span class="label">Inputs</span><div>${boxes("data-conv-input", S.files.map(x => x.name).filter(n => n !== f.file && !n.startsWith("results/") && (entryOf(n) || {})["derived-from"] !== f.file), conv.inputs)}</div></div>
			<details class="help"><summary>Environment, check and note (optional)</summary><div>${["environment", "check", "note"].map(k => field(`files.${i}.conversion.${k}`, { label: k[0].toUpperCase() + k.slice(1), help: defs().conversion.properties[k].description })).join("")}</div></details>` : ""}
		${!ask && (withTool || byHand) && alike.length ? `<p><button type="button" class="secondary small" data-made-same="${i}">Same for ${alike.length === 1 ? esc(alike[0].file) : `the other ${alike.length} ${f.format === "umb" ? "UMB" : esc(f.format).toUpperCase()} files`}</button></p>` : ""}`);
}

/* Say how a file was made: by hand, or by a tool, with a suggested command. */
function setMade(f, how, like = null) {
	remember(m => { m.hand = m.hand.filter(n => n !== f.file).concat(how === "hand" ? f.file : []); });
	if (how === "hand") { S.withTool.delete(f.file); delete f.conversion; return; }
	S.withTool.add(f.file);
	suggestConversion(f);
	if (like && like.conversion) {
		const c = f.conversion = Object.assign({}, f.conversion, JSON.parse(JSON.stringify(like.conversion)));
		// the same command, with this file's name, originals and parameter values
		const swap = new Map([[like.file, f.file], [like["derived-from"], f["derived-from"]], ...originalsOf(like).map((n, k) => [n, originalsOf(f)[k]])].filter(([a, b]) => a && b));
		const names = text => (text || "").split(/([^\w.+-]+)/).map(w => swap.get(w) || w).join("");
		for (const k of ["command", "check"]) if (c[k]) c[k] = names(c[k]).replace(/\b([A-Za-z_]\w*)=([^\s,"']+)/g, (all, n, v) => String(valuesOf(like)[n]) === v && valuesOf(f)[n] !== undefined ? `${n}=${valuesOf(f)[n]}` : all);
		if (c.inputs) c.inputs = c.inputs.map(n => swap.get(n) || n);
	}
	S.suggested[f.file] = (f.conversion || {}).command;
}

/* Files that no parameter tells apart: ask for the parameters that do, and their value in each file. They need not be
 * constants in the files. What is typed is kept in S.sameDraft until it is used. */
function sameDraft(files) {
	const key = JSON.stringify([S.folder, files]);
	if (!S.sameDraft || S.sameDraft.key !== key) S.sameDraft = { key, files, names: [""], vals: files.map(() => [""]) };
	return S.sameDraft;
}
function sameBox(files) {
	const d = sameDraft(files), n = d.names.length;
	return `<div class="note warn" id="same-constants"><p>${files.length === 2 ? "These files" : `These ${files.length} files`} have the same parameter values. What distinguishes them? It need not be a constant in the files.</p>
		<div class="scroll-x"><table class="submit-table"><thead><tr><th>File</th>${d.names.map((x, k) => `<th><div class="namecell"><input id="sn-${k}" data-same-name="${k}" value="${esc(x)}" placeholder="parameter name" aria-label="Name of parameter ${k + 1}">${n > 1 ? ` <button type="button" class="linkbutton" data-same-remove="${k}" aria-label="Remove parameter ${k + 1}">Remove</button>` : ""}</div></th>`).join("")}</tr></thead>
		<tbody>${files.map((f, i) => `<tr><td class="mono">${esc(f)}</td>${d.names.map((x, k) => `<td><input id="sv-${i}-${k}" data-same-value="${i}.${k}" value="${esc(d.vals[i][k])}" placeholder="its value" aria-label="Value of parameter ${k + 1} in ${esc(f)}"></td>`).join("")}</tr>`).join("")}</tbody></table></div>
		<p><button type="button" class="linkbutton" data-action="same-more">+ Another parameter</button></p>
		<p><button type="button" class="secondary" data-action="name-same">${n > 1 ? "Add these parameters" : "Add this parameter"}</button> <button type="button" class="linkbutton" data-action="same-model">Nothing: they are versions of the same model</button></p></div>`;
}
document.addEventListener("input", e => {
	const d = e.target.dataset || {};
	if (d.sameName !== undefined) S.sameDraft.names[Number(d.sameName)] = e.target.value;
	if (d.sameValue !== undefined) { const [i, k] = d.sameValue.split(".").map(Number); S.sameDraft.vals[i][k] = e.target.value; }
});

function parametersHtml() {
	const params = S.model.parameters, rs = roots();
	const openIn = p => rs.find(r => isOpenIn(r, p.name));
	const how = (p, i) => openIn(p) && !openIn(p).umb ? janiKinds().length > 1 ? field(`parameters.${i}.kind`, { type: "select", options: janiKinds(), bare: true }) : "set by the tool"
		: openIn(p) ? "given per instance" : p.kind === "file" ? "fixed in each file" : field(`parameters.${i}.kind`, { type: "select", options: ["file", p.kind], bare: true });
	const row = (p, i) => `<tr><td class="mono">${p.name ? esc(p.name) : field(`parameters.${i}.name`, { bare: true, placeholder: "name (required)", invalid: true })}</td><td>${how(p, i)}</td>
		<td>${field(`parameters.${i}.type`, { bare: true, list: "parameter-types", placeholder: { integer: "e.g. positive integer", real: "e.g. probability" }[S.janiTypes[p.name]] || "e.g. positive integer" })}</td>
		<td>${field(`parameters.${i}.description`, { bare: true, placeholder: "what it means" })}</td>
		<td>${openIn(p) ? "" : `<button type="button" class="linkbutton" data-no-parameter="${i}">Not a parameter</button>`}</td></tr>`;
	const names = unnamedValues(), same = clash(), fixed = fixedConstants();
	const nameBox = names.length ? `<div class="note warn" id="name-values"><p>The file names have ${names[0].values.length === 1 ? "a value" : `${names[0].values.length} values`} that no parameter explains: ${names.slice(0, 4).map(x => `<code>${esc(x.file.file)}</code>`).join(", ")}${names.length > 4 ? ", …" : ""}. Which parameters are they?</p>
		<div class="row">${names[0].values.map((_, k) => `<div class="field"><label for="nv-${k}">${esc([...new Set(names.map(x => x.values[k]))].slice(0, 6).join(", "))}</label><input id="nv-${k}" placeholder="name, e.g. N"></div>`).join("")}</div>
		<p><button type="button" class="secondary" data-action="name-values">Use these names</button> <button type="button" class="linkbutton" data-action="no-name-values">They are not parameters</button></p></div>` : "";
	return `<h2>Parameters</h2>${nameBox}${same.length ? sameBox(same) : ""}
		${params.length ? `<p class="help">Read from the files. Say which values each one can have, in words, and what it means.</p>
			<datalist id="parameter-types">${["positive integer", "non-negative integer", "integer", "probability", "positive real", "real", "Boolean"].map(t => `<option value="${t}">`).join("")}</datalist>
			<table class="submit-table"><thead><tr><th>Name</th><th>Value</th><th>Type</th><th>Description</th><th></th></tr></thead><tbody>${params.map(row).join("")}</tbody></table>`
			: names.length || same.length ? "" : `<p class="muted">No parameters: the model has one instance.</p>`}
		${fixed.length ? card("#fixed", false, `${fixed.length} other constant${fixed.length === 1 ? "" : "s"} with a fixed value`, `<ul class="plain">${fixed.map(c => `<li><code>${esc(c.name)} = ${esc(c.values.join(" / "))}</code> <button type="button" class="linkbutton" data-make-parameter="${esc(c.name)}">Make it a parameter</button></li>`).join("")}</ul>`) : ""}`;
}

/* What is wrong with the values of an instance as a whole, or "". */
function instanceProblem(inst) {
	if (!complete(inst)) return "";
	if (duplicate(inst)) return "the same values as another instance";
	const choices = fileParams();
	const has = value => choices.every(p => value(p.name) === inst.parameters[p.name]);
	if (choices.length && !damaged() && !roots().some(r => has(n => valueIn(r, n))) && !localFiles().some(f => f.format === "umb" && !helperMade(f) && has(n => valuesOf(f)[n])))
		return `no file has ${choices.map(p => `${p.name}=${inst.parameters[p.name]}`).join(", ")}`;
	return "";
}
const instanceIdCell = inst => `<span title="${esc((inst.files || []).join(", ") || "no files yet")}">${esc(autoInstanceId(inst))}</span>${instanceProblem(inst) ? `<div class="bad">${esc(instanceProblem(inst))}</div>` : ""}`;

/* How long the export has been running; the exact numbers make it much slower than building the instance. */
function umbTime() {
	const s = Math.round((Date.now() - S.umbStart) / 1000);
	return s < 3 ? "" : `${s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`}${s >= 15 ? ". Exact numbers take long for a large instance; the file is optional." : ""}`;
}
setInterval(() => { for (const el of document.querySelectorAll(".umb-time")) el.textContent = umbTime(); }, 1000);

function umbCell(inst, i) {
	const f = umbOf(inst), output = autoInstanceId(inst) + ".umb", error = S.umbErrors[output];
	const states = f && (/(\d+) states/.exec((f.conversion || {}).note || "") || [])[1];
	if (S.makingUmb === output || S.making.includes(output)) return `<span class="muted">Making…${S.makingUmb === output ? ` <span class="umb-time">${umbTime()}</span>` : ""}</span> <button type="button" class="linkbutton" data-stop-making="${esc(output)}" aria-label="Stop making ${esc(output)}">Stop</button>`;
	if (S.umbTodo.has(output)) return `<span class="muted">Waiting…</span>`;
	const button = label => `<button type="button" class="secondary small" data-make-umb="${i}"${S.makingUmb || !needsUmb(inst) ? " disabled" : ""}${complete(inst) ? "" : ` title="Give the values first"`}>${label}</button>`;
	if (f) return `<span title="${esc(f.file)}">✓ ${states ? `${Number(states).toLocaleString("en")} states` : "added"}</span>${outdated(f) ? ` <span class="badge">outdated</span> ${umbSourceOf(inst) ? button("Make again") : ""}` : ""}`;
	return umbSupported() ? `${button(error ? "Try again" : "Make UMB file")}${error ? `<div class="bad">${esc(error)}</div>` : ""}` : `<span class="muted">none</span>`;
}

function instanceRows() {
	const choices = fileParams();
	const cell = (inst, i, p) => {
		const v = inst.parameters[p.name], path = `instances.${i}.parameters.${p.name}`, why = valueProblem(p, v), bad = why ? ` class="${v === undefined ? "" : "invalid"}" title="${esc(why)}"` : "";
		if (!choices.includes(p)) return `<td><input data-path="${esc(path)}" data-kind="value" value="${esc(v ?? "")}" size="6" aria-label="${esc(p.name)}"${bad}></td>`;
		const options = valueOptions(p);
		return `<td><select data-path="${esc(path)}" data-kind="value" aria-label="${esc(p.name)}"${bad}>${v === undefined ? `<option value="" selected>choose</option>` : options.includes(v) ? "" : `<option selected>${esc(v)}</option>`}${options.map(o => `<option${o === v ? " selected" : ""}>${esc(o)}</option>`).join("")}</select></td>`;
	};
	const umb = showUmb();
	return S.model.instances.map((inst, i) => `<tr><td class="mono" id="inst-id-${i}">${instanceIdCell(inst)}</td>${valued().map(p => cell(inst, i, p)).join("")}
		${umb ? `<td id="inst-umb-${i}">${umbCell(inst, i)}</td>` : ""}<td><button type="button" class="linkbutton" data-remove="instances.${i}">Remove</button></td></tr>`).join("");
}
const showUmb = () => umbSupported() || S.model.instances.some(umbOf);
function makeAllButton() {
	const todo = S.model.instances.filter(needsUmb).length, here = S.umbFolder === S.folder;
	if (S.makingUmb) {
		const row = here && S.umbTodo.size < 2 && S.model.instances.some(i => autoInstanceId(i) + ".umb" === S.makingUmb);  // its row has a button
		return `<button type="button" class="secondary" disabled>${here ? "Making UMB files…" : `Making UMB files of ${esc(S.umbFolder)}…`}</button>${row ? "" : ` <button type="button" class="linkbutton" data-action="stop-umbs">${S.umbTodo.size > 1 ? "Stop all" : "Stop"}</button>`}`;
	}
	return todo > 1 ? `<button type="button" class="secondary" data-action="make-umbs">Make ${todo} UMB files</button>` : "";
}
/* While values are typed: the ids, problems and UMB buttons of the rows, without redrawing the fields. */
function refreshInstanceRows() {
	S.model.instances.forEach((inst, i) => {
		for (const [id, html] of [[`inst-id-${i}`, instanceIdCell(inst)], [`inst-umb-${i}`, umbCell(inst, i)]]) { const el = document.getElementById(id); if (el) el.innerHTML = html; }
	});
	if ($("#umb-all")) $("#umb-all").innerHTML = makeAllButton();
}

function instancesHtml() {
	const params = valued(), needed = umbPrism().length > 0;
	if (!S.model.instances.length && !params.length || unnamedValues().length) return "";
	return `<h2>Instances</h2>
		<p class="help">${params.length ? "One per combination of values: a few, from small to hard. " : ""}${umbSupported() ? needed ? "Each needs a UMB file, its explicit state space, since JANI does not have this model type." : "A UMB file, the explicit state space of an instance, is optional." : S.model.formalism ? noUmb() : ""}</p>
		<table class="submit-table"><thead><tr><th>Id</th>${params.map(p => `<th>${esc(p.name)}</th>`).join("")}${showUmb() ? "<th>UMB file</th>" : ""}<th></th></tr></thead><tbody id="instance-rows">${instanceRows()}</tbody></table>
		<p>${params.length ? `<button type="button" class="secondary" data-add="instances">Add an instance</button> ` : ""}<span id="umb-all">${makeAllButton()}</span></p>`;
}

// ------------------------------------------------------------ events of step 1 (submit.js calls these); true if handled

function filesChange(el) {
	const d = el.dataset;
	if (el.id === "upload") return upload([...el.files]), true;
	if (d.propsFor !== undefined) {
		remember(m => { m.props[d.propsFor] = el.value; });
		if (prismState(d.propsFor) !== "umb") S.auto.add(S.folder);
		render();
		return convertPending(), true;
	}
	if (d.originalOf !== undefined && el.value) {
		const f = entryOf(el.value), info = S.analysis.others.find(o => o.file === d.originalOf) || {};
		f.original = { language: (f.original || {}).language || info.language || "", files: [...originalsOf(f), d.originalOf] };
		save();
		return render(), true;
	}
	if (d.made !== undefined) {
		const f = S.model.files[Number(d.made)];
		if (el.value === "hand" && f.conversion && f.conversion.command && !confirm(`Drop the recorded command of ${f.file}?`)) return render(), true;
		S.openCards[f.file || (f.link || {}).url] = true;
		setMade(f, el.value);
		save();
		return render(), true;
	}
	if (/^instances\.\d+\.parameters\./.test(d.path || "")) return commitInstance(), true;
	if (/^files\.\d+\.file-parameter-values\./.test(d.path || "")) {
		updateInstances([S.model.files[Number(d.path.split(".")[1])].file]);
		save();
		return renderSoon(), true;
	}
	return false;
}

function filesClick(t) {
	const d = t.dataset, action = d.action;
	if (d.convert !== undefined) {
		const n = d.convert;
		remember(m => { m.skip = m.skip.filter(x => x !== n); if (propsFor(n).file === null) m.props[n] = ""; });
		return convertPrism(n, janiFrom(n).find(helperMade) || null).then(convertPending).then(renderSoon), true;
	}
	if (d.makeUmb !== undefined) return makeUmbs([S.model.instances[Number(d.makeUmb)]]), true;
	if (d.stopMaking !== undefined) { t.disabled = true; return stopMaking(S.folder, d.stopMaking), true; }
	if (action === "stop-umbs") return stopUmbs(), true;
	if (action === "make-umbs") return makeUmbs(S.model.instances.filter(needsUmb)), true;
	if (d.madeSame !== undefined) {
		const f = S.model.files[Number(d.madeSame)], how = memo().hand.includes(f.file) ? "hand" : "tool";
		for (const g of localFiles().filter(g => g !== f && g.format === f.format && unanswered(g))) setMade(g, how, f);
		save();
		return render(), true;
	}
	if (d.makeParameter !== undefined) return makeParameter(d.makeParameter).then(() => { save(); S.auto.add(S.folder); render(); return convertPending(); }), true;
	if (d.noParameter !== undefined) {
		const p = S.model.parameters[Number(d.noParameter)];
		if ((p.type || p.description) && !confirm(`Remove the parameter ${p.name}, with its type and description?`)) return true;
		const linked = S.model.instances.flatMap(i => i.files || []);
		if (S.model.instances.some(i => (i["reference-results"] || []).length || (i.characteristics || []).length) && !confirm(`The instances have results: check that they still fit without ${p.name}. Go on?`)) return true;
		S.model.parameters.splice(Number(d.noParameter), 1);
		for (const i of S.model.instances) delete i.parameters[p.name];
		const empty = i => !(i["reference-results"] || []).length && !(i.characteristics || []).length;
		S.model.instances = S.model.instances.filter((i, k, all) => !empty(i) || !all.slice(0, k).some(x => sameValues(x.parameters, i.parameters)));
		for (const f of S.model.files) delete valuesOf(f)[p.name];
		remember(m => { m.ignored.push(p.name); for (const v of Object.values(m.values)) delete v[p.name]; });
		if (unnamedValues().length) remember(m => { m.ignored.push("*names"); });  // its values are only in the file names: not asked again
		linkFiles();
		save();
		S.auto.add(S.folder);
		return dropStale().then(() => { linkFiles(); return dropUnused(linked); }).then(() => { save(); render(); return convertPending(); }), true;
	}
	if (action === "name-values") {
		const names = [...document.querySelectorAll("#name-values input")].map(x => x.value.trim());
		const wrong = names.some(n => !/^[A-Za-z_]\w*$/.test(n)) ? "Give each value a name of letters, digits and _." : new Set(names).size < names.length || names.some(n => S.model.parameters.some(p => p.name === n)) ? "Each parameter needs a name of its own." : "";
		if (wrong) return alert(wrong), true;
		nameValuesAs(names);
		save();
		return render(), true;
	}
	if (action === "no-name-values") { remember(m => { m.ignored.push("*names"); }); updateInstances([]); save(); return render(), true; }
	if (action === "same-more") {
		S.sameDraft.names.push("");
		for (const v of S.sameDraft.vals) v.push("");
		render();
		return $(`#sn-${S.sameDraft.names.length - 1}`).focus(), true;
	}
	if (d.sameRemove !== undefined) {
		for (const list of [S.sameDraft.names, ...S.sameDraft.vals]) list.splice(Number(d.sameRemove), 1);
		return render(), true;
	}
	if (action === "name-same") {
		const { files, vals } = S.sameDraft, names = S.sameDraft.names.map(x => x.trim()), values = vals.map(v => v.map(x => x.trim() === "" ? undefined : parseValue(x)));
		const wrong = names.some(n => !/^[A-Za-z_]\w*$/.test(n)) ? "Give each parameter a name of letters, digits and _."
			: new Set(names).size < names.length || names.some(n => S.model.parameters.some(p => p.name === n && !fileParams().includes(p))) ? "Each parameter needs a name of its own."
			: values.some(v => v.includes(undefined)) ? "Give the value of each parameter in each file."
			: new Set(values.map(v => JSON.stringify(v))).size < files.length ? "Some files still have the same values: change a value, or add another parameter." : "";
		if (wrong) return alert(wrong), true;
		remember(m => { files.forEach((f, i) => { m.values[f] = Object.assign({}, m.values[f], Object.fromEntries(names.map((n, k) => [n, values[i][k]]))); }); });
		S.model.parameters.unshift(...names.filter(n => !S.model.parameters.some(p => p.name === n)).map(name => ({ name, kind: "file", type: "", description: "" })));
		S.sameDraft = null;
		updateFileValues();
		S.rootValues = rootValues();
		updateInstances(files);
		save();
		S.auto.add(S.folder);
		render();
		return convertPending(), true;
	}
	if (action === "same-model") { remember(m => { m.same.push(...clash()); }); S.auto.add(S.folder); render(); return convertPending(), true; }
	if (d.deleteFile) return deleteFile(d.deleteFile), true;
	return false;
}

async function deleteFile(name) {
	const made = madeFrom(name), own = entryOf(name), prism = own && helperMade(own) && own.format === "jani" ? inputsOf(own).find(n => PRISM_MODEL.test(n)) : null;
	if (!confirm(`Delete ${name}${made.length ? `, and what the helper made from it (${made.join(", ")})` : ""}? The helper cannot restore ${made.length ? "them" : "it"}.`)) return;
	if (prism) remember(m => { m.skip.push(prism); });
	await dropFiles([name, ...made]);
	S.knownFiles = null;
	await readFiles().catch(() => {});
	render();
}
