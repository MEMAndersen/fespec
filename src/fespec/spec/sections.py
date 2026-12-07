"""Section types (see docs/14-sections.md)."""

from abc import ABC
from dataclasses import dataclass
from typing import ClassVar

from fespec.spec._checks import check_finite, check_positive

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
    """

    kind: ClassVar[str] = "bar"
    area: float

    def __post_init__(self) -> None:
        check_positive(self.area, what="Bar.area")
