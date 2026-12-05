"""Numbers reduced from one or more solved days."""

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from fleet_sim.models.fleet import FleetDay
from fleet_sim.models.frames import Frame
from fleet_sim.models.market import DiagnosticsRecord, EquilibriumDiagnostics

ComparisonName = Literal[
    "with_batteries",
    "without_batteries",
    "diverse",
    "identical",
    "in_the_loop",
    "historical_prices",
]


class FleetMetrics(BaseModel):
    """Peak, shape, and savings for one solved day."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    peak_demand_kw: float = Field(title="Peak demand (kW)")
    peak_slot: int
    peak_demand_without_battery_kw: float = Field(title="Peak without batteries (kW)")
    peak_slot_without_battery: int
    peak_to_average_ratio: float = Field(title="Peak-to-average ratio")
    coincidence_factor: float = Field(title="Coincidence factor")
    total_savings_pence: float = Field(title="Total saving (pence)")
    savings_per_home_pence: float = Field(title="Saving per home (pence)")


FLEET_METRICS = (
    "peak_demand_kw",
    "peak_demand_without_battery_kw",
    "peak_to_average_ratio",
    "coincidence_factor",
    "total_savings_pence",
    "savings_per_home_pence",
)
"""The fields of ``FleetMetrics`` reported as intervals; the peak slots are not."""


class DayMetrics(BaseModel):
    """One civil day's fleet measures."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    day: date
    metrics: FleetMetrics


class Spread(BaseModel):
    """Median and the lowest and highest value across the days."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    median: float
    minimum: float
    maximum: float


class DayReport(BaseModel):
    """One civil day's solve and its measures."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    day: date
    metrics: FleetMetrics
    solution: FleetDay


class FleetRange(BaseModel):
    """Per-day measures, plus the spread of each measure across the days."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    days: list[DayReport]
    peak_demand_kw: Spread
    peak_slot: Spread
    peak_demand_without_battery_kw: Spread
    peak_slot_without_battery: Spread
    peak_to_average_ratio: Spread
    coincidence_factor: Spread
    total_savings_pence: Spread
    savings_per_home_pence: Spread


class ComparisonReport(BaseModel):
    """How much of the optimiser's saving a simpler rule keeps.

    Savings are the no-battery bill minus that schedule's bill, in pence.
    ``rule_savings_share`` is the rule's saving divided by the optimiser's.
    A share of 1 means the rule matched the optimal bill. When the optimiser
    saves nothing, the share is 1 if the rule matches that bill and 0 if the
    rule costs more.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    no_battery_cost_pence: float
    rule_cost_pence: float
    optimiser_cost_pence: float
    rule_savings_share: float


class ConfidenceInterval(BaseModel):
    """A t-interval for the mean of independent replications.

    ``low`` and ``high`` are the ends of the interval at ``level``. With
    the usual 0.95, they are mean ± t * s / sqrt(R), and t is the 0.975
    quantile of a t distribution with R - 1 degrees of freedom.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    level: float
    mean: float
    low: float
    high: float
    replications: int


class MetricEstimate(BaseModel):
    """One metric of the scenario as it was written."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metric: str
    interval: ConfidenceInterval


class PairedDifference(BaseModel):
    """The interval for the mean of ``left - right``, paired by seed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metric: str
    left: ComparisonName
    right: ComparisonName
    interval: ConfidenceInterval


class ExperimentReport(BaseModel):
    """Replication means for the scenario, and the two paired comparisons.

    ``battery`` is with batteries minus without, in the scenario's mode.
    ``diversity`` is diverse minus identical, at the scenario's penetration.
    ``without_batteries`` is the penetration-0 pass in the scenario's mode.
    ``seeds[i]`` is the master seed of replication ``i``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    master_seed: int
    seeds: list[int]
    metrics: list[MetricEstimate]
    without_batteries: list[MetricEstimate]
    battery: list[PairedDifference]
    diversity: list[PairedDifference]


class LevelResult(BaseModel):
    """Intervals for one penetration, over the replications."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    penetration: float
    metrics: list[MetricEstimate]
    peak_without_battery: ConfidenceInterval
    peak_minus_no_battery: ConfidenceInterval


class PeakCrossing(BaseModel):
    """Where the with-battery peak first rises above the no-battery peak.

    ``per_replication`` is that penetration for each replication, or ``None``
    when that replication never crosses. ``lowest`` and ``highest`` are the
    range of the replications that do. ``interval_above_zero_from`` is the
    first grid level whose 95% interval for the peak difference lies wholly
    above zero.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    per_replication: list[float | None]
    lowest: float | None
    highest: float | None
    interval_above_zero_from: float | None


class PenetrationSweep(BaseModel):
    """The penetration grid, and the crossing of the no-battery peak."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    master_seed: int
    seeds: list[int]
    levels: list[LevelResult]
    crossing: PeakCrossing


class NetworkLevelResult(BaseModel):
    """Overload metrics at one penetration level of a network sweep.

    ``metrics`` is with batteries. ``without_batteries`` is penetration 0
    on the same topology and seed. ``battery_effect`` is the paired
    difference: with minus without.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    penetration: float
    metrics: list[MetricEstimate]
    without_batteries: list[MetricEstimate]
    battery_effect: list[PairedDifference]


class OverloadCrossing(BaseModel):
    """The penetration at which overloads first appear.

    ``metric`` names the criterion (``transformers_overloaded_share``).
    ``per_replication`` is that penetration for each replication, or
    ``None`` when that replication never crosses. ``interval_above_zero_from``
    is the first grid level whose 95% interval for that metric lies wholly
    above zero.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    metric: str
    per_replication: list[float | None]
    lowest: float | None
    highest: float | None
    interval_above_zero_from: float | None


class MarketLevelResult(BaseModel):
    """One (price model, ρ, M, local penetration) point of a market run.

    ``market`` holds the market measures (``docs/formulation.md``, Market
    measures). ``overload`` holds the transformer overload metrics under
    each allocation of b*, keyed by the allocation's name. Each ``*_change``
    is the paired difference from M = 0 on the same fleets, topology and
    days: in the loop minus historical prices.
    ``net_power_per_battery_home_kw`` is the mean over replications of the
    net power per battery home in each slot. ``diagnostics`` is the worst of
    each diagnostic over every replication and day: the largest error and
    saving, and the summed counts.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    price_model: str
    rho: float
    national_batteries: float
    penetration: float
    market: list[MetricEstimate]
    overload: dict[str, list[MetricEstimate]]
    market_change: list[PairedDifference]
    overload_change: dict[str, list[PairedDifference]]
    net_power_per_battery_home_kw: list[float]
    diagnostics: EquilibriumDiagnostics


class MarketSweep(BaseModel):
    """A market run as ``metrics.json`` stores it, for the report and figures.

    The headline point is (``headline_rho``, ``headline_penetration``): the
    first ρ and the highest local penetration. Only it is repeated under the
    robustness models. ``solve_count`` counts fleet-days solved, by
    ``solve_market_day``, and ``wall_time_s`` is the time from the start of
    the run to the end of the last solve. ``diagnostics`` is the worst over
    every point.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    price_model: str
    robustness_models: list[str]
    headline_rho: float
    headline_penetration: float
    solve_count: int
    wall_time_s: float
    diagnostics: EquilibriumDiagnostics
    levels: list[MarketLevelResult]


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


class NetworkExperiment(BaseModel):
    """A ``[network]`` scenario's overload intervals, and the frames to save.

    ``frames`` are replication 0 at the highest penetration.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    levels: list[NetworkLevelResult]
    crossing: OverloadCrossing | None
    frames: list[Frame]


class MarketExperiment(BaseModel):
    """A ``[market]`` scenario's sweep, each day's diagnostics, and the frames.

    ``frames`` are replication 0 at the headline point and the largest M,
    under the joint allocation.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    sweep: MarketSweep
    records: list[DiagnosticsRecord]
    frames: list[Frame]


class PlainMetricsFile(BaseModel):
    """A plain run's ``metrics.json``: the paired experiment, and the sweep
    when the scenario lists more than one penetration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    experiment: ExperimentReport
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
    levels: list[LevelResult]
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


def find_metric[T: MetricEstimate | PairedDifference](
    rows: Sequence[T], metric: str
) -> T:
    """The row for ``metric``. A missing metric is a bug, so it raises."""
    for row in rows:
        if row.metric == metric:
            return row
    raise KeyError(f"no metric named {metric}")
