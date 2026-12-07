"""The `validate` entry point."""

from shapemesh import Mesh

from fespec.registries import Registries
from fespec.registries import default as default_registries
from fespec.resolve.model import run_resolve
from fespec.spec.model import ModelSpec
from fespec.validation.collector import Collector
from fespec.validation.issues import ValidationReport
from fespec.validation.spec_rules import check_spec

__all__ = ["validate"]


def validate(
    spec: ModelSpec, mesh: Mesh | None = None, *, registries: Registries | None = None
) -> ValidationReport:
    """Check a spec, and the mesh if given, and return every issue; never raises for them.

    Args:
        spec: The spec to check.
        mesh: If given, also run the mesh stage (labels, coverage, element types, ...).
        registries: Registries to look kinds up in; default `fespec.registries.default`.

    Returns:
        The report. ``report.ok`` is False if any error was found.
    """
    regs = registries or default_registries
    out = Collector()
    if mesh is None:
        check_spec(spec, regs, out)
    else:
        run_resolve(spec, mesh, regs, out)
    return out.report()
