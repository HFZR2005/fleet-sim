"""Run one fixed fleet across a range of civil days, for ``run-fleet``.

The same homes every day, each scheduled alone at that day's prices under
one unconstrained root. Prices come from a ``PriceSource``, whose cache means
a day already fetched is not requested again. A clock-change day is
rejected before any solve.
"""

import statistics
from datetime import date

from fleet_sim.data.source import PriceSource
from fleet_sim.experiments.pipeline import simulate_days
from fleet_sim.fleet.metrics import fleet_metrics
from fleet_sim.models.fleet import Fleet
from fleet_sim.models.prices import civil_days
from fleet_sim.models.results import DayReport, FleetRange, Spread
from fleet_sim.network.flow import Network
from fleet_sim.progress import NO_PROGRESS, RunProgress
from fleet_sim.scheduling.independent import INDEPENDENT, IndependentScheduler


def run_fleet_days(
    homes: Fleet,
    *,
    start: date,
    end: date,
    region: str,
    price_source: PriceSource,
    progress: RunProgress = NO_PROGRESS,
) -> FleetRange:
    """Solve ``homes`` on every civil day from ``start`` through ``end``."""
    if end < start:
        raise ValueError(f"end {end.isoformat()} is before start {start.isoformat()}")
    progress.task("Days", (end - start).days + 1)
    days = simulate_days(
        civil_days(start, end),
        fleet_on=lambda _day: homes,
        scheduler=IndependentScheduler(price_source, region),
        network=Network(),
        progress=progress,
    )
    reports = [
        DayReport(
            day=day.day,
            metrics=fleet_metrics(
                day.allocations[INDEPENDENT], day.prices.price_p_per_kwh
            ),
            solution=day.allocations[INDEPENDENT],
        )
        for day in days
    ]
    return FleetRange(
        days=reports,
        peak_demand_kw=_spread([report.metrics.peak_demand_kw for report in reports]),
        peak_slot=_spread([float(report.metrics.peak_slot) for report in reports]),
        peak_demand_without_battery_kw=_spread(
            [report.metrics.peak_demand_without_battery_kw for report in reports]
        ),
        peak_slot_without_battery=_spread(
            [float(report.metrics.peak_slot_without_battery) for report in reports]
        ),
        peak_to_average_ratio=_spread(
            [report.metrics.peak_to_average_ratio for report in reports]
        ),
        coincidence_factor=_spread(
            [report.metrics.coincidence_factor for report in reports]
        ),
        total_savings_pence=_spread(
            [report.metrics.total_savings_pence for report in reports]
        ),
        savings_per_home_pence=_spread(
            [report.metrics.savings_per_home_pence for report in reports]
        ),
    )


def _spread(values: list[float]) -> Spread:
    ordered = sorted(values)
    return Spread(
        median=float(statistics.median(ordered)),
        minimum=ordered[0],
        maximum=ordered[-1],
    )
