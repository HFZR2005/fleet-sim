"""Calibration configuration for the price-curve pipeline.

Validates ``calibration/price_curves.toml``, read through
``fleet_sim.config_file``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from fleet_sim.config_file import load_toml_model


class DataConfig(BaseModel):
    """``[data]`` section: date range, cache, and Agile regions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    start: date
    end: date
    cache_dir: str
    agile_regions: Annotated[list[str], Field(min_length=1)]


class FuelCostConfig(BaseModel):
    """``[fuel_cost]`` section: gas-plant parameters."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    heat_rate: float
    gas_carbon_intensity: float
    include_carbon_price_support: bool


class SplitSpec(BaseModel):
    """``[splits]`` section: training years and the sealed final-test year.

    Model selection is leave-one-year-out across ``training_years``.
    ``final_test_year`` is the most recent complete year and is read
    only by the final evaluation, after a model has been chosen.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    training_years: list[int]
    final_test_year: int

    @field_validator("training_years")
    @classmethod
    def distinct_and_enough(cls, value: list[int]) -> list[int]:
        if len(value) < 2:
            raise ValueError(
                f"leave-one-year-out needs at least 2 training years (got {len(value)})"
            )
        if len(set(value)) != len(value):
            raise ValueError(f"training_years has duplicates: {value}")
        return value

    @model_validator(mode="after")
    def final_year_after_training(self) -> SplitSpec:
        if self.final_test_year in self.training_years:
            raise ValueError(
                f"final_test_year {self.final_test_year} is also a training year"
            )
        latest = max(self.training_years)
        if self.final_test_year < latest:
            raise ValueError(
                f"final_test_year {self.final_test_year} must be after "
                f"every training year (latest is {latest})"
            )
        return self


class ModelsConfig(BaseModel):
    """``[models]`` section: which families and targets to compare."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    families: Annotated[list[str], Field(min_length=1)]
    targets: Annotated[list[str], Field(min_length=1)]


class EvaluationConfig(BaseModel):
    """``[evaluation]`` section."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    weight_by_fleet_schedule: str


class ChosenConfig(BaseModel):
    """``[chosen]`` section: filled after the compare run.

    Each name is ``target/family``.  ``main`` is the model later
    milestones use; ``robustness`` lists the models their results are
    checked against.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    main: str
    robustness: list[str]


class OutputConfig(BaseModel):
    """``[output]`` section: where results go."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    results_dir: str
    parameters_file: str


class CalibrationConfig(BaseModel):
    """Top-level configuration for ``calibration/price_curves.toml``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    data: DataConfig
    fuel_cost: FuelCostConfig
    splits: SplitSpec
    models: ModelsConfig
    evaluation: EvaluationConfig
    chosen: ChosenConfig
    output: OutputConfig


def load_config(path: Path) -> CalibrationConfig:
    """Read and validate ``path`` as a ``CalibrationConfig``."""
    return load_toml_model(path, CalibrationConfig, "calibration config")
