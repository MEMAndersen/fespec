"""Resolve domains and overlays to element tables (docs/15-domains.md)."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np
from shapemesh import ElementType

from fespec.registries import Registries
from fespec.registry import Formulation
from fespec.resolve.mesh_index import IntArray, MeshIndex, frozen
from fespec.resolve.selection import select_rows
from fespec.spec._checks import JsonValue
from fespec.spec.domains import Overlay
from fespec.spec.materials import Material
from fespec.spec.model import ModelSpec
from fespec.spec.sections import Section
from fespec.targets import domain_selector, overlay_selector
from fespec.validation.collector import Collector

__all__ = [
    "MAX_TAGS",
    "PLANE_TOL",
    "ElementTable",
    "ResolvedDomain",
    "ResolvedOverlay",
    "resolve_domains",
    "resolve_overlays",
]

MAX_TAGS = 20
"""At most this many tags are listed in one issue."""
PLANE_TOL = 1e-9
"""Relative tolerance (to the mesh size) for the XY-plane check."""


@dataclass(frozen=True, slots=True, eq=False)
class ElementTable:
    """Elements of one type in one domain or overlay.

    Attributes:
        element_type: shapemesh element type.
        rows: ``(m,)`` rows into the mesh-wide table of this type (`MeshIndex.tables`).
        connectivity: ``(m, k)`` node rows.
        tags: ``(m,)`` element tags, for reporting.
        entity_tags: ``(m,)`` source shapemesh entity tag per element.
    """

    element_type: ElementType
    rows: IntArray
    connectivity: IntArray
    tags: IntArray
    entity_tags: IntArray

    @property
    def count(self) -> int:
        """Number of elements."""
        return len(self.rows)


@dataclass(frozen=True, slots=True, eq=False)
class ResolvedDomain:
    """A domain with its element tables and looked-up spec objects."""

    name: str
    formulation: Formulation
    material: Material
    section: Section | None
    options: Mapping[str, JsonValue]
    blocks: Mapping[ElementType, ElementTable]


@dataclass(frozen=True, slots=True, eq=False)
class ResolvedOverlay:
    """An overlay with its element tables, split by host domain.

    Attributes:
        name: Overlay name in the spec.
        overlay: The spec item.
        material: Its material, if it names one.
        blocks: Host domain name to element tables. Rows in each table are a subset of that
            domain's rows of the same type.
    """

    name: str
    overlay: Overlay
    material: Material | None
    blocks: Mapping[str, Mapping[ElementType, ElementTable]]


def _table(index: MeshIndex, element_type: ElementType, rows: IntArray) -> ElementTable:
    table = index.tables[element_type]
    return ElementTable(
        element_type=element_type,
        rows=rows,
        connectivity=frozen(table.connectivity[rows]),
        tags=frozen(table.tags[rows]),
        entity_tags=frozen(table.entity_tags[rows]),
    )


def _tags(table_tags: IntArray, rows: IntArray) -> tuple[int, ...]:
    return tuple(int(t) for t in table_tags[rows[:MAX_TAGS]])


def resolve_domains(
    spec: ModelSpec, index: MeshIndex, regs: Registries, out: Collector
) -> tuple[ResolvedDomain, ...]:
    """Resolve every domain; check accepted types, planarity, overlaps and gaps."""
    resolved: list[ResolvedDomain] = []
    owners: dict[ElementType, IntArray] = {}
    for d, (name, domain) in enumerate(spec.domains.items()):
        ref = ("domains", name)
        selector = domain_selector(domain, regs)
        material = spec.materials.get(domain.material)
        if selector is None or material is None:
            continue  # reported by spec rules
        formulation = regs.formulations.get(domain.formulation)
        section = spec.sections.get(domain.section) if domain.section else None
        rows = select_rows(selector, index, out, (*ref, "target"))
        if rows is None:
            continue
        for element_type, type_rows in rows.items():
            if element_type not in formulation.element_types:
                accepted = sorted(t.name for t in formulation.element_types)
                out.error(
                    "element_type.not_accepted",
                    (*ref, "target"),
                    f"{element_type.name} elements found; formulation {formulation.name!r} "
                    f"accepts {accepted}",
                    tags=_tags(index.tables[element_type].tags, type_rows),
                )
            owner = owners.setdefault(
                element_type, np.full(len(index.tables[element_type].tags), -1, dtype=np.intp)
            )
            _claim(owner, type_rows, d, spec, tags=index.tables[element_type].tags, out=out)
        blocks = {t: _table(index, t, r) for t, r in rows.items()}
        if formulation.plane == "xy":
            _check_plane(name, blocks, index, out)
        resolved.append(
            ResolvedDomain(
                name=name,
                formulation=formulation,
                material=material,
                section=section,
                options=domain.options,
                blocks=MappingProxyType(blocks),
            )
        )
    _check_gaps(resolved, owners, index, out)
    return tuple(resolved)


def _claim(
    owner: IntArray, rows: IntArray, d: int, spec: ModelSpec, *, tags: IntArray, out: Collector
) -> None:
    taken = owner[rows] >= 0
    if np.any(taken):
        names = list(spec.domains)
        others = sorted({names[int(i)] for i in np.unique(owner[rows][taken])})
        out.error(
            "domain.overlap",
            ("domains", names[d], "target"),
            f"overlaps domain(s) {others} on {int(taken.sum())} element(s)",
            tags=_tags(tags, rows[taken]),
        )
    owner[rows[~taken]] = d


def _check_plane(
    name: str, blocks: Mapping[ElementType, ElementTable], index: MeshIndex, out: Collector
) -> None:
    rows = index.node_rows({t: b.rows for t, b in blocks.items()})
    if not len(rows):
        return
    coords = index.nodes[rows]
    scale = max(float(np.ptp(index.nodes, axis=0).max()), 1.0)
    off = np.abs(coords[:, 2]) > PLANE_TOL * scale
    if np.any(off):
        out.error(
            "domain.plane",
            ("domains", name),
            f"formulation needs the XY plane; {int(off.sum())} node(s) have z != 0",
            tags=tuple(int(t) for t in index.node_tags[rows[off]][:MAX_TAGS]),
        )


def _check_gaps(
    resolved: list[ResolvedDomain],
    owners: dict[ElementType, IntArray],
    index: MeshIndex,
    out: Collector,
) -> None:
    dims = {d.formulation.dim for d in resolved}
    for element_type, table in index.tables.items():
        if table.dim not in dims:
            continue
        owner = owners.get(element_type)
        free = (
            np.arange(len(table.tags), dtype=np.intp)
            if owner is None
            else np.flatnonzero(owner < 0).astype(np.intp)
        )
        if len(free):
            out.error(
                "domain.gap",
                ("domains",),
                f"{len(free)} {element_type.name} element(s) of dim {table.dim} "
                "belong to no domain",
                tags=_tags(table.tags, free),
            )


def resolve_overlays(
    spec: ModelSpec,
    index: MeshIndex,
    domains: tuple[ResolvedDomain, ...],
    regs: Registries,
    out: Collector,
) -> tuple[ResolvedOverlay, ...]:
    """Resolve overlays, in spec order, and split them by accepting host domain."""
    resolved: list[ResolvedOverlay] = []
    for name, overlay in spec.overlays.items():
        ref = ("overlays", name)
        selector = overlay_selector(overlay, spec, regs)
        if selector is None:
            continue  # reported by spec rules
        rows = select_rows(selector, index, out, (*ref, "target"))
        if rows is None:
            continue
        blocks: dict[str, dict[ElementType, ElementTable]] = {}
        covered = {t: np.zeros(len(r), dtype=bool) for t, r in rows.items()}
        for domain in domains:
            if overlay.kind not in domain.formulation.overlay_kinds:
                continue
            for element_type, table in domain.blocks.items():
                if element_type not in rows:
                    continue
                inside = np.isin(rows[element_type], table.rows)
                covered[element_type] |= inside
                if np.any(inside):
                    host = blocks.setdefault(domain.name, {})
                    host[element_type] = _table(index, element_type, rows[element_type][inside])
        for element_type, hit in covered.items():
            if not np.all(hit):
                out.error(
                    "overlay.outside",
                    ref,
                    f"{int((~hit).sum())} element(s) lie in no domain that accepts "
                    f"{overlay.kind!r}",
                    tags=_tags(index.tables[element_type].tags, rows[element_type][~hit]),
                )
        material_name: object = getattr(overlay, "material", None)
        material = spec.materials.get(material_name) if isinstance(material_name, str) else None
        resolved.append(
            ResolvedOverlay(
                name=name,
                overlay=overlay,
                material=material,
                blocks=MappingProxyType({k: MappingProxyType(v) for k, v in blocks.items()}),
            )
        )
    return tuple(resolved)
