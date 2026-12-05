"""One home, one day: prices, both strategies, and the day figure."""

from datetime import date
from pathlib import Path

from fleet_sim.config_file import load_toml_model
from fleet_sim.data.demand import DemandProfile, FixedDemandProfile
from fleet_sim.data.source import PriceSource
from fleet_sim.models.constraints import HOURS_PER_SLOT
from fleet_sim.models.home import HomeDay
from fleet_sim.models.results import HomeRun
from fleet_sim.models.scenario import RunHomeConfig
from fleet_sim.optimise.home import optimise_home
from fleet_sim.optimise.rule import compare_cheapest_slots
from fleet_sim.viz.day import plot_day
from fleet_sim.viz.save import save_figure


def load_run_home_config(path: Path) -> RunHomeConfig:
    """Read the home config."""
    return load_toml_model(path, RunHomeConfig, "home config")


def run_home(
    day: date,
    region: str,
    *,
    config_path: Path,
    output: Path,
    price_source: PriceSource,
    demand_profile: DemandProfile | None = None,
) -> HomeRun:
    """Load ``day`` in ``region``, compare both strategies, and save the figure.

    Prices come from ``price_source``. Demand comes from ``demand_profile``,
    or from the config's kW list wrapped as a profile. The figure is the
    optimal schedule. ``grid_import_without_battery_kw`` is that demand, not
    a value derived while drawing.
    """
    config = load_run_home_config(config_path)
    prices = price_source.load(day, region)
    profile = (
        FixedDemandProfile(config.demand_kw)
        if demand_profile is None
        else demand_profile
    )
    demand_kw = [
        slot_kwh / HOURS_PER_SLOT for slot_kwh in profile.demand(day).demand_kwh
    ]
    home = HomeDay(
        home_id=config.home_id,
        region=region,
        transformer_id=config.transformer_id,
        battery=config.battery,
        demand_kw=demand_kw,
        price_p_per_kwh=prices.price_p_per_kwh,
    )
    report = compare_cheapest_slots(home, config.n)
    schedule = optimise_home(home)
    figure = plot_day(
        schedule,
        price_p_per_kwh=prices.price_p_per_kwh,
        grid_import_without_battery_kw=demand_kw,
    )
    save_figure(figure, output)
    return HomeRun(report=report, n=config.n, figure=output)
