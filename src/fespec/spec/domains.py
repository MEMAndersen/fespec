"""Domains and overlays (see docs/15-domains.md)."""

import math
from abc import ABC
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar, Literal

from fespec.errors import SpecError
from fespec.spec._checks import (
    JsonValue,
    check_direction,
    check_finite,
    check_positive,
    freeze_map,
)
from fespec.spec.names import check_name
from fespec.spec.selectors import Target, check_target

__all__ = ["BeamBars", "Domain", "Overlay", "PlateBars", "SmearedReinforcement"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Domain:
    """Assigns a formulation, material and section to a region.

    Attributes:
        target: Region; a plain string takes its dim from the formulation.
        formulation: Registered formulation name (a consumer `StrEnum` member fits).
        material: Name of a material in the spec.
        section: Name of a section in the spec, or None if the formulation needs none.
        options: Per-domain options, checked against ``Formulation.params``.
    """

    target: Target
    formulation: str
    material: str
    section: str | None = None
    options: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue], hash=False)

    def __post_init__(self) -> None:
        check_target(self.target, what="Domain.target")
        check_name(self.formulation, what="Domain.formulation")
        check_name(self.material, what="Domain.material")
        if self.section is not None:
            check_name(self.section, what="Domain.section")
        object.__setattr__(self, "options", freeze_map(self.options, what="Domain.options"))


@dataclass(frozen=True, slots=True, kw_only=True)
class Overlay(ABC):
    """Base class for additive region data, e.g. smeared reinforcement.

    A plain-string ``target`` takes the dim of the domains whose formulation accepts this
    overlay kind; they must agree.
    """

    kind: ClassVar[str]
    target: Target

    def __post_init__(self) -> None:
        check_target(self.target, what=f"{type(self).__name__}.target")


@dataclass(frozen=True, slots=True, kw_only=True)
class SmearedReinforcement(Overlay):
    """One layer of smeared reinforcement.

    In a plane the bars are given by ``angle``. In a solid they need a ``direction``::

        SmearedReinforcement(target="wall", material="B500", rho=0.01, angle=90.0)
        SmearedReinforcement(target="block", material="B500", rho=0.01, direction=(0, 0, 1))

    Attributes:
        material: Name of the steel material.
        rho: Reinforcement ratio: the area of the bars over the area of concrete that they cross.
        angle: Bar direction in degrees from the global x axis, in the element plane.
        direction: Bar direction as a global vector of any non-zero length, instead of ``angle``;
            stored normalized.
    """

    kind: ClassVar[str] = "smeared_reinforcement"
    material: str
    rho: float
    angle: float = 0.0
    direction: tuple[float, ...] | None = None

    def __post_init__(self) -> None:
        Overlay.__post_init__(self)
        check_name(self.material, what="SmearedReinforcement.material")
        check_positive(self.rho, what="SmearedReinforcement.rho")
        check_finite(self.angle, what="SmearedReinforcement.angle")
        if self.direction is None:
            return
        if self.angle != 0.0:
            msg = "SmearedReinforcement takes an angle or a direction, not both"
            raise SpecError(msg)
        direction = check_direction(self.direction, what="SmearedReinforcement.direction")
        object.__setattr__(self, "direction", direction)

    @property
    def axis(self) -> tuple[float, float, float]:
        """Unit vector along the bars, from ``direction`` or ``angle``."""
        if self.direction is not None:
            x, y, z = self.direction
            return (x, y, z)
        rad = math.radians(self.angle)
        return (math.cos(rad), math.sin(rad), 0.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class BeamBars(Overlay):
    """One row of reinforcement bars along a beam, at one height in its section.

    Example, three bars 60 mm above the bottom of a 0.5 m high section::

        sections = {"3d20": Bar(diameter=0.020, count=3)}
        overlays = {"bottom": BeamBars(target="beam", material="B500", section="3d20", z=-0.19)}

    Attributes:
        material: Name of the steel material.
        section: Name of a `Bar` section; its ``count`` is the number of bars in the row.
        z: Height of the row from the middle of the beam section, along the local ``z`` axis.
        y: Middle of the row along the local ``y`` axis.
        spread: Distance from the first to the last bar of the row, along the local ``y`` axis. Only
            bending about the local ``z`` axis depends on it.
    """

    kind: ClassVar[str] = "beam_bars"
    material: str
    section: str
    z: float
    y: float = 0.0
    spread: float = 0.0

    def __post_init__(self) -> None:
        Overlay.__post_init__(self)
        check_name(self.material, what="BeamBars.material")
        check_name(self.section, what="BeamBars.section")
        check_finite(self.z, what="BeamBars.z")
        check_finite(self.y, what="BeamBars.y")
        check_positive(self.spread, what="BeamBars.spread", allow_zero=True)

    def positions(self, count: int) -> tuple[tuple[float, float], ...]:
        """Local ``(y, z)`` of each of ``count`` bars, evenly spaced over ``spread``."""
        if count == 1:
            return ((self.y, self.z),)
        step = self.spread / (count - 1)
        return tuple((self.y - self.spread / 2 + i * step, self.z) for i in range(count))


@dataclass(frozen=True, slots=True, kw_only=True)
class PlateBars(Overlay):
    """One layer of evenly spaced reinforcement bars in a plate, near its top or bottom.

    Example, bars of 12 mm every 150 mm along global x, 35 mm from the bottom to their middle::

        PlateBars(
            target="slab",
            material="B500",
            diameter=0.012,
            spacing=0.15,
            face="bottom",
            distance=0.035,
        )

    Attributes:
        material: Name of the steel material.
        diameter: Diameter of one bar, positive.
        spacing: Distance between the middles of neighbouring bars, positive.
        face: The face of the plate that ``distance`` is measured from. The top is the side of the
            plate's normal, global z for a plate in the XY plane.
        distance: Distance from that face to the middle of the bars, positive.
        angle: Bar direction in degrees from the global x axis, in the plane of the plate.
    """

    kind: ClassVar[str] = "plate_bars"
    material: str
    diameter: float
    spacing: float
    face: Literal["bottom", "top"]
    distance: float
    angle: float = 0.0

    def __post_init__(self) -> None:
        Overlay.__post_init__(self)
        check_name(self.material, what="PlateBars.material")
        for name in ("diameter", "spacing", "distance"):
            check_positive(getattr(self, name), what=f"PlateBars.{name}")
        if self.diameter > self.spacing:
            msg = f"PlateBars.diameter {self.diameter!r} is larger than spacing {self.spacing!r}"
            raise SpecError(msg)
        if self.face not in ("bottom", "top"):
            msg = f"PlateBars.face must be 'bottom' or 'top', got {self.face!r}"
            raise SpecError(msg)
        check_finite(self.angle, what="PlateBars.angle")

    @property
    def area(self) -> float:
        """Area of the bars per width across them."""
        return math.pi * self.diameter**2 / 4.0 / self.spacing

    def height(self, thickness: float) -> float:
        """Height of the middle of the bars above the middle of a plate of this thickness."""
        above = thickness / 2.0 - self.distance
        return above if self.face == "top" else -above
