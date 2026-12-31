"""Stress-strain curves of materials, for section analysis (docs/23-reinforced-sections.md)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import ClassVar

from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_positive, is_a

__all__ = ["CURVES", "Curve", "ParabolaRectangle", "StressStrain"]


@dataclass(frozen=True, slots=True, kw_only=True)
class ParabolaRectangle:
    """Concrete in compression: a parabola, then constant. The strength is that of the material.

    The defaults are those of EC2 up to C50/60.

    Attributes:
        peak: Compressive strain where the strength is reached, also the limit when the whole
            section is compressed evenly.
        ultimate: Largest compressive strain.
        exponent: Exponent of the parabola.
    """

    kind: ClassVar[str] = "parabola_rectangle"
    peak: float = 0.002
    ultimate: float = 0.0035
    exponent: float = 2.0

    def __post_init__(self) -> None:
        for name in ("peak", "ultimate", "exponent"):
            check_positive(getattr(self, name), what=f"ParabolaRectangle.{name}")
        if self.peak > self.ultimate:
            msg = f"ParabolaRectangle.peak {self.peak!r} is larger than ultimate {self.ultimate!r}"
            raise SpecError(msg)

    def scaled(self, compression: float, tension: float) -> "ParabolaRectangle":
        """The curve itself: it holds no stresses."""
        del compression, tension
        return self


@dataclass(frozen=True, slots=True, kw_only=True)
class StressStrain:
    """Straight lines between ``(strain, stress)`` points, with tension positive.

    Outside of the points the stress stays at that of the first or the last one.

    Attributes:
        points: Two or more points with increasing strains.
        compression: Largest compressive strain, positive.
        tension: Largest tensile strain, positive; None if it does not limit a section, as for
            concrete that has cracked.
    """

    kind: ClassVar[str] = "stress_strain"
    points: Sequence[tuple[float, float]]
    compression: float
    tension: float | None = None

    def __post_init__(self) -> None:
        if not is_a(self.points, (tuple, list)) or len(self.points) < 2:
            msg = f"StressStrain.points must be two or more points, got {self.points!r}"
            raise SpecError(msg)
        points: list[tuple[float, float]] = []
        for i, point in enumerate(self.points):
            what = f"StressStrain.points[{i}]"
            if not is_a(point, (tuple, list)) or len(point) != 2:
                msg = f"{what} must be (strain, stress), got {point!r}"
                raise SpecError(msg)
            points.append((check_finite(point[0], what=what), check_finite(point[1], what=what)))
        if any(b[0] <= a[0] for a, b in pairwise(points)):
            msg = "StressStrain.points must have increasing strains"
            raise SpecError(msg)
        object.__setattr__(self, "points", tuple(points))
        check_positive(self.compression, what="StressStrain.compression")
        if self.tension is not None:
            check_positive(self.tension, what="StressStrain.tension")

    def scaled(self, compression: float, tension: float) -> "StressStrain":
        """The curve with its stresses multiplied, for partial factors."""
        points = tuple((e, s * (compression if s < 0.0 else tension)) for e, s in self.points)
        return replace(self, points=points)


type Curve = ParabolaRectangle | StressStrain
"""A stress-strain curve of a material."""
CURVES: dict[str, type[ParabolaRectangle | StressStrain]] = {
    cls.kind: cls for cls in (ParabolaRectangle, StressStrain)
}
"""The curves by ``kind``, for the JSON codec."""
