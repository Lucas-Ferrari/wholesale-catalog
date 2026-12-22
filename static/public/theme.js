/* Theme toggle (research.md §12). Progressive enhancement: without JS the button stays hidden
 * and the page follows the device. The choice lives only in localStorage, never on the server. */
(function () {
  "use strict";
  var root = document.documentElement;
  var button = document.querySelector("[data-theme-toggle]");
  if (!button) return;
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function chosen() {
    var theme = root.dataset.theme;
    return theme === "light" || theme === "dark" ? theme : null;
  }

  function effective() {
    return chosen() || (media && media.matches ? "dark" : "light");
  }

  function sync() {
    button.setAttribute("aria-pressed", effective() === "dark" ? "true" : "false");
  }

  button.addEventListener("click", function () {
    var next = effective() === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try {
      localStorage.setItem("catalog-theme", next);
    } catch (e) {
      /* Storage blocked: the switch still applies to this page view. */
    }
    sync();
  });

  if (media) {
    var onChange = function () {
      if (!chosen()) sync();
    };
    if (media.addEventListener) media.addEventListener("change", onChange);
    else if (media.addListener) media.addListener(onChange);
  }

  sync();
  button.hidden = false;
})();
