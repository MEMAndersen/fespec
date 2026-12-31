"""Rules that place bars in the section of a beam (see docs/23-reinforced-sections.md).

Every rule gives points ``(y, z)`` from the middle of the section, which ``offset`` moves together
with the section, or from the origin of a `PolygonBeam`.
"""

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar, Literal

from fespec._polygon import YZ, crossings, inset
from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_positive, is_a
from fespec.spec.sections import BeamSection

__all__ = ["PLACEMENTS", "Around", "At", "Between", "Placement", "Row"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Row:
    """Bars in a row along the bottom or the top, evenly over the width at that height.

    Attributes:
        face: The face that ``distance`` is measured from.
        distance: From that face to the middle of the bars, positive.
        side: From each side of the section at that height to the middle of the outer bars. One bar
            lies in the middle.
    """

    kind: ClassVar[str] = "row"
    face: Literal["bottom", "top"]
    distance: float
    side: float

    def __post_init__(self) -> None:
        if self.face not in ("bottom", "top"):
            msg = f"Row.face must be 'bottom' or 'top', got {self.face!r}"
            raise SpecError(msg)
        check_positive(self.distance, what="Row.distance")
        check_positive(self.side, what="Row.side")

    def positions(self, section: BeamSection, count: int) -> tuple[YZ, ...]:
        """The points of ``count`` bars.

        Raises:
            SpecError: If the row is outside the section, crosses a gap in it, or is too narrow.
        """
        heights = [z for loop in section.outline for _, z in loop]
        z = min(heights) + self.distance if self.face == "bottom" else max(heights) - self.distance
        spans = crossings(section.outline, z)
        if len(spans) != 1:
            why = "is outside the section" if not spans else "crosses a gap in the section"
            msg = f"the row at {self.distance:g} from the {self.face} {why}"
            raise SpecError(msg)
        start, end = spans[0][0] + self.side, spans[0][1] - self.side
        if start > end:
            msg = (
                f"the section is {spans[0][1] - spans[0][0]:g} wide at the row, which leaves no "
                f"room for {self.side:g} at each side"
            )
            raise SpecError(msg)
        return _evenly((start, z), (end, z), count)


@dataclass(frozen=True, slots=True, kw_only=True)
class Around:
    """Bars along the outline of the section: one in each outward corner, the rest evenly.

    Attributes:
        distance: From the outline to the middle of the bars, positive.
    """

    kind: ClassVar[str] = "around"
    distance: float

    def __post_init__(self) -> None:
        check_positive(self.distance, what="Around.distance")

    def positions(self, section: BeamSection, count: int) -> tuple[YZ, ...]:
        """The points of ``count`` bars, counterclockwise.

        Raises:
            SpecError: If there are fewer bars than corners, or no room for the distance.
        """
        try:
            line = inset(section.outline[0], self.distance)
        except ValueError as exc:
            raise SpecError(str(exc)) from None
        corners = [i for i, (_, outward) in enumerate(line) if outward]
        if count < len(corners):
            msg = f"{count} bars cannot take the {len(corners)} corners of the section"
            raise SpecError(msg)
        points = [p for p, _ in line]
        sides: list[list[YZ]] = []
        for start, end in zip(corners, (*corners[1:], corners[0] + len(points)), strict=True):
            sides.append([points[i % len(points)] for i in range(start, end + 1)])
        lengths = [sum(itertools.starmap(math.dist, itertools.pairwise(s))) for s in sides]
        gaps = [1] * len(sides)
        for _ in range(count - len(corners)):
            # The next bar goes where the bars are furthest apart.
            spacing = [length / n for length, n in zip(lengths, gaps, strict=True)]
            gaps[max(range(len(sides)), key=lambda i: round(spacing[i] / max(spacing), 9))] += 1
        placed: list[YZ] = []
        for side, length, n in zip(sides, lengths, gaps, strict=True):
            placed += [_along(side, length * i / n) for i in range(n)]
        return tuple(placed)


@dataclass(frozen=True, slots=True, kw_only=True)
class Between:
    """Bars evenly on a line between two points. They stay there when the section changes.

    Attributes:
        start: ``(y, z)`` of the first bar.
        end: ``(y, z)`` of the last bar. One bar lies in the middle.
    """

    kind: ClassVar[str] = "between"
    start: YZ
    end: YZ

    def __post_init__(self) -> None:
        object.__setattr__(self, "start", _point(self.start, what="Between.start"))
        object.__setattr__(self, "end", _point(self.end, what="Between.end"))

    def positions(self, section: BeamSection, count: int) -> tuple[YZ, ...]:
        """The points of ``count`` bars, whatever the section is."""
        del section
        return _evenly(self.start, self.end, count)


@dataclass(frozen=True, slots=True, kw_only=True)
class At:
    """Bars at given points. They stay there when the section changes.

    Attributes:
        points: ``(y, z)`` of each bar.
    """

    kind: ClassVar[str] = "at"
    points: Sequence[YZ]

    def __post_init__(self) -> None:
        if not is_a(self.points, (tuple, list)) or not self.points:
            msg = f"At.points must be one or more (y, z) points, got {self.points!r}"
            raise SpecError(msg)
        points = tuple(_point(p, what=f"At.points[{i}]") for i, p in enumerate(self.points))
        object.__setattr__(self, "points", points)

    def positions(self, section: BeamSection, count: int) -> tuple[YZ, ...]:
        """The points.

        Raises:
            SpecError: If ``count`` is not the number of points.
        """
        del section
        if count != len(self.points):
            msg = f"the Bar section has count={count}, for {len(self.points)} points"
            raise SpecError(msg)
        return tuple(self.points)


type Placement = Row | Around | Between | At
"""A rule that places the bars of `BeamBars`."""
PLACEMENTS: dict[str, type[Row | Around | Between | At]] = {
    cls.kind: cls for cls in (Row, Around, Between, At)
}
"""The rules by ``kind``, for the JSON codec."""


def _point(value: YZ, *, what: str) -> YZ:
    if not is_a(value, (tuple, list)) or len(value) != 2:
        msg = f"{what} must be (y, z), got {value!r}"
        raise SpecError(msg)
    y, z = value
    return (check_finite(y, what=what), check_finite(z, what=what))


def _evenly(start: YZ, end: YZ, count: int) -> tuple[YZ, ...]:
    if count == 1:
        return ((0.5 * (start[0] + end[0]), 0.5 * (start[1] + end[1])),)
    steps = [i / (count - 1) for i in range(count)]
    return tuple(
        (start[0] + t * (end[0] - start[0]), start[1] + t * (end[1] - start[1])) for t in steps
    )


def _along(line: list[YZ], distance: float) -> YZ:
    """The point at a distance along a polyline."""
    for a, b in itertools.pairwise(line):
        length = math.dist(a, b)
        if distance <= length and length > 0.0:
            t = distance / length
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        distance -= length
    return line[-1]
