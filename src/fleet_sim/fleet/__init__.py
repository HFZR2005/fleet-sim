"""Drawing a fleet, and measuring one fleet-day.

``generate.py`` draws homes, households and batteries from a seed;
``homes.py`` copies one home. ``metrics.py`` measures a solved day's peaks
and savings, and ``frames.py`` turns it into frames for the viewer. Nothing
here schedules a battery: that is ``scheduling``.
"""

from fleet_sim.fleet.generate import generate_fleet, with_demand
from fleet_sim.fleet.homes import identical_homes
from fleet_sim.fleet.metrics import fleet_metrics
from fleet_sim.models.fleet import Fleet, FleetDay, GeneratedFleet, Home, SolvedHome
from fleet_sim.models.results import FleetMetrics, FleetRange

__all__ = [
    "Fleet",
    "FleetDay",
    "FleetMetrics",
    "FleetRange",
    "GeneratedFleet",
    "Home",
    "SolvedHome",
    "fleet_metrics",
    "generate_fleet",
    "identical_homes",
    "with_demand",
]
