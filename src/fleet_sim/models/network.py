"""The network a scenario names, the flow on it, and how far a limit was exceeded.

``NetworkSettings`` is the ``[network]`` section of a scenario. ``NetworkSpec``
is the tree a run builds. ``HomeProfile`` is the only view of a home that
evaluation receives. ``NodeFeedback`` is the flow that comes back, and the
overload types reduce that flow to how far a transformer sat over its limit.
"""

from datetime import date
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    field_validator,
    model_validator,
)

from fleet_sim.models.constraints import Count, Efficiency, NonEmptyStr


class Location(BaseModel):
    """A point, in degrees, for a later map."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


class NetworkNode(BaseModel):
    """One node in the tree.

    ``parent_id`` is ``None`` only for the root. ``limit_kw`` is ``None``
    when the node is unconstrained. ``location`` is ``None`` until a later
    issue places the node.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    node_id: NonEmptyStr
    parent_id: str | None = None
    limit_kw: PositiveFloat | None = None
    location: Location | None = None


class NetworkSpec(BaseModel):
    """A tree of nodes, and which transformer each home sits under."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    nodes: list[NetworkNode]
    home_transformer: dict[str, str]

    @model_validator(mode="after")
    def the_nodes_form_a_tree(self) -> Self:
        if len(self.nodes) == 0:
            raise ValueError("nodes must contain at least the root")
        ids = [node.node_id for node in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("node_id values must be unique")
        known = set(ids)
        roots = [node for node in self.nodes if node.parent_id is None]
        if len(roots) != 1:
            raise ValueError(f"the tree must have one root (got {len(roots)})")
        by_id = {node.node_id: node for node in self.nodes}
        for node in self.nodes:
            parent = node.parent_id
            if parent is None:
                continue
            if parent not in known:
                raise ValueError(
                    f"node {node.node_id} names an unknown parent {parent}"
                )
            seen = {node.node_id}
            while parent is not None:
                if parent in seen:
                    raise ValueError(f"node {node.node_id} is in a cycle")
                seen.add(parent)
                parent = by_id[parent].parent_id
        for home_id, transformer_id in self.home_transformer.items():
            if home_id == "":
                raise ValueError("home_id must not be empty")
            if transformer_id not in known:
                raise ValueError(
                    f"home {home_id} names an unknown transformer {transformer_id}"
                )
            if by_id[transformer_id].parent_id is None:
                raise ValueError(f"home {home_id} is placed on the root")
        return self


class NetworkSettings(BaseModel):
    """The ``[network]`` section of a scenario.

    See ``docs/assumptions.md``, Transformer sizing and Clustered ownership.
    ``rho`` is one value, or a list that a ``[market]`` scenario sweeps.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    n_transformers: Count
    limit_kw: PositiveFloat | None = None
    rho: float | list[float] = 0.0
    admd_kw: PositiveFloat = 1.0
    headroom: PositiveFloat = 1.0
    power_factor: Efficiency = 1.0
    ratings_kva: Annotated[list[PositiveFloat], Field(min_length=1)] = Field(
        default_factory=lambda: [25.0, 50.0, 100.0]
    )
    lat_min: float = 51.3
    lat_max: float = 51.7
    lon_min: float = -0.3
    lon_max: float = 0.1

    @field_validator("rho")
    @classmethod
    def rho_is_a_fraction(cls, value: float | list[float]) -> float | list[float]:
        levels = value if isinstance(value, list) else [value]
        if len(levels) == 0:
            raise ValueError("rho must contain at least one value")
        for level in levels:
            if not 0 <= level <= 1:
                raise ValueError(f"rho must be in [0, 1] (got {level})")
        return value

    @model_validator(mode="after")
    def the_box_is_ordered(self) -> Self:
        if self.lat_min >= self.lat_max:
            raise ValueError(
                f"lat_min {self.lat_min} must be below lat_max {self.lat_max}"
            )
        if self.lon_min >= self.lon_max:
            raise ValueError(
                f"lon_min {self.lon_min} must be below lon_max {self.lon_max}"
            )
        return self

    def rho_levels(self) -> list[float]:
        """Every ρ this section names, as a list."""
        if isinstance(self.rho, list):
            return list(self.rho)
        return [self.rho]


class HomeProfile(BaseModel):
    """Grid import of one solved home, in kW, one value per slot."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    home_id: str
    grid_import_kw: Annotated[list[NonNegativeFloat], Field(min_length=1)]


class NodeFeedback(BaseModel):
    """Flow through one network node over the day.

    ``limit_kw`` is ``None`` when the node is unconstrained. ``overload_kw``
    is how far ``flow_kw`` sits above that limit, and it is zero when there
    is no limit.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    node_id: str
    flow_kw: list[float]
    limit_kw: float | None
    overload_kw: list[float]


class TransformerOverload(BaseModel):
    """One transformer on one day."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    node_id: str
    peak_utilisation: float
    overload_energy_kwh: float
    overloaded_slots: int


class DayOverload(BaseModel):
    """Every transformer on one civil day, plus the hidden-overload share.

    The hidden-overload share is the fraction of slots where the fleet total
    is inside the sum of the limits but at least one transformer is over its
    own. ``slot_overload_counts`` has one entry per slot: the number of
    transformers overloaded in that slot. It is used to find the hour of day
    overloads occur most.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    day: date
    transformers: list[TransformerOverload]
    hidden_overload_share: float
    slot_overload_counts: list[int]


class ReplicationOverload(BaseModel):
    """The day's overloads, reduced to one replication.

    ``overload_hour`` is the hour of day in which overloaded slots occur
    most. It is ``None`` when no slot is overloaded.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    transformers_overloaded_share: float = Field(title="Transformers overloaded")
    mean_peak_utilisation: float = Field(title="Mean peak utilisation")
    worst_peak_utilisation: float = Field(title="Worst peak utilisation")
    total_overload_energy_kwh: float = Field(title="Total overload energy (kWh)")
    overload_hour: int | None
    hidden_overload_share: float = Field(title="Hidden overload share")


OVERLOAD_METRICS = (
    "transformers_overloaded_share",
    "mean_peak_utilisation",
    "worst_peak_utilisation",
    "total_overload_energy_kwh",
    "hidden_overload_share",
)
"""The fields of ``ReplicationOverload`` reported as intervals; the overload hour is not."""
