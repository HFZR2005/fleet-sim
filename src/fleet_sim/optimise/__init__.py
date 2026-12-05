"""One home's schedule: the LP/MILP (``home.py``) and a rule baseline (``rule.py``).

A home minimises its bill at given prices within its battery's limits. See
``docs/formulation.md``. The schedulers in ``scheduling`` call this.
"""

from fleet_sim.optimise.home import optimise_home
from fleet_sim.optimise.rule import charge_cheapest_slots, compare_cheapest_slots

__all__ = ["charge_cheapest_slots", "compare_cheapest_slots", "optimise_home"]
