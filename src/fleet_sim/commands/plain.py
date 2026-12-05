"""A scenario with neither ``[network]`` nor ``[market]``.

The paired experiment at the highest penetration, the sweep when there is
more than one level, frames, and the diversity and penetration figures. The
intervals come from the replications. The frame file is the scenario's own
master seed, which is the seed recorded in the metadata.
"""

from pathlib import Path

from fleet_sim.commands.outputs import run_metadata, write_json
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import PriceSource
from fleet_sim.experiments.report import run_plain_experiment
from fleet_sim.experiments.scenario import collect_days
from fleet_sim.experiments.sweep import run_penetration_sweep
from fleet_sim.fleet.frames import write_frames
from fleet_sim.models.frames import Frame
from fleet_sim.models.prices import civil_days
from fleet_sim.models.results import (
    PenetrationLevelResult,
    PenetrationSweep,
    PlainExperiment,
)
from fleet_sim.models.runs import PlainMetricsFile, PlainRun
from fleet_sim.models.scenario import Scenario
from fleet_sim.models.statistics import ConfidenceInterval, find_metric
from fleet_sim.network.flow import ROOT_NODE_ID
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.viz.results import plot_diversity_day, plot_penetration_curve
from fleet_sim.viz.save import save_figure


def run_plain_scenario(
    scenario: Scenario,
    *,
    pool: HouseholdDemandPool,
    price_source: PriceSource,
    output_dir: Path,
    progress: RunProgress = NO_PROGRESS,
) -> PlainRun:
    """Run ``scenario`` and write frames, metadata, metrics and figures.

    A single penetration is one paired experiment. A list is that experiment
    at the highest penetration, plus the penetration sweep.
    """
    comparison = max(scenario.penetration_levels())
    experiment_scenario = scenario.model_copy(update={"penetration": comparison})
    experiment = run_plain_experiment(
        experiment_scenario,
        pool=pool,
        price_source=price_source,
        progress=progress,
    )
    sweep = None
    if isinstance(scenario.penetration, list):
        sweep = run_penetration_sweep(
            scenario, pool=pool, price_source=price_source, progress=progress
        )
    metadata = run_metadata(scenario)
    n_days = (scenario.end - scenario.start).days + 1
    progress.task("Frames", n_days)
    _days, frames = collect_days(
        scenario,
        pool=pool,
        price_source=price_source,
        seed=scenario.seed,
        penetration=comparison,
        mode=scenario.mode,
        progress=progress,
        label="frames",
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    frames_path = output_dir / "frames.json"
    metadata_path = output_dir / "metadata.json"
    metrics_path = output_dir / "metrics.json"
    write_frames(frames_path, frames, metadata=metadata)
    write_json(metadata_path, metadata.model_dump(mode="json"))
    write_json(
        metrics_path,
        PlainMetricsFile(experiment=experiment, sweep=sweep).model_dump(mode="json"),
    )
    diversity_figure = output_dir / "diversity"
    penetration_figure = output_dir / "penetration"
    progress.task("Diversity figure", 2)
    _save_diversity(
        scenario,
        pool,
        price_source,
        experiment,
        comparison,
        diversity_figure,
        progress,
    )
    _save_penetration(experiment, comparison, sweep, penetration_figure)
    levels = (
        list(sweep.levels) if sweep is not None else _two_levels(experiment, comparison)
    )
    return PlainRun(
        n_homes=scenario.n_homes,
        region=scenario.region,
        start=scenario.start,
        end=scenario.end,
        replications=scenario.replications,
        mode=scenario.mode,
        frames_path=frames_path,
        metadata_path=metadata_path,
        metrics_path=metrics_path,
        penetration=comparison,
        metrics=experiment.metrics,
        without_batteries=experiment.without_batteries,
        diversity=experiment.diversity,
        battery=experiment.battery,
        levels=levels,
        crossing=None if sweep is None else sweep.crossing,
        diversity_figure=diversity_figure,
        penetration_figure=penetration_figure,
    )


def _save_diversity(
    scenario: Scenario,
    pool: HouseholdDemandPool,
    price_source: PriceSource,
    experiment: PlainExperiment,
    penetration: float,
    stem: Path,
    progress: RunProgress,
) -> None:
    dates = civil_days(scenario.start, scenario.end)
    day = dates[len(dates) // 2]
    one_day = scenario.model_copy(update={"start": day, "end": day})
    diverse = _import_kw(
        collect_days(
            one_day,
            pool=pool,
            price_source=price_source,
            seed=scenario.seed,
            penetration=penetration,
            mode="diverse",
            progress=progress,
            label="diverse",
        )[1]
    )
    identical = _import_kw(
        collect_days(
            one_day,
            pool=pool,
            price_source=price_source,
            seed=scenario.seed,
            penetration=penetration,
            mode="identical",
            progress=progress,
            label="identical",
        )[1]
    )
    difference = find_metric(experiment.diversity, "peak_demand_kw").interval
    save_figure(
        plot_diversity_day(
            diverse,
            identical,
            day=day,
            peak_difference_kw=(difference.mean, difference.low, difference.high),
        ),
        stem,
    )


def _save_penetration(
    experiment: PlainExperiment,
    penetration: float,
    sweep: PenetrationSweep | None,
    stem: Path,
) -> None:
    if sweep is not None:
        penetrations = [level.penetration for level in sweep.levels]
        with_battery = [
            _interval_triple(find_metric(level.metrics, "peak_demand_kw").interval)
            for level in sweep.levels
        ]
        without = [
            _interval_triple(level.peak_without_battery) for level in sweep.levels
        ]
    else:
        without_peak = _interval_triple(
            find_metric(experiment.without_batteries, "peak_demand_kw").interval
        )
        with_peak = _interval_triple(
            find_metric(experiment.metrics, "peak_demand_kw").interval
        )
        if penetration == 0.0:
            penetrations = [0.0]
            with_battery = [without_peak]
            without = [without_peak]
        else:
            penetrations = [0.0, penetration]
            with_battery = [without_peak, with_peak]
            without = [without_peak, without_peak]
    save_figure(plot_penetration_curve(penetrations, with_battery, without), stem)


def _two_levels(
    experiment: PlainExperiment, penetration: float
) -> list[PenetrationLevelResult]:
    """One or two levels, so a single penetration still has a curve to print."""
    without = find_metric(experiment.without_batteries, "peak_demand_kw")
    if penetration == 0.0:
        return [
            PenetrationLevelResult(
                penetration=0.0,
                metrics=experiment.without_batteries,
                peak_without_battery=without.interval,
                peak_minus_no_battery=_flat_interval(without.interval),
            )
        ]
    return [
        PenetrationLevelResult(
            penetration=0.0,
            metrics=experiment.without_batteries,
            peak_without_battery=without.interval,
            peak_minus_no_battery=_flat_interval(without.interval),
        ),
        PenetrationLevelResult(
            penetration=penetration,
            metrics=experiment.metrics,
            peak_without_battery=without.interval,
            peak_minus_no_battery=find_metric(
                experiment.battery, "peak_demand_kw"
            ).interval,
        ),
    ]


def _flat_interval(interval: ConfidenceInterval) -> ConfidenceInterval:
    return interval.model_copy(update={"mean": 0.0, "low": 0.0, "high": 0.0})


def _interval_triple(interval: ConfidenceInterval) -> tuple[float, float, float]:
    return (interval.mean, interval.low, interval.high)


def _import_kw(frames: list[Frame]) -> list[float]:
    return [_root_flow(frame) for frame in frames]


def _root_flow(frame: Frame) -> float:
    for node in frame.nodes:
        if node.node_id == ROOT_NODE_ID:
            return node.flow_kw
    raise KeyError(f"frame at {frame.slot_start.isoformat()} has no root node")
