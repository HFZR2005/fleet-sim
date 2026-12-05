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
from pathlib import Path
from typing import Literal, NamedTuple

from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.experiments.report import (
    estimates,
    paired_differences,
    replication_seed,
    require_replications,
)
from fleet_sim.fleet.frames import frames_for_day
from fleet_sim.fleet.generate import generate_fleet, with_demand
from fleet_sim.models.fleet import Fleet, FleetDay
from fleet_sim.models.frames import Frame
from fleet_sim.models.market import (
    DiagnosticsRecord,
    EquilibriumDiagnostics,
    MarketDay,
    MarketMetrics,
)
from fleet_sim.models.network import (
    DayOverload,
    HomeProfile,
    NetworkSpec,
    ReplicationOverload,
)
from fleet_sim.models.prices import civil_days
from fleet_sim.models.results import (
    MarketExperiment,
    MarketLevelResult,
    MarketSweep,
    PairedDifference,
)
from fleet_sim.models.scenario import Scenario
from fleet_sim.network.flow import Network
from fleet_sim.network.overload import (
    OVERLOAD_METRICS,
    day_overload,
    summarise_replication,
)
from fleet_sim.network.topology import assign_transformers, build_topology
from fleet_sim.prices.config import FuelCostConfig
from fleet_sim.prices.parameters import load_price_model
from fleet_sim.prices.price_inputs import day_price_inputs
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.random_streams import RandomStreams
from fleet_sim.scheduling.market import market_metrics, solve_market_day

Allocation = Literal["joint", "replanned"]
_MARKET_METRICS = (
    "peak_added_load_gw",
    "peak_added_load_hour",
    "saving_per_battery_home_p_per_day",
    "non_battery_price_change_p_per_day",
    "mean_charge_price_p_per_kwh",
    "mean_discharge_price_p_per_kwh",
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
    joint: list[ReplicationOverload] = field(default_factory=list)
    replanned: list[ReplicationOverload] = field(default_factory=list)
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
    levels = settings.national_battery_levels()
    if 0.0 not in levels:
        levels = [0.0, *levels]
    penetrations = scenario.penetration_levels()
    rhos = scenario.network.rho_levels()
    models = settings.price_models()
    headline = (rhos[0], max(penetrations))
    dates = civil_days(scenario.start, scenario.end)
    inputs = {
        name: [
            day_price_inputs(
                day,
                scenario.region,
                price_cache,
                model=load_price_model(settings.price_parameters_file, name),
                fuel_cost=fuel_cost,
            )
            for day in dates
        ]
        for name in models
    }

    def models_at(rho: float, penetration: float) -> list[str]:
        return models if (rho, penetration) == headline else models[:1]

    points = [
        _Point(name, rho, m, p)
        for rho in rhos
        for p in penetrations
        for name in models_at(rho, p)
        for m in levels
    ]
    solve_count = scenario.replications * len(points) * len(dates)
    progress.task("Market", solve_count)
    home_ids = [f"home-{i + 1}" for i in range(scenario.n_homes)]
    spec = build_topology(home_ids, scenario.network, RandomStreams(scenario.seed))

    samples = {point: _Samples() for point in points}
    records: list[DiagnosticsRecord] = []
    frames: list[Frame] = []
    frame_point = _Point(models[0], headline[0], levels[-1], headline[1])

    for rho in rhos:
        for penetration in penetrations:
            for index in range(scenario.replications):
                fleets = _draw_fleets(
                    scenario,
                    pool,
                    spec,
                    rho,
                    penetration,
                    replication_seed(scenario.seed, index),
                    dates,
                )
                for name in models_at(rho, penetration):
                    for national_batteries in levels:
                        point = _Point(name, rho, national_batteries, penetration)
                        label = (
                            f"replication {index + 1}/{scenario.replications}, "
                            f"{name}, ρ {rho}, M {national_batteries:,.0f}, "
                            f"penetration {penetration:.0%}"
                        )
                        days: list[MarketDay] = []
                        for fleet, day_inputs in zip(fleets, inputs[name], strict=True):
                            progress.detail(f"{label}, {day_inputs.day}")
                            days.append(
                                solve_market_day(
                                    fleet, day_inputs, national_batteries, settings
                                )
                            )
                            progress.advance()
                        _record(samples[point], spec, days)
                        records.extend(
                            DiagnosticsRecord(
                                price_model=name,
                                rho=rho,
                                national_batteries=national_batteries,
                                penetration=penetration,
                                replication=index,
                                day=day.day,
                                diagnostics=day.diagnostics,
                            )
                            for day in days
                        )
                        if index == 0 and point == frame_point:
                            for day in days:
                                frames.extend(
                                    frames_for_day(
                                        day.prices, _fleet_day(spec, day, "joint")
                                    )
                                )

    market_levels = [
        _level(point, samples[point], samples[point._replace(national_batteries=0.0)])
        for point in points
    ]
    sweep = MarketSweep(
        price_model=models[0],
        robustness_models=models[1:],
        headline_rho=headline[0],
        headline_penetration=headline[1],
        solve_count=solve_count,
        wall_time_s=time.perf_counter() - started,
        diagnostics=_worst([level.diagnostics for level in market_levels]),
        levels=market_levels,
    )
    return MarketExperiment(sweep=sweep, records=records, frames=frames)


def _draw_fleets(
    scenario: Scenario,
    pool: HouseholdDemandPool,
    spec: NetworkSpec,
    rho: float,
    penetration: float,
    seed: int,
    dates: list[date],
) -> list[Fleet]:
    """One replication's fleet on each day, shared by every model and M."""
    generated = generate_fleet(
        pool,
        scenario.start,
        scenario.n_homes,
        seed,
        penetration,
        region=scenario.region,
        mode="diverse",
        distribution=scenario.battery,
        transformer_map=spec.home_transformer,
        rho=rho,
    )
    base = assign_transformers(generated.fleet, spec)
    return [with_demand(base, pool, day).fleet for day in dates]


def _record(samples: _Samples, spec: NetworkSpec, days: list[MarketDay]) -> None:
    """Add one replication's market and overload measures to ``samples``."""
    samples.market.append(market_metrics(days))
    samples.joint.append(_overload(spec, days, "joint"))
    samples.replanned.append(_overload(spec, days, "replanned"))
    samples.diagnostics.extend(day.diagnostics for day in days)


def _level(point: _Point, samples: _Samples, baseline: _Samples) -> MarketLevelResult:
    """Intervals for one point, and its paired differences from M = 0."""
    profiles = [metrics.net_power_per_battery_home_kw for metrics in samples.market]
    return MarketLevelResult(
        price_model=point.price_model,
        rho=point.rho,
        national_batteries=point.national_batteries,
        penetration=point.penetration,
        market=estimates(samples.market, _MARKET_METRICS),
        joint_overload=estimates(samples.joint, OVERLOAD_METRICS),
        replanned_overload=estimates(samples.replanned, OVERLOAD_METRICS),
        market_change=_change(samples.market, baseline.market, _MARKET_METRICS),
        joint_overload_change=_change(samples.joint, baseline.joint, OVERLOAD_METRICS),
        replanned_overload_change=_change(
            samples.replanned, baseline.replanned, OVERLOAD_METRICS
        ),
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


def _fleet_day(spec: NetworkSpec, day: MarketDay, allocation: Allocation) -> FleetDay:
    """The day's homes running ``allocation``, and the network's flow."""
    homes = day.joint if allocation == "joint" else day.replanned
    profiles = [
        HomeProfile(
            home_id=home.home_id,
            grid_import_kw=list(home.schedule.grid_import_kw),
        )
        for home in homes
    ]
    return FleetDay(homes=homes, nodes=Network(spec=spec).evaluate(profiles))


def _overload(
    spec: NetworkSpec, days: list[MarketDay], allocation: Allocation
) -> ReplicationOverload:
    """Milestone-4 overload metrics with each home running ``allocation``."""
    reports: list[DayOverload] = [
        day_overload(day.day, _fleet_day(spec, day, allocation).nodes) for day in days
    ]
    return summarise_replication(reports)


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
