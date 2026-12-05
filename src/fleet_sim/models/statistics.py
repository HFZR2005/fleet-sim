"""Intervals across replications: one metric's estimate, or a paired difference."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

ComparisonName = Literal[
    "with_batteries",
    "without_batteries",
    "diverse",
    "identical",
    "in_the_loop",
    "historical_prices",
]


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


def find_metric[T: MetricEstimate | PairedDifference](
    rows: Sequence[T], metric: str
) -> T:
    """The row for ``metric``. A missing metric is a bug, so it raises."""
    for row in rows:
        if row.metric == metric:
            return row
    raise KeyError(f"no metric named {metric}")
