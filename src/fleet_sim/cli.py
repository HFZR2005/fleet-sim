"""Command line for fleet-sim.

Commands that fetch prices pass ``ctx.obj`` to the price source as its
opener. The installed command leaves it unset and fetches from Octopus;
tests set it with ``CliRunner().invoke(app, args, obj=opener)``.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer

from fleet_sim.commands import run_fleet, run_home, run_saved_scenario
from fleet_sim.data import AgilePriceSource
from fleet_sim.data.fetch import LCL_CACHE_DIR
from fleet_sim.render import show_run_fleet, show_run_home, show_run_scenario
from fleet_sim.render.progress import ConsoleProgress

app = typer.Typer(
    name="fleet-sim",
    help=(
        "Schedule home batteries against half-hourly electricity prices. "
        "run-scenario is the tool; run-home and run-fleet are the first two "
        "steps of the walkthrough in the README."
    ),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)


@contextmanager
def _user_errors() -> Iterator[None]:
    """Show an error the user can act on as one line, and exit with code 1.

    ``ValueError`` covers bad input and bad data, ``ConfigFileError``
    included; ``OSError`` covers missing files and failed downloads. Any
    other exception is a bug and keeps its traceback.
    """
    try:
        yield
    except (ValueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise typer.BadParameter(f"date must be YYYY-MM-DD (got {value})") from exc


def _day_option(flag: str, help_text: str) -> Any:
    """An option that reads one UK civil day written as YYYY-MM-DD."""
    return typer.Option(flag, parser=_parse_date, metavar="YYYY-MM-DD", help=help_text)


# Options shared by more than one command.
_Region = Annotated[str, typer.Option(help="Octopus GSP letter, for example C")]
_HomeConfig = Annotated[Path, typer.Option(help="Home config")]
_AgileCacheDir = Annotated[
    Path | None,
    typer.Option(
        help="Price cache directory (default: .cache/agile)", show_default=False
    ),
]


@app.command("run-home")
def run_home_command(
    ctx: typer.Context,
    day: Annotated[date, _day_option("--date", "UK civil day")],
    region: _Region,
    config: _HomeConfig = Path("home.toml"),
    output: Annotated[Path, typer.Option(help="Figure path without suffix")] = Path(
        "figures/day"
    ),
    cache_dir: _AgileCacheDir = None,
) -> None:
    """Walkthrough step 1: fetch one day of Agile prices and schedule one home."""
    with _user_errors():
        run = run_home(
            day,
            region,
            config_path=config,
            output=output,
            price_source=AgilePriceSource(
                cache_dir=cache_dir,
                opener=ctx.obj,
            ),
        )
    show_run_home(run)


@app.command("run-fleet")
def run_fleet_command(
    ctx: typer.Context,
    n_homes: Annotated[int, typer.Option("--homes", help="Number of identical homes")],
    start: Annotated[date, _day_option("--start", "First UK civil day")],
    end: Annotated[date, _day_option("--end", "Last UK civil day")],
    region: _Region,
    config: _HomeConfig = Path("home.toml"),
    frames: Annotated[Path, typer.Option(help="Frame file")] = Path("frames.json"),
    herding: Annotated[
        Path, typer.Option(help="Herding figure path without suffix")
    ] = Path("figures/herding"),
    peaks: Annotated[
        Path, typer.Option(help="Daily-peak figure path without suffix")
    ] = Path("figures/peaks"),
    cache_dir: _AgileCacheDir = None,
) -> None:
    """Walkthrough step 2: identical homes over a date range, and the herding figures."""
    with _user_errors(), ConsoleProgress() as progress:
        run = run_fleet(
            n_homes=n_homes,
            start=start,
            end=end,
            region=region,
            config_path=config,
            frames_path=frames,
            herding_output=herding,
            peaks_output=peaks,
            price_source=AgilePriceSource(
                cache_dir=cache_dir,
                opener=ctx.obj,
            ),
            progress=progress,
        )
    show_run_fleet(run)


@app.command("run-scenario")
def run_scenario_command(
    ctx: typer.Context,
    scenario: Annotated[Path, typer.Argument(help="Scenario TOML file")],
    households: Annotated[
        Path, typer.Option(help="Low Carbon London demand file")
    ] = LCL_CACHE_DIR / "LCL-FullData.zip",
    output: Annotated[
        Path, typer.Option(help="Directory for frames and figures")
    ] = Path("scenario-out"),
    max_households: Annotated[
        int,
        typer.Option(help="Households to read, in file order"),
    ] = 100,
    cache_dir: Annotated[
        Path | None,
        typer.Option(
            help=(
                "Price cache directory (default: .cache/agile, or for a "
                "\\[market] scenario the price-curve cache, .cache/prices)"
            ),
            show_default=False,
        ),
    ] = None,
    calibration: Annotated[
        Path,
        typer.Option(
            help="Price-curve calibration for a \\[market] scenario: its cache and fuel cost"
        ),
    ] = Path("calibration/price_curves.toml"),
    release: Annotated[
        bool,
        typer.Option("--release", help="Refuse to finish while a stub is active"),
    ] = False,
) -> None:
    """Run a scenario file for its replications and save frames and figures."""
    with _user_errors(), ConsoleProgress() as progress:
        result = run_saved_scenario(
            scenario,
            households_path=households,
            output_dir=output,
            price_source=AgilePriceSource(cache_dir=cache_dir, opener=ctx.obj),
            max_households=max_households,
            price_cache_dir=cache_dir,
            calibration_path=calibration,
            progress=progress,
            release=release,
        )
    show_run_scenario(result)
