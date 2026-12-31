"""`resolve()` and the `ResolvedModel` it returns (docs/21-resolved-model.md)."""

import logging
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import override

import numpy as np
from shapemesh import ElementType, Mesh

from fespec._repr import value_repr
from fespec.errors import ValidationError
from fespec.kinematics import Carrier, Dof
from fespec.registries import Registries
from fespec.registries import default as default_registries
from fespec.resolve.couplings import (
    ResolvedCoupling,
    ResolvedKinematicCoupling,
    resolve_couplings,
)
from fespec.resolve.dofs import DofLayout, build_layout
from fespec.resolve.domains import (
    ElementTable,
    ResolvedDomain,
    ResolvedOverlay,
    resolve_domains,
    resolve_overlays,
)
from fespec.resolve.embedded import ResolvedEmbeddedBars, warn_free_ends
from fespec.resolve.frames import ResolvedFrame, resolve_frames
from fespec.resolve.loads import ResolvedLoadCase, resolve_load_cases
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex
from fespec.resolve.section_bars import ResolvedSectionBars
from fespec.resolve.selection import entities
from fespec.resolve.supports import ResolvedSupports, resolve_supports
from fespec.resolve.topology import Topology, build_topology
from fespec.spec.couplings import KinematicCoupling
from fespec.spec.materials import Material
from fespec.spec.model import ModelSpec
from fespec.spec.selectors import Selector
from fespec.validation.collector import Collector
from fespec.validation.issues import ValidationReport
from fespec.validation.spec_rules import check_spec

__all__ = ["ResolvedModel", "design_materials", "resolve", "run_resolve"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ResolvedModel:
    """A spec bound to a mesh. Read only; all indices are zero-based rows.

    Attributes:
        spec: The spec, unchanged.
        mesh: The mesh, unchanged.
        index: Mesh-wide tables per element type and group lookups.
        nodes: ``(n, 3)`` node coordinates.
        node_tags: ``(n,)`` node tags, for reporting.
        domains: Domains in spec order.
        overlays: Overlays in spec order.
        couplings: Couplings fespec resolves, in spec order.
        topology: Shared edges, faces and cells, and each element's entity rows.
        dof_layout: Components per entity and global DOF numbering.
        frames: Resolved frames by name.
        supports: Fixed and prescribed DOFs, and local-frame projections.
        load_cases: Resolved load cases by name.
        combinations: Resolved combinations by name (loads carry their factors).
        report: Warnings found while resolving (no errors, or resolve would have raised).
        analysis: The analysis of this view (`for_analysis`), or None for the general model.
        materials: Materials by name as the consumer should use them: characteristic in the
            general model, the design values of the analysis's partial factor set in a view
            from `for_analysis`; derived defaults (`Material.with_defaults`) are filled in
            either way. Domains, overlays and embedded bars hold these too.

    The repr is a summary of counts and names; print a field to see more of it.
    """

    spec: ModelSpec
    mesh: Mesh
    index: MeshIndex
    nodes: FloatArray
    node_tags: IntArray
    domains: tuple[ResolvedDomain, ...]
    overlays: tuple[ResolvedOverlay, ...]
    couplings: tuple[ResolvedCoupling, ...]
    topology: Topology
    dof_layout: DofLayout
    frames: Mapping[str, ResolvedFrame]
    supports: ResolvedSupports
    load_cases: Mapping[str, ResolvedLoadCase]
    combinations: Mapping[str, ResolvedLoadCase]
    report: ValidationReport
    analysis: str | None = None
    materials: Mapping[str, Material] = MappingProxyType({})

    @override
    def __repr__(self) -> str:
        elements: dict[ElementType, int] = {}
        for _, element_type, table in self.elements():
            elements[element_type] = elements.get(element_type, 0) + table.count
        parts = {
            "nodes": str(len(self.nodes)),
            "elements": value_repr(elements),
            "domains": value_repr({d.name: d.count for d in self.domains}),
            "overlays": value_repr(tuple(o.name for o in self.overlays)),
            "couplings": value_repr(tuple(c.name for c in self.couplings)),
            "dofs": str(self.dof_layout.size),
            "restrained": str(len(self.supports.restrained)),
            "prescribed": str(len(self.supports.prescribed)),
            "frames": value_repr(tuple(self.frames)),
            "load_cases": value_repr(tuple(self.load_cases)),
            "combinations": value_repr(tuple(self.combinations)),
            "warnings": str(len(self.report.warnings)),
        }
        if self.analysis is not None:
            parts = {"analysis": repr(self.analysis), **parts}
        return "ResolvedModel(" + ", ".join(f"{k}={v}" for k, v in parts.items()) + ")"

    def elements(self) -> Iterator[tuple[ResolvedDomain, ElementType, ElementTable]]:
        """Every element table, as ``(domain, element_type, table)``, domains in spec order.

        Example::

            for domain, element_type, table in model.elements():
                xe = table.coordinates  # (m, k, 3)
        """
        for domain in self.domains:
            for element_type, table in domain.blocks.items():
                yield domain, element_type, table

    def loading(self, name: str | None = None) -> ResolvedLoadCase:
        """A load case or combination by name.

        With no name: the loading of this view's analysis, else of the only analysis,
        else the only load case when there are no combinations (docs/03-authoring.md defaults).

        Raises:
            KeyError: If the name is unknown or no default applies.
        """
        if name is None:
            name = self._default_loading()
        if name in self.load_cases:
            return self.load_cases[name]
        if name in self.combinations:
            return self.combinations[name]
        raise KeyError(name)

    def _default_loading(self) -> str:
        if self.analysis is not None:
            return self.spec.analyses[self.analysis].loading
        analyses = list(self.spec.analyses.values())
        if len(analyses) == 1:
            return analyses[0].loading
        if len(self.load_cases) == 1 and not self.combinations:
            return next(iter(self.load_cases))
        msg = "no default loading: name a load case or combination"
        raise KeyError(msg)

    def select(self, selector: Selector) -> dict[ElementType, ElementTable]:
        """Elements of the selector's dim, per element type, for any selector on the mesh.

        For post-processing and solver-side groups (a result section, a cut, an edge to
        report reactions on) without a spec item. Rows index the mesh-wide tables, as in
        domains; an empty dict means nothing of that dim is selected.

        Example::

            for element_type, table in model.select(Label("top_edge", 1)).items():
                xe = table.coordinates  # (m, k, 3)

        Raises:
            KeyError: If a label of the selector is not in the mesh in its dim.
        """
        missing = [
            (label.name, label.dim)
            for label in selector.labels()
            if (label.name, label.dim) not in self.index.groups
        ]
        if missing:
            msg = f"labels not in the mesh: {missing}"
            raise KeyError(msg)
        rows = self.index.element_rows(entities(selector, self.index))
        return {
            t: ElementTable(source=self.index.tables[t], rows=r)
            for t, r in rows.items()
            if self.index.tables[t].dim == selector.dim
        }

    def for_analysis(self, name: str) -> "ResolvedModel":
        """A view of this model for analysis ``name``, with design materials.

        The view shares every table and array with this model (mesh index, topology, DOF
        layout, supports, loads); only the materials on domains, overlays, embedded bars and
        ``materials`` change to ``f_d = f_k / gamma`` from the analysis's partial factor set,
        and ``loading()`` defaults to the analysis's loading. An analysis without
        ``factors`` gives the characteristic materials. Calling it on a view starts again from
        the spec, so factors never stack. Cheap: call it per result set.

        Example::

            model = fespec.resolve(spec, mesh)
            uls = model.for_analysis("uls")
            fc_d = uls.domain("beam").material.fc

        Raises:
            KeyError: If the spec has no analysis ``name``.
        """
        materials = design_materials(self.spec, name)
        domains = tuple(replace(d, material=materials[d.material_name]) for d in self.domains)
        overlays = tuple(
            o if o.material_name is None else replace(o, material=materials[o.material_name])
            for o in self.overlays
        )
        couplings = tuple(
            c.with_materials(materials)
            if isinstance(c, ResolvedEmbeddedBars | ResolvedSectionBars)
            else c
            for c in self.couplings
        )
        return replace(
            self,
            domains=domains,
            overlays=overlays,
            couplings=couplings,
            analysis=name,
            materials=MappingProxyType(materials),
        )

    @property
    def kinematic_couplings(self) -> tuple[ResolvedKinematicCoupling, ...]:
        """The kinematic couplings among ``couplings``, in spec order."""
        return tuple(c for c in self.couplings if isinstance(c, ResolvedKinematicCoupling))

    @property
    def embedded_bars(self) -> tuple[ResolvedEmbeddedBars, ...]:
        """The groups of embedded bars in discs and solids, in spec order."""
        return tuple(c for c in self.couplings if isinstance(c, ResolvedEmbeddedBars))

    @property
    def section_bars(self) -> tuple[ResolvedSectionBars, ...]:
        """The groups of embedded bars in beams and plates, in spec order. See `fespec.cuts`."""
        return tuple(c for c in self.couplings if isinstance(c, ResolvedSectionBars))

    def domain(self, name: str) -> ResolvedDomain:
        """The resolved domain called ``name``."""
        for domain in self.domains:
            if domain.name == name:
                return domain
        raise KeyError(name)


def run_resolve(
    spec: ModelSpec,
    mesh: Mesh,
    regs: Registries,
    out: Collector,
) -> ResolvedModel | None:
    """Run every stage, collecting issues; return None if spec-level errors stop it."""
    check_spec(spec, regs, out)
    if not out.report().ok:
        return None
    materials = {name: m.with_defaults() for name, m in spec.materials.items()}
    index = MeshIndex(mesh)
    domains = resolve_domains(spec, index, regs, out, materials=materials)
    overlays = resolve_overlays(spec, index, domains, regs, out, materials=materials)
    topology = build_topology(index, domains)
    couplings = resolve_couplings(spec, index, domains, out, materials=materials)
    points = [
        (np.array([c.point], dtype=np.intp), c.components)
        for c in couplings
        if isinstance(c, ResolvedKinematicCoupling)
    ]
    layout = build_layout(index, topology, domains, out, points)
    frames = resolve_frames(spec, index, topology, domains, out)
    complete = len(domains) == len(spec.domains) and len(points) == sum(
        isinstance(c, KinematicCoupling) for c in spec.couplings.values()
    )
    supports = resolve_supports(
        spec, index, topology, layout, frames, out=out, check_components=complete
    )
    bars = [c for c in couplings if isinstance(c, ResolvedEmbeddedBars)]
    if bars:
        held = _held_nodes(layout, supports, couplings, len(index.nodes))
        for group in bars:
            warn_free_ends(group, held, out)
    cases, combinations = resolve_load_cases(
        spec,
        index,
        domains,
        frames,
        out,
        topology=topology,
        extra=points,
        check_components=complete,
    )
    return ResolvedModel(
        spec=spec,
        mesh=mesh,
        index=index,
        nodes=index.nodes,
        node_tags=index.node_tags,
        domains=domains,
        overlays=overlays,
        couplings=couplings,
        topology=topology,
        dof_layout=layout,
        frames=MappingProxyType(frames),
        supports=supports,
        load_cases=cases,
        combinations=combinations,
        report=out.report(),
        materials=MappingProxyType(materials),
    )


def _held_nodes(
    layout: DofLayout,
    supports: ResolvedSupports,
    couplings: tuple[ResolvedCoupling, ...],
    n_nodes: int,
) -> dict[str, BoolArray]:
    """Per global translation, True on the nodes that a global support or a coupling holds."""
    supported = np.zeros(layout.size + 1, dtype=bool)  # the last entry is for missing DOFs (-1)
    supported[supports.restrained] = True
    supported[supports.prescribed] = True
    every = np.arange(n_nodes, dtype=np.intp)
    held: dict[str, BoolArray] = {}
    for comp in (Dof.UX, Dof.UY, Dof.UZ):
        held[comp] = supported[layout.dofs(Carrier.VERTEX, every, comp)].any(axis=1)
        for coupling in couplings:
            if isinstance(coupling, ResolvedKinematicCoupling) and comp in coupling.components:
                held[comp][coupling.nodes] = True
    return held


def design_materials(spec: ModelSpec, analysis: str) -> dict[str, Material]:
    """Materials by name with the partial factors of ``analysis`` applied (f_d = f_k / gamma).

    For a spec without a resolved model, e.g. a result file; with one, use
    `ResolvedModel.for_analysis`. Derived defaults are filled in first
    (`Material.with_defaults`, e.g. ``Concrete.Gc``); an analysis without ``factors`` gives
    these without factors.

    Args:
        spec: The spec.
        analysis: Name of an analysis in ``spec.analyses``.

    Raises:
        KeyError: If the spec has no analysis ``analysis``.
    """
    if analysis not in spec.analyses:
        known = ", ".join(sorted(spec.analyses)) or "none defined"
        msg = f"unknown analysis {analysis!r} (known: {known})"
        raise KeyError(msg)
    materials = {name: m.with_defaults() for name, m in spec.materials.items()}
    set_name = spec.analyses[analysis].factors
    if set_name is None:
        return materials
    factor_set = spec.factors[set_name]
    return {name: factor_set.design(name, m) for name, m in materials.items()}


def resolve(
    spec: ModelSpec,
    mesh: Mesh,
    *,
    registries: Registries | None = None,
) -> ResolvedModel:
    """Validate ``spec`` against ``mesh`` and return the resolved model.

    Logs each warning of the report, and one line with the size of the model and the time.

    Args:
        spec: The spec.
        mesh: The mesh it refers to.
        registries: Registries to look kinds up in; default `fespec.registries.default`.

    Raises:
        ValidationError: With every issue found, if there is any error.
    """
    start = time.perf_counter()
    out = Collector()
    model = run_resolve(spec, mesh, registries or default_registries, out)
    report = out.report()
    if model is None or not report.ok:
        raise ValidationError(report)
    for issue in report.warnings:
        logger.warning("%s", issue)
    logger.info(
        "resolved %d elements and %d DOFs, %d warnings, %.1f s",
        sum(table.count for _, _, table in model.elements()),
        model.dof_layout.size,
        len(report.warnings),
        time.perf_counter() - start,
    )
    return model
