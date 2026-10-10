// Draws every chart_container on the page and keeps it in step with light/dark mode.
// All colours and fonts come from the figure itself: analysis/visualization.py puts a light
// and a dark variant in layout.meta.theme; this file only picks the one that matches the page.
(function () {
  "use strict";
  if (typeof Plotly === "undefined") { return; }

  function mode() { return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light"; }

  function themed(figure) {
    var fig = JSON.parse(JSON.stringify(figure));
    var layout = fig.layout || {};
    // Transparent so the chart takes the card colour in either theme.
    layout.paper_bgcolor = "transparent";
    layout.plot_bgcolor = "transparent";
    var variants = layout.meta && layout.meta.theme;
    var t = variants && variants[mode()];
    if (t) {
      layout.font = Object.assign({}, layout.font, { color: t.text });
      layout.legend = Object.assign({}, layout.legend, { font: Object.assign({}, (layout.legend || {}).font, { color: t.text }) });
      ["xaxis", "yaxis"].forEach(function (axis) {
        var a = layout[axis] = Object.assign({}, layout[axis]);
        a.gridcolor = t.grid;
        a.linecolor = t.axis;
        a.tickfont = Object.assign({}, a.tickfont, { color: t.muted });
        a.title = Object.assign({}, a.title, { font: Object.assign({}, (a.title || {}).font, { color: t.muted }) });
      });
      (fig.data || []).forEach(function (trace, index) {
        if (trace.type === "heatmap") { trace.colorscale = t.colorscale; }
        else if (trace.marker) { trace.marker.color = t.categorical[index % t.categorical.length]; }
      });
    }
    fig.layout = layout;
    return fig;
  }

  var charts = [];
  function draw(entry) {
    var fig = themed(entry.figure);
    Plotly.react(entry.element, fig.data, fig.layout, { responsive: true, displaylogo: false,
      modeBarButtonsToRemove: ["select2d", "lasso2d"] });
  }

  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll("[data-chart-source]"), function (element) {
      var source = document.getElementById(element.getAttribute("data-chart-source"));
      if (!source) { return; }
      var entry = { element: element, figure: JSON.parse(source.textContent) };
      charts.push(entry);
      draw(entry);
    });
    // Charts inside hidden tabs have no size until shown: resize them when their tab opens.
    function resizeVisible() {
      charts.forEach(function (c) { if (c.element.offsetParent !== null) { Plotly.Plots.resize(c.element); } });
    }
    document.addEventListener("shown.bs.tab", resizeVisible);
    // Same for charts inside a collapsible <details> section ("toggle" does not bubble, so capture it).
    document.addEventListener("toggle", function (event) { if (event.target.open) { resizeVisible(); } }, true);
  });
  document.addEventListener("themechange", function () { charts.forEach(draw); });
})();
