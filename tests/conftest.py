import pytest

from pm_dispatch.simulate import Experiment, run_experiment
from pm_dispatch.synthetic import Fleet, FleetConfig, generate_fleet


@pytest.fixture(scope="session")
def small_fleet() -> Fleet:
    return generate_fleet(FleetConfig(n_devices=240, seed=3))


@pytest.fixture(scope="session")
def small_experiment() -> Experiment:
    return run_experiment(FleetConfig(n_devices=500, seed=11), max_iter=60)
