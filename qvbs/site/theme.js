/* Light/dark theme toggle. Load in <head> without defer, so the chosen theme applies before the page is drawn.
 * Until the visitor clicks the button, the page follows the operating system (prefers-color-scheme).
 * The button shows the current mode (a sun for light, a moon for dark) and switches to the other one;
 * that choice is remembered per browser in localStorage. */
"use strict";
(function () {
	const KEY = "qvbs-theme";
	// Small line icons that follow the text colour.
	const svg = body => `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
	const ICONS = {
		dark: svg('<path d="M20.5 14.5A8.5 8.5 0 1 1 9.5 3.5a6.5 6.5 0 0 0 11 11z"/>'),
		light: svg('<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>'),
	};
	const root = document.documentElement;
	const systemDark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

	// The visitor's own choice, or null to follow the system (also for the old stored value "system").
	function stored() {
		try {
			const t = localStorage.getItem(KEY);
			return t === "dark" || t === "light" ? t : null;
		} catch (e) {
			return null;
		}
	}

	let choice = stored();
	const current = () => choice || (systemDark && systemDark.matches ? "dark" : "light");
	if (choice) root.setAttribute("data-theme", choice);

	document.addEventListener("DOMContentLoaded", () => {
		// The button is the header's last item; CSS keeps it next to the logo on narrow screens.
		const header = document.querySelector(".header-inner");
		if (!header) return;
		const button = document.createElement("button");
		button.type = "button";
		button.className = "theme-toggle";
		const update = () => {
			const theme = current();
			button.innerHTML = ICONS[theme];
			button.title = theme === "dark" ? "Dark mode (click for light mode)" : "Light mode (click for dark mode)";
			button.setAttribute("aria-label", button.title);
		};
		button.addEventListener("click", () => {
			choice = current() === "dark" ? "light" : "dark";
			try { localStorage.setItem(KEY, choice); } catch (e) { /* private mode: not remembered */ }
			root.setAttribute("data-theme", choice);
			update();
		});
		// While no choice is made, the icon follows a change of the system setting.
		if (systemDark && systemDark.addEventListener) systemDark.addEventListener("change", () => { if (!choice) update(); });
		update();
		header.appendChild(button);
	});
})();
