"""Penetration and diversity figures, drawn from saved results.

Neither figure solves a schedule or reads a price feed. The readers load
the JSON written by ``scripts/run_milestone3.py``.
"""

from collections.abc import Sequence
from datetime import date
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from pydantic import BaseModel, ConfigDict

from fleet_sim.models.constraints import HOURS_PER_SLOT
from fleet_sim.models.results import PenetrationSweep
from fleet_sim.models.statistics import (
    ConfidenceInterval,
    PairedDifference,
    find_metric,
)
from fleet_sim.viz.style import (
    BAND_ALPHA,
    DIVERSE,
    DIVERSITY_FIGURE_INCHES,
    FONT_SIZE,
    IDENTICAL,
    IMPORT_WITH_BATTERY,
    IMPORT_WITHOUT_BATTERY,
    INK,
    LINE_WIDTH,
    PENETRATION_FIGURE_INCHES,
    apply_style,
    style_axes,
)


class _SavedDiversity(BaseModel):
    """The part of a saved ``PlainExperiment`` the diversity figure reads.

    Only ``diversity`` is read, so a report saved before later fields were
    added (``docs/results/milestone-3.json`` has no ``without_batteries``)
    still loads.
    """

    model_config = ConfigDict(frozen=True)

    diversity: list[PairedDifference]


class _RepresentativeDay(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    diverse_import_kw: list[float]
    identical_import_kw: list[float]


class _Milestone3Results(BaseModel):
    """``docs/results/milestone-3.json``; its notes on the pool are not read."""

    model_config = ConfigDict(frozen=True)

    diversity: _SavedDiversity
    sweep: PenetrationSweep
    representative_day: _RepresentativeDay


def read_penetration_curve(
    path: Path,
) -> tuple[
    list[float], list[tuple[float, float, float]], list[tuple[float, float, float]]
]:
    """Penetrations, with-battery peaks, and without-battery peaks."""
    levels = _read(path).sweep.levels
    return (
        [level.penetration for level in levels],
        [
            _band(find_metric(level.metrics, "peak_demand_kw").interval)
            for level in levels
        ],
        [_band(level.peak_without_battery) for level in levels],
    )


def read_diversity_day(
    path: Path,
) -> tuple[list[float], list[float], date, tuple[float, float, float]]:
    """Diverse import, identical import, the day, and the peak-difference interval."""
    results = _read(path)
    day = results.representative_day
    difference = find_metric(results.diversity.diversity, "peak_demand_kw")
    return (
        day.diverse_import_kw,
        day.identical_import_kw,
        day.day,
        _band(difference.interval),
    )


def plot_penetration_curve(
    penetrations: Sequence[float],
    with_battery: Sequence[tuple[float, float, float]],
    without_battery: Sequence[tuple[float, float, float]],
) -> Figure:
    """Peak demand against penetration, with a 95% band on each series.

    Each triple is ``(mean, low, high)`` in kW, one per penetration.
    """
    _require_same_length("penetrations", penetrations, "with_battery", with_battery)
    _require_same_length(
        "penetrations", penetrations, "without_battery", without_battery
    )
    if not penetrations:
        raise ValueError("a figure needs at least one penetration")
    apply_style()
    figure = Figure(figsize=PENETRATION_FIGURE_INCHES)
    FigureCanvasAgg(figure)
    ax = figure.subplots()
    xs = [100.0 * penetration for penetration in penetrations]
    _draw_band(ax, xs, without_battery, IMPORT_WITHOUT_BATTERY, "Without batteries")
    _draw_band(ax, xs, with_battery, IMPORT_WITH_BATTERY, "With batteries")
    ax.set_xlabel("Penetration (%)")
    ax.set_ylabel("Peak demand (kW)")
    ax.legend()
    style_axes(ax)
    figure.tight_layout()
    return figure


def plot_diversity_day(
    diverse_kw: Sequence[float],
    identical_kw: Sequence[float],
    *,
    day: date,
    peak_difference_kw: tuple[float, float, float],
) -> Figure:
    """Identical and diverse fleet import over one day.

    ``peak_difference_kw`` is diverse minus identical, as ``(mean, low, high)``
    from the replications. It is annotated, not computed from these two series.
    """
    if len(diverse_kw) != len(identical_kw):
        raise ValueError(
            "diverse and identical must have one value per slot "
            f"(got {len(diverse_kw)} and {len(identical_kw)})"
        )
    if not diverse_kw:
        raise ValueError("a figure needs at least one slot")
    apply_style()
    figure = Figure(figsize=DIVERSITY_FIGURE_INCHES)
    FigureCanvasAgg(figure)
    ax = figure.subplots()
    edges = [HOURS_PER_SLOT * slot for slot in range(len(diverse_kw) + 1)]
    ax.stairs(
        list(identical_kw),
        edges,
        baseline=None,
        color=IDENTICAL,
        linewidth=LINE_WIDTH,
        label="Identical",
    )
    ax.stairs(
        list(diverse_kw),
        edges,
        baseline=None,
        color=DIVERSE,
        linewidth=LINE_WIDTH,
        label="Diverse",
    )
    mean, low, high = peak_difference_kw
    ax.annotate(
        f"{day.day} {day.strftime('%B %Y')}\n"
        f"Mean peak difference {mean:.2f} kW\n"
        f"({low:.2f} to {high:.2f})",
        xy=(0.33, 0.98),
        xycoords="axes fraction",
        va="top",
        ha="left",
        color=INK,
        fontsize=FONT_SIZE,
    )
    ax.set_ylabel("Grid import (kW)")
    ax.set_xlabel("Time (h)")
    ax.legend(loc="upper left", bbox_to_anchor=(0.33, 0.70))
    style_axes(ax)
    figure.tight_layout()
    return figure


def _read(path: Path) -> _Milestone3Results:
    return _Milestone3Results.model_validate_json(path.read_text(encoding="utf-8"))


def _band(interval: ConfidenceInterval) -> tuple[float, float, float]:
    return (interval.mean, interval.low, interval.high)


def _draw_band(
    ax: Axes,
    xs: list[float],
    series: Sequence[tuple[float, float, float]],
    colour: str,
    label: str,
) -> None:
    means = [row[0] for row in series]
    lows = [row[1] for row in series]
    highs = [row[2] for row in series]
    ax.fill_between(xs, lows, highs, color=colour, alpha=BAND_ALPHA, linewidth=0)
    ax.plot(xs, means, color=colour, linewidth=LINE_WIDTH, marker="o", label=label)


def _require_same_length(
    left_name: str,
    left: Sequence[float],
    right_name: str,
    right: Sequence[tuple[float, float, float]],
) -> None:
    if len(left) != len(right):
        raise ValueError(
            f"{left_name} and {right_name} must match (got {len(left)} and {len(right)})"
        )
