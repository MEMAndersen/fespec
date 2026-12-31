"""Cuts through beams and plates: the outline, and the bars that cross it.

- `section_at` cuts a beam across at a point.
- `strip_at` cuts a strip out of a plate, with the bars where they are, to look at.
- `layers_at` averages the bars of a plate at a point, for its strength per width.

A cut is plain data and can also be built directly, without a model or a mesh. See
docs/23-reinforced-sections.md.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import cache
from typing import cast

import numpy as np
from shapemesh import ElementType

from fespec._polygon import Outline
from fespec.beams import beam_axes
from fespec.resolve.domains import ElementTable, ResolvedDomain, ResolvedOverlay
from fespec.resolve.mesh_index import FloatArray, frozen
from fespec.resolve.model import ResolvedModel
from fespec.resolve.section_bars import ResolvedSectionBars, corner_loops
from fespec.spec.couplings import BarEnd
from fespec.spec.domains import BeamBars, PlateBars
from fespec.spec.materials import Material
from fespec.spec.sections import Bar, BeamSection, Plate

__all__ = [
    "CutBar",
    "PlateLayer",
    "SectionCut",
    "beam_cut",
    "layers_at",
    "section_at",
    "strip_at",
]

TOUCH_TOL = 1e-9
"""Relative to the size of the cut: a point this near to the plane lies on it."""
ALONG_TOL = 1e-6
"""Bars with a smaller part of their direction across the cut do not cross it."""
TAPER_POINTS = 9


@dataclass(frozen=True, slots=True, kw_only=True)
class CutBar:
    """A bar, or bars in the same place, that cross a cut.

    Attributes:
        y: Place along the width of the cut.
        z: Place along its height.
        area: Area of the bars, across themselves.
        diameter: Diameter of one of them, None if only an area is known.
        count: Number of bars in this place.
        material: Their material.
        source: Name of the overlay or coupling they come from.
        inclination: Cosine of the angle between the bar and the normal of the cut, positive. A bar
            with the stress ``s`` gives the force ``s * area * inclination`` along the normal.
        bond_stress: Largest stress that bond can build up from the nearest free end of the bar,
            infinite without such a limit.
        distances: Distance along the bar to its start and to its end, None for bars that run along
            the whole member.
    """

    y: float
    z: float
    area: float
    material: Material
    source: str
    diameter: float | None = None
    count: int = 1
    inclination: float = 1.0
    bond_stress: float = math.inf
    distances: tuple[float, float] | None = None


@dataclass(frozen=True, slots=True, eq=False, kw_only=True)
class SectionCut:
    """What a cut shows: an outline in local ``(y, z)`` and the bars in it.

    For a beam the origin is on the beam line, for a strip of a plate at mid-thickness.

    Attributes:
        outline: Outer loops counterclockwise, then holes clockwise.
        material: Material of the outline.
        bars: The bars.
        point: Global position of the origin.
        axes: Unit vectors ``x y z`` as rows, ``x`` along the member.
    """

    outline: Outline
    material: Material
    bars: tuple[CutBar, ...] = ()
    point: tuple[float, float, float] = (0.0, 0.0, 0.0)
    axes: FloatArray = field(default_factory=lambda: frozen(np.eye(3)))


@dataclass(frozen=True, slots=True, kw_only=True)
class PlateLayer:
    """Bars of a plate near a point, spread over the width.

    Attributes:
        height: Height above the middle of the plate.
        angle: Direction in plan, degrees from global x, in [0, 180).
        area: Area of the bars per width across them.
        material: Their material.
        source: Name of the overlay or coupling they come from.
        inclination: Cosine of the slope of the bars.
        bond_stress: As for `CutBar`.
    """

    height: float
    angle: float
    area: float
    material: Material
    source: str
    inclination: float = 1.0
    bond_stress: float = math.inf


def section_at(model: ResolvedModel, domain: str, point: Sequence[float]) -> SectionCut:
    """Cut a beam across at the place nearest to a point.

    Raises:
        TypeError: If the domain has no beam section.
    """
    host = model.domain(domain)
    x = _point(point)
    best: tuple[float, ElementTable, int, float] | None = None
    for table in host.blocks.values():
        a, b = table.coordinates[:, 0], table.coordinates[:, 1]
        d = b - a
        t = np.clip(np.sum((x - a) * d, axis=1) / np.sum(d * d, axis=1), 0.0, 1.0)
        distance = np.linalg.norm(x - a - t[:, None] * d, axis=1)
        i = int(distance.argmin())
        if best is None or distance[i] < best[0]:
            best = (float(distance[i]), table, i, float(t[i]))
    if best is None:
        msg = f"domain {domain!r} has no elements"
        raise ValueError(msg)
    return beam_cut(model, host, best[1], best[2], best[3])


def beam_cut(
    model: ResolvedModel, domain: ResolvedDomain, table: ElementTable, element: int, t: float
) -> SectionCut:
    """Cut a beam element across at the part ``t`` of its length.

    Args:
        model: The model.
        domain: The domain of the element.
        table: A table of the domain.
        element: Position of the element in ``table``.
        t: From 0 at its first node to 1 at its second.

    Raises:
        TypeError: If the domain has no beam section.
    """
    if not isinstance(domain.section, BeamSection):
        msg = f"domain {domain.name!r} is not a beam: its section is {domain.section!r}"
        raise TypeError(msg)
    ends = table.coordinates[element, :2]
    origin: FloatArray = ends[0] + t * (ends[1] - ends[0])
    axes = beam_axes(ends[None], domain.section, plane=domain.formulation.plane)[0]
    section = cast("BeamSection", domain.section_at(origin))
    row, kind = int(table.rows[element]), table.element_type
    bars: list[CutBar] = []
    for overlay in model.overlays:
        item, bar = overlay.overlay, overlay.section
        covered = overlay.blocks.get(domain.name, {}).get(kind)
        if (
            isinstance(item, BeamBars)
            and isinstance(bar, Bar)
            and overlay.material is not None
            and covered is not None
            and row in covered.rows
        ):
            bars += [
                CutBar(
                    y=y,
                    z=z + section.offset,
                    area=bar.total_area / bar.count,
                    diameter=bar.diameter,
                    material=overlay.material,
                    source=overlay.name,
                )
                for y, z in item.place.positions(section, bar.count)
            ]
    for group in model.section_bars:
        if domain.name in group.bonds:
            found = _crossings(group, domain.name, origin, axes)
            bars += [b for b in found if section.contains(b.y, b.z - section.offset)]
    return SectionCut(
        outline=tuple(tuple((y, z + section.offset) for y, z in p) for p in section.outline),
        material=domain.material,
        bars=tuple(bars),
        point=_triple(origin),
        axes=frozen(axes.copy()),
    )


def strip_at(
    model: ResolvedModel,
    domain: str,
    point: Sequence[float],
    *,
    width: float,
    angle: float = 0.0,
) -> SectionCut:
    """Cut a strip out of a plate, as wide as given and centred at a point.

    The strip runs along ``angle``, so it shows the bars that carry the bending moment in that
    direction. ``PlateBars`` say how far apart the bars are but not where, so one of them is placed
    in the middle.

    Args:
        model: The model.
        domain: Name of the plate.
        point: A point in the plate. Its height is not used.
        width: Width of the strip.
        angle: Direction of the strip in degrees from global x.

    Raises:
        TypeError: If the domain has no plate section with a thickness.
    """
    host = model.domain(domain)
    level = _level(host)
    x = _point(point)
    along = _direction(angle)
    across = np.array([-along[1], along[0]])
    middle = _plate(host, x, level).offset
    origin = np.array([x[0], x[1], level + middle])

    def thickness(y: float) -> float:
        return cast("float", _plate(host, origin[:2] + y * across, level).t)

    outline: Outline = ()
    spans = _spans(corner_loops(host), x[:2], across, width / 2.0)
    for start, end in spans:
        n = 2 if host.taper is None else TAPER_POINTS
        ys = [float(y) for y in np.linspace(start, end, n)]
        lower = tuple((y, -thickness(y) / 2.0) for y in ys)
        upper = tuple((y, thickness(y) / 2.0) for y in reversed(ys))
        outline = (*outline, (*lower, *upper))
    axes = np.array([[*along, 0.0], [*across, 0.0], [0.0, 0.0, 1.0]])
    bars: list[CutBar] = []
    for overlay in model.overlays:
        item, material = overlay.overlay, overlay.material
        if not isinstance(item, PlateBars) or material is None:
            continue
        inclination = abs(math.cos(math.radians(item.angle - angle)))
        if inclination <= ALONG_TOL:
            continue
        step = item.spacing / inclination
        n = math.floor(width / 2.0 / step * (1.0 - TOUCH_TOL))
        bars += [
            CutBar(
                y=y,
                z=item.height(thickness(y)),
                area=item.area * item.spacing,
                diameter=item.diameter,
                material=material,
                source=overlay.name,
                inclination=inclination,
            )
            for y in (i * step for i in range(-n, n + 1))
            if any(a <= y <= b for a, b in spans) and _covers(overlay, host, x[:2] + y * across)
        ]
    for group in model.section_bars:
        if host.name in group.bonds:
            found = _crossings(group, host.name, origin, axes)
            bars += [
                b
                for b in found
                if any(a <= b.y <= c for a, c in spans)
                and abs(b.z) <= thickness(b.y) * (0.5 + ALONG_TOL)
            ]
    return SectionCut(
        outline=outline,
        material=host.material,
        bars=tuple(bars),
        point=_triple(origin),
        axes=frozen(axes),
    )


def layers_at(model: ResolvedModel, domain: str, point: Sequence[float]) -> tuple[PlateLayer, ...]:
    """The bars of a plate at a point, per width.

    ``PlateBars`` give their exact area. A single bar at the distance ``d`` across itself counts
    with the weight ``max(0, 1 - |d| / w) / w`` for the averaging width ``w``. That is the average
    over all strips as wide as ``w`` that hold the point. Near an edge or an opening the weight is
    divided by its integral over the plate, so that no steel is lost.

    Raises:
        TypeError: If the domain has no plate section with a thickness.
    """
    host = model.domain(domain)
    level = _level(host)
    x = _point(point)
    plate = _plate(host, x, level)
    layers = [
        PlateLayer(
            height=overlay.overlay.height(cast("float", plate.t)),
            angle=overlay.overlay.angle % 180.0,
            area=overlay.overlay.area,
            material=overlay.material,
            source=overlay.name,
        )
        for overlay in model.overlays
        if isinstance(overlay.overlay, PlateBars)
        and overlay.material is not None
        and _covers(overlay, host, x[:2])
    ]
    loops = corner_loops(host)

    @cache
    def share(angle: float, w: float) -> float:
        """The part of the weight that falls on the plate, across bars in a direction."""
        unit = _direction(angle)
        return _share(_spans(loops, x[:2], np.array([-unit[1], unit[0]]), w), w)

    for group in model.section_bars:
        if host.name in group.bonds:
            layers += _averaged(group, host.name, x[:2], level + plate.offset, share)
    return tuple(layers)


def _averaged(
    group: ResolvedSectionBars,
    host: str,
    x: FloatArray,
    middle: float,
    share: Callable[[float, float], float],
) -> list[PlateLayer]:
    w = cast("float", group.coupling.averaging_width)
    out: list[PlateLayer] = []
    for line, stations in zip(group.lines, group.stations, strict=True):
        d = np.diff(line, axis=0)
        plan = np.linalg.norm(d[:, :2], axis=1)
        lengths = np.linalg.norm(d, axis=1)
        last = len(d) - 1
        for i in np.flatnonzero(plan > ALONG_TOL * lengths):
            unit = d[i, :2] / plan[i]
            place = float((x - line[i, :2]) @ unit)
            slack = TOUCH_TOL * w
            # A piece holds its start, and the last one also its end.
            stop = plan[i] + slack if i == last else plan[i] - slack
            away = float((x - line[i, :2]) @ np.array([-unit[1], unit[0]]))
            if not -slack <= place < stop or abs(away) >= w:
                continue
            angle = math.degrees(math.atan2(unit[1], unit[0])) % 180.0
            weight = (1.0 - abs(away) / w) / w
            t = min(max(place / float(plan[i]), 0.0), 1.0)
            distance = float(stations[i] + t * lengths[i])
            out.append(
                PlateLayer(
                    height=float(line[i, 2] + t * d[i, 2]) - middle,
                    angle=angle,
                    area=group.section.total_area * weight / share(round(angle, 6), w),
                    material=group.material,
                    source=group.name,
                    inclination=float(plan[i] / lengths[i]),
                    bond_stress=_bond_stress(group, host, distance, float(stations[-1])),
                )
            )
    return out


def _share(spans: list[tuple[float, float]], w: float) -> float:
    """Integral of the weight over the plate that there is across the bars."""

    def integral(y: float) -> float:
        return y / w - math.copysign(y * y / (2.0 * w * w), y)

    total = sum(integral(b) - integral(a) for a, b in spans)
    return total if total > 0.0 else 1.0


def _crossings(
    group: ResolvedSectionBars, host: str, origin: FloatArray, axes: FloatArray
) -> list[CutBar]:
    """The bars of a group that cross the plane through ``origin`` across ``axes[0]``."""
    out: list[CutBar] = []
    for line, stations in zip(group.lines, group.stations, strict=True):
        local = (line - origin) @ axes.T
        s = local[:, 0].copy()
        s[np.abs(s) <= TOUCH_TOL * float(stations[-1])] = 0.0
        d = np.diff(line, axis=0)
        lengths = np.linalg.norm(d, axis=1)
        for i in range(len(d)):
            a, b = s[i], s[i + 1]
            # Every piece holds the point at its start, and the last piece also that at its end.
            starts_here = a == 0.0 and b != 0.0 and (i == 0 or s[i - 1] * b < 0.0)
            ends_here = i == len(d) - 1 and b == 0.0 and a != 0.0
            if not (a * b < 0.0 or starts_here or ends_here):
                continue
            t = float(a / (a - b))
            cosine = abs(float(d[i] @ axes[0])) / float(lengths[i])
            if cosine <= ALONG_TOL:
                continue
            distance = float(stations[i] + t * lengths[i])
            total = float(stations[-1])
            y, z = (local[i] + t * (local[i + 1] - local[i]))[1:]
            out.append(
                CutBar(
                    y=float(y),
                    z=float(z),
                    area=group.section.total_area,
                    diameter=group.section.diameter,
                    count=group.section.count,
                    material=group.material,
                    source=group.name,
                    inclination=cosine,
                    bond_stress=_bond_stress(group, host, distance, total),
                    distances=(distance, total - distance),
                )
            )
    return out


def _bond_stress(group: ResolvedSectionBars, host: str, distance: float, total: float) -> float:
    """``fb u s / A`` for the distance ``s`` to the nearest free end, with the bond of the host."""
    bond, perimeter = group.bonds[host], group.section.total_perimeter
    if bond is None or perimeter is None:
        return math.inf
    ends = ((group.coupling.start, distance), (group.coupling.end, total - distance))
    free = [s for end, s in ends if end is BarEnd.FREE]
    return (
        bond.fb * perimeter * max(min(free), 0.0) / group.section.total_area if free else math.inf
    )


def _covers(overlay: ResolvedOverlay, host: ResolvedDomain, x: FloatArray) -> bool:
    """Whether an overlay lies on the element of the plate at a point."""
    place = _element_at(host, x)
    table = overlay.blocks.get(host.name, {}).get(place[0])
    return table is not None and place[1] in table.rows


def _element_at(host: ResolvedDomain, x: FloatArray) -> tuple[ElementType, int]:
    """Type and row of the element that holds a point in plan; the best one near an edge."""
    best: list[tuple[float, ElementType, int]] = []
    for (kind, table), corners in zip(host.blocks.items(), corner_loops(host), strict=True):
        edges = np.roll(corners, -1, axis=1) - corners
        normals = np.stack([-edges[..., 1], edges[..., 0]], axis=-1)
        normals /= np.linalg.norm(edges, axis=2, keepdims=True)
        side: FloatArray = np.sum(normals * (x - corners), axis=2)
        first, second = edges[:, 0], edges[:, 1]
        side *= np.sign(first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0])[:, None]
        depth = side.min(axis=1)
        i = int(depth.argmax())
        best.append((float(depth[i]), kind, int(table.rows[i])))
    _, kind, row = max(best, key=lambda b: b[0])
    return kind, row


def _spans(
    loops: list[FloatArray], x: FloatArray, across: FloatArray, reach: float
) -> list[tuple[float, float]]:
    """Where a line through ``x`` lies in the plate, within ``reach`` to each side."""
    along = np.array([across[1], -across[0]])
    found: list[tuple[float, float]] = []
    for corners in loops:
        local = corners - x
        y, s = local @ across, local @ along
        tol = TOUCH_TOL * float(np.ptp(corners))
        s = np.where(np.abs(s) <= tol, 0.0, s)
        y2, s2 = np.roll(y, -1, axis=1), np.roll(s, -1, axis=1)
        for e in np.flatnonzero((s.min(axis=1) <= 0.0) & (s.max(axis=1) >= 0.0)):
            hits = [float(v) for v in y[e][s[e] == 0.0]]
            for a, b, sa, sb in zip(y[e], y2[e], s[e], s2[e], strict=True):
                if sa * sb < 0.0:
                    hits.append(float(a + (b - a) * sa / (sa - sb)))
            lower, upper = max(min(hits), -reach), min(max(hits), reach)
            if upper - lower > tol:
                found.append((lower, upper))
    found.sort()
    merged: list[tuple[float, float]] = []
    for lower, upper in found:
        if merged and lower <= merged[-1][1] + TOUCH_TOL * reach:
            merged[-1] = (merged[-1][0], max(merged[-1][1], upper))
        else:
            merged.append((lower, upper))
    return merged


def _plate(host: ResolvedDomain, x: FloatArray, level: float) -> Plate:
    plate = host.section_at((float(x[0]), float(x[1]), level))
    if not isinstance(plate, Plate) or plate.t is None:
        msg = f"domain {host.name!r} is not a plate with a thickness: its section is {plate!r}"
        raise TypeError(msg)
    return plate


def _level(host: ResolvedDomain) -> float:
    return float(next(iter(host.blocks.values())).coordinates[0, 0, 2])


def _direction(angle: float) -> FloatArray:
    rad = math.radians(angle)
    return np.array([math.cos(rad), math.sin(rad)])


def _point(point: Sequence[float]) -> FloatArray:
    x = np.zeros(3)
    x[: len(point)] = point
    return x


def _triple(x: FloatArray) -> tuple[float, float, float]:
    return (float(x[0]), float(x[1]), float(x[2]))
