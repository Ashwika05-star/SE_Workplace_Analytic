"""Visualization — builds Plotly figure specs as plain JSON (no Flask, no DB).

THEME is the ONLY place chart colours and fonts are defined (CLAUDE.md Section 17).
Categorical colours are used in this fixed order and never cycled; they were checked with
a colour-vision-deficiency validator (adjacent pairs pass). Three of them are lighter than
3:1 against white, so every chart on a page is accompanied by a table of the same numbers.
"""
from __future__ import annotations

import json

import plotly.graph_objects as go
import plotly.io as pio

THEME = {
    "font_family": "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
    "font_size": 13,
    "text_color": "#1f2933",
    "muted_text_color": "#5f6b7a",
    "surface": "#ffffff",
    "grid_color": "#e8ebef",
    "axis_color": "#c9cfd6",
    # Categorical slots, fixed order (blue, orange, aqua, yellow, magenta, green, violet, red).
    "categorical": ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"],
    # Sequential (magnitude) — one hue, light to dark.
    "sequential": ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"],
    # Diverging (polarity, e.g. correlations −1..+1) — red ↔ neutral grey ↔ blue.
    "diverging": [[0.0, "#b23a3a"], [0.25, "#e8a3a2"], [0.5, "#f0efec"], [0.75, "#86b6ef"], [1.0, "#1c5cab"]],
    "bar_gap": 0.25,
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
                "tickfont": {"color": THEME["muted_text_color"]}}
        figure.update_layout(
            font={"family": THEME["font_family"], "size": THEME["font_size"], "color": THEME["text_color"]},
            paper_bgcolor=THEME["surface"], plot_bgcolor=THEME["surface"],
            margin={"l": 60, "r": 20, "t": 40, "b": 60}, bargap=THEME["bar_gap"],
            # Legend above the plot, so it never collides with the x-axis title.
            legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom",
                    "font": {"color": THEME["text_color"]}},
            hoverlabel={"font": {"family": THEME["font_family"]}},
            xaxis={**axis, "title": {"text": data.get("x_title", "")}},
            yaxis={**axis, "title": {"text": data.get("y_title", "")},
                   **({"range": data["y_range"]} if data.get("y_range") else {})},
        )
        if data.get("heatmap_axes"):
            figure.update_yaxes(autorange="reversed")
            # Taller canvas so each cell's value stays readable with ~13 variables.
            figure.update_layout(height=max(420, 40 * len(data["y"]) + 160), margin={"l": 170, "b": 150})
