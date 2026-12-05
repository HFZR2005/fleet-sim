"""Load a scenario file, and solve one fleet over its date range.

``collect_days`` is that one pass. The experiments in ``fleet_sim.experiments``
and the ``run-scenario`` command repeat it across seeds and penetrations.
"""

import subprocess
from datetime import date, timedelta
from pathlib import Path

from fleet_sim.config_file import load_toml_model
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import PriceSource
from fleet_sim.fleet.frames import frames_for_day
from fleet_sim.fleet.generate import generate_fleet, mean_fleet, with_demand
from fleet_sim.fleet.metrics import fleet_metrics
from fleet_sim.fleet.solve import solve_fleet
from fleet_sim.models.demand import DemandFallback
from fleet_sim.models.frames import Frame
from fleet_sim.models.prices import london_day_bounds_utc
from fleet_sim.models.results import DayMetrics
from fleet_sim.models.scenario import Scenario
from fleet_sim.progress import RunProgress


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
    mode: str,
    progress: RunProgress | None = None,
    label: str = "",
) -> tuple[list[DayMetrics], list[DemandFallback], list[Frame]]:
    """Solve one fleet over the date range.

    ``seed`` is the master seed for this pass. It is the scenario seed for
    a single run, and a derived seed for one replication. ``mode`` is
    ``diverse`` or ``identical``.
    """
    if mode not in ("diverse", "identical"):
        raise ValueError(f"mode must be 'diverse' or 'identical' (got {mode!r})")
    assigned = generate_fleet(
        pool,
        scenario.start,
        scenario.n_homes,
        seed,
        penetration,
        region=scenario.region,
        mode="diverse",
        distribution=scenario.battery,
    )
    days: list[DayMetrics] = []
    fallbacks: list[DemandFallback] = []
    frames: list[Frame] = []
    for day in _days(scenario.start, scenario.end):
        if progress is not None:
            progress.detail(_unit(label, day.isoformat()))
        london_day_bounds_utc(day)
        prices = price_source.load(day, scenario.region)
        loaded = with_demand(assigned.fleet, pool, day)
        fallbacks.extend(loaded.fallbacks)
        fleet = loaded.fleet
        if mode == "identical":
            fleet = mean_fleet(fleet)
        solution = solve_fleet(fleet, prices, None)
        days.append(
            DayMetrics(day=day, metrics=fleet_metrics(solution, prices.price_p_per_kwh))
        )
        frames.extend(frames_for_day(prices, solution))
        if progress is not None:
            progress.advance()
    return days, fallbacks, frames


def _unit(label: str, day: str) -> str:
    if label:
        return f"{label}, {day}"
    return day


def git_commit() -> str:
    """The current commit, or ``unknown`` when git cannot say."""
    try:
        output = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"
    return output.strip()


def _days(start: date, end: date) -> list[date]:
    days: list[date] = []
    day = start
    while day <= end:
        days.append(day)
        day += timedelta(days=1)
    return days
