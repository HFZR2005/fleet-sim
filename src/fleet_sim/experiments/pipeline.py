"""The stages every run goes through, written once.

A replication draws a fleet, and then each day:

1. gives each home that day's demand (``fleet_on_day``),
2. schedules the batteries (any ``Scheduler``),
3. adds up each allocation's imports through the network (``Network``).

``simulate_days`` runs steps 1 to 3 over a date range and returns a
``SimulatedDay`` per day. What is measured, and which runs are paired with
which, belongs to each experiment: the plain experiment, the network sweep
and the market sweep all call this.
"""

from collections.abc import Callable
from datetime import date

from pydantic import BaseModel, ConfigDict

from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.fleet.generate import generate_fleet, mean_fleet, with_demand
from fleet_sim.models.fleet import Fleet, FleetDay, SolvedHome
from fleet_sim.models.market import MarketDay
from fleet_sim.models.network import HomeProfile, NetworkSpec
from fleet_sim.models.prices import PriceSeries, london_day_bounds_utc
from fleet_sim.models.scenario import FleetMode, Scenario
from fleet_sim.network.flow import Network
from fleet_sim.network.topology import assign_transformers
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.scheduling.scheduler import Scheduler


class SimulatedDay(BaseModel):
    """One day of one run: the prices, and each allocation on the network.

    ``allocations`` maps each name the scheduler returned to every home's
    schedule and the network's flow under it. ``market`` is the
    equilibrium's detail when the scheduler was the market's.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    day: date
    prices: PriceSeries
    allocations: dict[str, FleetDay]
    market: MarketDay | None


def draw_fleet(
    scenario: Scenario,
    pool: HouseholdDemandPool,
    seed: int,
    penetration: float,
    *,
    spec: NetworkSpec | None,
    rho: float,
) -> Fleet:
    """One replication's homes and batteries, on ``spec``'s transformers.

    With no ``spec`` every home sits under one unconstrained root, and
    ``rho`` must be 0, since there is nothing to cluster on.
    """
    if spec is None and rho != 0:
        raise ValueError(f"clustering needs transformers (got rho {rho})")
    generated = generate_fleet(
        pool,
        scenario.start,
        scenario.n_homes,
        seed,
        penetration,
        region=scenario.region,
        distribution=scenario.battery,
        transformer_map=None if spec is None else spec.home_transformer,
        rho=rho,
    )
    if spec is None:
        return generated.fleet
    return assign_transformers(generated.fleet, spec)


def fleet_on_day(
    base: Fleet,
    pool: HouseholdDemandPool,
    day: date,
    *,
    mode: FleetMode,
    spec: NetworkSpec | None,
) -> Fleet:
    """``base`` with each home's demand for ``day``.

    In ``identical`` mode the day's fleet is then replaced by copies of its
    mean home, placed back on ``spec``'s transformers.
    """
    fleet = with_demand(base, pool, day).fleet
    if mode == "diverse":
        return fleet
    identical = mean_fleet(fleet)
    return identical if spec is None else assign_transformers(identical, spec)


def simulate_days(
    days: list[date],
    *,
    fleet_on: Callable[[date], Fleet],
    scheduler: Scheduler,
    network: Network,
    progress: RunProgress = NO_PROGRESS,
    label: str = "",
) -> list[SimulatedDay]:
    """Schedule ``fleet_on(day)`` with ``scheduler`` on each of ``days``.

    Each allocation's imports go through ``network``. A clock-change day is
    refused before anything is solved for it.
    """
    simulated: list[SimulatedDay] = []
    for day in days:
        progress.detail(f"{label}, {day.isoformat()}" if label else day.isoformat())
        london_day_bounds_utc(day)
        scheduled = scheduler.schedule(fleet_on(day), day)
        simulated.append(
            SimulatedDay(
                day=day,
                prices=scheduled.prices,
                allocations={
                    name: FleetDay(
                        homes=homes, nodes=network.evaluate(_profiles(homes))
                    )
                    for name, homes in scheduled.allocations.items()
                },
                market=scheduled.market,
            )
        )
        progress.advance()
    return simulated


def _profiles(homes: list[SolvedHome]) -> list[HomeProfile]:
    return [
        HomeProfile(
            home_id=home.home_id, grid_import_kw=list(home.schedule.grid_import_kw)
        )
        for home in homes
    ]
