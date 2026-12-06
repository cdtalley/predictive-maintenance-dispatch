"""Results chart for the README."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pm_dispatch.rul import RulModel
from pm_dispatch.simulate import SimResult


def plot_results(sim: SimResult, model: RulModel, test_rows: pd.DataFrame, path: Path) -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.2))
    days = np.arange(*sim.window)
    a.plot(days, sim.cumulative_failures_baseline, label="Run to failure", color="#c0392b", lw=2)
    a.plot(days, sim.cumulative_failures_policy, label="Predictive dispatch", color="#1f77b4", lw=2)
    a.set_title("Cumulative failures, test window (synthetic fleet)")
    a.set_xlabel("Day")
    a.set_ylabel("Failures")
    a.legend()
    a.grid(alpha=0.3)

    pred = model.predict(test_rows)
    true = test_rows["true_rul"].to_numpy()
    edges = [1, 4, 8, 15, 22, 30, 45, 1000]
    labels = ["1-3", "4-7", "8-14", "15-21", "22-29", "30-44", "45+"]
    bucket = np.digitize(true, edges[1:-1])
    err = [
        np.abs(pred[bucket == i] - np.minimum(true[bucket == i], model.cap_days)).mean()
        for i in range(len(labels))
    ]
    b.bar(labels, err, color="#1f77b4")
    b.set_title("RUL error by true days to failure (capped at 45)")
    b.set_xlabel("True days to failure")
    b.set_ylabel("Mean absolute error (days)")
    b.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140)
    plt.close(fig)
