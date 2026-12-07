"""A small helper to collect issues."""

from fespec.validation.issues import Issue, Ref, Severity, ValidationReport

__all__ = ["Collector"]


class Collector:
    """Accumulates issues; `report()` freezes them."""

    def __init__(self) -> None:
        self._issues: list[Issue] = []

    def error(
        self,
        code: str,
        ref: Ref,
        message: str,
        *,
        labels: tuple[str, ...] = (),
        tags: tuple[int, ...] = (),
    ) -> None:
        """Add an error."""
        self._issues.append(
            Issue(
                code=code,
                severity=Severity.ERROR,
                ref=ref,
                message=message,
                labels=labels,
                tags=tags,
            )
        )

    def warning(
        self,
        code: str,
        ref: Ref,
        message: str,
        *,
        labels: tuple[str, ...] = (),
        tags: tuple[int, ...] = (),
    ) -> None:
        """Add a warning."""
        self._issues.append(
            Issue(
                code=code,
                severity=Severity.WARNING,
                ref=ref,
                message=message,
                labels=labels,
                tags=tags,
            )
        )

    def report(self) -> ValidationReport:
        """The issues so far, as a report."""
        return ValidationReport(tuple(self._issues))
