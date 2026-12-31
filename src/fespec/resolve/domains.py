"""Resolve domains and overlays to element tables (docs/15-domains.md)."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import cast, override

import numpy as np
import numpy.typing as npt
from shapemesh import ElementType

from fespec._repr import compact_repr, value_repr
from fespec.beams import parallel_to_up
from fespec.errors import SpecError
from fespec.registries import Registries
from fespec.registry import Formulation
from fespec.resolve.mesh_index import FloatArray, IntArray, MeshIndex, TypeTable, frozen
from fespec.resolve.selection import select_rows
from fespec.spec._checks import JsonValue
from fespec.spec.domains import BeamBars, Overlay, PlateBars, SmearedReinforcement, Taper
from fespec.spec.materials import Material
from fespec.spec.model import ModelSpec
from fespec.spec.sections import Bar, BeamSection, Plate, Section, blend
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
IN_PLANE_TOL = 1e-9
"""Largest z part of the unit direction of reinforcement that lies in the XY plane."""


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ElementTable:
    """Elements of one type in one domain or overlay: rows into a shared mesh-wide table.

    Only ``rows`` is stored; ``connectivity``, ``tags``, ``entity_tags`` and ``coordinates``
    are gathered from ``source`` on first access and cached, so domains and overlays never
    copy mesh data they are not asked for.

    Attributes:
        source: The mesh-wide table of this element type (`MeshIndex.tables`), shared.
        rows: ``(m,)`` rows into ``source``; ascending in domains and overlays.
    """

    source: TypeTable
    rows: IntArray
    _cache: dict[str, np.ndarray] = field(
        default_factory=dict[str, np.ndarray], init=False, repr=False
    )

    @override
    def __repr__(self) -> str:
        return f"ElementTable({self.element_type.name}, count={self.count})"

    @property
    def element_type(self) -> ElementType:
        """Shapemesh element type."""
        return self.source.element_type

    @property
    def count(self) -> int:
        """Number of elements."""
        return len(self.rows)

    @property
    def connectivity(self) -> IntArray:
        """``(m, k)`` node rows."""
        return self._gather("connectivity", self.source.connectivity)

    @property
    def tags(self) -> IntArray:
        """``(m,)`` element tags, for reporting."""
        return self._gather("tags", self.source.tags)

    @property
    def entity_tags(self) -> IntArray:
        """``(m,)`` source shapemesh entity tag per element."""
        return self._gather("entity_tags", self.source.entity_tags)

    @property
    def coordinates(self) -> FloatArray:
        """``(m, k, 3)`` node coordinates per element."""
        cached = self._cache.get("coordinates")
        if cached is None:
            cached = frozen(self.source.nodes[self.connectivity])
            self._cache["coordinates"] = cached
        return cast("FloatArray", cached)

    def subset(self, mask: npt.NDArray[np.bool_] | IntArray) -> "ElementTable":
        """A table of the selected elements: a boolean mask or positions into this table."""
        return ElementTable(source=self.source, rows=frozen(self.rows[mask]))

    def _gather(self, key: str, array: IntArray) -> IntArray:
        cached = self._cache.get(key)
        if cached is None:
            cached = frozen(array[self.rows])
            self._cache[key] = cached
        return cast("IntArray", cached)


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedDomain:
    """A domain with its element tables and looked-up spec objects.

    ``material`` is the characteristic material, or the design material in a view from
    `ResolvedModel.for_analysis`; ``material_name`` is its key in ``spec.materials`` either
    way. ``section`` is the first one of a `Taper`, which has the same kind and ``up`` all along;
    its dimensions come from `section_at`. The repr names the formulation instead of printing it,
    and gives each table as a count.
    """

    name: str
    formulation: Formulation
    material: Material
    material_name: str
    section: Section | None
    options: Mapping[str, JsonValue]
    blocks: Mapping[ElementType, ElementTable]
    taper: Taper | None = None
    taper_sections: tuple[Section, ...] = ()

    def section_at(self, point: Sequence[float] | FloatArray) -> Section | None:
        """The section at a point of the domain, also for one that varies."""
        if self.taper is None:
            return self.section
        i, t = self.taper.locate([float(x) for x in point])
        return blend(self.taper_sections[i], self.taper_sections[i + 1], t)

    @override
    def __repr__(self) -> str:
        counts = value_repr({t: table.count for t, table in self.blocks.items()})
        return (
            f"ResolvedDomain(name={self.name!r}, formulation={self.formulation.name!r}, "
            f"material={self.material!r}, section={self.section!r}, "
            f"options={value_repr(self.options)}, blocks={counts}"
            + (")" if self.taper is None else f", taper={self.taper!r})")
        )

    @property
    def count(self) -> int:
        """Number of elements over all element types."""
        return sum(table.count for table in self.blocks.values())


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedOverlay:
    """An overlay with its element tables, split by host domain.

    Attributes:
        name: Overlay name in the spec.
        overlay: The spec item.
        material: Its material, if it names one (design values in an analysis view).
        material_name: Its key in ``spec.materials``, if it names one.
        blocks: Host domain name to element tables. Rows in each table are a subset of that
            domain's rows of the same type.
        section: Its section, if it names one, e.g. the bar of `BeamBars`.
    """

    name: str
    overlay: Overlay
    material: Material | None
    material_name: str | None
    blocks: Mapping[str, Mapping[ElementType, ElementTable]]
    section: Section | None = None

    @override
    def __repr__(self) -> str:
        return compact_repr(self)


def _table(index: MeshIndex, element_type: ElementType, rows: IntArray) -> ElementTable:
    return ElementTable(source=index.tables[element_type], rows=rows)


def _tags(table_tags: IntArray, rows: IntArray) -> tuple[int, ...]:
    return tuple(int(t) for t in table_tags[rows[:MAX_TAGS]])


def resolve_domains(
    spec: ModelSpec,
    index: MeshIndex,
    regs: Registries,
    out: Collector,
    *,
    materials: Mapping[str, Material] | None = None,
) -> tuple[ResolvedDomain, ...]:
    """Resolve every domain; check accepted types, planarity, overlaps and gaps.

    ``materials`` replaces ``spec.materials`` by name, e.g. with filled-in defaults.
    """
    materials = spec.materials if materials is None else materials
    resolved: list[ResolvedDomain] = []
    owners: dict[ElementType, IntArray] = {}
    for d, (name, domain) in enumerate(spec.domains.items()):
        ref = ("domains", name)
        selector = domain_selector(domain, regs)
        material = materials.get(domain.material)
        if selector is None or material is None:
            continue  # reported by spec rules
        formulation = regs.formulations.get(domain.formulation)
        taper = domain.section if isinstance(domain.section, Taper) else None
        names = (domain.section,) if taper is None else taper.sections
        sections = tuple(
            s for n in names if n is not None for s in [spec.sections.get(str(n))] if s
        )
        section = sections[0] if sections else None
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
        if isinstance(section, BeamSection):
            _check_axes(name, section, blocks, out)
        resolved.append(
            ResolvedDomain(
                name=name,
                formulation=formulation,
                material=material,
                material_name=domain.material,
                section=section,
                options=domain.options,
                blocks=MappingProxyType(blocks),
                taper=taper,
                taper_sections=() if taper is None else sections,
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


def _check_axes(
    name: str,
    section: BeamSection,
    blocks: Mapping[ElementType, ElementTable],
    out: Collector,
) -> None:
    """The section's ``up`` must not run along a beam."""
    for table in blocks.values():
        along = parallel_to_up(table.coordinates, section)
        if np.any(along):
            out.error(
                "section.up",
                ("domains", name, "section"),
                f"up {section.up} runs along {int(along.sum())} element(s), so it does not "
                "say where the top of the section is",
                tags=_tags(table.tags, np.flatnonzero(along).astype(np.intp)),
            )


type _Hosts = Sequence[tuple[ResolvedDomain, Mapping[ElementType, ElementTable]]]
"""Domains with the elements of an overlay in them."""


def _check_overlay(
    name: str,
    overlay: Overlay,
    section: Section | None,
    hosts: _Hosts,
    out: Collector,
) -> None:
    """Reinforcement must fit in the domains that it lies in."""
    if isinstance(overlay, BeamBars) and isinstance(section, Bar):
        _check_bars(name, overlay, section, hosts, out)
    elif isinstance(overlay, PlateBars):
        _check_plate_bars(name, overlay, hosts, out)
    elif isinstance(overlay, SmearedReinforcement):
        _check_direction(name, overlay, [domain for domain, _ in hosts], out)


def _sections(
    domain: ResolvedDomain, blocks: Mapping[ElementType, ElementTable]
) -> Iterable[Section | None]:
    """The sections at the nodes of some elements of a domain; one if it does not vary."""
    if domain.taper is None:
        return [domain.section]
    coordinates = [t.coordinates.reshape(-1, 3) for t in blocks.values()]
    points: FloatArray = np.unique(np.concatenate(coordinates), axis=0)
    return dict.fromkeys(domain.section_at(p) for p in points)


def _check_bars(name: str, bars: BeamBars, bar: Bar, hosts: _Hosts, out: Collector) -> None:
    """The bars must lie in the section of every beam they are in, all along it."""
    for host, blocks in hosts:
        for section in _sections(host, blocks):
            if not isinstance(section, BeamSection):
                continue
            try:
                points = bars.place.positions(section, bar.count)
            except SpecError as exc:
                msg = f"domain {host.name!r}: {exc}"
                out.error("overlay.position", ("overlays", name, "place"), msg)
                break
            outside = [p for p in points if not section.contains(*p)]
            if outside:
                y, z = outside[0]
                out.error(
                    "overlay.position",
                    ("overlays", name, "place"),
                    f"{len(outside)} of {bar.count} bar(s) lie outside the section of domain "
                    f"{host.name!r}, the first at y = {y:g}, z = {z:g} from its middle",
                )
                break


def _check_plate_bars(name: str, bars: PlateBars, hosts: _Hosts, out: Collector) -> None:
    """The bars must lie in the thickness of every plate they are in."""
    for host, blocks in hosts:
        sizes = [s.t if isinstance(s, Plate) else None for s in _sections(host, blocks)]
        thickness = min((t for t in sizes if t is not None), default=None)
        if thickness is None:
            msg = f"domain {host.name!r} has no plate section with a thickness to place the bars in"
        elif bars.distance >= thickness:
            msg = (
                f"the bars lie outside domain {host.name!r}: {bars.distance:g} from the "
                f"{bars.face}, and the plate is {thickness:g} thick"
            )
        else:
            continue
        out.error("overlay.position", ("overlays", name, "distance"), msg)


def _check_direction(
    name: str, layer: SmearedReinforcement, hosts: list[ResolvedDomain], out: Collector
) -> None:
    """A layer in a solid needs a direction, and one in the XY plane must lie in that plane."""
    for host in hosts:
        if host.formulation.dim == 3 and layer.direction is None:
            msg = f"domain {host.name!r} is a solid, so the bars need direction=(x, y, z)"
        elif host.formulation.plane == "xy" and abs(layer.axis[2]) > IN_PLANE_TOL:
            msg = f"the bars leave the XY plane of domain {host.name!r}"
        else:
            continue
        out.error("overlay.direction", ("overlays", name, "direction"), msg)


def _check_gaps(
    resolved: list[ResolvedDomain],
    owners: dict[ElementType, IntArray],
    index: MeshIndex,
    out: Collector,
) -> None:
    """Report uncovered elements of the highest dim any domain uses.

    Lower-dim domains (bars in a disc, shells in a solid) cover only part of their dim by
    nature, so their dim is not checked; its boundary lines stay free for supports and loads.
    """
    if not resolved:
        return
    top = max(d.formulation.dim for d in resolved)
    for element_type, table in index.tables.items():
        if table.dim != top:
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
    *,
    materials: Mapping[str, Material] | None = None,
) -> tuple[ResolvedOverlay, ...]:
    """Resolve overlays, in spec order, and split them by accepting host domain.

    ``materials`` replaces ``spec.materials`` by name, e.g. with filled-in defaults.
    """
    materials = spec.materials if materials is None else materials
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
                    host[element_type] = ElementTable(
                        source=table.source, rows=frozen(rows[element_type][inside])
                    )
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
        material = materials.get(material_name) if isinstance(material_name, str) else None
        section_name: object = getattr(overlay, "section", None)
        section = spec.sections.get(section_name) if isinstance(section_name, str) else None
        hosts = [(d, blocks[d.name]) for d in domains if d.name in blocks]
        _check_overlay(name, overlay, section, hosts, out)
        resolved.append(
            ResolvedOverlay(
                name=name,
                overlay=overlay,
                material=material,
                material_name=material_name if isinstance(material_name, str) else None,
                blocks=MappingProxyType({k: MappingProxyType(v) for k, v in blocks.items()}),
                section=section,
            )
        )
    return tuple(resolved)
