"""Section types (see docs/14-sections.md)."""

import math
from abc import ABC
from dataclasses import dataclass
from typing import ClassVar, Self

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
    """Cross-section of a truss member or embedded bar.

    Attributes:
        area: Cross-section area, positive.
        perimeter: Perimeter in contact with the concrete, positive, for bond; None means one
            round bar of this area. `Bar.round` sets both for one or more round bars.
    """

    kind: ClassVar[str] = "bar"
    area: float
    perimeter: float | None = None

    def __post_init__(self) -> None:
        check_positive(self.area, what="Bar.area")
        if self.perimeter is not None:
            check_positive(self.perimeter, what="Bar.perimeter")

    @classmethod
    def round(cls, diameter: float, count: int = 1) -> Self:
        """The total section of ``count`` round bars, e.g. the bars side by side in a disc.

        Args:
            diameter: Diameter of one bar, positive.
            count: Number of bars, at least 1.
        """
        d = check_positive(diameter, what="Bar.round diameter")
        if isinstance(count, bool) or not is_a(count, int) or count < 1:
            msg = f"Bar.round count must be an integer >= 1, got {count!r}"
            raise SpecError(msg)
        return cls(area=count * math.pi * d**2 / 4.0, perimeter=count * math.pi * d)

    @property
    def bond_perimeter(self) -> float:
        """``perimeter``, or that of one round bar of the same area when it is None."""
        if self.perimeter is not None:
            return self.perimeter
        return 2.0 * math.sqrt(math.pi * self.area)
