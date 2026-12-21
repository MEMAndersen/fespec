"""Resolve loads, load cases and combinations (docs/16-loads.md#resolved-form).

Resolve evaluates each load's distribution at the nodes of its target elements. It does not
integrate; `fespec.integrate` has an optional reference integrator for Lagrange elements.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import override

import numpy as np
from shapemesh import ElementType

from fespec._repr import compact_repr
from fespec.kinematics import CONJUGATE, Dof
from fespec.resolve.domains import ElementTable, ResolvedDomain
from fespec.resolve.frames import ResolvedFrame
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex, frozen
from fespec.resolve.paths import PathError, resolve_path
from fespec.resolve.selection import select_rows
from fespec.spec.loads import Constant, LinearAlongPath, Load, Per
from fespec.spec.model import ModelSpec
from fespec.targets import load_selector
from fespec.validation.collector import Collector
from fespec.validation.issues import Ref
from fespec.validation.spec_rules import LOCAL_COMPONENTS

__all__ = ["ResolvedLoad", "ResolvedLoadCase", "resolve_load_cases"]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedLoad:
    """One load on the elements of one type.

    Attributes:
        name: Load name in its case.
        case: Load case name.
        factor: Combination factor (1.0 in a plain case).
        elements: Target elements (``POINT1`` for point loads); shares the mesh-wide table,
            so ``element_type``, ``rows`` and ``connectivity`` copy nothing.
        values: ``(m, k, len(components))`` load intensity at the element nodes, in ``per``
            units and unfactored. Read only; a constant load is a broadcast view of one row.
        components: Load components, e.g. ``("fz",)``.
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
    extra: Sequence[tuple[IntArray, tuple[str, ...]]] = (),
    check_components: bool = True,
) -> tuple[Mapping[str, ResolvedLoadCase], Mapping[str, ResolvedLoadCase]]:
    """Resolve load cases, then combinations from them.

    ``extra`` adds ``(node rows, components)`` from couplings, as in `accepted_nodes`.
    ``check_components`` is False when some domain failed to resolve, so that missing
    components are not reported again as a consequence.
    """
    nodes_with = accepted_nodes(index, domains, extra)
    cases: dict[str, ResolvedLoadCase] = {}
    for case_name, case in spec.load_cases.items():
        roles: dict[str, list[ResolvedLoad]] = {"scaled": [], "constant": []}
        for role, loads in (("scaled", case.scaled), ("constant", case.constant)):
            for name, load in loads.items():
                ref = ("load_cases", case_name, role, name)
                ctx = _Ctx(
                    index=index,
                    frames=frames,
                    nodes_with=nodes_with,
                    out=out,
                    ref=ref,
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
    frames: Mapping[str, ResolvedFrame]
    nodes_with: Mapping[tuple[Per, str], IntArray]
    out: Collector
    ref: Ref
    check_components: bool


def _resolve_load(ctx: _Ctx, name: str, case: str, load: Load) -> list[ResolvedLoad]:
    index, out, ref = ctx.index, ctx.out, ctx.ref
    selector = load_selector(load)
    rows = select_rows(selector, index, out, (*ref, "target"))
    if rows is None:
        return []
    all_nodes = index.node_rows(rows)
    if ctx.check_components:
        _check_components(ctx, load, all_nodes)
    components = tuple(load.components)
    start = np.array([load.components[c] for c in components])
    resolved: list[ResolvedLoad] = []
    for element_type, type_rows in rows.items():
        elements = ElementTable(source=index.tables[element_type], rows=type_rows)
        values = _evaluate(ctx, load, elements.connectivity, components, start)
        if values is None:
            return []
        assert load.per is not None  # noqa: S101 - set by Load.__post_init__
        resolved.append(
            ResolvedLoad(
                name=name,
                case=case,
                factor=1.0,
                elements=elements,
                values=frozen(values),
                components=components,
                per=load.per,
                frame=load.frame,
            )
        )
    return resolved


def _check_components(ctx: _Ctx, load: Load, nodes: IntArray) -> None:
    for comp in load.components:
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
