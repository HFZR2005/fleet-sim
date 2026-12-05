"""Replication means and t-intervals. The coverage check uses a known normal."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import FixturePriceSource
from fleet_sim.experiments import replication_seed, run_plain_experiment, t_interval
from fleet_sim.experiments.scenario import load_scenario


def test_the_interval_covers_the_true_mean_at_about_the_stated_rate() -> None:
    # 500 independent samples of 30 draws from N(10, 4). A 95% t-interval
    # should cover 10 on about 95% of them. The sampling noise on 500
    # trials is a few percentage points.
    generator = np.random.default_rng(7)
    covers = 0
    trials = 500
    for _ in range(trials):
        samples = generator.normal(10.0, 2.0, size=30)
        interval = t_interval([float(value) for value in samples], level=0.95)
        if interval.low <= 10.0 <= interval.high:
            covers += 1
    rate = covers / trials
    assert 0.91 <= rate <= 0.99


def test_three_known_samples_match_the_hand_interval() -> None:
    # Mean 2, sample variance 1, df 2. t_0.975,2 = 4.302652729911275.
    # Half-width 4.302652729911275 / sqrt(3) = 2.4841377115787966.
    interval = t_interval([1.0, 2.0, 3.0])

    assert interval.mean == pytest.approx(2.0)
    assert interval.low == pytest.approx(2.0 - 2.4841377115787966)
    assert interval.high == pytest.approx(2.0 + 2.4841377115787966)
    assert interval.replications == 3


def test_replication_seeds_depend_on_the_master_and_the_index() -> None:
    assert replication_seed(5, 0) == replication_seed(5, 0)
    assert replication_seed(5, 0) != replication_seed(5, 1)
    assert replication_seed(5, 0) != replication_seed(6, 0)


def test_paired_runs_share_a_replication_seed(
    scenario_file: Callable[..., Path],
    pool: HouseholdDemandPool,
    day_prices: Callable[[list[float]], FixturePriceSource],
) -> None:
    # Penetration 0, so with and without batteries are the same fleet and
    # the paired difference is 0. Diverse and identical still differ,
    # because identical copies the mean demand.
    report = run_plain_experiment(
        load_scenario(scenario_file()),
        pool=pool,
        price_source=day_prices([10.0] * 48),
    )

    assert report.seeds == [replication_seed(5, 0), replication_seed(5, 1)]
    peak = next(item for item in report.battery if item.metric == "peak_demand_kw")
    assert peak.left == "with_batteries"
    assert peak.right == "without_batteries"
    assert peak.interval.mean == pytest.approx(0.0)
    assert peak.interval.low == pytest.approx(0.0)
    assert peak.interval.high == pytest.approx(0.0)
    diversity = next(
        item for item in report.diversity if item.metric == "coincidence_factor"
    )
    assert diversity.left == "diverse"
    assert diversity.right == "identical"


def test_one_replication_cannot_make_an_interval(
    scenario_file: Callable[..., Path],
    pool: HouseholdDemandPool,
    day_prices: Callable[[list[float]], FixturePriceSource],
) -> None:
    scenario = load_scenario(scenario_file(replications=1))

    with pytest.raises(ValueError, match="at least 2"):
        run_plain_experiment(scenario, pool=pool, price_source=day_prices([10.0] * 48))
