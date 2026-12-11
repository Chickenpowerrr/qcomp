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
	const prune = o => { for (const [k, v] of Object.entries(o)) if (v === "" || v === undefined || (Array.isArray(v) && !v.length)) delete o[k]; };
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

const savedIn = () => `Saved in ${S.info.work}${S.folder === "." ? "" : "/" + S.folder}/model.json`;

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
	for (const k of ["authors", "references", "groups", "parameters", "properties", "files", "instances"]) S.model[k] = S.model[k] || [];
	if (!S.model.authors.length) S.model.authors.push({ name: "", email: "" });
	S.model.submitter = S.model.submitter || { name: "", email: "" };
	S.model.original = S.model.original || { language: "" };
}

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
	const models = S.models.map(m => `<button type="button" data-model="${esc(m.folder)}"${m.folder === S.folder && S.step !== "newmodel" ? ' aria-current="true"' : ""}>
		<span class="mono">${esc(m.id || folderLabel(m.folder))}</span></button>`).join("");
	const steps = S.model ? `<div class="nav-title">Steps for <span class="mono">${esc(S.model.id || folderLabel(S.folder))}</span></div>` + STEPS.map(([k, label]) =>
		`<button type="button" data-step="${k}"${k === S.step ? ' aria-current="step"' : ""}>${esc(stepLabel(k, label))}</button>`).join("") : "";
	$("#steps").innerHTML = `<div class="nav-title">Models</div>${models}
		<button type="button" class="add" data-step="newmodel"${S.step === "newmodel" ? ' aria-current="step"' : ""}>+ New model</button>${steps}`;
}

function render() {
	if (!S.model && S.step !== "newmodel") S.step = "newmodel";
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
	const where = cloneMode()
		? `Each model gets the folder <code>qvbs/models/&lt;id&gt;</code> of your clone, and its id is added to <code>qvbs/models/index.json</code>; new groups go into <code>qvbs/groups.json</code>.`
		: `Each model gets a folder of its own in <code>${esc(S.info.work)}</code>, named after its id.`;
	const sparse = S.info.index_missing ? `<p class="note warn">Your clone has no <code>qvbs/models/index.json</code>: it is a sparse clone without a model folder.
		In the top folder of the clone, run <code>git sparse-checkout add qvbs/models/&lt;id&gt;</code> with the id of your model (this also gets the model list), then reload this page.</p>` : "";
	return `<h1>${S.models.length ? "New model" : "Add a model"}</h1>${warn}${sparse}
		<p>${where} To submit several models at once, e.g. the models of one suite, add them here one by one and switch between them on the left:
			new groups (a family, a suite, …) are shared between them, the checks see all of them, and the ${cloneMode() ? "pull request" : "export"} can contain all of them.</p>
		<div class="row">${`<div class="field"><label for="nm-id">Model id *</label><input id="nm-id" data-pattern="${esc(defs().identifier.pattern)}" placeholder="e.g. my-protocol">
			<div class="help">${esc(topProp("id").description)} Lower case, words separated by - or _. It is also the folder's name.</div></div>`}</div>
		${copy}
		<p><button type="button" class="primary" data-action="create-model"${S.info.index_missing ? " disabled" : ""}>Create the model</button></p>`;
};

VIEWS.files = () => {
	const listed = new Set(S.model.files.map(f => f.file));
	const originals = new Set(S.model.files.flatMap(f => (f.original || {}).files || []));
	const role = name => name.startsWith("results/") ? "reference run" : listed.has(name) ? "model file" : originals.has(name) ? "original" : "not used yet";
	const rows = S.files.map(f => `<tr><td class="mono">${esc(f.name)}</td><td class="num">${fmtSize(f.size)}</td><td>${role(f.name)}</td>
		<td>${f.name.startsWith("results/") ? "" : `<button type="button" class="linkbutton" data-delete-file="${esc(f.name)}">Remove</button>`}</td></tr>`).join("");
	const janiNote = S.files.some(f => f.name.endsWith(".jani")) || prismFiles().length ? "" :
		`<p class="note">Tools read JANI or UMB files. If you have a PRISM model, add it with its property file: the helper converts it to JANI.</p>`;
	const folderNote = S.info.folder_warning ? `<p class="note warn">${esc(S.info.folder_warning)}</p>` : "";
	return `<h1>Files</h1>
		${folderNote}
		<p>Add the model files (JANI, or UMB for explicit-state models) and the original model (PRISM, Modest, …). They are stored in ${cloneMode() ? `<code>qvbs/models/${esc(S.folder)}</code> of your clone` : S.info.work === "/work" ? `${S.folder === "." ? "the folder" : `the subfolder <code>${esc(S.folder)}</code> of the folder`} in which you started the helper` : `<code>${esc(S.info.work + (S.folder === "." ? "" : "/" + S.folder))}</code>`}. ${cloneMode() ? "Submit only the files named in <code>model.json</code>: remove the others before you commit." : "Only the files named in <code>model.json</code> go into the export; other files in the folder are left out."} Name files after the model id; a file with hard-coded parameter values is named <code>&lt;id&gt;.&lt;value&gt;-&lt;value&gt;….jani</code>.</p>
		<div class="dropzone" id="dropzone">
			<input type="file" id="upload" multiple>
			<label for="upload">Choose files</label> or drop them here.
		</div>
		${janiNote}
		${convertForm()}
		${rows ? `<table class="submit-table"><thead><tr><th>File</th><th class="num">Size</th><th>Role</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : `<p class="muted">No files yet.</p>`}
		<p><button type="button" class="primary" data-action="analyse">Fill in from the files</button>
		<span class="help">Reads the JANI files (model type, required JANI features, open constants as parameters, properties with their types) and adds the UMB files, with the JANI file they were exported from and the parameter values in their names. Only adds what is missing; nothing you entered is changed.</span></p>
		${filesTable()}`;
};

function filesTable() {
	if (!S.model.files.length) return "";
	const names = S.files.map(f => f.name).filter(n => !n.startsWith("results/"));
	const cards = S.model.files.map((f, i) => {
		const own = f.file || (f.link || {}).url;
		const others = names.filter(n => n !== f.file && !n.endsWith(".jani") && !n.endsWith(".umb"));
		const orig = f.original || { language: "", files: [] };
		const conv = f.conversion || {};
		const boxes = (attr, list, chosen) => list.length ? list.map(n => `<label class="check"><input type="checkbox" ${attr}="${i}" value="${esc(n)}"${(chosen || []).includes(n) ? " checked" : ""}> ${esc(n)}</label>`).join(" ") : `<span class="muted">no other files</span>`;
		const sources = S.model.files.map(g => g.file).filter(n => n && n !== f.file);
		return `<fieldset class="filecard"><legend><span class="mono">${esc(own)}</span> · ${esc(f.format)}</legend>
			<div class="grid2">
				${field(`files.${i}.requires`, { label: "Requires", type: "list", help: "What a tool must support to read the file." })}
				${field(`files.${i}.properties`, { label: "Properties", type: "list", help: f.format === "umb" ? "Properties defined for this file (UMB files need property files); often none for an export of a JANI file." : "Names of the properties in this file." })}
				${field(`files.${i}.original.language`, { label: "Original language", placeholder: "e.g. PRISM", list: "lang-list", help: "The language of the files this file was made from; it also sets the model's original language (step 2)." })}
				${field(`files.${i}.derived-from`, { label: "Derived from", type: "select", options: sources, help: "A file of this model it was generated from, e.g. the JANI file a UMB file was exported from." })}
			</div>
			<div class="field"><span class="label">Original files</span><div>${boxes("data-original", others, orig.files)}</div></div>
			<details${f.conversion ? " open" : ""}><summary>How this file was made</summary>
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
				${field(`files.${i}.conversion.note`, { label: "Note" })}
			</details>
			<p><button type="button" class="linkbutton" data-remove="files.${i}">Remove from model.json</button></p>
		</fieldset>`;
	}).join("");
	const langs = S.info.groups.groups.filter(g => g.kind === "language").map(g => g.name);
	return `<h2>Model files in model.json</h2><datalist id="lang-list">${langs.map(l => `<option value="${esc(l)}">`).join("")}</datalist>${cards}`;
}

const PRISM_MODEL = /\.(prism|pm|nm|sm)$/i, PRISM_PROPS = /\.(props|pctl|prctl|csl)$/i;
const prismFiles = () => S.files.map(f => f.name).filter(n => PRISM_MODEL.test(n));

/* The "Convert PRISM to JANI" form: storm-conv in the model folder (only in the helper's image). */
function convertForm() {
	const models = prismFiles();
	if (!models.length) return "";
	const props = S.files.map(f => f.name).filter(n => PRISM_PROPS.test(n));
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
			<div class="field"><label for="cv-props">Property file</label>${sel("cv-props", props, props.length ? "" : "none")}</div>
			<div class="field"><label for="cv-consts">Constants</label><input id="cv-consts" placeholder="e.g. N=3,K=2">
				<div class="help">Only for values to hard-code in the JANI file (file parameters); leave the others open.</div></div>
			<div class="field"><label for="cv-out">JANI file</label><input id="cv-out" value="${esc(out)}" data-pattern="^[A-Za-z0-9][A-Za-z0-9_.+-]*\\.jani$">
				<div class="help">Named after the model id; with hard-coded values <code>&lt;id&gt;.&lt;value&gt;-&lt;value&gt;….jani</code>.</div></div>
		</div>
		<p><button type="button" class="primary" data-action="convert"${S.converting ? " disabled" : ""}>${S.converting ? "Converting…" : "Convert PRISM to JANI"}</button></p>
	</fieldset>`;
}

/* Run storm-conv, then fill in from the files and record the originals and the conversion of the new JANI file. */
async function convert() {
	const body = { model: $("#cv-model").value, props: $("#cv-props").value, constants: $("#cv-consts").value.trim(), output: $("#cv-out").value.trim() };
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
	S.note = `Converted ${esc(body.model)} to ${esc(body.output)} and filled in from the files. ${S.note}`;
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
				? field("id", { label: "Id", required: true, readonly: true, help: `The name of the model's folder, qvbs/models/${S.folder}. To use another id, create a new model.` })
				: field("id", { label: "Id", required: true, pattern: defs().identifier.pattern, help: p("id").description + " Lower case, words separated by - or _.", placeholder: "e.g. my-protocol" })}
			${field("name", { label: "Name", required: true, help: "Title case, e.g. Bounded Retransmission Protocol." })}
			${field("formalism", { label: "Model type", required: true, type: "select", options: defs().formalism.enum, help: defs().formalism.description })}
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

VIEWS.instances = () => {
	const params = S.model.parameters;
	const prow = (p, i) => `<tr><td>${field(`parameters.${i}.name`, { bare: true })}</td>
		<td>${field(`parameters.${i}.kind`, { type: "select", options: topProp("parameters").items.properties.kind.enum, bare: true })}</td>
		<td>${field(`parameters.${i}.type`, { bare: true, placeholder: S.janiTypes[p.name] && S.janiTypes[p.name] !== "Boolean" ? `e.g. positive ${S.janiTypes[p.name]}` : "e.g. positive integer" })}</td>
		<td>${field(`parameters.${i}.description`, { bare: true })}</td>
		<td><button type="button" class="linkbutton" data-remove="parameters.${i}">Remove</button></td></tr>`;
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
		<p class="help">${esc(topProp("parameters").items.properties.kind.description)} The type says which values make sense, in words: e.g. <em>positive integer</em>, <em>non-negative integer</em>, <em>probability</em>, <em>Boolean</em> or <em>in {30, 360}</em>; not just the JANI type.</p>
		<table class="submit-table"><thead><tr><th>Name</th><th>Kind</th><th>Type</th><th>Description</th><th></th></tr></thead><tbody>${params.map(prow).join("")}</tbody></table>
		<p><button type="button" class="linkbutton" data-add="parameters">Add a parameter</button></p>
		${fpTable}
		<h2>Instances</h2>
		<p class="help">One instance per full parameter valuation. Provide a few representative ones, from small to hard. The id follows from the values: ${esc(defs().instance.properties.id.description)} Only files whose values fit the instance are offered.</p>
		<table class="submit-table"><thead><tr><th>Id</th>${vparams.map(p => `<th>${esc(p.name)}</th>`).join("")}<th>Files</th><th></th></tr></thead><tbody>${S.model.instances.map(irow).join("")}</tbody></table>
		<p><button type="button" class="linkbutton" data-add="instances">Add an instance</button>
			<button type="button" class="primary" data-action="instances-from-files">Fill in from the files</button>
			<span class="help">Reads the values of the files from their names, adds an instance for each file that fixes all parameters, and links the files that fit each instance.</span></p>`;
};

VIEWS.properties = () => {
	const types = ["prob-reach", "prob-reach-time-bounded", "prob-reach-step-bounded", "prob-reach-reward-bounded", "exp-reward", "exp-time", "exp-steps",
		"exp-reward-time-bounded", "exp-reward-step-bounded", "exp-reward-time-instant", "steady-state-prob", "steady-state-reward", "multi-objective", "ltl"];
	const rows = S.model.properties.map((p, i) => `<tr><td>${field(`properties.${i}.name`, { bare: true })}</td>
		<td>${field(`properties.${i}.type`, { bare: true, list: "prop-types", pattern: defs()["property-type"].pattern })}</td>
		<td>${field(`properties.${i}.description`, { type: "textarea", rows: 2, bare: true })}
			${p.objectives ? `<div class="help">Objectives: ${p.objectives.map(o => esc([o.direction, o.property || o.description, o.bound].filter(Boolean).join(" "))).join("; ")} (edit them in model.json)</div>` : ""}</td>
		<td><button type="button" class="linkbutton" data-remove="properties.${i}">Remove</button></td></tr>`).join("");
	return `<h1>Properties</h1>
		<p class="help">List every property in the model files, by the name used there, with a one-sentence description. The type comes from the JANI property; check it: an expected reward that is really a time or a number of steps is <code>exp-time</code> or <code>exp-steps</code>. Parametric queries, game coalitions and the details of multi-objective objectives can be added in the model.json step.</p>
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
		${list(c.warnings, "warnings")}`;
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
	const done = !j.running ? (j.returncode === 0 ? `<p class="good">Done.${j.merged ? ` Added to model.json: characteristics of ${j.merged.characteristics} instance(s), reference results of ${j.merged["reference-results"]} instance(s).` : ""}</p>`
		: `<p class="bad">The script ended with exit code ${j.returncode}.</p>`) : "";
	return `${done}<pre class="job-log" id="job-log">${esc(j.log)}</pre>`;
}

VIEWS.characteristics = () => {
	const nondet = NONDET_TYPES.includes(S.model.formalism);
	const cols = [["states", "States"], ...(nondet ? [["choices", "Choices"]] : []), ["branches", "Branches"], ...(S.model.formalism === "ma" ? [["markovian-states", "Markovian states"]] : [])];
	const manual = S.model.instances.map((inst, i) => (inst.characteristics || []).map((c, j) => [inst, i, c, j]).filter(([, , c]) => c.note !== COMPUTED)).flat();
	const rows = manual.map(([inst, i, c, j]) => {
		const base = `instances.${i}.characteristics.${j}`;
		return `<tr><td class="mono nowrap">${esc(inst.id)}</td>
			<td>${field(`${base}.tool`, { bare: true, placeholder: "e.g. PRISM" })}</td>
			<td>${field(`${base}.version`, { bare: true, placeholder: "e.g. 4.8" })}</td>
			<td>${field(`${base}.date`, { bare: true, pattern: defs().date.pattern, placeholder: "YYYY-MM-DD" })}</td>
			${cols.map(([k]) => `<td><input data-path="${base}.${k}" data-kind="value" value="${esc(c[k] ?? "")}" size="8" inputmode="numeric"></td>`).join("")}
			<td><button type="button" class="linkbutton" data-remove="${base}">Remove</button></td></tr>`;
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
	<p class="help">Sizes you know from another tool, e.g. the number of states PRISM reports, with the tool and version that computed them. The website shows them when Storm has not computed an instance. Other characteristics can be added on the model.json page.</p>
	${rows ? `<div class="table-scroll"><table class="submit-table"><thead><tr><th>Instance</th><th>Tool *</th><th>Version</th><th>Date</th>${cols.map(([, l]) => `<th>${esc(l)}</th>`).join("")}<th></th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}
	${S.model.instances.length ? `<p class="row"><select id="add-char-inst" aria-label="Instance">${S.model.instances.map((inst, i) => `<option value="${i}">${esc(inst.id)}</option>`).join("")}</select>
		<button type="button" class="linkbutton" data-action="add-char">Add sizes for this instance</button></p>` : `<p class="muted">Add instances first (step 3).</p>`}`;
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
	const ids = S.models.filter(m => m.id).map(m => m.id);
	const branch = ids.length === 1 ? `add-${ids[0]}` : "add-models";
	const sparse = S.models.filter(m => m.outside_sparse).map(m => `qvbs/models/${m.folder}`);
	const paths = ids.map(id => `qvbs/models/${id}`).concat(["qvbs/models/index.json"], S.newGroups.length ? ["qvbs/groups.json"] : []);
	const cmds = [
		...(sparse.length ? [`git sparse-checkout add ${sparse.join(" ")}`] : []),
		`git switch -c ${branch}`,
		`git add ${paths.join(" ")}`,
		`git commit -m "Add ${ids.length === 1 ? `the model ${ids[0]}` : `the models ${ids.join(", ")}`}"`,
		`git push -u origin ${branch}`,
	];
	return `<h1>Submit</h1>
		<p>Your ${ids.length === 1 ? "model is" : `${ids.length} models are`} already in your clone: ${ids.map(id => `<code>qvbs/models/${esc(id)}/</code>`).join(", ")}, listed in <code>qvbs/models/index.json</code>${S.newGroups.length ? `, with the new groups in <code>qvbs/groups.json</code>` : ""}.</p>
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
		<p>The export is a .zip with <code>model.json</code> and every file it names, under <code>qvbs/models/${esc(S.model.id || "…")}/</code>${used.length ? `, and <code>qvbs/groups.json</code> with the new groups the model uses (${used.map(g => `<code>${esc(g.id)}</code>`).join(", ")})` : ""}. Files in the folder that <code>model.json</code> does not name are left out.</p>
		${ok ? "" : `<p class="note">The last check found errors (or has not run yet): fix them first (step 5).</p>`}
		${S.model.instances.some(i => (i["reference-results"] || []).length) ? "" : `<p class="note warn">The model has no reference result yet. A submission needs at least one: compute them in step 7, or add values you obtained otherwise.</p>`}
		<p><a class="button primary" href="/api/export.zip${mq()}" download>Download this model</a>
		${named.length > 1 ? ` <a class="button" href="/api/export.zip" download>Download all ${named.length} models</a> <span class="help">Check each model first (select it on the left).</span>` : ""}</p>
		<h2>Submitting</h2>
		<p>Nothing has been sent anywhere: submitting is your step, as described in the contributing guide.</p>
		<ul>
			<li>Open a pull request on GitHub: unpack the .zip in the root of your clone of the repository, add the model id${named.length > 1 ? "s" : ""} to the sorted list in <code>qvbs/models/index.json</code>, commit in your full name and push
				(started in the top folder of a clone instead of an empty folder, the helper does the unpacking and the list for you); or</li>
			<li>email the .zip to the maintainers, with your full name and the email address of your GitHub account.</li>
		</ul>
		<p>Several models from one source (e.g. a suite) may go into one submission; otherwise submit one model at a time.
			If your clone's <code>groups.json</code> changed since the helper was built, add the new groups to it by hand instead of replacing it.</p>
		<p>Everything in the benchmark set is redistributed under CC-BY 4.0: confirm in your email to the maintainers that you have the right to release the models under this licence.</p>`;
};

VIEWS.json = () => `<h1>model.json</h1>
	<p class="help">The whole file, for what the form does not cover (conversion details, property files, parametric queries, objectives, links to large files, …). The fields are documented in <code>schema/model.schema.json</code>.</p>
	<textarea id="json-editor" class="mono" rows="30" spellcheck="false">${esc(JSON.stringify(cleaned(S.model), null, "\t"))}</textarea>
	<p><button type="button" class="primary" data-action="apply-json">Apply</button> <span id="json-state" class="help"></span></p>`;

// ------------------------------------------------------------ actions

/* Merge what the JANI files say into the draft, adding only what is missing. */
async function analyse(show = true) {
	const a = await api("POST", `/api/analyse${mq()}`);
	if (a.files) S.files = a.files;
	const m = S.model, added = [];
	const errors = a.jani.filter(j => j.error).map(j => `${j.file}: ${j.error}`);
	for (const j of a.jani.filter(j => !j.error)) {
		if (!m.formalism && j.formalism) { m.formalism = j.formalism; added.push(`model type ${j.formalism}`); }
		if (!m.files.some(f => f.file === j.file)) {
			const origs = a.others.filter(o => o["original-of"] === j.file);
			const f = { file: j.file, format: "jani", requires: j.requires, properties: j.properties.map(p => p.name) };
			if (origs.length) f.original = { language: origs.find(o => o.language)?.language || "", files: origs.map(o => o.file) };
			m.files.push(f);
			added.push(`file ${j.file}`);
		}
		for (const c of j.constants) S.janiTypes[c.name] = c.type;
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
	save();
	S.note = (added.length ? `Added: ${esc(added.join(", "))}.` : "Nothing new found in the files.") + (errors.length ? ` <span class="bad">${esc(errors.join("; "))}</span>` : "") +
		(added.some(a => a.startsWith("parameter") || a.startsWith("property")) ? " Describe the parameters and their types (step 3) and the properties (step 4)." : "");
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
	if (step || S.step === "newmodel") S.step = step || "files";
	history.replaceState(null, "", "#" + S.step);
	render();
}

async function createModel() {
	const name = $("#nm-id").value.trim();
	try {
		const d = await api("POST", "/api/models", { name, copy_from: ($("#nm-copy") || {}).value || "" });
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
	parameters: () => ({ name: "", kind: "open", type: "", description: "" }),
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
	if (el.tagName === "SELECT" && el.dataset.path) render();
});

document.addEventListener("click", async e => {
	const t = e.target.closest("button, a");
	if (!t) return;
	if (t.dataset.step) return go(t.dataset.step);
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
	if (action === "add-char") {
		const inst = S.model.instances[Number($("#add-char-inst").value)];
		(inst.characteristics = inst.characteristics || []).push({ tool: "", version: "", date: S.info.today });
		save();
		return render();
	}
	if (action === "add-group") return addGroup();
	if (action === "cancel-group") { S.addingGroup = null; return render(); }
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
		const remembered = sessionStorage.getItem("qvbs.submit.model");
		S.folder = S.models.some(m => m.folder === remembered) ? remembered : S.models.length ? S.models[0].folder : null;
		await reload();
	} catch (e) {
		$("#step").innerHTML = `<p class="status">Could not reach the helper's server: ${esc(e.message)}</p>`;
		return;
	}
	const fromHash = location.hash.slice(1);
	if (STEPS.some(([k]) => k === fromHash) || fromHash === "newmodel") S.step = fromHash;
	S.job = await api("GET", "/api/job");
	render();
	if (S.job.running) pollJob();
}

init();
