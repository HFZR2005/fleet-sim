"""Network penetration sweep on a two-home fixture.

Uses tiny transformer ratings so base demand alone already overloads,
and the sweep shows how overload metrics change with penetration.
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from fleet_sim.commands.network import run_network_scenario
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import FixturePriceSource
from fleet_sim.experiments.network import overload_crossing
from fleet_sim.experiments.scenario import load_scenario
from fleet_sim.models.network import ReplicationOverload

_METRICS = (
    "transformers_overloaded_share",
    "mean_peak_utilisation",
    "worst_peak_utilisation",
    "total_overload_energy_kwh",
    "hidden_overload_share",
)

_NETWORK = {
    "n_transformers": 2,
    "rho": 0.0,
    "admd_kw": 0.001,
    "headroom": 1.0,
    "power_factor": 1.0,
    "ratings_kva": [0.001],
}
"""Tiny ratings, so base demand alone already overloads."""

_EVENING_PEAK = [8.0] * 16 + [20.0] * 16 + [35.0] * 10 + [15.0] * 6


def test_a_two_level_network_sweep_reports_intervals_and_a_crossing(
    scenario_file: Callable[..., Path],
    pool: HouseholdDemandPool,
    day_prices: Callable[[list[float]], FixturePriceSource],
    tmp_path: Path,
) -> None:
    path = scenario_file(penetration=[0.0, 1.0], network=_NETWORK)
    output = tmp_path / "out"
    result = run_network_scenario(
        load_scenario(path),
        pool=pool,
        price_source=day_prices(_EVENING_PEAK),
        output_dir=output,
    )

    assert [level.penetration for level in result.levels] == [0.0, 1.0]
    for level in result.levels:
        assert len(level.metrics) == len(_METRICS)
        assert len(level.without_batteries) == len(_METRICS)
        assert len(level.battery_effect) == len(_METRICS)
        for m in level.metrics:
            assert m.interval.replications == 2

    assert result.crossing is not None
    assert result.crossing.metric == "transformers_overloaded_share"
    assert len(result.crossing.per_replication) == 2


def test_without_battery_metrics_are_identical_across_penetrations(
    scenario_file: Callable[..., Path],
    pool: HouseholdDemandPool,
    day_prices: Callable[[list[float]], FixturePriceSource],
    tmp_path: Path,
) -> None:
    """The without-batteries pass runs at penetration=0 regardless of the
    target penetration, so the without-battery metrics should be the same
    at every level within a replication.

    # Hand-worked reasoning: at penetration=0, no home has a battery.
    # The fleet is the same homes with the same demand on the same topology.
    # Therefore the overload metrics are identical at every level.
    """
    path = scenario_file(penetration=[0.0, 1.0], network=_NETWORK)
    output = tmp_path / "out"
    result = run_network_scenario(
        load_scenario(path),
        pool=pool,
        price_source=day_prices(_EVENING_PEAK),
        output_dir=output,
    )

    assert len(result.levels) == 2
    for m0, m1 in zip(
        result.levels[0].without_batteries,
        result.levels[1].without_batteries,
        strict=True,
    ):
        assert m0.interval.mean == pytest.approx(m1.interval.mean)


def test_paired_difference_is_with_minus_without(
    scenario_file: Callable[..., Path],
    pool: HouseholdDemandPool,
    day_prices: Callable[[list[float]], FixturePriceSource],
    tmp_path: Path,
) -> None:
    """The battery_effect is the paired difference: with minus without.

    # At penetration=0 the with-battery and without-battery passes are
    # identical (no homes own batteries), so the paired difference is zero.
    """
    path = scenario_file(penetration=[0.0, 1.0], network=_NETWORK)
    output = tmp_path / "out"
    result = run_network_scenario(
        load_scenario(path),
        pool=pool,
        price_source=day_prices(_EVENING_PEAK),
        output_dir=output,
    )

    level_0 = result.levels[0]
    for diff in level_0.battery_effect:
        assert diff.interval.mean == pytest.approx(0.0, abs=1e-6)


# --- Unit tests for crossing detection ---
#
# Hand-worked case: 3 penetrations, 2 replications.
#
#   Replication 0: overloaded share = [0.0, 0.5, 1.0] → crosses at 0.5
#   Replication 1: overloaded share = [0.0, 0.0, 0.8] → crosses at 1.0
#
#   lowest = 0.5, highest = 1.0
#   CI at 0.5: mean = 0.25, and with 2 samples the CI is wide — need to check
#   CI at 1.0: mean = 0.9, both above zero → interval_above_zero_from = 1.0


def test_overload_crossing_detection() -> None:
    penetrations = [0.0, 0.5, 1.0]
    with_battery = {
        0.0: _shares(0.0, 0.0),
        0.5: _shares(0.5, 0.0),
        1.0: _shares(1.0, 0.8),
    }

    crossing = overload_crossing(penetrations, with_battery)

    assert crossing is not None
    assert crossing.metric == "transformers_overloaded_share"
    assert crossing.per_replication == [0.5, 1.0]
    assert crossing.lowest == 0.5
    assert crossing.highest == 1.0


def test_overload_crossing_none_when_no_overload() -> None:
    penetrations = [0.0, 1.0]
    with_battery = {0.0: _shares(0.0, 0.0), 1.0: _shares(0.0, 0.0)}

    crossing = overload_crossing(penetrations, with_battery)

    assert crossing is not None
    assert crossing.per_replication == [None, None]
    assert crossing.lowest is None
    assert crossing.highest is None


def _shares(*overloaded: float) -> list[ReplicationOverload]:
    """One replication per share of transformers overloaded; the rest is zero."""
    return [
        ReplicationOverload(
            transformers_overloaded_share=share,
            mean_peak_utilisation=0.0,
            worst_peak_utilisation=0.0,
            total_overload_energy_kwh=0.0,
            overload_hour=None,
            hidden_overload_share=0.0,
        )
        for share in overloaded
    ]


def test_single_penetration_returns_no_crossing(
    scenario_file: Callable[..., Path],
    pool: HouseholdDemandPool,
    day_prices: Callable[[list[float]], FixturePriceSource],
    tmp_path: Path,
) -> None:
    """A single penetration level does not produce a crossing."""
    path = scenario_file(network=_NETWORK)
    output = tmp_path / "out"
    result = run_network_scenario(
        load_scenario(path),
        pool=pool,
        price_source=day_prices(_EVENING_PEAK),
        output_dir=output,
    )

    assert result.crossing is None
    assert len(result.levels) == 1
