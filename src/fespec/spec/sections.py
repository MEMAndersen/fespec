"""Section types (see docs/14-sections.md)."""

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar, NamedTuple, override

from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_positive, check_vector, is_a

__all__ = [
    "Bar",
    "BeamSection",
    "IBeam",
    "Plate",
    "RectangularBeam",
    "Section",
    "SectionPart",
    "Thickness",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Section(ABC):
    """Base class for section types. Subclasses set ``kind`` and register."""

    kind: ClassVar[str]

    @property
    def volume(self) -> float | None:
        """Volume per area of a surface or per length of a line, for self weight.

        None if the section does not say. Subclasses override this.
        """
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Thickness(Section):
    """Out-of-plane thickness of a disc.

    Attributes:
        t: Thickness, positive.
    """

    kind: ClassVar[str] = "thickness"
    t: float

    def __post_init__(self) -> None:
        check_positive(self.t, what="Thickness.t")

    @property
    @override
    def volume(self) -> float:
        """The thickness."""
        return self.t


@dataclass(frozen=True, slots=True, kw_only=True)
class Plate(Section):
    """Plate section. ``t`` is optional when the material gives yield moments directly.

    Attributes:
        t: Thickness, positive, or None.
        offset: Mid-surface offset from the mesh surface along its normal.
    """

    kind: ClassVar[str] = "plate"
    t: float | None = None
    offset: float = 0.0

    def __post_init__(self) -> None:
        if self.t is not None:
            check_positive(self.t, what="Plate.t")
        check_finite(self.offset, what="Plate.offset")

    @property
    @override
    def volume(self) -> float | None:
        """The thickness, if it is given."""
        return self.t


@dataclass(frozen=True, slots=True, kw_only=True)
class Bar(Section):
    """Cross-section of a truss member or embedded bar: ``count`` equal bars.

    Give ``diameter`` for round bars, or ``area`` (and ``perimeter``) for another shape. Both are
    per bar; `total_area` and `total_perimeter` are for all of them.

    Example::

        Bar(diameter=0.020, count=3)
        Bar(area=314e-6, perimeter=0.063)

    Attributes:
        diameter: Diameter of one round bar, positive.
        count: Number of bars, e.g. side by side through the thickness of a disc.
        area: Cross-section area of one bar, positive; instead of ``diameter``.
        perimeter: Perimeter of one bar, positive, with ``area``. Only bond needs it.
    """

    kind: ClassVar[str] = "bar"
    diameter: float | None = None
    count: int = 1
    area: float | None = None
    perimeter: float | None = None

    def __post_init__(self) -> None:
        if (self.diameter is None) == (self.area is None):
            msg = "Bar needs either diameter or area"
            raise SpecError(msg)
        if self.perimeter is not None and self.area is None:
            msg = "Bar.perimeter goes with area; a diameter already gives it"
            raise SpecError(msg)
        for name in ("diameter", "area", "perimeter"):
            value: float | None = getattr(self, name)
            if value is not None:
                check_positive(value, what=f"Bar.{name}")
        if isinstance(self.count, bool) or not is_a(self.count, int) or self.count < 1:
            msg = f"Bar.count must be an integer >= 1, got {self.count!r}"
            raise SpecError(msg)

    @property
    def total_area(self) -> float:
        """Cross-section area of all bars."""
        if self.diameter is not None:
            return self.count * math.pi * self.diameter**2 / 4.0
        assert self.area is not None  # noqa: S101 - one of the two is set
        return self.count * self.area

    @property
    @override
    def volume(self) -> float:
        """Cross-section area of all bars."""
        return self.total_area

    @property
    def total_perimeter(self) -> float | None:
        """Perimeter of all bars, or None when only an area is given."""
        if self.diameter is not None:
            return self.count * math.pi * self.diameter
        return None if self.perimeter is None else self.count * self.perimeter


class SectionPart(NamedTuple):
    """A rectangle of a beam section, with its sides along the local ``y`` and ``z`` axes.

    Attributes:
        width: Size along ``y``.
        height: Size along ``z``.
        y: Centre along ``y``, from the middle of the section.
        z: Centre along ``z``, from the middle of the section.
    """

    width: float
    height: float
    y: float
    z: float


@dataclass(frozen=True, slots=True, kw_only=True)
class BeamSection(Section):
    """Base class for cross-sections of beams.

    The local ``x`` axis runs along the beam, ``z`` along the height of the section and ``y`` along
    its width (`fespec.beams.beam_axes`). The beam line lies at the middle of the height and the
    width, unless ``offset`` moves the section.

    Attributes:
        up: Global direction that the local ``z`` axis points to, less its part along the beam. None
            takes the default of `fespec.beams.beam_axes`.
        offset: Distance from the beam line to the middle of the height, along ``z``.
    """

    up: tuple[float, float, float] | None = None
    offset: float = 0.0

    def __post_init__(self) -> None:
        name = type(self).__name__
        if self.up is not None:
            up = check_vector(self.up, what=f"{name}.up")
            if not any(up):
                msg = f"{name}.up must not be zero"
                raise SpecError(msg)
            object.__setattr__(self, "up", up)
        check_finite(self.offset, what=f"{name}.offset")

    @property
    @abstractmethod
    def parts(self) -> tuple[SectionPart, ...]:
        """The rectangles that the section consists of. They do not overlap."""

    @property
    def area(self) -> float:
        """Area of the gross section."""
        return sum(p.width * p.height for p in self.parts)

    @property
    @override
    def volume(self) -> float:
        """Area of the gross section."""
        return self.area

    def contains(self, y: float, z: float) -> bool:
        """Whether a point is in the section or on its boundary; ``z`` from the middle."""
        return any(
            abs(y - p.y) <= p.width / 2 * _EDGE and abs(z - p.z) <= p.height / 2 * _EDGE
            for p in self.parts
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RectangularBeam(BeamSection):
    """A solid rectangle.

    Example::

        RectangularBeam(width=0.3, height=0.5)

    Attributes:
        width: Size along the local ``y`` axis.
        height: Size along the local ``z`` axis.
    """

    kind: ClassVar[str] = "rectangular_beam"
    width: float
    height: float

    def __post_init__(self) -> None:
        BeamSection.__post_init__(self)
        check_positive(self.width, what="RectangularBeam.width")
        check_positive(self.height, what="RectangularBeam.height")

    @property
    @override
    def parts(self) -> tuple[SectionPart, ...]:
        """The rectangle."""
        return (SectionPart(self.width, self.height, 0.0, 0.0),)


@dataclass(frozen=True, slots=True, kw_only=True)
class IBeam(BeamSection):
    """An I-shaped section with two equal flanges. The fillets are left out.

    Example, a HEB 200::

        IBeam(width=0.200, height=0.200, web=0.009, flange=0.015)

    Attributes:
        width: Width of the flanges.
        height: Total height.
        web: Thickness of the web.
        flange: Thickness of each flange.
    """

    kind: ClassVar[str] = "i_beam"
    width: float
    height: float
    web: float
    flange: float

    def __post_init__(self) -> None:
        BeamSection.__post_init__(self)
        for name in ("width", "height", "web", "flange"):
            check_positive(getattr(self, name), what=f"IBeam.{name}")
        if self.web > self.width:
            msg = f"IBeam.web {self.web!r} is wider than the flanges {self.width!r}"
            raise SpecError(msg)
        if 2 * self.flange >= self.height:
            msg = f"IBeam.flange {self.flange!r} leaves no web in the height {self.height!r}"
            raise SpecError(msg)

    @property
    @override
    def parts(self) -> tuple[SectionPart, ...]:
        """Bottom flange, web and top flange."""
        arm = (self.height - self.flange) / 2
        return (
            SectionPart(self.width, self.flange, 0.0, -arm),
            SectionPart(self.web, self.height - 2 * self.flange, 0.0, 0.0),
            SectionPart(self.width, self.flange, 0.0, arm),
        )


_EDGE = 1.0 + 1e-9
"""Relative tolerance for points on the boundary of a section."""
