"""Domains and overlays (see docs/15-domains.md)."""

import math
from abc import ABC
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import ClassVar, Literal

from fespec.errors import SpecError
from fespec.spec._checks import (
    JsonValue,
    check_direction,
    check_finite,
    check_positive,
    check_vector,
    freeze_map,
    is_a,
)
from fespec.spec.names import check_name
from fespec.spec.placement import PLACEMENTS, Placement
from fespec.spec.selectors import Target, check_target

__all__ = ["BeamBars", "Domain", "Overlay", "PlateBars", "SmearedReinforcement", "Taper"]


@dataclass(frozen=True, slots=True)
class Taper:
    """A section that changes linearly along a domain, between points of the model.

    Example, a beam that gets lower from the support to 2 m from it::

        Taper((((0.0, 0.0), "support"), ((2.0, 0.0), "middle")))

    Every dimension varies linearly between two points, ``offset`` too. It is constant across the
    line between them, and before the first and after the last point. With more points the section
    is that of the nearest place on the line through them.

    Attributes:
        stations: Two or more ``(point, section name)``, in order along the line. 2D points get
            ``z = 0``. The sections are of one kind.
    """

    stations: Sequence[tuple[Sequence[float], str]]

    def __post_init__(self) -> None:
        if not is_a(self.stations, (tuple, list)) or len(self.stations) < 2:
            msg = f"Taper needs two or more (point, section) stations, got {self.stations!r}"
            raise SpecError(msg)
        stations: list[tuple[tuple[float, float, float], str]] = []
        for i, station in enumerate(self.stations):
            if not is_a(station, (tuple, list)) or len(station) != 2:
                msg = f"Taper.stations[{i}] must be (point, section name), got {station!r}"
                raise SpecError(msg)
            point = check_vector(station[0], what=f"Taper.stations[{i}]")
            stations.append((point, check_name(station[1], what=f"Taper.stations[{i}]")))
        if any(a[0] == b[0] for a, b in pairwise(stations)):
            msg = "Taper has two stations at the same point; use two domains for a sudden step"
            raise SpecError(msg)
        object.__setattr__(self, "stations", tuple(stations))

    @property
    def sections(self) -> tuple[str, ...]:
        """The names of the sections, in order."""
        return tuple(name for _, name in self.stations)

    def locate(self, point: Sequence[float]) -> tuple[int, float]:
        """The stretch between two stations nearest to a point, and the part along it."""
        x = check_vector(tuple(point), what="point")
        best = (math.inf, 0, 0.0)
        for i, ((a, _), (b, _)) in enumerate(pairwise(self.stations)):
            d = [q - p for p, q in zip(a, b, strict=True)]
            t = sum((q - p) * e for p, q, e in zip(a, x, d, strict=True)) / sum(e * e for e in d)
            t = min(max(t, 0.0), 1.0)
            distance = math.dist(x, [p + t * e for p, e in zip(a, d, strict=True)])
            if distance < best[0] - 1e-12 * math.hypot(*d):
                best = (distance, i, t)
        return best[1], best[2]


@dataclass(frozen=True, slots=True, kw_only=True)
class Domain:
    """Assigns a formulation, material and section to a region.

    Attributes:
        target: Region; a plain string takes its dim from the formulation.
        formulation: Registered formulation name (a consumer `StrEnum` member fits).
        material: Name of a material in the spec.
        section: Name of a section in the spec, a `Taper` between several, or None if the
            formulation needs none.
        options: Per-domain options, checked against ``Formulation.params``.
    """

    target: Target
    formulation: str
    material: str
    section: str | Taper | None = None
    options: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue], hash=False)

    def __post_init__(self) -> None:
        check_target(self.target, what="Domain.target")
        check_name(self.formulation, what="Domain.formulation")
        check_name(self.material, what="Domain.material")
        if self.section is not None and not isinstance(self.section, Taper):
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
    """Reinforcement bars along a beam, placed in its section by a rule.

    Example, four bars 50 mm above the bottom, the outer ones 50 mm from the sides::

        sections = {"4d20": Bar(diameter=0.020, count=4)}
        overlays = {
            "bottom": BeamBars(
                target="beam",
                material="B500",
                section="4d20",
                place=Row(face="bottom", distance=0.05, side=0.05),
            )
        }

    Attributes:
        material: Name of the steel material.
        section: Name of a `Bar` section; its ``count`` is the number of bars.
        place: Where the bars are: `Row`, `Around`, `Between` or `At`.
    """

    kind: ClassVar[str] = "beam_bars"
    material: str
    section: str
    place: Placement

    def __post_init__(self) -> None:
        Overlay.__post_init__(self)
        check_name(self.material, what="BeamBars.material")
        check_name(self.section, what="BeamBars.section")
        if not is_a(self.place, tuple(PLACEMENTS.values())):
            msg = f"BeamBars.place must be Row, Around, Between or At, got {self.place!r}"
            raise SpecError(msg)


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
