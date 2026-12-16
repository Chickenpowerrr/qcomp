/* The QVBS submission helper's page (served by scripts/submit_server.py, see DESIGN.md "Submission helper").
 * The form edits model.json in the contributor's model folder: every change is saved there at once. Field rules (enums,
 * patterns) and help texts come from schema/model.schema.json; the full checks are validate.py's (step 5). */
"use strict";

const S = {
	info: null,         // /api/info: schema, groups, whether Storm is available
	model: null,        // the draft model.json
	files: [],          // files in the model folder
	step: "files",
	check: null,        // result of the last check (step 5)
	job: null,          // state of the running or last computation (steps 6, 7)
	note: "",           // message shown above the current step
	checking: false,    // a check is running
	groupFilter: "",
	folder: null,       // the selected model's folder in the workspace ("." for the workspace itself)
	models: [],         // the workspace's models: {folder, id, name}
	newGroups: [],      // the groups proposed in this workspace (new-groups.json)
	addingGroup: null,  // the kind for which the "new group" form is open
	janiTypes: {},      // the JANI types of the open constants, by name, from the last "Fill in from the files"
	converting: false,  // storm-conv is running
	analysis: null,     // what the files say (/api/analyse): the fields it determines are shown, not edited
	otherLanguage: new Set(),  // files (by index) whose original language is typed in rather than chosen
	tests: [],          // the regression tests of this workspace (/api/tests)
	testModels: {},     // model id -> {instances, properties, benchmark}: the models tests may use
};

const STEPS = [
	["files", "1. Files"], ["model", "2. Model"], ["instances", "3. Parameters and instances"], ["properties", "4. Properties"],
	["check", "5. Check"], ["characteristics", "6. Characteristics"], ["references", "7. Reference results"],
	["preview", "8. Preview"], ["export", "9. Export"], ["json", "model.json"],
];

// ------------------------------------------------------------ helpers

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = sel => document.querySelector(sel);
const defs = () => S.info.schema.$defs;
const topProp = name => S.info.schema.properties[name] || {};
const mq = (sep = "?") => S.folder === null ? "" : `${sep}model=${encodeURIComponent(S.folder)}`;
const folderLabel = f => f === "." ? "(this folder)" : f;
const cloneMode = () => S.info && S.info.mode === "clone";  // started in the top folder of a clone (submit_server.Workspace)
const stepLabel = (k, label) => k === "export" && cloneMode() ? "9. Submit" : label;
const collectionOf = folder => (S.models.find(m => m.folder === folder) || {}).collection || "benchmark";
const isRegression = () => collectionOf(S.folder) === "regression";
const modelsPath = c => c === "regression" ? "qvbs/regression/models" : "qvbs/models";
const showTests = () => cloneMode() || S.tests.length > 0 || S.models.some(m => m.collection === "regression");
const fmtSize = n => n < 1024 ? `${n} B` : n < 2 ** 20 ? `${(n / 1024).toFixed(1)} kB` : `${(n / 2 ** 20).toFixed(1)} MB`;

async function api(method, path, body, raw = false) {
	const opts = { method, cache: "no-store" };
	if (body !== undefined) opts.body = raw ? body : JSON.stringify(body);
	const r = await fetch(path, opts);
	const data = await r.json().catch(() => ({}));
	if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
	return data;
}

function getPath(obj, path) {
	return path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), obj);
}

function setPath(obj, path, value) {
	const keys = path.split(".");
	let o = obj;
	keys.slice(0, -1).forEach((k, i) => {
		if (o[k] == null) o[k] = /^\d+$/.test(keys[i + 1]) ? [] : {};
		o = o[k];
	});
	const last = keys[keys.length - 1];
	if (value === undefined) Array.isArray(o) ? o.splice(Number(last), 1) : delete o[last];
	else o[last] = value;
}

/* A parameter value as typed: a number, true/false, or text. */
function parseValue(text) {
	const t = text.trim();
	if (t === "true" || t === "false") return t === "true";
	if (t !== "" && !isNaN(Number(t))) return Number(t);
	return t;
}

/* Drop empty optional fields before saving, so that an untouched field does not become "" in model.json. */
function cleaned(model) {
	const m = JSON.parse(JSON.stringify(model));
	for (const k of ["source", "notes", "challenge"]) if (m[k] === "") delete m[k];
	if (m.original && !m.original.language) delete m.original;
	for (const a of m.authors || []) if (a.email === "") delete a.email;
	if (m.submitter && m.submitter.email === "") delete m.submitter.email;
	if (Array.isArray(m.references)) m.references = m.references.filter(r => r.trim());
	for (const f of m.files || []) {
		if (f.original) {
			f.original.files = f.original.files || [];
			if (!f.original.language && !f.original.files.length) delete f.original;
		}
		if (f["derived-from"] === "") delete f["derived-from"];
		if (f["file-parameter-values"] && !Object.keys(f["file-parameter-values"]).length) delete f["file-parameter-values"];
		if (f.conversion) {
			for (const [k, v] of Object.entries(f.conversion)) if (v === "" || (Array.isArray(v) && !v.length)) delete f.conversion[k];
			if (!Object.keys(f.conversion).length) delete f.conversion;
		}
	}
	const prune = o => { for (const [k, v] of Object.entries(o)) if (v === "" || v === undefined || v === null || (Array.isArray(v) && !v.length)) delete o[k]; };
	for (const i of m.instances || []) {
		i.parameters = i.parameters || {};
		i.id = autoInstanceId(i, m);
		for (const c of i.characteristics || []) { prune(c); if (c.tool === undefined) c.tool = ""; }
		for (const r of i["reference-results"] || []) {
			prune(r);
			if (r.tool) { prune(r.tool); if (!Object.keys(r.tool).length) delete r.tool; }
			if (r.precision) { prune(r.precision); if (!Object.keys(r.precision).length) delete r.precision; }
		}
	}
	return m;
}

const savedIn = () => cloneMode() ? `Saved in ${modelsPath(collectionOf(S.folder))}/${S.folder}/model.json`
	: `Saved in ${S.info.work}${S.folder === "." ? "" : "/" + S.folder}/model.json`;

let saveTimer = null;
function save() {
	syncLanguage();
	$("#save-state").textContent = "Saving…";
	clearTimeout(saveTimer);
	saveTimer = setTimeout(async () => {
		saveTimer = null;
		try {
			await api("PUT", `/api/draft${mq()}`, cleaned(S.model));
			$("#save-state").textContent = savedIn();
			const entry = S.models.find(m => m.folder === S.folder);
			if (entry && (entry.id !== S.model.id || entry.name !== S.model.name)) { entry.id = S.model.id; entry.name = S.model.name; renderNav(); }
		} catch (e) {
			$("#save-state").textContent = `Not saved: ${e.message}`;
		}
	}, 400);
}

let groupsTimer = null;
function saveGroups(now = false) {
	clearTimeout(groupsTimer);
	const run = async () => {
		const d = await api("PUT", "/api/groups", S.newGroups);
		S.info.groups = d.groups;
	};
	if (now) return run();
	groupsTimer = setTimeout(run, 400);
}

const slug = text => String(text).toLowerCase().replace(/∞/g, "inf").normalize("NFKD").replace(/[^a-z0-9._-]+/g, "-").replace(/^[-._]+|[-._]+$/g, "");

/* The original language is chosen per file (step 1); the model's language and its language group follow from it. With
 * create (when the field is left, not while typing), a language without a group gets a new one. */
function syncLanguage(create = false) {
	if (!S.model) return;
	const langs = [...new Set(S.model.files.map(f => (f.original || {}).language).filter(Boolean))];
	if (!langs.length) return;
	S.model.original = { language: langs[0] };
	const all = S.info.groups.groups;
	const ids = langs.map(l => {
		const g = all.find(x => x.kind === "language" && x.name.toLowerCase() === l.toLowerCase()) || all.find(x => x.id === `language:${slug(l)}`);
		if (g) return g.id;
		if (!create || !slug(l)) return null;
		const ng = { id: `language:${slug(l)}`, kind: "language", name: l };
		S.newGroups.push(ng);
		all.push(Object.assign({ new: true }, ng));
		saveGroups();
		return ng.id;
	}).filter(Boolean);
	S.model.groups = S.model.groups.filter(g => !g.startsWith("language:") || ids.includes(g));
	for (const id of ids) if (!S.model.groups.includes(id)) S.model.groups.push(id);
}

async function reload() {
	if (S.folder === null) { S.model = null; S.files = []; return; }
	const d = await api("GET", `/api/draft${mq()}`);
	S.model = d.model;
	S.files = d.files;
	S.knownFiles = null;  // the files seen by the last analyse(); null: none yet for this model
	for (const k of ["authors", "references", "groups", "parameters", "properties", "files", "instances"]) S.model[k] = S.model[k] || [];
	if (!S.model.authors.length) S.model.authors.push({ name: "", email: "" });
	S.model.submitter = S.model.submitter || { name: "", email: "" };
	S.model.original = S.model.original || { language: "" };
}

// ------------------------------------------------------------ what the JANI files determine

const janiOk = () => (S.analysis ? S.analysis.jani : []).filter(j => !j.error);
const janiOf = file => janiOk().find(j => j.file === file);
const janiProp = name => { for (const j of janiOk()) { const p = j.properties.find(q => q.name === name); if (p) return Object.assign({ file: j.file }, p); } return null; };
const janiConst = name => janiOk().find(j => j.constants.some(c => c.name === name));
/* The model types all JANI files allow (e.g. dtmc or pdtmc for a JANI dtmc); empty without JANI files. */
function allowedFormalisms() {
	const lists = janiOk().map(j => j.formalisms).filter(l => l && l.length);
	return lists.length ? lists.reduce((a, b) => a.filter(x => b.includes(x))) : [];
}

/* A value the files determine, shown instead of an input. */
function shown(label, value, help) {
	return `<div class="field"><span class="label">${esc(label)}</span><div class="derived">${value}</div>${help ? `<div class="help">${esc(help)}</div>` : ""}</div>`;
}
const codeList = list => list && list.length ? list.map(x => `<code>${esc(x)}</code>`).join(", ") : `<span class="muted">none</span>`;

// ------------------------------------------------------------ form fields

/* An input bound to a path of the model. opts: label, help, type (text|int|textarea|select|list), options, pattern, placeholder */
function field(path, opts = {}) {
	const v = getPath(S.model, path);
	const id = "f-" + path.replace(/\./g, "-");
	const attrs = `id="${id}" data-path="${esc(path)}" data-kind="${opts.type || "text"}"${opts.pattern ? ` data-pattern="${esc(opts.pattern)}"` : ""}`;
	let input;
	if (opts.type === "textarea") input = `<textarea ${attrs} rows="${opts.rows || 4}">${esc(v)}</textarea>`;
	else if (opts.type === "select") input = `<select ${attrs}><option value="">—</option>${opts.options.map(o => `<option value="${esc(o)}"${o === v ? " selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
	else if (opts.type === "list") input = `<input ${attrs} value="${esc((v || []).join(", "))}" placeholder="${esc(opts.placeholder || "")}">`;
	else input = `<input ${attrs} value="${esc(v)}" placeholder="${esc(opts.placeholder || "")}"${opts.type === "int" ? ' inputmode="numeric"' : ""}${opts.list ? ` list="${opts.list}"` : ""}${opts.readonly ? " readonly" : ""}>`;
	const label = opts.label ? `<label for="${id}">${esc(opts.label)}${opts.required ? " *" : ""}</label>` : "";
	const help = opts.help ? `<div class="help">${esc(opts.help)}</div>` : "";
	return opts.bare ? input : `<div class="field">${label}${input}${help}</div>`;
}

function readInput(el) {
	const kind = el.dataset.kind;
	if (kind === "int") return el.value.trim() === "" ? undefined : Number(el.value);
	if (kind === "list") return el.value.split(",").map(s => s.trim()).filter(Boolean);
	if (kind === "value") return el.value.trim() === "" ? undefined : parseValue(el.value);
	return el.value;
}

function markValidity(el) {
	const p = el.dataset.pattern;
	el.classList.toggle("invalid", !!p && el.value !== "" && !new RegExp(p, "u").test(el.value));
}

// ------------------------------------------------------------ steps

function renderNav() {
	const models = S.models.map(m => `<button type="button" data-model="${esc(m.folder)}"${m.folder === S.folder && !["newmodel", "tests"].includes(S.step) ? ' aria-current="true"' : ""}>
		<span class="mono">${esc(m.id || folderLabel(m.folder))}</span>${m.collection === "regression" ? ` <span class="badge">regression</span>` : ""}</button>`).join("");
	const steps = S.model ? `<div class="nav-title">Steps for <span class="mono">${esc(S.model.id || folderLabel(S.folder))}</span></div>` + STEPS.map(([k, label]) =>
		`<button type="button" data-step="${k}"${k === S.step ? ' aria-current="step"' : ""}>${esc(stepLabel(k, label))}</button>`).join("") : "";
	$("#steps").innerHTML = `<div class="nav-title">Models</div>${models}
		<button type="button" class="add" data-step="newmodel"${S.step === "newmodel" ? ' aria-current="step"' : ""}>+ New model</button>
		${showTests() ? `<button type="button" data-step="tests"${S.step === "tests" ? ' aria-current="step"' : ""}>Regression tests${S.tests.length ? ` (${S.tests.length})` : ""}</button>` : ""}${steps}`;
}

function render() {
	if (!S.model && !["newmodel", "tests"].includes(S.step)) S.step = "newmodel";
	renderNav();
	const note = S.note ? `<p class="note">${S.note}</p>` : "";
	$("#step").innerHTML = note + (VIEWS[S.step] || VIEWS.files)();
	for (const el of document.querySelectorAll("[data-pattern]")) markValidity(el);
	if (S.step === "check" && !S.check && !S.checking) runCheck();
}

function go(step) {
	S.step = step;
	S.note = "";
	if (step === "check") S.check = null;  // the model may have changed since the last check: check again
	history.replaceState(null, "", "#" + step);
	render();
	window.scrollTo(0, 0);
	if (step === "files") refreshFiles();
	if (step === "tests") loadTestModels().then(() => { if (S.step === "tests") render(); });
}

/* Re-list the model folder: files may have been copied into it outside the helper. */
async function refreshFiles() {
	if (S.folder === null || !S.model) return;
	try {
		const d = await api("GET", `/api/draft${mq()}`);
		if (JSON.stringify(d.files) === JSON.stringify(S.files)) return;
		S.files = d.files;
		if (S.step === "files") render();
	} catch (e) { /* keep the old list */ }
}

const VIEWS = {};

VIEWS.newmodel = () => {
	const warn = S.info.folder_warning ? `<p class="note warn">${esc(S.info.folder_warning)}</p>` : "";
	const copy = S.models.length ? `<div class="field"><label for="nm-copy">Start from</label><select id="nm-copy">
		<option value="">an empty model</option>${S.models.map(m => `<option value="${esc(m.folder)}"${m.folder === S.folder ? " selected" : ""}>a copy of the details of ${esc(m.id || folderLabel(m.folder))}</option>`).join("")}</select>
		<div class="help">Copies the people, licence, source, references and groups, which models of one contribution (e.g. from one suite) usually share. Files, parameters, properties and instances are not copied.</div></div>` : "";
	const kind = S.newKind || "benchmark";
	const where = cloneMode()
		? `Each model gets the folder <code>${modelsPath(kind)}/&lt;id&gt;</code> of your clone, and its id is added to <code>${modelsPath(kind)}/index.json</code>; new groups go into <code>qvbs/groups.json</code>.`
		: `Each model gets a folder of its own in <code>${esc(S.info.work)}</code>, named after its id.`;
	const missing = kind === "regression" ? S.info.regression_index_missing : S.info.index_missing;
	const sparse = missing ? `<p class="note warn">Your clone has no <code>${modelsPath(kind)}/index.json</code>: it is a sparse clone without the shared files.
		In the top folder of the clone, run <code>${esc(S.info.sparse_add)}</code> (this gets the shared files and the model lists, not the models), then reload this page.</p>` : "";
	const kinds = `<fieldset class="choice"><legend>Kind of model</legend>
		<label><input type="radio" name="nm-kind" value="benchmark"${kind === "benchmark" ? " checked" : ""}> A benchmark model: a model of a real system or protocol, for comparing tools on performance (<code>qvbs/models</code>).</label>
		<label><input type="radio" name="nm-kind" value="regression"${kind === "regression" ? " checked" : ""}> A regression model: a small model made to test correctness, with regression tests on its instances (<code>qvbs/regression/models</code>).
			A test of an instance of the benchmark set needs no new model: write it on the Regression tests page${cloneMode() ? "" : ", in a clone of the repository"}.</label></fieldset>`;
	return `<h1>${S.models.length ? "New model" : "Add a model"}</h1>${warn}${sparse}
		<p>${where} To submit several models at once, e.g. the models of one suite, add them here one by one and switch between them on the left:
			new groups (a family, a suite, …) are shared between them, the checks see all of them, and the ${cloneMode() ? "pull request" : "export"} can contain all of them.</p>
		<div class="row">${`<div class="field"><label for="nm-id">Model id *</label><input id="nm-id" data-pattern="${esc(defs().identifier.pattern)}" placeholder="e.g. my-protocol">
			<div class="help">${esc(topProp("id").description)} Lower case, words separated by - or _. It is also the folder's name.</div></div>`}</div>
		${kinds}
		${copy}
		<p><button type="button" class="primary" data-action="create-model"${missing ? " disabled" : ""}>Create the model</button></p>`;
};

VIEWS.files = () => {
	const listed = new Set(S.model.files.map(f => f.file));
	const originals = new Set(S.model.files.flatMap(f => (f.original || {}).files || []));
	const role = name => name.startsWith("results/") ? "reference run" : listed.has(name) ? "model file" : originals.has(name) ? "original" : "not used yet";
	const rows = S.files.map(f => `<tr><td class="mono">${esc(f.name)}</td><td class="num">${fmtSize(f.size)}</td><td>${role(f.name)}</td>
		<td>${f.name.startsWith("results/") ? "" : `<button type="button" class="linkbutton" data-delete-file="${esc(f.name)}">Remove</button>`}</td></tr>`).join("");
	const janiNote = S.files.some(f => f.name.endsWith(".jani")) || prismFiles().length ? "" :
		`<p class="note">Tools read JANI or UMB files. If you have a PRISM model, add it with its property file: the helper converts it to JANI.
			UMB files (explicit state spaces) you can add here, or let the helper make them from the JANI file.</p>`;
	const folderNote = S.info.folder_warning ? `<p class="note warn">${esc(S.info.folder_warning)}</p>` : "";
	return `<h1>Files</h1>
		${folderNote}
		<p>Add the model files (JANI, or UMB for explicit-state models) and the original model (PRISM, Modest, …). The helper can make the JANI file from a PRISM model and UMB files from the JANI file (below). They are stored in ${cloneMode() ? `<code>${modelsPath(collectionOf(S.folder))}/${esc(S.folder)}</code> of your clone` : S.info.work === "/work" ? `${S.folder === "." ? "the folder" : `the subfolder <code>${esc(S.folder)}</code> of the folder`} in which you started the helper` : `<code>${esc(S.info.work + (S.folder === "." ? "" : "/" + S.folder))}</code>`}. ${cloneMode() ? "Submit only the files named in <code>model.json</code>: remove the others before you commit." : "Only the files named in <code>model.json</code> go into the export; other files in the folder are left out."} Name files after the model id; a file with hard-coded parameter values is named <code>&lt;id&gt;.&lt;value&gt;-&lt;value&gt;….jani</code>.</p>
		<div class="dropzone" id="dropzone">
			<input type="file" id="upload" multiple>
			<label for="upload">Choose files</label> or drop them here.
		</div>
		${janiNote}
		${convertForm()}
		${umbForm()}
		${rows ? `<table class="submit-table"><thead><tr><th>File</th><th class="num">Size</th><th>Role</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : `<p class="muted">No files yet.</p>`}
		<p><button type="button" class="primary" data-action="analyse">Fill in from the files</button>
		<span class="help">Reads the JANI files (model type, required JANI features, open constants as parameters, properties with their types) and adds the UMB files, with the JANI file they were exported from and the parameter values in their names. What the files determine is kept up to date and shown, not edited; descriptions and everything else you entered are kept. It also runs by itself when the files change.</span></p>
		${filesTable()}`;
};

/* A file the helper made (Storm-conv in step 1, a UMB export in step 6): its conversion record names the helper's image. */
const helperMade = f => /qvbs-submit/.test((f.conversion || {}).environment || "");

/* The original language: one of the language groups, or another one typed in. */
function languageField(f, i) {
	const langs = S.info.groups.groups.filter(g => g.kind === "language").map(g => g.name).sort((a, b) => a.localeCompare(b));
	const lang = (f.original || {}).language || "";
	const other = S.otherLanguage.has(i) || (lang && !langs.includes(lang));
	return `<div class="field"><label for="lang-${i}">Original language</label>
		<select id="lang-${i}" data-lang="${i}"><option value="">none (written directly in this format)</option>
			${langs.map(l => `<option value="${esc(l)}"${!other && l === lang ? " selected" : ""}>${esc(l)}</option>`).join("")}
			<option value="__other"${other ? " selected" : ""}>another language…</option></select>
		${other ? `<input data-path="files.${i}.original.language" data-kind="text" value="${esc(lang)}" placeholder="the language's name, e.g. Storm-pars" aria-label="Another language">` : ""}
		<div class="help">The language of the original files, e.g. Modest or PRISM; none if this file was written directly in its format. It also sets the model's original language (step 2).</div></div>`;
}

/* How a file the helper made was made: its conversion record, as the website shows it. */
function madeByHelper(f) {
	const c = f.conversion;
	const row = (k, v) => v ? `<tr><th>${k}</th><td>${v}</td></tr>` : "";
	return `<h3>How this file was made</h3>
		<p class="help">Made by the helper, which recorded how; the website shows this next to the file, so that others can regenerate it.</p>
		<table class="submit-table record"><tbody>
			${row("Tool", esc([c.tool, c.version].filter(Boolean).join(" ")))}
			${row("Command", `<code>${esc(c.command)}</code>`)}
			${row("Inputs", (c.inputs || []).map(n => `<code>${esc(n)}</code>`).join(", "))}
			${row("Environment", esc(c.environment))}
			${row("Check", c.check ? `<code>${esc(c.check)}</code>` : "")}
			${row("Note", esc(c.note || ""))}
		</tbody></table>`;
}

function filesTable() {
	if (!S.model.files.length) return "";
	const names = S.files.map(f => f.name).filter(n => !n.startsWith("results/"));
	const cards = S.model.files.map((f, i) => {
		const own = f.file || (f.link || {}).url;
		const made = helperMade(f);
		const others = names.filter(n => n !== f.file && !n.endsWith(".jani") && !n.endsWith(".umb"));
		const orig = f.original || { language: "", files: [] };
		const conv = f.conversion || {};
		const boxes = (attr, list, chosen) => list.length ? list.map(n => `<label class="check"><input type="checkbox" ${attr}="${i}" value="${esc(n)}"${(chosen || []).includes(n) ? " checked" : ""}> ${esc(n)}</label>`).join(" ") : `<span class="muted">no other files</span>`;
		const sources = S.model.files.map(g => g.file).filter(n => n && n !== f.file);
		const noProps = janiOf(f.file) && !(f.properties || []).length;
		const reconvert = noProps && made && conv.tool === "Storm-conv" && !(conv.inputs || []).some(n => PRISM_PROPS.test(n)) ? propsFiles() : [];
		const problems = (janiOf(f.file) || {}).problems || [];
		return `<fieldset class="filecard"><legend><span class="mono">${esc(own)}</span> · ${esc(f.format)}</legend>
			${problems.length ? `<div class="note warn">Not standard JANI, so tools may not read this file: <ul>${problems.map(p => `<li>${esc(p)}</li>`).join("")}</ul>Fix the file, or the tool that made it.</div>` : ""}
			${noProps ? `<p class="note warn">This JANI file has no properties, so there is nothing to check on it.
				${reconvert.length ? `It was converted without a property file. <button type="button" class="linkbutton" data-reconvert="${i}">Convert it again with ${esc(reconvert[0])}</button>`
					: made && conv.tool === "Storm-conv" ? "It was converted without a property file: add the PRISM property file, then convert it again." : "Add the properties to the JANI file, or add the file they are in."}</p>` : ""}
			<div class="grid2">
				${janiOf(f.file) ? shown("Requires", codeList(f.requires), "What a tool must support to read the file: from the JANI file's features.")
					: f.format === "umb" ? shown("Requires", codeList(f.requires), "What a tool must support to read the file.")
					: field(`files.${i}.requires`, { label: "Requires", type: "list", help: "What a tool must support to read the file." })}
				${janiOf(f.file) ? shown("Properties", codeList(f.properties), "The properties in the JANI file.")
					: made ? shown("Properties", codeList(f.properties), "The properties its property file was checked for on this file.")
					: field(`files.${i}.properties`, { label: "Properties", type: "list", help: f.format === "umb" ? "Properties defined for this file (UMB files need property files); often none for an export of a JANI file." : "Names of the properties in this file." })}
			</div>
			<h3>Made from files in another language</h3>
			<div class="grid2">
				${made ? shown("Original language", orig.language ? esc(orig.language) : `<span class="muted">none</span>`, "Recorded by the helper.") : languageField(f, i)}
				${made ? shown("Original files", (orig.files || []).length ? codeList(orig.files) : `<span class="muted">none</span>`, "Recorded by the helper.")
					: `<div class="field"><span class="label">Original files</span><div>${boxes("data-original", others, orig.files)}</div>
						<div class="help">The files in the original language that this file was made from, e.g. <code>model.modest</code>, or <code>model.prism</code> with its property file.</div></div>`}
			</div>
			${made ? f["derived-from"] ? shown("Made from another model file", `<code>${esc(f["derived-from"])}</code>`, "Recorded by the helper.") : ""
				: sources.length || f["derived-from"] ? field(`files.${i}.derived-from`, { label: "Made from another model file", type: "select", options: sources,
					help: "The JANI or UMB file of this model that this file was generated from, e.g. the JANI file a UMB file was exported from (derived-from). Leave it empty for a file made from the original files." }) : ""}
			${made ? madeByHelper(f) : `<h3>How this file was made</h3>
				<p class="help">${esc(defs().conversion.properties.command.description)} The website shows it next to the file, so that others can regenerate it.
					<button type="button" class="linkbutton" data-suggest-conversion="${i}">Suggest from the other files</button></p>
				<div class="grid2">
					${field(`files.${i}.conversion.tool`, { label: "Tool", placeholder: "e.g. Storm-conv" })}
					${field(`files.${i}.conversion.version`, { label: "Version", placeholder: "e.g. 2.0.0" })}
				</div>
				${field(`files.${i}.conversion.command`, { label: "Command", placeholder: "e.g. storm-conv --prism model.prism --prop model.props --tojani model.jani" })}
				<div class="field"><span class="label">Inputs</span><div>${boxes("data-conv-input", names.filter(n => n !== f.file && !S.model.files.some(g => g.file === n && g["derived-from"] === f.file)), conv.inputs)}</div><div class="help">${esc(defs().conversion.properties.inputs.description)}</div></div>
				<div class="grid2">
					${field(`files.${i}.conversion.environment`, { label: "Environment", placeholder: "e.g. Docker image movesrwth/stormpy:2.0.0", help: defs().conversion.properties.environment.description })}
					${field(`files.${i}.conversion.check`, { label: "Check", help: defs().conversion.properties.check.description })}
				</div>
				${field(`files.${i}.conversion.note`, { label: "Note" })}`}
			<p><button type="button" class="linkbutton" data-remove="files.${i}">Remove from model.json</button></p>
		</fieldset>`;
	}).join("");
	return `<h2>Model files in model.json</h2>${cards}`;
}

const PRISM_MODEL = /\.(prism|pm|nm|sm)$/i, PRISM_PROPS = /\.(props|pctl|prctl|csl)$/i;
const prismFiles = () => S.files.map(f => f.name).filter(n => PRISM_MODEL.test(n));
const propsFiles = () => S.files.map(f => f.name).filter(n => PRISM_PROPS.test(n));

/* The "Convert PRISM to JANI" form: storm-conv in the model folder (only in the helper's image). */
function convertForm() {
	const models = prismFiles();
	if (!models.length) return "";
	const props = propsFiles();
	const stem = models[0].replace(PRISM_MODEL, "");
	const out = `${S.model.id || stem}.jani`;
	const cmd = `storm-conv --prism ${models[0]}${props.length ? ` --prop ${props[0]}` : ""} --tojani ${out}`;
	if (!S.info.convert) return `<p class="note">Tools read JANI or UMB files: convert the PRISM model with
		<code>${esc(cmd)}</code> and add the JANI file here, or start the helper with its Docker image, which converts it for you.</p>`;
	const sel = (id, list, empty) => `<select id="${id}">${empty ? `<option value="">${empty}</option>` : ""}${list.map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join("")}</select>`;
	return `<fieldset class="filecard"><legend>Convert PRISM to JANI</legend>
		<p class="help">Tools read JANI or UMB files. This runs Storm-conv (<code>storm-conv --prism … --prop … --tojani …</code>) in the model folder and records the PRISM files as the JANI file's originals, and the command as how it was made.</p>
		<div class="grid2">
			<div class="field"><label for="cv-model">PRISM model</label>${sel("cv-model", models)}</div>
			<div class="field"><label for="cv-props">Property file</label>${sel("cv-props", props, props.length ? "" : "none")}
				${props.length ? "" : `<div class="help bad">No property file yet: without one, the JANI file has no properties. Add the PRISM property file (e.g. <code>model.props</code>) first.</div>`}</div>
			<div class="field"><label for="cv-consts">Constants</label><input id="cv-consts" placeholder="e.g. N=3,K=2">
				<div class="help">Only for values to hard-code in the JANI file (file parameters); leave the others open.</div></div>
			<div class="field"><label for="cv-out">JANI file</label><input id="cv-out" value="${esc(out)}" data-pattern="^[A-Za-z0-9][A-Za-z0-9_.+-]*\\.jani$">
				<div class="help">Named after the model id; with hard-coded values <code>&lt;id&gt;.&lt;value&gt;-&lt;value&gt;….jani</code>.</div></div>
		</div>
		<p><button type="button" class="primary" data-action="convert"${S.converting ? " disabled" : ""}>${S.converting ? "Converting…" : "Convert PRISM to JANI"}</button></p>
	</fieldset>`;
}

/* Run storm-conv, then fill in from the files and record the originals and the conversion of the new JANI file. */
async function convert(body) {
	body = body || { model: $("#cv-model").value, props: $("#cv-props").value, constants: $("#cv-consts").value.trim(), output: $("#cv-out").value.trim() };
	S.converting = true;
	render();
	let d;
	try {
		await flushSave();
		d = await api("POST", `/api/convert${mq()}`, body);
	} catch (e) {
		S.converting = false;
		S.note = `<span class="bad">${esc(e.message)}</span>`;
		return render();
	}
	S.converting = false;
	S.files = d.files;
	await analyse(false);
	const f = S.model.files.find(g => g.file === body.output);
	if (f) {
		f.original = { language: "PRISM", files: d.conversion.inputs.slice() };
		f.conversion = d.conversion;
		if (body.constants) {
			const vals = Object.fromEntries(body.constants.split(",").map(kv => kv.split("=")).map(([k, v]) => [k, parseValue(v)]));
			const known = Object.fromEntries(Object.entries(vals).filter(([k]) => S.model.parameters.some(p => p.name === k)));
			if (Object.keys(known).length) f["file-parameter-values"] = known;
		}
		save();
	}
	S.note = `Converted ${esc(body.model)}${body.props ? ` with ${esc(body.props)}` : ""} to ${esc(body.output)} and filled in from the files. ${S.note}`;
	render();
}

/* Convert a JANI file the helper made again, now with the property file it lacked (same PRISM file and constants). */
function reconvert(f) {
	const c = f.conversion, m = /--constants (\S+)/.exec(c.command || "");
	return convert({ model: c.inputs.find(n => PRISM_MODEL.test(n)), props: propsFiles()[0], constants: m ? m[1] : "", output: f.file });
}

/* The "Make UMB files" form: Storm exports an instance of a JANI file as an exact UMB file (only in the helper's image). */
const UMB_TYPES = ["dtmc", "ctmc", "mdp"];
const umbSources = () => S.model.files.filter(f => janiOf(f.file) && !janiOf(f.file).problems.length && f.format === "jani");
const withoutUmb = () => S.model.instances.filter(inst => umbSources().some(f => (inst.files || []).includes(f.file))
	&& !(inst.files || []).some(n => (S.model.files.find(f => f.file === n) || {}).format === "umb"));

function umbForm() {
	const sources = umbSources();
	if (!sources.length || !S.info.storm) return "";
	const legend = `<legend>Make UMB files</legend>`;
	if (!UMB_TYPES.includes(S.model.formalism)) return `<fieldset class="filecard">${legend}<p class="help">The helper makes UMB files of DTMCs, CTMCs and MDPs${S.model.formalism === "pta" ? "; for a PTA, the characteristics step makes its digital-clocks translation" : ""}.</p></fieldset>`;
	const src = S.model.files.find(f => f.file === S.umbJani) || sources[0];
	const props = propsFiles(), own = props.filter(n => ((src.original || {}).files || []).includes(n));
	const opens = (janiOf(src.file) || {}).constants || [];
	const sel = (id, list, chosen, empty) => `<select id="${id}">${empty ? `<option value="">${empty}</option>` : ""}${list.map(n => `<option value="${esc(n)}"${n === chosen ? " selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
	const todo = withoutUmb();
	const busy = S.makingUmb ? " disabled" : "";
	return `<fieldset class="filecard">${legend}
		<p class="help">A UMB file is an explicit state space: one instance, with all values fixed. This runs Storm (<code>storm --jani … --exact --buildfull --exportbuild ….umb</code>) in the model folder, reads the file back to check that it has the same numbers of states and transitions,
			and records how it was made. With a PRISM property file, the properties whose exact values on the UMB file equal those of the JANI file are listed for it (UMB files keep labels and reward structures, not variables).</p>
		<div class="grid2">
			<div class="field"><label for="umb-jani">JANI file</label>${sel("umb-jani", sources.map(f => f.file), src.file)}</div>
			<div class="field"><label for="umb-props">Property file</label>${sel("umb-props", props, own[0] || "", "none")}</div>
			${opens.length ? `<div class="field"><label for="umb-consts">Values</label><input id="umb-consts" placeholder="${esc(opens.map(c => `${c.name}=…`).join(","))}">
				<div class="help">A value for each open constant of the JANI file: ${opens.map(c => `<code>${esc(c.name)}</code>`).join(", ")}.</div></div>` : ""}
			<div class="field"><label for="umb-out">UMB file</label><input id="umb-out" placeholder="${esc(opens.length ? `${S.model.id}.<value>….umb` : umbName(src, {}))}" data-pattern="^[A-Za-z0-9][A-Za-z0-9_.+-]*\\.umb$">
				<div class="help">Leave empty for the instance id: <code>&lt;id&gt;.&lt;value&gt;-&lt;value&gt;….umb</code>.</div></div>
		</div>
		<p><button type="button" class="primary" data-action="make-umb"${busy}>${S.makingUmb ? "Making UMB files…" : "Make the UMB file"}</button>
			${todo.length ? `<button type="button" data-action="make-umbs"${busy}>Make one for each instance without one (${todo.length})</button>` : ""}</p>
	</fieldset>`;
}

const parseConstants = text => Object.fromEntries((text || "").split(",").filter(Boolean).map(kv => kv.split("=")).map(([k, v]) => [k.trim(), parseValue(v || "")]));
const constantString = vals => Object.entries(vals).map(([k, v]) => `${k}=${v}`).join(",");

/* The UMB file of the instance with these values of the JANI file's open constants: named after its instance id. */
function umbName(src, open) {
	return autoInstanceId({ parameters: Object.assign({}, src["file-parameter-values"] || {}, open) }) + ".umb";
}

/* Export one UMB file, then list it: derived from the JANI file, with all parameter values, how it was made, the
 * properties checked on it, and in the instances it fits. */
async function makeUmb(src, open, output, props) {
	const d = await api("POST", `/api/umb${mq()}`, { jani: src.file, constants: constantString(open), output, props });
	S.files = d.files;
	await analyse(false, true);
	const f = S.model.files.find(g => g.file === output);
	if (!f) return;
	const vals = Object.assign({}, src["file-parameter-values"] || {}, open);
	f["derived-from"] = src.file;
	if (Object.keys(vals).length) f["file-parameter-values"] = vals; else delete f["file-parameter-values"];
	f.conversion = d.conversion;
	f.properties = d.properties;
	if (d["property-file"]) f["property-files"] = [{ file: d["property-file"], language: "prism" }]; else delete f["property-files"];
	for (const inst of S.model.instances)
		if (valued().every(p => vals[p.name] === undefined || inst.parameters[p.name] === vals[p.name]) && !(inst.files || []).includes(output))
			inst.files = (inst.files || []).concat(output);
	save();
	return d;
}

async function makeUmbs(all) {
	const form = { jani: $("#umb-jani").value, consts: ($("#umb-consts") || {}).value, out: $("#umb-out").value.trim(), props: $("#umb-props").value };
	S.makingUmb = true;
	render();
	const made = [];
	try {
		await flushSave();
		const jobs = all ? withoutUmb().map(inst => {
			const src = umbSources().find(f => (inst.files || []).includes(f.file));
			const fixed = src["file-parameter-values"] || {};
			const open = Object.fromEntries(valued().filter(p => !(p.name in fixed)).map(p => [p.name, inst.parameters[p.name]]));
			return [src, open, autoInstanceId(inst) + ".umb"];
		}) : (() => {
			const src = S.model.files.find(f => f.file === form.jani);
			const open = parseConstants(form.consts);
			return [[src, open, form.out || umbName(src, open)]];
		})();
		const props = form.props;
		for (const [src, open, output] of jobs) {
			S.note = `Making ${esc(output)}…`;
			render();
			const d = await makeUmb(src, open, output, props);
			made.push(`${output} (${d.states} states${d.properties.length ? `; checked: ${d.properties.join(", ")}` : ""})`);
		}
		S.note = `Made ${esc(made.join(", "))}.`;
	} catch (e) {
		S.note = (made.length ? `Made ${esc(made.join(", "))}. ` : "") + `<span class="bad">${esc(e.message)}</span>`;
	} finally {
		S.makingUmb = false;
	}
	render();
}

/* A conversion record for a file, from its original files or the file it was derived from. Only fills empty fields. */
function suggestConversion(f) {
	const orig = f.original || {}, of = orig.files || [];
	const isProps = n => /\.(props|pctl|prctl|csl)$/.test(n);
	const fpv = f["file-parameter-values"] || {};
	const consts = vals => Object.entries(vals).map(([k, v]) => `${k}=${v}`).join(",");
	let c = null;
	if (f.format === "jani" && /^prism$/i.test(orig.language || "") && of.some(n => !isProps(n))) {
		const model = of.find(n => !isProps(n)), props = of.filter(isProps);
		c = { tool: "Storm-conv", url: "https://www.stormchecker.org", inputs: of,
			command: `storm-conv --prism ${model}${props.length ? ` --prop ${props.join(" ")}` : ""}${Object.keys(fpv).length ? ` --constants ${consts(fpv)}` : ""} --tojani ${f.file}` };
	} else if (f.format === "jani" && /^modest$/i.test(orig.language || "") && of.length) {
		c = { tool: "moconv", url: "https://www.modestchecker.net", inputs: of,
			command: `moconv ${of[0]} -O ${f.file}${Object.keys(fpv).length ? ` -E "${consts(fpv)}"` : ""}` };
	} else if (f.format === "umb" && f["derived-from"]) {
		const src = S.model.files.find(g => g.file === f["derived-from"]) || {};
		const fixed = src["file-parameter-values"] || {};
		const open = Object.fromEntries(Object.entries(fpv).filter(([k]) => !(k in fixed)));
		c = { tool: "Storm", url: "https://www.stormchecker.org", inputs: [f["derived-from"]],
			command: `storm --jani ${f["derived-from"]}${Object.keys(open).length ? ` --constants ${consts(open)}` : ""} --exact --buildfull --exportbuild ${f.file}`,
			check: `storm --explicit-umb ${f.file} --exact` };
	}
	if (!c) return false;
	f.conversion = f.conversion || {};
	for (const [k, v] of Object.entries(c)) if (f.conversion[k] === undefined || f.conversion[k] === "" || (Array.isArray(f.conversion[k]) && !f.conversion[k].length)) f.conversion[k] = v;
	return true;
}

VIEWS.model = () => {
	const p = topProp;
	return `<h1>Model</h1>
		<div class="grid2">
			${cloneMode()
				? field("id", { label: "Id", required: true, readonly: true, help: `The name of the model's folder, ${modelsPath(collectionOf(S.folder))}/${S.folder}. To use another id, create a new model.` })
				: field("id", { label: "Id", required: true, pattern: defs().identifier.pattern, help: p("id").description + " Lower case, words separated by - or _.", placeholder: "e.g. my-protocol" })}
			${field("name", { label: "Name", required: true, help: "Title case, e.g. Bounded Retransmission Protocol." })}
			${(() => {
				const allowed = allowedFormalisms();
				if (allowed.length === 1) return shown("Model type *", `<code>${esc(S.model.formalism)}</code>`, "From the JANI files.");
				if (allowed.length > 1) return field("formalism", { label: "Model type", required: true, type: "select", options: allowed, help: `The JANI files allow these: ${allowed.join(" or ")} (a parametric or timed variant of the JANI model type).` });
				return field("formalism", { label: "Model type", required: true, type: "select", options: defs().formalism.enum, help: defs().formalism.description });
			})()}
			${field("license", { label: "Licence", required: true, help: p("license").description + " The benchmark set is distributed under CC-BY 4.0." })}
			${field("version", { label: "Version", type: "int", help: "1 for a new model." })}
			${field("date", { label: "Date", pattern: defs().date.pattern, help: "YYYY-MM-DD" })}
		</div>
		<h2>People</h2>
		${S.model.authors.map((a, i) => `<div class="row">${field(`authors.${i}.name`, { label: `Author ${i + 1}`, required: i === 0 })}${field(`authors.${i}.email`, { label: "Email" })}
			${S.model.authors.length > 1 ? `<button type="button" class="linkbutton" data-remove="authors.${i}">Remove</button>` : ""}</div>`).join("")}
		<p><button type="button" class="linkbutton" data-add="authors">Add an author</button></p>
		<div class="row">${field("submitter.name", { label: "Submitter", required: true, help: "You. Contributions are committed in this name." })}${field("submitter.email", { label: "Email", help: "Use the email address of your GitHub account." })}</div>
		<h2>Description</h2>
		${field("source", { label: "First presented in", help: p("source").description + " Cited as [0]." })}
		${field("description", { label: "Description", required: true, type: "textarea", rows: 6, help: p("description").description + " Explain every parameter." })}
		${S.model.references.map((r, i) => `<div class="row">${field(`references.${i}`, { label: `Reference [${i + 1}]` })}<button type="button" class="linkbutton" data-remove="references.${i}">Remove</button></div>`).join("")}
		<p><button type="button" class="linkbutton" data-add="references">Add a reference</button></p>
		${field("notes", { label: "Notes", type: "textarea", rows: 3, help: "Optional remarks, e.g. what makes the model interesting or hard for tools (choose the matching challenges below)." })}
		<h2>Groups</h2>
		${groupsHtml()}`;
};

function groupsHtml() {
	const g = S.info.groups, chosen = new Set(S.model.groups), q = S.groupFilter.toLowerCase();
	const chip = x => `<button type="button" class="chip${chosen.has(x.id) ? " on" : ""}${x.new ? " new" : ""}" data-group="${esc(x.id)}" aria-pressed="${chosen.has(x.id)}" title="${esc([x.description, x.new ? "(new group, proposed in this folder)" : ""].filter(Boolean).join(" "))}">${esc(x.name)}${x.new ? ' <span class="badge">new</span>' : ""}</button>`;
	const kinds = g.kinds.map(k => {
		if (k.id === "language") {
			const langs = S.model.groups.filter(id => id.startsWith("language:")).map(id => (g.groups.find(x => x.id === id) || { name: id }).name);
			return `<div class="group-kind"><h3>${esc(k.name)}</h3>
				<p class="help">${langs.length ? `<strong>${esc(langs.join(", "))}</strong> (set by` : "None yet (set by"} the original language of the files in step 1).</p></div>`;
		}
		const list = g.groups.filter(x => x.kind === k.id && (!q || (x.id + " " + x.name).toLowerCase().includes(q) || chosen.has(x.id)))
			.sort((a, b) => (chosen.has(b.id) - chosen.has(a.id)) || a.name.localeCompare(b.name));
		const adding = S.addingGroup === k.id;
		const parents = g.groups.filter(x => x.kind === k.id);
		const form = adding ? `<div class="newgroup">
			<div class="grid2">
				<div class="field"><label for="ng-name">Name *</label><input id="ng-name" placeholder="e.g. ${k.id === "suite" ? "My Benchmark Suite" : k.id === "family" ? "Firewire" : k.id === "domain" ? "Robotics" : "Many end components"}">
					<div class="help">Its id will be <code id="ng-id">${esc(k.id)}:…</code></div></div>
				<div class="field"><label for="ng-parent">Part of</label><select id="ng-parent"><option value="">—</option>${parents.map(x => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join("")}</select>
					<div class="help">Optional: an enclosing ${esc(k.name.toLowerCase())}.</div></div>
			</div>
			<div class="field"><label for="ng-desc">Description</label><textarea id="ng-desc" rows="2"></textarea></div>
			${k.id === "suite" || k.id === "family" ? `<div class="field"><label for="ng-url">Web page</label><input id="ng-url" placeholder="https://…"></div>` : ""}
			<p><button type="button" class="primary" data-action="add-group">Add and choose it</button> <button type="button" class="linkbutton" data-action="cancel-group">Cancel</button></p>
		</div>` : "";
		return `<div class="group-kind"><h3>${esc(k.name)}</h3><p class="help">${esc(k.description)}</p>
			<div class="chips">${list.map(chip).join("") || '<span class="muted">none match the filter</span>'}</div>
			${adding ? form : `<p><button type="button" class="linkbutton" data-new-group="${esc(k.id)}">+ New ${esc(k.name.toLowerCase())}</button></p>`}</div>`;
	}).join("");
	const mine = S.newGroups;
	const table = mine.length ? `<h3>New groups in this folder</h3>
		<p class="help">They are shared by the models in this folder, and the export adds them to <code>groups.json</code>.</p>
		<table class="submit-table"><thead><tr><th>Id</th><th>Name</th><th>Description</th><th></th></tr></thead><tbody>
		${mine.map((x, i) => `<tr><td class="mono nowrap">${esc(x.id)}</td><td><input data-ngroup="${i}.name" value="${esc(x.name)}"></td>
			<td><input data-ngroup="${i}.description" value="${esc(x.description || "")}"></td>
			<td><button type="button" class="linkbutton" data-remove-group="${i}">Remove</button></td></tr>`).join("")}</tbody></table>` : "";
	return `<p class="help">Groups put the model in context on the website, where they are filters. Choose the ones that fit, or add a new one if none does: its family (variants of the same system), the suites it comes from or was used in, its application domain and its challenges.</p>
		<input type="search" class="search" id="group-filter" placeholder="Filter groups…" value="${esc(S.groupFilter)}">
		${kinds}${table}`;
}

/* The kinds a parameter that is an open constant of a JANI file can have: open, or in a parametric model also symbolic. */
const janiKinds = () => ["pdtmc", "pmdp"].includes(S.model.formalism) ? ["open", "symbolic"] : ["open"];

VIEWS.instances = () => {
	const params = S.model.parameters;
	const kindCell = (p, i) => {
		if (janiConst(p.name)) return janiKinds().length > 1 ? field(`parameters.${i}.kind`, { type: "select", options: janiKinds(), bare: true })
			: `<span class="derived" title="An open constant of ${esc(janiConst(p.name).file)}: set by the tool">open</span>`;
		return p.kind === "file" ? `<span class="derived" title="Hard-coded in each file">file</span>`
			: field(`parameters.${i}.kind`, { type: "select", options: ["file", p.kind], bare: true });  // e.g. "open" without a JANI file that has it
	};
	const prow = (p, i) => `<tr><td>${janiConst(p.name) ? `<span class="derived mono" title="An open constant of ${esc(janiConst(p.name).file)}">${esc(p.name)}</span>` : field(`parameters.${i}.name`, { bare: true })}</td>
		<td>${kindCell(p, i)}</td>
		<td>${field(`parameters.${i}.type`, { bare: true, placeholder: S.janiTypes[p.name] && S.janiTypes[p.name] !== "Boolean" ? `e.g. positive ${S.janiTypes[p.name]}` : "e.g. positive integer" })}</td>
		<td>${field(`parameters.${i}.description`, { bare: true })}</td>
		<td>${janiConst(p.name) ? "" : `<button type="button" class="linkbutton" data-remove="parameters.${i}">Remove</button>`}</td></tr>`;
	const vparams = valued();
	const localFiles = S.model.files.filter(f => f.file);
	const irow = (inst, i) => `<tr><td class="mono nowrap" id="inst-id-${i}">${esc(autoInstanceId(inst))}</td>
		${vparams.map(p => `<td><input data-path="instances.${i}.parameters.${esc(p.name)}" data-kind="value" value="${esc(inst.parameters[p.name] ?? "")}" size="6"></td>`).join("")}
		<td>${localFiles.filter(f => fitsInstance(f, inst) || (inst.files || []).includes(f.file)).map(f => `<label class="check"><input type="checkbox" data-inst-file="${i}" value="${esc(f.file)}"${(inst.files || []).includes(f.file) ? " checked" : ""}> ${esc(f.file)}</label>`).join(" ")}</td>
		<td><button type="button" class="linkbutton" data-remove="instances.${i}">Remove</button></td></tr>`;
	const fixing = localFiles.filter(f => fixedBy(f).length);
	const fpTable = fixing.length ? `<h2>Parameter values of the files</h2>
		<p class="help">A file parameter is hard-coded in each file, and a UMB file fixes all parameters: give the values of each file. <em>Fill in from the files</em> reads them from file names <code>&lt;id&gt;.&lt;value&gt;-&lt;value&gt;….&lt;ext&gt;</code>.</p>
		<table class="submit-table"><thead><tr><th>File</th>${vparams.map(p => `<th>${esc(p.name)}</th>`).join("")}</tr></thead><tbody>
		${S.model.files.map((f, i) => f.file && fixedBy(f).length ? `<tr><td class="mono">${esc(f.file)}</td>${vparams.map(p => fixedBy(f).includes(p)
			? `<td><input data-path="files.${i}.file-parameter-values.${esc(p.name)}" data-kind="value" value="${esc((f["file-parameter-values"] || {})[p.name] ?? "")}" size="6"></td>`
			: `<td class="muted">open</td>`).join("")}</tr>` : "").join("")}
		</tbody></table>` : "";
	return `<h1>Parameters and instances</h1>
		<h2>Parameters</h2>
		<p class="help">The open constants of the JANI files are the model's <em>open</em> parameters, set by the tool${janiKinds().length > 1 ? " (in a parametric model, a parameter that stays a variable of the solution function is <em>symbolic</em>)" : ""}; they come from the files.
			A <em>file</em> parameter is hard-coded in each file instead, e.g. in a JANI file converted with <code>--constants N=3</code>, or in UMB files, which fix all values: add those by hand.
			The type says which values make sense, in words: e.g. <em>positive integer</em>, <em>non-negative integer</em>, <em>probability</em>, <em>Boolean</em> or <em>in {30, 360}</em>; not just the JANI type.</p>
		${params.length ? `<table class="submit-table"><thead><tr><th>Name</th><th>Kind</th><th>Type</th><th>Description</th><th></th></tr></thead><tbody>${params.map(prow).join("")}</tbody></table>`
			: `<p class="muted">No parameters: the model has one instance.</p>`}
		<p><button type="button" class="linkbutton" data-add="parameters">Add a file parameter</button></p>
		${fpTable}
		<h2>Instances</h2>
		<p class="help">One instance per full parameter valuation. Provide a few representative ones, from small to hard. The id follows from the values: ${esc(defs().instance.properties.id.description)} Only files whose values fit the instance are offered.</p>
		<table class="submit-table"><thead><tr><th>Id</th>${vparams.map(p => `<th>${esc(p.name)}</th>`).join("")}<th>Files</th><th></th></tr></thead><tbody>${S.model.instances.map(irow).join("")}</tbody></table>
		<p><button type="button" class="linkbutton" data-add="instances">Add an instance</button>
			<button type="button" class="primary" data-action="instances-from-files">Fill in from the files</button>
			<span class="help">Reads the values of the files from their names, adds an instance for each file that fixes all parameters, and links the files that fit each instance.</span></p>`;
};

VIEWS.properties = () => {
	const types = S.info.property_types;
	const typeCell = (p, i, jp) => !jp || !jp.types.length ? field(`properties.${i}.type`, { bare: true, list: "prop-types", pattern: defs()["property-type"].pattern })
		: jp.types.length === 1 ? `<code class="derived" title="From ${esc(jp.file)}">${esc(p.type)}</code>`
		: field(`properties.${i}.type`, { bare: true, type: "select", options: jp.types });
	const rows = S.model.properties.map((p, i) => { const jp = janiProp(p.name); return `<tr><td>${jp ? `<span class="derived mono" title="A property of ${esc(jp.file)}">${esc(p.name)}</span>` : field(`properties.${i}.name`, { bare: true })}</td>
		<td>${typeCell(p, i, jp)}</td>
		<td>${field(`properties.${i}.description`, { type: "textarea", rows: 2, bare: true })}
			${p.objectives ? `<div class="help">Objectives: ${p.objectives.map(o => esc([o.direction, o.property || o.description, o.bound].filter(Boolean).join(" "))).join("; ")} (edit them in model.json)</div>` : ""}</td>
		<td>${jp ? "" : `<button type="button" class="linkbutton" data-remove="properties.${i}">Remove</button>`}</td></tr>`; }).join("");
	return `<h1>Properties</h1>
		<p class="help">Every property in the model files, by the name used there, with a one-sentence description. Names and types come from the JANI files and are shown, not edited. Where the JANI property leaves the type open, choose it:
			an expected reward that is really a time or a number of steps is <code>exp-time</code> or <code>exp-steps</code>, and a long-run average of a 0/1 reward (e.g. unavailability) is <code>steady-state-prob</code>. Parametric queries, game coalitions and the details of multi-objective objectives can be added in the model.json step.</p>
		<datalist id="prop-types">${types.map(t => `<option value="${t}">`).join("")}</datalist>
		<table class="submit-table"><thead><tr><th>Name</th><th>Type</th><th>Description</th><th></th></tr></thead><tbody>${rows}</tbody></table>
		<p><button type="button" class="linkbutton" data-add="properties">Add a property</button></p>`;
};

VIEWS.check = () => {
	const c = S.check;
	const list = (items, cls) => items.length ? `<ul class="${cls}">${items.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
	const body = !c ? `<p class="status">Checking…</p>`
		: `${c.errors.length ? `<p class="bad">${c.errors.length} error(s): these must be fixed before submitting.</p>` : `<p class="good">No errors.</p>`}
		${list(c.errors, "errors")}
		${c.warnings.length ? `<p class="note warn">${c.warnings.length} warning(s): not every warning needs a change, but read each one: most point to something missing or to a mistake.</p>` : c.errors.length ? "" : `<p class="good">No warnings.</p>`}
		${list(c.warnings, "warnings")}
		${(c.test_errors || []).length ? `<h2>Regression tests</h2><p class="bad">${c.test_errors.length} error(s) in the regression tests: fix them on the <a href="#tests" data-step="tests">Regression tests</a> page.</p>${list(c.test_errors, "errors")}` : ""}`;
	const bounds = S.info.storm ? `<h2>Out-of-bounds updates</h2>
		<p class="help">Builds each instance with Storm's strict checks (<code>check_bounds.py</code>), which find updates that leave a variable's range and probabilities that do not sum to 1.</p>
		${jobForm("bounds", 300, "4g")}${jobLog("bounds")}` : "";
	return `<h1>Check</h1>
		<p class="help">The property shapes and file sizes are derived (<code>update_derived.py</code>) and <code>validate.py --deep</code> checks the model, exactly as the maintainers do.</p>
		<p><button type="button" class="primary" data-action="check">Check again</button></p>
		${body}${bounds}`;
};

function stormMissing() {
	return `<p class="note">This needs Storm, which is in the helper's Docker image. Start the helper with
		<code>docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD:/work" ghcr.io/ahartmanns/qvbs-submit</code>
		(see "The submission helper" on the Contributing page of the QVBS website).
		You can also leave this step to the maintainers.</p>`;
}

function jobForm(kind, timeout, memory, extra = "") {
	const running = S.job && S.job.running;
	return `<div class="row job-form">
		<div class="field"><label for="t-${kind}">Time limit per run (s)</label><input id="t-${kind}" value="${timeout}" inputmode="numeric" size="6"></div>
		<div class="field"><label for="m-${kind}">Memory limit</label><input id="m-${kind}" value="${memory}" size="6"></div>
		${extra}
		<button type="button" class="primary" data-job="${kind}"${running ? " disabled" : ""}>${running ? "Running…" : "Start"}</button></div>`;
}

function jobLog(kind) {
	const j = S.job;
	if (!j || j.kind !== kind) return "";
	const done = !j.running ? (j.returncode === 0 ? `<p class="good">Done.${j.merged ? ` Added to model.json: characteristics of ${j.merged.characteristics} instance(s), reference results of ${j.merged["reference-results"]} instance(s)${j.merged.files ? `, ${j.merged.files} file(s) (step 1)` : ""}.` : ""}</p>`
		: `<p class="bad">The script ended with exit code ${j.returncode}.</p>`) : "";
	return `${done}<pre class="job-log" id="job-log">${esc(j.log)}</pre>`;
}

VIEWS.characteristics = () => {
	const applies = STAT_FIELDS.filter(f => statApplies(f, S.model.formalism));
	const manual = S.model.instances.map((inst, i) => (inst.characteristics || []).map((c, j) => [inst, i, c, j]).filter(([, , c]) => c.note !== COMPUTED)).flat();
	const cards = manual.map(([inst, i, c, j]) => {
		const base = `instances.${i}.characteristics.${j}`;
		const given = STAT_FIELDS.filter(f => f.key in c);
		const rows = given.map(f => `<tr><td title="${esc(f.desc)}">${esc(f.label)}${statApplies(f, S.model.formalism) ? "" : ` <span class="muted">(not for this model type)</span>`}</td>
			<td><input data-path="${base}.${f.key}" data-kind="value" value="${esc(c[f.key] ?? "")}" size="12" inputmode="${f.real ? "decimal" : "numeric"}" placeholder="${f.real ? "e.g. 0.25" : "e.g. 1024"}" aria-label="${esc(f.label)}"></td>
			<td><button type="button" class="linkbutton" data-remove="${base}.${f.key}">Remove</button></td></tr>`).join("");
		const left = applies.filter(f => !(f.key in c));
		const groups = [...new Set(left.map(f => f.group))];
		const add = left.length ? `<select data-add-stat="${base}" aria-label="Add a characteristic"><option value="">Add a characteristic…</option>
			${groups.map(g => `<optgroup label="${esc(g)}">${left.filter(f => f.group === g).map(f => `<option value="${f.key}" title="${esc(f.desc)}">${esc(f.label)}</option>`).join("")}</optgroup>`).join("")}</select>` : "";
		return `<fieldset class="filecard"><legend><span class="mono">${esc(inst.id)}</span></legend>
			<div class="grid2">
				${field(`${base}.tool`, { label: "Tool", required: true, placeholder: "e.g. PRISM" })}
				${field(`${base}.version`, { label: "Version", placeholder: "e.g. 4.8" })}
				${field(`${base}.date`, { label: "Date", pattern: defs().date.pattern, placeholder: "YYYY-MM-DD" })}
			</div>
			${rows ? `<table class="submit-table"><tbody>${rows}</tbody></table>` : `<p class="muted">No characteristics yet: add the ones you know.</p>`}
			<p class="row">${add} <button type="button" class="linkbutton" data-remove="${base}">Remove this entry</button></p>
		</fieldset>`;
	}).join("");
	const computed = characteristicsTableHtml(S.model.instances);
	const tool = S.model.instances.map(computedStats).find(Boolean);
	return `<h1>Characteristics</h1>
	<h2>Computed with Storm</h2>
	<p class="help">Storm builds each instance and computes its states, transitions, end components and the other characteristics shown on the website (<code>compute_characteristics.py</code>). Instances that do not finish within the limits are skipped; the maintainers can compute them later on a larger machine.</p>
	${S.info.storm ? jobForm("characteristics", 600, "8g") + jobLog("characteristics") : stormMissing()}
	${computed ? `<p class="help">Computed with ${esc(tool.tool)} (${esc(tool.version || "")}, ${esc(tool.date || "")}). Hover over a column for what it means; a dash means the analysis was skipped because the state space is too large.</p>${computed}`
		: `<p class="muted">Nothing computed yet.</p>`}
	<h2>Entered by hand</h2>
	<p class="help">Any characteristic you know from another tool, e.g. the number of states PRISM reports or the number of maximal end components, with the tool and version that computed them: one entry per instance and tool.
		The list offers the characteristics of the website that apply to this model type (hover for what each means). The website shows them when Storm has not computed an instance.</p>
	${cards}
	${S.model.instances.length ? `<p class="row"><select id="add-char-inst" aria-label="Instance">${S.model.instances.map((inst, i) => `<option value="${i}">${esc(inst.id)}</option>`).join("")}</select>
		<button type="button" class="linkbutton" data-action="add-char">Add characteristics for this instance</button></p>` : `<p class="muted">Add instances first (step 3).</p>`}`;
};

const MEDALS = { exact: "Gold", "interval-safe-rounding": "Gold", "interval-float": "Silver", analytical: "Bronze", claimed: "Bronze" };

/* A reference value as typed: a number, true/false, ∞, a rational a/b (exact), or an interval [l, u]. */
function parseResultValue(text) {
	const t = text.trim().replace(/\s+/g, " ");
	if (t === "") return { value: undefined };
	if (t === "true" || t === "false") return { value: t === "true" };
	if (/^(\+?∞|inf(inity)?)$/i.test(t)) return { value: "∞" };
	if (/^-(∞|inf(inity)?)$/i.test(t)) return { value: "-∞" };
	const q = /^(-?\d+) ?\/ ?(\d+)$/.exec(t);
	if (q) {
		if (/^0+$/.test(q[2])) return { error: true };
		return { value: { num: String(BigInt(q[1])), den: String(BigInt(q[2])), approx: Number(q[1]) / Number(q[2]) } };
	}
	const iv = /^\[ ?([^,\]]+) ?, ?([^\]]+) ?\]$/.exec(t);
	if (iv && !isNaN(Number(iv[1])) && !isNaN(Number(iv[2]))) return { value: { lower: Number(iv[1]), upper: Number(iv[2]) } };
	if (!isNaN(Number(t))) return { value: Number(t) };
	return { error: true };
}

function resultValueText(v) {
	if (v === undefined || v === null) return "";
	if (typeof v !== "object") return String(v);
	if ("num" in v) return `${v.num}/${v.den}`;
	if ("lower" in v) return `[${v.lower}, ${v.upper}]`;
	if ("points" in v) return `Pareto front, ${v.points.length} points`;
	if ("function" in v) return v.function;
	return JSON.stringify(v);
}

VIEWS.references = () => {
	const methods = defs()["reference-result"].properties.method.enum;
	const props = S.model.properties.map(p => p.name).filter(Boolean);
	const blocks = S.model.instances.map((inst, i) => {
		const results = inst["reference-results"] || [];
		const rows = results.map((r, j) => {
			const base = `instances.${i}.reference-results.${j}`;
			const medal = MEDALS[r.method];
			if (r.run) return `<tr><td class="mono">${esc(r.property)}</td><td class="mono">${esc(resultValueText(r.value))}</td><td>${esc(r.method)}${medal ? ` <span class="badge">${medal}</span>` : ""}</td>
				<td colspan="3">${esc([r.tool && r.tool.name, r.tool && r.tool.version].filter(Boolean).join(" "))}, ${esc(r.date || "")}; run <span class="mono">${esc(r.run)}</span></td>
				<td><button type="button" class="linkbutton" data-remove="${base}">Remove</button></td></tr>`;
			const editable = !(r.value && typeof r.value === "object" && ("points" in r.value || "function" in r.value));
			return `<tr><td><select data-path="${base}.property" data-kind="text" aria-label="Property"><option value="">—</option>${props.map(n => `<option${n === r.property ? " selected" : ""}>${esc(n)}</option>`).join("")}</select></td>
				<td>${editable ? `<input data-path="${base}.value" data-kind="result" value="${esc(resultValueText(r.value))}" placeholder="0.25, 1/4, [0.24, 0.26], ∞" aria-label="Value">` : `<span class="mono">${esc(resultValueText(r.value))}</span> <span class="help">(edit in model.json)</span>`}</td>
				<td><select data-path="${base}.method" data-kind="text" aria-label="Method"><option value="">—</option>${methods.map(m => `<option${m === r.method ? " selected" : ""}>${esc(m)}</option>`).join("")}</select>${medal ? ` <span class="badge">${medal}</span>` : ""}</td>
				<td>${field(`${base}.tool.name`, { bare: true, placeholder: "Tool" })}</td>
				<td>${field(`${base}.tool.version`, { bare: true, placeholder: "Version" })}</td>
				<td>${field(`${base}.date`, { bare: true, pattern: defs().date.pattern, placeholder: "YYYY-MM-DD" })}</td>
				<td><button type="button" class="linkbutton" data-remove="${base}">Remove</button></td></tr>
				<tr class="subrow"><td></td><td colspan="6"><details><summary>Precision, command and note</summary><div class="row">
					<div class="field"><label>Absolute precision</label><input data-path="${base}.precision.absolute" data-kind="value" value="${esc((r.precision || {}).absolute ?? "")}" placeholder="e.g. 1e-6"></div>
					<div class="field"><label>Relative precision</label><input data-path="${base}.precision.relative" data-kind="value" value="${esc((r.precision || {}).relative ?? "")}"></div>
					${field(`${base}.tool.variant`, { label: "Variant", type: "list", placeholder: "e.g. exact, sound" })}</div>
					${field(`${base}.tool.command`, { label: "Command" })}
					${field(`${base}.note`, { label: "Note" })}</details></td></tr>`;
		}).join("");
		return `<h3 class="mono">${esc(inst.id)}</h3>
			${rows ? `<div class="table-scroll"><table class="submit-table"><thead><tr><th>Property</th><th>Value</th><th>Method</th><th>Tool</th><th>Version</th><th>Date</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="muted">No reference results yet.</p>`}
			<p><button type="button" class="linkbutton" data-add-result="${i}">Add a reference result by hand</button></p>`;
	}).join("");
	return `<h1>Reference results</h1>
	<h2>Computed with Storm</h2>
	<p class="help">Storm computes each property of each instance (<code>compute_references.py</code>): exactly (Gold) by default, or with a sound floating-point method (Silver) for what exact runs cannot do in time. The runs are stored in <code>results/</code> and linked from the results. Your values are proposals: the maintainers may recompute them on their server.</p>
	${S.info.storm ? jobForm("references", 600, "8g", `<label class="check"><input type="checkbox" id="sound"> Sound (Silver) instead of exact</label>`) + jobLog("references") : stormMissing()}
	<h2>Per instance</h2>
	<p class="help">Add values you obtained otherwise, e.g. with another tool or analytically. Write the value as a number, <code>true</code>/<code>false</code>, <code>∞</code>, an exact rational <code>1/4</code>, or an interval <code>[0.24, 0.26]</code>. Choose the method honestly: the medal follows from it (exact or safely rounded: Gold; sound floating point: Silver; analytical or claimed: Bronze; unsound iteration or simulation: none).</p>
	${blocks || `<p class="muted">Add instances first (step 3).</p>`}`;
};

VIEWS.preview = () => {
	const ok = S.check && S.check.staged && !S.check.errors.length;
	if (isRegression()) {
		const ids = new Set(S.model.instances.map(i => i.id));
		const tests = S.tests.filter(t => ids.has(t.instance));
		const page = `/preview/regression.html${tests.length ? "#" + encodeURIComponent(tests[0].id) : ""}`;
		return `<h1>Preview</h1>
		<p class="help">The regression tests page as it will appear on the website, built from the last check. Run the check again after changes. The drawing of the model is made by the maintainers.</p>
		<p><button type="button" class="primary" data-action="preview">Check and refresh</button>
		${ok ? tests.map(t => `<a href="/preview/regression.html#${encodeURIComponent(t.id)}" target="_blank" rel="noopener">${esc(t.id)}</a>`).join(" ") : ""}</p>
		${!tests.length ? `<p class="note">No test uses this model yet: add one on the Regression tests page.</p>` : ""}
		${ok ? `<iframe class="preview" src="${page}" title="Preview of the regression tests page"></iframe>`
			: `<p class="note">The preview needs a model without errors (step 5).</p>`}`;
	}
	return `<h1>Preview</h1>
		<p class="help">The model page as it will appear on the website, built from the last check. Run the check again after changes.</p>
		<p><button type="button" class="primary" data-action="preview">Check and refresh</button>
		${ok ? `<a href="/preview/index.html#${encodeURIComponent(S.model.id)}" target="_blank" rel="noopener">Open in a new tab</a>` : ""}</p>
		${ok ? `<iframe class="preview" src="/preview/index.html#${encodeURIComponent(S.model.id)}" title="Preview of the model page"></iframe>`
			: `<p class="note">The preview needs a model without errors (step 5).</p>`}`;
};

VIEWS.export = () => cloneMode() ? submitView() : exportView();

/* Clone mode: the model is already in the clone; the contributor commits it and opens a pull request. */
function submitView() {
	const ok = S.check && !S.check.errors.length;
	const named = S.models.filter(m => m.id), ids = named.map(m => m.id);
	const branch = ids.length === 1 ? `add-${ids[0]}` : ids.length ? "add-models" : "add-tests";
	const sparse = S.models.filter(m => m.outside_sparse).map(m => `${modelsPath(m.collection)}/${m.folder}`);
	const used = [...new Set(named.map(m => m.collection || "benchmark"))];
	const paths = named.map(m => `${modelsPath(m.collection)}/${m.id}`).concat(used.map(c => `${modelsPath(c)}/index.json`),
		S.tests.length ? ["qvbs/regression/tests.json"] : [], S.newGroups.length ? ["qvbs/groups.json"] : []);
	const what = [ids.length ? (ids.length === 1 ? `the model ${ids[0]}` : `the models ${ids.join(", ")}`) : "", S.tests.length ? `${S.tests.length === 1 ? "a regression test" : `${S.tests.length} regression tests`}` : ""].filter(Boolean).join(" and ");
	const cmds = [
		...(sparse.length ? [`git sparse-checkout add ${sparse.join(" ")}`] : []),
		`git switch -c ${branch}`,
		`git add ${paths.join(" ")}`,
		`git commit -m "Add ${what}"`,
		`git push -u origin ${branch}`,
	];
	return `<h1>Submit</h1>
		<p>Your ${ids.length === 1 ? "model is" : `${ids.length} models are`} already in your clone: ${named.map(m => `<code>${modelsPath(m.collection)}/${esc(m.id)}/</code>`).join(", ")}, listed in ${used.map(c => `<code>${modelsPath(c)}/index.json</code>`).join(" and ")}${S.newGroups.length ? `, with the new groups in <code>qvbs/groups.json</code>` : ""}${S.tests.length ? `; your regression tests are at the end of <code>qvbs/regression/tests.json</code>` : ""}.</p>
		${S.tests.length || used.includes("regression") ? `<p class="help">The maintainers add the UMB files and the drawing of each regression model (<code>scripts/export_graphs.py</code>); the check's warnings about them are fine.</p>` : ""}
		${ok ? "" : `<p class="note">The last check found errors (or has not run yet): fix them first (step 5). Run the check last: it also fills in the property shapes and file sizes in <code>model.json</code>.</p>`}
		${S.model.instances.some(i => (i["reference-results"] || []).length) ? "" : `<p class="note warn">The model has no reference result yet. A submission needs at least one: compute them in step 7, or add values you obtained otherwise.</p>`}
		<h2>Open a pull request</h2>
		<p>Nothing has been sent anywhere. In the top folder of your clone (in your own terminal, not in the helper), commit in your full name and push to your fork:</p>
		<pre class="commands">${esc(cmds.join("\n"))}</pre>
		<p>Then open the pull request on GitHub from the branch <code>${esc(branch)}</code> of your fork. Several models from one source (e.g. a suite) may go into one pull request; otherwise submit one model at a time.</p>
		<p>Everything in the benchmark set is redistributed under CC-BY 4.0: confirm by email to the maintainers that you have the right to release the models under this licence.</p>
		<h2>Or email it</h2>
		<p>Without a pull request, email the .zip to the maintainers, with your full name and the email address of your GitHub account.</p>
		<p><a class="button" href="/api/export.zip${mq()}" download>Download this model</a></p>`;
}

/* Folder mode: the model leaves the helper as a .zip. */
function exportView() {
	const ok = S.check && !S.check.errors.length;
	const used = S.newGroups.filter(g => S.model.groups.includes(g.id));
	const named = S.models.filter(m => m.id);
	return `<h1>Export</h1>
		<p>The export is a .zip with <code>model.json</code> and every file it names, under <code>${modelsPath(collectionOf(S.folder))}/${esc(S.model.id || "…")}/</code>${used.length ? `, and <code>qvbs/groups.json</code> with the new groups the model uses (${used.map(g => `<code>${esc(g.id)}</code>`).join(", ")})` : ""}. Files in the folder that <code>model.json</code> does not name are left out.
			${S.tests.length && isRegression() ? `Your regression tests are in <code>qvbs/regression/new-tests.json</code>, for adding to <code>qvbs/regression/tests.json</code>.` : ""}</p>
		${ok ? "" : `<p class="note">The last check found errors (or has not run yet): fix them first (step 5).</p>`}
		${S.model.instances.some(i => (i["reference-results"] || []).length) ? "" : `<p class="note warn">The model has no reference result yet. A submission needs at least one: compute them in step 7, or add values you obtained otherwise.</p>`}
		<p><a class="button primary" href="/api/export.zip${mq()}" download>Download this model</a>
		${named.length > 1 ? ` <a class="button" href="/api/export.zip" download>Download all ${named.length} models</a> <span class="help">Check each model first (select it on the left).</span>` : ""}</p>
		<h2>Submitting</h2>
		<p>Nothing has been sent anywhere: submitting is your step, as described in the contributing guide.</p>
		<ul>
			<li>Open a pull request on GitHub: unpack the .zip in the root of your clone of the repository, add the model id${named.length > 1 ? "s" : ""} to the sorted list in <code>${modelsPath(collectionOf(S.folder))}/index.json</code>${S.tests.length ? ", move the tests of <code>new-tests.json</code> to the end of <code>qvbs/regression/tests.json</code>" : ""}, commit in your full name and push
				(started in the top folder of a clone instead of an empty folder, the helper does the unpacking and the list for you); or</li>
			<li>email the .zip to the maintainers, with your full name and the email address of your GitHub account.</li>
		</ul>
		<p>Several models from one source (e.g. a suite) may go into one submission; otherwise submit one model at a time.
			If your clone's <code>groups.json</code> changed since the helper was built, add the new groups to it by hand instead of replacing it.</p>
		<p>Everything in the benchmark set is redistributed under CC-BY 4.0: confirm in your email to the maintainers that you have the right to release the models under this licence.</p>`;
};

/* ------------------------------------------------------------ regression tests (regression/tests.json) */

/* The model of an instance id: the longest model id that is the instance id or its prefix up to a dot. */
function instanceModel(iid, ids) {
	const found = ids.filter(m => iid === m || iid.startsWith(m + "."));
	return found.length ? found.reduce((a, b) => b.length > a.length ? b : a) : null;
}

/* The instances and properties of the workspace's models, and of the benchmark models the tests name (clone mode). */
async function loadTestModels() {
	await flushSave();
	const out = {};
	for (const m of S.models.filter(m => m.id)) {
		try {
			const d = m.folder === S.folder ? { model: cleaned(S.model) } : await api("GET", `/api/draft?model=${encodeURIComponent(m.folder)}`);
			out[d.model.id] = { instances: d.model.instances || [], properties: d.model.properties || [], collection: m.collection };
		} catch (e) { /* a draft that does not load is left out */ }
	}
	for (const t of S.tests) {
		const mid = instanceModel(t.instance || "", S.info.benchmark_ids || []);
		if (!mid || out[mid] || instanceModel(t.instance || "", Object.keys(out))) continue;
		try {
			const b = await api("GET", `/api/benchmark-model?id=${encodeURIComponent(mid)}`);
			out[mid] = { instances: b.instances, properties: b.properties, collection: "benchmark", benchmark: true };
		} catch (e) {
			out[mid] = { instances: [], properties: [], collection: "benchmark", benchmark: true, missing: e.message };
		}
	}
	S.testModels = out;
}

function testField(i, key, opts = {}) {
	const t = S.tests[i], v = key.split(".").reduce((o, k) => o == null ? o : o[k], t);
	const id = `t-${i}-${key.replace(/\./g, "-")}`;
	const attrs = `id="${id}" data-tpath="${i}.${key}"${opts.pattern ? ` data-pattern="${esc(opts.pattern)}"` : ""}${opts.list ? ` list="${opts.list}"` : ""}`;
	const input = opts.type === "textarea" ? `<textarea ${attrs} rows="${opts.rows || 3}">${esc(v)}</textarea>`
		: opts.type === "select" ? `<select ${attrs}><option value="">—</option>${opts.options.map(o => `<option value="${esc(o)}"${o === v ? " selected" : ""}>${esc(o)}</option>`).join("")}</select>`
		: `<input ${attrs} value="${esc(v ?? "")}" placeholder="${esc(opts.placeholder || "")}">`;
	return `<div class="field"><label for="${id}">${esc(opts.label)}${opts.required ? " *" : ""}</label>${input}${opts.help ? `<div class="help">${opts.help}</div>` : ""}</div>`;
}

/* The expected value of a test: the exact reference result of its instance for its property, if there is one. */
function expectedOf(t) {
	const mid = instanceModel(t.instance || "", Object.keys(S.testModels));
	const m = mid && S.testModels[mid];
	const inst = m && m.instances.find(i => i.id === t.instance);
	if (!inst) return null;
	const results = (inst["reference-results"] || []).filter(r => r.property === t.property);
	return { results, exact: results.find(r => r.method === "exact") };
}

VIEWS.tests = () => {
	const challenges = S.info.groups.groups.filter(g => g.kind === "challenge");
	const instances = Object.entries(S.testModels).filter(([, m]) => !m.benchmark).flatMap(([, m]) => m.instances.map(i => i.id));
	const problems = S.check ? [...(S.check.test_errors || []).map(e => [e, "bad"]), ...(S.check.test_warnings || []).map(w => [w.includes("no drawing") ? w + " (fine: the maintainers make it)" : w, "warn"])] : [];
	const cards = S.tests.map((t, i) => {
		const mid = instanceModel(t.instance || "", Object.keys(S.testModels));
		const m = mid && S.testModels[mid];
		const props = m ? m.properties.map(p => p.name) : [];
		const exp = expectedOf(t);
		const expected = !t.instance ? "" : !m ? `<p class="note warn">No model of <code>${esc(t.instance)}</code> here${cloneMode() ? `: name an instance of your models, or of a benchmark model whose folder is in your clone (<code>git sparse-checkout add qvbs/models/&lt;model&gt;</code>, then reload this page)` : ": a test of an instance of the benchmark set needs the helper started in the top folder of a clone of the repository"}.</p>`
			: m.missing ? `<p class="note warn">${esc(m.missing)}: run <code>git sparse-checkout add qvbs/models/${esc(mid)}</code> in the top folder of your clone, then reload this page.</p>`
			: !m.instances.some(x => x.id === t.instance) ? `<p class="note warn">The model <code>${esc(mid)}</code> has no instance <code>${esc(t.instance)}</code>.</p>`
			: !t.property ? "" : exp && exp.exact ? `<p class="help">Expected value: <strong>${esc(resultValueText(exp.exact.value))}</strong>, the exact reference result of <code>${esc(t.instance)}</code> for <code>${esc(t.property)}</code>.</p>`
			: `<p class="note warn">The expected value is the exact reference result of <code>${esc(t.instance)}</code> for <code>${esc(t.property)}</code>, and it has ${exp && exp.results.length ? "none that is exact" : "none yet"}.${m.benchmark ? "" : " Compute it in step 7 of the model with Storm's exact engine."}</p>`;
		const pitfalls = (t.pitfalls || []).map((p, j) => `<tr><td><input data-tpath="${i}.pitfalls.${j}.value" data-tkind="value" value="${esc(resultValueText(p.value))}" size="12" placeholder="e.g. 0 or 1/4" aria-label="Wrong value"></td>
			<td><input data-tpath="${i}.pitfalls.${j}.cause" value="${esc(p.cause || "")}" placeholder="what makes a tool give this value" aria-label="Cause"></td>
			<td><button type="button" class="linkbutton" data-tremove="${i}.pitfalls.${j}">Remove</button></td></tr>`).join("");
		return `<fieldset class="filecard"><legend><span class="mono">${esc(t.id || "(no id)")}</span></legend>
			<div class="grid2">
				${testField(i, "id", { label: "Test id", required: true, pattern: "^[a-z0-9]+(-[a-z0-9]+)*$", help: "Lower case, words separated by -. Stable once published." })}
				${testField(i, "name", { label: "Name", required: true, placeholder: "e.g. Zero-reward end component", help: "A short title." })}
				${testField(i, "instance", { label: "Instance", required: true, list: "test-instances", placeholder: "e.g. my-model.3", help: `An instance of your models${cloneMode() ? ", or of the benchmark set (e.g. <code>haddad-monmege.20-0.7</code>; its model's folder must be in your clone)" : ""}.` })}
				${props.length ? testField(i, "property", { label: "Property", required: true, type: "select", options: props }) : testField(i, "property", { label: "Property", required: true, help: "A property of the instance's model." })}
			</div>
			${expected}
			<div class="field"><span class="label">Challenges *</span><div class="checks">${challenges.map(g => `<label title="${esc(g.description || "")}"><input type="checkbox" data-tchallenge="${i}" value="${esc(g.id)}"${(t.challenges || []).includes(g.id) ? " checked" : ""}> ${esc(g.name)}</label>`).join("")}</div>
				<div class="help">What the test is about. A new challenge can be proposed in step 2 of a model (Groups).</div></div>
			${testField(i, "checks", { label: "What it checks", required: true, type: "textarea", help: "What the test checks, and why a tool might get it wrong." })}
			<div class="field"><span class="label">Pitfalls</span>
				${pitfalls ? `<table class="submit-table"><thead><tr><th>Wrong value</th><th>Cause</th><th></th></tr></thead><tbody>${pitfalls}</tbody></table>` : ""}
				<button type="button" class="linkbutton" data-taddpitfall="${i}">Add a typical wrong answer</button>
				<div class="help">Typical wrong answers, so that a tool author who gets one knows the likely cause. Tools that give them are not named.</div></div>
			${testField(i, "semantics", { label: "Semantics", type: "textarea", rows: 2, help: "The convention the expected value assumes, where tools differ (optional)." })}
			<div class="grid2">
				${testField(i, "origin.description", { label: "Origin", placeholder: "e.g. a bug report", help: "Where the test comes from (optional)." })}
				${testField(i, "origin.url", { label: "Origin link", placeholder: "https://…" })}
				${testField(i, "submitter.name", { label: "Submitter", required: true })}
				${testField(i, "submitter.email", { label: "Submitter's email" })}
				${testField(i, "added", { label: "Added", required: true, pattern: "^\\d{4}-\\d{2}-\\d{2}$", placeholder: "YYYY-MM-DD" })}
			</div>
			<p><button type="button" class="linkbutton" data-tremove="${i}">Remove this test</button></p>
		</fieldset>`;
	}).join("");
	const missing = cloneMode() && S.info.tests_missing ? `<p class="note warn">Your clone has no <code>qvbs/regression/tests.json</code>. In the top folder of the clone, run
		<code>${esc(S.info.sparse_add)}</code> (this gets the shared files, the model lists and the tests, not the models), then reload this page.</p>` : "";
	return `<h1>Regression tests</h1>${missing}
		<p>A regression test names an instance and a property; the expected value is the instance's exact reference result for the property.
			Write what the test checks and the typical wrong answers. ${cloneMode() ? "Your tests are added at the end of <code>qvbs/regression/tests.json</code> in your clone; the other tests stay as they are." : "Your tests are exported with the models, for the maintainers to add to <code>regression/tests.json</code>."}</p>
		${problems.length ? `<h2>From the last check</h2>${problems.map(([p, c]) => `<ul class="${c === "bad" ? "errors" : "warnings"}"><li>${esc(p)}</li></ul>`).join("")}` : ""}
		<datalist id="test-instances">${instances.map(x => `<option value="${esc(x)}">`).join("")}</datalist>
		${cards || `<p class="muted">No tests yet.</p>`}
		<p><button type="button" class="linkbutton" data-action="add-test">Add a test</button>
			${S.tests.length && S.model ? ` <button type="button" class="primary" data-action="check-tests"${S.checking ? " disabled" : ""}>${S.checking ? "Checking…" : "Check"}</button> <span class="help">Checks the tests with the model selected on the left.</span>` : ""}</p>`;
};

/* An edit on the tests page; full: also re-render (a select or a changed instance changes what the page offers). */
function testInput(el, full) {
	const [i, ...rest] = el.dataset.tpath.split(".");
	const t = S.tests[Number(i)], key = rest.join(".");
	let v = el.value;
	if (el.dataset.tkind === "value") {
		const r = parseResultValue(v);
		el.classList.toggle("invalid", !!r.error);
		if (r.error) return;
		v = r.value && typeof r.value === "object" && "approx" in r.value ? { num: r.value.num, den: r.value.den } : r.value;
	} else markValidity(el);
	const auto = new RegExp(`^${defaultTestId(t)}(-\\d+)?$`).test(t.id);  // an id the contributor did not write follows the instance and property
	const keys = key.split(".");
	let o = t;
	for (const k of keys.slice(0, -1)) o = o[k] = o[k] || (/^\d+$/.test(k) ? [] : {});
	o[keys[keys.length - 1]] = v;
	if (auto && (key === "instance" || key === "property")) uniqueTestId(t);
	saveTests();
	if (full && (key === "instance" || el.tagName === "SELECT")) {
		const known = instanceModel(t.instance || "", Object.keys(S.testModels));
		(known ? Promise.resolve() : loadTestModels()).then(() => {
			const mid = instanceModel(t.instance || "", Object.keys(S.testModels));
			const props = mid ? S.testModels[mid].properties.map(p => p.name) : [];
			if (key === "instance" && props.length && !props.includes(t.property)) {  // a property of the model before
				t.property = "";
				if (auto) uniqueTestId(t);
				saveTests();
			}
			render();
		});
	}
}

/* The id a new test gets: <instance>-<property>, in lower case with -. */
const defaultTestId = (t, n = 1) => ([t.instance, t.property].filter(Boolean).join("-").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "test") + (n > 1 ? `-${n}` : "");
function uniqueTestId(t) {
	let n = 1;
	while (S.tests.some(x => x !== t && x.id === defaultTestId(t, n))) n++;
	t.id = defaultTestId(t, n);
	return t.id;
}

/* Optional fields that are empty are left out of the saved tests, and the fields follow the order of the schema. */
const TEST_KEYS = ["id", "name", "challenges", "instance", "property", "checks", "pitfalls", "semantics", "origin", "drawing-parameters", "submitter", "added"];
function cleanedTests() {
	return S.tests.map(t => {
		const c = Object.fromEntries([...TEST_KEYS.filter(k => k in t), ...Object.keys(t).filter(k => !TEST_KEYS.includes(k))].map(k => [k, JSON.parse(JSON.stringify(t[k] ?? null))]));
		for (const k of ["semantics"]) if (!c[k]) delete c[k];
		if (c.origin) { if (!c.origin.url) delete c.origin.url; if (!c.origin.description && !c.origin.url) delete c.origin; }
		if (c.submitter && !c.submitter.email) delete c.submitter.email;
		if (c.pitfalls) { c.pitfalls = c.pitfalls.filter(p => p.value !== undefined || p.cause); if (!c.pitfalls.length) delete c.pitfalls; }
		return c;
	});
}

let testsTimer = null;
function saveTests() {
	$("#save-state").textContent = "Saving…";
	clearTimeout(testsTimer);
	testsTimer = setTimeout(async () => {
		testsTimer = null;
		try {
			await api("PUT", "/api/tests", cleanedTests());
			$("#save-state").textContent = cloneMode() ? "Saved in qvbs/regression/tests.json" : "Saved";
			renderNav();
		} catch (e) {
			$("#save-state").textContent = `Not saved: ${e.message}`;
		}
	}, 400);
}

function addTest() {
	const own = Object.entries(S.testModels).filter(([, m]) => !m.benchmark);
	const [, m] = own.find(([id]) => id === (S.model || {}).id) || own.find(([, x]) => x.collection === "regression") || own[0] || [null, null];
	const inst = m && m.instances[0], prop = m && m.properties.find(p => !S.tests.some(t => t.instance === inst.id && t.property === p.name));
	const submitter = (S.model && S.model.submitter && S.model.submitter.name) ? { name: S.model.submitter.name, email: S.model.submitter.email || "" } : { name: "", email: "" };
	const t = { id: "", name: "", challenges: [], instance: inst ? inst.id : "", property: prop ? prop.name : "", checks: "", pitfalls: [], semantics: "",
		origin: { description: "", url: "" }, submitter, added: S.info.today };
	uniqueTestId(t);
	S.tests.push(t);
	saveTests();
	render();
}

VIEWS.json = () => `<h1>model.json</h1>
	<p class="help">The whole file, for what the form does not cover (conversion details, property files, parametric queries, objectives, links to large files, …). The fields are documented in <code>schema/model.schema.json</code>.</p>
	<textarea id="json-editor" class="mono" rows="30" spellcheck="false">${esc(JSON.stringify(cleaned(S.model), null, "\t"))}</textarea>
	<p><button type="button" class="primary" data-action="apply-json">Apply</button> <span id="json-state" class="help"></span></p>`;

// ------------------------------------------------------------ actions

/* Merge what the JANI files say into the draft, adding only what is missing. */
/* Read the files (/api/analyse): add what is new, and bring what the JANI files determine up to date (requires and
 * properties of a JANI file, the model type, property types outside the choice the JANI property leaves). quiet: on
 * load and after file changes, with a note only if something changed. */
async function analyse(show = true, quiet = false) {
	if (S.folder === null || !S.model) return;
	const a = await api("POST", `/api/analyse${mq()}`);
	S.analysis = a;
	if (a.files) S.files = a.files;
	const known = S.knownFiles, fresh = name => known && !known.has(name);
	S.knownFiles = new Set(S.files.map(f => f.name));
	const m = S.model, added = [], updated = [];
	const errors = a.jani.filter(j => j.error).map(j => `${j.file}: ${j.error}`);
	const allowed = allowedFormalisms();
	if (allowed.length && !allowed.includes(m.formalism)) {
		const old = m.formalism;
		m.formalism = allowed[0];
		(old ? updated : added).push(`model type ${m.formalism}`);
	}
	for (const j of a.jani.filter(j => !j.error)) {
		const listed = m.files.find(f => f.file === j.file);
		if (listed && !((listed.original || {}).files || []).length && !helperMade(listed)) {  // e.g. the Modest file added after the JANI file
			const origs = a.others.filter(o => o["original-of"] === j.file);
			if (origs.length && origs.every(o => fresh(o.file))) {
				listed.original = { language: (listed.original || {}).language || origs.find(o => o.language)?.language || "", files: origs.map(o => o.file) };
				updated.push(`original files of ${j.file}`);
			}
		}
		if (listed) {
			const props = j.properties.map(p => p.name);
			if (JSON.stringify(listed.requires) !== JSON.stringify(j.requires)) { listed.requires = j.requires; updated.push(`requires of ${j.file}`); }
			if (JSON.stringify(listed.properties) !== JSON.stringify(props)) { listed.properties = props; updated.push(`properties of ${j.file}`); }
		}
		for (const p of j.properties) {
			const q = m.properties.find(x => x.name === p.name);
			if (q && p.types.length && !p.types.includes(q.type)) { q.type = p.type; updated.push(`type of ${p.name}`); }
		}
		if (!listed) {
			const origs = a.others.filter(o => o["original-of"] === j.file);
			const f = { file: j.file, format: "jani", requires: j.requires, properties: j.properties.map(p => p.name) };
			if (origs.length) f.original = { language: origs.find(o => o.language)?.language || "", files: origs.map(o => o.file) };
			m.files.push(f);
			added.push(`file ${j.file}`);
		}
		for (const c of j.constants) S.janiTypes[c.name] = c.type;
		for (const p of m.parameters) if (j.constants.some(c => c.name === p.name) && !janiKinds().includes(p.kind)) {
			p.kind = "open";  // an open constant of a JANI file is set by the tool (or, in a parametric model, may stay symbolic)
			updated.push(`kind of ${p.name}`);
		}
		for (const c of j.constants) if (!m.parameters.some(p => p.name === c.name)) {
			// the type is left to the contributor (e.g. "positive integer", not the JANI type "integer"), except Boolean
			m.parameters.push({ name: c.name, kind: "open", type: c.type === "Boolean" ? "Boolean" : "", description: "" });
			added.push(`parameter ${c.name}`);
		}
		for (const p of j.properties) if (!m.properties.some(q => q.name === p.name)) {
			const prop = { name: p.name, type: p.type || "", description: p.description || "" };
			if (p.objectives && p.objectives.length) prop.objectives = p.objectives.map((o, k) => Object.assign({ description: `objective ${k + 1}` }, o));
			m.properties.push(prop);
			added.push(`property ${p.name}`);
		}
	}
	for (const u of a.umb || []) if (!m.files.some(f => f.file === u.file)) {
		const f = { file: u.file, format: "umb", requires: ["umb"], properties: [] };
		if (u["derived-from"]) f["derived-from"] = u["derived-from"];
		const vals = valuesFromName(u.file, valued());
		if (vals) f["file-parameter-values"] = vals;
		m.files.push(f);
		added.push(`file ${u.file}`);
	}
	// A model without parameters has one instance, with all its files; files named <id>.<value>-… have file parameters still to add.
	const local = m.files.filter(f => f.file).map(f => f.file);
	const valueNames = local.some(n => m.id && n.startsWith(m.id + ".") && n.replace(/(\.dc)?\.[^.]+$/, "") !== m.id);
	if (!m.parameters.length && local.length && !valueNames && !errors.length) {
		if (!m.instances.length) {
			m.instances.push({ id: m.id, parameters: {}, files: local });
			added.push(`instance ${m.id || "(the model id)"}`);
		} else if (m.instances.length === 1 && !Object.keys(m.instances[0].parameters || {}).length) {
			const inst = m.instances[0], missing = local.filter(n => !(inst.files || []).includes(n));
			if (missing.length) { inst.files = (inst.files || []).concat(missing); updated.push(`files of instance ${autoInstanceId(inst)}`); }
		}
	}
	if (added.length || updated.length) save();
	if (!quiet || added.length || updated.length || errors.length)
		S.note = (added.length ? `Added: ${esc(added.join(", "))}.` : quiet ? "" : "Nothing new found in the files.") +
			(updated.length ? `${added.length || !quiet ? " " : ""}Updated from the files: ${esc(updated.join(", "))}.` : "") + (errors.length ? ` <span class="bad">${esc(errors.join("; "))}</span>` : "") +
			(added.some(a => a.startsWith("parameter")) ? " Describe the parameters and their types (step 3)." : "") +
			(added.some(a => a.startsWith("property")) ? " Describe the properties (step 4)." : "");
	if (show) render();
}

async function runCheck() {
	if (S.checking) return;
	S.checking = true;
	S.check = null;
	if (S.step === "check") render();
	try {
		await flushSave();
		S.check = await api("POST", `/api/check${mq()}`);
		if (cloneMode()) await reload();  // the check wrote the property shapes and file sizes into model.json
	} catch (e) {
		S.check = { errors: [e.message], warnings: [], staged: false };
	} finally {
		S.checking = false;
	}
	if (["check", "preview", "export"].includes(S.step)) render();
}

async function flushSave() {
	if (saveTimer) {
		clearTimeout(saveTimer);
		saveTimer = null;
		await api("PUT", `/api/draft${mq()}`, cleaned(S.model));
		$("#save-state").textContent = savedIn();
	}
}

async function startJob(kind) {
	await flushSave();
	const body = { kind, timeout: Number($(`#t-${kind}`).value), memory: $(`#m-${kind}`).value.trim(), sound: !!($("#sound") || {}).checked };
	try {
		S.job = await api("POST", `/api/job${mq()}`, body);
	} catch (e) {
		S.note = `<span class="bad">${esc(e.message)}</span>`;
		return render();
	}
	render();
	pollJob();
}

async function pollJob() {
	S.job = await api("GET", "/api/job");
	const log = $("#job-log");
	if (log && S.job.running) {
		log.textContent = S.job.log;
		log.scrollTop = log.scrollHeight;
	}
	if (S.job.running) return setTimeout(pollJob, 1000);
	if (S.job.merged && S.model && S.job.model === S.model.id) { await reload(); S.check = null; }
	render();
}

async function upload(files) {
	for (const f of files) {
		try {
			const d = await api("POST", `/api/upload?name=${encodeURIComponent(f.name)}${mq("&")}`, f, true);
			S.files = d.files;
		} catch (e) {
			S.note = `<span class="bad">${esc(f.name)}: ${esc(e.message)}</span>`;
		}
	}
	await analyse(false, true).catch(() => {});
	render();
}

/* The instance id follows from the model id and the parameter values: <model>.<value>-<value>-…, in declaration order. */
function autoInstanceId(inst, m = S.model) {
	const vals = valued(m).map(p => (inst.parameters || {})[p.name]).filter(v => v !== undefined && v !== "");
	return [m.id, vals.join("-")].filter(Boolean).join(".");
}

const valued = (m = S.model) => m.parameters.filter(p => p.kind !== "symbolic" && p.name);

/* The parameters a file fixes: all of them for a UMB file, the file parameters for others. */
const fixedBy = f => f.format === "umb" ? valued() : valued().filter(p => p.kind === "file");

/* Parameter values from a file name <id>.<value>-<value>-….<ext> (values of the parameters in declaration order). */
function valuesFromName(name, params) {
	if (!params.length) return null;
	const stem = name.replace(/\.gz$/, "").replace(/\.[^.]+$/, "");
	for (let i = stem.indexOf("."); i >= 0; i = stem.indexOf(".", i + 1)) {
		const parts = stem.slice(i + 1).split("-");
		if (parts.length === params.length && parts.every(x => x !== "")) return Object.fromEntries(params.map((p, k) => [p.name, parseValue(parts[k])]));
	}
	return null;
}

/* Whether a file can realise an instance: the values it fixes agree with the instance's. */
const fitsInstance = (f, inst) => Object.entries(f["file-parameter-values"] || {}).every(([k, v]) => inst.parameters[k] === undefined || inst.parameters[k] === v);

const sameValues = (a, b) => { const ka = Object.keys(a), kb = Object.keys(b); return ka.length === kb.length && ka.every(k => a[k] === b[k]); };

/* Fill in the values of files from their names, add an instance for every file that fixes all parameters, and link
 * every file to the instances it fits (files that fix nothing, e.g. a JANI file with only open parameters, fit all). */
function instancesFromFiles() {
	const m = S.model, all = valued(), done = [];
	if (!all.length) return "The model has no parameters: add one instance without values.";
	for (const f of m.files.filter(f => f.file)) {
		const want = fixedBy(f), have = f["file-parameter-values"] || {};
		if (want.length && want.some(p => have[p.name] === undefined)) {
			const vals = valuesFromName(f.file, want);
			if (vals) { f["file-parameter-values"] = Object.assign({}, vals, have); done.push(`values of ${f.file}`); }
		}
	}
	for (const f of m.files.filter(f => f.file)) {
		const vals = f["file-parameter-values"] || {};
		if (!all.every(p => vals[p.name] !== undefined)) continue;
		const params = Object.fromEntries(all.map(p => [p.name, vals[p.name]]));
		if (!m.instances.some(i => sameValues(i.parameters, params))) {
			m.instances.push({ id: "", parameters: params, files: [] });
			done.push(`instance ${autoInstanceId({ parameters: params })}`);
		}
	}
	let links = 0;
	for (const inst of m.instances) {
		if (!all.every(p => inst.parameters[p.name] !== undefined)) continue;
		inst.files = inst.files || [];
		for (const f of m.files.filter(f => f.file && fitsInstance(f, inst) && !inst.files.includes(f.file))) { inst.files.push(f.file); links++; }
		inst.id = autoInstanceId(inst);
	}
	if (links) done.push(`${links} link(s) from instances to files`);
	return done.length ? `Added: ${esc(done.join(", "))}.` : "Nothing new found in the files: give the values of the files above, or add instances by hand.";
}

async function selectModel(folder, step) {
	await flushSave();
	S.folder = folder;
	sessionStorage.setItem("qvbs.submit.model", folder);
	S.check = null;
	S.note = "";
	S.addingGroup = null;
	$("#save-state").textContent = "";
	await reload();
	S.analysis = null;
	await analyse(false, true).catch(() => {});
	if (step || S.step === "newmodel") S.step = step || "files";
	history.replaceState(null, "", "#" + S.step);
	render();
}

async function createModel() {
	const name = $("#nm-id").value.trim();
	try {
		const d = await api("POST", "/api/models", { name, copy_from: ($("#nm-copy") || {}).value || "", collection: S.newKind || "benchmark" });
		S.models = d.models;
		await selectModel(d.folder, "files");
		S.note = `Created the model ${esc(name)} in the folder ${esc(d.folder)}. Add its files.`;
		render();
	} catch (e) {
		S.note = `<span class="bad">${esc(e.message)}</span>`;
		render();
	}
}

async function addGroup() {
	const kind = S.addingGroup, name = $("#ng-name").value.trim(), id = `${kind}:${slug(name)}`;
	const problem = !name || !slug(name) ? "Give the new group a name." : S.info.groups.groups.some(g => g.id === id) ? `There is already a group ${id}: choose it instead, or use another name.` : "";
	if (problem) { S.note = `<span class="bad">${esc(problem)}</span>`; return render(); }
	const g = { id, kind, name };
	for (const [key, el] of [["description", "#ng-desc"], ["url", "#ng-url"], ["parent", "#ng-parent"]]) {
		const v = ($(el) || {}).value;
		if (v && v.trim()) g[key] = v.trim();
	}
	S.newGroups.push(g);
	await saveGroups(true);
	S.model.groups.push(id);
	S.addingGroup = null;
	S.note = `Added the new group ${esc(id)} and chose it for this model.`;
	save();
	render();
}

const TEMPLATES = {
	authors: () => ({ name: "", email: "" }),
	references: () => "",
	parameters: () => ({ name: "", kind: "file", type: "", description: "" }),
	properties: () => ({ name: "", type: "", description: "" }),
	instances: () => ({ id: "", parameters: {}, files: S.model.files.filter(f => f.file && f.format === "jani").slice(0, 1).map(f => f.file) }),
};

// ------------------------------------------------------------ events

document.addEventListener("input", e => {
	const el = e.target;
	if (el.id === "group-filter") {
		S.groupFilter = el.value;
		const pos = el.selectionStart;
		render();
		const again = $("#group-filter");
		again.focus();
		again.setSelectionRange(pos, pos);
		return;
	}
	if (el.id === "ng-name") {
		$("#ng-id").textContent = `${S.addingGroup}:${slug(el.value) || "…"}`;
		return;
	}
	if (el.id === "nm-id") return markValidity(el);
	if (el.dataset.ngroup) {
		const [i, key] = el.dataset.ngroup.split(".");
		const ng = S.newGroups[Number(i)];
		if (el.value) ng[key] = el.value; else delete ng[key];
		const shown = S.info.groups.groups.find(x => x.id === ng.id);
		if (shown) Object.assign(shown, { [key]: el.value });
		return saveGroups();
	}
	if (el.dataset.tpath) return testInput(el, false);
	if (!el.dataset.path) return;
	if (el.dataset.kind === "result") {
		const r = parseResultValue(el.value);
		el.classList.toggle("invalid", !!r.error);
		if (r.error) return;
		setPath(S.model, el.dataset.path, r.value);
		return save();
	}
	markValidity(el);
	const m = /^instances\.(\d+)\.parameters\./.exec(el.dataset.path);
	const inst = m && S.model.instances[Number(m[1])];
	setPath(S.model, el.dataset.path, readInput(el));
	if (inst) {
		inst.id = autoInstanceId(inst);
		const cell = document.getElementById(`inst-id-${m[1]}`);
		if (cell) cell.textContent = inst.id;
	}
	if (el.dataset.path === "id") for (const i of S.model.instances) i.id = autoInstanceId(i);
	save();
});

document.addEventListener("change", e => {
	const el = e.target;
	if (el.id === "upload") return upload([...el.files]);
	if (el.id === "umb-jani") { S.umbJani = el.value; return render(); }
	if (el.dataset.lang !== undefined) {  // the original language of a file: a language group, none, or another one
		const i = Number(el.dataset.lang), f = S.model.files[i];
		if (el.value === "__other") S.otherLanguage.add(i); else S.otherLanguage.delete(i);
		f.original = f.original || { language: "", files: [] };
		f.original.language = el.value === "__other" ? "" : el.value;
		if (!f.original.language && !(f.original.files || []).length) delete f.original;
		syncLanguage(true);
		save();
		render();
		if (el.value === "__other") { const t = document.querySelector(`[data-path="files.${i}.original.language"]`); if (t) t.focus(); }
		return;
	}
	if (el.name === "nm-kind") { S.newKind = el.value; const id = ($("#nm-id") || {}).value; render(); if (id) $("#nm-id").value = id; return; }
	if (el.dataset.tpath) return testInput(el, true);
	if (el.dataset.tchallenge) {
		const t = S.tests[Number(el.dataset.tchallenge)];
		const set = new Set(t.challenges || []);
		el.checked ? set.add(el.value) : set.delete(el.value);
		t.challenges = [...set];
		return saveTests();
	}
	if (el.dataset.original !== undefined) {
		const f = S.model.files[Number(el.dataset.original)];
		f.original = f.original || { language: "", files: [] };
		const set = new Set(f.original.files || []);
		el.checked ? set.add(el.value) : set.delete(el.value);
		f.original.files = [...set];
		if (!f.original.files.length && !f.original.language) delete f.original;
		save();
	}
	if (el.dataset.convInput !== undefined) {
		const f = S.model.files[Number(el.dataset.convInput)];
		f.conversion = f.conversion || {};
		const set = new Set(f.conversion.inputs || []);
		el.checked ? set.add(el.value) : set.delete(el.value);
		f.conversion.inputs = [...set];
		save();
	}
	if (el.dataset.instFile !== undefined) {
		const inst = S.model.instances[Number(el.dataset.instFile)];
		const set = new Set(inst.files || []);
		el.checked ? set.add(el.value) : set.delete(el.value);
		inst.files = [...set];
		save();
	}
	if (/^files\.\d+\.original\.language$/.test(el.dataset.path || "")) { syncLanguage(true); save(); }
	if (el.dataset.addStat && el.value) {  // a characteristic entered by hand: an empty row to fill in
		setPath(S.model, `${el.dataset.addStat}.${el.value}`, null);
		render();
		const input = document.querySelector(`[data-path="${el.dataset.addStat}.${el.value}"]`);
		if (input) input.focus();
		return;
	}
	if (el.tagName === "SELECT" && el.dataset.path) render();
});

document.addEventListener("click", async e => {
	const t = e.target.closest("button, a");
	if (!t) return;
	if (t.dataset.step) return go(t.dataset.step);
	if (t.dataset.reconvert !== undefined) return reconvert(S.model.files[Number(t.dataset.reconvert)]);
	if (t.dataset.taddpitfall !== undefined) {
		const test = S.tests[Number(t.dataset.taddpitfall)];
		(test.pitfalls = test.pitfalls || []).push({ value: undefined, cause: "" });
		return render();
	}
	if (t.dataset.tremove !== undefined) {
		const [i, ...rest] = t.dataset.tremove.split(".");
		if (!rest.length) S.tests.splice(Number(i), 1);
		else S.tests[Number(i)].pitfalls.splice(Number(rest[1]), 1);
		saveTests();
		return render();
	}
	if (t.dataset.model !== undefined) return selectModel(t.dataset.model);
	if (t.dataset.addResult !== undefined) {
		const inst = S.model.instances[Number(t.dataset.addResult)];
		const taken = new Set((inst["reference-results"] || []).map(r => r.property));
		const prop = S.model.properties.map(p => p.name).find(n => n && !taken.has(n)) || "";
		(inst["reference-results"] = inst["reference-results"] || []).push({ property: prop, method: "", tool: { name: "" }, date: S.info.today });
		save();
		return render();
	}
	if (t.dataset.newGroup) {
		S.addingGroup = t.dataset.newGroup;
		render();
		return $("#ng-name").focus();
	}
	if (t.dataset.removeGroup !== undefined) {
		const ng = S.newGroups[Number(t.dataset.removeGroup)];
		if (!confirm(`Remove the new group ${ng.id}? Other models in this folder that chose it must drop it too.`)) return;
		S.newGroups.splice(Number(t.dataset.removeGroup), 1);
		S.model.groups = S.model.groups.filter(g => g !== ng.id);
		await saveGroups(true);
		save();
		return render();
	}
	if (t.dataset.group) {
		const g = t.dataset.group, set = new Set(S.model.groups);
		set.has(g) ? set.delete(g) : set.add(g);
		S.model.groups = [...set];
		save();
		return render();
	}
	if (t.dataset.add) {
		const list = getPath(S.model, t.dataset.add) || [];
		list.push(TEMPLATES[t.dataset.add]());
		setPath(S.model, t.dataset.add, list);
		save();
		return render();
	}
	if (t.dataset.remove) {
		setPath(S.model, t.dataset.remove, undefined);
		save();
		return render();
	}
	if (t.dataset.deleteFile) {
		if (!confirm(`Remove ${t.dataset.deleteFile} from the model folder?`)) return;
		const d = await api("DELETE", `/api/file?name=${encodeURIComponent(t.dataset.deleteFile)}${mq("&")}`);
		S.files = d.files;
		await analyse(false, true).catch(() => {});
		return render();
	}
	if (t.dataset.job) return startJob(t.dataset.job);
	if (t.dataset.suggestConversion !== undefined) {
		const f = S.model.files[Number(t.dataset.suggestConversion)];
		S.note = suggestConversion(f) ? `Suggested how ${esc(f.file)} was made: check it against what you actually ran, and add the tool's version.`
			: `No suggestion for ${esc(f.file)}: name its original files (PRISM or Modest) or the file it was derived from first.`;
		save();
		return render();
	}
	const action = t.dataset.action;
	if (action === "create-model") return createModel();
	if (action === "add-test") return addTest();
	if (action === "check-tests") {
		if (testsTimer) { clearTimeout(testsTimer); testsTimer = null; await api("PUT", "/api/tests", cleanedTests()); }
		const run = runCheck();
		render();
		await run;
		return render();
	}
	if (action === "add-char") {
		const inst = S.model.instances[Number($("#add-char-inst").value)];
		(inst.characteristics = inst.characteristics || []).push({ tool: "", version: "", date: S.info.today });
		save();
		return render();
	}
	if (action === "add-group") return addGroup();
	if (action === "cancel-group") { S.addingGroup = null; return render(); }
	if (action === "make-umb") return makeUmbs(false);
	if (action === "make-umbs") return makeUmbs(true);
	if (action === "convert") return convert().catch(err => { S.converting = false; S.note = `<span class="bad">${esc(err.message)}</span>`; render(); });
	if (action === "analyse") return analyse().catch(err => { S.note = `<span class="bad">${esc(err.message)}</span>`; render(); });
	if (action === "check") return runCheck();
	if (action === "instances-from-files") { S.note = instancesFromFiles(); save(); return render(); }
	if (action === "preview") { await runCheck(); return render(); }
	if (action === "apply-json") {
		try {
			S.model = JSON.parse($("#json-editor").value);
			await api("PUT", `/api/draft${mq()}`, S.model);
			await reload();
			$("#json-state").textContent = "Applied and saved.";
		} catch (err) {
			$("#json-state").textContent = `Not applied: ${err.message}`;
		}
	}
});

document.addEventListener("dragover", e => { if (e.target.closest("#dropzone")) { e.preventDefault(); e.target.closest("#dropzone").classList.add("over"); } });
document.addEventListener("dragleave", e => { const z = e.target.closest("#dropzone"); if (z) z.classList.remove("over"); });
document.addEventListener("drop", e => {
	const z = e.target.closest("#dropzone");
	if (!z) return;
	e.preventDefault();
	z.classList.remove("over");
	upload([...e.dataTransfer.files]);
});

// files copied into the model folder while the page was in the background
window.addEventListener("focus", () => { if (S.step === "files") refreshFiles(); });

async function init() {
	try {
		S.info = await api("GET", "/api/info");
		S.models = S.info.models;
		S.newGroups = S.info.groups.groups.filter(g => g.new).map(({ new: _, ...g }) => g);
		S.tests = S.info.tests || [];
		const remembered = sessionStorage.getItem("qvbs.submit.model");
		S.folder = S.models.some(m => m.folder === remembered) ? remembered : S.models.length ? S.models[0].folder : null;
		await reload();
		await analyse(false, true).catch(() => {});
	} catch (e) {
		$("#step").innerHTML = `<p class="status">Could not reach the helper's server: ${esc(e.message)}</p>`;
		return;
	}
	const fromHash = location.hash.slice(1);
	if (STEPS.some(([k]) => k === fromHash) || ["newmodel", "tests"].includes(fromHash)) S.step = fromHash;
	if (S.step === "tests") await loadTestModels().catch(() => {});
	S.job = await api("GET", "/api/job");
	render();
	if (S.job.running) pollJob();
}

init();
