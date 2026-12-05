"""Every config file fails the same way: a ConfigFileError naming the file."""

from pathlib import Path

import pytest
from pydantic import BaseModel

from fleet_sim.config_file import ConfigFileError, load_toml_model


class _Home(BaseModel):
    capacity_kwh: float


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (None, "home config not found"),
        ("capacity_kwh = ", "is not valid TOML"),
        ('capacity_kwh = "big"', "is invalid"),
    ],
)
def test_a_bad_config_file_names_the_file_and_the_fault(
    tmp_path: Path, text: str | None, message: str
) -> None:
    path = tmp_path / "home.toml"
    if text is not None:
        path.write_text(text, encoding="utf-8")

    with pytest.raises(ConfigFileError, match=message) as error:
        load_toml_model(path, _Home, "home config")

    assert str(path) in str(error.value)
