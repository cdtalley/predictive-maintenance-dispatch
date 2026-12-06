import numpy as np

from pm_dispatch.features import (
    FEATURE_COLUMNS,
    LONG_WINDOW,
    add_labels,
    build_features,
    matured_mask,
)


def test_features_use_only_trailing_data(small_fleet):
    cut = 150
    full = build_features(small_fleet.telemetry, small_fleet.config.horizon_days)
    trunc_tele = small_fleet.telemetry[small_fleet.telemetry["day"] <= cut]
    trunc = build_features(trunc_tele, small_fleet.config.horizon_days)
    a = full[full["day"] <= cut].reset_index(drop=True)
    b = trunc.reset_index(drop=True)
    assert len(a) == len(b)
    np.testing.assert_allclose(
        a[FEATURE_COLUMNS].to_numpy(), b[FEATURE_COLUMNS].to_numpy(), rtol=1e-4, atol=1e-4
    )


def test_rows_start_after_a_full_window_and_have_no_nans(small_fleet):
    feats = build_features(small_fleet.telemetry, small_fleet.config.horizon_days)
    assert feats["day"].min() == LONG_WINDOW - 1
    assert not feats[FEATURE_COLUMNS].isna().any().any()
    assert "age_days" not in FEATURE_COLUMNS


def test_labels_are_capped_days_to_failure(small_fleet):
    feats = add_labels(
        build_features(small_fleet.telemetry, small_fleet.config.horizon_days),
        small_fleet.devices,
        45,
    )
    assert feats["rul"].max() <= 45
    assert (feats["true_rul"] >= 1).all()
    fail = small_fleet.devices.set_index("device_id")["fail_day"]
    row = feats.iloc[100]
    assert row["true_rul"] == fail[row["device_id"]] - row["day"]


def test_matured_mask_never_uses_the_future(small_fleet):
    feats = add_labels(
        build_features(small_fleet.telemetry, small_fleet.config.horizon_days),
        small_fleet.devices,
        45,
    )
    as_of = 150
    m = matured_mask(feats, small_fleet.devices, as_of, 45)
    kept = feats[m]
    assert kept["day"].max() <= as_of
    # A kept row is either from a device that already failed, or has a full cap of life left.
    alive_after = kept["true_rul"] > (as_of - kept["day"])
    assert (kept.loc[alive_after, "true_rul"] >= 45).all()
    # Rows whose label would need post-as_of failures are dropped.
    dropped = feats[(feats["day"] <= as_of) & ~m]
    assert (dropped["true_rul"] > as_of - dropped["day"]).all()
    assert (dropped["day"] > as_of - 45).all()
