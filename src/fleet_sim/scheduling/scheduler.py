"""The interface every way of scheduling a fleet-day implements.

A scheduler decides when each battery charges and discharges on one day,
and at what prices. ``IndependentScheduler`` solves each home alone at fixed
prices. ``MarketScheduler`` lets the fleet's own load set the price and
returns two allocations of the equilibrium. A new strategy, such as a
coordinator that respects transformer limits, is a new class with this one
method; the experiments take any ``Scheduler``.
"""

from datetime import date
from typing import Protocol

from fleet_sim.models.fleet import Fleet
from fleet_sim.models.scheduling import ScheduledDay


class Scheduler(Protocol):
    """Schedules a fleet's batteries for one UK civil day."""

    def schedule(self, fleet: Fleet, day: date) -> ScheduledDay:
        """Return the day's prices and every allocation it produces."""
        ...
