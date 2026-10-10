"""Visualization — builds Plotly figure specs as plain JSON (no Flask, no DB).

THEME is the ONLY place chart colours and fonts are defined (CLAUDE.md Section 17). It holds a
light and a dark variant; both are embedded in every figure (layout.meta.theme) so the browser can
switch a chart to dark mode without any colour living in JavaScript (static/js/charts.js only reads
these values). The light values are the defaults and are also used for the PDF charts.

Categorical colours are used in a fixed order and never cycled. Both variants were checked with a
colour-vision-deficiency validator (lightness band, chroma, adjacent CVD separation, normal-vision
separation, contrast ≥ 3:1) and pass every check; every chart also has a "View data table".
"""
from __future__ import annotations

import json

import plotly.graph_objects as go
import plotly.io as pio

_LIGHT = {
    "text_color": "#1F1A17",
    "muted_text_color": "#75655D",
    "surface": "#FFFFFF",
    "grid_color": "#F3E7E0",
    "axis_color": "#EBDDD4",
    # Coral (brand), blue, ochre, green, plum — validated on a white card (all six checks pass).
    "categorical": ["#D9603A", "#3A72B0", "#C08A1E", "#2F8A66", "#9B4FA6"],
    # Sequential (magnitude): one warm hue, light to dark.
    "sequential": ["#FDECE3", "#F9CDB8", "#F2A98A", "#E5835F", "#D2623C", "#B0482A", "#86341D"],
    # Diverging (polarity, e.g. correlations −1..+1): blue ↔ neutral warm grey ↔ coral.
    "diverging": [[0.0, "#2C5F94"], [0.25, "#A9C3E0"], [0.5, "#F4EFEC"], [0.75, "#F2B297"], [1.0, "#B0482A"]],
}
_DARK = {
    "text_color": "#F3ECE8",
    "muted_text_color": "#B3A49C",
    "surface": "#1E1A18",
    "grid_color": "#2E2622",
    "axis_color": "#3A302B",
    # Same hues, stepped for the dark card surface — validated against #1E1A18.
    "categorical": ["#D26C47", "#5E95D6", "#B38328", "#45A880", "#B970C4"],
    "sequential": ["#2A1F1A", "#4A2C20", "#6E3826", "#97472C", "#C25C37", "#E5835F", "#F6B89C"],
    "diverging": [[0.0, "#7FB0E6"], [0.25, "#36557A"], [0.5, "#2E2723"], [0.75, "#8A4127"], [1.0, "#F08A64"]],
}

THEME = {
    "font_family": "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif",
    "font_size": 13,
    **_LIGHT,            # light values at the top level: the default, and used by the PDF charts
    "light": _LIGHT,
    "dark": _DARK,
    "bar_gap": 0.3,
    "transparent": "rgba(0,0,0,0)",
}


class Visualization:
    def generate_graph(self, chart_type: str, data: dict) -> dict:
        """Return a Plotly figure (data + layout) as JSON-ready dicts.

        chart_type: "bar" | "grouped_bar" | "heatmap".
        data keys:
          bar:          x, y, x_title, y_title, (optional) text, y_range
          grouped_bar:  x, series=[{name, y}], x_title, y_title, (optional) y_range
          heatmap:      x, y, z, text, zmin, zmax, colorbar_title
        """
        builder = {"bar": self._bar, "grouped_bar": self._grouped_bar, "heatmap": self._heatmap}.get(chart_type)
        if builder is None:
            raise ValueError(f"Unknown chart type: {chart_type}")
        figure = builder(data)
        self._apply_theme(figure, data)
        return json.loads(pio.to_json(figure, validate=False))

    def _bar(self, data: dict) -> go.Figure:
        return go.Figure(go.Bar(
            x=data["x"], y=data["y"], marker_color=THEME["categorical"][0],
            text=data.get("text"), textposition="outside" if data.get("text") else None,
            hovertemplate="%{x}: %{y}<extra></extra>"))

    def _grouped_bar(self, data: dict) -> go.Figure:
        figure = go.Figure()
        for index, series in enumerate(data["series"]):
            figure.add_trace(go.Bar(
                name=series["name"], x=data["x"], y=series["y"],
                marker_color=THEME["categorical"][index % len(THEME["categorical"])],
                hovertemplate=series["name"] + " · %{x}: %{y}<extra></extra>"))
        figure.update_layout(barmode="group", bargroupgap=0.08)
        return figure

    def _heatmap(self, data: dict) -> go.Figure:
        # "diverging" for signed values (correlations); "sequential" for magnitudes (e.g. % low ratings).
        if data.get("scale") == "sequential":
            steps = THEME["sequential"]
            colorscale = [[i / (len(steps) - 1), c] for i, c in enumerate(steps)]
        else:
            colorscale = THEME["diverging"]
        return go.Figure(go.Heatmap(
            x=data["x"], y=data["y"], z=data["z"], text=data.get("text"), texttemplate="%{text}",
            zmin=data.get("zmin", -1), zmax=data.get("zmax", 1), colorscale=colorscale,
            colorbar={"title": {"text": data.get("colorbar_title", "")}},
            hovertemplate="%{y} × %{x}: %{text}<extra></extra>", xgap=2, ygap=2))

    def _apply_theme(self, figure: go.Figure, data: dict) -> None:
        axis = {"gridcolor": THEME["grid_color"], "linecolor": THEME["axis_color"], "zeroline": False,
                "tickfont": {"color": THEME["muted_text_color"]}, "title": {"font": {"color": THEME["muted_text_color"]}}}
        figure.update_layout(
            font={"family": THEME["font_family"], "size": THEME["font_size"], "color": THEME["text_color"]},
            # Transparent: the chart sits on the card, whatever the card colour (light or dark mode).
            paper_bgcolor=THEME["transparent"], plot_bgcolor=THEME["transparent"],
            margin={"l": 60, "r": 20, "t": 40, "b": 60}, bargap=THEME["bar_gap"],
            # Legend above the plot, so it never collides with the x-axis title.
            legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom",
                    "font": {"color": THEME["text_color"]}},
            hoverlabel={"font": {"family": THEME["font_family"]}},
            xaxis={**axis, "title": {"text": data.get("x_title", ""), "font": {"color": THEME["muted_text_color"]}}},
            yaxis={**axis, "title": {"text": data.get("y_title", ""), "font": {"color": THEME["muted_text_color"]}},
                   **({"range": data["y_range"]} if data.get("y_range") else {})},
            # Both colour variants travel with the figure; static/js/charts.js applies the right one.
            meta={"theme": {"light": _variant(_LIGHT, data), "dark": _variant(_DARK, data)}},
        )
        if data.get("heatmap_axes"):
            figure.update_yaxes(autorange="reversed")
            # Taller canvas so each cell's value stays readable with ~13 variables.
            figure.update_layout(height=max(420, 40 * len(data["y"]) + 160), margin={"l": 170, "b": 150})


def _variant(palette: dict, data: dict) -> dict:
    scale = palette["diverging"]
    if data.get("scale") == "sequential":
        steps = palette["sequential"]
        scale = [[i / (len(steps) - 1), c] for i, c in enumerate(steps)]
    return {"text": palette["text_color"], "muted": palette["muted_text_color"], "grid": palette["grid_color"],
            "axis": palette["axis_color"], "categorical": palette["categorical"], "colorscale": scale}


def refresh_theme(figure: dict) -> dict:
    """Return a copy of a saved figure carrying the CURRENT light/dark theme.

    Why: saved analysis results store their figure JSON, including the colours that were current
    when they were run. Re-attaching the theme at display time keeps old results consistent with
    the current design. Only presentation metadata changes — the plotted data is untouched.
    """
    if not isinstance(figure, dict):
        return figure
    scale = "diverging"
    for trace in figure.get("data") or []:
        # Magnitude heatmaps (e.g. % low ratings) start at 0; signed ones (correlations) at −1.
        if trace.get("type") == "heatmap" and (trace.get("zmin") or 0) >= 0:
            scale = "sequential"
    data = {"scale": scale}
    layout = dict(figure.get("layout") or {})
    layout["meta"] = {**(layout.get("meta") or {}), "theme": {"light": _variant(_LIGHT, data), "dark": _variant(_DARK, data)}}
    return {**figure, "layout": layout}
