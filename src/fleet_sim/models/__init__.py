"""Pydantic types shared by every other package: the project's vocabulary.

Homes, batteries and schedules (``home.py``, ``fleet.py``), prices
(``prices.py``), the network (``network.py``), the market (``market.py``),
what a scheduler returns (``scheduling.py``), scenarios (``scenario.py``),
intervals (``statistics.py``), what each experiment returns (``results.py``)
and what each command returns and writes (``runs.py``). Shared bounded field
types are in ``constraints.py``. This package imports nothing else from ``fleet_sim``.
"""

from fleet_sim.models.demand import DemandFallback, DemandSeries, HouseholdLoad
from fleet_sim.models.frames import Frame, FrameLog, HomeFrame, NodeFrame
from fleet_sim.models.home import BatterySpec, HomeDay, Schedule
from fleet_sim.models.network import NetworkSettings
from fleet_sim.models.prices import ClockChangeDayError, PriceSeries
from fleet_sim.models.results import ComparisonReport
from fleet_sim.models.runs import ScenarioRun
from fleet_sim.models.scenario import RunMetadata, Scenario

__all__ = [
    "BatterySpec",
    "ClockChangeDayError",
    "ComparisonReport",
    "DemandFallback",
    "DemandSeries",
    "Frame",
    "FrameLog",
    "HomeDay",
    "HomeFrame",
    "HouseholdLoad",
    "NetworkSettings",
    "NodeFrame",
    "PriceSeries",
    "RunMetadata",
    "Scenario",
    "ScenarioRun",
    "Schedule",
]
