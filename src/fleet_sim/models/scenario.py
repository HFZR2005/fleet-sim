"""One experiment, complete enough to run again.

The fields are the choices that change a fleet result: who is simulated,
how batteries are drawn, and the seed those draws start from.
"""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    field_validator,
    model_validator,
)

from fleet_sim.models.constraints import (
    Count,
    Fraction,
    NonEmptyStr,
    NonNegativeDay,
    Seed,
)
from fleet_sim.models.home import BatterySpec
from fleet_sim.models.market import MarketSettings
from fleet_sim.models.network import NetworkSettings
from fleet_sim.models.prices import require_gsp_region

FleetMode = Literal["diverse", "identical"]
Scheduling = Literal["independent", "market"]
"""How a scenario's batteries are scheduled. ``independent``: each home
alone at historical prices. ``market``: the price equilibrium of the fleet
in the loop, set by the ``[market]`` section."""


class BatteryProductSpec(BaseModel):
    """One capacity and the inverter ratings sold with it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    capacity_kwh: PositiveFloat
    power_kw: Annotated[list[NonNegativeFloat], Field(min_length=1)]
    weight: PositiveFloat


class BatteryProduct(BaseModel):
    """One catalogue entry: a usable capacity and the inverters sold with it.

    ``power_kw`` is conditional on ``capacity_kwh``. Charge and discharge
    share one of those inverter ratings. ``weight`` is the relative chance
    of drawing this capacity. The weights in the catalogue are equal.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    capacity_kwh: float
    power_kw: tuple[float, ...]
    weight: float


class EfficiencyDistribution(BaseModel):
    """A normal draw of one-way efficiency, kept inside ``[low, high]``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mean: float
    standard_deviation: PositiveFloat
    low: float
    high: float

    @model_validator(mode="after")
    def bounds_hold_the_mean(self) -> Self:
        if not 0 < self.low < self.high <= 1:
            raise ValueError(
                "efficiency bounds must satisfy 0 < low < high <= 1 "
                f"(got low {self.low}, high {self.high})"
            )
        if not self.low <= self.mean <= self.high:
            raise ValueError(
                f"mean must sit inside [{self.low}, {self.high}] (got {self.mean})"
            )
        return self


class BatteryDistribution(BaseModel):
    """The products and efficiencies a fleet draws its batteries from."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    products: Annotated[list[BatteryProductSpec], Field(min_length=1)]
    efficiency: EfficiencyDistribution
    soc_initial: Fraction


class Scenario(BaseModel):
    """The file that fixes one experiment.

    ``scheduling`` names how the batteries are scheduled; ``[market]``
    supplies the market's settings and is there exactly when it is
    ``market``. ``[network]`` adds transformers; without it every home sits
    under one unconstrained root. ``penetration`` is one level, or a list of
    levels. A list is the penetration sweep. ``seed`` is the master seed.
    ``replications`` is how many times that experiment is repeated.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    n_homes: Count
    penetration: float | list[float]
    mode: FleetMode
    scheduling: Scheduling
    region: str
    start: date
    end: date
    seed: Seed
    replications: Count
    battery: BatteryDistribution
    network: NetworkSettings | None = None
    market: MarketSettings | None = None

    @field_validator("region")
    @classmethod
    def region_is_a_gsp_letter(cls, value: str) -> str:
        return require_gsp_region(value)

    @field_validator("penetration")
    @classmethod
    def penetration_is_a_fraction(
        cls, value: float | list[float]
    ) -> float | list[float]:
        levels = value if isinstance(value, list) else [value]
        if len(levels) == 0:
            raise ValueError("penetration must contain at least one value")
        for level in levels:
            if not 0 <= level <= 1:
                raise ValueError(f"penetration must be in [0, 1] (got {level})")
        return value

    @model_validator(mode="after")
    def the_range_runs_forward(self) -> Self:
        if self.end < self.start:
            raise ValueError(
                f"end {self.end.isoformat()} is before start {self.start.isoformat()}"
            )
        return self

    @model_validator(mode="after")
    def the_sections_fit_together(self) -> Self:
        if self.scheduling == "market" and self.market is None:
            raise ValueError('scheduling = "market" needs a [market] section')
        if self.scheduling != "market" and self.market is not None:
            raise ValueError(
                f'a [market] section needs scheduling = "market" '
                f'(got "{self.scheduling}")'
            )
        if self.market is not None and self.network is None:
            raise ValueError("a [market] scenario also needs a [network] section")
        if self.market is None and self.network is not None:
            rho_levels = self.network.rho_levels()
            if len(rho_levels) != 1:
                raise ValueError(
                    f"a network scenario takes one rho (got {rho_levels}); "
                    "a [market] scenario can sweep it"
                )
        return self

    def penetration_levels(self) -> list[float]:
        """Every penetration this file names, as a list."""
        if isinstance(self.penetration, list):
            return list(self.penetration)
        return [self.penetration]


class RunMetadata(BaseModel):
    """What was run, written next to the outputs.

    ``seed`` is the scenario's master seed, repeated here so a reader can
    see it without opening the scenario. ``git_commit`` is the commit the
    run was started from.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario: Scenario
    seed: int
    package_version: str
    git_commit: str

    @model_validator(mode="after")
    def seed_matches_the_scenario(self) -> Self:
        if self.seed != self.scenario.seed:
            raise ValueError(
                f"seed {self.seed} does not match the scenario seed {self.scenario.seed}"
            )
        return self


class RunHomeConfig(BaseModel):
    """Battery, demand, and rule width for one ``run-home`` invocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    home_id: NonEmptyStr = "home"
    transformer_id: str | None = None
    n: NonNegativeInt
    battery: BatterySpec
    demand_kw: NonNegativeDay
