/* Light/dark theme toggle. Load in <head> without defer, so the chosen theme applies before the page is drawn.
 * "system" follows the operating system (prefers-color-scheme); "dark" and "light" override it.
 * The choice is remembered per browser in localStorage. */
"use strict";
(function () {
	const KEY = "qvbs-theme";
	const ORDER = ["system", "dark", "light"];
	// Small line icons that follow the text colour.
	const svg = body => `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
	const LABELS = {
		system: [svg('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'), "System"],
		dark: [svg('<path d="M20.5 14.5A8.5 8.5 0 1 1 9.5 3.5a6.5 6.5 0 0 0 11 11z"/>'), "Dark"],
		light: [svg('<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>'), "Light"],
	};
	const root = document.documentElement;

	function stored() {
		try {
			const t = localStorage.getItem(KEY);
			return ORDER.includes(t) ? t : "system";
		} catch (e) {
			return "system";
		}
	}

	function apply(theme) {
		if (theme === "system") root.removeAttribute("data-theme");
		else root.setAttribute("data-theme", theme);
	}

	let theme = stored();
	apply(theme);

	document.addEventListener("DOMContentLoaded", () => {
		// The button is the header's last item; CSS keeps it next to the logo on narrow screens.
		const header = document.querySelector(".header-inner");
		if (!header) return;
		const button = document.createElement("button");
		button.type = "button";
		button.className = "theme-toggle";
		const update = () => {
			const [icon, label] = LABELS[theme];
			const next = ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length];
			button.innerHTML = icon;
			button.title = `Theme: ${label} (click for ${LABELS[next][1].toLowerCase()})`;
			button.setAttribute("aria-label", button.title);
		};
		button.addEventListener("click", () => {
			theme = ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length];
			try { localStorage.setItem(KEY, theme); } catch (e) { /* private mode: not remembered */ }
			apply(theme);
			update();
		});
		update();
		header.appendChild(button);
	});
})();
