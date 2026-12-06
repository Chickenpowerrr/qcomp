/* QVBS 2: presets, shortcuts at the top of the overview's filters: a saved selection of model types, property types
 * and formats & extensions, e.g. what one tool supports, or what several tools to be compared have in common.
 *
 * A built-in preset says what a tool supports: model types, property kinds (chips of the Property types filter, e.g. "P",
 * "E:reach", "MO:pareto", "MO:E:total") and formats and JANI extensions (chips of the Formats & extensions filter).
 * Choosing a preset selects those chips in the three filters, with "Only these" for properties and formats, so the
 * overview shows what the tool can check: a model of a supported type with a file the tool can read and a property of
 * only supported kinds. The selection can then be changed like any other, e.g. to add PTAs when a preset is outdated.
 *
 * Built-in presets come from presets.json. Custom presets are snapshots of the three filters, kept in this browser
 * (localStorage, key qvbs.presets), listed above the built-in ones. Uses the globals of app.js (S, PROP_FILTER, esc, refresh, ...). */

const PRESET_KEY = "qvbs.presets";
const APPLIED_KEY = "qvbs.appliedPreset";  // sessionStorage: the preset chosen last in this tab
let PD = null; // state of the open preset dialog

/* ------------------------------------------------------------ presets */

function makePreset(def, extra = {}) {
	return Object.assign({
		id: def.id, name: def.name,
		types: new Set(def["model-types"] || []),
		props: new Set(def.properties || []),
		requires: new Set(def.requires || []),
		propMode: def["properties-mode"] || "only",
		reqMode: def["requires-mode"] || "only",
	}, extra);
}

function presetJson(p) {
	return { id: p.id, name: p.name, "model-types": [...p.types], properties: [...p.props], "properties-mode": p.propMode,
		requires: [...p.requires], "requires-mode": p.reqMode };
}

function loadCustomPresets() {
	try { return (JSON.parse(localStorage.getItem(PRESET_KEY)) || []).map(d => makePreset(d, { custom: true })); } catch (e) { return []; }
}

function saveCustomPresets() {
	try { localStorage.setItem(PRESET_KEY, JSON.stringify(S.presets.filter(p => p.custom).map(presetJson))); } catch (e) { /* private mode */ }
}

/* Built-in presets (presets.json, may be missing) and the custom ones of this browser. */
function initPresets(doc) {
	S.presets = ((doc && doc.presets) || []).map(d => makePreset(d, {
		builtin: true, tool: d.tool, description: d.description, basis: d.basis, checked: d.checked, notes: d.notes || [] }))
		.concat(loadCustomPresets());
}

const presetById = id => S.presets.find(p => p.id === id);

/* Presets list formats and extensions as a tool supports them ("jani" plus the extensions it reads); the filter has
 * JANI with the extensions as sub-chips. JANI with every extension of the set: the JANI chip; with some: those
 * sub-chips; with none: No extensions. */
function toFilterReq(requires) {
	const used = S.requirements.filter(r => r.startsWith("jani:"));
	const out = [...requires].filter(r => !r.startsWith("jani") && S.requirements.includes(r));
	const exts = used.filter(r => requires.has(r));
	if (requires.has("jani") || [...requires].some(r => r.startsWith("jani:"))) {
		if (used.length && exts.length === used.length) out.push("jani");
		else if (!exts.length) out.push(used.length ? "jani:none" : "jani");
		else out.push(...exts);
	}
	return new Set(out);
}

/* The reverse, for saving the filters as a preset. */
function fromFilterReq(selected) {
	const out = [...selected].filter(r => !r.startsWith("jani"));
	if (selected.has("jani")) out.push("jani", ...S.requirements.filter(r => r.startsWith("jani:")));
	else if ([...selected].some(r => r.startsWith("jani:"))) out.push("jani", ...[...selected].filter(r => r.startsWith("jani:") && r !== "jani:none"));
	return new Set(out);
}

/* The current selection of the three filters a preset sets, as a preset. */
function currentSelection() {
	const F = S.filters;
	return makePreset({ id: "", name: "" }, { types: new Set(F.type), props: new Set(F.prop), requires: fromFilterReq(F.req),
		propMode: F.prop.size ? S.modes.prop : "only", reqMode: F.req.size ? S.modes.req : "only" });
}

/* What a preset selects in the filters: only chips the filters show (model types, property kinds, formats and
 * extensions that occur in the set); the rest would change nothing and could not be deselected. */
function effective(p) {
	const usedTokens = new Set(S.models.flatMap(m => [...m._shapeTokens]));
	const chips = new Set(propFilterOptions(usedTokens).map(o => o.value));
	const types = new Set(S.models.map(m => m.formalism));
	return Object.assign({}, p, { types: new Set([...p.types].filter(t => types.has(t))),
		props: new Set([...p.props].filter(t => chips.has(t))), requires: toFilterReq(p.requires) });
}

const sameSet = (a, b) => a.size === b.size && [...a].every(x => b.has(x));

/* Whether the filters show exactly what preset p selects (modes only count where chips are selected). */
function presetActive(p) {
	const F = S.filters;
	p = effective(p);
	return sameSet(p.types, F.type) && sameSet(p.props, F.prop) && sameSet(p.requires, F.req)
		&& (!F.prop.size || p.propMode === S.modes.prop) && (!F.req.size || p.reqMode === S.modes.req);
}

/* Select the preset's chips in Model type, Property types and Formats & extensions; the other filters stay. */
function setSelection(p) {
	S.filters.type = new Set(p.types);
	S.filters.prop = new Set(p.props);
	S.filters.req = new Set(p.requires);
	S.modes.prop = p.propMode;
	S.modes.req = p.reqMode;
	// Rows of sub-chips (property kinds, JANI extensions) opened or closed by hand follow the new selection again (open where chips are selected).
	for (const k of Object.keys(S.subgroups)) if (k === "jani" || k in PROP_FILTER || k.split(":")[0] in PROP_FILTER) delete S.subgroups[k];
	syncStatisticsToTypes();
	const structs = Object.entries(STRUCTURE).filter(([, v]) => v[2] && !statTypes().some(t => v[2].includes(t))).map(([k]) => k);
	for (const k of structs) S.filters.struct.delete(k);
}

/* Choosing an active preset again clears its three filters. */
function applyPreset(id) {
	const p = presetById(id);
	if (!p) return;
	if (presetActive(p)) {
		setSelection(makePreset({ id: "", name: "" }));
		S.appliedPreset = null;
	} else {
		setSelection(effective(p));
		S.appliedPreset = p.id;
	}
	refresh();
}

/* The number of models (or instances) shown if preset p were chosen. */
function presetCount(p) {
	p = effective(p);
	const saved = { filters: S.filters, modes: S.modes };
	S.filters = Object.assign({}, S.filters, { type: p.types, prop: p.props, req: p.requires });
	S.modes = Object.assign({}, S.modes, { prop: p.propMode, req: p.reqMode });
	const ranges = activeRanges().filter(([k]) => !p.types.size || [...p.types].some(t => statApplies(STAT_BY_KEY[k], t)));
	try {
		return S.view === "models" ? S.models.filter(m => matches(m)).length : S.cat.instances.filter(i => instanceMatches(i, null, ranges)).length;
	} finally {
		S.filters = saved.filters;
		S.modes = saved.modes;
	}
}

/* The number of properties of instances in the whole set that the preset's selection covers, by the filters' rules
 * and ignoring the other filters: the instance's model type is selected, and the property is in a file that fits the
 * formats & extensions and has a kind that fits the property types. Used to order the presets. */
const SUPPORTED = new Map();
function supportedCount(p) {
	const key = JSON.stringify(presetJson(p));
	if (SUPPORTED.has(key)) return SUPPORTED.get(key);
	const e = effective(p);
	let n = 0;
	for (const i of S.cat.instances) {
		if (e.types.size && !e.types.has(i.formalism)) continue;
		const m = S.modelById[i.model];
		const shapeOf = m._shapeOf || (m._shapeOf = Object.fromEntries(m.properties.filter(q => q.shape && MEASURE_ABBREV[q.shape.measure]).map(q => [q.name, q.shape])));
		const names = new Set();
		for (const f of i.files) {
			if (!reqMatch([f.requires], e.requires, e.reqMode)) continue;
			for (const name of f.properties) if (!e.props.size || (shapeOf[name] && shapeMatches(shapeOf[name], e.props, e.propMode === "only"))) names.add(name);
		}
		n += names.size;
	}
	SUPPORTED.set(key, n);
	return n;
}

/* Most supported properties first. */
const bySupport = list => list.map(p => [p, supportedCount(p)]).sort((a, b) => b[1] - a[1] || a[0].name.localeCompare(b[0].name)).map(([p]) => p);

/* ------------------------------------------------------------ the filter */

function presetFacetHtml() {
	const chip = p => {
		const on = presetActive(p), n = presetCount(p);
		const title = p.builtin ? (p.tool && p.tool.version ? `${p.tool.name} ${p.tool.version}` : p.tool ? p.tool.name : p.name) : "Custom preset";
		const button = `<button type="button" class="chip${on ? " on" : ""}" data-preset-apply="${esc(p.id)}" aria-pressed="${on}" title="${esc(title)}">${esc(p.name)}<span class="count">${n}</span></button>`;
		if (p.builtin) return button;
		const edit = `Rename, update or delete ${p.name}`;
		return `<span class="chip-tree">${button}<button type="button" class="chip-edit" data-preset-edit="${esc(p.id)}" title="${esc(edit)}" aria-label="${esc(edit)}">✎</button></span>`;
	};
	const group = (list, name) => list.length ? `${name ? `<div class="facet-sub">${name}</div>` : ""}<div class="chips">${list.map(chip).join("")}</div>` : "";
	const custom = S.presets.filter(p => p.custom);
	const applied = S.appliedPreset && presetById(S.appliedPreset);
	const changed = applied && !presetActive(applied);
	const F = S.filters, any = F.type.size || F.prop.size || F.req.size, matching = S.presets.some(presetActive);
	const links = [];
	if (changed) links.push(`<button type="button" class="linkbutton" data-preset-apply="${esc(applied.id)}" title="Select what ${esc(applied.name)} selects again">Back to ${esc(applied.name)}</button>`);
	if (changed && applied.custom) links.push(`<button type="button" class="linkbutton" data-preset-update="${esc(applied.id)}">Update ${esc(applied.name)}</button>`);
	if (any && !matching) links.push(`<button type="button" class="linkbutton" data-preset-new title="Save the selection in Model type, Property types and Formats &amp; extensions">Save as a preset…</button>`);
	return `<details class="facet" data-facet-id="preset" open><summary>Presets</summary>
		${group(bySupport(custom), "Custom")}${group(bySupport(S.presets.filter(p => p.builtin)), custom.length ? "Tools" : "")}
		${links.length ? `<p class="sub preset-new">${links.join(" · ")}</p>` : ""}
	</details>`;
}

/* ------------------------------------------------------------ describing a selection */

/* The property kinds as a tree (for labels): a node per measure and per objective measure, with rows of values. */
function propTree(abbrev = null, prefix = "") {
	if (abbrev === null) return Object.keys(PROP_FILTER).map(k => propTree(k));
	const def = PROP_FILTER[abbrev], tok = prefix + abbrev;
	const rows = Object.values(def.rows).map(r => ({
		label: r.label,
		nodes: r.objectives ? r.objectives.map(o => propTree(o, tok + ":"))
			: Object.entries(r.chips).map(([c, [label]]) => ({ tok: tok + ":" + c, label, rows: [] })),
	}));
	return { tok, label: def.label, rows };
}

function findNode(tok, nodes = propTree()) {
	for (const n of nodes) {
		if (n.tok === tok) return n;
		const inner = findNode(tok, n.rows.flatMap(r => r.nodes));
		if (inner) return inner;
	}
	return null;
}

/* e.g. "Multi-objective › Expected reward › Total" */
function propTokenLabel(tok) {
	const parts = tok.split(":");
	return parts.map((_, i) => { const n = findNode(parts.slice(0, i + 1).join(":")); return n ? n.label : parts[i]; }).join(" › ");
}

function selectionHtml(p) {
	const list = items => items.length ? items.map(esc).join(", ") : `<span class="muted">any (no selection)</span>`;
	const mode = (set, m, any, only) => set.size ? ` <span class="sub">(${m === "only" ? only : any})</span>` : "";
	return `<dl class="pd-selection">
		<dt>Model types</dt><dd>${list([...p.types].map(typeName))}</dd>
		<dt>Property types${mode(p.props, p.propMode, "has any", "only these")}</dt><dd>${list([...p.props].map(propTokenLabel))}</dd>
		<dt>Formats &amp; extensions${mode(p.requires, p.reqMode, "uses any", "only these")}</dt><dd>${list([...p.requires].sort((a, b) => reqOrder(a) - reqOrder(b) || a.localeCompare(b)).map(reqLabel))}</dd>
	</dl>`;
}

/* ------------------------------------------------------------ the dialog */

function presetDialogEl() {
	let d = document.getElementById("preset-dialog");
	if (!d) {
		d = document.createElement("dialog");
		d.id = "preset-dialog";
		d.className = "jb-dialog preset-dialog";
		d.setAttribute("aria-labelledby", "pd-title");
		document.body.appendChild(d);
		d.addEventListener("close", () => { const o = PD && PD.opener; PD = null; if (o && document.contains(o)) o.focus(); });
		d.addEventListener("click", onPresetDialogClick);
		d.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.id === "pd-name") { e.preventDefault(); d.querySelector("[data-pd-save]").click(); } });
		d.addEventListener("mousedown", e => { if (e.target === d) d.close(); });
	}
	return d;
}

/* id null: save the current selection as a new preset; otherwise rename, update or delete a custom preset. */
function openPresetDialog(id) {
	const p = id ? presetById(id) : null;
	PD = { id: p ? p.id : null, opener: document.activeElement };
	const d = presetDialogEl(), cur = currentSelection();
	const nameField = value => `<label class="pd-top">Name <input type="text" id="pd-name" value="${esc(value)}" maxlength="40" placeholder="e.g. Tool comparison 2027" autocomplete="off"></label>`;
	let body, actions;
	if (!p) {
		body = `<p class="sub jb-intro">Stored in this browser only; to share the view, share the page's link.</p>
			${nameField("")}${selectionHtml(cur)}`;
		actions = `<button type="button" class="jb-download" data-pd-save>Save</button><button type="button" class="linkbutton" data-close>Cancel</button>`;
	} else {
		const differs = !presetActive(p);
		body = `${nameField(p.name)}<h3 class="pd-h">Selects</h3>${selectionHtml(p)}
			${differs ? `<label class="jb-check"><input type="checkbox" id="pd-replace"> Replace this with the current selection:</label>${selectionHtml(cur)}` : `<p class="sub">This is the current selection.</p>`}`;
		actions = `<button type="button" class="jb-download" data-pd-save>Save</button><button type="button" class="linkbutton" data-pd-delete>Delete</button><button type="button" class="linkbutton" data-close>Cancel</button>`;
	}
	d.innerHTML = `<div class="jb-inner">
		<header class="jb-head"><h2 id="pd-title">${esc(!p ? "Save as a preset" : `Custom preset: ${p.name}`)}</h2><button type="button" class="jb-close" data-close aria-label="Close">×</button></header>
		${body}
		<div class="jb-actions">${actions}<span class="sub" id="pd-error" role="alert"></span></div>
	</div>`;
	if (!d.open) d.showModal();
	(d.querySelector("#pd-name") || d.querySelector(".jb-download")).focus();
}

function savePreset() {
	const d = presetDialogEl(), name = d.querySelector("#pd-name").value.trim();
	const error = msg => { d.querySelector("#pd-error").textContent = msg; };
	if (!name) { d.querySelector("#pd-name").focus(); return error("Give the preset a name."); }
	if (S.presets.some(p => p.name.toLowerCase() === name.toLowerCase() && p.id !== PD.id)) return error(`There is already a preset called "${name}".`);
	const old = PD.id ? presetById(PD.id) : null;
	if (old) {
		old.name = name;
		if ((d.querySelector("#pd-replace") || {}).checked) {
			Object.assign(old, (({ types, props, requires, propMode, reqMode }) => ({ types, props, requires, propMode, reqMode }))(currentSelection()));
			S.appliedPreset = old.id;
		}
	} else {
		const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "preset";
		let id = "my-" + slug.replace(/^my-/, ""), n = 2;
		while (presetById(id)) id = `my-${slug}-${n++}`;
		S.presets.push(Object.assign(currentSelection(), { id, name, custom: true }));
		S.appliedPreset = id;
	}
	saveCustomPresets();
	d.close();
	refresh();
}

/* Update a custom preset to the current selection (from the filter's "update" link). */
function updatePreset(id) {
	const p = presetById(id);
	Object.assign(p, (({ types, props, requires, propMode, reqMode }) => ({ types, props, requires, propMode, reqMode }))(currentSelection()));
	saveCustomPresets();
	refresh();
}

function onPresetDialogClick(e) {
	const d = presetDialogEl(), q = s => e.target.closest(s);
	if (q("[data-close]")) return d.close();
	if (q("[data-pd-save]")) return savePreset();
	if (q("[data-pd-delete]")) {
		const p = presetById(PD.id);
		if (!confirm(`Delete the preset "${p.name}" from this browser? The filters stay as they are.`)) return;
		S.presets = S.presets.filter(x => x !== p);
		if (S.appliedPreset === p.id) S.appliedPreset = null;
		saveCustomPresets();
		d.close();
		return refresh();
	}
}
