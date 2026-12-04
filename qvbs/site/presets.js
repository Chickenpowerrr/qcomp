/* QVBS 2: tool presets, shortcuts at the top of the overview's filters.
 *
 * A preset says what a tool supports: model types, property kinds (chips of the Property types filter, e.g. "P",
 * "E:reach", "MO:pareto", "MO:E:total") and formats and JANI extensions (chips of the Formats & extensions filter).
 * Choosing a preset selects those chips in the three filters, with "Only these" for properties and formats, so the
 * overview shows what the tool can check: a model of a supported type with a file the tool can read and a property of
 * only supported kinds. The selection can then be changed like any other, e.g. to add PTAs when a preset is outdated.
 *
 * Built-in presets come from presets.json. Custom presets are snapshots of the three filters, kept in this browser
 * (localStorage, key qvbs.presets). Uses the globals of app.js (S, PROP_FILTER, esc, refresh, ...). */

const PRESET_KEY = "qvbs.presets";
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

/* ------------------------------------------------------------ the filter */

function presetFacetHtml() {
	const chip = p => {
		const on = presetActive(p), n = presetCount(p);
		const title = `${p.builtin ? p.description : "Your preset, saved in this browser."} ${on ? "Click again to clear the selection." : "Selects its model types, property types and formats & extensions below."}`;
		const edit = p.builtin ? ["i", `What ${p.name} selects and where it comes from`] : ["✎", `Rename, update or delete ${p.name}`];
		return `<span class="chip-tree"><button type="button" class="chip${on ? " on" : ""}" data-preset-apply="${esc(p.id)}" aria-pressed="${on}" title="${esc(title)}">${esc(p.name)}<span class="count">${n}</span></button><button type="button" class="chip-edit" data-preset-edit="${esc(p.id)}" title="${esc(edit[1])}" aria-label="${esc(edit[1])}">${edit[0]}</button></span>`;
	};
	const group = (list, name) => list.length ? `${name ? `<div class="facet-sub">${name}</div>` : ""}<div class="chips">${list.map(chip).join("")}</div>` : "";
	const custom = S.presets.filter(p => p.custom);
	const applied = S.appliedPreset && presetById(S.appliedPreset);
	const changed = applied && !presetActive(applied);
	const F = S.filters, any = F.type.size || F.prop.size || F.req.size, matching = S.presets.some(presetActive);
	const links = [];
	if (changed) links.push(`<span class="muted">Changed since choosing ${esc(applied.name)}:</span> <button type="button" class="linkbutton" data-preset-apply="${esc(applied.id)}">choose it again</button>`);
	if (changed && applied.custom) links.push(`<button type="button" class="linkbutton" data-preset-update="${esc(applied.id)}">update ${esc(applied.name)}</button>`);
	if (any && !matching) links.push(`<button type="button" class="linkbutton" data-preset-new>Save as a preset…</button>`);
	return `<details class="facet" data-facet-id="preset" open><summary>Tool presets</summary>
		<p class="sub facet-help">Selects a tool's model types, property types and formats &amp; extensions below, to show what it can check. Change the selection as you like.</p>
		${group(S.presets.filter(p => p.builtin), custom.length ? "Tools" : "")}${group(custom, "Yours")}
		<p class="sub preset-new">${links.length ? links.join(" · ") : `<span class="muted">Your own: select what your tool supports below, then save it as a preset.</span>`}</p>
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

/* id null: save the current selection as a new preset. Built-in presets open read-only; custom ones can be renamed,
 * updated to the current selection or deleted. */
function openPresetDialog(id) {
	const p = id ? presetById(id) : null;
	PD = { id: p ? p.id : null, opener: document.activeElement };
	const d = presetDialogEl(), cur = currentSelection();
	const nameField = value => `<label class="pd-top">Name <input type="text" id="pd-name" value="${esc(value)}" maxlength="40" placeholder="e.g. My tool 1.2" autocomplete="off"></label>`;
	let body, actions;
	if (!p) {
		body = `<p class="sub jb-intro">Saves the current selection in Model type, Property types and Formats &amp; extensions, so you can choose it again with one click. Your presets are stored in this browser only; to share the view, share the page's link.</p>
			${nameField("")}${selectionHtml(cur)}`;
		actions = `<button type="button" class="jb-download" data-pd-save>Save</button><button type="button" class="linkbutton" data-close>Cancel</button>`;
	} else if (p.builtin) {
		body = `<p class="jb-intro">${esc(p.description)}${p.tool && p.tool.url ? ` <a href="${esc(p.tool.url)}">${esc(p.tool.url.replace(/^https?:\/\/(www\.)?/, ""))}</a>` : ""}</p>
			<p class="sub">Based on: ${esc(p.basis)} Last checked ${esc(p.checked)}. If it is outdated, change the selection after choosing it; corrections to <a href="presets.json">presets.json</a> are welcome, see <a href="contributing.html#presets">Contributing</a>.</p>
			${p.notes.length ? `<ul class="pd-notes">${p.notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
			<h3 class="pd-h">Selects</h3>${selectionHtml(p)}`;
		actions = `<button type="button" class="jb-download" data-pd-apply>${presetActive(p) ? "Clear the selection" : "Choose this preset"}</button><button type="button" class="linkbutton" data-close>Close</button>`;
	} else {
		const differs = !presetActive(p);
		body = `${nameField(p.name)}<h3 class="pd-h">Selects</h3>${selectionHtml(p)}
			${differs ? `<label class="jb-check"><input type="checkbox" id="pd-replace"> Replace this with the current selection:</label>${selectionHtml(cur)}` : `<p class="sub">This is the current selection.</p>`}`;
		actions = `<button type="button" class="jb-download" data-pd-save>Save</button><button type="button" class="linkbutton" data-pd-delete>Delete</button><button type="button" class="linkbutton" data-close>Cancel</button>`;
	}
	d.innerHTML = `<div class="jb-inner">
		<header class="jb-head"><h2 id="pd-title">${esc(!p ? "Save as a preset" : p.builtin ? `Preset: ${p.name}` : `Your preset: ${p.name}`)}</h2><button type="button" class="jb-close" data-close aria-label="Close">×</button></header>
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
		const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "tool";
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
	if (q("[data-pd-apply]")) { const id = PD.id; d.close(); return applyPreset(id); }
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
