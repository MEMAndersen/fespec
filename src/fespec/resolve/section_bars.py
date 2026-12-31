"""Embedded bars whose hosts are beams and plates (docs/23-reinforced-sections.md).

Their hosts have no elements through the depth, so the bars are not split. A cut through a beam or a
plate finds the bars that cross it (`fespec.cuts`).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from itertools import pairwise
from types import MappingProxyType
from typing import cast, override

import numpy as np

from fespec._polygon import size
from fespec._repr import compact_repr
from fespec.beams import beam_axes
from fespec.cells import reference_cell
from fespec.resolve.domains import PLANE_TOL, ElementTable, ResolvedDomain
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex, frozen
from fespec.spec.couplings import EmbeddedBars
from fespec.spec.materials import Bond, Material
from fespec.spec.model import ModelSpec
from fespec.spec.sections import Bar, BeamSection, Plate
from fespec.validation.collector import Collector
from fespec.validation.issues import Ref

__all__ = [
    "ResolvedSectionBars",
    "corner_loops",
    "in_plan",
    "is_section_host",
    "resolve_section_bars",
]

SAMPLES = 9
"""Points checked along every straight piece of a bar, and its ends."""
MAX_POINTS = 5
FACE_TOL = 1e-6
"""A point this much of the depth outside of a plate still counts as in it."""


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedSectionBars:
    """A group of bars in beams and plates.

    Attributes:
        name: Coupling name in the spec.
        coupling: The spec item, with ``start`` and ``end``.
        material: The material of the bars, design values in an analysis view.
        section: The section of each bar.
        bonds: Host domain name to its bond, or None for a bond without limit.
        lines: ``(n, 3)`` points of each bar.
        stations: ``(n,)`` distances along each bar from its start to those points.
    """

    name: str
    coupling: EmbeddedBars = field(repr=False)
    material: Material
    section: Bar
    bonds: Mapping[str, Bond | None]
    lines: tuple[FloatArray, ...]
    stations: tuple[FloatArray, ...]

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    def with_materials(self, materials: Mapping[str, Material]) -> "ResolvedSectionBars":
        """This group with its material and bonds looked up in ``materials`` by name."""
        return replace(
            self,
            material=materials[self.coupling.material],
            bonds=_bonds(self.coupling, materials),
        )


def is_section_host(domain: ResolvedDomain) -> bool:
    """Whether bars in the domain belong to its section: it is a beam or a plate."""
    return domain.formulation.dim == 1 or isinstance(domain.section, Plate)


def resolve_section_bars(
    name: str,
    group: EmbeddedBars,
    spec: ModelSpec,
    index: MeshIndex,
    out: Collector,
    *,
    domains: tuple[ResolvedDomain, ...],
    materials: Mapping[str, Material],
) -> ResolvedSectionBars | None:
    """Check that the bars lie in their hosts; None if not, with the reason in ``out``."""
    del index
    hosts = [d for d in domains if d.name in group.hosts]
    if len(hosts) < len(group.hosts):
        return None  # a host domain failed to resolve and was reported there
    ref: Ref = ("couplings", name)
    for host in hosts:
        problem = _host_problem(host)
        if problem is not None:
            out.error("coupling.host_type", (*ref, "hosts"), f"{host.name!r}: {problem}")
            return None
    lines = tuple(frozen(np.array(line, dtype=np.float64)) for line in group.lines)
    if not _check_inside(lines, hosts, out, ref):
        return None
    width = group.averaging_width
    gap = _spacing(lines)
    if width is not None and gap > width / 3.0:
        out.warning(
            "coupling.averaging_width",
            (*ref, "averaging_width"),
            f"the bars are {gap:g} apart, so an averaging width of {width:g} gives a strength that "
            "varies between them; use at least three times the distance",
        )
    stations = tuple(
        frozen(np.append(0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))))
        for line in lines
    )
    return ResolvedSectionBars(
        name=name,
        coupling=group,
        material=materials[group.material],
        section=cast("Bar", spec.sections[group.section]),  # checked by the spec rules
        bonds=_bonds(group, materials),
        lines=lines,
        stations=stations,
    )


def corner_loops(domain: ResolvedDomain) -> list[FloatArray]:
    """``(m, v, 2)`` corners in plan of the elements of a plate, per element type."""
    return [
        table.coordinates[:, : reference_cell(t).vertices, :2] for t, table in domain.blocks.items()
    ]


def in_plan(loops: list[FloatArray], points: FloatArray) -> BoolArray:
    """``(p,)`` whether points ``(p, 2)`` lie in any straight-sided convex element."""
    found = np.zeros(len(points), dtype=np.bool_)
    for corners in loops:
        edges = np.roll(corners, -1, axis=1) - corners
        lengths = np.linalg.norm(edges, axis=2)
        turn = np.sign(_cross(edges[:, 0], edges[:, 1]))
        for i, p in enumerate(points):
            if not found[i]:
                side = turn[:, None] * _cross(edges, p - corners) / lengths
                found[i] = bool(np.any(np.all(side >= -FACE_TOL * lengths, axis=1)))
    return found


def _cross(a: FloatArray, b: FloatArray) -> FloatArray:
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _spacing(lines: tuple[FloatArray, ...]) -> float:
    """The usual distance in plan from a bar to the next one beside it; 0 for a single bar."""
    middles: list[FloatArray] = []
    across: list[FloatArray] = []
    for line in lines:
        d = np.diff(line[:, :2], axis=0)
        lengths = np.linalg.norm(d, axis=1)
        i = int(lengths.argmax())
        middles.append(line[i, :2] + 0.5 * d[i])
        across.append(np.array([-d[i, 1], d[i, 0]]) / (lengths[i] or 1.0))
    if len(lines) == 1:
        return 0.0
    away = np.abs(np.einsum("jd,ijd->ij", np.array(across), np.array(middles)[:, None] - middles))
    away[away < FACE_TOL * float(away.max())] = np.inf  # bars in line, and each bar itself
    nearest = away.min(axis=0)
    return float(np.median(nearest)) if np.isfinite(nearest).all() else 0.0


def _bonds(group: EmbeddedBars, materials: Mapping[str, Material]) -> Mapping[str, Bond | None]:
    return MappingProxyType(
        {h: None if b is None else cast("Bond", materials[b]) for h, b in group.hosts.items()}
    )


def _host_problem(host: ResolvedDomain) -> str | None:
    if isinstance(host.section, BeamSection):
        return None
    if not isinstance(host.section, Plate) or host.section.t is None:
        return "bars need a host with a beam section, or a plate section with a thickness"
    z = np.concatenate([t.coordinates[:, :, 2].ravel() for t in host.blocks.values()])
    if np.ptp(z) > PLANE_TOL * max(1.0, float(np.abs(z).max())):
        return "bars in space need a plate at one height z"
    return None


def _check_inside(
    lines: tuple[FloatArray, ...], hosts: list[ResolvedDomain], out: Collector, ref: Ref
) -> bool:
    """Report ``coupling.outside`` for points of bars that lie in no host."""
    steps = np.linspace(0.0, 1.0, SAMPLES)[:, None]
    points: list[FloatArray] = []
    owner: list[IntArray] = []
    for i, line in enumerate(lines):
        pieces = [a + steps * (b - a) for a, b in pairwise(line)]
        points += pieces
        owner.append(np.full(len(pieces) * SAMPLES, i, dtype=np.intp))
    x = np.concatenate(points)
    inside = np.zeros(len(x), dtype=np.bool_)
    for host in hosts:
        rest = np.flatnonzero(~inside)
        if isinstance(host.section, BeamSection):
            inside[rest] = _in_beam(host, x[rest])
        else:
            inside[rest] = _in_plate(host, x[rest])
    if inside.all():
        return True
    bad = np.flatnonzero(~inside)
    lines_of = np.concatenate(owner)
    shown = [
        f"line {lines_of[i]} at {tuple(round(float(v), 6) for v in x[i])}" for i in bad[:MAX_POINTS]
    ]
    more = "" if len(bad) <= MAX_POINTS else ", and more"
    out.error(
        "coupling.outside",
        (*ref, "lines"),
        f"bars leave the hosts {[h.name for h in hosts]}: {', '.join(shown)}{more}",
    )
    return False


def _in_beam(host: ResolvedDomain, points: FloatArray) -> BoolArray:
    """Whether points lie in a beam.

    Next to the end of an element they may be past it by half the size of the section, so that a bar
    can go round the corner of a frame and end behind a support.
    """
    section = cast("BeamSection", host.section)
    found = np.zeros(len(points), dtype=np.bool_)
    for table in host.blocks.values():
        axes = beam_axes(table.coordinates, section, plane=host.formulation.plane)
        start = table.coordinates[:, 0]
        length = np.linalg.norm(table.coordinates[:, 1] - start, axis=1)
        for i, p in enumerate(points):
            local = np.einsum("mij,mj->mi", axes, p - start)
            reach = 0.5 * size(section.outline)
            near = np.flatnonzero((local[:, 0] >= -reach) & (local[:, 0] <= length + reach))
            for e in near[np.argsort(np.abs(local[near, 1]) + np.abs(local[near, 2]))]:
                x = float(np.clip(local[e, 0], 0.0, length[e]))
                here = cast("BeamSection", host.section_at(start[e] + x * axes[e, 0]))
                if here.contains(float(local[e, 1]), float(local[e, 2]) - here.offset):
                    found[i] = True
                    break
    return found


def _in_plate(host: ResolvedDomain, points: FloatArray) -> BoolArray:
    level = _level(next(iter(host.blocks.values())))
    found = in_plan(corner_loops(host), points[:, :2])
    for i in np.flatnonzero(found):
        plate = cast("Plate", host.section_at((*points[i, :2], level)))
        height = points[i, 2] - level - plate.offset
        found[i] = abs(height) <= cast("float", plate.t) * (0.5 + FACE_TOL)
    return found


def _level(table: ElementTable) -> float:
    return float(table.coordinates[0, 0, 2])
