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
        raise ConfigFileError(f"{label} {path} is invalid\n{_describe(exc)}") from exc


def _describe(exc: ValidationError) -> str:
    """One line per problem: where in the file, then what is wrong.

    A validator's own ``ValueError`` is shown as its message alone, without
    Pydantic's "Value error, " prefix, input dump and documentation link.
    """
    lines = []
    for error in exc.errors():
        where = ".".join(str(part) for part in error["loc"])
        cause = error.get("ctx", {}).get("error")
        message = error["msg"] if cause is None else str(cause)
        lines.append(f"  {where}: {message}" if where else f"  {message}")
    return "\n".join(lines)
