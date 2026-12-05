"""Load a scenario file, and solve one fleet over its date range.

``collect_days`` is that one pass, with every home scheduled alone under one
unconstrained root. The plain experiment and the ``run-scenario`` command
repeat it across seeds, modes and penetrations.
"""

from pathlib import Path

from fleet_sim.config_file import load_toml_model
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import PriceSource
from fleet_sim.experiments.pipeline import draw_fleet, fleet_on_day, simulate_days
from fleet_sim.fleet.frames import frames_for_day
from fleet_sim.fleet.metrics import fleet_metrics
from fleet_sim.models.frames import Frame
from fleet_sim.models.prices import civil_days
from fleet_sim.models.results import DayMetrics
from fleet_sim.models.scenario import FleetMode, Scenario
from fleet_sim.network.flow import Network
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.scheduling.independent import INDEPENDENT, IndependentScheduler


def load_scenario(path: Path) -> Scenario:
    """Read a scenario TOML file."""
    return load_toml_model(path, Scenario, "scenario")


def collect_days(
    scenario: Scenario,
    *,
    pool: HouseholdDemandPool,
    price_source: PriceSource,
    seed: int,
    penetration: float,
    mode: FleetMode,
    progress: RunProgress = NO_PROGRESS,
    label: str = "",
) -> tuple[list[DayMetrics], list[Frame]]:
    """Solve one fleet over the date range: each day's metrics and frames.

    ``seed`` is the master seed for this pass. It is the scenario seed for
    a single run, and a derived seed for one replication.
    """
    base = draw_fleet(scenario, pool, seed, penetration, spec=None, rho=0.0)
    days = simulate_days(
        civil_days(scenario.start, scenario.end),
        fleet_on=lambda day: fleet_on_day(base, pool, day, mode=mode, spec=None),
        scheduler=IndependentScheduler(price_source, scenario.region),
        network=Network(),
        progress=progress,
        label=label,
    )
    metrics = [
        DayMetrics(
            day=day.day,
            metrics=fleet_metrics(
                day.allocations[INDEPENDENT], day.prices.price_p_per_kwh
            ),
        )
        for day in days
    ]
    frames = [
        frame
        for day in days
        for frame in frames_for_day(day.prices, day.allocations[INDEPENDENT])
    ]
    return metrics, frames
