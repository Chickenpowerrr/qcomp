/* QVBS 2: the window of a UMB file, with its download and its properties as text to copy.
 *
 * A UMB file cannot store properties. model.json has them in PRISM syntax ("umb-prism", scripts/umb_properties.py), over
 * the labels and rewards of the UMB file; tools that read UMB take PRISM or Modest syntax, so the Modest text is made
 * here.
 */

/* The PRISM text of a property for one instance, with the instance's parameter values filled in; null if the UMB file
 * lacks something the property needs. */
function umbPrism(p, inst) {
	const stored = p["umb-prism"], text = stored && typeof stored === "object" ? stored[inst.id] : stored;
	if (!text) return null;
	const values = inst.parameters || {};
	// a parameter is part of a bound, so it is not taken for an operator of the same name, as in R{"r"} or T=?
	return text.replace(/"[^"]*"|<<[^>]*>>|(?<=[<>=([,*/+-])[A-Za-z_]\w*\b(?![{=<>])/g, w => Object.hasOwn(values, w) ? String(values[w]) : w);
}

/* A PRISM text of umbPrism() in Modest syntax. Only what matches exactly is translated: null for anything else, so that
 * an unknown form is never translated wrongly. Modest takes one label as the goal, optionally with one negated label
 * before it. */
function umbModest(prism, formalism) {
	if (!["dtmc", "ctmc", "mdp", "ma"].includes(formalism)) return null;
	const text = prism.replace(/\((\d+)\*(\d+)\)/g, (_, a, b) => String(BigInt(a) * BigInt(b)));
	const multi = /^multi\((.*)\)$/.exec(text);
	if (!multi) return umbModestQuery(text, formalism, false);
	if (formalism !== "mdp") return null;
	const objectives = multi[1].split(/(?<=\]), /).map(o => umbModestQuery(o, formalism, true));
	return objectives.includes(null) ? null : `multi(${objectives.join(", ")})`;
}

function umbModestQuery(text, formalism, objective) {
	const chain = formalism === "dtmc" || formalism === "ctmc", discrete = formalism === "dtmc" || formalism === "mdp";
	const L = '"[^"]+"', N = "\\d+(?:\\.\\d+)?(?:[eE]-?\\d+)?", QUERY = `(min|max)?(=\\?|[<>]=?(?:${N}|\\(\\d+/\\d+\\)))`;
	const bounded = q => q === "=?" ? "" : " " + q.replace(/^[<>]=?/, "$& ");
	// P>=p is about all schedulers, so about the smallest probability; as an objective of multi it is about the chosen
	// scheduler, and Modest wants the direction in which the objective gets better. In a Markov chain all are the same.
	const opt = (o, q) => o || ((q[0] === ">") === objective ? "max" : "min");
	let m = new RegExp(`^P${QUERY} \\[ (?:!(${L}) U|F)(?:(\\{${L}\\})?<=(${N}))? (${L}) \\]$`).exec(text);
	if (m) {
		const [, o, q, avoid, reward, bound, goal] = m;
		if (!o && q === "=?" && !chain) return null;
		const b = bound ? `[${reward ? `S(${reward.slice(1, -1)})` : discrete ? "S(1)" : "T"} <= ${bound}]` : "";
		return `P${opt(o, q)}(${avoid ? `!${avoid} U${b}` : `<>${b}`} ${goal})${bounded(q)}`;
	}
	if (!discrete) return null; // in continuous time the PRISM text does not say whether a reward counts per time unit
	m = new RegExp(`^R\\{(${L})\\}${QUERY} \\[ (?:F (${L})|(C|LRA)) \\]$`).exec(text);
	if (!m || (!m[2] && m[3] === "=?" && !chain)) return null;
	const [, reward, o, q, goal, kind] = m;
	return `${kind === "LRA" ? "S" : "X"}${opt(o, q)}(S(${reward})${goal ? `, ${goal}` : ""})${bounded(q)}`;
}

/* The properties of an instance for its UMB file: {name, prism, modest}, each text null if there is none. */
function umbProperties(full, inst, names, formalism) {
	return full.properties.filter(p => names.includes(p.name)).map(p => {
		const prism = umbPrism(p, inst);
		return { name: p.name, prism, modest: prism && umbModest(prism, formalism) };
	});
}

/* One property as a line of a property file. PRISM does not allow a property with the name of a label. */
function umbLine(p, lang, labels) {
	return `${lang === "prism" && labels.has(p.name) ? "" : `"${p.name}": `}${p[lang]};`;
}

let UMB = null; // state of the open window
const UMB_LANGS = { prism: "PRISM", modest: "Modest" };

function openUmbDialog(full, inst, cinst, path) {
	const file = cinst.files.find(f => f.format === "umb" && (f.path || f.url) === path);
	if (!file) return;
	const formalism = file.translation ? file.translation.formalism : full.formalism;
	const props = umbProperties(full, inst, cinst.properties.map(p => p.name), formalism);
	UMB = { full, cinst, file, props, lang: UMB ? UMB.lang : "prism", opener: document.activeElement };
	let d = document.getElementById("umb-dialog");
	if (!d) {
		d = document.createElement("dialog");
		d.id = "umb-dialog";
		d.className = "jb-dialog";
		d.setAttribute("aria-labelledby", "umb-title");
		document.body.appendChild(d);
		d.addEventListener("click", onUmbClick);
		d.addEventListener("mousedown", e => { if (e.target === d) d.close(); }); // click on the backdrop
		d.addEventListener("close", () => { if (UMB.opener && document.contains(UMB.opener)) UMB.opener.focus(); });
	}
	renderUmbDialog();
	d.showModal();
	d.querySelector(".jb-download").focus();
}

function renderUmbDialog() {
	const { full, file, props, lang } = UMB, href = file.path || file.url;
	const labels = new Set(props.flatMap(p => p.prism ? p.prism.match(/"[^"]*"/g) || [] : []).map(s => s.slice(1, -1)));
	const lines = props.filter(p => p[lang]).map(p => umbLine(p, lang, labels));
	const names = ps => ps.map(p => `<code>${esc(p.name)}</code>`).join(", ");
	const other = props.filter(p => p.prism && !p[lang]), lacking = props.filter(p => !p.prism);
	const copy = (text, label) => `<button type="button" class="linkbutton" data-copy="${esc(text)}">${label}</button>`;
	document.getElementById("umb-dialog").innerHTML = `<div class="jb-inner">
		<header class="jb-head"><h2 id="umb-title" class="mono">${esc(decodeURIComponent(href.split("/").pop()))}</h2><button type="button" class="jb-close" data-close aria-label="Close">×</button></header>
		${file.translation ? `<p class="sub jb-intro">The ${esc(translationLabel(file.translation.method, file.translation.formalism))}, not the ${esc(full.formalism.toUpperCase())} itself.</p>` : ""}
		<div class="jb-actions"><a class="jb-download" href="${esc(href)}"${file.path ? " download" : ""}>Download${file.url ? " ↗" : ""}</a>${typeof file.size === "number" ? `<span class="sub">${fmtBytes(file.size)}</span>` : ""}</div>
		<div class="umb-head"><h3>Properties</h3><span role="group" aria-label="Syntax">${Object.entries(UMB_LANGS).map(([l, n]) =>
			`<button type="button" class="gen-copy" data-lang="${l}" aria-pressed="${l === lang}">${n}</button>`).join("")}</span></div>
		${lines.length ? `<ul class="umb-lines">${lines.map(t => `<li><code>${esc(t)}</code>${copy(t, "Copy")}</li>`).join("")}</ul>` : ""}
		${lines.length > 1 ? `<div class="jb-actions">${copy(lines.join("\n"), "Copy all")}</div>` : ""}
		${other.length ? `<p class="sub">No Modest syntax for UMB files: ${names(other)}.</p>` : ""}
		${lacking.length ? `<p class="sub">Not possible, the UMB file lacks a label or reward: ${names(lacking)}.</p>` : ""}</div>`;
}

function onUmbClick(e) {
	const b = e.target.closest("button");
	if (!b) return;
	if ("close" in b.dataset) return document.getElementById("umb-dialog").close();
	if (b.dataset.lang) {
		UMB.lang = b.dataset.lang;
		renderUmbDialog();
		return document.querySelector(`#umb-dialog [data-lang="${UMB.lang}"]`).focus();
	}
	if (b.dataset.copy) copyFrom(b);
}
