"""Price curves: how the wholesale price moves when a fleet adds load.

Two halves. The calibration (``dataset.py`` to ``calibration.py``, run by
``scripts/fit_price_curves.py``) fits and chooses the curves and writes
``calibration/price_curves.json``. The price response (``price_inputs.py``,
``response.py``) reads a chosen curve back and gives the market scheduler a
day's prices for any added load. The calibration weights its errors by a
fleet run, so it calls ``experiments``; the price response does not.
"""

from fleet_sim.prices.config import CalibrationConfig, SplitSpec, load_config
from fleet_sim.prices.curves import (
    FAMILIES,
    Cubic,
    CubicFit,
    CubicOffset,
    CubicOffsetFit,
    Exponential,
    ExponentialFit,
    FittedCurve,
    Isotonic,
    IsotonicFit,
    PriceCurve,
    SignedQuadratic,
    SignedQuadraticFit,
)
from fleet_sim.prices.dataset import (
    Fold,
    PriceDataset,
    PriceObservation,
    YearDrops,
    YearSummary,
    build_dataset,
    exact_only,
    final_test_split,
    selection_data,
    selection_folds,
    summarise,
)
from fleet_sim.prices.evaluation import EvaluationReport, FitResult, evaluate
from fleet_sim.prices.figures import (
    load_evaluation,
    plot_anchoring,
    plot_fits,
    plot_fleet_slopes,
    plot_fuel_adjustment,
    plot_hit_rate,
    plot_level_error,
    plot_r95_brackets,
    plot_residuals,
    plot_slopes,
)
from fleet_sim.prices.response import price_response
from fleet_sim.prices.targets import TARGETS, Target

__all__ = [
    "FAMILIES",
    "TARGETS",
    "CalibrationConfig",
    "Cubic",
    "CubicFit",
    "CubicOffset",
    "CubicOffsetFit",
    "EvaluationReport",
    "Exponential",
    "ExponentialFit",
    "FitResult",
    "FittedCurve",
    "Fold",
    "Isotonic",
    "IsotonicFit",
    "PriceCurve",
    "PriceDataset",
    "PriceObservation",
    "SignedQuadratic",
    "SignedQuadraticFit",
    "SplitSpec",
    "Target",
    "YearDrops",
    "YearSummary",
    "build_dataset",
    "evaluate",
    "exact_only",
    "final_test_split",
    "load_config",
    "load_evaluation",
    "plot_anchoring",
    "plot_fits",
    "plot_fleet_slopes",
    "plot_fuel_adjustment",
    "plot_hit_rate",
    "plot_level_error",
    "plot_r95_brackets",
    "plot_residuals",
    "plot_slopes",
    "price_response",
    "selection_data",
    "selection_folds",
    "summarise",
]
