"""Penetration sweep on a two-home fixture. No network."""

from collections.abc import Callable
from pathlib import Path

import pytest

from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import FixturePriceSource
from fleet_sim.experiments import first_crossing, run_penetration_sweep
from fleet_sim.experiments.scenario import load_scenario


def test_the_first_exceeding_level_is_the_crossing() -> None:
    # 10 kW does not exceed 10 kW. 12 kW does. The 1e-3 kW band ignores dust.
    assert first_crossing([0.0, 0.1, 0.25], [10.0, 10.0, 12.0], 10.0) == 0.25
    assert first_crossing([0.0, 1.0], [10.0, 10.0005], 10.0) is None
    assert first_crossing([0.0, 0.5, 1.0], [9.0, 9.5, 9.9], 10.0) is None


def test_a_two_level_sweep_reports_intervals_and_a_crossing(
    scenario_file: Callable[..., Path],
    pool: HouseholdDemandPool,
    day_prices: Callable[[list[float]], FixturePriceSource],
) -> None:
    report = run_penetration_sweep(
        load_scenario(scenario_file(penetration=[0.0, 1.0])),
        pool=pool,
        price_source=day_prices([8.0] * 16 + [20.0] * 16 + [35.0] * 10 + [15.0] * 6),
    )

    assert [level.penetration for level in report.levels] == [0.0, 1.0]
    assert report.levels[0].metrics[0].metric == "peak_demand_kw"
    assert report.levels[0].peak_minus_no_battery.mean == pytest.approx(0.0, abs=1e-6)
    assert len(report.crossing.per_replication) == 2
    assert all(item != 0.0 for item in report.crossing.per_replication)


def test_read_can_stop_after_one_household(households_csv: Path) -> None:
    pool = HouseholdDemandPool.read(households_csv, max_households=1)

    assert pool.household_ids() == ["MAC000002"]
