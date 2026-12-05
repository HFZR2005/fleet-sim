"""What each experiment returns: numbers reduced from solved days.

A day's or a replication's metrics, and the intervals an experiment builds
from them, from the plain experiment's sweep to the market's.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from fleet_sim.models.fleet import FleetDay
from fleet_sim.models.frames import Frame
from fleet_sim.models.market import DiagnosticsRecord, EquilibriumDiagnostics
from fleet_sim.models.statistics import (
    ConfidenceInterval,
    MetricEstimate,
    PairedDifference,
)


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


class PlainExperiment(BaseModel):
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


class PenetrationLevelResult(BaseModel):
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
    levels: list[PenetrationLevelResult]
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
