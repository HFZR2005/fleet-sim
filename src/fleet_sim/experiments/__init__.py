"""Runs and their statistics: what is simulated, paired and reported.

``pipeline.py`` is the per-day loop every run shares: give the fleet the
day's demand, schedule it, evaluate it on the network. The experiments
around it decide what to vary and pair: ``report.py`` (diverse against
identical, with against without batteries), ``sweep.py`` (penetration),
``network.py`` (overload by penetration), ``market.py`` (national fleet size
and price models), and ``date_range.py`` (``run-fleet``). Intervals are
Student's t over replications; see ``docs/experiments.md``.
"""

from fleet_sim.experiments.report import replication_seed, run_experiment, t_interval
from fleet_sim.experiments.sweep import first_crossing, run_penetration_sweep
from fleet_sim.models.results import (
    ConfidenceInterval,
    ExperimentReport,
    LevelResult,
    MetricEstimate,
    PairedDifference,
    PeakCrossing,
    PenetrationSweep,
)

__all__ = [
    "ConfidenceInterval",
    "ExperimentReport",
    "LevelResult",
    "MetricEstimate",
    "PairedDifference",
    "PeakCrossing",
    "PenetrationSweep",
    "first_crossing",
    "replication_seed",
    "run_experiment",
    "run_penetration_sweep",
    "t_interval",
]
