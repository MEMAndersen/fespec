"""Selectors: which part of the mesh a spec item targets (see docs/10-mesh-link.md).

A selector names shapemesh physical groups by ``(label, dim)`` and combines them with set
operations. Nothing here touches a mesh; set operations are evaluated at resolve time.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import override

from fespec.errors import SpecError
from fespec.spec.names import check_name

__all__ = ["AllOf", "AnyOf", "Label", "Minus", "Selector"]

_MAX_DIM = 3


class Selector(ABC):
    """Base class for selectors. Combine with ``|``, ``&`` and ``-``."""

    __slots__ = ()

    @property
    @abstractmethod
    def dim(self) -> int:
        """Topological dimension of the selected entities (0-3)."""

    @abstractmethod
    def labels(self) -> tuple["Label", ...]:
        """Every `Label` used, in first-use order, without duplicates."""

    def __or__(self, other: "Selector") -> "AnyOf":
        return AnyOf(self, other)

    def __and__(self, other: "Selector") -> "AllOf":
        return AllOf(self, other)

    def __sub__(self, other: "Selector") -> "Minus":
        return Minus(self, other)


@dataclass(frozen=True, slots=True)
class Label(Selector):
    """One shapemesh physical group.

    Positional on purpose (D7): ``Label("web", 2)``.

    Attributes:
        name: The shapemesh label.
        dim: The group's dimension; required, never inferred from the mesh.
    """

    name: str
    dim: int  # pyright: ignore[reportIncompatibleMethodOverride] - a field implements the property

    def __post_init__(self) -> None:
        check_name(self.name, what="Label.name")
        _check_dim(self.dim, what="Label.dim")

    @override
    def labels(self) -> tuple["Label", ...]:
        return (self,)

    @override
    def __str__(self) -> str:
        return f"{self.name}@{self.dim}"


@dataclass(frozen=True, slots=True, init=False)
class AnyOf(Selector):
    """Entities in any of ``parts`` (set union): ``AnyOf(a, b, c)`` or ``a | b | c``."""

    parts: tuple[Selector, ...]

    def __init__(self, *parts: Selector) -> None:
        object.__setattr__(self, "parts", _check_parts(parts, what="AnyOf"))

    @property
    @override
    def dim(self) -> int:
        return self.parts[0].dim

    @override
    def labels(self) -> tuple[Label, ...]:
        return _labels_of(self.parts)

    @override
    def __or__(self, other: Selector) -> "AnyOf":
        return AnyOf(*self.parts, other)


@dataclass(frozen=True, slots=True, init=False)
class AllOf(Selector):
    """Entities in every one of ``parts`` (set intersection): ``AllOf(a, b)`` or ``a & b``."""

    parts: tuple[Selector, ...]

    def __init__(self, *parts: Selector) -> None:
        object.__setattr__(self, "parts", _check_parts(parts, what="AllOf"))

    @property
    @override
    def dim(self) -> int:
        return self.parts[0].dim

    @override
    def labels(self) -> tuple[Label, ...]:
        return _labels_of(self.parts)

    @override
    def __and__(self, other: Selector) -> "AllOf":
        return AllOf(*self.parts, other)


@dataclass(frozen=True, slots=True)
class Minus(Selector):
    """Entities in ``base`` but not in ``cut``: ``Minus(a, b)`` or ``a - b``."""

    base: Selector
    cut: Selector

    def __post_init__(self) -> None:
        _check_parts((self.base, self.cut), what="Minus")

    @property
    @override
    def dim(self) -> int:
        return self.base.dim

    @override
    def labels(self) -> tuple[Label, ...]:
        return _labels_of((self.base, self.cut))


def _check_dim(dim: object, *, what: str) -> None:
    if isinstance(dim, bool) or not isinstance(dim, int) or not 0 <= dim <= _MAX_DIM:
        msg = f"{what} must be an int 0-{_MAX_DIM}, got {dim!r}"
        raise SpecError(msg)


def _check_parts(parts: tuple[object, ...], *, what: str) -> tuple[Selector, ...]:
    if len(parts) < 2:
        msg = f"{what} needs at least two selectors, got {len(parts)}"
        raise SpecError(msg)
    checked: list[Selector] = []
    for part in parts:
        if not isinstance(part, Selector):
            hint = ' (write Label("name", dim); plain strings are not allowed here)'
            msg = f"{what} parts must be selectors, got {part!r}" + (
                hint if isinstance(part, str) else ""
            )
            raise SpecError(msg)
        checked.append(part)
    dims = {p.dim for p in checked}
    if len(dims) > 1:
        msg = f"{what} parts must share one dim, got {sorted(dims)}: {checked!r}"
        raise SpecError(msg)
    return tuple(checked)


def _labels_of(parts: tuple[Selector, ...]) -> tuple[Label, ...]:
    return tuple(dict.fromkeys(label for p in parts for label in p.labels()))


type Target = Selector | str
"""A selector, or a plain label name where the item fixes the dim (docs/10-mesh-link.md)."""


def check_target(target: object, *, what: str) -> None:
    """Raise `SpecError` unless ``target`` is a selector or a valid label name."""
    if isinstance(target, Selector):
        return
    check_name(target, what=what)


def as_selector(target: Target, dim: int) -> Selector:
    """Return ``target`` as a selector; a plain string becomes ``Label(target, dim)``."""
    return Label(target, dim) if isinstance(target, str) else target
