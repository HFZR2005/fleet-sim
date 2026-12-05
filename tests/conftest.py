"""Shared fixtures."""

import json
import shutil
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from fleet_sim.cli import app
from fleet_sim.data.fetch import Opener
from fleet_sim.data.households import HouseholdDemandPool
from fleet_sim.data.source import FixturePriceSource
from fleet_sim.models.prices import PriceSeries, london_day_bounds_utc

_FIXTURES = Path(__file__).parent / "fixtures"
_PRICE_INPUTS = _FIXTURES / "price_inputs_2024-06-15"
_DAY = date(2024, 6, 15)

# A scenario's top-level keys, before a test replaces any of them.
_SCENARIO = {
    "n_homes": 2,
    "penetration": 0.0,
    "mode": "diverse",
    "scheduling": "independent",
    "region": "C",
    "start": _DAY,
    "end": _DAY,
    "seed": 5,
    "replications": 2,
}


@pytest.fixture
def price_cache(tmp_path: Path) -> Path:
    """A price-curve cache holding 15 June 2024, region C, and nothing else.

    Agile rates and gas prices cover 15 and 16 June; residual load only the
    15th. Elexon wind is cached a month at a time, so the other months of
    2024 are empty files rather than downloads.
    """
    cache = tmp_path / "prices"
    shutil.copytree(_PRICE_INPUTS, cache)
    for month in range(1, 13):
        path = cache / f"elexon_wind_2024-{month:02d}.json"
        if not path.exists():
            path.write_text("[]", encoding="utf-8")
    return cache


@pytest.fixture
def cli() -> Callable[..., Result]:
    """Run ``fleet-sim`` with ``args``, fetching prices through ``opener``.

    An unexpected exception is raised rather than reported as exit code 1,
    so a crash fails the test with its traceback.
    """

    def run(args: list[str], opener: Opener | None = None) -> Result:
        return CliRunner().invoke(app, args, obj=opener, catch_exceptions=False)

    return run


@pytest.fixture
def households_csv() -> Path:
    """Two Low Carbon London households' days, as the ingest writes them."""
    return _FIXTURES / "lcl_household_days.csv"


@pytest.fixture
def pool(households_csv: Path) -> HouseholdDemandPool:
    return HouseholdDemandPool.read(households_csv)


@pytest.fixture
def day_prices() -> Callable[[list[float]], FixturePriceSource]:
    """A price source holding one day, 15 June 2024 in region C.

    Call it with the 48 prices in p/kWh.
    """

    def source(price_p_per_kwh: list[float]) -> FixturePriceSource:
        start, _end = london_day_bounds_utc(_DAY)
        return FixturePriceSource(
            PriceSeries(
                region="C",
                day=_DAY,
                timestamps_utc=[start + timedelta(minutes=30) * i for i in range(48)],
                price_p_per_kwh=price_p_per_kwh,
            )
        )

    return source


@pytest.fixture
def scenario_file(tmp_path: Path) -> Callable[..., Path]:
    """Write a scenario file and return its path.

    It is two homes, independently scheduled, on 15 June 2024, with seed 5
    and two replications. Keyword arguments replace those keys or add others;
    ``network`` is the ``[network]`` table, if any. The battery catalogue is
    ``fixtures/battery.toml``.
    """

    def write(network: dict[str, object] | None = None, **keys: object) -> Path:
        lines = [f"{key} = {_toml(value)}" for key, value in (_SCENARIO | keys).items()]
        if network is not None:
            lines += ["", "[network]"]
            lines += [f"{key} = {_toml(value)}" for key, value in network.items()]
        battery = (_FIXTURES / "battery.toml").read_text(encoding="utf-8")
        path = tmp_path / "scenario.toml"
        path.write_text("\n".join(lines) + "\n\n" + battery, encoding="utf-8")
        return path

    return write


def _toml(value: object) -> str:
    """A string, bool, number, date or list of them as a TOML value."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml(item) for item in value) + "]"
    return str(value)


@pytest.fixture
def scenario_args(households_csv: Path) -> Callable[[Path, Path, Path], list[str]]:
    """``run-scenario`` arguments for a scenario, an output and a cache directory.

    The households are the two in the fixture file.
    """

    def args(scenario: Path, output: Path, cache: Path) -> list[str]:
        return [
            "run-scenario",
            str(scenario),
            "--households",
            str(households_csv),
            "--output",
            str(output),
            "--max-households",
            "2",
            "--cache-dir",
            str(cache),
        ]

    return args
