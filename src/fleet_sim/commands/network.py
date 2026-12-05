"""A scenario that names transformers: run the experiment, save files and figures."""

from pathlib import Path

from fleet_sim.commands.outputs import run_metadata, write_json
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import PriceSource
from fleet_sim.experiments.network import run_network_experiment
from fleet_sim.fleet.frames import write_frames
from fleet_sim.models.results import ScenarioRun, find_metric
from fleet_sim.models.scenario import Scenario
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.stubs import active_stubs, begin_stub_run, require_no_stubs
from fleet_sim.viz.network import (
    OverloadSeries,
    plot_overload_curve,
    plot_transformer_day,
    plot_utilisation_distribution,
    read_transformer_day,
    read_utilisation_distribution,
)
from fleet_sim.viz.save import save_figure


def run_network_scenario(
    scenario: Scenario,
    *,
    pool: HouseholdDemandPool,
    price_source: PriceSource,
    output_dir: Path,
    progress: RunProgress = NO_PROGRESS,
    release: bool = False,
) -> ScenarioRun:
    """Run ``scenario`` once the ``[network]`` section is present.

    When the scenario names more than one penetration level, each level is
    swept and overload metrics are collected at every level with a paired
    without-batteries comparison. See ``docs/formulation.md``, Overload
    crossing.
    """
    if scenario.network is None:
        raise ValueError("a network scenario needs a [network] section")
    begin_stub_run()
    experiment = run_network_experiment(
        scenario, pool=pool, price_source=price_source, progress=progress
    )
    levels = experiment.levels
    highest = levels[-1]
    if release:
        require_no_stubs()
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = run_metadata(scenario)
    frames_path = output_dir / "frames.json"
    metadata_path = output_dir / "metadata.json"
    metrics_path = output_dir / "metrics.json"
    write_frames(frames_path, experiment.frames, metadata=metadata)
    write_json(metadata_path, metadata.model_dump(mode="json"))
    write_json(
        metrics_path,
        {
            "stubs": active_stubs(),
            "overload": [item.model_dump(mode="json") for item in highest.metrics],
            "network_levels": [level.model_dump(mode="json") for level in levels],
            "overload_crossing": (
                None
                if experiment.crossing is None
                else experiment.crossing.model_dump(mode="json")
            ),
        },
    )

    overload_curve_path = output_dir / "overload_curve"
    bands = []
    for level in levels:
        interval = find_metric(level.metrics, "transformers_overloaded_share").interval
        bands.append((interval.mean, interval.low, interval.high))
    curve_series = OverloadSeries(
        label=f"ρ = {scenario.network.rho_levels()[0]}",
        penetrations=[level.penetration for level in levels],
        bands=bands,
    )
    save_figure(plot_overload_curve([curve_series]), overload_curve_path)

    # These two figures are drawn from the saved frame file, the same input
    # a later reader of this run's output would use.
    transformer_day_path = output_dir / "transformer_day"
    transformer_day = read_transformer_day(frames_path)
    save_figure(plot_transformer_day(transformer_day), transformer_day_path)

    utilisation_dist_path = output_dir / "utilisation_dist"
    util_data = read_utilisation_distribution(frames_path)
    save_figure(plot_utilisation_distribution(util_data), utilisation_dist_path)

    return ScenarioRun(
        n_homes=scenario.n_homes,
        region=scenario.region,
        start=scenario.start,
        end=scenario.end,
        replications=scenario.replications,
        mode=scenario.mode,
        penetration=highest.penetration,
        metrics=highest.metrics,
        without_batteries=highest.without_batteries,
        diversity=[],
        battery=highest.battery_effect,
        levels=[],
        crossing=None,
        frames_path=frames_path,
        metadata_path=metadata_path,
        metrics_path=metrics_path,
        stubs=active_stubs(),
        overload_figure=overload_curve_path,
        network_levels=levels,
        overload_crossing=experiment.crossing,
    )
