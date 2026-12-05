"""A scenario with a ``[market]`` section: run the sweep, save files and figures.

The sweep itself is ``fleet_sim.experiments.market``.
"""

from pathlib import Path

from fleet_sim.commands.outputs import run_metadata, write_json
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.experiments.market import run_market_experiment
from fleet_sim.fleet.frames import write_frames
from fleet_sim.models.results import ScenarioRun
from fleet_sim.models.scenario import Scenario
from fleet_sim.prices.config import load_config
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.stubs import active_stubs, begin_stub_run, require_no_stubs
from fleet_sim.viz.market import (
    plot_added_load,
    plot_overload_by_penetration,
    plot_saving_by_model,
    read_market_sweep,
)
from fleet_sim.viz.save import save_figure


def run_market_scenario(
    scenario: Scenario,
    *,
    pool: HouseholdDemandPool,
    output_dir: Path,
    calibration_path: Path,
    cache_dir: Path | None = None,
    progress: RunProgress = NO_PROGRESS,
    release: bool = False,
) -> ScenarioRun:
    """Run ``scenario`` with its ``[market]`` and ``[network]`` sections.

    ``cache_dir`` holds the price-curve inputs (Agile rates, residual load,
    fuel cost); by default it is the one ``calibration_path`` names, which
    also gives the fuel-cost settings.
    """
    calibration = load_config(calibration_path)
    price_cache = Path(calibration.data.cache_dir) if cache_dir is None else cache_dir
    begin_stub_run()
    experiment = run_market_experiment(
        scenario,
        pool=pool,
        price_cache=price_cache,
        fuel_cost=calibration.fuel_cost,
        progress=progress,
    )
    sweep = experiment.sweep
    if release:
        require_no_stubs()
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = run_metadata(scenario)
    frames_path = output_dir / "frames.json"
    metadata_path = output_dir / "metadata.json"
    metrics_path = output_dir / "metrics.json"
    diagnostics_path = output_dir / "diagnostics.json"
    write_frames(frames_path, experiment.frames, metadata=metadata)
    write_json(metadata_path, metadata.model_dump(mode="json"))
    write_json(
        diagnostics_path,
        [record.model_dump(mode="json") for record in experiment.records],
    )
    write_json(
        metrics_path,
        {"stubs": active_stubs(), "market": sweep.model_dump(mode="json")},
    )
    saved = read_market_sweep(metrics_path)
    figures = [
        output_dir / "added_load",
        output_dir / "saving_by_model",
        output_dir / "overload_by_penetration",
    ]
    save_figure(plot_added_load(saved), figures[0])
    save_figure(plot_saving_by_model(saved), figures[1])
    save_figure(plot_overload_by_penetration(saved), figures[2])
    return ScenarioRun(
        n_homes=scenario.n_homes,
        region=scenario.region,
        start=scenario.start,
        end=scenario.end,
        replications=scenario.replications,
        mode=scenario.mode,
        penetration=sweep.headline_penetration,
        metrics=[],
        without_batteries=[],
        diversity=[],
        battery=[],
        levels=[],
        crossing=None,
        frames_path=frames_path,
        metadata_path=metadata_path,
        metrics_path=metrics_path,
        market=sweep,
        market_figures=figures,
        diagnostics_path=diagnostics_path,
        stubs=active_stubs(),
    )
