"""Types for the fleet in the loop: the tariff depends on the fleet's load.

See ``docs/formulation.md``, Fleet in the loop, and ``docs/architecture.md``.
"""

from datetime import date
from pathlib import Path
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveInt,
    field_validator,
    model_validator,
)

from fleet_sim.models.constraints import DayValues
from fleet_sim.models.fleet import SolvedHome
from fleet_sim.models.prices import PriceSeries


class MarketSettings(BaseModel):
    """The ``[market]`` section of a scenario.

    ``national_batteries`` is M in (LOAD): one value, or a list for the
    sweep; M = 0 is always run, as the paired comparison. ``price_model``
    names a ``target/family`` in ``price_parameters_file``; whether that
    model exists is checked when it is loaded. ``robustness_models`` are
    further models the headline point is repeated under, at every M.
    ``segments`` is K in (SEGMENT).
    ``equilibrium_tolerance_p`` flags a run whose largest re-plan saving
    (CHECK) exceeds it, in pence per home per day. ``curve_range_gw`` is the
    range of R + b the curve was fitted on; slots outside it are counted.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    national_batteries: float | list[float]
    price_model: str = "fuel_adjusted/exponential"
    robustness_models: list[str] = Field(default_factory=list)
    price_parameters_file: Path = Path("calibration/price_curves.json")
    segments: PositiveInt = 40
    equilibrium_tolerance_p: NonNegativeFloat = 1.0
    curve_range_gw: tuple[float, float] = (-0.5, 42.0)

    @field_validator("national_batteries")
    @classmethod
    def batteries_are_non_negative(
        cls, value: float | list[float]
    ) -> float | list[float]:
        levels = value if isinstance(value, list) else [value]
        if len(levels) == 0:
            raise ValueError("national_batteries must contain at least one value")
        for level in levels:
            if not level >= 0:
                raise ValueError(f"national_batteries must be at least 0 (got {level})")
        return value

    @field_validator("price_model")
    @classmethod
    def model_is_a_target_and_family(cls, value: str) -> str:
        return _model_name(value, "price_model")

    @field_validator("robustness_models")
    @classmethod
    def models_are_targets_and_families(cls, value: list[str]) -> list[str]:
        for name in value:
            _model_name(name, "robustness_models")
        if len(set(value)) != len(value):
            raise ValueError(f"robustness_models must not repeat (got {value})")
        return value

    @model_validator(mode="after")
    def robustness_differs_from_the_main_model(self) -> Self:
        if self.price_model in self.robustness_models:
            raise ValueError(
                f"robustness_models must not include price_model {self.price_model!r}"
            )
        return self

    @field_validator("curve_range_gw")
    @classmethod
    def range_runs_upward(cls, value: tuple[float, float]) -> tuple[float, float]:
        low, high = value
        if not low < high:
            raise ValueError(f"curve_range_gw must have low < high (got {low}, {high})")
        return value

    def national_battery_levels(self) -> list[float]:
        """Every M this section names, as a list."""
        if isinstance(self.national_batteries, list):
            return list(self.national_batteries)
        return [self.national_batteries]

    def price_models(self) -> list[str]:
        """The main price model, then each robustness model."""
        return [self.price_model, *self.robustness_models]


def _model_name(value: str, field: str) -> str:
    target, slash, family = value.partition("/")
    if not slash or not target or not family or "/" in family:
        raise ValueError(f"{field} must be target/family (got {value!r})")
    return value


class EquilibriumDiagnostics(BaseModel):
    """How far one fleet-day's solve is from an exact equilibrium.

    See ``docs/formulation.md``, Computing it. ``linearisation_error_p_per_kwh``
    is max_t |P_t(b*_t) − σ_tk*|. ``mode_break_slots`` counts home-slots that
    charge and discharge together past 1e-6 kW. The re-plan savings are
    (CHECK), in pence, and ``exceeds_tolerance`` is set when the largest is
    above ``MarketSettings.equilibrium_tolerance_p``.
    ``replanned_load_difference_gw`` is max_t of |national load of the
    re-planned allocation − b*_t| (Open choices). ``out_of_range_slots``
    counts slots where R_t + b*_t leaves ``curve_range_gw``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    linearisation_error_p_per_kwh: float = Field(title="Linearisation error (p/kWh)")
    mode_break_slots: int = Field(title="(MODE) breaks")
    max_replan_saving_p: float = Field(title="Largest re-plan saving (p)")
    total_replan_saving_p: float = Field(title="Total re-plan saving (p)")
    exceeds_tolerance: bool = Field(title="Tolerance")
    replanned_load_difference_gw: float = Field(title="Re-planned load difference (GW)")
    out_of_range_slots: int = Field(title="Out-of-range slots")


class MarketDay(BaseModel):
    """One fleet-day solved in the loop.

    ``added_load_gw`` is b* per slot, ``prices`` is P(b*) and
    ``historical_prices`` is P(0). ``allocations`` holds the two ways of
    sharing b* across homes (Open choices): ``joint``, the program's own
    schedules, and ``replanned``, each home solved alone at P(b*). Both list
    every home, so the network can evaluate either; a home without a battery
    is the same in both. ``battery_home_ids`` names the homes with a battery.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    day: date
    added_load_gw: DayValues
    prices: PriceSeries
    historical_prices: PriceSeries
    battery_home_ids: list[str]
    allocations: dict[str, list[SolvedHome]]
    diagnostics: EquilibriumDiagnostics


class MarketMetrics(BaseModel):
    """National and bill measures for one replication's days in the loop.

    See ``docs/formulation.md``, Market measures. ``peak_added_load_hour`` is
    the hour of day, 0 to 23, of the fleet's greatest net battery power.
    ``net_power_per_battery_home_kw`` is the mean over days of
    Σ_j n_jt / N_b in each slot, which is GW per million batteries.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    peak_added_load_gw: float = Field(title="Peak added load (GW)")
    peak_added_load_hour: int = Field(title="Peak hour")
    saving_per_battery_home_p_per_day: float = Field(
        title="Saving per battery home (p/day)"
    )
    non_battery_price_change_p_per_day: float = Field(
        title="Price change, no battery (p/day)"
    )
    mean_charge_price_p_per_kwh: float = Field(title="Charging price (p/kWh)")
    mean_discharge_price_p_per_kwh: float = Field(title="Discharging price (p/kWh)")
    net_power_per_battery_home_kw: list[float]


MARKET_METRICS = (
    "peak_added_load_gw",
    "peak_added_load_hour",
    "saving_per_battery_home_p_per_day",
    "non_battery_price_change_p_per_day",
    "mean_charge_price_p_per_kwh",
    "mean_discharge_price_p_per_kwh",
)
"""The fields of ``MarketMetrics`` reported as intervals; the profile is not."""


class DiagnosticsRecord(BaseModel):
    """One fleet-day's diagnostics, as ``diagnostics.json`` logs them.

    ``replication`` counts from 0.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    price_model: str
    rho: float
    national_batteries: float
    penetration: float
    replication: int
    day: date
    diagnostics: EquilibriumDiagnostics
