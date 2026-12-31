"""Resolve loads, load cases and combinations (docs/16-loads.md#resolved-form).

A pressure becomes ``fx fy fz`` here, along the normal of each element at each of its nodes.

Resolve evaluates each load's distribution at the nodes of its target elements. It does not
integrate; `fespec.integrate` has an optional reference integrator for Lagrange elements.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache
from types import MappingProxyType
from typing import override

import numpy as np
from shapemesh import ElementType

from fespec._repr import compact_repr
from fespec._shapes import SHAPES, node_normals
from fespec.cells import reference_cell
from fespec.kinematics import CONJUGATE, Carrier, Dof, LoadComp
from fespec.resolve.domains import ElementTable, ResolvedDomain
from fespec.resolve.frames import ResolvedFrame
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex, frozen
from fespec.resolve.paths import PathError, resolve_path
from fespec.resolve.selection import select_rows
from fespec.resolve.sides import Sides
from fespec.resolve.topology import Topology
from fespec.spec.loads import WEIGHTS, Constant, LinearAlongPath, Load, Per
from fespec.spec.model import ModelSpec
from fespec.targets import load_selector
from fespec.validation.collector import Collector
from fespec.validation.issues import Ref
from fespec.validation.spec_rules import LOCAL_COMPONENTS

_GLOBAL = (LoadComp.FX, LoadComp.FY, LoadComp.FZ)
_NORMAL_TOL = 1e-12
"""A pressure has no component along an axis whose part of every unit normal is below this."""

__all__ = ["ResolvedLoad", "ResolvedLoadCase", "resolve_load_cases"]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedLoad:
    """One load on the elements of one type. Self weight has one for each domain and type.

    Attributes:
        name: Load name in its case.
        case: Load case name.
        factor: Combination factor (1.0 in a plain case).
        elements: Target elements (``POINT1`` for point loads); shares the mesh-wide table,
            so ``element_type``, ``rows`` and ``connectivity`` copy nothing.
        values: ``(m, k, len(components))`` load intensity at the element nodes, in ``per``
            units and unfactored. Read only; a constant load is a broadcast view of one row.
        components: Load components, e.g. ``("fz",)``. A pressure in the spec is resolved to those
            of ``fx fy fz`` that its normals have, and self weight to the forces it gives.
        per: Measure of ``values``.
        frame: Frame name for ``fn ft1 ft2``, or None for global axes.
    """

    name: str
    case: str
    factor: float
    elements: ElementTable
    values: FloatArray
    components: tuple[str, ...]
    per: Per
    frame: str | None

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    @property
    def element_type(self) -> ElementType:
        """Target element type."""
        return self.elements.element_type

    @property
    def rows(self) -> IntArray:
        """``(m,)`` rows into the mesh-wide table of ``element_type``."""
        return self.elements.rows

    @property
    def connectivity(self) -> IntArray:
        """``(m, k)`` node rows."""
        return self.elements.connectivity


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedLoadCase:
    """Scaled and constant loads of a load case or a combination.

    For a combination, the loads of every term appear with that term's factor; FELA keeps the
    scaled/constant split per term.
    """

    name: str
    scaled: tuple[ResolvedLoad, ...]
    constant: tuple[ResolvedLoad, ...]

    @override
    def __repr__(self) -> str:
        return compact_repr(self)


def resolve_load_cases(
    spec: ModelSpec,
    index: MeshIndex,
    domains: tuple[ResolvedDomain, ...],
    frames: Mapping[str, ResolvedFrame],
    out: Collector,
    *,
    topology: Topology,
    extra: Sequence[tuple[IntArray, tuple[str, ...]]] = (),
    check_components: bool = True,
) -> tuple[Mapping[str, ResolvedLoadCase], Mapping[str, ResolvedLoadCase]]:
    """Resolve load cases, then combinations from them.

    ``topology`` tells which side of its target a pressure acts from.
    ``extra`` adds ``(node rows, components)`` from couplings, as in `accepted_nodes`.
    ``check_components`` is False when some domain failed to resolve, so that missing
    components are not reported again as a consequence.
    """
    nodes_with = accepted_nodes(index, domains, extra)

    @cache
    def sides() -> Sides:
        return Sides(index, topology, domains)

    cases: dict[str, ResolvedLoadCase] = {}
    for case_name, case in spec.load_cases.items():
        roles: dict[str, list[ResolvedLoad]] = {"scaled": [], "constant": []}
        for role, loads in (("scaled", case.scaled), ("constant", case.constant)):
            for name, load in loads.items():
                ref = ("load_cases", case_name, role, name)
                ctx = _Ctx(
                    index=index,
                    domains=domains,
                    frames=frames,
                    nodes_with=nodes_with,
                    out=out,
                    ref=ref,
                    sides=sides,
                    check_components=check_components,
                )
                roles[role] += _resolve_load(ctx, name, case_name, load)
        cases[case_name] = ResolvedLoadCase(
            name=case_name, scaled=tuple(roles["scaled"]), constant=tuple(roles["constant"])
        )
    combinations: dict[str, ResolvedLoadCase] = {}
    for name, combination in spec.combinations.items():
        scaled: list[ResolvedLoad] = []
        constant: list[ResolvedLoad] = []
        for case_name, factor in combination.factors.items():
            case = cases.get(case_name)
            if case is None:
                continue  # reported by spec rules
            scaled += [_factored(load, factor) for load in case.scaled]
            constant += [_factored(load, factor) for load in case.constant]
        combinations[name] = ResolvedLoadCase(
            name=name, scaled=tuple(scaled), constant=tuple(constant)
        )
    return MappingProxyType(cases), MappingProxyType(combinations)


def accepted_nodes(
    index: MeshIndex,
    domains: tuple[ResolvedDomain, ...],
    extra: Sequence[tuple[IntArray, tuple[str, ...]]] = (),
) -> dict[tuple[Per, str], IntArray]:
    """Per load measure and component, the sorted node rows that accept it.

    A node accepts the load components its domains' formulations accept for that measure,
    plus, for point loads, the conjugates of ``extra`` node components (kinematic coupling
    points).
    """
    found: dict[tuple[Per, str], list[IntArray]] = {}
    for rows, comps in extra:
        for comp in comps:
            if comp in Dof:
                found.setdefault((Per.POINT, CONJUGATE[Dof(comp)]), []).append(rows)
    for domain in domains:
        nodes = index.node_rows({t: b.rows for t, b in domain.blocks.items()})
        for per in Per:
            for comp in domain.formulation.accepted_loads(per):
                found.setdefault((per, comp), []).append(nodes)
    return {c: np.unique(np.concatenate(v)).astype(np.intp) for c, v in found.items()}


def _factored(load: ResolvedLoad, factor: float) -> ResolvedLoad:
    return replace(load, factor=load.factor * factor)


@dataclass(frozen=True, slots=True)
class _Ctx:
    index: MeshIndex
    domains: tuple[ResolvedDomain, ...]
    frames: Mapping[str, ResolvedFrame]
    nodes_with: Mapping[tuple[Per, str], IntArray]
    out: Collector
    ref: Ref
    sides: Callable[[], Sides]
    check_components: bool


def _resolve_load(ctx: _Ctx, name: str, case: str, load: Load) -> list[ResolvedLoad]:
    index, out, ref = ctx.index, ctx.out, ctx.ref
    selector = load_selector(load)
    rows = select_rows(selector, index, out, (*ref, "target"))
    if rows is None:
        return []
    if load.into is not None and load.into not in ctx.sides().names:
        return []  # the domain failed to resolve and is already reported
    if load.components.keys() <= WEIGHTS.keys():
        return _self_weight(ctx, name, case, load, rows)
    components = tuple(load.components)
    pressure = LoadComp.PRESSURE in components
    if ctx.check_components and not pressure:
        _check_components(ctx, load, components, index.node_rows(rows))
    start = np.array([load.components[c] for c in components])
    resolved: list[ResolvedLoad] = []
    for element_type, type_rows in rows.items():
        elements = ElementTable(source=index.tables[element_type], rows=type_rows)
        values = _evaluate(ctx, load, elements.connectivity, components, start)
        if values is None:
            return []
        acting = components
        if pressure:
            normals = _outward_normals(ctx, load, elements)
            if normals is None:
                return []
            has = np.abs(normals).max(axis=(0, 1)) > _NORMAL_TOL
            acting = tuple(c for c, on in zip(_GLOBAL, has, strict=True) if on)
            values = -values * normals[:, :, has]
            if ctx.check_components:
                _check_components(ctx, load, acting, index.node_rows({element_type: type_rows}))
        assert load.per is not None  # noqa: S101 - set by Load.__post_init__
        resolved.append(
            ResolvedLoad(
                name=name,
                case=case,
                factor=1.0,
                elements=elements,
                values=frozen(values),
                components=acting,
                per=load.per,
                frame=load.frame,
            )
        )
    return resolved


def _self_weight(
    ctx: _Ctx, name: str, case: str, load: Load, rows: Mapping[ElementType, IntArray]
) -> list[ResolvedLoad]:
    """The weight of the target elements, as forces that are constant in each domain.

    Reports ``weight.material``, ``weight.section`` and ``weight.domain``.
    """
    assert load.per is not None  # noqa: S101 - set by Load.__post_init__
    acting = tuple(str(WEIGHTS[comp]) for comp in load.components)
    left = dict(rows)
    resolved: list[ResolvedLoad] = []
    for domain in ctx.domains:
        is_reported = False
        size = _weight_per_measure(domain, load.per)
        for element_type, table in domain.blocks.items():
            if element_type not in left:
                continue
            mine = np.isin(left[element_type], table.rows)
            if not np.any(mine):
                continue
            elements = ElementTable(source=table.source, rows=left[element_type][mine])
            left[element_type] = left[element_type][~mine]
            if isinstance(size, tuple):
                if not is_reported:
                    ctx.out.error(size[0], (*ctx.ref, "target"), size[1])
                is_reported = True
                continue
            if ctx.check_components:
                nodes = ctx.index.node_rows({element_type: elements.rows})
                _check_components(ctx, load, acting, nodes)
            weights = _node_weights(domain, elements, size, load.per)
            force = weights[..., None] * np.array(list(load.components.values()))
            shape = (*elements.connectivity.shape, len(acting))
            resolved.append(
                ResolvedLoad(
                    name=name,
                    case=case,
                    factor=1.0,
                    elements=elements,
                    values=np.broadcast_to(force, shape),
                    components=acting,
                    per=load.per,
                    frame=None,
                )
            )
    count = sum(len(rest) for rest in left.values())
    if count and ctx.check_components:
        ctx.out.error(
            "weight.domain",
            (*ctx.ref, "target"),
            f"{count} element(s) of the target lie in no domain, so they have no self weight",
        )
    return resolved


def _node_weights(
    domain: ResolvedDomain, elements: ElementTable, size: float, per: Per
) -> FloatArray:
    """Weight per measure at the nodes ``(m, k)``, or ``(1, 1)`` when it is the same everywhere.

    With a taper it is exact at the nodes and linear between them.
    """
    first = None if domain.section is None else domain.section.volume
    if domain.taper is None or per is Per.VOLUME or not first:
        return np.full((1, 1), size)
    points = elements.coordinates.reshape(-1, 3)
    sections = [domain.section_at(p) for p in points]
    volumes = np.array([0.0 if s is None else s.volume or 0.0 for s in sections])
    return volumes.reshape(elements.connectivity.shape) * (size / first)


def _weight_per_measure(domain: ResolvedDomain, per: Per) -> float | tuple[str, str]:
    """Weight per length, area or volume of a domain, or the code and text of what is missing."""
    unit_weight: float | None = getattr(domain.material, "unit_weight", None)
    if unit_weight is None:
        return (
            "weight.material",
            f"material {domain.material_name!r} of domain {domain.name!r} has no unit_weight",
        )
    if per is Per.VOLUME:
        return unit_weight
    volume = None if domain.section is None else domain.section.volume
    if volume is None:
        return (
            "weight.section",
            f"the section of domain {domain.name!r} gives no thickness or area for self weight",
        )
    return unit_weight * volume


def _outward_normals(ctx: _Ctx, load: Load, elements: ElementTable) -> FloatArray | None:
    """``(m, k, 3)`` unit normals of each element at its nodes, out of the domain it bounds.

    Returns None after reporting ``pressure.element``, ``pressure.plane`` or ``pressure.side``.
    """
    ref = (*ctx.ref, "target")
    if elements.element_type not in SHAPES:
        ctx.out.error(
            "pressure.element", ref, f"no pressure on {elements.element_type.name} elements yet"
        )
        return None
    x = ctx.index.nodes[elements.connectivity]
    carrier = Carrier.EDGE if elements.source.dim == 1 else Carrier.FACE
    if carrier is Carrier.EDGE and np.ptp(x[:, :, 2], axis=1).max() > 0.0:
        ctx.out.error("pressure.plane", ref, "a pressure on a curve needs a curve in the XY plane")
        return None
    corners = elements.connectivity[:, : reference_cell(elements.element_type).vertices]
    entities = ctx.sides().topology.lookup(carrier, corners)
    domain = None if load.into is None else ctx.sides().names.index(load.into)
    count, centroid = ctx.sides().find(carrier, entities, domain)
    bad = count != 1
    if np.any(bad):
        if ctx.check_components:
            _report_side(ctx, load, count, elements.connectivity)
        return None
    normals = node_normals(elements.element_type, x)
    inward = np.einsum("mx,mx->m", normals.mean(axis=1), centroid - x.mean(axis=1)) > 0.0
    normals[inward] *= -1.0
    return normals


def _report_side(ctx: _Ctx, load: Load, count: IntArray, conn: IntArray) -> None:
    where = "a domain" if load.into is None else f"domain {load.into!r}"
    for bad, what in (
        (count == 0, f"do not bound {where}, so a pressure has no side to push from"),
        (count > 1, f"have elements of {where} on both sides; set into to the one to push into"),
    ):
        if np.any(bad):
            ctx.out.error(
                "pressure.side",
                (*ctx.ref, "target" if load.into is None else "into"),
                f"{int(bad.sum())} element(s) of the target {what}",
                tags=tuple(int(t) for t in ctx.index.node_tags[conn[bad, 0]][:20]),
            )


def _check_components(ctx: _Ctx, load: Load, components: tuple[str, ...], nodes: IntArray) -> None:
    for comp in components:
        if comp in LOCAL_COMPONENTS and load.frame is not None:
            frame = ctx.frames.get(load.frame)
            if frame is not None and not np.all(frame.covers(nodes)):
                ctx.out.error(
                    "frame.not_covering",
                    (*ctx.ref, "frame"),
                    f"frame {load.frame!r} is not defined at every load node",
                )
            continue
        assert load.per is not None  # noqa: S101 - set by Load.__post_init__
        accepted = ctx.nodes_with.get((load.per, comp), np.empty(0, dtype=np.intp))
        has = np.isin(nodes, accepted)
        if not np.all(has):
            ctx.out.error(
                "load.component_missing",
                (*ctx.ref, "components"),
                f"{int((~has).sum())} load node(s) lie in no domain accepting {str(comp)!r} "
                f"per {load.per.value}",
                tags=tuple(int(t) for t in ctx.index.node_tags[nodes[~has]][:20]),
            )


def _evaluate(
    ctx: _Ctx, load: Load, conn: IntArray, components: tuple[str, ...], start: FloatArray
) -> FloatArray | None:
    shape = (*conn.shape, len(components))
    distribution = load.distribution
    if isinstance(distribution, Constant):
        return np.broadcast_to(start, shape)  # read-only view, one row of storage
    if isinstance(distribution, LinearAlongPath):
        end = np.array([distribution.end.get(c, load.components[c]) for c in components])
        try:
            path = resolve_path(ctx.index.nodes, conn, distribution.path_start)
        except PathError as exc:
            ctx.out.error(exc.code, (*ctx.ref, "distribution"), str(exc))
            return None
        s = _arc_length(ctx.index.nodes, conn, path.order, path.reversed, path.corner_s)
        t = (s / path.length)[:, :, None]
        return (1.0 - t) * start + t * end
    ctx.out.error(
        "distribution.kind",
        (*ctx.ref, "distribution"),
        f"fespec cannot evaluate distribution kind {distribution.kind!r}",
    )
    return None


def _arc_length(
    nodes: FloatArray,
    conn: IntArray,
    order: IntArray,
    flipped: BoolArray,
    corner_s: FloatArray,
) -> FloatArray:
    """Arc length at every element node; interior nodes use the straight distance."""
    s = np.empty(conn.shape)
    first: IntArray = conn[order, 0]
    second: IntArray = conn[order, 1]
    near = first.copy()
    near[flipped] = second[flipped]
    s0 = corner_s[:-1]
    for k in range(conn.shape[1]):
        s[order, k] = s0 + np.linalg.norm(nodes[conn[order, k]] - nodes[near], axis=1)
    return s
