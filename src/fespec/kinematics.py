"""Kinematic components, their conjugate loads, and carriers (see docs/11-dofs.md).

Fields that hold components are typed ``str`` so registered extras fit; `Dof` and
`LoadComp` members are ``str`` too and are the autocompleting way to write core names.
"""

from enum import StrEnum
from types import MappingProxyType

__all__ = ["CONJUGATE", "Carrier", "Dof", "LoadComp"]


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
    """Core load components, conjugate to `Dof` members in the same order."""

    FX = "fx"
    FY = "fy"
    FZ = "fz"
    MX = "mx"
    MY = "my"
    MZ = "mz"
    FN = "fn"
    FT1 = "ft1"
    FT2 = "ft2"


CONJUGATE: MappingProxyType[Dof, LoadComp] = MappingProxyType(dict(zip(Dof, LoadComp, strict=True)))
"""Core `Dof` to conjugate `LoadComp`, e.g. ``CONJUGATE[Dof.UX] is LoadComp.FX``."""


class Carrier(StrEnum):
    """Where components live: on nodes or on element sub-entities."""

    NODE = "node"
    EDGE = "edge"
    FACE = "face"
    ELEMENT = "element"
