"""Supports (see docs/17-boundary-conditions.md)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from fespec.errors import SpecError
from fespec.kinematics import Dof
from fespec.spec._checks import check_finite, check_names, freeze_map, is_a
from fespec.spec.names import check_name, name_problem
from fespec.spec.selectors import Selector

__all__ = ["Support"]

_ALL = (Dof.UX, Dof.UY, Dof.UZ, Dof.RX, Dof.RY, Dof.RZ)
_AXES = ("x", "y", "z")
_SYMMETRY: dict[str, tuple[Dof, ...]] = {
    "x": (Dof.UX, Dof.RY, Dof.RZ),
    "y": (Dof.UY, Dof.RX, Dof.RZ),
    "z": (Dof.UZ, Dof.RX, Dof.RY),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Support:
    """Restrained or prescribed components on the nodes of a selector.

    Attributes:
        target: Selector; plain strings are not allowed (no item dim to borrow).
        restrained: Components held at zero.
        prescribed: Component to value (settlement), FESA.
        frame: Name of a spec frame for ``un ut1 ut2``; None means global axes.
        skip_missing: Ignore components a node does not carry (used by presets that must
            work for plates, discs and solids alike). False makes a missing component an error.
    """

    target: Selector
    restrained: tuple[str, ...] = ()
    prescribed: Mapping[str, float] = field(default_factory=dict[str, float], hash=False)
    frame: str | None = None
    skip_missing: bool = False

    def __post_init__(self) -> None:
        if not is_a(self.target, Selector):
            msg = f"Support.target must be a selector such as Label(name, dim), got {self.target!r}"
            raise SpecError(msg)
        object.__setattr__(
            self, "restrained", check_names(self.restrained, what="Support.restrained")
        )
        prescribed = freeze_map(self.prescribed, what="Support.prescribed")
        for comp, value in prescribed.items():
            problem = name_problem(comp)
            if problem is not None:
                msg = f"Support.prescribed key {problem}"
                raise SpecError(msg)
            check_finite(value, what=f"Support.prescribed[{comp!r}]")
        object.__setattr__(self, "prescribed", prescribed)
        both = set(self.restrained) & set(prescribed)
        if both:
            msg = f"Support components both restrained and prescribed: {sorted(both)}"
            raise SpecError(msg)
        if not self.restrained and not prescribed:
            msg = "Support needs at least one restrained or prescribed component"
            raise SpecError(msg)
        if self.frame is not None:
            check_name(self.frame, what="Support.frame")

    @classmethod
    def clamped(cls, target: Selector) -> "Support":
        """All translations and rotations zero, where the node has them."""
        return cls(target=target, restrained=_ALL, skip_missing=True)

    @classmethod
    def pinned(cls, target: Selector) -> "Support":
        """All translations zero, where the node has them."""
        return cls(target=target, restrained=_ALL[:3], skip_missing=True)

    @classmethod
    def symmetry(cls, target: Selector, normal: Literal["x", "y", "z"]) -> "Support":
        """Symmetry about the plane with the given global normal.

        Fixes the translation along ``normal`` and the rotations about the two in-plane
        axes, where the node has them.
        """
        if normal not in _AXES:
            msg = f"Support.symmetry normal must be 'x', 'y' or 'z', got {normal!r}"
            raise SpecError(msg)
        return cls(target=target, restrained=_SYMMETRY[normal], skip_missing=True)

    @classmethod
    def normal(cls, target: Selector, frame: str) -> "Support":
        """Normal displacement zero in the named frame (usually a `Normal` frame)."""
        return cls(target=target, restrained=(Dof.UN,), frame=frame)
