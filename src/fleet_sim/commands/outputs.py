"""Files every scenario command writes beside its results.

``metadata.json`` records the scenario with the package version and the
commit that ran it, so the run can be repeated from it.
"""

import json
import subprocess
from importlib.metadata import version
from pathlib import Path

from fleet_sim.models.scenario import RunMetadata, Scenario


def run_metadata(scenario: Scenario) -> RunMetadata:
    """The record that lets the run of ``scenario`` be repeated."""
    return RunMetadata(
        scenario=scenario,
        seed=scenario.seed,
        package_version=version("fleet-sim"),
        git_commit=git_commit(),
    )


def git_commit() -> str:
    """The current commit, or ``unknown`` when git cannot say."""
    try:
        output = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"
    return output.strip()


def write_json(path: Path, payload: object) -> None:
    """Write ``payload`` as indented JSON, ending in a newline."""
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
