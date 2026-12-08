"""`resolve()` and the `ResolvedModel` it returns (docs/21-resolved-model.md)."""

from collections.abc import Iterator
from dataclasses import dataclass

from shapemesh import ElementType, Mesh

from fespec.errors import ValidationError
from fespec.registries import Registries
from fespec.registries import default as default_registries
from fespec.resolve.domains import (
    ElementTable,
    ResolvedDomain,
    ResolvedOverlay,
    resolve_domains,
    resolve_overlays,
)
from fespec.resolve.mesh_index import FloatArray, IntArray, MeshIndex
from fespec.resolve.selection import select_rows
from fespec.spec.model import ModelSpec
from fespec.targets import load_selector
from fespec.validation.collector import Collector
from fespec.validation.issues import ValidationReport
from fespec.validation.spec_rules import check_spec

__all__ = ["ResolvedModel", "resolve", "run_resolve"]


@dataclass(frozen=True, slots=True, eq=False)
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
        report: Warnings found while resolving (no errors, or resolve would have raised).
    """

    spec: ModelSpec
    mesh: Mesh
    index: MeshIndex
    nodes: FloatArray
    node_tags: IntArray
    domains: tuple[ResolvedDomain, ...]
    overlays: tuple[ResolvedOverlay, ...]
    report: ValidationReport

    def elements(self) -> Iterator[tuple[ResolvedDomain, ElementType, ElementTable]]:
        """Every element table, as ``(domain, element_type, table)``, domains in spec order.

        Example::

            for domain, element_type, table in model.elements():
                xe = table.coordinates  # (m, k, 3)
        """
        for domain in self.domains:
            for element_type, table in domain.blocks.items():
                yield domain, element_type, table

    def domain(self, name: str) -> ResolvedDomain:
        """The resolved domain called ``name``."""
        for domain in self.domains:
            if domain.name == name:
                return domain
        raise KeyError(name)


def run_resolve(
    spec: ModelSpec, mesh: Mesh, regs: Registries, out: Collector
) -> ResolvedModel | None:
    """Run every stage, collecting issues; return None if spec-level errors stop it."""
    check_spec(spec, regs, out)
    if not out.report().ok:
        return None
    index = MeshIndex(mesh)
    domains = resolve_domains(spec, index, regs, out)
    overlays = resolve_overlays(spec, index, domains, regs, out)
    _check_targets(spec, index, out)
    return ResolvedModel(
        spec=spec,
        mesh=mesh,
        index=index,
        nodes=index.nodes,
        node_tags=index.node_tags,
        domains=domains,
        overlays=overlays,
        report=out.report(),
    )


def _check_targets(spec: ModelSpec, index: MeshIndex, out: Collector) -> None:
    """Supports and loads must select something (full resolve comes in S5 and S6)."""
    for name, support in spec.supports.items():
        ref = ("supports", name, "target")
        select_rows(support.target, index, out, ref)
    for case_name, case in spec.load_cases.items():
        for role, loads in (("scaled", case.scaled), ("constant", case.constant)):
            for load_name, load in loads.items():
                ref = ("load_cases", case_name, role, load_name, "target")
                select_rows(load_selector(load), index, out, ref)


def resolve(spec: ModelSpec, mesh: Mesh, *, registries: Registries | None = None) -> ResolvedModel:
    """Validate ``spec`` against ``mesh`` and return the resolved model.

    Raises:
        ValidationError: With every issue found, if there is any error.
    """
    out = Collector()
    model = run_resolve(spec, mesh, registries or default_registries, out)
    report = out.report()
    if model is None or not report.ok:
        raise ValidationError(report)
    return model
