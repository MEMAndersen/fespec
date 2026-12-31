"""Resolve couplings (docs/18-couplings.md)."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import override

from fespec._repr import compact_repr
from fespec.resolve.domains import MAX_TAGS, ResolvedDomain
from fespec.resolve.embedded import ResolvedEmbeddedBars, resolve_embedded_bars
from fespec.resolve.mesh_index import FloatArray, IntArray, MeshIndex, frozen
from fespec.resolve.section_bars import (
    ResolvedSectionBars,
    is_section_host,
    resolve_section_bars,
)
from fespec.resolve.selection import select_rows
from fespec.spec.couplings import Coupling, EmbeddedBars, KinematicCoupling
from fespec.spec.materials import Material
from fespec.spec.model import ModelSpec
from fespec.targets import point_selector
from fespec.validation.collector import Collector
from fespec.validation.issues import Ref

__all__ = [
    "ResolvedCoupling",
    "ResolvedKinematicCoupling",
    "resolve_couplings",
]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedKinematicCoupling:
    """Target nodes tied rigidly to one point node.

    Attributes:
        name: Coupling name in the spec.
        coupling: The spec item.
        point: Node row of the coupling point.
        nodes: ``(n,)`` sorted node rows of the target, without the point node.
        offsets: ``(n, 3)`` position of each target node relative to the point,
            ``x_node - x_point``; the lever arms of the rigid constraint.
        components: Components the point node carries in the DOF layout.
    """

    name: str
    coupling: KinematicCoupling
    point: int
    nodes: IntArray
    offsets: FloatArray
    components: tuple[str, ...]

    @override
    def __repr__(self) -> str:
        return compact_repr(self)


type ResolvedCoupling = ResolvedKinematicCoupling | ResolvedEmbeddedBars | ResolvedSectionBars


def resolve_couplings(
    spec: ModelSpec,
    index: MeshIndex,
    domains: tuple[ResolvedDomain, ...],
    out: Collector,
    *,
    materials: Mapping[str, Material] | None = None,
) -> tuple[ResolvedCoupling, ...]:
    """Resolve fespec's coupling kinds. Other registered kinds are left to the consumer.

    ``materials`` replaces ``spec.materials`` by name, e.g. with filled-in defaults.
    """
    materials = spec.materials if materials is None else materials
    resolved: list[ResolvedCoupling] = []
    for name, coupling in spec.couplings.items():
        ref = ("couplings", name)
        if isinstance(coupling, KinematicCoupling):
            item = _kinematic(name, coupling, index, out, ref)
            if item is not None:
                resolved.append(item)
        elif isinstance(coupling, EmbeddedBars) and _in_sections(coupling, domains):
            bars = resolve_section_bars(
                name, coupling, spec, index, out, domains=domains, materials=materials
            )
            if bars is not None:
                resolved.append(bars)
        elif isinstance(coupling, EmbeddedBars):
            group = resolve_embedded_bars(
                name, coupling, spec, index, out, domains=domains, materials=materials
            )
            if group is not None:
                resolved.append(group)
        else:
            _unresolved(coupling, out, ref)
    return tuple(resolved)


def _in_sections(group: EmbeddedBars, domains: tuple[ResolvedDomain, ...]) -> bool:
    return any(is_section_host(d) for d in domains if d.name in group.hosts)


def _unresolved(coupling: Coupling, out: Collector, ref: Ref) -> None:
    out.warning(
        "coupling.unresolved",
        ref,
        f"fespec does not resolve coupling kind {coupling.kind!r}; the consumer must",
    )


def _kinematic(
    name: str, coupling: KinematicCoupling, index: MeshIndex, out: Collector, ref: Ref
) -> ResolvedKinematicCoupling | None:
    point_rows = select_rows(point_selector(coupling), index, out, (*ref, "point"))
    target_rows = select_rows(coupling.target, index, out, (*ref, "target"))
    if point_rows is None or target_rows is None:
        return None
    points = index.node_rows(point_rows)
    if len(points) != 1:
        out.error(
            "coupling.point",
            (*ref, "point"),
            f"point must select exactly one node, got {len(points)}",
            tags=tuple(int(t) for t in index.node_tags[points[:MAX_TAGS]]),
        )
        return None
    point = int(points[0])
    nodes = index.node_rows(target_rows)
    nodes = nodes[nodes != point]
    return ResolvedKinematicCoupling(
        name=name,
        coupling=coupling,
        point=point,
        nodes=frozen(nodes),
        offsets=frozen(index.nodes[nodes] - index.nodes[point]),
        components=coupling.components,
    )
