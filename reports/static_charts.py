"""Static PNG charts for PDFs, drawn with Matplotlib (Agg backend: no screen needed).

They are redrawn from the same chart *data* saved with each analysis result, using the same
THEME as the web charts, so the PDF and the web page always show the same numbers and colours.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")  # must be set before pyplot is imported: render to files, never to a window
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from analysis.visualization import THEME  # noqa: E402

FIGSIZE = (7.0, 3.4)


def _style(ax, data: dict) -> None:
    ax.set_xlabel(data.get("x_title", ""), color=THEME["muted_text_color"], fontsize=8)
    ax.set_ylabel(data.get("y_title", ""), color=THEME["muted_text_color"], fontsize=8)
    ax.tick_params(colors=THEME["muted_text_color"], labelsize=7)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(THEME["axis_color"])
    ax.yaxis.grid(True, color=THEME["grid_color"], linewidth=0.6)
    ax.set_axisbelow(True)
    if data.get("y_range"):
        ax.set_ylim(*data["y_range"])


def _clean(values):
    return [0 if v is None else v for v in values]


def render_chart(chart: dict) -> bytes:
    """PNG bytes for one saved chart dict ({chart_type, data, title})."""
    data, chart_type = chart["data"], chart["chart_type"]
    fig, ax = plt.subplots(figsize=FIGSIZE if chart_type != "heatmap" else (7.0, 5.6), dpi=150)
    if chart_type == "bar":
        ax.bar([str(x) for x in data["x"]], _clean(data["y"]), color=THEME["categorical"][0], width=0.6)
        _style(ax, data)
        if len(data["x"]) > 4:
            plt.setp(ax.get_xticklabels(), rotation=25, ha="right")
    elif chart_type == "grouped_bar":
        series = data["series"]
        width = 0.8 / max(len(series), 1)
        positions = range(len(data["x"]))
        for index, s in enumerate(series):
            ax.bar([p + index * width - 0.4 + width / 2 for p in positions], _clean(s["y"]), width=width * 0.92,
                   label=s["name"], color=THEME["categorical"][index % len(THEME["categorical"])])
        ax.set_xticks(list(positions))
        ax.set_xticklabels([str(x) for x in data["x"]])
        ax.legend(fontsize=6, frameon=False, ncol=min(len(series), 3), loc="upper left", bbox_to_anchor=(0, 1.18))
        _style(ax, data)
    elif chart_type == "heatmap":
        cmap = LinearSegmentedColormap.from_list("diverging", [(pos, color) for pos, color in THEME["diverging"]])
        z = [[0 if v is None else v for v in row] for row in data["z"]]
        image = ax.imshow(z, cmap=cmap, vmin=data.get("zmin", -1), vmax=data.get("zmax", 1))
        ax.set_xticks(range(len(data["x"])))
        ax.set_xticklabels(data["x"], rotation=60, ha="right", fontsize=6)
        ax.set_yticks(range(len(data["y"])))
        ax.set_yticklabels(data["y"], fontsize=6)
        for i, row in enumerate(data.get("text") or []):
            for j, text in enumerate(row):
                strong = abs(z[i][j]) >= 0.6  # light text on dark cells keeps the value readable
                ax.text(j, i, text, ha="center", va="center", fontsize=4.5,
                        color=THEME["surface"] if strong else THEME["text_color"])
        fig.colorbar(image, ax=ax, fraction=0.03)
    else:
        raise ValueError(f"Unknown chart type: {chart_type}")
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    return buffer.getvalue()
