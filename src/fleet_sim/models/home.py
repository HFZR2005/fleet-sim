"""One home: the battery, the day the solver receives, and the schedule it returns.

The domains are the parameter table in ``docs/formulation.md``.
"""

from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    model_validator,
)

from fleet_sim.models.constraints import (
    DayValues,
    Efficiency,
    Fraction,
    NonEmptyStr,
    NonNegativeDay,
)

# A schedule may be shorter than a day (a test horizon), but not empty.
_AT_LEAST_ONE_SLOT = Field(min_length=1)


class BatterySpec(BaseModel):
    """A single home battery.

    ``eta_charge`` and ``eta_discharge`` are fractions in (0, 1].
    ``soc_initial`` is a fraction in [0, 1].
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    capacity_kwh: PositiveFloat
    max_charge_kw: NonNegativeFloat
    max_discharge_kw: NonNegativeFloat
    eta_charge: Efficiency
    eta_discharge: Efficiency
    soc_initial: Fraction


class HomeDay(BaseModel):
    """One battery and one day of half-hourly demand and import prices.

    ``demand_kw`` is average power in kW. Energy in a slot is ``demand_kw * 0.5`` kWh.
    ``home_id`` and ``region`` identify the home. ``transformer_id`` is the
    network node above it, and nothing reads that field yet.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    home_id: NonEmptyStr = "home"
    region: NonEmptyStr = "C"
    transformer_id: str | None = None
    battery: BatterySpec
    demand_kw: NonNegativeDay
    price_p_per_kwh: DayValues


class Schedule(BaseModel):
    """Charge, discharge, import, and state of charge for each slot.

    ``cost_pence`` is the tariff bill, ``price_p_per_kwh[t] *
    grid_import_kw[t] * 0.5``, summed over the horizon. It equals (COST) in
    ``docs/formulation.md`` when every price adjustment is zero.
    ``charge_mode[t]`` is 1 when the slot may charge
    and 0 when it may discharge. An idle slot may use either mode.
    ``solver`` is ``lp`` when the schedule came from the linear program and
    ``milp`` when a same-slot cycle made the solver add (MODE). A schedule
    that did not come from the optimiser leaves it unset.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    charge_kw: Annotated[list[NonNegativeFloat], _AT_LEAST_ONE_SLOT]
    discharge_kw: Annotated[list[NonNegativeFloat], _AT_LEAST_ONE_SLOT]
    grid_import_kw: Annotated[list[NonNegativeFloat], _AT_LEAST_ONE_SLOT]
    soc: Annotated[list[Fraction], _AT_LEAST_ONE_SLOT]
    charge_mode: Annotated[list[Annotated[int, Field(ge=0, le=1)]], _AT_LEAST_ONE_SLOT]
    cost_pence: float
    solver: Literal["lp", "milp"] | None = None

    @model_validator(mode="after")
    def slots_align(self) -> Self:
        lengths = (
            len(self.charge_kw),
            len(self.discharge_kw),
            len(self.grid_import_kw),
            len(self.soc),
            len(self.charge_mode),
        )
        if len(set(lengths)) != 1:
            raise ValueError(
                "charge_kw, discharge_kw, grid_import_kw, soc, and charge_mode "
                f"must have the same length (got {', '.join(str(n) for n in lengths)})"
            )
        return self
