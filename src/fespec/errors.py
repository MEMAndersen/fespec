"""Exception types raised by fespec."""

from fespec.validation.issues import ValidationReport

__all__ = ["FespecError", "RegistryError", "SpecError", "ValidationError"]

_SHOWN_ISSUES = 10


class FespecError(Exception):
    """Base class for every error fespec raises."""


class SpecError(FespecError, ValueError):
    """A constructor got an invalid value for one of its own fields."""


class RegistryError(FespecError, LookupError):
    """A registry lookup failed or a name was registered twice."""


class ValidationError(FespecError):
    """Validation found at least one error.

    Attributes:
        report: The full report, including warnings.
    """

    def __init__(self, report: ValidationReport) -> None:
        self.report = report
        errors = report.errors
        lines = [f"{len(errors)} validation error(s):"]
        lines.extend(f"  {issue}" for issue in errors[:_SHOWN_ISSUES])
        if len(errors) > _SHOWN_ISSUES:
            lines.append(f"  ... and {len(errors) - _SHOWN_ISSUES} more")
        super().__init__("\n".join(lines))
