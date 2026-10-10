// Small, dependency-free interactions for the whole site (progressive enhancement:
// every page still works without JavaScript). No colours or styles are set here —
// only CSS classes and attributes defined in static/css/app.css.
(function () {
  "use strict";
  var root = document.documentElement;
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function store(key, value) { try { window.localStorage.setItem(key, value); } catch (e) { /* ignore */ } }
  function each(selector, fn, scope) { Array.prototype.forEach.call((scope || document).querySelectorAll(selector), fn); }

  /* ---------------------------------------------------------------- theme */
  function setTheme(theme) {
    root.setAttribute("data-theme", theme);
    root.setAttribute("data-bs-theme", theme);
    store("theme", theme);
    each("[data-theme-toggle]", function (btn) {
      btn.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
      btn.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
      var icon = btn.querySelector(".bi");
      if (icon) { icon.className = "bi " + (theme === "dark" ? "bi-sun" : "bi-moon-stars"); }
    });
    each("[data-theme-set]", function (btn) {
      btn.setAttribute("aria-pressed", btn.getAttribute("data-theme-set") === theme ? "true" : "false");
    });
    document.dispatchEvent(new CustomEvent("themechange", { detail: { theme: theme } }));
  }
  each("[data-theme-toggle]", function (btn) {
    btn.addEventListener("click", function () {
      setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    });
  });
  each("[data-theme-set]", function (btn) {
    btn.addEventListener("click", function () { setTheme(btn.getAttribute("data-theme-set")); });
  });
  setTheme(root.getAttribute("data-theme") || "light");

  /* -------------------------------------------------------------- sidebar */
  each("[data-sidebar-collapse]", function (btn) {
    btn.addEventListener("click", function () {
      var collapsed = root.classList.toggle("sidebar-collapsed");
      btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      store("sidebar-collapsed", collapsed ? "1" : "0");
    });
  });
  function closeMobileSidebar() {
    root.classList.remove("sidebar-open");
    each("[data-sidebar-open]", function (b) { b.setAttribute("aria-expanded", "false"); });
  }
  each("[data-sidebar-open]", function (btn) {
    btn.addEventListener("click", function () {
      var open = root.classList.toggle("sidebar-open");
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) { var first = document.querySelector(".app-sidebar a"); if (first) { first.focus(); } }
    });
  });
  each("[data-sidebar-close]", function (el) { el.addEventListener("click", closeMobileSidebar); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { closeMobileSidebar(); } });

  /* --------------------------------------------------------------- toasts */
  function dismiss(toast) {
    toast.classList.add("is-hiding");
    window.setTimeout(function () { toast.remove(); }, reduceMotion ? 0 : 250);
  }
  each(".app-toast", function (toast) {
    var close = toast.querySelector("[data-toast-close]");
    if (close) { close.addEventListener("click", function () { dismiss(toast); }); }
    if (toast.getAttribute("data-autohide") === "true") {
      window.setTimeout(function () { if (toast.isConnected) { dismiss(toast); } }, 6000);
    }
  });

  /* ------------------------------------------------ confirmation modal */
  var modalEl = document.getElementById("confirm-modal");
  var modal = modalEl && window.bootstrap ? new window.bootstrap.Modal(modalEl) : null;
  var pendingForm = null;
  if (modalEl) {
    modalEl.querySelector("[data-confirm-accept]").addEventListener("click", function () {
      if (pendingForm) {
        pendingForm.setAttribute("data-confirmed", "true");
        modal.hide();
        if (pendingForm.requestSubmit) { pendingForm.requestSubmit(); } else { pendingForm.submit(); }
      }
    });
  }
  document.addEventListener("submit", function (event) {
    var form = event.target;
    var message = form.getAttribute("data-confirm");
    if (message && form.getAttribute("data-confirmed") !== "true") {
      event.preventDefault();
      if (modal) {
        pendingForm = form;
        modalEl.querySelector("[data-confirm-message]").textContent = message;
        modalEl.querySelector("[data-confirm-title]").textContent = form.getAttribute("data-confirm-title") || "Please confirm";
        modalEl.querySelector("[data-confirm-accept]").textContent = form.getAttribute("data-confirm-action") || "Confirm";
        modal.show();
      } else if (window.confirm(message)) {
        form.setAttribute("data-confirmed", "true");
        form.submit();
      }
      return;
    }
    form.removeAttribute("data-confirmed");
    // Loading state: disable the button and show a spinner while the server works.
    var label = form.getAttribute("data-loading");
    if (label) {
      each("button[type=submit], input[type=submit]", function (btn) {
        btn.disabled = true;
        if (btn.tagName === "BUTTON") {
          btn.innerHTML = "";
          var spinner = document.createElement("span");
          spinner.className = "spinner-border";
          spinner.setAttribute("aria-hidden", "true");
          btn.appendChild(spinner);
          btn.appendChild(document.createTextNode(label));
        } else { btn.value = label; }
      }, form);
      form.setAttribute("aria-busy", "true");
    }
  });

  /* ------------------------------------------------- KPI count-up */
  each("[data-countup]", function (el) {
    var text = el.textContent.trim();
    var match = text.match(/^(-?\d+(?:\.(\d+))?)(.*)$/);
    // Skip the animation when motion is reduced or the page is not visible (frames would pause).
    if (!match || reduceMotion || document.hidden) { return; }
    var target = parseFloat(match[1]);
    var decimals = match[2] ? match[2].length : 0;
    var suffix = match[3];
    var start = null;
    var done = false;
    function finish() { done = true; el.textContent = text; }
    function frame(ts) {
      if (done) { return; }
      if (start === null) { start = ts; }
      var progress = Math.min((ts - start) / 800, 1);
      var eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = (target * eased).toFixed(decimals) + suffix;
      if (progress < 1) { window.requestAnimationFrame(frame); } else { finish(); }
    }
    window.requestAnimationFrame(frame);
    // The real value is always shown, even if animation frames are paused (background tab).
    window.setTimeout(finish, 1000);
  });

  /* ----------------------------------------- tables: sort and search */
  function cellValue(row, index) {
    var cell = row.children[index];
    if (!cell) { return ""; }
    var text = (cell.getAttribute("data-sort") || cell.textContent).trim();
    var cleaned = text.replace(/[,%−]/g, function (c) { return c === "−" ? "-" : ""; }).replace(/^<\s*/, "");
    var number = parseFloat(cleaned);
    return isNaN(number) || !/^-?[\d.]/.test(cleaned) ? text.toLowerCase() : number;
  }
  each("table.js-table", function (table) {
    var body = table.tBodies[0];
    if (!body) { return; }
    var rows = function () { return Array.prototype.slice.call(body.rows).filter(function (r) { return !r.classList.contains("table-empty-row"); }); };
    if (rows().length < 2) { return; }
    each("thead th", function (th, index) {
      if (!th.textContent.trim() || th.hasAttribute("data-no-sort")) { return; }
      th.classList.add("sortable");
      th.setAttribute("tabindex", "0");
      th.setAttribute("aria-sort", "none");
      function sort() {
        var ascending = th.getAttribute("aria-sort") !== "ascending";
        each("thead th", function (other) { if (other !== th && other.classList.contains("sortable")) { other.setAttribute("aria-sort", "none"); } }, table);
        th.setAttribute("aria-sort", ascending ? "ascending" : "descending");
        var col = Array.prototype.indexOf.call(th.parentNode.children, th);
        rows().sort(function (a, b) {
          var x = cellValue(a, col), y = cellValue(b, col);
          if (typeof x === typeof y) { return (x > y ? 1 : x < y ? -1 : 0) * (ascending ? 1 : -1); }
          return (typeof x === "number" ? -1 : 1) * (ascending ? 1 : -1);
        }).forEach(function (r) { body.appendChild(r); });
      }
      th.addEventListener("click", sort);
      th.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sort(); } });
    }, table);
    var tools = table.closest(".table-card") && table.closest(".table-card").querySelector("[data-table-tools]");
    if (tools && rows().length > 10) {
      var wrap = document.createElement("div");
      wrap.className = "table-search";
      var icon = document.createElement("i");
      icon.className = "bi bi-search";
      icon.setAttribute("aria-hidden", "true");
      var input = document.createElement("input");
      input.type = "search";
      input.className = "form-control";
      input.placeholder = "Search table";
      input.setAttribute("aria-label", "Search this table");
      input.addEventListener("input", function () {
        var q = input.value.trim().toLowerCase();
        rows().forEach(function (r) { r.hidden = q !== "" && r.textContent.toLowerCase().indexOf(q) === -1; });
      });
      wrap.appendChild(icon);
      wrap.appendChild(input);
      tools.appendChild(wrap);
      tools.hidden = false;
    }
  });

  /* ---------------------------------------------------- upload zone */
  each(".dropzone", function (zone) {
    var input = zone.querySelector("input[type=file]");
    var label = zone.querySelector(".dropzone-file");
    if (!input) { return; }
    function show() {
      var file = input.files && input.files[0];
      if (file && label) {
        var size = file.size < 1024 * 1024 ? (file.size / 1024).toFixed(1) + " KB" : (file.size / 1024 / 1024).toFixed(2) + " MB";
        label.textContent = file.name + " · " + size;
      }
    }
    input.addEventListener("change", show);
    ["dragenter", "dragover"].forEach(function (name) {
      zone.addEventListener(name, function (e) { e.preventDefault(); zone.classList.add("is-dragover"); });
    });
    ["dragleave", "drop"].forEach(function (name) {
      zone.addEventListener(name, function () { zone.classList.remove("is-dragover"); });
    });
    zone.addEventListener("drop", function (e) {
      e.preventDefault();
      if (e.dataTransfer && e.dataTransfer.files.length) { input.files = e.dataTransfer.files; show(); }
    });
  });

  /* ---------------------------------------------------- filter chips */
  each(".filter-chip select", function (select) {
    var chip = select.closest(".filter-chip");
    function update() { chip.classList.toggle("is-active", select.value !== ""); }
    select.addEventListener("change", update);
    update();
  });

  /* ---------------------------------------------------- survey wizard */
  each("form.survey-wizard", function (form) {
    var steps = Array.prototype.slice.call(form.querySelectorAll(".survey-step"));
    if (!steps.length) { return; }
    form.classList.add("survey-js");
    var bar = form.querySelector("[data-survey-progress]");
    var label = form.querySelector("[data-survey-progress-label]");
    var review = form.querySelector("[data-survey-review]");
    var current = 0;
    function answered(step) {
      return !step.querySelector("input[type=radio]") || step.querySelector("input[type=radio]:checked");
    }
    function show(index) {
      current = index;
      steps.forEach(function (s, i) { s.classList.toggle("is-active", i === index); });
      var total = steps.length;
      if (bar) { bar.value = Math.round(((index + 1) / total) * 100); }
      if (label) { label.textContent = index < total - 1 ? "Question " + (index + 1) + " of " + (total - 1) : "Review your answers"; }
      if (index === total - 1 && review) {
        review.innerHTML = "";
        steps.slice(0, -1).forEach(function (s, i) {
          var checked = s.querySelector("input[type=radio]:checked");
          var li = document.createElement("li");
          var q = document.createElement("span");
          q.textContent = s.getAttribute("data-question-label");
          var a = document.createElement("strong");
          a.textContent = checked ? checked.getAttribute("data-answer-label") : "Not answered";
          var edit = document.createElement("button");
          edit.type = "button";
          edit.className = "btn btn-link btn-sm p-0 ms-2";
          edit.textContent = "Change";
          edit.addEventListener("click", function () { show(i); });
          a.appendChild(edit);
          li.appendChild(q);
          li.appendChild(a);
          review.appendChild(li);
        });
      }
      var heading = steps[index].querySelector("h2, legend");
      if (heading && index !== 0) { heading.setAttribute("tabindex", "-1"); heading.focus(); }
    }
    each("[data-survey-next]", function (btn) {
      btn.addEventListener("click", function () {
        var step = steps[current];
        var hint = step.querySelector("[data-survey-hint]");
        if (!answered(step)) { if (hint) { hint.hidden = false; } return; }
        if (hint) { hint.hidden = true; }
        show(Math.min(current + 1, steps.length - 1));
      });
    }, form);
    each("[data-survey-back]", function (btn) {
      btn.addEventListener("click", function () { show(Math.max(current - 1, 0)); });
    }, form);
    each("input[type=radio]", function (radio) {
      radio.addEventListener("change", function () {
        var hint = steps[current].querySelector("[data-survey-hint]");
        if (hint) { hint.hidden = true; }
      });
    }, form);
    show(0);
  });
  /* ---- Conditional fields: data-show-if="radioName=value" is shown only for that choice ---- */
  each("[data-show-if]", function (block) {
    var parts = block.getAttribute("data-show-if").split("=");
    var form = block.closest("form");
    if (!form) { return; }
    function sync() {
      var checked = form.querySelector('input[name="' + parts[0] + '"]:checked');
      block.hidden = !checked || checked.value !== parts[1];
    }
    each('input[name="' + parts[0] + '"]', function (radio) { radio.addEventListener("change", sync); }, form);
    sync();
  });

  /* ---- Tabs: open the tab that contains the URL #anchor (e.g. a hotspot link to a factor row) -- */
  function revealHash() {
    if (!window.location.hash || !window.bootstrap) { return; }
    var target;
    try { target = document.querySelector(window.location.hash); } catch (e) { return; }
    var pane = target && target.closest(".tab-pane");
    if (!pane || pane.classList.contains("active")) { return; }
    var trigger = document.querySelector('[data-bs-target="#' + pane.id + '"]');
    if (!trigger) { return; }
    trigger.addEventListener("shown.bs.tab", function () { target.scrollIntoView(); }, { once: true });
    window.bootstrap.Tab.getOrCreateInstance(trigger).show();
  }
  revealHash();
  window.addEventListener("hashchange", revealHash);
})();
