"""A scenario file is enough to repeat a run. Tests never touch the network."""

import tomllib
from datetime import date, timedelta
from pathlib import Path

import pytest

from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import FixturePriceSource
from fleet_sim.experiments.scenario import load_scenario
from fleet_sim.fleet.generate import generate_fleet
from fleet_sim.models.market import MarketSettings
from fleet_sim.models.prices import PriceSeries, london_day_bounds_utc
from fleet_sim.models.scenario import (
    BatteryDistribution,
    BatteryProductSpec,
    Scenario,
)

_ROOT = Path(__file__).parents[1]
_FIXTURE = _ROOT / "tests" / "fixtures" / "lcl_household_days.csv"
_DAY = date(2024, 6, 15)


def _prices() -> FixturePriceSource:
    start, _end = london_day_bounds_utc(_DAY)
    series = PriceSeries(
        region="C",
        day=_DAY,
        timestamps_utc=[start + timedelta(minutes=30) * index for index in range(48)],
        price_p_per_kwh=[10.0] * 48,
    )
    return FixturePriceSource(series)


def _scenario_text() -> str:
    battery = (_ROOT / "scenarios" / "diverse.toml").read_text(encoding="utf-8")
    battery = battery.split("[battery]", 1)[1]
    return (
        "n_homes = 2\n"
        "penetration = 0.0\n"
        'mode = "diverse"\n'
        'scheduling = "independent"\n'
        'region = "C"\n'
        f"start = {_DAY.isoformat()}\n"
        f"end = {_DAY.isoformat()}\n"
        "seed = 3\n"
        "replications = 1\n"
        "[battery]"
        f"{battery}"
    )


def test_example_scenarios_load() -> None:
    identical = load_scenario(_ROOT / "scenarios" / "identical.toml")
    diverse = load_scenario(_ROOT / "scenarios" / "diverse.toml")
    sweep = load_scenario(_ROOT / "scenarios" / "penetration-sweep.toml")
    market = load_scenario(_ROOT / "scenarios" / "market-sweep.toml")

    assert identical.mode == "identical"
    assert identical.penetration == 1.0
    assert diverse.mode == "diverse"
    assert diverse.n_homes == 8
    assert diverse.seed == 1
    assert sweep.penetration_levels() == [0.0, 0.1, 0.25, 0.5, 0.75, 1.0]
    assert market.market is not None and market.network is not None
    assert market.market.national_battery_levels() == [0, 5e5, 1e6, 2e6, 4e6]
    assert market.network.rho_levels() == [0.0, 0.8]
    assert market.penetration_levels() == [0.1, 0.25, 0.5, 1.0]
    assert load_scenario(_ROOT / "scenarios" / "market.toml").market is not None


def test_a_scenario_rejects_a_bad_field(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text(
        _scenario_text().replace("penetration = 0.0", "penetration = 1.5"),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="invalid"):
        load_scenario(path)

    backwards = _scenario_text().replace(
        f"end = {_DAY.isoformat()}", "end = 2024-06-14"
    )
    path.write_text(backwards, encoding="utf-8")
    with pytest.raises(ValueError, match="before start"):
        load_scenario(path)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("national_batteries", -1, "national_batteries must be at least 0"),
        ("national_batteries", [0, -5], "national_batteries must be at least 0"),
        ("price_model", "fuel_adjusted/", "price_model must be target/family"),
        ("price_model", "exponential", "price_model must be target/family"),
        ("robustness_models", ["cubic"], "robustness_models must be target/family"),
        (
            "robustness_models",
            ["fuel_adjusted/exponential"],
            "robustness_models must not include price_model",
        ),
        ("segments", 0, r"segments\s+Input should be greater than 0"),
        (
            "equilibrium_tolerance_p",
            -0.1,
            r"equilibrium_tolerance_p\s+Input should be greater than or equal to 0",
        ),
        ("curve_range_gw", [42.0, -0.5], "curve_range_gw must have low < high"),
    ],
)
def test_a_market_section_rejects_a_bad_value(
    field: str, value: object, message: str
) -> None:
    section: dict[str, object] = {
        "national_batteries": [0, 1_000_000],
        "equilibrium_tolerance_p": 1.0,
        field: value,
    }

    with pytest.raises(ValueError, match=message):
        MarketSettings.model_validate(section)


@pytest.mark.parametrize(
    ("example", "section", "change", "message"),
    [
        ("market.toml", "network", None, "also needs a \\[network\\] section"),
        ("network.toml", "network", {"rho": [0.0, 0.8]}, "takes one rho"),
        ("market.toml", "market", None, "needs a \\[market\\] section"),
        ("market.toml", "scheduling", "independent", 'needs scheduling = "market"'),
    ],
)
def test_a_scenario_rejects_sections_that_do_not_fit(
    example: str, section: str, change: dict[str, object] | str | None, message: str
) -> None:
    # Only a [market] scenario sweeps rho, and it needs a network to price.
    # [market] is there exactly when the batteries are scheduled by the market.
    raw = tomllib.loads((_ROOT / "scenarios" / example).read_text(encoding="utf-8"))
    if change is None:
        del raw[section]
    elif isinstance(change, str):
        raw[section] = change
    else:
        raw[section] |= change

    with pytest.raises(ValueError, match=message):
        Scenario.model_validate(raw)


@pytest.mark.parametrize("value", ['"many"', "true", "2.0", "0"])
def test_a_count_must_be_a_whole_number_of_at_least_one(
    tmp_path: Path, value: str
) -> None:
    # These once raised TypeError, which escaped validation as a crash.
    path = tmp_path / "scenario.toml"
    path.write_text(
        _scenario_text().replace("replications = 1", f"replications = {value}"),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="replications"):
        load_scenario(path)


def test_the_drawn_battery_comes_from_the_scenario_distribution() -> None:
    scenario = load_scenario(_ROOT / "scenarios" / "diverse.toml")
    only_small = scenario.battery.model_copy(
        update={
            "products": [
                BatteryProductSpec(capacity_kwh=5.0, power_kw=[3.6], weight=1.0)
            ]
        }
    )
    assert isinstance(only_small, BatteryDistribution)
    fleet = generate_fleet(
        HouseholdDemandPool.read(_FIXTURE),
        _DAY,
        2,
        3,
        1.0,
        distribution=only_small,
    )

    for home in fleet.fleet.homes:
        assert home.battery is not None
        assert home.battery.capacity_kwh == 5.0
        assert home.battery.max_charge_kw == 3.6
        assert home.battery.max_discharge_kw == 3.6
