"""Resolve supports to DOF indices (docs/17-boundary-conditions.md)."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import override

import numpy as np
from shapemesh import ElementType

from fespec._repr import compact_repr
from fespec.kinematics import Carrier, Dof
from fespec.resolve.dofs import DofLayout
from fespec.resolve.domains import MAX_TAGS
from fespec.resolve.frames import ResolvedFrame
from fespec.resolve.mesh_index import FloatArray, IntArray, MeshIndex, frozen
from fespec.resolve.selection import select_rows
from fespec.resolve.topology import Topology
from fespec.spec.model import ModelSpec
from fespec.spec.supports import Support
from fespec.validation.collector import Collector

__all__ = ["DIRECTION_TOL", "Projection", "ResolvedSupports", "resolve_supports"]

DIRECTION_TOL = 1e-12
"""Direction components below this need no DOF."""
HELD_TOL = 1e-9
"""A normal or tangent whose part outside the held directions is below this is held."""
_LOCAL_AXIS = {Dof.UN: 0, Dof.UT1: 1, Dof.UT2: 2}
_GLOBAL = (Dof.UX, Dof.UY, Dof.UZ)


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Projection:
    """A local-frame support on entities whose layout is global (Q13).

    One constraint row per entity slot: ``sum_k directions[i, k] * u[dofs[i, k]] = values[i]``.

    Attributes:
        support: Support name.
        component: The local component, e.g. ``"un"``.
        carrier: Carrier of the entities.
        entities: ``(m,)`` entity rows (node rows for vertices), one per constraint row.
        slots: ``(m,)`` slot of each row on its entity.
        dofs: ``(m, 3)`` global DOFs of ``ux uy uz``; -1 where the direction is zero.
        directions: ``(m, 3)`` unit directions in global axes. On edges and faces the frame is
            averaged over the entity's vertices.
        values: ``(m,)`` prescribed values (zero when restrained).
    """

    support: str
    component: str
    carrier: Carrier
    entities: IntArray
    slots: IntArray
    dofs: IntArray
    directions: FloatArray
    values: FloatArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedSupports:
    """All supports, merged.

    Attributes:
        restrained: Sorted unique DOFs held at zero.
        prescribed: Sorted unique DOFs with a prescribed value.
        prescribed_values: Values aligned with ``prescribed``.
        projections: Local-frame supports applied as constraint rows.
    """

    restrained: IntArray
    prescribed: IntArray
    prescribed_values: FloatArray
    projections: tuple[Projection, ...]

    @override
    def __repr__(self) -> str:
        return compact_repr(self)


@dataclass
class _Acc:
    restrained: list[IntArray]
    restrained_by: list[IntArray]
    pre: list[IntArray]
    pre_values: list[FloatArray]
    pre_by: list[IntArray]
    projections: list[Projection]


@dataclass(frozen=True, slots=True)
class _Ctx:
    index: MeshIndex
    topology: Topology
    layout: DofLayout
    out: Collector
    acc: _Acc
    check: bool
    lacking: list[tuple[str, tuple[int, ...]]]


@dataclass(frozen=True, slots=True)
class _Item:
    number: int
    name: str
    support: Support
    frame: ResolvedFrame | None
    comp: str
    value: float
    is_fixed: bool


def resolve_supports(
    spec: ModelSpec,
    index: MeshIndex,
    topology: Topology,
    layout: DofLayout,
    frames: dict[str, ResolvedFrame],
    *,
    out: Collector,
    check_components: bool = True,
) -> ResolvedSupports:
    """Resolve supports on every carrier, check components exist, and merge them.

    A support reaches the entities inside its target: corner nodes, edges and faces. For each
    carrier that carries the component somewhere, every target entity must carry it. A local
    component that a carrier lacks becomes a `Projection` on that carrier's global components.
    Global components hold the ``un ut1 ut2`` of edges and faces that lie in their directions.
    ``check_components=False`` skips the existence check, used when a domain failed to resolve.
    """
    ctx = _Ctx(index, topology, layout, out, _Acc([], [], [], [], [], []), check_components, [])
    for number, (name, support) in enumerate(spec.supports.items()):
        rows = select_rows(support.target, index, out, ("supports", name, "target"))
        if rows is None:
            continue
        frame = frames.get(support.frame) if support.frame else None
        values = [(c, 0.0, True) for c in support.restrained]
        values += [(c, v, False) for c, v in support.prescribed.items()]
        for comp, value, is_fixed in values:
            item = _Item(number, name, support, frame, comp, value, is_fixed)
            _apply(ctx, item, rows)
    return _merge(spec, ctx.acc, out)


def _apply(ctx: _Ctx, item: _Item, rows: Mapping[ElementType, IntArray]) -> None:
    reached = 0
    ctx.lacking.clear()
    for carrier, lay in ctx.layout.carriers.items():
        ents = ctx.topology.entities_in(carrier, rows, ctx.index)
        if lay.column(item.comp) >= 0:
            reached += _direct(ctx, item, carrier, ents)
        elif item.comp in _LOCAL_AXIS and any(lay.column(g) >= 0 for g in _GLOBAL):
            reached += _project(ctx, item, carrier, ents)
        elif item.comp in _GLOBAL and carrier in {Carrier.EDGE, Carrier.FACE}:
            reached += _along_axes(ctx, item, carrier, ents)
    if reached == 0 and not ctx.lacking:
        ctx.lacking.append(("the target carries no DOF of it", ()))
    if ctx.lacking and ctx.check and not item.support.skip_missing:
        tags = tuple(dict.fromkeys(t for _, ts in ctx.lacking for t in ts))
        ctx.out.error(
            "support.component_missing",
            ("supports", item.name),
            f"component {item.comp!r}: " + "; ".join(what for what, _ in ctx.lacking),
            tags=tags[:MAX_TAGS],
        )


def _missing(ctx: _Ctx, what: str, tags: tuple[int, ...] = ()) -> None:
    ctx.lacking.append((what, tags))


def _vertex_rows(ctx: _Ctx, carrier: Carrier, ents: IntArray) -> IntArray:
    """``(m, k)`` vertex rows of entities (k = 1 for vertices); cells are not supported."""
    if carrier is Carrier.VERTEX:
        return ents[:, None]
    if carrier is Carrier.EDGE:
        return ctx.topology.edges[ents]
    if carrier is Carrier.FACE:
        return ctx.topology.faces[ents]
    return np.empty((len(ents), 0), dtype=np.intp)


def _tags(ctx: _Ctx, carrier: Carrier, ents: IntArray) -> tuple[int, ...]:
    verts = np.unique(_vertex_rows(ctx, carrier, ents))
    return tuple(int(t) for t in ctx.index.node_tags[verts])


def _direct(ctx: _Ctx, item: _Item, carrier: Carrier, ents: IntArray) -> int:
    lay = ctx.layout.carriers[carrier]
    known = ents[ents >= 0]
    dofs = lay.dofs(known, item.comp)
    lacking = known[~np.any(dofs >= 0, axis=1)]
    if (ents < 0).any() or len(lacking):
        n = int((ents < 0).sum()) + len(lacking)
        _missing(
            ctx,
            f"{n} target {carrier.value}(s) do not carry it",
            _tags(ctx, carrier, lacking),
        )
    values = np.full(dofs.shape, item.value)
    if not item.is_fixed and item.comp in _LOCAL_AXIS and carrier in (Carrier.EDGE, Carrier.FACE):
        sign = _canonical_sign(ctx, item, carrier, known)
        if sign is None:
            return 1
        values *= sign[:, None]
    keep = dofs >= 0
    owner = np.full(int(keep.sum()), item.number, dtype=np.intp)
    if item.is_fixed:
        ctx.acc.restrained.append(dofs[keep])
        ctx.acc.restrained_by.append(owner)
    else:
        ctx.acc.pre.append(dofs[keep])
        ctx.acc.pre_values.append(values[keep])
        ctx.acc.pre_by.append(owner)
    return int(keep.sum())


def _frame_axes(ctx: _Ctx, item: _Item, carrier: Carrier, ents: IntArray) -> FloatArray | None:
    """Frame axes averaged over each entity's vertices; None (reported) if not covered."""
    frame = item.frame
    if frame is None:
        return None  # reported by spec rules (frame.required / ref.dangling) or frame resolve
    verts = _vertex_rows(ctx, carrier, ents)
    covered = frame.covers(verts.ravel()).reshape(verts.shape).all(axis=1)
    if not np.all(covered):
        ctx.out.error(
            "frame.not_covering",
            ("supports", item.name, "frame"),
            f"frame {frame.name!r} is not defined at {int((~covered).sum())} support "
            f"{carrier.value}(s)",
            tags=_tags(ctx, carrier, ents[~covered])[:MAX_TAGS],
        )
        return None
    axes = frame.axes_at(verts.ravel()).reshape(*verts.shape, 3, 3).mean(axis=1)
    norms = np.sqrt(np.einsum("mij,mij->mi", axes, axes))
    return axes / np.maximum(norms, DIRECTION_TOL)[:, :, None]


def _canonical_sign(ctx: _Ctx, item: _Item, carrier: Carrier, ents: IntArray) -> FloatArray | None:
    axes = _frame_axes(ctx, item, carrier, ents)
    if axes is None:
        return None
    nodes = ctx.index.nodes
    own = (
        ctx.topology.edge_axes(nodes) if carrier is Carrier.EDGE else ctx.topology.face_axes(nodes)
    )
    k = _LOCAL_AXIS[Dof(item.comp)]
    dot = np.einsum("mi,mi->m", axes[:, k, :], own[ents, k, :])
    return np.where(dot < 0.0, -1.0, 1.0)


def _along_axes(ctx: _Ctx, item: _Item, carrier: Carrier, ents: IntArray) -> int:
    """Hold the ``un ut1 ut2`` of edges and faces that point along the held global directions.

    Returns how many of them have a part along ``item.comp``. An axis with a part in a direction
    that the support leaves free cannot be held on its own; it stays free.
    """
    lay = ctx.layout.carriers[carrier]
    known = ents[ents >= 0]
    nodes = ctx.index.nodes
    local = [(comp, k) for comp, k in _LOCAL_AXIS.items() if lay.column(comp) >= 0]
    if not local or len(known) == 0:
        return 0
    own = (
        ctx.topology.edge_axes(nodes) if carrier is Carrier.EDGE else ctx.topology.face_axes(nodes)
    )
    support = item.support
    free = np.array([g not in support.restrained and g not in support.prescribed for g in _GLOBAL])
    moved = np.array([g in support.prescribed for g in _GLOBAL])
    given = np.array([support.prescribed.get(g, 0.0) for g in _GLOBAL])
    reached = 0
    for comp, k in local:
        axis = own[known, k, :]
        part = np.abs(axis) > HELD_TOL
        held = part[:, _GLOBAL.index(Dof(item.comp))] & ~(part & free).any(axis=1)
        dofs = lay.dofs(known[held], comp)
        keep = dofs >= 0
        prescribed = np.broadcast_to((part[held] & moved).any(axis=1)[:, None], dofs.shape)
        values = np.broadcast_to((axis[held] @ given)[:, None], dofs.shape)
        fixed, pre = keep & ~prescribed, keep & prescribed
        ctx.acc.restrained.append(dofs[fixed])
        ctx.acc.restrained_by.append(np.full(int(fixed.sum()), item.number, dtype=np.intp))
        ctx.acc.pre.append(dofs[pre])
        ctx.acc.pre_values.append(values[pre])
        ctx.acc.pre_by.append(np.full(int(pre.sum()), item.number, dtype=np.intp))
        reached += int(keep.sum())
    return reached


def _project(ctx: _Ctx, item: _Item, carrier: Carrier, ents: IntArray) -> int:
    lay = ctx.layout.carriers[carrier]
    known = ents[ents >= 0]
    carries = (lay.counts[known] > 0) if len(known) else np.empty(0, dtype=bool)
    known = known[carries]
    if len(known) == 0:
        return 0
    axes = _frame_axes(ctx, item, carrier, known)
    if axes is None:
        return 1
    directions = np.array(axes[:, _LOCAL_AXIS[Dof(item.comp)], :])
    count = int(lay.counts[known].max())
    rows_e: list[IntArray] = []
    rows_s: list[IntArray] = []
    rows_d: list[IntArray] = []
    rows_v: list[FloatArray] = []
    for slot in range(count):
        has_slot = lay.counts[known] > slot
        dofs = np.stack([lay.dofs(known, g)[:, slot] for g in _GLOBAL], axis=1)
        needed = np.abs(directions) > DIRECTION_TOL
        lacking = np.any(needed & (dofs < 0), axis=1) & has_slot
        if np.any(lacking):
            _missing(
                ctx,
                f"{int(lacking.sum())} {carrier.value}(s) lack a global "
                "component the frame direction needs",
                _tags(ctx, carrier, known[lacking]),
            )
        keep = has_slot & ~lacking
        rows_e.append(known[keep])
        rows_s.append(np.full(int(keep.sum()), slot, dtype=np.intp))
        rows_d.append(np.where(needed, dofs, -1)[keep].astype(np.intp))
        rows_v.append(np.where(needed, directions, 0.0)[keep])
    entities = np.concatenate(rows_e)
    ctx.acc.projections.append(
        Projection(
            support=item.name,
            component=item.comp,
            carrier=carrier,
            entities=frozen(entities.astype(np.intp)),
            slots=frozen(np.concatenate(rows_s)),
            dofs=frozen(np.concatenate(rows_d)),
            directions=frozen(np.concatenate(rows_v)),
            values=frozen(np.full(len(entities), item.value)),
        )
    )
    return len(entities)


def _merge(spec: ModelSpec, acc: _Acc, out: Collector) -> ResolvedSupports:
    names = list(spec.supports)
    empty_i = np.empty(0, dtype=np.intp)
    restrained = np.concatenate(acc.restrained) if acc.restrained else empty_i
    restrained_by = np.concatenate(acc.restrained_by) if acc.restrained_by else empty_i
    pre = np.concatenate(acc.pre) if acc.pre else empty_i
    pre_values = np.concatenate(acc.pre_values) if acc.pre_values else np.empty(0)
    pre_by = np.concatenate(acc.pre_by) if acc.pre_by else empty_i
    clash = np.isin(pre, restrained)
    if np.any(clash):
        who = sorted(
            {names[int(i)] for i in pre_by[clash]}
            | {names[int(i)] for i in restrained_by[np.isin(restrained, pre[clash])]}
        )
        out.error(
            "support.conflict",
            ("supports",),
            f"{int(clash.sum())} DOF(s) are both restrained and prescribed by supports {who}",
        )
    order = np.lexsort((pre_values, pre))
    pre, pre_values, pre_by = pre[order], pre_values[order], pre_by[order]
    same = pre[1:] == pre[:-1]
    differ = same & (pre_values[1:] != pre_values[:-1])
    if np.any(differ):
        bad = np.unique(pre[1:][differ])
        who = sorted({names[int(i)] for i in pre_by[np.isin(pre, bad)]})
        out.error(
            "support.conflict",
            ("supports",),
            f"{len(bad)} DOF(s) get different prescribed values from supports {who}",
        )
    unique = np.concatenate(([True], ~same)) if len(pre) else np.empty(0, dtype=bool)
    return ResolvedSupports(
        restrained=frozen(np.unique(restrained).astype(np.intp)),
        prescribed=frozen(pre[unique].astype(np.intp)),
        prescribed_values=frozen(pre_values[unique].astype(np.float64)),
        projections=tuple(acc.projections),
    )
