"""Fetch and cache external data, and nothing more.

Agile tariff prices for a simulation (``agile.py``, behind the
``PriceSource`` protocol in ``source.py``), past Agile rates and the tariff's
definition (``agile_history.py``, ``agile_formula.py``), household demand
(``households.py``, ``demand.py``), and the national series the price curves
are fitted to (NESO demand, Elexon wind, gas and carbon prices). A new data
source is a new module here returning a ``models`` type.
"""

from fleet_sim.data.agile import AgilePriceSource, load_agile_import_prices
from fleet_sim.data.carbon_price import load_carbon_prices
from fleet_sim.data.demand import (
    DemandProfile,
    ElexonProfileClass1,
    FixedDemandProfile,
    elexon_season,
)
from fleet_sim.data.gas_price import load_gas_prices
from fleet_sim.data.households import HouseholdDemandPool, ingest_low_carbon_london
from fleet_sim.data.source import FixturePriceSource, PriceSource

__all__ = [
    "AgilePriceSource",
    "DemandProfile",
    "ElexonProfileClass1",
    "FixedDemandProfile",
    "FixturePriceSource",
    "HouseholdDemandPool",
    "PriceSource",
    "elexon_season",
    "ingest_low_carbon_london",
    "load_agile_import_prices",
    "load_carbon_prices",
    "load_gas_prices",
]
