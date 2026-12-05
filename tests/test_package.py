import importlib

import pytest


@pytest.mark.parametrize(
    "name",
    [
        "data",
        "models",
        "optimise",
        "fleet",
        "network",
        "prices",
        "scheduling",
        "experiments",
        "viz",
    ],
)
def test_each_package_imports(name: str) -> None:
    module = importlib.import_module(f"fleet_sim.{name}")

    assert module.__name__ == f"fleet_sim.{name}"
