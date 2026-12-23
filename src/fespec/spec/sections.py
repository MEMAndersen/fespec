"""Section types (see docs/14-sections.md)."""

import math
from abc import ABC
from dataclasses import dataclass
from typing import ClassVar

from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_positive, is_a

__all__ = ["Bar", "Plate", "Section", "Thickness"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Section(ABC):
    """Base class for section types. Subclasses set ``kind`` and register."""

    kind: ClassVar[str]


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
    def total_perimeter(self) -> float | None:
        """Perimeter of all bars, or None when only an area is given."""
        if self.diameter is not None:
            return self.count * math.pi * self.diameter
        return None if self.perimeter is None else self.count * self.perimeter
