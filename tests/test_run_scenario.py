"""`fleet-sim run-scenario` against a saved price fixture. No network."""

import json
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

from typer.testing import Result

from fleet_sim.commands.outputs import git_commit
from fleet_sim.experiments.scenario import load_scenario
from fleet_sim.fleet.frames import read_frames
from fleet_sim.models.scenario import RunMetadata

_ROOT = Path(__file__).parents[1]
_PRICES = _ROOT / "tests" / "fixtures" / "agile_import_c_2024-06-15.json"
_DAY = "2024-06-15"


def test_run_scenario_prints_intervals_and_writes_the_files(
    tmp_path: Path,
    cli: Callable[..., Result],
    scenario_file: Callable[..., Path],
    scenario_args: Callable[[Path, Path, Path], list[str]],
) -> None:
    scenario = scenario_file(seed=4)
    output = tmp_path / "out"

    result = cli(
        scenario_args(scenario, output, tmp_path / "cache"),
        opener=lambda _url: _PRICES.read_bytes(),
    )

    assert result.exit_code == 0
    text = result.stdout
    assert "finished in" in result.stderr
    assert f"2 homes, region C, {_DAY} to {_DAY}, 2 replications, diverse" in text
    assert "Peak demand (kW)" in text
    assert "Diverse minus identical" in text
    assert "With batteries minus without" in text
    frames = json.loads((output / "frames.json").read_text(encoding="utf-8"))
    metadata = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    assert frames["schema_version"] == 1
    assert len(frames["frames"]) == 48
    assert metadata["seed"] == 4
    assert metadata["scenario"]["n_homes"] == 2
    diversity = (output / "diversity.svg").read_text(encoding="utf-8")
    assert diversity.lstrip().startswith("<?xml")
    assert "Grid import (kW)" in diversity
    assert "Mean peak difference" in diversity
    assert (output / "penetration.png").read_bytes().startswith(b"\x89PNG")


def test_a_penetration_list_prints_each_level(
    tmp_path: Path,
    cli: Callable[..., Result],
    scenario_file: Callable[..., Path],
    scenario_args: Callable[[Path, Path, Path], list[str]],
) -> None:
    scenario = scenario_file(seed=4, penetration=[0.0, 1.0])

    result = cli(
        scenario_args(scenario, tmp_path / "out", tmp_path / "cache"),
        opener=lambda _url: _PRICES.read_bytes(),
    )

    assert result.exit_code == 0
    text = result.stdout
    assert "Penetration" in text
    assert "0%" in text
    assert "100%" in text


def test_one_replication_is_rejected(
    tmp_path: Path,
    cli: Callable[..., Result],
    scenario_file: Callable[..., Path],
    scenario_args: Callable[[Path, Path, Path], list[str]],
) -> None:
    scenario = scenario_file(seed=4, replications=1)

    result = cli(
        scenario_args(scenario, tmp_path / "out", tmp_path / "cache"),
        opener=lambda _url: _PRICES.read_bytes(),
    )

    assert result.exit_code == 1
    assert "at least 2" in result.stderr


def test_a_saved_run_is_enough_to_repeat_it(
    tmp_path: Path,
    cli: Callable[..., Result],
    scenario_file: Callable[..., Path],
    scenario_args: Callable[[Path, Path, Path], list[str]],
) -> None:
    scenario = scenario_file(seed=4)
    first, second = tmp_path / "first", tmp_path / "second"

    for output in (first, second):
        result = cli(
            scenario_args(scenario, output, tmp_path / "cache"),
            opener=lambda _url: _PRICES.read_bytes(),
        )
        assert result.exit_code == 0

    metadata = RunMetadata.model_validate_json(
        (first / "metadata.json").read_text(encoding="utf-8")
    )
    assert metadata.scenario == load_scenario(scenario)
    assert metadata.package_version == version("fleet-sim")
    assert metadata.git_commit == git_commit()
    assert read_frames(first / "frames.json").metadata == metadata
    assert (first / "metrics.json").read_text(encoding="utf-8") == (
        second / "metrics.json"
    ).read_text(encoding="utf-8")
