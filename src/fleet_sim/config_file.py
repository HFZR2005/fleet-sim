"""Read a TOML file into a Pydantic model.

Every config file the user writes (a home, a scenario, the calibration
settings) is loaded here, so each one fails the same way: a
``ConfigFileError`` naming the file and what is wrong with it.
"""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ValidationError


class ConfigFileError(ValueError):
    """A config file is missing, is not TOML, or does not fit its model."""


def load_toml_model[M: BaseModel](path: Path, model: type[M], label: str) -> M:
    """Read ``path`` and validate it as ``model``.

    ``label`` names the kind of file in error messages, e.g. "scenario".
    """
    if not path.is_file():
        raise ConfigFileError(f"{label} not found: {path}")
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigFileError(f"{label} {path} is not valid TOML: {exc}") from exc
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise ConfigFileError(f"{label} {path} is invalid\n{exc}") from exc
