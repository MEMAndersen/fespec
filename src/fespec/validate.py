"""The `validate` entry point."""

from fespec.registries import Registries
from fespec.registries import default as default_registries
from fespec.spec.model import ModelSpec
from fespec.validation.collector import Collector
from fespec.validation.issues import ValidationReport
from fespec.validation.spec_rules import check_spec

__all__ = ["validate"]


def validate(spec: ModelSpec, *, registries: Registries | None = None) -> ValidationReport:
    """Check a spec and return every issue found; never raises for spec problems.

    Args:
        spec: The spec to check.
        registries: Registries to look kinds up in; default `fespec.registries.default`.

    Returns:
        The report. ``report.ok`` is False if any error was found.
    """
    out = Collector()
    check_spec(spec, registries or default_registries, out)
    return out.report()
