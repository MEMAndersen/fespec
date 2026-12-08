"""Local frames for supports and loads (see docs/17-boundary-conditions.md#frames)."""

import math
import sys
from abc import ABC
from dataclasses import dataclass
from typing import ClassVar

from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_vector, is_a
from fespec.spec.names import check_name
from fespec.spec.selectors import Selector

__all__ = ["Basis", "Frame", "Normal"]

_ORTHO_TOL = 1e-9
_UNIT_TOL = 4 * sys.float_info.epsilon
"""Norms this close to 1 are left alone, so normalizing a stored basis changes nothing."""

type _Vec3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Frame(ABC):
    """Base class for frames. Components ``un ut1 ut2`` act along a frame's axes."""

    kind: ClassVar[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Basis(Frame):
    """A constant orthonormal, right-handed basis; ``e3 = e1 x e2``.

    ``un`` acts along ``e1``, ``ut1`` along ``e2``, ``ut2`` along ``e3``. Both axes are
    normalized on construction, so ``Basis(e1=(1, 1))`` is the 45 deg basis; they must still
    be orthogonal (nothing is orthogonalized). Without ``e2`` the basis is 2D: ``e2`` is ``e1``
    turned +90 deg about z, so ``e3 = +z``.

    Attributes:
        e1: First axis, any non-zero length (2D input gets z = 0); stored normalized.
        e2: Second axis, normalized and orthogonal to ``e1``; None for the 2D basis.
    """

    kind: ClassVar[str] = "basis"
    e1: tuple[float, ...]
    e2: tuple[float, ...] | None = None

    def __post_init__(self) -> None:
        e1 = _unit(check_vector(self.e1, what="Basis.e1"), what="Basis.e1")
        object.__setattr__(self, "e1", e1)
        if self.e2 is None:
            return
        e2 = _unit(check_vector(self.e2, what="Basis.e2"), what="Basis.e2")
        object.__setattr__(self, "e2", e2)
        if abs(sum(a * b for a, b in zip(e1, e2, strict=True))) > _ORTHO_TOL:
            msg = f"Basis.e1 and Basis.e2 must be orthogonal, got {e1!r}, {e2!r}"
            raise SpecError(msg)

    @classmethod
    def from_angle(cls, degrees: float) -> "Basis":
        """2D basis with ``e1`` at ``degrees`` from the global x axis, counterclockwise."""
        rad = math.radians(check_finite(degrees, what="Basis.from_angle degrees"))
        return cls(e1=(math.cos(rad), math.sin(rad)))

    @property
    def axes(self) -> tuple[_Vec3, _Vec3, _Vec3]:
        """``(e1, e2, e3)`` as unit 3-vectors, with the 2D ``e2`` filled in."""
        a1, a2, a3 = self.e1
        e2: _Vec3 = (-a2, a1, 0.0) if self.e2 is None else (self.e2[0], self.e2[1], self.e2[2])
        b1, b2, b3 = e2
        e3 = (a2 * b3 - a3 * b2, a3 * b1 - a1 * b3, a1 * b2 - a2 * b1)
        return (a1, a2, a3), e2, e3

    @property
    def e3(self) -> _Vec3:
        """Third axis, ``e1 x e2``."""
        return self.axes[2]


def _unit(vec: _Vec3, *, what: str) -> _Vec3:
    norm = math.hypot(*vec)
    if norm == 0.0:
        msg = f"{what} must not be the zero vector"
        raise SpecError(msg)
    if abs(norm - 1.0) <= _UNIT_TOL:
        return vec  # already unit: dividing again can move the last bit, so a saved basis
        # would not read back equal
    return (vec[0] / norm, vec[1] / norm, vec[2] / norm)


@dataclass(frozen=True, slots=True, kw_only=True)
class Normal(Frame):
    """Per-node frame from the normal of a curve or surface (resolved in S5).

    On a surface, the node normal is the area-weighted average of the adjacent element
    normals within ``of``; ``ut1`` follows ``ref`` projected onto the tangent plane. On a curve
    in the XY plane, the normal is in-plane and ``ut1`` is the tangent. Axes: ``un`` along the
    normal, ``ut1``, ``ut2 = un x ut1``.

    The normal points away from the domain elements that ``of`` bounds (triangles and quads
    for a curve, tets for a surface), whatever direction the geometry was drawn in. Where
    elements lie on both sides, name the side with ``outward_from``; ``flip`` then reverses
    the result. Where ``of`` bounds no domain element, the normal follows the element winding.

    Attributes:
        of: Curve (dim 1) or surface (dim 2) selector.
        flip: Reverse the normal (and so ``ut2``).
        ref: Reference direction for ``ut1`` on surfaces; default global x (global y if x is
            normal to the surface).
        outward_from: Domain the normal points away from, needed where ``of`` has domain
            elements on both sides.
    """

    kind: ClassVar[str] = "normal"
    of: Selector
    flip: bool = False
    ref: tuple[float, ...] | None = None
    outward_from: str | None = None

    def __post_init__(self) -> None:
        if self.outward_from is not None:
            check_name(self.outward_from, what="Normal.outward_from")
        if not is_a(self.of, Selector) or self.of.dim not in {1, 2}:
            msg = f"Normal.of must be a dim 1 or dim 2 selector, got {self.of!r}"
            raise SpecError(msg)
        if self.ref is not None:
            ref = check_vector(self.ref, what="Normal.ref")
            if ref == (0.0, 0.0, 0.0):
                msg = "Normal.ref must not be zero"
                raise SpecError(msg)
            object.__setattr__(self, "ref", ref)
