"""Run a scenario file: load it, check it, and hand it to its kind of run.

``scheduling = "market"`` makes it a market run. Otherwise a ``[network]``
section makes it a network run, and without one it is a plain run.
"""

from pathlib import Path

from fleet_sim.commands.market import run_market_scenario
from fleet_sim.commands.network import run_network_scenario
from fleet_sim.commands.plain import run_plain_scenario
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import PriceSource
from fleet_sim.experiments.scenario import load_scenario
from fleet_sim.models.prices import civil_days, london_day_bounds_utc
from fleet_sim.models.results import ScenarioRun
from fleet_sim.models.scenario import Scenario
from fleet_sim.progress import NO_PROGRESS, RunProgress


def run_saved_scenario(
    scenario_path: Path,
    *,
    households_path: Path,
    output_dir: Path,
    price_source: PriceSource,
    calibration_path: Path,
    max_households: int = 100,
    price_cache_dir: Path | None = None,
    progress: RunProgress = NO_PROGRESS,
    release: bool = False,
) -> ScenarioRun:
    """Run ``scenario_path`` and write its frames, metadata, metrics and figures.

    ``max_households``
    keeps the first households in the demand file. ``price_cache_dir`` is
    the price-curve input cache for a ``[market]`` scenario, which reads
    its prices from there instead of ``price_source``. ``calibration_path``
    is the price-curve calibration a ``[market]`` scenario reads.
    """
    scenario = load_scenario(scenario_path)
    _reject_clock_changes(scenario)
    if not households_path.is_file():
        raise FileNotFoundError(f"household demand not found: {households_path}")
    pool = HouseholdDemandPool.read(
        households_path, max_households=max_households, progress=progress
    )
    if scenario.scheduling == "market":
        return run_market_scenario(
            scenario,
            pool=pool,
            output_dir=output_dir,
            cache_dir=price_cache_dir,
            calibration_path=calibration_path,
            progress=progress,
            release=release,
        )
    if scenario.network is not None:
        return run_network_scenario(
            scenario,
            pool=pool,
            price_source=price_source,
            output_dir=output_dir,
            progress=progress,
            release=release,
        )
    return run_plain_scenario(
        scenario,
        pool=pool,
        price_source=price_source,
        output_dir=output_dir,
        progress=progress,
    )


def _reject_clock_changes(scenario: Scenario) -> None:
    for day in civil_days(scenario.start, scenario.end):
        london_day_bounds_utc(day)
