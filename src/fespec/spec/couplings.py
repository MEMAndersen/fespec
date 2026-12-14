"""Couplings: links between model parts beyond shared-node continuity (docs/18-couplings.md)."""

from abc import ABC
from dataclasses import dataclass
from typing import ClassVar

from fespec.errors import SpecError
from fespec.spec._checks import check_names, is_a
from fespec.spec.selectors import Selector, Target, check_target

__all__ = ["Coupling", "KinematicCoupling"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Coupling(ABC):
    """Base class for coupling kinds. Subclasses set ``kind`` and register."""

    kind: ClassVar[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class KinematicCoupling(Coupling):
    """Ties the nodes of a curve or surface rigidly to one point (rigid-body motion).

    The point's node gets ``components`` in the DOF layout, so supports and loads can target
    the point label like any other point. Each target node follows the point's translation
    and (small) rotation in those components; see `fespec.constraints`.

    Attributes:
        target: Coupled curve or surface; must be a selector (``Label(name, dim)``), since a
            plain string cannot say which dim is meant.
        point: Point label (dim 0) of the coupling node; a plain string means dim 0.
        components: Global components the point carries and couples, e.g. ``(ux, uy, rz)``.
    """

    kind: ClassVar[str] = "kinematic"
    target: Selector
    point: Target
    components: tuple[str, ...]

    def __post_init__(self) -> None:
        if not is_a(self.target, Selector):
            msg = (
                "KinematicCoupling.target must be a selector such as Label(name, dim), "
                f"got {self.target!r}"
            )
            raise SpecError(msg)
        check_target(self.point, what="KinematicCoupling.point")
        if isinstance(self.point, Selector) and self.point.dim != 0:
            msg = f"KinematicCoupling.point must have dim 0, got dim {self.point.dim}"
            raise SpecError(msg)
        comps = check_names(self.components, what="KinematicCoupling.components")
        if not comps:
            msg = "KinematicCoupling.components must not be empty"
            raise SpecError(msg)
        object.__setattr__(self, "components", comps)
