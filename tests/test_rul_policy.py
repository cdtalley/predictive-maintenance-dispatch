import numpy as np
import pytest

from pm_dispatch.policy import Policy
from pm_dispatch.rul import RulModel, mae


def test_time_split_has_no_overlap(small_experiment):
    split = small_experiment.results["split"]
    assert split["train_labels_known_by_day"] < split["calibration_and_tuning_days"][0]
    assert split["calibration_and_tuning_days"][1] <= split["test_days"][0]


def test_model_beats_constant_baseline(small_experiment):
    r = small_experiment.results["rul_model_test"]
    assert r["mae_days"] < 0.6 * r["baseline_constant_mae_days"]
    assert r["mae_days_true_rul_le_14"] < 0.3 * r["baseline_constant_mae_days_true_rul_le_14"]


def test_predictions_are_bounded_and_risk_is_a_probability(small_experiment):
    feats = small_experiment.features
    rows = feats[feats["day"] > small_experiment.test_start].head(2000)
    pred = small_experiment.model.predict(rows)
    assert pred.min() >= 0 and pred.max() <= small_experiment.model.cap_days
    risk = small_experiment.model.risk_within(pred, 21)
    assert ((risk >= 0) & (risk <= 1)).all()
    # Lower predicted RUL never means lower risk on average.
    order = np.argsort(pred)
    assert risk[order][:200].mean() >= risk[order][-200:].mean()


def test_risk_requires_calibration(small_experiment):
    with pytest.raises(RuntimeError):
        RulModel().risk_within(np.array([5.0]), 21)


def test_mae_helper():
    assert mae(np.array([1, 2, 3]), np.array([2, 2, 5])) == pytest.approx(1.0)


def test_priority_bands():
    p = Policy()
    assert [p.priority(x) for x in (3, 7, 7.1, 14, 14.1, 30)] == [
        "P1",
        "P1",
        "P2",
        "P2",
        "P3",
        "P3",
    ]
    assert p.should_dispatch(0.5) and not p.should_dispatch(0.49)
