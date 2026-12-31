"""Section types (see docs/14-sections.md)."""

import math
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from typing import Any, ClassVar, NamedTuple, override

from fespec._polygon import (
    YZ,
    Loop,
    Outline,
    inside,
    is_simple,
    reverse_to,
    signed_area,
)
from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_positive, check_vector, is_a

__all__ = [
    "Bar",
    "BeamSection",
    "IBeam",
    "Plate",
    "PolygonBeam",
    "RectangularBeam",
    "Section",
    "SectionPart",
    "TBeam",
    "Thickness",
    "blend",
    "same_shape",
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
    def outline(self) -> Outline:
        """The boundary, from the middle of the section: outer loops first, then holes.

        Each loop holds its corners ``(y, z)``, counterclockwise for an outer loop and clockwise for
        a hole. ``y`` is to the right and ``z`` up.
        """

    @property
    def parts(self) -> tuple[SectionPart, ...]:
        """The rectangles that the section consists of, without overlaps. Empty for others."""
        return ()

    @property
    def area(self) -> float:
        """Area of the gross section."""
        return sum(signed_area(loop) for loop in self.outline)

    @property
    @override
    def volume(self) -> float:
        """Area of the gross section."""
        return self.area

    def contains(self, y: float, z: float) -> bool:
        """Whether a point is in the section or on its boundary; ``z`` from the middle."""
        return inside(self.outline, (y, z))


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
    def outline(self) -> Outline:
        """The rectangle."""
        y, z = self.width / 2, self.height / 2
        return (((-y, -z), (y, -z), (y, z), (-y, z)),)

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
    def outline(self) -> Outline:
        """Twelve corners from the bottom left, or four if the web is as wide as the flanges."""
        y, w, z = self.width / 2, self.web / 2, self.height / 2
        t = z - self.flange
        if self.web == self.width:
            return (((-y, -z), (y, -z), (y, z), (-y, z)),)
        right = ((y, -z), (y, -t), (w, -t), (w, t), (y, t), (y, z))
        return ((*right, *((-a, b) for a, b in reversed(right))),)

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


@dataclass(frozen=True, slots=True, kw_only=True)
class TBeam(BeamSection):
    """A web with a flange on top of it.

    Example::

        TBeam(width=1.2, height=0.6, web=0.3, flange=0.15)

    Attributes:
        width: Width of the flange.
        height: Total height. The middle of the section is at half of it.
        web: Thickness of the web.
        flange: Thickness of the flange.
    """

    kind: ClassVar[str] = "t_beam"
    width: float
    height: float
    web: float
    flange: float

    def __post_init__(self) -> None:
        BeamSection.__post_init__(self)
        for name in ("width", "height", "web", "flange"):
            check_positive(getattr(self, name), what=f"TBeam.{name}")
        if self.web > self.width:
            msg = f"TBeam.web {self.web!r} is wider than the flange {self.width!r}"
            raise SpecError(msg)
        if self.flange >= self.height:
            msg = f"TBeam.flange {self.flange!r} leaves no web in the height {self.height!r}"
            raise SpecError(msg)

    @property
    @override
    def outline(self) -> Outline:
        """Eight corners from the bottom of the web, or four if it is as wide as the flange."""
        y, w, z = self.width / 2, self.web / 2, self.height / 2
        t = z - self.flange
        if self.web == self.width:
            return (((-y, -z), (y, -z), (y, z), (-y, z)),)
        right = ((w, -z), (w, t), (y, t), (y, z))
        return ((*right, *((-a, b) for a, b in reversed(right))),)

    @property
    @override
    def parts(self) -> tuple[SectionPart, ...]:
        """Web and flange."""
        web = self.height - self.flange
        return (
            SectionPart(self.web, web, 0.0, -self.flange / 2),
            SectionPart(self.width, self.flange, 0.0, web / 2),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PolygonBeam(BeamSection):
    """Any section with straight sides.

    Example, a hollow box with sloping webs::

        PolygonBeam(
            points=((-0.3, 0.0), (0.3, 0.0), (0.5, 0.8), (-0.5, 0.8)),
            holes=(((-0.2, 0.2), (0.2, 0.2), (0.3, 0.6), (-0.3, 0.6)),),
        )

    Attributes:
        points: Corners ``(y, z)`` in order, in either direction. The origin takes the place of the
            middle of the section: it is on the beam line, unless ``offset`` moves it.
        holes: The corners of each hole. Holes lie inside and do not touch each other or the
            outside.
    """

    kind: ClassVar[str] = "polygon_beam"
    points: Sequence[YZ]
    holes: Sequence[Sequence[YZ]] = ()

    def __post_init__(self) -> None:
        BeamSection.__post_init__(self)
        points = _loop(self.points, what="PolygonBeam.points")
        if not is_a(self.holes, (tuple, list)):
            msg = f"PolygonBeam.holes must be a list of loops, got {self.holes!r}"
            raise SpecError(msg)
        holes = tuple(_loop(h, what=f"PolygonBeam.holes[{i}]") for i, h in enumerate(self.holes))
        for i, hole in enumerate(holes):
            if not all(inside((points,), p) for p in hole):
                msg = f"PolygonBeam.holes[{i}] is not inside the section"
                raise SpecError(msg)
        object.__setattr__(self, "points", points)
        object.__setattr__(self, "holes", holes)

    @property
    @override
    def outline(self) -> Outline:
        """The polygon and its holes."""
        outer = reverse_to(tuple(self.points), clockwise=False)
        return (outer, *(reverse_to(tuple(h), clockwise=True) for h in self.holes))


def _loop(points: Sequence[YZ], *, what: str) -> Loop:
    if not is_a(points, (tuple, list)) or len(points) < 3:
        msg = f"{what} must be three or more corners, got {points!r}"
        raise SpecError(msg)
    loop: list[YZ] = []
    for i, point in enumerate(points):
        if not is_a(point, (tuple, list)) or len(point) != 2:
            msg = f"{what}[{i}] must be (y, z), got {point!r}"
            raise SpecError(msg)
        where = f"{what}[{i}]"
        loop.append((check_finite(point[0], what=where), check_finite(point[1], what=where)))
    corners = tuple(loop)
    if any(a == b for a, b in zip(corners, (*corners[1:], corners[0]), strict=True)):
        msg = f"{what} has the same corner twice in a row (do not repeat the first at the end)"
        raise SpecError(msg)
    if not is_simple(corners) or signed_area(corners) == 0.0:
        msg = f"{what}: the sides cross or touch each other"
        raise SpecError(msg)
    return corners


def same_shape(a: Section, b: Section) -> str | None:
    """Why two sections cannot be the ends of a taper, or None if they can."""
    if type(a) is not type(b):
        return f"{a.kind!r} and {b.kind!r} are different kinds"
    for f in fields(a):
        x, y = getattr(a, f.name), getattr(b, f.name)
        if f.name == "up" and x != y:
            return "they have a different `up`"
        if _shape(x) != _shape(y):
            return f"their {f.name!r} do not match"
    return None


def blend[T: Section](a: T, b: T, t: float) -> T:
    """The section at the part ``t`` of the way from ``a`` to ``b``: every number varies linearly.

    Raises:
        ValueError: If the sections do not match (`same_shape`).
    """
    problem = same_shape(a, b)
    if problem is not None:
        msg = f"cannot go from one section to the other: {problem}"
        raise ValueError(msg)
    if t in (0.0, 1.0) or a == b:
        return b if t == 1.0 else a
    changes = {
        f.name: _blend(getattr(a, f.name), getattr(b, f.name), t)
        for f in fields(a)
        if f.name not in {"up", "count"}
    }
    return replace(a, **changes)


def _shape(value: Any) -> object:
    """The structure of a value of a field, without its numbers."""
    if isinstance(value, tuple):
        return tuple(_shape(v) for v in value)  # pyright: ignore[reportUnknownVariableType]
    return "number" if isinstance(value, float | int) else value


def _blend(a: Any, b: Any, t: float) -> Any:
    if isinstance(a, tuple):
        return tuple(_blend(x, y, t) for x, y in zip(a, b, strict=True))  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    return a if a is None else a + t * (b - a)
