import numpy as np

from pm_dispatch.synthetic import MODE_SIGNALS, SIGNALS, FleetConfig, generate_fleet


def test_deterministic_for_a_seed():
    a = generate_fleet(FleetConfig(n_devices=40, seed=5))
    b = generate_fleet(FleetConfig(n_devices=40, seed=5))
    assert a.devices.equals(b.devices)
    assert a.telemetry.equals(b.telemetry)


def test_no_telemetry_from_the_failure_day_on(small_fleet):
    last = small_fleet.telemetry.groupby("device_id")["day"].max()
    fail = small_fleet.devices.set_index("device_id")["fail_day"]
    horizon = small_fleet.config.horizon_days
    expected = np.minimum(fail - 1, horizon - 1)
    assert (last.reindex(expected.index) == expected).all()


def test_failing_signals_drift_and_others_do_not(small_fleet):
    tele = small_fleet.telemetry.set_index("device_id")
    devs = small_fleet.devices
    dev = devs[(devs["mode"] == "connectivity") & (devs["fail_day"] < 300)].iloc[0]
    rows = tele.loc[dev.device_id].sort_values("day")
    early, late = rows.iloc[:14], rows.iloc[-5:]
    rssi, loss = SIGNALS.index("rssi_dbm"), SIGNALS.index("packet_loss_pct")
    assert MODE_SIGNALS["connectivity"] == (rssi, loss)
    assert late["rssi_dbm"].mean() < early["rssi_dbm"].mean() - 8
    assert late["packet_loss_pct"].mean() > early["packet_loss_pct"].mean() + 8
    # Battery is not this device's failure mode: it stays within noise of its baseline.
    assert abs(late["battery_v"].mean() - early["battery_v"].mean()) < 0.1


def test_every_mode_and_region_present(small_fleet):
    assert set(small_fleet.devices["mode"]) == {"battery", "motor", "connectivity"}
    assert set(small_fleet.devices["region"]) == {"north", "south", "east", "west"}


def test_dropouts_exist_but_are_rare(small_fleet):
    frac = small_fleet.telemetry["battery_v"].isna().mean()
    assert 0.002 < frac < 0.03
