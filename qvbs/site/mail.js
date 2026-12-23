/* Decode obfuscated email links (same scheme as WriteMailLink in the QVBS 1.0 site's script.js):
 * all characters but the last are stored reversed. Usage: <a class="mail" data-m="…" data-t="…">fallback</a>;
 * an empty data-t shows the address itself. */
"use strict";
(function () {
	const decode = s => s.slice(0, -1).split("").reverse().join("") + s.slice(-1);
	for (const a of document.querySelectorAll("a.mail[data-m]")) {
		const href = decode(a.dataset.m);
		a.href = href;
		if (a.dataset.t !== undefined) a.textContent = a.dataset.t ? decode(a.dataset.t) : href.replace(/^mailto:/, "");
	}
})();
