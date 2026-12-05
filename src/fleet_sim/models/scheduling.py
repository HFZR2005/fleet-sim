"""What a scheduler returns for one fleet-day."""

from datetime import date

from pydantic import BaseModel, ConfigDict

from fleet_sim.models.fleet import SolvedHome
from fleet_sim.models.market import MarketDay
from fleet_sim.models.prices import PriceSeries


class ScheduledDay(BaseModel):
    """One fleet-day: the prices homes are billed at, and each allocation.

    An allocation is one way of sharing the day's charging across homes,
    named in ``allocations``. Each lists every home in fleet order, so the
    network can evaluate any of them; a home without a battery imports its
    demand in all of them. ``market`` is the equilibrium's detail when the
    prices came from the fleet in the loop, and ``None`` when they were fixed.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    day: date
    prices: PriceSeries
    allocations: dict[str, list[SolvedHome]]
    market: MarketDay | None
