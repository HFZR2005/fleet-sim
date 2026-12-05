"""Constrained field types shared by the models.

Pydantic checks these as a model is built, and its error names the field
and the bound it broke. Pydantic's own ``PositiveFloat``,
``NonNegativeFloat``, ``PositiveInt`` and ``NonNegativeInt`` cover the plain
signs; the types here add the bounds this project repeats.
"""

from typing import Annotated

from pydantic import Field, NonNegativeFloat

SLOTS_PER_DAY = 48
"""Half-hour slots in a UK civil day without a clock change."""

HOURS_PER_SLOT = 0.5
"""(DT) in ``docs/formulation.md``: a slot's energy in kWh is its power in kW
times this."""

Fraction = Annotated[float, Field(ge=0, le=1)]
"""A share or state of charge in [0, 1]. 90% is written 0.9."""

Efficiency = Annotated[float, Field(gt=0, le=1)]
"""A one-way efficiency in (0, 1]."""

NonEmptyStr = Annotated[str, Field(min_length=1)]

Count = Annotated[int, Field(strict=True, ge=1)]
"""A whole number of things, at least 1. A float or a bool is refused."""

Seed = Annotated[int, Field(strict=True, ge=0)]

DayValues = Annotated[
    list[float], Field(min_length=SLOTS_PER_DAY, max_length=SLOTS_PER_DAY)
]
"""One value per half-hour slot of the day."""

NonNegativeDay = Annotated[
    list[NonNegativeFloat], Field(min_length=SLOTS_PER_DAY, max_length=SLOTS_PER_DAY)
]
"""One value at least 0 per half-hour slot of the day: power or energy."""
