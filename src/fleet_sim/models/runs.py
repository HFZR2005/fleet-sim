"""What each command returns, and what a run writes to ``metrics.json``."""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from fleet_sim.models.results import (
    ComparisonReport,
    FleetRange,
    MarketSweep,
    NetworkLevelResult,
    OverloadCrossing,
    PeakCrossing,
    PenetrationLevelResult,
    PenetrationSweep,
    PlainExperiment,
)
from fleet_sim.models.statistics import MetricEstimate, PairedDifference


class HomeRun(BaseModel):
    """What ``run-home`` produced: the bills, the rule width, the figure.

    ``figure`` has no suffix; the figure is saved as SVG and PNG.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    report: ComparisonReport
    n: int
    figure: Path


class FleetRun(BaseModel):
    """What ``run-fleet`` produced: the spread across days and its files.

    ``herding_day`` is the day whose frames the herding figure draws. The
    figure paths have no suffix; each is saved as SVG and PNG.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    report: FleetRange
    n_homes: int
    region: str
    herding_day: date
    frames_path: Path
    herding_figure: Path
    peaks_figure: Path


class PlainMetricsFile(BaseModel):
    """A plain run's ``metrics.json``: the paired experiment, and the sweep
    when the scenario lists more than one penetration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    experiment: PlainExperiment
    sweep: PenetrationSweep | None


class NetworkMetricsFile(BaseModel):
    """A network run's ``metrics.json``.

    ``overload`` is the highest penetration's metrics; ``stubs`` names any
    stub that ran.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    stubs: list[str]
    overload: list[MetricEstimate]
    network_levels: list[NetworkLevelResult]
    overload_crossing: OverloadCrossing | None


class MarketMetricsFile(BaseModel):
    """A market run's ``metrics.json``; the figures are drawn from it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    stubs: list[str]
    market: MarketSweep


class RunSummary(BaseModel):
    """What every kind of ``run-scenario`` run reports: its scenario and files."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    n_homes: int
    region: str
    start: date
    end: date
    replications: int
    mode: str
    frames_path: Path
    metadata_path: Path
    metrics_path: Path


class PlainRun(RunSummary):
    """A scenario with neither ``[network]`` nor ``[market]``.

    The intervals are the experiment at ``penetration``, the highest level;
    ``levels`` and ``crossing`` come from the sweep when there is one.
    """

    penetration: float
    metrics: list[MetricEstimate]
    without_batteries: list[MetricEstimate]
    diversity: list[PairedDifference]
    battery: list[PairedDifference]
    levels: list[PenetrationLevelResult]
    crossing: PeakCrossing | None
    diversity_figure: Path
    penetration_figure: Path


class NetworkRun(RunSummary):
    """A ``[network]`` scenario: overload at each penetration.

    ``metrics``, ``without_batteries`` and ``battery`` are the highest level's.
    """

    penetration: float
    metrics: list[MetricEstimate]
    without_batteries: list[MetricEstimate]
    battery: list[PairedDifference]
    levels: list[NetworkLevelResult]
    crossing: OverloadCrossing | None
    overload_figure: Path
    stubs: list[str]


class MarketRun(RunSummary):
    """A ``[market]`` scenario: the sweep, its diagnostics file and figures."""

    sweep: MarketSweep
    diagnostics_path: Path
    figures: list[Path]
    stubs: list[str]


type ScenarioRun = PlainRun | NetworkRun | MarketRun
"""What ``run-scenario`` returns, one type per kind of scenario."""
