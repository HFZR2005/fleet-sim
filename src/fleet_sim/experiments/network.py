"""Transformer overload across replications, with and without batteries.

Each replication draws one fleet on the scenario's topology at every
penetration, and once with no batteries. The no-battery pass does not
depend on penetration, so it runs once per replication and pairs with every
level. The summary across replications is the same t-interval as any other
metric. See ``docs/formulation.md``, Overload crossing.
"""

from datetime import date

from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import PriceSource
from fleet_sim.experiments.report import (
    estimates,
    paired_differences,
    replication_seed,
    require_replications,
    t_interval,
)
from fleet_sim.fleet.frames import frames_for_day
from fleet_sim.fleet.generate import generate_fleet, mean_fleet, with_demand
from fleet_sim.models.frames import Frame
from fleet_sim.models.network import HomeProfile, NetworkSpec, ReplicationOverload
from fleet_sim.models.prices import civil_days
from fleet_sim.models.results import (
    NetworkExperiment,
    NetworkLevelResult,
    OverloadCrossing,
)
from fleet_sim.models.scenario import Scenario
from fleet_sim.network.flow import Network
from fleet_sim.network.overload import (
    OVERLOAD_METRICS,
    day_overload,
    summarise_replication,
)
from fleet_sim.network.topology import assign_transformers, build_topology
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.random_streams import RandomStreams
from fleet_sim.scheduling.independent import solve_fleet

_CROSSING_METRIC = "transformers_overloaded_share"


def run_network_experiment(
    scenario: Scenario,
    *,
    pool: HouseholdDemandPool,
    price_source: PriceSource,
    progress: RunProgress = NO_PROGRESS,
) -> NetworkExperiment:
    """Overload intervals at each penetration, paired with no batteries."""
    if scenario.network is None:
        raise ValueError("a network scenario needs a [network] section")
    require_replications(scenario.replications)
    penetrations = scenario.penetration_levels()
    dates = civil_days(scenario.start, scenario.end)
    passes = len(penetrations) * 2  # with + without batteries
    progress.task("Network", scenario.replications * passes * len(dates))
    home_ids = [f"home-{i + 1}" for i in range(scenario.n_homes)]
    spec = build_topology(home_ids, scenario.network, RandomStreams(scenario.seed))

    with_battery: dict[float, list[ReplicationOverload]] = {p: [] for p in penetrations}
    without_battery: list[ReplicationOverload] = []
    frames: list[Frame] = []
    for index in range(scenario.replications):
        seed = replication_seed(scenario.seed, index)
        label = f"replication {index + 1}/{scenario.replications}"
        for penetration in penetrations:
            keep_frames = index == 0 and penetration == penetrations[-1]
            summary, day_frames = _replication(
                scenario,
                pool,
                price_source,
                spec,
                penetration,
                seed,
                dates,
                progress,
                f"{label}, penetration {penetration:.0%} (with batteries)",
                keep_frames=keep_frames,
            )
            with_battery[penetration].append(summary)
            if keep_frames:
                frames = day_frames
        no_battery, _ = _replication(
            scenario,
            pool,
            price_source,
            spec,
            0.0,
            seed,
            dates,
            progress,
            f"{label} (without batteries)",
            keep_frames=False,
        )
        without_battery.append(no_battery)
        # The progress total counts a no-battery pass per penetration; the
        # pass is shared, so the rest are counted without running.
        for _ in range(len(penetrations[1:]) * len(dates)):
            progress.advance()

    levels = [
        NetworkLevelResult(
            penetration=p,
            metrics=estimates(with_battery[p], OVERLOAD_METRICS),
            without_batteries=estimates(without_battery, OVERLOAD_METRICS),
            battery_effect=paired_differences(
                with_battery[p],
                without_battery,
                OVERLOAD_METRICS,
                left_label="with_batteries",
                right_label="without_batteries",
            ),
        )
        for p in penetrations
    ]
    return NetworkExperiment(
        levels=levels,
        crossing=overload_crossing(penetrations, with_battery),
        frames=frames,
    )


def _replication(
    scenario: Scenario,
    pool: HouseholdDemandPool,
    price_source: PriceSource,
    spec: NetworkSpec,
    penetration: float,
    seed: int,
    dates: list[date],
    progress: RunProgress,
    label: str,
    *,
    keep_frames: bool,
) -> tuple[ReplicationOverload, list[Frame]]:
    """Generate, solve, evaluate and summarise one replication.

    The frames are empty unless ``keep_frames`` asks for them.
    """
    assert scenario.network is not None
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
        rho=scenario.network.rho_levels()[0],
    )
    base = assign_transformers(generated.fleet, spec)
    day_reports = []
    frames: list[Frame] = []
    for day in dates:
        progress.detail(f"{label}, {day.isoformat()}")
        prices = price_source.load(day, scenario.region)
        fleet = with_demand(base, pool, day).fleet
        if scenario.mode == "identical":
            fleet = assign_transformers(mean_fleet(fleet), spec)
        solved = solve_fleet(fleet, prices, None)
        profiles = [
            HomeProfile(
                home_id=home.home_id,
                grid_import_kw=list(home.schedule.grid_import_kw),
            )
            for home in solved.homes
        ]
        nodes = Network(spec=spec).evaluate(profiles)
        day_reports.append(day_overload(day, nodes))
        if keep_frames:
            solved = solved.model_copy(update={"nodes": nodes})
            frames.extend(frames_for_day(prices, solved))
        progress.advance()
    return summarise_replication(day_reports), frames


def overload_crossing(
    penetrations: list[float],
    with_battery: dict[float, list[ReplicationOverload]],
) -> OverloadCrossing | None:
    """The first penetration at which transformers overload.

    Per replication, the lowest level with any overloaded transformer; and
    across replications, the lowest level whose interval sits above zero.
    """
    if len(penetrations) < 2:
        return None
    replications = len(with_battery[penetrations[0]])
    per_replication: list[float | None] = [
        next(
            (
                p
                for p in penetrations
                if with_battery[p][index].transformers_overloaded_share > 0
            ),
            None,
        )
        for index in range(replications)
    ]
    crossed = [p for p in per_replication if p is not None]
    above = next(
        (
            p
            for p in penetrations
            if t_interval(
                [run.transformers_overloaded_share for run in with_battery[p]]
            ).low
            > 0
        ),
        None,
    )
    return OverloadCrossing(
        metric=_CROSSING_METRIC,
        per_replication=per_replication,
        lowest=min(crossed) if crossed else None,
        highest=max(crossed) if crossed else None,
        interval_above_zero_from=above,
    )
