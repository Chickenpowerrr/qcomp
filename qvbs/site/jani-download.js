/* QVBS 2: tailored JANI downloads, built entirely in the browser.
 *
 * The "Build a JANI file" dialog: for one instance the user picks the properties, whether to fill in the instance's
 * parameter values, and (remembered for all models) the JANI extensions their tool supports. The file is made from ONE of the instance's JANI files: the one with the fewest
 * requirements that contains every chosen property (extension files such as foo.multi.jani repeat their base file's
 * properties). Model parts are never mixed, because the files of an instance may encode the model differently.
 * Unchosen properties are removed and open constants get their values; nothing else changes.
 *
 * Numbers are kept exactly as written: JANI files may contain decimals with more digits than a double holds, and
 * exact model checkers read them as rationals. So the file is parsed with a small parser that keeps number literals
 * as text (RawNumber) instead of JSON.parse.
 */

class RawNumber {
	constructor(text) { this.text = text; }
}

/* JSON.parse, but numbers become RawNumber objects with their literal text. Iterative, so deeply nested JANI
 * expressions do not overflow the call stack. */
function parseJsonRaw(text) {
	if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
	let i = 0;
	const n = text.length, stack = [];
	const NUM = /-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
	const fail = what => { throw new SyntaxError(`invalid JSON: ${what} at character ${i}`); };
	const ws = () => {
		while (i < n) {
			const c = text.charCodeAt(i);
			if (c === 32 || c === 10 || c === 13 || c === 9) i++; else break;
		}
	};
	const str = () => {
		let j = i + 1;
		for (;;) {
			if (j >= n) fail("unterminated string");
			const c = text.charCodeAt(j);
			if (c === 92) { j += 2; continue; }
			if (c === 34) break;
			j++;
		}
		const raw = text.slice(i, j + 1);
		i = j + 1;
		return raw.indexOf("\\") < 0 ? raw.slice(1, -1) : JSON.parse(raw);
	};
	const key = frame => {
		ws();
		if (text[i] !== '"') fail("expected a key");
		frame.key = str();
		ws();
		if (text[i] !== ":") fail("expected ':'");
		i++;
	};
	for (;;) {
		ws();
		const ch = text[i];
		let value;
		if (ch === "{") {
			i++; ws();
			if (text[i] === "}") { i++; value = {}; }
			else { const frame = { c: {}, arr: false, key: null }; stack.push(frame); key(frame); continue; }
		} else if (ch === "[") {
			i++; ws();
			if (text[i] === "]") { i++; value = []; }
			else { stack.push({ c: [], arr: true }); continue; }
		} else if (ch === '"') value = str();
		else if (text.startsWith("true", i)) { i += 4; value = true; }
		else if (text.startsWith("false", i)) { i += 5; value = false; }
		else if (text.startsWith("null", i)) { i += 4; value = null; }
		else {
			NUM.lastIndex = i;
			const m = NUM.exec(text);
			if (!m) fail("unexpected character");
			i += m[0].length;
			value = new RawNumber(m[0]);
		}
		// Store the value in its container; close every container that ends here.
		for (;;) {
			if (!stack.length) {
				ws();
				if (i !== n) fail("unexpected text after the end");
				return value;
			}
			const f = stack[stack.length - 1];
			if (f.arr) f.c.push(value); else f.c[f.key] = value;
			ws();
			const d = text[i];
			if (d === ",") { i++; if (!f.arr) key(f); break; }
			if (d === (f.arr ? "]" : "}")) { i++; stack.pop(); value = f.c; continue; }
			fail("expected ',' or a closing bracket");
		}
	}
}

/* JSON text with RawNumber literals written as they were read. The outer levels are indented; deeper levels
 * (expressions) are written compactly to keep large files small. */
function stringifyJani(v, depth = 0) {
	if (v instanceof RawNumber) return v.text;
	if (v === null || typeof v !== "object") return JSON.stringify(v);
	const pretty = depth < 4;
	const pad = pretty ? "\n" + "\t".repeat(depth + 1) : "", end = pretty ? "\n" + "\t".repeat(depth) : "";
	const sep = pretty ? "," : ",", colon = pretty ? ": " : ":";
	if (Array.isArray(v)) return v.length ? "[" + v.map(x => pad + stringifyJani(x, depth + 1)).join(sep) + end + "]" : "[]";
	const keys = Object.keys(v);
	return keys.length ? "{" + keys.map(k => pad + JSON.stringify(k) + colon + stringifyJani(v[k], depth + 1)).join(sep) + end + "}" : "{}";
}

/* ------------------------------------------------------------ choosing the source file */

/* The instance's local JANI files with their model.json entries, fewest requirements first. */
function janiFilesOf(inst, full) {
	const byName = Object.fromEntries(full.files.filter(f => f.file).map(f => [f.file, f]));
	return inst.files.map(name => byName[name]).filter(f => f && f.format === "jani")
		.sort((a, b) => a.requires.length - b.requires.length || a.file.localeCompare(b.file));
}

const isExtension = r => r.startsWith("jani:");

/* The files a tool supporting these extensions can read. */
function readableFiles(files, supported) {
	return files.filter(f => f.requires.filter(isExtension).every(r => supported.has(r)));
}

/* The file to build from: fewest requirements, readable, and containing every chosen property. */
function sourceFile(files, supported, chosen) {
	return readableFiles(files, supported).find(f => [...chosen].every(p => f.properties.includes(p))) || null;
}

/* ------------------------------------------------------------ your tool (remembered in this browser) */

/* The JANI extensions the user said their tool does (true) or does not (false) support. Extensions never decided on
 * count as supported. Stored per browser; it applies to every model. */
const SUPPORT_KEY = "qvbs.tool-support";

function loadSupport() {
	try { return JSON.parse(localStorage.getItem(SUPPORT_KEY)) || {}; } catch (e) { return {}; }
}

function saveSupport(changes) {
	try { localStorage.setItem(SUPPORT_KEY, JSON.stringify(Object.assign(loadSupport(), changes))); } catch (e) { /* private mode */ }
}

function resetSupport() {
	try { localStorage.removeItem(SUPPORT_KEY); } catch (e) { /* private mode */ }
}

function toolSupports(r) {
	const s = loadSupport();
	return r in s ? !!s[r] : true;
}

/* All JANI extensions used in the benchmark set. */
function allExtensions() {
	return (S.requirements || []).filter(isExtension);
}

/* e.g. "JANI with all extensions, and UMB", "JANI + derived-operators, functions" or "JANI without extensions, and UMB". */
function toolSummary() {
	const exts = allExtensions(), yes = exts.filter(toolSupports);
	const jani = yes.length === exts.length ? "JANI with all extensions" : yes.length ? "JANI + " + yes.map(reqLabel).join(", ") : "JANI without extensions";
	return jani + (toolSupports("umb") ? ", and UMB" : "");
}

function toolLineHtml() {
	return `<span class="tool-line">Your tool: <span class="tool-summary">${esc(toolSummary())}</span> · <button type="button" class="linkbutton" data-tool-settings>change</button></span>`;
}

function refreshToolLines() {
	for (const el of document.querySelectorAll(".tool-summary")) el.textContent = toolSummary();
}

/* ------------------------------------------------------------ the dialog */

let JB = null; // state of the open dialog

function dialogEl() {
	let d = document.getElementById("jb-dialog");
	if (!d) {
		d = document.createElement("dialog");
		d.id = "jb-dialog";
		d.className = "jb-dialog";
		d.setAttribute("aria-labelledby", "jb-title");
		document.body.appendChild(d);
		d.addEventListener("close", onDialogClose);
		d.addEventListener("click", onDialogClick);
		d.addEventListener("change", onDialogChange);
		d.addEventListener("mousedown", e => { if (e.target === d) d.close(); }); // click on the backdrop
	}
	return d;
}

const typeOfProp = (full, name) => ptypeAbbrev((full.properties.find(p => p.name === name) || {}).type || "");

/* Open the "Build a JANI file" dialog for an instance of model m. opts.props (comma-separated names) and opts.fill
 * ("0" to keep parameters open) come from a shared link. */
function openJaniDialog(m, full, instId, opts = {}) {
	const insts = full.instances.filter(i => janiFilesOf(i, full).length);
	if (!insts.length) return;
	// A shared link fixes the extensions for this dialog (not saved): ext=derived-operators,functions (empty: none).
	const linkExt = typeof opts.ext === "string" ? new Set(opts.ext.split(",").filter(Boolean).map(x => "jani:" + x)) : null;
	JB = { mode: "build", m, full, insts, opener: document.activeElement, fill: opts.fill !== "0", linkExt, added: null };
	selectInstance((insts.find(i => i.id === instId) || insts[0]).id, opts.props ? new Set(opts.props.split(",")) : null);
	const d = dialogEl();
	if (!d.open) d.showModal();
	d.querySelector("select, input, button").focus();
}

function selectInstance(id, chosen) {
	const { full } = JB;
	JB.inst = full.instances.find(i => i.id === id);
	JB.cinst = S.instById[id];
	JB.files = janiFilesOf(JB.inst, full);
	JB.propNames = full.properties.map(p => p.name).filter(p => JB.files.some(f => f.properties.includes(p)));
	JB.note = "";
	if (chosen) chosen = new Set([...chosen].filter(p => JB.propNames.includes(p)));
	else if (S.filters && S.filters.prop && S.filters.prop.size) {
		// Pre-select the property types chosen in the overview, and say so.
		const sel = JB.propNames.filter(p => S.filters.prop.has(typeOfProp(full, p)));
		if (sel.length && sel.length < JB.propNames.length) {
			chosen = new Set(sel);
			JB.note = [...S.filters.prop].map(t => PTYPES[t] || t).join(", ").toLowerCase();
		}
	}
	JB.chosen = chosen && chosen.size ? chosen : new Set(JB.propNames);
	renderDialog();
}

function renderDialog() {
	const d = dialogEl();
	const { m, full, insts, inst, cinst, files, propNames } = JB;
	const open = cinst["open-parameters"] || {};
	const hasOpen = Object.keys(open).length > 0;
	const exts = [...new Set(files.flatMap(f => f.requires.filter(isExtension)))].sort();
	const byType = new Map();
	for (const p of propNames) {
		const t = typeOfProp(full, p);
		if (!byType.has(t)) byType.set(t, []);
		byType.get(t).push(p);
	}
	const order = Object.keys(PTYPES);
	const types = [...byType.keys()].sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99));
	d.innerHTML = `<div class="jb-inner">
		<header class="jb-head"><h2 id="jb-title">Build a JANI file</h2><button type="button" class="jb-close" data-close aria-label="Close">×</button></header>
		<p class="sub jb-intro">One ready-to-run file for one instance of <span class="mono">${esc(m.id)}</span>, made in your browser from the stored files. Only the properties you choose are kept${hasOpen ? ", and the parameter values can be filled in" : ""}; everything else is copied unchanged.</p>
		<section class="jb-step"><h3><span class="jb-num">1</span> Instance</h3>
			${insts.length > 1 ? `<label class="jb-inst">Instance <select data-instance>${insts.map(i => `<option value="${esc(i.id)}"${i.id === inst.id ? " selected" : ""}>${esc(i.id)}</option>`).join("")}</select></label>` : `<p class="mono">${esc(inst.id)}</p>`}
			${hasOpen
				? `<label class="jb-check"><input type="checkbox" data-fill${JB.fill ? " checked" : ""}> Fill in the parameter values ${fmtParams(open)}</label>
					<p class="sub jb-help">For tools that cannot set constants themselves. Without it, the parameters stay open, as in the stored file.</p>`
				: `<p class="sub jb-help">This instance has no open parameters: its values are already fixed in the file.</p>`}
		</section>
		<section class="jb-step"><h3><span class="jb-num">2</span> Properties</h3>
			${JB.note ? `<p class="jb-prenote">Pre-selected: ${esc(JB.note)} properties, from your overview filter. <button type="button" class="linkbutton" data-all="1">Select all</button></p>` : ""}
			${types.map(t => `<div class="jb-group"><div class="jb-group-name">${esc(PTYPES[t] || "Other")}</div>${byType.get(t).map(p =>
				`<label class="jb-prop"><input type="checkbox" data-prop="${esc(p)}"${JB.chosen.has(p) ? " checked" : ""}> <code>${esc(p)}</code><span class="jb-reason"></span></label>`).join("")}</div>`).join("")}
			<p class="jb-all"><button type="button" class="linkbutton" data-all="1">Select all</button> · <button type="button" class="linkbutton" data-all="0">none</button></p>
		</section>
		<section class="jb-step"><h3><span class="jb-num">3</span> Your tool supports</h3>
			${JB.linkExt
				? `<p class="jb-prenote">From the shared link, for this file only (not saved). <button type="button" class="linkbutton" data-mine>Use my tool's settings</button></p>`
				: `<p class="sub jb-help">Applies to all models and is remembered in this browser. <button type="button" class="linkbutton" data-reset>Reset</button></p>`}
			<div class="jb-exts"><label class="jb-fixed"><input type="checkbox" checked disabled> JANI</label>${exts.map(r =>
				`<label title="${esc(reqTitle(r))}"><input type="checkbox" data-ext="${esc(r)}"${extInitially(r) ? " checked" : ""}> ${esc(reqLabel(r))}</label>`).join("")}</div>
			<div class="jb-added"></div>
		</section>
		<section class="jb-result" aria-live="polite"></section>
		<details class="jb-how"><summary>How is this file made?</summary>
			<p>The dialog takes the stored JANI file with the fewest requirements that contains every chosen property (files such as <code>*.multi.jani</code> repeat the properties of their base file), unpacks it if it is compressed, and changes only two things: the properties you did not choose are removed, and, if ticked, the open parameters get their values. Model parts of different files are never mixed. Numbers are copied exactly as written, without rounding to floating point. Everything happens in your browser; nothing is uploaded, and the stored files stay as they are.</p>
		</details>
	</div>`;
	updateDialog();
}

function extInitially(r) {
	return JB.linkExt ? JB.linkExt.has(r) : toolSupports(r);
}

/* Change the tool support from the dialog: saved for all models, unless the extensions come from a shared link. */
function setToolExt(r, on) {
	if (JB && JB.mode === "build" && JB.linkExt) {
		if (on) JB.linkExt.add(r); else JB.linkExt.delete(r);
		return;
	}
	saveSupport({ [r]: on });
	refreshToolLines();
}

function dialogState() {
	const d = dialogEl();
	const exts = [...d.querySelectorAll("[data-ext]")];
	return {
		supported: new Set(exts.filter(x => x.checked).map(x => x.dataset.ext)),
		chosen: new Set([...d.querySelectorAll("[data-prop]")].filter(x => x.checked && !x.disabled).map(x => x.dataset.prop)),
		checked: new Set([...d.querySelectorAll("[data-prop]")].filter(x => x.checked).map(x => x.dataset.prop)),
		fill: !!(d.querySelector("[data-fill]") || {}).checked,
	};
}

// e.g. brp.16-2.jani (parameters filled in), brp.selected.jani (properties left out), csma.2-2.multi.jani (unchanged)
function builtFileName(src, st) {
	const open = JB.cinst["open-parameters"] || {};
	const stem = src.file.replace(/\.jani(\.gz)?$/, "");
	const all = src.properties.every(p => st.chosen.has(p));
	return (st.fill && Object.keys(open).length ? JB.inst.id : stem) + (all ? "" : ".selected") + ".jani";
}

const allowButtons = list => list.map(r => `<button type="button" class="linkbutton" data-allow="${esc(r)}" title="Adds ${esc(reqLabel(r))} to Your tool (step 3), for all models">add ${esc(reqLabel(r))} to my tool</button>`).join(" · ");

function updateDialog() {
	const d = dialogEl();
	const { m, files, propNames } = JB;
	const open = JB.cinst["open-parameters"] || {};
	const hasOpen = Object.keys(open).length > 0;
	const supported = dialogState().supported;
	const readable = readableFiles(files, supported);
	// Properties that no readable file contains are shown greyed out, with the extensions they need.
	for (const box of d.querySelectorAll("[data-prop]")) {
		const p = box.dataset.prop;
		const ok = readable.some(f => f.properties.includes(p));
		box.disabled = !ok;
		const label = box.closest("label");
		label.classList.toggle("jb-off", !ok);
		const need = ok ? [] : (files.find(f => f.properties.includes(p)) || { requires: [] }).requires.filter(r => isExtension(r) && !supported.has(r));
		label.querySelector(".jb-reason").innerHTML = need.length ? ` needs ${need.map(r => `${esc(reqLabel(r))} (<button type="button" class="linkbutton" data-allow="${esc(r)}" title="Adds ${esc(reqLabel(r))} to Your tool (step 3), for all models">add to my tool</button>)`).join(", ")}` : "";
	}
	const st = dialogState();
	JB.chosen = st.checked;
	JB.fill = st.fill;
	const result = d.querySelector(".jb-result");
	const src = st.chosen.size ? sourceFile(files, st.supported, st.chosen) : null;
	if (!readable.length) {
		const missing = [...new Set(files.flatMap(f => f.requires.filter(r => isExtension(r) && !supported.has(r))))];
		result.innerHTML = `<p class="jb-problem">Every stored JANI file of this instance needs ${missing.map(reqLabel).map(esc).join(", ")}, which your tool does not support. ${allowButtons(missing)}</p>`;
	} else if (!st.chosen.size) {
		const blocked = [...st.checked];
		const missing = [...new Set(blocked.flatMap(p => (files.find(f => f.properties.includes(p)) || { requires: [] }).requires.filter(r => isExtension(r) && !supported.has(r))))];
		result.innerHTML = blocked.length
			? `<p class="jb-problem">The chosen properties need ${missing.map(reqLabel).map(esc).join(", ")}, which your tool does not support. ${allowButtons(missing)} or <button type="button" class="linkbutton" data-all="1">select all available properties</button></p>`
			: `<p class="jb-problem">Choose at least one property.</p>`;
	} else if (!src) {
		result.innerHTML = `<p class="jb-problem">No single stored file contains all chosen properties. Build them as two files.</p>`;
	} else {
		const name = builtFileName(src, st);
		const removed = src.properties.filter(p => !st.chosen.has(p));
		const kept = src.properties.length - removed.length;
		const changes = [];
		changes.push(removed.length
			? `keeps ${kept} of ${src.properties.length} properties; removes ${removed.slice(0, 6).map(p => `<code>${esc(p)}</code>`).join(", ")}${removed.length > 6 ? ` and ${removed.length - 6} more` : ""}`
			: `keeps all ${src.properties.length} properties`);
		if (hasOpen) changes.push(st.fill ? `sets ${fmtParams(open)}` : `leaves the parameters ${Object.keys(open).map(k => `<code>${esc(k)}</code>`).join(", ")} open`);
		if (src.compression) changes.push(`unpacked from ${esc(src.compression)}`);
		const identical = !removed.length && !(hasOpen && st.fill) && !src.compression;
		// Ticked properties that are left out because the tool does not support what they need.
		const blocked = [...st.checked].filter(p => !st.chosen.has(p));
		const blockedNeed = [...new Set(blocked.flatMap(p => (files.find(f => f.properties.includes(p)) || { requires: [] }).requires.filter(r => isExtension(r) && !supported.has(r))))];
		result.innerHTML = `<div class="jb-card">
			<div class="jb-file"><span class="mono">${esc(name)}</span></div>
			${blocked.length ? `<p class="jb-problem">Left out, because your tool does not support ${blockedNeed.map(reqLabel).map(esc).join(", ")}: ${blocked.map(p => `<code>${esc(p)}</code>`).join(", ")}. ${allowButtons(blockedNeed)}</p>` : ""}
			<div class="sub">Made from the stored file <a class="mono" href="${esc(fileHref(m, src.file))}" download>${esc(src.file)}</a>. ${identical ? "Identical to it." : "Compared with it, the file:"}</div>
			${identical ? "" : `<ul class="jb-changes">${changes.map(c => `<li>${c}</li>`).join("")}</ul>`}
			<div class="jb-req">Requires ${src.requires.map(r => `<span class="ptype" title="${esc(reqTitle(r))}">${esc(reqLabel(r))}</span>`).join(" ")}</div>
			<div class="jb-actions">
				<button type="button" class="jb-download">Download ${esc(name)}</button>
				<button type="button" class="linkbutton" data-copy-link>Copy link to these settings</button>
			</div>
			<p class="jb-status sub" role="status"></p>
		</div>`;
	}
	syncDialogHash(st);
}

/* Keep the dialog's settings in the URL, so the link can be shared: #brp?build=brp.16-2&props=p1,p2&fill=0. */
function syncDialogHash(st) {
	const params = new URLSearchParams();
	params.set("build", JB.inst.id);
	if (JB.propNames.some(p => !st.checked.has(p))) params.set("props", [...st.checked].join(","));
	if (Object.keys(JB.cinst["open-parameters"] || {}).length && !st.fill) params.set("fill", "0");
	const exts = [...new Set(JB.files.flatMap(f => f.requires.filter(isExtension)))];
	if (exts.length) params.set("ext", exts.filter(r => st.supported.has(r)).map(r => r.slice(5)).join(","));
	history.replaceState(null, "", location.pathname + location.search + "#" + encodeURIComponent(JB.m.id) + "?" + params.toString().replace(/%2C/g, ","));
}

function onDialogClose() {
	// Only tidy the URL if it still belongs to this dialog's model (the user may have navigated elsewhere).
	if (JB && JB.mode === "build" && parseHash().id === JB.m.id) history.replaceState(null, "", location.pathname + location.search + "#" + encodeURIComponent(JB.m.id));
	const opener = JB && JB.opener;
	JB = null;
	if (opener && document.contains(opener)) opener.focus();
}

function onDialogChange(e) {
	const t = e.target;
	if (t.dataset.ext !== undefined) {
		setToolExt(t.dataset.ext, t.checked);
		if (JB && JB.mode === "tool") return;
	}
	if (!JB || JB.mode !== "build") return;
	if (t.dataset.instance !== undefined) return selectInstance(t.value, JB.chosen);
	updateDialog();
}

async function onDialogClick(e) {
	const d = dialogEl();
	const q = sel => e.target.closest(sel);
	if (q("[data-close]")) return d.close();
	if (q("[data-reset]")) {
		resetSupport();
		refreshToolLines();
		return JB.mode === "tool" ? renderToolDialog() : renderDialog();
	}
	const fromPreset = q("[data-from-preset]");
	if (fromPreset) {
		const p = presetById(fromPreset.dataset.fromPreset);
		saveSupport(Object.fromEntries(["umb", ...allExtensions()].map(r => [r, p.requires.has(r)])));
		refreshToolLines();
		return renderToolDialog();
	}
	if (q("[data-mine]")) {
		JB.linkExt = null;
		return renderDialog();
	}
	const allow = q("[data-allow]"), undo = q("[data-undo]");
	if (allow || undo) {
		const r = (allow || undo).dataset.allow || undo.dataset.undo;
		setToolExt(r, !!allow);
		const box = d.querySelector(`[data-ext="${CSS.escape(r)}"]`);
		if (box) box.checked = !!allow;
		d.querySelector(".jb-added").innerHTML = allow
			? `<p class="jb-prenote">Added ${esc(reqLabel(r))} to ${JB.linkExt ? "the extensions for this file" : "your tool, for all models"}. <button type="button" class="linkbutton" data-undo="${esc(r)}">Undo</button></p>`
			: "";
		return updateDialog();
	}
	const all = q("[data-all]");
	if (all) {
		for (const box of d.querySelectorAll("[data-prop]")) if (!box.disabled) box.checked = all.dataset.all === "1";
		JB.note = "";
		const note = d.querySelector(".jb-prenote");
		if (note) note.remove();
		return updateDialog();
	}
	const copy = q("[data-copy-link]");
	if (copy) {
		const done = text => { copy.textContent = text; setTimeout(() => { copy.textContent = "Copy link to these settings"; }, 1500); };
		try { await navigator.clipboard.writeText(location.href); done("Link copied"); } catch (err) { done("Copy failed"); }
		return;
	}
	if (q(".jb-download")) return buildAndSave();
}

async function buildAndSave() {
	const d = dialogEl();
	const st = dialogState();
	const src = sourceFile(JB.files, st.supported, st.chosen);
	if (!src) return;
	const open = JB.cinst["open-parameters"] || {};
	const status = d.querySelector(".jb-status");
	status.textContent = "Preparing…";
	try {
		const text = await fetchJaniText(fileHref(JB.m, src.file), src.compression);
		const doc = parseJsonRaw(text);
		doc.properties = (doc.properties || []).filter(p => st.chosen.has(p.name));
		let filled = 0;
		if (st.fill) for (const c of doc.constants || []) {
			if (!("value" in c) && open[c.name] !== undefined) { c.value = janiValue(open[c.name]); filled++; }
		}
		const name = builtFileName(src, st);
		saveFile(stringifyJani(doc) + "\n", name);
		const n = doc.properties.length;
		status.textContent = `Saved ${name}: ${n} ${n === 1 ? "property" : "properties"}${filled ? `, ${filled} ${filled === 1 ? "parameter" : "parameters"} filled in` : ""}.`;
	} catch (err) {
		status.textContent = `Could not build the file: ${err.message}`;
	}
}

/* ------------------------------------------------------------ the "Your tool" dialog */

function openToolSettings() {
	JB = { mode: "tool", opener: document.activeElement };
	renderToolDialog();
	const d = dialogEl();
	if (!d.open) d.showModal();
	d.querySelector("input, button").focus();
}

function renderToolDialog() {
	const d = dialogEl();
	d.innerHTML = `<div class="jb-inner">
		<header class="jb-head"><h2 id="jb-title">Your tool</h2><button type="button" class="jb-close" data-close aria-label="Close">×</button></header>
		<p class="sub jb-intro">Tick what your tool reads. <em>Build JANI</em> then only offers properties your tool can read, for every model. This is stored in this browser only. To filter the overview on what a tool supports, use the Presets there.</p>
		${(S.presets || []).some(p => p.requires.has("jani")) ? `<p class="sub">Take the formats and extensions from a preset: ${S.presets.filter(p => p.requires.has("jani")).map(p => `<button type="button" class="linkbutton" data-from-preset="${esc(p.id)}">${esc(p.name)}</button>`).join(" · ")}</p>` : ""}
		<div class="jb-group-name">Formats</div>
		<div class="jb-exts jb-exts-list"><label class="jb-fixed"><input type="checkbox" checked disabled> <span><strong>JANI</strong> <span class="sub">${esc(REQ_INFO.jani)}</span></span></label>
			<label><input type="checkbox" data-ext="umb"${toolSupports("umb") ? " checked" : ""}> <span><strong>UMB</strong> <span class="sub">${esc(REQ_INFO.umb)}</span></span></label></div>
		<div class="jb-group-name">JANI extensions</div>
		<div class="jb-exts jb-exts-list">${allExtensions().map(r =>
			`<label><input type="checkbox" data-ext="${esc(r)}"${toolSupports(r) ? " checked" : ""}> <span><strong>${esc(reqLabel(r))}</strong> <span class="sub">${esc(REQ_INFO[r] || "")}</span></span></label>`).join("")}</div>
		<div class="jb-actions"><button type="button" class="linkbutton" data-reset>Reset</button>
			<button type="button" class="jb-download" data-close>Done</button></div>
	</div>`;
}

/* A parameter value as a JANI literal; numbers keep the text they have in model.json. */
function janiValue(v) {
	return typeof v === "number" ? new RawNumber(String(v)) : v;
}

async function fetchJaniText(url, compression) {
	const r = await fetch(url);
	if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
	if (compression !== "gzip") return r.text();
	// Some servers send *.gz files with "Content-Encoding: gzip", so the browser has already unpacked them:
	// only unpack if the bytes still start with the gzip magic number.
	const bytes = new Uint8Array(await r.arrayBuffer());
	if (!(bytes[0] === 0x1f && bytes[1] === 0x8b)) return new TextDecoder().decode(bytes);
	if (typeof DecompressionStream === "undefined") throw new Error("this browser cannot unpack gzip files");
	return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
}

function saveFile(text, name) {
	const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
	const a = document.createElement("a");
	a.href = url;
	a.download = name;
	document.body.appendChild(a);
	a.click();
	a.remove();
	setTimeout(() => URL.revokeObjectURL(url), 10000);
}
