// Runs in <head> before the page paints, so the chosen theme never "flashes".
// Theme: the saved choice, otherwise the operating-system preference. Storage access is
// wrapped in try/catch because it can be blocked (private windows, strict settings).
(function () {
  var root = document.documentElement;
  var theme = null;
  var collapsed = null;
  try {
    theme = window.localStorage.getItem("theme");
    collapsed = window.localStorage.getItem("sidebar-collapsed");
  } catch (e) { /* storage unavailable: fall back to defaults */ }
  if (theme !== "light" && theme !== "dark") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  root.setAttribute("data-theme", theme);
  root.setAttribute("data-bs-theme", theme);
  if (collapsed === "1") { root.classList.add("sidebar-collapsed"); }
})();
