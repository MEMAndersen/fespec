"""Issues and validation reports (decision D5)."""

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import override

__all__ = ["Issue", "Ref", "Severity", "ValidationReport", "format_ref"]

type Ref = tuple[str | int, ...]
"""Structured location in a spec, e.g. ``("domains", "web", "material")``."""


class Severity(StrEnum):
    """How serious an issue is."""

    ERROR = "error"
    WARNING = "warning"


def format_ref(ref: Ref) -> str:
    """Return a printable form of a ref: ``domains.web.material``, ``analyses.a[0]``.

    The string form is for people only; code compares the tuple.
    """
    parts: list[str] = []
    for key in ref:
        if isinstance(key, int):
            parts.append(f"[{key}]")
        else:
            parts.append(f".{key}" if parts else key)
    return "".join(parts)


@dataclass(frozen=True, slots=True, kw_only=True)
class Issue:
    """One problem found by validation.

    Attributes:
        code: Stable dotted code, e.g. ``"label.missing"``.
        severity: Error or warning.
        ref: Where in the spec the problem is, as a tuple of keys.
        message: Human readable text, without the ref.
        labels: Mesh labels involved.
        tags: Element or node tags involved, for reporting only.
    """

    code: str
    severity: Severity
    ref: Ref
    message: str
    labels: tuple[str, ...] = ()
    tags: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        # Issue is built by fespec itself, so wrong types here are bugs, not user input.
        object.__setattr__(self, "severity", Severity(self.severity))
        if not self.code:
            msg = "Issue.code must be non-empty"
            raise ValueError(msg)

    @override
    def __str__(self) -> str:
        where = format_ref(self.ref) or "<spec>"
        text = f"{self.severity}: {where}: {self.message} [{self.code}]"
        if self.labels:
            text += f" labels={list(self.labels)}"
        if self.tags:
            text += f" tags={list(self.tags)}"
        return text


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """All issues found by one validation run, in the order they were found."""

    issues: tuple[Issue, ...] = ()

    @property
    def errors(self) -> tuple[Issue, ...]:
        """Issues with severity error."""
        return tuple(i for i in self.issues if i.severity is Severity.ERROR)

    @property
    def warnings(self) -> tuple[Issue, ...]:
        """Issues with severity warning."""
        return tuple(i for i in self.issues if i.severity is Severity.WARNING)

    @property
    def ok(self) -> bool:
        """True if there are no errors (warnings allowed)."""
        return not self.errors

    def under(self, *prefix: str | int) -> tuple[Issue, ...]:
        """Issues whose ref starts with ``prefix``, e.g. ``report.under("domains", "web")``."""
        n = len(prefix)
        return tuple(i for i in self.issues if i.ref[:n] == prefix)

    def __iter__(self) -> Iterator[Issue]:
        return iter(self.issues)

    @override
    def __str__(self) -> str:
        if not self.issues:
            return "no issues"
        return "\n".join(str(i) for i in self.issues)
