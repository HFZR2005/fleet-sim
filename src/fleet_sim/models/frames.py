"""One record per half-hour, the view every later chart reads.

``demand_kw`` sits beside ``import_kw`` so a chart can draw the
without-battery import from the file alone. ``import_kw`` is the scheduled
grid import.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, NonNegativeFloat

from fleet_sim.models.constraints import Fraction
from fleet_sim.models.scenario import RunMetadata

HomeMode = Literal["charging", "discharging", "idle"]


class HomeFrame(BaseModel):
    """One home in one slot."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    home_id: str
    transformer_id: str | None
    soc: Fraction
    mode: HomeMode
    import_kw: NonNegativeFloat
    demand_kw: NonNegativeFloat


class NodeFrame(BaseModel):
    """One network node in one slot."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    node_id: str
    flow_kw: float
    limit_kw: float | None
    overload_kw: float


class Frame(BaseModel):
    """One half-hour: the price, each home, and each node's flow."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    slot_start: datetime
    price_p_per_kwh: float
    homes: list[HomeFrame]
    nodes: list[NodeFrame]


class FrameLog(BaseModel):
    """The JSON file a run writes. ``schema_version`` is 1.

    ``metadata`` is set when the frames come from a scenario run. It is the
    same record written beside the other outputs.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    frames: list[Frame]
    metadata: RunMetadata | None = None
