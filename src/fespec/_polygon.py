"""Plane geometry of section outlines: loops of ``(y, z)`` corners."""

import math
from collections.abc import Iterable, Sequence

__all__ = [
    "YZ",
    "Loop",
    "Outline",
    "crossings",
    "inset",
    "inside",
    "is_simple",
    "reverse_to",
    "signed_area",
    "size",
]

type YZ = tuple[float, float]
"""A point of a section: along its width, along its height."""
type Loop = tuple[YZ, ...]
"""Corners of a closed polygon, without repeating the first."""
type Outline = tuple[Loop, ...]
"""Boundary of a section: outer loops counterclockwise in ``(y, z)``, holes clockwise."""

EDGE_TOL = 1e-9
"""Relative to the size of the section: points this near to the boundary are on it."""


def signed_area(loop: Loop) -> float:
    """Area of a loop, negative if it runs clockwise."""
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in _edges(loop))


def reverse_to(loop: Loop, *, clockwise: bool) -> Loop:
    """The loop in the wanted direction."""
    return loop if (signed_area(loop) < 0.0) == clockwise else loop[::-1]


def size(outline: Outline) -> float:
    """The larger of the width and the height."""
    ys = [y for loop in outline for y, _ in loop]
    zs = [z for loop in outline for _, z in loop]
    return max(max(ys) - min(ys), max(zs) - min(zs))


def inside(outline: Outline, point: YZ) -> bool:
    """Whether a point is in the outline or on its boundary."""
    tol = EDGE_TOL * size(outline)
    winding = False
    for loop in outline:
        for a, b in _edges(loop):
            if _distance(point, a, b) <= tol:
                return True
            if (a[1] > point[1]) != (b[1] > point[1]):
                y = a[0] + (point[1] - a[1]) / (b[1] - a[1]) * (b[0] - a[0])
                winding ^= y > point[0]
    return winding


def crossings(outline: Outline, z: float) -> list[tuple[float, float]]:
    """Intervals of ``y`` in the outline at the height ``z``, from left to right.

    At a height where the outline has a corner or a level edge, the intervals are those just above
    and just below that they have in common.
    """
    step = 10.0 * EDGE_TOL * size(outline)
    below, above = (_intervals(outline, z + s) for s in (-step, step))
    common = [(max(a, c), min(b, d)) for a, b in below for c, d in above]
    return sorted(i for i in common if i[1] > i[0])


def inset(loop: Loop, distance: float) -> list[tuple[YZ, bool]]:
    """The corners of a counterclockwise loop moved inwards, and whether each points outwards.

    Raises:
        ValueError: If the distance is too large for an edge of the loop.
    """
    n = len(loop)
    moved: list[tuple[YZ, bool]] = []
    units = [_unit(a, b) for a, b in _edges(loop)]
    for i, (y, z) in enumerate(loop):
        before, after = units[i - 1], units[i]
        turn = before[0] * after[1] - before[1] * after[0]
        # The inward normal of an edge is to its left.
        scale = distance / (1.0 + before[0] * after[0] + before[1] * after[1])
        dy = -scale * (before[1] + after[1])
        dz = scale * (before[0] + after[0])
        moved.append(((y + dy, z + dz), turn > EDGE_TOL))
    for i, unit in enumerate(units):
        a, b = moved[i][0], moved[(i + 1) % n][0]
        if (b[0] - a[0]) * unit[0] + (b[1] - a[1]) * unit[1] < 0.0:
            msg = f"a distance of {distance:g} is more than the outline has room for"
            raise ValueError(msg)
    return moved


def is_simple(loop: Loop) -> bool:
    """Whether the edges of a loop meet only at its corners."""
    edges = list(_edges(loop))
    n = len(edges)
    for i in range(n):
        for j in range(i + 2, n):
            if (i, j) != (0, n - 1) and _cross(*edges[i], *edges[j]):
                return False
    return True


def _edges(loop: Loop) -> Iterable[tuple[YZ, YZ]]:
    return zip(loop, (*loop[1:], loop[0]), strict=True)


def _intervals(outline: Outline, z: float) -> list[tuple[float, float]]:
    ys: list[float] = []
    for loop in outline:
        for a, b in _edges(loop):
            if (a[1] > z) != (b[1] > z):
                ys.append(a[0] + (z - a[1]) / (b[1] - a[1]) * (b[0] - a[0]))
    ys.sort()
    return list(zip(ys[::2], ys[1::2], strict=True))


def _unit(a: YZ, b: YZ) -> YZ:
    length = math.dist(a, b)
    return ((b[0] - a[0]) / length, (b[1] - a[1]) / length)


def _distance(p: YZ, a: YZ, b: YZ) -> float:
    dy, dz = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dy + (p[1] - a[1]) * dz) / (dy * dy + dz * dz)
    t = min(max(t, 0.0), 1.0)
    return math.hypot(p[0] - a[0] - t * dy, p[1] - a[1] - t * dz)


def _cross(a: YZ, b: YZ, c: YZ, d: YZ) -> bool:
    """Whether two segments have a point in common."""

    def side(p: YZ, q: YZ, r: YZ) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    s: Sequence[float] = (side(a, b, c), side(a, b, d), side(c, d, a), side(c, d, b))
    if s[0] * s[1] < 0.0 and s[2] * s[3] < 0.0:
        return True
    ends = ((s[0], c, a, b), (s[1], d, a, b), (s[2], a, c, d), (s[3], b, c, d))
    return any(v == 0.0 and _distance(p, q, r) == 0.0 for v, p, q, r in ends)
