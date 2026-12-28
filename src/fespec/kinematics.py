"""Kinematic components, their conjugate loads, and carriers (see docs/11-dofs.md).

Fields that hold components are typed ``str`` so registered extras fit; `Dof` and
`LoadComp` members are ``str`` too and are the autocompleting way to write core names.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from fespec.errors import SpecError
from fespec.spec.names import name_problem

__all__ = ["CONJUGATE", "DOF_OF", "Carrier", "Dof", "LoadComp", "Slots"]


class Dof(StrEnum):
    """Core kinematic components, in layout order."""

    UX = "ux"
    UY = "uy"
    UZ = "uz"
    RX = "rx"
    RY = "ry"
    RZ = "rz"
    UN = "un"
    """Normal component; needs a frame."""
    UT1 = "ut1"
    """First tangential component; needs a frame."""
    UT2 = "ut2"
    """Second tangential component; needs a frame."""


class LoadComp(StrEnum):
    """Core load components, conjugate to `Dof` members in the same order.

    The last ones have no conjugate and resolve to ``fx fy fz``. ``PRESSURE`` acts against the
    outward normal of each loaded element. ``GX GY GZ`` are the self weight of the loaded
    elements along an axis, times the value: ``{"gy": -1.0}`` is the weight downwards in a disc.
    """

    FX = "fx"
    FY = "fy"
    FZ = "fz"
    MX = "mx"
    MY = "my"
    MZ = "mz"
    FN = "fn"
    FT1 = "ft1"
    FT2 = "ft2"
    PRESSURE = "pressure"
    GX = "gx"
    GY = "gy"
    GZ = "gz"


CONJUGATE: MappingProxyType[Dof, LoadComp] = MappingProxyType(
    dict(zip(Dof, list(LoadComp)[: len(Dof)], strict=True))
)
"""Core `Dof` to conjugate `LoadComp`, e.g. ``CONJUGATE[Dof.UX] is LoadComp.FX``."""

DOF_OF: MappingProxyType[LoadComp, Dof] = MappingProxyType({v: k for k, v in CONJUGATE.items()})
"""Inverse of `CONJUGATE`: the `Dof` a core load component works on, where it has one."""


class Carrier(StrEnum):
    """Mesh entities that carry components (docs/11-dofs.md#carriers).

    Vertices are the corner nodes of elements. Edges and faces are element sub-entities,
    shared between neighbouring elements and oriented by their global vertex rows. A cell is
    the element itself. Higher-order (midside, face, interior) nodes are geometry only: a
    TRI6 displacement disc carries ``ux uy`` on vertices and one slot on each edge.
    """

    VERTEX = "vertex"
    EDGE = "edge"
    FACE = "face"
    CELL = "cell"

    @property
    def dim(self) -> int | None:
        """Topological dim of the entity; None for `CELL`, whose dim is the element's."""
        return {"vertex": 0, "edge": 1, "face": 2}.get(self.value)


@dataclass(frozen=True, slots=True, init=False)
class Slots:
    """Components on each entity of one carrier, ``count`` times.

    ``Slots(Dof.UN, Dof.UT1, count=2)`` on edges gives every edge two points of ``un ut1``.
    Slots on one entity are ordered along the entity's canonical orientation; where the
    points sit is the formulation's business.

    Attributes:
        components: Components of one slot, unique names.
        count: Slots per entity, at least 1.
    """

    components: tuple[str, ...]
    count: int

    def __init__(self, *components: str, count: int = 1) -> None:
        if not components:
            msg = "Slots needs at least one component"
            raise SpecError(msg)
        for comp in components:
            problem = name_problem(comp)
            if problem is not None:
                msg = f"Slots component {problem}"
                raise SpecError(msg)
        if len(set(components)) != len(components):
            msg = f"Slots components have duplicates: {components!r}"
            raise SpecError(msg)
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:  # pyright: ignore[reportUnnecessaryIsInstance]
            msg = f"Slots count must be an int >= 1, got {count!r}"
            raise SpecError(msg)
        object.__setattr__(self, "components", tuple(str(c) for c in components))
        object.__setattr__(self, "count", count)

    @property
    def size(self) -> int:
        """DOFs per entity: ``count * len(components)``."""
        return self.count * len(self.components)
