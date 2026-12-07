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
		if (!f.original) continue;
		f.original.files = f.original.files || [];
		if (!f.original.language && !f.original.files.length) delete f.original;
	}
	for (const i of m.instances || []) i.parameters = i.parameters || {};
	return m;
}

let saveTimer = null;
function save() {
	$("#save-state").textContent = "Saving…";
	clearTimeout(saveTimer);
	saveTimer = setTimeout(async () => {
		try {
			await api("PUT", "/api/draft", cleaned(S.model));
			$("#save-state").textContent = `Saved in ${S.info.work}/model.json`;
		} catch (e) {
			$("#save-state").textContent = `Not saved: ${e.message}`;
		}
	}, 400);
}

async function reload() {
	const d = await api("GET", "/api/draft");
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
	else input = `<input ${attrs} value="${esc(v)}" placeholder="${esc(opts.placeholder || "")}"${opts.type === "int" ? ' inputmode="numeric"' : ""}${opts.list ? ` list="${opts.list}"` : ""}>`;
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
	$("#steps").innerHTML = STEPS.map(([k, label]) =>
		`<button type="button" data-step="${k}"${k === S.step ? ' aria-current="step"' : ""}>${esc(label)}</button>`).join("");
}

function render() {
	renderNav();
	const note = S.note ? `<p class="note">${S.note}</p>` : "";
	$("#step").innerHTML = note + (VIEWS[S.step] || VIEWS.files)();
	for (const el of document.querySelectorAll("[data-pattern]")) markValidity(el);
	if (S.step === "check" && !S.check && !S.checking) runCheck();
}

function go(step) {
	S.step = step;
	S.note = "";
	history.replaceState(null, "", "#" + step);
	render();
	window.scrollTo(0, 0);
}

const VIEWS = {};

VIEWS.files = () => {
	const listed = new Set(S.model.files.map(f => f.file));
	const originals = new Set(S.model.files.flatMap(f => (f.original || {}).files || []));
	const role = name => name.startsWith("results/") ? "reference run" : listed.has(name) ? "model file" : originals.has(name) ? "original" : "not used yet";
	const rows = S.files.map(f => `<tr><td class="mono">${esc(f.name)}</td><td class="num">${fmtSize(f.size)}</td><td>${role(f.name)}</td>
		<td>${f.name.startsWith("results/") ? "" : `<button type="button" class="linkbutton" data-delete-file="${esc(f.name)}">Remove</button>`}</td></tr>`).join("");
	const janiNote = S.files.some(f => f.name.endsWith(".jani")) ? "" :
		`<p class="note">Tools read JANI or UMB files. If you have a PRISM model, convert it first, e.g. <code>storm-conv --prism model.prism --prop model.props --tojani model.jani</code>, and add the original files as well.</p>`;
	return `<h1>Files</h1>
		<p>Add the model files (JANI, or UMB for explicit-state models) and the original model (PRISM, Modest, …). They are stored in <code>${esc(S.info.work)}</code>. Name files after the model id; a file with hard-coded parameter values is named <code>&lt;id&gt;.&lt;value&gt;-&lt;value&gt;….jani</code>.</p>
		<div class="dropzone" id="dropzone">
			<input type="file" id="upload" multiple>
			<label for="upload">Choose files</label> or drop them here.
		</div>
		${janiNote}
		${rows ? `<table class="submit-table"><thead><tr><th>File</th><th class="num">Size</th><th>Role</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : `<p class="muted">No files yet.</p>`}
		<p><button type="button" class="primary" data-action="analyse">Fill in from the files</button>
		<span class="help">Reads the JANI files: model type, required JANI features, open constants (parameters) and properties with their types. Only adds what is missing; nothing you entered is changed.</span></p>
		${filesTable()}`;
};

function filesTable() {
	if (!S.model.files.length) return "";
	const others = S.files.map(f => f.name).filter(n => !n.endsWith(".jani") && !n.endsWith(".umb") && !n.startsWith("results/"));
	const rows = S.model.files.map((f, i) => {
		const orig = f.original || { language: "", files: [] };
		const boxes = others.map(n => `<label class="check"><input type="checkbox" data-original="${i}" value="${esc(n)}"${(orig.files || []).includes(n) ? " checked" : ""}> ${esc(n)}</label>`).join(" ");
		return `<tr><td class="mono">${esc(f.file || (f.link || {}).url)}</td><td>${esc(f.format)}</td>
			<td>${field(`files.${i}.requires`, { type: "list", bare: true })}</td>
			<td>${field(`files.${i}.properties`, { type: "list", bare: true })}</td>
			<td>${field(`files.${i}.original.language`, { bare: true, placeholder: "e.g. PRISM" })}<div>${boxes}</div></td>
			<td><button type="button" class="linkbutton" data-remove="files.${i}">Remove</button></td></tr>`;
	}).join("");
	return `<h2>Model files in model.json</h2>
		<table class="submit-table"><thead><tr><th>File</th><th>Format</th><th>Requires</th><th>Properties</th><th>Original</th><th></th></tr></thead><tbody>${rows}</tbody></table>
		<p class="help">${esc(defs().file.properties.requires.description)} Conversion details (tool, command) can be added in the model.json step.</p>`;
}

VIEWS.model = () => {
	const p = topProp;
	return `<h1>Model</h1>
		<div class="grid2">
			${field("id", { label: "Id", required: true, pattern: defs().identifier.pattern, help: p("id").description + " Lower case, words separated by - or _.", placeholder: "e.g. my-protocol" })}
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
		<div class="grid2">
			${field("original.language", { label: "Original modelling language", help: topProp("original").properties.language.description })}
			${field("challenge", { label: "Challenge", help: "Optional: what makes the model hard for tools." })}
		</div>
		${field("notes", { label: "Notes", type: "textarea", rows: 2, help: "Optional remarks." })}
		<h2>Groups</h2>
		${groupsHtml()}`;
};

function groupsHtml() {
	const g = S.info.groups, chosen = new Set(S.model.groups), q = S.groupFilter.toLowerCase();
	const kinds = g.kinds.map(k => {
		const list = g.groups.filter(x => x.kind === k.id && (!q || (x.id + " " + x.name).toLowerCase().includes(q) || chosen.has(x.id)));
		if (!list.length) return "";
		return `<div class="group-kind"><div class="group-kind-name" title="${esc(k.description)}">${esc(k.name)}</div>
			<div class="chips">${list.map(x => `<button type="button" class="chip${chosen.has(x.id) ? " on" : ""}" data-group="${esc(x.id)}" aria-pressed="${chosen.has(x.id)}" title="${esc(x.description || "")}">${esc(x.name)}</button>`).join("")}</div></div>`;
	}).join("");
	return `<p class="help">Add the model to the groups that fit: its family, the suites it comes from or was used in, its application domain, challenges and original language. New groups can be proposed in the notes or the email to the maintainers.</p>
		<input type="search" class="search" id="group-filter" placeholder="Filter groups…" value="${esc(S.groupFilter)}">
		${kinds}`;
}

VIEWS.instances = () => {
	const params = S.model.parameters;
	const prow = (p, i) => `<tr><td>${field(`parameters.${i}.name`, { bare: true })}</td>
		<td>${field(`parameters.${i}.kind`, { type: "select", options: topProp("parameters").items.properties.kind.enum, bare: true })}</td>
		<td>${field(`parameters.${i}.type`, { bare: true, placeholder: "e.g. positive integer" })}</td>
		<td>${field(`parameters.${i}.description`, { bare: true })}</td>
		<td><button type="button" class="linkbutton" data-remove="parameters.${i}">Remove</button></td></tr>`;
	const valued = params.filter(p => p.kind !== "symbolic");
	const localFiles = S.model.files.filter(f => f.file);
	const irow = (inst, i) => `<tr><td>${field(`instances.${i}.id`, { bare: true, pattern: defs().identifier.pattern })}</td>
		${valued.map(p => `<td><input data-path="instances.${i}.parameters.${esc(p.name)}" data-kind="value" value="${esc(inst.parameters[p.name] ?? "")}" size="6"></td>`).join("")}
		<td>${localFiles.map(f => `<label class="check"><input type="checkbox" data-inst-file="${i}" value="${esc(f.file)}"${(inst.files || []).includes(f.file) ? " checked" : ""}> ${esc(f.file)}</label>`).join(" ")}</td>
		<td><button type="button" class="linkbutton" data-remove="instances.${i}">Remove</button></td></tr>`;
	const fileParams = params.filter(p => p.kind === "file");
	const fpTable = fileParams.length && localFiles.length ? `<h2>Values of file parameters</h2>
		<p class="help">File parameters are hard-coded in each file; give each file's values.</p>
		<table class="submit-table"><thead><tr><th>File</th>${fileParams.map(p => `<th>${esc(p.name)}</th>`).join("")}</tr></thead><tbody>
		${S.model.files.map((f, i) => f.file ? `<tr><td class="mono">${esc(f.file)}</td>${fileParams.map(p => `<td><input data-path="files.${i}.file-parameter-values.${esc(p.name)}" data-kind="value" value="${esc((f["file-parameter-values"] || {})[p.name] ?? "")}" size="6"></td>`).join("")}</tr>` : "").join("")}
		</tbody></table>` : "";
	return `<h1>Parameters and instances</h1>
		<h2>Parameters</h2>
		<p class="help">${esc(topProp("parameters").items.properties.kind.description)}</p>
		<table class="submit-table"><thead><tr><th>Name</th><th>Kind</th><th>Type</th><th>Description</th><th></th></tr></thead><tbody>${params.map(prow).join("")}</tbody></table>
		<p><button type="button" class="linkbutton" data-add="parameters">Add a parameter</button></p>
		${fpTable}
		<h2>Instances</h2>
		<p class="help">One instance per full parameter valuation. Provide a few representative ones, from small to hard. ${esc(defs().instance.properties.id.description)} The id is filled in from the values until you change it.</p>
		<table class="submit-table"><thead><tr><th>Id</th>${valued.map(p => `<th>${esc(p.name)}</th>`).join("")}<th>Files</th><th></th></tr></thead><tbody>${S.model.instances.map(irow).join("")}</tbody></table>
		<p><button type="button" class="linkbutton" data-add="instances">Add an instance</button></p>`;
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
		: `${c.errors.length ? `<p class="bad">${c.errors.length} error(s): these must be fixed before submitting.</p>` : `<p class="good">No errors: the model is valid${c.warnings.length ? ", see the warnings below" : ""}.</p>`}
		${list(c.errors, "errors")}${list(c.warnings, "warnings")}`;
	const bounds = S.info.storm ? `<h2>Out-of-bounds updates</h2>
		<p class="help">Builds each instance with Storm's strict checks (<code>check_bounds.py</code>), which find updates that leave a variable's range and probabilities that do not sum to 1.</p>
		${jobForm("bounds", 300, "4g")}${jobLog("bounds")}` : "";
	return `<h1>Check</h1>
		<p class="help">The catalogue is rebuilt and <code>validate.py --deep</code> checks the model, exactly as the maintainers do.</p>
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

VIEWS.characteristics = () => `<h1>Characteristics</h1>
	<p class="help">Storm builds each instance and computes its states, transitions, end components and the other characteristics shown on the website (<code>compute_characteristics.py</code>). Instances that do not finish within the limits are skipped; the maintainers can compute them later on a larger machine.</p>
	${S.info.storm ? jobForm("characteristics", 600, "8g") + jobLog("characteristics") : stormMissing()}
	${instanceSummary(i => (i.characteristics || []).length ? `${(i.characteristics.find(c => c.states !== undefined) || {}).states ?? "?"} states` : "—")}`;

VIEWS.references = () => `<h1>Reference results</h1>
	<p class="help">Storm computes each property of each instance (<code>compute_references.py</code>): exactly (Gold) by default, or with a sound floating-point method (Silver) for what exact runs cannot do in time. The runs are stored in <code>results/</code> and linked from the results. Your values are proposals: the maintainers may recompute them on their server.</p>
	${S.info.storm ? jobForm("references", 600, "8g", `<label class="check"><input type="checkbox" id="sound"> Sound (Silver) instead of exact</label>`) + jobLog("references") : stormMissing()}
	${instanceSummary(i => (i["reference-results"] || []).map(r => `${esc(r.property)}: ${esc(r.method)}`).join(", ") || "—")}`;

function instanceSummary(cell) {
	if (!S.model.instances.length) return "";
	return `<table class="submit-table"><thead><tr><th>Instance</th><th>So far</th></tr></thead><tbody>
		${S.model.instances.map(i => `<tr><td class="mono">${esc(i.id)}</td><td>${cell(i)}</td></tr>`).join("")}</tbody></table>`;
}

VIEWS.preview = () => {
	const ok = S.check && S.check.staged && !S.check.errors.length;
	return `<h1>Preview</h1>
		<p class="help">The model page as it will appear on the website, built from the last check. Run the check again after changes.</p>
		<p><button type="button" class="primary" data-action="preview">Check and refresh</button>
		${ok ? `<a href="/preview/index.html#${encodeURIComponent(S.model.id)}" target="_blank" rel="noopener">Open in a new tab</a>` : ""}</p>
		${ok ? `<iframe class="preview" src="/preview/index.html#${encodeURIComponent(S.model.id)}" title="Preview of the model page"></iframe>`
			: `<p class="note">The preview needs a model without errors (step 5).</p>`}`;
};

VIEWS.export = () => {
	const ok = S.check && !S.check.errors.length;
	return `<h1>Export</h1>
		<p>The export is a .zip with <code>model.json</code> and every file it names, under <code>qvbs/models/${esc(S.model.id || "…")}/</code>. Files in the folder that <code>model.json</code> does not name are left out.</p>
		${ok ? "" : `<p class="note">The last check found errors (or has not run yet): fix them first (step 5).</p>`}
		<p><a class="button primary" href="/api/export.zip" download>Download the .zip</a></p>
		<h2>Submitting</h2>
		<p>Nothing has been sent anywhere: submitting is your step, as described in the contributing guide.</p>
		<ul>
			<li>Open a pull request on GitHub: unpack the .zip in the root of your clone of the repository, commit in your full name and push; or</li>
			<li>email the .zip to the maintainers, with your full name and the email address of your GitHub account.</li>
		</ul>
		<p>Everything in the benchmark set is redistributed under CC-BY 4.0: confirm in your email to the maintainers that you have the right to release the model under this licence.</p>`;
};

VIEWS.json = () => `<h1>model.json</h1>
	<p class="help">The whole file, for what the form does not cover (conversion details, property files, parametric queries, objectives, links to large files, …). The fields are documented in <code>schema/model.schema.json</code>.</p>
	<textarea id="json-editor" class="mono" rows="30" spellcheck="false">${esc(JSON.stringify(cleaned(S.model), null, "\t"))}</textarea>
	<p><button type="button" class="primary" data-action="apply-json">Apply</button> <span id="json-state" class="help"></span></p>`;

// ------------------------------------------------------------ actions

/* Merge what the JANI files say into the draft, adding only what is missing. */
async function analyse() {
	const a = await api("POST", "/api/analyse");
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
		for (const c of j.constants) if (!m.parameters.some(p => p.name === c.name)) {
			m.parameters.push({ name: c.name, kind: "open", type: c.type, description: "" });
			added.push(`parameter ${c.name}`);
		}
		for (const p of j.properties) if (!m.properties.some(q => q.name === p.name)) {
			const prop = { name: p.name, type: p.type || "", description: p.description || "" };
			if (p.objectives && p.objectives.length) prop.objectives = p.objectives.map((o, k) => Object.assign({ description: `objective ${k + 1}` }, o));
			m.properties.push(prop);
			added.push(`property ${p.name}`);
		}
	}
	const lang = a.others.find(o => o.language)?.language;
	if (lang && !m.original.language) { m.original.language = lang; added.push(`original language ${lang}`); }
	const langGroup = lang && `language:${lang.toLowerCase()}`;
	if (langGroup && S.info.groups.groups.some(g => g.id === langGroup) && !m.groups.includes(langGroup)) { m.groups.push(langGroup); added.push(`group ${langGroup}`); }
	save();
	S.note = (added.length ? `Added: ${esc(added.join(", "))}.` : "Nothing new found in the files.") + (errors.length ? ` <span class="bad">${esc(errors.join("; "))}</span>` : "") +
		(added.some(a => a.startsWith("parameter") || a.startsWith("property")) ? " Describe the parameters (step 3) and properties (step 4)." : "");
	render();
}

async function runCheck() {
	if (S.checking) return;
	S.checking = true;
	S.check = null;
	if (S.step === "check") render();
	try {
		await flushSave();
		S.check = await api("POST", "/api/check");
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
		await api("PUT", "/api/draft", cleaned(S.model));
		$("#save-state").textContent = `Saved in ${S.info.work}/model.json`;
	}
}

async function startJob(kind) {
	await flushSave();
	const body = { kind, timeout: Number($(`#t-${kind}`).value), memory: $(`#m-${kind}`).value.trim(), sound: !!($("#sound") || {}).checked };
	try {
		S.job = await api("POST", "/api/job", body);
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
	if (S.job.merged) await reload();
	render();
}

async function upload(files) {
	for (const f of files) {
		try {
			const d = await api("POST", `/api/upload?name=${encodeURIComponent(f.name)}`, f, true);
			S.files = d.files;
		} catch (e) {
			S.note = `<span class="bad">${esc(f.name)}: ${esc(e.message)}</span>`;
		}
	}
	render();
}

function autoInstanceId(inst) {
	const vals = S.model.parameters.filter(p => p.kind !== "symbolic").map(p => inst.parameters[p.name]).filter(v => v !== undefined && v !== "");
	return [S.model.id, vals.join("-")].filter(Boolean).join(".");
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
	if (!el.dataset.path) return;
	markValidity(el);
	const m = /^instances\.(\d+)\.parameters\./.exec(el.dataset.path);
	const inst = m && S.model.instances[Number(m[1])];
	const autoBefore = inst && (!inst.id || inst.id === autoInstanceId(inst));
	setPath(S.model, el.dataset.path, readInput(el));
	if (inst && autoBefore) {
		inst.id = autoInstanceId(inst);
		const idInput = document.getElementById(`f-instances-${m[1]}-id`);
		if (idInput) idInput.value = inst.id;
	}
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
	if (el.dataset.instFile !== undefined) {
		const inst = S.model.instances[Number(el.dataset.instFile)];
		const set = new Set(inst.files || []);
		el.checked ? set.add(el.value) : set.delete(el.value);
		inst.files = [...set];
		save();
	}
	if (el.tagName === "SELECT" && el.dataset.path) render();
});

document.addEventListener("click", async e => {
	const t = e.target.closest("button, a");
	if (!t) return;
	if (t.dataset.step) return go(t.dataset.step);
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
		const d = await api("DELETE", `/api/file?name=${encodeURIComponent(t.dataset.deleteFile)}`);
		S.files = d.files;
		return render();
	}
	if (t.dataset.job) return startJob(t.dataset.job);
	const action = t.dataset.action;
	if (action === "analyse") return analyse().catch(err => { S.note = `<span class="bad">${esc(err.message)}</span>`; render(); });
	if (action === "check") return runCheck();
	if (action === "preview") { await runCheck(); return render(); }
	if (action === "apply-json") {
		try {
			S.model = JSON.parse($("#json-editor").value);
			await api("PUT", "/api/draft", S.model);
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

async function init() {
	try {
		S.info = await api("GET", "/api/info");
		await reload();
	} catch (e) {
		$("#step").innerHTML = `<p class="status">Could not reach the helper's server: ${esc(e.message)}</p>`;
		return;
	}
	const fromHash = location.hash.slice(1);
	if (STEPS.some(([k]) => k === fromHash)) S.step = fromHash;
	S.job = await api("GET", "/api/job");
	render();
	if (S.job.running) pollJob();
}

init();
