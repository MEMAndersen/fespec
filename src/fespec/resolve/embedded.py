"""Resolve embedded bars to segments in host elements (docs/18-couplings.md)."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import cast, override

import numpy as np
from shapemesh import ElementType, Segments, segment_polylines

from fespec._repr import compact_repr
from fespec.cells import corner_weights
from fespec.kinematics import Dof
from fespec.resolve.domains import MAX_TAGS, ElementTable, ResolvedDomain
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex, frozen
from fespec.spec.couplings import BarEnd, EmbeddedBars
from fespec.spec.materials import Bond, Material
from fespec.spec.model import ModelSpec
from fespec.spec.sections import Bar
from fespec.validation.collector import Collector
from fespec.validation.issues import Ref

__all__ = ["BarHosts", "ResolvedEmbeddedBars", "resolve_embedded_bars", "warn_free_ends"]

MAX_PARTS = 5
"""At most this many parts of bars are listed in one issue."""
TIP_TOL = 1e-6
"""Shape function values and direction components below this count as zero at a bar tip."""


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class BarHosts:
    """Bar segments and their host elements of one type in one domain, one row per pair.

    A segment along an element boundary has a row for every host element it touches, possibly
    in several tables. Exactly one row per segment is ``primary``: use ``subset(primary)`` to
    put each segment in one host.

    Attributes:
        segments: ``(n,)`` segment of each pair, a row into the arrays of the group.
        elements: The host element of each pair, in the same order; elements repeat when a
            bar has several segments in them.
        xi: ``(n, 2, dim)`` parametric coordinates of the segment start and end in the host,
            on Gmsh's reference elements (triangle corners (0, 0), (1, 0), (0, 1)). Hosts count
            as straight-sided.
        primary: ``(n,)`` True on the first host of each segment.
    """

    segments: IntArray
    elements: ElementTable
    xi: FloatArray
    primary: BoolArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    def subset(self, mask: BoolArray | IntArray) -> "BarHosts":
        """The selected pairs: a boolean mask or positions."""
        return BarHosts(
            segments=frozen(self.segments[mask]),
            elements=self.elements.subset(mask),
            xi=frozen(self.xi[mask]),
            primary=frozen(self.primary[mask]),
        )


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedEmbeddedBars:
    """A group of bars split into straight segments that each lie in one host element.

    Bar ``b`` has the segments ``offsets[b]:offsets[b + 1]``. They run from its first point to its
    last without gaps: each segment ends where the next one starts. ``material`` and ``bonds``
    hold design values in a view from `ResolvedModel.for_analysis`.

    Attributes:
        name: Coupling name in the spec.
        coupling: The spec item, with ``start`` and ``end``.
        material: The material of the bars.
        section: The section of each bar.
        bonds: Host domain name to its bond, or None for a bond without limit.
        offsets: ``(n_bars + 1,)`` first segment of each bar, and the number of segments.
        bars: ``(s,)`` bar of each segment, a position in ``coupling.lines``.
        points: ``(s, 2, 3)`` start and end of each segment.
        lengths: ``(s,)`` segment lengths.
        stations: ``(s, 2)`` distance from the start of the bar to the segment start and end.
        pieces: ``(s,)`` straight piece of the polyline each segment lies on.
        blocks: Host domain name to segments and host elements per element type.
    """

    name: str
    coupling: EmbeddedBars = field(repr=False)  # may hold hundreds of lines
    material: Material
    section: Bar
    bonds: Mapping[str, Bond | None]
    offsets: IntArray
    bars: IntArray
    points: FloatArray
    lengths: FloatArray
    stations: FloatArray
    pieces: IntArray
    blocks: Mapping[str, Mapping[ElementType, BarHosts]]

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    @property
    def n_bars(self) -> int:
        """Number of bars."""
        return len(self.offsets) - 1

    @property
    def n_segments(self) -> int:
        """Number of segments over all bars."""
        return len(self.lengths)

    @property
    def bond_strengths(self) -> FloatArray:
        """``(s,)`` bond strength of each segment, infinite without a limit.

        A segment between two hosts takes the lower strength.
        """
        strengths = np.full(self.n_segments, np.inf)
        for host, tables in self.blocks.items():
            bond = self.bonds[host]
            if bond is not None:
                for pairs in tables.values():
                    np.minimum.at(strengths, pairs.segments, bond.fb)
        return frozen(strengths)

    def with_materials(self, materials: Mapping[str, Material]) -> "ResolvedEmbeddedBars":
        """This group with its material and bonds looked up in ``materials`` by name."""
        return replace(
            self,
            material=materials[self.coupling.material],
            bonds=_bonds(self.coupling, materials),
        )


def resolve_embedded_bars(
    name: str,
    group: EmbeddedBars,
    spec: ModelSpec,
    index: MeshIndex,
    out: Collector,
    *,
    domains: tuple[ResolvedDomain, ...],
    materials: Mapping[str, Material],
) -> ResolvedEmbeddedBars | None:
    """Split the bars by host element; None if that fails, with the reason in ``out``."""
    hosts = [d for d in domains if d.name in group.hosts]
    if len(hosts) < len(group.hosts):
        return None  # a host domain failed to resolve and was reported there
    segments = _segments(group, hosts, index, out, ("couplings", name))
    if segments is None:
        return None
    owner = segments.polyline.astype(np.intp)
    offsets = np.searchsorted(owner, np.arange(len(group.lines) + 1)).astype(np.intp)
    lengths = segments.lengths
    ends = np.cumsum(lengths)
    ends -= np.concatenate(([0.0], ends))[offsets[owner]]
    return ResolvedEmbeddedBars(
        name=name,
        coupling=group,
        material=materials[group.material],
        section=cast("Bar", spec.sections[group.section]),  # checked by the spec rules
        bonds=_bonds(group, materials),
        offsets=frozen(offsets),
        bars=frozen(owner),
        points=segments.points,
        lengths=frozen(lengths),
        stations=frozen(np.stack([ends - lengths, ends], axis=1)),
        pieces=frozen(segments.piece.astype(np.intp)),
        blocks=_blocks(segments, hosts),
    )


def _bonds(group: EmbeddedBars, materials: Mapping[str, Material]) -> Mapping[str, Bond | None]:
    return MappingProxyType(
        {h: None if b is None else cast("Bond", materials[b]) for h, b in group.hosts.items()}
    )


def _segments(
    group: EmbeddedBars, hosts: list[ResolvedDomain], index: MeshIndex, out: Collector, ref: Ref
) -> Segments | None:
    rows: dict[ElementType, list[IntArray]] = {}
    for domain in hosts:
        for element_type, table in domain.blocks.items():
            rows.setdefault(element_type, []).append(table.rows)
    try:
        segments = segment_polylines(
            index.mesh,
            [np.array(line) for line in group.lines],
            {t: np.concatenate(r) for t, r in rows.items()},
        )
    except ValueError as exc:
        out.error("coupling.host_type", (*ref, "hosts"), str(exc))
        return None
    outside = np.flatnonzero(segments.outside)
    if len(outside):
        parts = [
            f"line {segments.polyline[i]} from "
            + " to ".join(str(tuple(round(float(x), 6) for x in p)) for p in segments.points[i])
            for i in outside[:MAX_PARTS]
        ]
        more = "" if len(outside) <= MAX_PARTS else f" and {len(outside) - MAX_PARTS} more"
        length = float(segments.lengths[outside].sum())
        out.error(
            "coupling.outside",
            (*ref, "lines"),
            f"a length of {length:.6g} lies outside the hosts {list(group.hosts)}: "
            f"{', '.join(parts)}{more}",
        )
        return None
    return segments


def _blocks(
    segments: Segments, hosts: list[ResolvedDomain]
) -> Mapping[str, Mapping[ElementType, BarHosts]]:
    first = np.zeros(len(segments.host_rows), dtype=bool)
    first[segments.host_offsets[:-1]] = True  # the first pair of each segment is primary
    owner = np.repeat(np.arange(len(segments), dtype=np.intp), segments.host_counts)
    blocks: dict[str, Mapping[ElementType, BarHosts]] = {}
    for domain in hosts:
        tables: dict[ElementType, BarHosts] = {}
        for element_type, table in domain.blocks.items():
            pick = np.flatnonzero(
                (segments.host_types == element_type.value)
                & np.isin(segments.host_rows, table.rows)
            )
            if len(pick):
                rows = segments.host_rows[pick].astype(np.intp)
                tables[element_type] = BarHosts(
                    segments=frozen(owner[pick]),
                    elements=ElementTable(source=table.source, rows=frozen(rows)),
                    xi=frozen(segments.host_xi[pick, :, : table.source.dim].copy()),
                    primary=frozen(first[pick]),
                )
        if tables:
            blocks[domain.name] = MappingProxyType(tables)
    return MappingProxyType(blocks)


def warn_free_ends(
    group: ResolvedEmbeddedBars, held: Mapping[str, BoolArray], out: Collector
) -> None:
    """Warn about free ends where a support or coupling holds the host along the bar.

    A free end has no stress, so such a bar gives nothing to the support or coupling; most often
    it was meant to go on, e.g. across a symmetry line.

    Args:
        group: The bars.
        held: Per global translation, True on the nodes a support or coupling holds.
        out: Gets the ``coupling.free_end`` warnings.
    """
    for side, end in enumerate((group.coupling.start, group.coupling.end)):
        if end is not BarEnd.FREE:
            continue
        segments = group.offsets[:-1] if side == 0 else group.offsets[1:] - 1
        lines = sorted(_held_tips(group, segments, side, held))
        if lines:
            shown = ", ".join(str(i) for i in lines[:MAX_TAGS])
            more = "" if len(lines) <= MAX_TAGS else f" and {len(lines) - MAX_TAGS} more"
            name = ("start", "end")[side]
            out.warning(
                "coupling.free_end",
                ("couplings", group.name, name),
                f"free {name} on a supported or coupled edge (lines {shown}{more}): the bar force "
                "is zero there; use BarEnd.ANCHORED or Continued(coupling) if the bar goes on",
            )


def _held_tips(
    group: ResolvedEmbeddedBars, segments: IntArray, side: int, held: Mapping[str, BoolArray]
) -> set[int]:
    """Bars whose tip lies on vertices that are all held in a direction the bar pulls in.

    Nodes are checked, not edges: a tip inside an element whose corners are all held, where two
    held edges meet, is found too.
    """
    vectors = group.points[:, 1] - group.points[:, 0]
    pulls = np.abs(vectors) > TIP_TOL * group.lengths[:, None]
    found: set[int] = set()
    for tables in group.blocks.values():
        for element_type, pairs in tables.items():
            tips = pairs.subset(pairs.primary & np.isin(pairs.segments, segments))
            weights = corner_weights(element_type, tips.xi[:, side])
            corners = tips.elements.connectivity[:, : weights.shape[1]]
            for axis, comp in enumerate((Dof.UX, Dof.UY, Dof.UZ)):
                if comp in held:
                    on_held = (held[comp][corners] | (weights < TIP_TOL)).all(axis=1)
                    hit = tips.segments[on_held & pulls[tips.segments, axis]]
                    found.update(group.bars[hit].tolist())
    return found
