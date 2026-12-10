"""Results chart for the README and demo page."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pm_dispatch.rul import RulModel
from pm_dispatch.simulate import SimResult

# Match the demo page dark theme (--bg / --fg / --accent / --bad).
_BG = "#05070c"
_FG = "#e9eef8"
_MUTED = "#98a3ba"
_GRID = "#1a2236"
_ACCENT = "#6d9bff"
_BAD = "#e0707a"


def _style_axes(ax: plt.Axes) -> None:
    ax.set_facecolor(_BG)
    ax.tick_params(colors=_MUTED)
    ax.xaxis.label.set_color(_MUTED)
    ax.yaxis.label.set_color(_MUTED)
    ax.title.set_color(_FG)
    for spine in ax.spines.values():
        spine.set_color(_GRID)
    ax.grid(color=_GRID, alpha=1.0)


def plot_results(sim: SimResult, model: RulModel, test_rows: pd.DataFrame, path: Path) -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.2), facecolor=_BG)
    days = np.arange(*sim.window)
    a.plot(days, sim.cumulative_failures_baseline, label="Run to failure", color=_BAD, lw=2)
    a.plot(days, sim.cumulative_failures_policy, label="Predictive dispatch", color=_ACCENT, lw=2)
    a.set_title("Cumulative failures, test window (synthetic fleet)")
    a.set_xlabel("Day")
    a.set_ylabel("Failures")
    leg = a.legend(facecolor=_BG, edgecolor=_GRID)
    for text in leg.get_texts():
        text.set_color(_FG)
    _style_axes(a)

    pred = model.predict(test_rows)
    true = test_rows["true_rul"].to_numpy()
    edges = [1, 4, 8, 15, 22, 30, 45, 1000]
    labels = ["1-3", "4-7", "8-14", "15-21", "22-29", "30-44", "45+"]
    bucket = np.digitize(true, edges[1:-1])
    err = [
        np.abs(pred[bucket == i] - np.minimum(true[bucket == i], model.cap_days)).mean()
        for i in range(len(labels))
    ]
    b.bar(labels, err, color=_ACCENT)
    b.set_title("RUL error by true days to failure (capped at 45)")
    b.set_xlabel("True days to failure")
    b.set_ylabel("Mean absolute error (days)")
    _style_axes(b)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)
