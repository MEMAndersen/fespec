"""Resolve frames to axes (docs/17-boundary-conditions.md#frames)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import override

import numpy as np
from shapemesh import ElementType

from fespec._repr import compact_repr
from fespec.cells import reference_cell
from fespec.kinematics import Carrier
from fespec.resolve.domains import MAX_TAGS, ResolvedDomain
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex, frozen
from fespec.resolve.selection import select_rows
from fespec.resolve.topology import Topology
from fespec.spec.frames import Basis, Frame, Normal
from fespec.spec.model import ModelSpec
from fespec.validation.collector import Collector

__all__ = ["KINK_ANGLE", "ResolvedFrame", "resolve_frames"]

KINK_ANGLE = 30.0
"""Degrees between an element normal and the averaged node normal that triggers a warning."""
_TINY = 1e-12


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedFrame:
    """Axes of a frame. Rows of each ``(3, 3)`` matrix are ``un``, ``ut1``, ``ut2`` directions.

    Attributes:
        name: Frame name in the spec.
        nodes: Node rows the frame is defined at, sorted; None means everywhere (`Basis`).
        axes: ``(len(nodes), 3, 3)``, or ``(1, 3, 3)`` for a constant frame.
    """

    name: str
    nodes: IntArray | None
    axes: FloatArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    def covers(self, rows: IntArray) -> BoolArray:
        """Which of ``rows`` the frame is defined at."""
        if self.nodes is None:
            return np.ones(len(rows), dtype=bool)
        return np.isin(rows, self.nodes)

    def axes_at(self, rows: IntArray) -> FloatArray:
        """``(len(rows), 3, 3)`` axes; rows must be covered."""
        if self.nodes is None:
            return np.broadcast_to(self.axes[0], (len(rows), 3, 3))
        return self.axes[np.searchsorted(self.nodes, rows)]


def resolve_frames(
    spec: ModelSpec,
    index: MeshIndex,
    topology: Topology,
    domains: Sequence[ResolvedDomain],
    out: Collector,
) -> dict[str, ResolvedFrame]:
    """Resolve every frame in the spec; normals point away from the domains they bound."""
    frames: dict[str, ResolvedFrame] = {}
    needs_sides = any(isinstance(f, Normal) for f in spec.frames.values())
    sides = _Sides(index, topology, domains if needs_sides else ())
    for name, frame in spec.frames.items():
        resolved = _resolve(name, frame, index, sides, out)
        if resolved is not None:
            frames[name] = resolved
    return frames


def _resolve(
    name: str, frame: Frame, index: MeshIndex, sides: "_Sides", out: Collector
) -> ResolvedFrame | None:
    if isinstance(frame, Basis):
        axes = np.array(frame.axes, dtype=np.float64)
        return ResolvedFrame(name=name, nodes=None, axes=frozen(axes[None, :, :]))
    if isinstance(frame, Normal):
        return _normal(name, frame, index, sides, out)
    out.error("frame.kind", ("frames", name), f"fespec cannot resolve frame kind {frame.kind!r}")
    return None


def _normal(
    name: str, frame: Normal, index: MeshIndex, sides: "_Sides", out: Collector
) -> ResolvedFrame | None:
    ref = ("frames", name)
    rows = select_rows(frame.of, index, out, (*ref, "of"))
    if rows is None:
        return None
    types = list(rows)
    conn = [index.tables[t].connectivity[r] for t, r in rows.items()]
    x = index.nodes
    element_normals: list[FloatArray] = []
    for c in conn:
        if frame.of.dim == 2:
            # Corner nodes come first in every shapemesh element; quads use the diagonals.
            a, b = (x[c[:, 1]] - x[c[:, 0]], x[c[:, 2]] - x[c[:, 0]])
            if c.shape[1] in {4, 8, 9, 16, 25, 36}:
                a, b = (x[c[:, 2]] - x[c[:, 0]], x[c[:, 3]] - x[c[:, 1]])
            element_normals.append(np.cross(a, b))
        else:
            t = x[c[:, 1]] - x[c[:, 0]]
            if np.any(np.abs(t[:, 2]) > _TINY * (np.linalg.norm(t, axis=1) + _TINY)):
                out.error("frame.plane", (*ref, "of"), "a curve Normal frame needs a curve in XY")
                return None
            element_normals.append(np.column_stack((t[:, 1], -t[:, 0], np.zeros(len(t)))))
    if not _orient(
        name, frame, types=types, conn=conn, element_normals=element_normals, sides=sides, out=out
    ):
        return None
    nodes = np.unique(np.concatenate([c.ravel() for c in conn])).astype(np.intp)
    summed = np.zeros((len(x), 3))
    for c, n in zip(conn, element_normals, strict=True):
        for k in range(c.shape[1]):
            np.add.at(summed, c[:, k], n)
    normal = summed[nodes]
    length = np.linalg.norm(normal, axis=1)
    if np.any(length <= _TINY):
        out.error(
            "frame.degenerate",
            ref,
            "averaged normal is zero at some nodes (opposite normals cancel)",
            tags=tuple(int(t) for t in index.node_tags[nodes[length <= _TINY]][:20]),
        )
        return None
    normal /= length[:, None]
    if frame.flip:
        normal = -normal
    _kink_warning(
        name,
        conn,
        element_normals=element_normals,
        normal=normal,
        nodes=nodes,
        index=index,
        out=out,
    )
    e2 = (
        _tangent(normal, frame)
        if frame.of.dim == 2
        else np.column_stack((-normal[:, 1], normal[:, 0], np.zeros(len(normal))))
    )
    e3 = np.cross(normal, e2)
    axes = np.stack((normal, e2, e3), axis=1)
    return ResolvedFrame(name=name, nodes=frozen(nodes), axes=frozen(axes))


def _tangent(normal: FloatArray, frame: Normal) -> FloatArray:
    ref = np.array(frame.ref if frame.ref is not None else (1.0, 0.0, 0.0), dtype=np.float64)
    ref = np.broadcast_to(ref / np.linalg.norm(ref), normal.shape).copy()
    parallel = np.abs(np.einsum("ij,ij->i", ref, normal)) > 0.99
    ref[parallel] = (0.0, 1.0, 0.0)
    t: FloatArray = ref - np.einsum("ij,ij->i", ref, normal)[:, None] * normal
    unit: FloatArray = t / np.linalg.norm(t, axis=1)[:, None]
    return unit


def _kink_warning(
    name: str,
    conn: list[IntArray],
    *,
    element_normals: list[FloatArray],
    normal: FloatArray,
    nodes: IntArray,
    index: MeshIndex,
    out: Collector,
) -> None:
    worst = np.zeros(len(index.nodes))
    node_normal = np.zeros((len(index.nodes), 3))
    node_normal[nodes] = normal
    for c, n in zip(conn, element_normals, strict=True):
        unit = n / np.maximum(np.linalg.norm(n, axis=1), _TINY)[:, None]
        for k in range(c.shape[1]):
            cos = np.einsum("ij,ij->i", unit, node_normal[c[:, k]])
            np.maximum.at(worst, c[:, k], np.degrees(np.arccos(np.clip(np.abs(cos), -1, 1))))
    kinked = nodes[worst[nodes] > KINK_ANGLE]
    if len(kinked):
        out.warning(
            "frame.kink",
            ("frames", name),
            f"{len(kinked)} node(s) where element normals differ by more than {KINK_ANGLE} deg "
            "from the averaged normal; split the selector if this is a corner",
            tags=tuple(int(t) for t in index.node_tags[kinked][:20]),
        )


class _Sides:
    """Centroids of the domain elements on each side of every shared edge and face."""

    def __init__(
        self, index: MeshIndex, topology: Topology, domains: Sequence[ResolvedDomain]
    ) -> None:
        self.index = index
        self.topology = topology
        self.names = [d.name for d in domains]
        self.dims = {d.formulation.dim for d in domains}
        self._by: dict[Carrier, tuple[IntArray, FloatArray, IntArray]] = {}
        for carrier in (Carrier.EDGE, Carrier.FACE):
            ids: list[IntArray] = []
            centroids: list[FloatArray] = []
            owners: list[IntArray] = []
            for d, domain in enumerate(domains):
                for element_type, table in domain.blocks.items():
                    ents = topology.elements.get(element_type)
                    if ents is None:
                        continue
                    local = ents.edges if carrier is Carrier.EDGE else ents.faces
                    if local.shape[1] == 0 or (carrier is Carrier.EDGE) != (
                        domain.formulation.dim == 2
                    ):
                        continue
                    cell = reference_cell(element_type)
                    centroid = index.nodes[table.connectivity[:, : cell.vertices]].mean(axis=1)
                    found = local[table.rows]
                    keep = found >= 0
                    ids.append(found[keep])
                    centroids.append(np.repeat(centroid, found.shape[1], axis=0)[keep.ravel()])
                    owners.append(np.full(int(keep.sum()), d, dtype=np.intp))
            if ids:
                all_ids = np.concatenate(ids)
                order = np.argsort(all_ids, kind="stable")
                self._by[carrier] = (
                    all_ids[order],
                    np.concatenate(centroids)[order],
                    np.concatenate(owners)[order],
                )

    def find(
        self, carrier: Carrier, entities: IntArray, domain: int | None
    ) -> tuple[IntArray, FloatArray]:
        """Per entity: number of touching domain elements (of ``domain`` if set), one centroid."""
        count = np.zeros(len(entities), dtype=np.intp)
        centroid = np.zeros((len(entities), 3))
        found = self._by.get(carrier)
        if found is None:
            return count, centroid
        ids, centroids, owners = found
        if domain is not None:
            mine = owners == domain
            ids, centroids = ids[mine], centroids[mine]
        lo = np.searchsorted(ids, entities, side="left")
        hi = np.searchsorted(ids, entities, side="right")
        count = np.where(entities >= 0, hi - lo, 0).astype(np.intp)
        one = count == 1
        centroid[one] = centroids[lo[one]]
        return count, centroid


def _orient(
    name: str,
    frame: Normal,
    *,
    types: list[ElementType],
    conn: list[IntArray],
    element_normals: list[FloatArray],
    sides: _Sides,
    out: Collector,
) -> bool:
    """Turn each element normal away from the domain element it bounds, in place.

    Returns False after reporting ``frame.ambiguous`` or ``frame.outward_from``.
    """
    ref = ("frames", name)
    carrier = Carrier.EDGE if frame.of.dim == 1 else Carrier.FACE
    if frame.outward_from is not None and frame.outward_from not in sides.names:
        return False  # the domain failed to resolve and is already reported
    domain = None if frame.outward_from is None else sides.names.index(frame.outward_from)
    x = sides.index.nodes
    ok = True
    loose: list[IntArray] = []
    for element_type, c, n in zip(types, conn, element_normals, strict=True):
        verts = c[:, : reference_cell(element_type).vertices]
        if carrier is Carrier.FACE and verts.shape[1] != 3:
            entities = np.full(len(c), -1, dtype=np.intp)
        else:
            entities = sides.topology.lookup(carrier, verts)
        count, centroid = sides.find(carrier, entities, domain)
        if domain is not None:
            touching, _ = sides.find(carrier, entities, None)
            missing = (count == 0) & (touching > 0)
            if np.any(missing):
                ok = False
                out.error(
                    "frame.outward_from",
                    (*ref, "outward_from"),
                    f"{int(missing.sum())} element(s) of 'of' do not bound domain "
                    f"{frame.outward_from!r}",
                    tags=_element_tags(sides.index, c[missing]),
                )
        both = count > 1
        if np.any(both):
            ok = False
            where = "" if domain is None else f" of domain {frame.outward_from!r}"
            out.error(
                "frame.ambiguous",
                ref,
                f"{int(both.sum())} element(s) of 'of' have elements{where} on both sides; "
                "set outward_from to the domain the normal should point away from",
                tags=_element_tags(sides.index, c[both]),
            )
        one = count == 1
        inward = np.einsum("ij,ij->i", n, centroid - x[verts].mean(axis=1)) > 0.0
        n[one & inward] *= -1.0
        loose.append(c[count == 0, : verts.shape[1]].ravel())
    if frame.of.dim + 1 in sides.dims:
        free = np.concatenate(loose) if loose else np.empty(0, dtype=np.intp)
        if len(free):
            out.warning(
                "frame.no_host",
                ref,
                f"{len(np.unique(free))} node(s) of 'of' bound no domain element; the normal "
                "there follows the element winding",
                tags=tuple(int(t) for t in sides.index.node_tags[np.unique(free)][:MAX_TAGS]),
            )
    return ok


def _element_tags(index: MeshIndex, conn: IntArray) -> tuple[int, ...]:
    """Node tags of the first corner of some elements, for an issue."""
    return tuple(int(t) for t in index.node_tags[conn[:MAX_TAGS, 0]])
