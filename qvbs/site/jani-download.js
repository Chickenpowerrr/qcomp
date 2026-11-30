/* QVBS 2: tailored JANI downloads, built entirely in the browser.
 *
 * For one instance the user picks the properties and the JANI extensions their tool supports, and whether to fill in
 * the instance's parameter values. The file is made from ONE of the instance's JANI files: the one with the fewest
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

/* ------------------------------------------------------------ the panel */

function janiBuilderHtml(m, inst, cinst, full) {
	const files = janiFilesOf(inst, full);
	if (!files.length) return "";
	const propNames = full.properties.map(p => p.name).filter(p => files.some(f => f.properties.includes(p)));
	const extensions = [...new Set(files.flatMap(f => f.requires.filter(isExtension)))].sort();
	// Pre-fill from the overview filters: the extensions of an "Only these" selection, and the chosen property types.
	const filterExt = S.filters && S.modes && S.modes.req === "only" ? [...S.filters.req].filter(isExtension) : null;
	const supported = new Set(filterExt && S.filters.req.size ? filterExt : extensions);
	const types = S.filters ? S.filters.prop : new Set();
	const typeOf = name => ptypeAbbrev((full.properties.find(p => p.name === name) || {}).type || "");
	let chosen = propNames.filter(p => !types.size || types.has(typeOf(p)));
	if (!chosen.length) chosen = propNames;
	const open = cinst["open-parameters"] || {};
	const hasOpen = Object.keys(open).length > 0;
	// What each property needs at least: the extensions of the simplest file that contains it.
	const needs = p => (files.find(f => f.properties.includes(p)) || { requires: [] }).requires.filter(isExtension);
	const base = files[0].requires.filter(isExtension);
	return `<details class="jani-builder" data-instance="${esc(inst.id)}">
		<summary>Download a tailored JANI file</summary>
		<div class="jb-body">
			<p class="sub">Choose the properties and the JANI extensions your tool supports${hasOpen ? ", and whether to fill in the parameter values" : ""}. The file is made in your browser from this instance's JANI files; values are copied exactly.</p>
			${extensions.length ? `<fieldset class="jb-ext"><legend>My tool supports</legend>${extensions.map(r =>
				`<label title="${esc(reqTitle(r))}"><input type="checkbox" data-ext="${esc(r)}"${supported.has(r) ? " checked" : ""}> ${esc(reqLabel(r))}</label>`).join("")}</fieldset>` : ""}
			<fieldset class="jb-props"><legend>Properties</legend>${propNames.map(p => {
				const extra = needs(p).filter(r => !base.includes(r));
				return `<label><input type="checkbox" data-prop="${esc(p)}"${chosen.includes(p) ? " checked" : ""}> <code>${esc(p)}</code> <span class="ptype" title="${esc(PTYPES[typeOf(p)] || "")}">${esc(typeOf(p))}</span>${extra.length ? ` <span class="sub">needs ${extra.map(reqLabel).map(esc).join(", ")}</span>` : ""}</label>`;
			}).join("")}
			<span class="jb-all"><button type="button" class="linkbutton" data-all="1">all</button> · <button type="button" class="linkbutton" data-all="0">none</button></span></fieldset>
			${hasOpen ? `<label class="jb-fill"><input type="checkbox" data-fill checked> Fill in the parameter values ${fmtParams(open)}</label>` : ""}
			<p class="jb-summary"></p>
			<button type="button" class="jb-download">Download</button> <span class="jb-status sub"></span>
		</div>
	</details>`;
}

function wireJaniBuilder(root, m, inst, cinst, full) {
	const panel = root.querySelector(".jani-builder");
	if (!panel) return;
	const files = janiFilesOf(inst, full);
	const base = files[0].requires.filter(isExtension);
	const open = cinst["open-parameters"] || {};
	const state = () => ({
		supported: new Set([...panel.querySelectorAll("[data-ext]")].filter(x => x.checked).map(x => x.dataset.ext)),
		chosen: new Set([...panel.querySelectorAll("[data-prop]")].filter(x => x.checked && !x.disabled).map(x => x.dataset.prop)),
		fill: !!(panel.querySelector("[data-fill]") || {}).checked,
	});
	// e.g. brp.16-2.jani (parameters filled in), brp.selected.jani (some properties left out), csma.2-2.multi.jani (unchanged)
	const fileName = (src, st) => {
		const stem = src.file.replace(/\.jani(\.gz)?$/, "");
		const all = src.properties.every(p => st.chosen.has(p));
		return (st.fill && Object.keys(open).length ? inst.id : stem) + (all ? "" : ".selected") + ".jani";
	};
	const update = () => {
		const { supported } = state();
		const readable = readableFiles(files, supported);
		// A property is available if some readable file contains it.
		for (const box of panel.querySelectorAll("[data-prop]")) {
			const ok = readable.some(f => f.properties.includes(box.dataset.prop));
			box.disabled = !ok;
			box.closest("label").classList.toggle("jb-off", !ok);
			box.closest("label").title = ok ? "" : "Needs an extension your tool does not support";
		}
		const st = state();
		const summary = panel.querySelector(".jb-summary"), button = panel.querySelector(".jb-download");
		const src = st.chosen.size ? sourceFile(files, st.supported, st.chosen) : null;
		button.disabled = !src;
		if (!readable.length) {
			const missing = base.filter(r => !supported.has(r));
			summary.innerHTML = `Every JANI file of this instance declares ${missing.map(reqLabel).map(esc).join(", ")}, so none can be offered without ${missing.length > 1 ? "them" : "it"}.`;
		} else if (!st.chosen.size) {
			summary.innerHTML = `Choose at least one property.`;
		} else if (!src) {
			summary.innerHTML = `No single file contains all chosen properties; download them in two parts.`;
		} else {
			const n = src.properties.filter(p => st.chosen.has(p)).length;
			summary.innerHTML = `<span class="mono">${esc(fileName(src, st))}</span>: from <span class="mono">${esc(src.file)}</span> with ${n} of ${src.properties.length} properties`
				+ (st.fill && Object.keys(open).length ? `, parameters filled in` : "")
				+ `. Requires ${src.requires.map(reqLabel).map(esc).join(", ")}.`;
		}
		button.textContent = src ? `Download ${fileName(src, st)}` : "Download";
		panel.querySelector(".jb-status").textContent = "";
	};
	panel.addEventListener("change", update);
	panel.addEventListener("click", async e => {
		const all = e.target.closest("[data-all]");
		if (all) {
			for (const box of panel.querySelectorAll("[data-prop]")) if (!box.disabled) box.checked = all.dataset.all === "1";
			update();
			return;
		}
		if (!e.target.closest(".jb-download")) return;
		const st = state();
		const src = sourceFile(files, st.supported, st.chosen);
		if (!src) return;
		const status = panel.querySelector(".jb-status");
		status.textContent = "Preparing…";
		try {
			const text = await fetchJaniText(fileHref(m, src.file), src.compression);
			const doc = parseJsonRaw(text);
			doc.properties = (doc.properties || []).filter(p => st.chosen.has(p.name));
			let filled = 0;
			if (st.fill) for (const c of doc.constants || []) {
				if (!("value" in c) && open[c.name] !== undefined) { c.value = janiValue(open[c.name]); filled++; }
			}
			const name = fileName(src, st);
			saveFile(stringifyJani(doc) + "\n", name);
			status.textContent = `Saved ${name} (${doc.properties.length} ${doc.properties.length === 1 ? "property" : "properties"}${filled ? `, ${filled} ${filled === 1 ? "constant" : "constants"} set` : ""}).`;
		} catch (err) {
			status.textContent = `Could not build the file: ${err.message}`;
		}
	});
	update();
}

/* A parameter value as a JANI literal; numbers keep the text they have in model.json. */
function janiValue(v) {
	return typeof v === "number" ? new RawNumber(String(v)) : v;
}

async function fetchJaniText(url, compression) {
	const r = await fetch(url);
	if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
	if (compression !== "gzip") return r.text();
	if (typeof DecompressionStream === "undefined") throw new Error("this browser cannot unpack gzip files");
	return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).text();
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
