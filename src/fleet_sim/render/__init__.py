"""Rich console views of each command's result. Reads results; computes nothing."""

from fleet_sim.render.run_fleet import run_fleet_view, show_run_fleet
from fleet_sim.render.run_home import run_home_view, show_run_home
from fleet_sim.render.run_scenario import run_scenario_view, show_run_scenario

__all__ = [
    "run_fleet_view",
    "run_home_view",
    "run_scenario_view",
    "show_run_fleet",
    "show_run_home",
    "show_run_scenario",
]
