"""A scenario with a ``[market]`` section: the fleet in the loop.

For each ρ, local penetration and replication: draw the fleet on the
scenario's topology, then for each price model and national fleet size M
solve each day's equilibrium and evaluate the network under both
allocations. M = 0 is always solved, and every measure is paired with it on
the same fleet and days. Only the headline point, the first ρ and the
highest local penetration, is repeated under the robustness models. Each
day's price inputs are built once per price model and shared by every
replication. See ``docs/architecture.md``, Fleet in the loop.
"""

import time
from dataclasses import dataclass, field
from datetime import date
from functools import partial
from pathlib import Path
from typing import NamedTuple

from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.experiments.pipeline import (
    SimulatedDay,
    draw_fleet,
    fleet_on_day,
    simulate_days,
)
from fleet_sim.experiments.report import (
    estimates,
    paired_differences,
    replication_seed,
    require_replications,
)
from fleet_sim.fleet.frames import frames_for_day
from fleet_sim.models.frames import Frame
from fleet_sim.models.market import (
    MARKET_METRICS,
    DiagnosticsRecord,
    EquilibriumDiagnostics,
    MarketDay,
    MarketMetrics,
)
from fleet_sim.models.network import (
    OVERLOAD_METRICS,
    ReplicationOverload,
)
from fleet_sim.models.prices import civil_days
from fleet_sim.models.results import MarketExperiment, MarketLevelResult, MarketSweep
from fleet_sim.models.scenario import Scenario
from fleet_sim.models.statistics import PairedDifference
from fleet_sim.network.flow import Network
from fleet_sim.network.overload import (
    day_overload,
    summarise_replication,
)
from fleet_sim.network.topology import build_topology
from fleet_sim.prices.config import FuelCostConfig
from fleet_sim.prices.parameters import load_price_model
from fleet_sim.prices.price_inputs import day_price_inputs
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.random_streams import RandomStreams
from fleet_sim.scheduling.market import (
    JOINT,
    DayPricing,
    MarketScheduler,
    market_metrics,
)


class _Point(NamedTuple):
    """One sweep point: a price model, ρ, national fleet M and penetration."""

    price_model: str
    rho: float
    national_batteries: float
    penetration: float


@dataclass
class _Samples:
    """One point's measures, one entry per replication."""

    market: list[MarketMetrics] = field(default_factory=list)
    overload: dict[str, list[ReplicationOverload]] = field(default_factory=dict)
    diagnostics: list[EquilibriumDiagnostics] = field(default_factory=list)


def run_market_experiment(
    scenario: Scenario,
    *,
    pool: HouseholdDemandPool,
    price_cache: Path,
    fuel_cost: FuelCostConfig,
    progress: RunProgress = NO_PROGRESS,
) -> MarketExperiment:
    """Solve every sweep point and pair each with M = 0.

    ``price_cache`` holds the price-curve inputs (Agile rates, residual
    load, fuel cost); ``fuel_cost`` is the calibration's fuel-cost settings.
    """
    if scenario.market is None:
        raise ValueError("a market scenario needs a [market] section")
    assert scenario.network is not None  # Scenario requires it with [market]
    require_replications(scenario.replications)
    started = time.perf_counter()
    settings = scenario.market
    grid = _Grid.of(scenario)
    dates = civil_days(scenario.start, scenario.end)
    inputs = _price_inputs(scenario, dates, price_cache, fuel_cost)
    solve_count = scenario.replications * len(grid.points) * len(dates)
    progress.task("Market", solve_count)
    home_ids = [f"home-{i + 1}" for i in range(scenario.n_homes)]
    spec = build_topology(home_ids, scenario.network, RandomStreams(scenario.seed))
    network = Network(spec=spec)

    samples = {point: _Samples() for point in grid.points}
    records: list[DiagnosticsRecord] = []
    frames: list[Frame] = []
    for rho in grid.rhos:
        for penetration in grid.penetrations:
            for index in range(scenario.replications):
                base = draw_fleet(
                    scenario,
                    pool,
                    replication_seed(scenario.seed, index),
                    penetration,
                    spec=spec,
                    rho=rho,
                )
                # Every model and M sees the same homes on the same days.
                fleet_on = partial(
                    fleet_on_day, base, pool, mode=scenario.mode, spec=spec
                )
                for name in grid.models_at(rho, penetration):
                    for national_batteries in grid.national_levels:
                        point = _Point(name, rho, national_batteries, penetration)
                        days = simulate_days(
                            dates,
                            fleet_on=fleet_on,
                            scheduler=MarketScheduler(
                                inputs[name], national_batteries, settings
                            ),
                            network=network,
                            progress=progress,
                            label=(
                                f"replication {index + 1}/{scenario.replications}, "
                                f"{name}, ρ {rho}, M {national_batteries:,.0f}, "
                                f"penetration {penetration:.0%}"
                            ),
                        )
                        _record(samples[point], days)
                        records.extend(_diagnostics(point, index, days))
                        if index == 0 and point == grid.frame_point:
                            for day in days:
                                frames.extend(
                                    frames_for_day(day.prices, day.allocations[JOINT])
                                )

    market_levels = [
        _level(point, samples[point], samples[point._replace(national_batteries=0.0)])
        for point in grid.points
    ]
    sweep = MarketSweep(
        price_model=grid.models[0],
        robustness_models=grid.models[1:],
        headline_rho=grid.headline[0],
        headline_penetration=grid.headline[1],
        solve_count=solve_count,
        wall_time_s=time.perf_counter() - started,
        diagnostics=_worst([level.diagnostics for level in market_levels]),
        levels=market_levels,
    )
    return MarketExperiment(sweep=sweep, records=records, frames=frames)


@dataclass(frozen=True)
class _Grid:
    """The sweep's axes, and which points of their product are solved.

    ``headline`` is (the first ρ, the highest local penetration). Only it is
    solved under every price model; every other (ρ, penetration) uses the
    main model alone. M = 0 is always among ``national_levels``.
    """

    rhos: list[float]
    penetrations: list[float]
    models: list[str]
    national_levels: list[float]

    @classmethod
    def of(cls, scenario: Scenario) -> "_Grid":
        assert scenario.market is not None and scenario.network is not None
        levels = scenario.market.national_battery_levels()
        return cls(
            rhos=scenario.network.rho_levels(),
            penetrations=scenario.penetration_levels(),
            models=scenario.market.price_models(),
            national_levels=levels if 0.0 in levels else [0.0, *levels],
        )

    @property
    def headline(self) -> tuple[float, float]:
        return (self.rhos[0], max(self.penetrations))

    def models_at(self, rho: float, penetration: float) -> list[str]:
        return self.models if (rho, penetration) == self.headline else self.models[:1]

    @property
    def points(self) -> list[_Point]:
        return [
            _Point(name, rho, m, p)
            for rho in self.rhos
            for p in self.penetrations
            for name in self.models_at(rho, p)
            for m in self.national_levels
        ]

    @property
    def frame_point(self) -> _Point:
        """The point whose first replication is saved as frames: the main
        model at the headline, at the largest M."""
        rho, penetration = self.headline
        return _Point(self.models[0], rho, self.national_levels[-1], penetration)


def _price_inputs(
    scenario: Scenario, dates: list[date], price_cache: Path, fuel_cost: FuelCostConfig
) -> dict[str, dict[date, DayPricing]]:
    """Each price model's inputs for each day, shared by every replication."""
    assert scenario.market is not None
    settings = scenario.market
    return {
        name: {
            day: day_price_inputs(
                day,
                scenario.region,
                price_cache,
                model=load_price_model(settings.price_parameters_file, name),
                fuel_cost=fuel_cost,
            )
            for day in dates
        }
        for name in settings.price_models()
    }


def _diagnostics(
    point: _Point, replication: int, days: list[SimulatedDay]
) -> list[DiagnosticsRecord]:
    """Each day's equilibrium diagnostics, labelled with where it was solved."""
    return [
        DiagnosticsRecord(
            price_model=point.price_model,
            rho=point.rho,
            national_batteries=point.national_batteries,
            penetration=point.penetration,
            replication=replication,
            day=day.day,
            diagnostics=_equilibrium(day).diagnostics,
        )
        for day in days
    ]


def _record(samples: _Samples, days: list[SimulatedDay]) -> None:
    """Add one replication's market and overload measures to ``samples``."""
    equilibria = [_equilibrium(day) for day in days]
    samples.market.append(market_metrics(equilibria))
    for name in days[0].allocations:
        samples.overload.setdefault(name, []).append(
            summarise_replication(
                [day_overload(day.day, day.allocations[name].nodes) for day in days]
            )
        )
    samples.diagnostics.extend(equilibrium.diagnostics for equilibrium in equilibria)


def _equilibrium(day: SimulatedDay) -> MarketDay:
    assert day.market is not None  # MarketScheduler always returns it
    return day.market


def _level(point: _Point, samples: _Samples, baseline: _Samples) -> MarketLevelResult:
    """Intervals for one point, and its paired differences from M = 0."""
    profiles = [metrics.net_power_per_battery_home_kw for metrics in samples.market]
    return MarketLevelResult(
        price_model=point.price_model,
        rho=point.rho,
        national_batteries=point.national_batteries,
        penetration=point.penetration,
        market=estimates(samples.market, MARKET_METRICS),
        overload={
            name: estimates(rows, OVERLOAD_METRICS)
            for name, rows in samples.overload.items()
        },
        market_change=_change(samples.market, baseline.market, MARKET_METRICS),
        overload_change={
            name: _change(rows, baseline.overload[name], OVERLOAD_METRICS)
            for name, rows in samples.overload.items()
        },
        net_power_per_battery_home_kw=[
            sum(profile[slot] for profile in profiles) / len(profiles)
            for slot in range(len(profiles[0]))
        ],
        diagnostics=_worst(samples.diagnostics),
    )


def _change(
    in_the_loop: list[MarketMetrics] | list[ReplicationOverload],
    baseline: list[MarketMetrics] | list[ReplicationOverload],
    metrics: tuple[str, ...],
) -> list[PairedDifference]:
    """In the loop minus M = 0, replication by replication."""
    return paired_differences(
        in_the_loop,
        baseline,
        metrics,
        left_label="in_the_loop",
        right_label="historical_prices",
    )


def _worst(items: list[EquilibriumDiagnostics]) -> EquilibriumDiagnostics:
    """The largest error, saving and load difference, and the summed counts.

    A point exceeds the tolerance when any of its days does.
    """
    return EquilibriumDiagnostics(
        linearisation_error_p_per_kwh=max(
            d.linearisation_error_p_per_kwh for d in items
        ),
        mode_break_slots=sum(d.mode_break_slots for d in items),
        max_replan_saving_p=max(d.max_replan_saving_p for d in items),
        total_replan_saving_p=sum(d.total_replan_saving_p for d in items),
        exceeds_tolerance=any(d.exceeds_tolerance for d in items),
        replanned_load_difference_gw=max(d.replanned_load_difference_gw for d in items),
        out_of_range_slots=sum(d.out_of_range_slots for d in items),
    )
