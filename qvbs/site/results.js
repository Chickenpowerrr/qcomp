/* QVBS 2 run comparison page. Selection is kept in the query string:
 * results.html?models=brp,erlang&scale=cpu&x=<config>&y=<config>
 * Loads catalogue.json, cpu-data.json, the selected models' model.json and their run files. */
"use strict";

const R = {
	cat: null, cpus: {}, models: {}, groups: {},
	selected: [], scale: "raw", x: "", y: "",
	loaded: {},     // model id -> [{instance, model, config, run, file}]
	loading: null,
};

function esc(s) {
	return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function fetchJson(path) {
	const r = await fetch(path);
	if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
	return r.json();
}

function fmtTime(t) {
	if (t === null || t === undefined) return "—";
	if (t >= 100) return t.toFixed(0);
	if (t >= 1) return t.toFixed(2);
	return t.toPrecision(2);
}

function configOf(tool) {
	return `${tool.name} ${tool.version}${tool.variant && tool.variant.length ? ` (${tool.variant.join(", ")})` : ""}`;
}

function cpuFactor(cpu) {
	const c = R.cpus[cpu];
	const b = c && (c.benchmarks || []).find(b => b.type === "single-threaded");
	return b ? b.rating / 1000 : null;
}

/* Time to show for a run: raw seconds, or CPU-scaled (null if the CPU has no rating). */
function shownTime(e) {
	if (R.scale === "raw") return e.run.time;
	const f = cpuFactor(e.run.system.cpu);
	return f === null ? null : e.run.time * f;
}

// ------------------------------------------------------------ query string

function readQuery() {
	const p = new URLSearchParams(location.search);
	const ids = new Set((p.get("models") || "").split(",").filter(id => R.models[id]));
	for (const g of (p.get("g") || "").split(",").filter(Boolean)) {
		for (const m of R.cat.models) if (m.groups.includes(g)) ids.add(m.id);
	}
	R.selected = [...ids];
	R.scale = p.get("scale") === "cpu" ? "cpu" : "raw";
	R.x = p.get("x") || "";
	R.y = p.get("y") || "";
}

function writeQuery() {
	const p = new URLSearchParams();
	if (R.selected.length) p.set("models", R.selected.join(","));
	if (R.scale !== "raw") p.set("scale", R.scale);
	if (R.x) p.set("x", R.x);
	if (R.y) p.set("y", R.y);
	const qs = p.toString().replace(/%2C/g, ",");
	history.replaceState(null, "", location.pathname + (qs ? "?" + qs : ""));
}

// ------------------------------------------------------------ loading

async function loadModel(id) {
	if (R.loaded[id]) return R.loaded[id];
	const m = R.models[id];
	const full = await fetchJson(`${m.path}/model.json`);
	const entries = await Promise.all((full.runs || []).map(async r => {
		try {
			const run = await fetchJson(`${m.path}/${r.file}`);
			return { instance: r.instance, model: id, config: configOf(run.tool), run, file: `${m.path}/${r.file}` };
		} catch (e) {
			return null;
		}
	}));
	return (R.loaded[id] = entries.filter(Boolean));
}

// ------------------------------------------------------------ rendering

function renderSelection() {
	document.getElementById("selected").innerHTML = R.selected.map(id =>
		`<button type="button" class="chip on" data-remove="${esc(id)}" title="Remove">${esc(R.models[id].name)} <span class="count">✕</span></button>`).join("");
	for (const input of document.querySelectorAll('input[name="scale"]')) input.checked = input.value === R.scale;
}

async function render() {
	renderSelection();
	writeQuery();
	const out = document.getElementById("out");
	if (!R.selected.length) {
		out.innerHTML = `<p class="status">Select one or more models.</p>`;
		return;
	}
	out.innerHTML = `<p class="status">Loading runs…</p>`;
	const token = (R.loading = {});
	const lists = await Promise.all(R.selected.map(loadModel));
	if (token !== R.loading) return; // a newer render started
	const entries = lists.flat();
	const linked = entries.filter(e => e.instance);
	const unlinked = entries.length - linked.length;

	// Latest run per (instance, configuration).
	const cell = {};
	for (const e of linked) {
		const k = e.instance + "\u0000" + e.config;
		if (!cell[k] || e.run.date > cell[k].run.date) cell[k] = e;
	}
	const configs = [...new Set(linked.map(e => e.config))].sort();
	const instances = [];
	for (const id of R.selected) {
		for (const iid of R.models[id].instances) if (configs.some(c => cell[iid + "\u0000" + c])) instances.push({ model: id, id: iid });
	}
	if (!instances.length) {
		out.innerHTML = `<p class="status">The selected models have no tool runs yet.</p>`;
		return;
	}
	if (!configs.includes(R.x)) R.x = configs[0];
	if (!configs.includes(R.y)) R.y = configs[1] || configs[0];
	writeQuery();

	const head = `<tr><th>Instance</th>${configs.map(c => `<th class="num">${esc(c)}</th>`).join("")}</tr>`;
	let lastModel = null;
	const rows = instances.map(inst => {
		const times = configs.map(c => { const e = cell[inst.id + "\u0000" + c]; return e ? shownTime(e) : null; });
		const best = Math.min(...times.filter(t => t !== null));
		const sep = inst.model !== lastModel ? `<tr class="group-row"><td colspan="${configs.length + 1}"><a href="./#${esc(inst.model)}">${esc(R.models[inst.model].name)}</a></td></tr>` : "";
		lastModel = inst.model;
		const tds = configs.map((c, i) => {
			const e = cell[inst.id + "\u0000" + c];
			if (!e) return `<td class="num na">·</td>`;
			const t = times[i];
			const title = `${e.run.system.cpu}, ${e.run.system.ram} GB, ${e.run.date}${typeof e.run.memory === "number" ? `, ${(e.run.memory / 1048576).toFixed(0)} MB` : ""}`;
			const text = t === null ? `<span class="muted" title="No CPU rating; unscaled seconds">${fmtTime(e.run.time)}</span>` : fmtTime(t);
			return `<td class="num${t !== null && t === best ? " best" : ""}"><a href="${esc(e.file)}" title="${esc(title)}">${text}</a></td>`;
		}).join("");
		return `${sep}<tr><td class="mono nowrap">${esc(inst.id)}</td>${tds}</tr>`;
	}).join("");

	const opts = sel => configs.map(c => `<option${c === sel ? " selected" : ""}>${esc(c)}</option>`).join("");
	out.innerHTML = `
		<section class="panel">
			<h2>Run times ${R.scale === "cpu" ? "(CPU-scaled)" : "(seconds)"}</h2>
			<p class="sub">${instances.length} instances, ${configs.length} tool configurations. The fastest run per instance is highlighted; hover a time for the machine, click it for the run file.${unlinked ? ` ${unlinked} run${unlinked > 1 ? "s are" : " is"} not linked to an instance and not shown.` : ""}</p>
			<div class="table-scroll"><table class="runs-table">${head}${rows}</table></div>
		</section>
		<section class="panel">
			<h2>Compare two configurations</h2>
			<div class="picker">
				<label>x <select id="cfg-x">${opts(R.x)}</select></label>
				<label>y <select id="cfg-y">${opts(R.y)}</select></label>
			</div>
			<div id="scatter"></div>
		</section>`;
	out.querySelector("#cfg-x").addEventListener("change", e => { R.x = e.target.value; writeQuery(); renderScatter(instances, cell); });
	out.querySelector("#cfg-y").addEventListener("change", e => { R.y = e.target.value; writeQuery(); renderScatter(instances, cell); });
	renderScatter(instances, cell);
}

/* Log-log scatter plot of the two configurations' times on the instances both ran. */
function renderScatter(instances, cell) {
	const pts = [];
	for (const inst of instances) {
		const a = cell[inst.id + "\u0000" + R.x], b = cell[inst.id + "\u0000" + R.y];
		if (!a || !b) continue;
		const x = shownTime(a), y = shownTime(b);
		if (x === null || y === null) continue;
		pts.push({ id: inst.id, x: Math.max(x, 1e-3), y: Math.max(y, 1e-3) });
	}
	const el = document.getElementById("scatter");
	if (R.x === R.y) { el.innerHTML = `<p class="muted">Choose two different configurations.</p>`; return; }
	if (!pts.length) { el.innerHTML = `<p class="muted">No instance was run with both configurations${R.scale === "cpu" ? " on CPUs with a rating" : ""}.</p>`; return; }

	const lo = Math.floor(Math.log10(Math.min(...pts.map(p => Math.min(p.x, p.y)))));
	const hi = Math.ceil(Math.log10(Math.max(...pts.map(p => Math.max(p.x, p.y)))) + 1e-9) || lo + 1;
	const top = Math.max(hi, lo + 1);
	const size = 360, pad = 48;
	const pos = v => pad + (Math.log10(v) - lo) / (top - lo) * size;
	const X = v => pos(v), Y = v => pad + size - (pos(v) - pad);
	let grid = "";
	for (let e = lo; e <= top; e++) {
		const v = Math.pow(10, e), label = e >= 0 ? String(v) : v.toPrecision(1);
		grid += `<line x1="${X(v)}" y1="${pad}" x2="${X(v)}" y2="${pad + size}" class="grid"/><line x1="${pad}" y1="${Y(v)}" x2="${pad + size}" y2="${Y(v)}" class="grid"/>`;
		grid += `<text x="${X(v)}" y="${pad + size + 16}" text-anchor="middle">${label}</text><text x="${pad - 6}" y="${Y(v) + 4}" text-anchor="end">${label}</text>`;
	}
	const lmin = Math.pow(10, lo), lmax = Math.pow(10, top);
	const diag = `<line x1="${X(lmin)}" y1="${Y(lmin)}" x2="${X(lmax)}" y2="${Y(lmax)}" class="diag"/>`
		+ `<line x1="${X(lmin)}" y1="${Y(lmin * 10)}" x2="${X(lmax / 10)}" y2="${Y(lmax)}" class="diag10"/>`
		+ `<line x1="${X(lmin * 10)}" y1="${Y(lmin)}" x2="${X(lmax)}" y2="${Y(lmax / 10)}" class="diag10"/>`;
	const dots = pts.map(p => `<circle cx="${X(p.x).toFixed(1)}" cy="${Y(p.y).toFixed(1)}" r="4.5" class="${p.x < p.y ? "xwin" : p.y < p.x ? "ywin" : "tie"}"><title>${esc(p.id)}: ${fmtTime(p.x)} vs ${fmtTime(p.y)}</title></circle>`).join("");
	const xw = pts.filter(p => p.x < p.y).length, yw = pts.filter(p => p.y < p.x).length;
	el.innerHTML = `
		<svg class="scatter" viewBox="0 0 ${size + pad + 36} ${size + pad + 46}" role="img" aria-label="Scatter plot of run times, ${esc(R.x)} against ${esc(R.y)}">
			${grid}${diag}${dots}
			<text x="${pad + size / 2}" y="${pad + size + 38}" text-anchor="middle" class="axis">x: ${esc(R.x)}</text>
			<text x="14" y="${pad + size / 2}" text-anchor="middle" class="axis" transform="rotate(-90 14 ${pad + size / 2})">y: ${esc(R.y)}</text>
		</svg>
		<p class="sub">${pts.length} instances run by both. <span class="key xwin"></span> x faster: ${xw} · <span class="key ywin"></span> y faster: ${yw}. Dashed lines mark a factor of 10. Times below 0.001 are drawn at 0.001.</p>`;
}

// ------------------------------------------------------------ init

async function init() {
	try {
		const [cat, cpus] = await Promise.all([fetchJson("catalogue.json"), fetchJson("cpu-data.json").catch(() => [])]);
		R.cat = cat;
		for (const c of cpus) R.cpus[c.name] = c;
		for (const m of cat.models) R.models[m.id] = m;
		for (const g of cat.groups) R.groups[g.id] = g;
	} catch (err) {
		document.getElementById("out").innerHTML = `<p class="status">Could not load catalogue.json (${esc(err.message)}). Serve the folder over HTTP, e.g. <code>python -m http.server</code> in the repository root.</p>`;
		return;
	}
	readQuery();
	const models = R.cat.models.slice().sort((a, b) => a.name.localeCompare(b.name));
	document.getElementById("add-model").innerHTML += models.map(m => `<option value="${esc(m.id)}">${esc(m.name)} (${esc(m.id)})</option>`).join("");
	const kinds = Object.fromEntries(R.cat.kinds.map(k => [k.id, k.name]));
	document.getElementById("add-group").innerHTML += R.cat.groups
		.filter(g => R.cat.models.some(m => m.groups.includes(g.id)))
		.map(g => `<option value="${esc(g.id)}">${esc(kinds[g.kind] || g.kind)}: ${esc(g.name)}</option>`).join("");

	document.getElementById("add-model").addEventListener("change", e => {
		if (e.target.value && !R.selected.includes(e.target.value)) R.selected.push(e.target.value);
		e.target.value = "";
		render();
	});
	document.getElementById("add-group").addEventListener("change", e => {
		for (const m of R.cat.models) if (m.groups.includes(e.target.value) && !R.selected.includes(m.id)) R.selected.push(m.id);
		e.target.value = "";
		render();
	});
	document.getElementById("clear-models").addEventListener("click", () => { R.selected = []; render(); });
	document.getElementById("selected").addEventListener("click", e => {
		const b = e.target.closest("[data-remove]");
		if (b) { R.selected = R.selected.filter(id => id !== b.dataset.remove); render(); }
	});
	for (const input of document.querySelectorAll('input[name="scale"]')) {
		input.addEventListener("change", e => { R.scale = e.target.value; render(); });
	}
	render();
}

init();
