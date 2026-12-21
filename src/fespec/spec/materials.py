"""Material types (see docs/13-materials.md).

A material carries only its own parameters. Optional fields are ``None`` when not given;
formulations and analyses decide which are required.
"""

import math
from abc import ABC
from dataclasses import dataclass
from typing import ClassVar

from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_positive

__all__ = ["Concrete", "LinearElastic", "Material", "MohrCoulomb", "PlateYieldMoments", "Steel"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Material(ABC):
    """Base class for material types. Subclasses set ``kind`` and register."""

    kind: ClassVar[str]


def _optional_positive(value: float | None, *, what: str) -> None:
    if value is not None:
        check_positive(value, what=what)


@dataclass(frozen=True, slots=True, kw_only=True)
class LinearElastic(Material):
    """Isotropic linear elasticity.

    Attributes:
        E: Young's modulus.
        nu: Poisson's ratio, in (-1, 0.5).
        density: Mass density, for self weight.
    """

    kind: ClassVar[str] = "linear_elastic"
    E: float
    nu: float
    density: float | None = None

    def __post_init__(self) -> None:
        check_positive(self.E, what="LinearElastic.E")
        nu = check_finite(self.nu, what="LinearElastic.nu")
        if not -1.0 < nu < 0.5:
            msg = f"LinearElastic.nu must be in (-1, 0.5), got {self.nu!r}"
            raise SpecError(msg)
        _optional_positive(self.density, what="LinearElastic.density")


@dataclass(frozen=True, slots=True, kw_only=True)
class PlateYieldMoments(Material):
    """Plate yield moments per unit width (plato).

    Attributes:
        mpx: Positive yield moment, x-direction.
        mpxn: Negative yield moment, x-direction, as a positive number.
        mpy: Positive yield moment, y direction.
        mpyn: Negative yield moment, y direction, as a positive number.
    """

    kind: ClassVar[str] = "plate_yield_moments"
    mpx: float
    mpxn: float
    mpy: float
    mpyn: float

    def __post_init__(self) -> None:
        for field_name in ("mpx", "mpxn", "mpy", "mpyn"):
            check_positive(
                getattr(self, field_name), what=f"PlateYieldMoments.{field_name}", allow_zero=True
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class Concrete(Material):
    """Concrete for limit and serviceability analysis (ReCoDeAn).

    Attributes:
        fc: Compressive strength, positive.
        ft: Tensile strength.
        nu_eff: Effectiveness factor on ``fc`` (FELA).
        Ec: Young's modulus (FESA).
        k: Friction parameter of the modified Coulomb criterion
            ``k * s1 - s3 <= nu_eff * fc`` (FELA), > 0.
    """

    kind: ClassVar[str] = "concrete"
    fc: float
    ft: float = 0.0
    nu_eff: float | None = None
    Ec: float | None = None
    k: float = 4.0

    def __post_init__(self) -> None:
        check_positive(self.fc, what="Concrete.fc")
        check_positive(self.k, what="Concrete.k")
        check_positive(self.ft, what="Concrete.ft", allow_zero=True)
        _optional_positive(self.nu_eff, what="Concrete.nu_eff")
        _optional_positive(self.Ec, what="Concrete.Ec")


@dataclass(frozen=True, slots=True, kw_only=True)
class Steel(Material):
    """Reinforcing or structural steel.

    Attributes:
        fy: Tensile yield strength.
        fyc: Compressive yield strength; ``None`` means equal to ``fy``.
        Es: Young's modulus (FESA).
        eps_u: Ultimate strain.
    """

    kind: ClassVar[str] = "steel"
    fy: float
    fyc: float | None = None
    Es: float | None = None
    eps_u: float | None = None

    def __post_init__(self) -> None:
        check_positive(self.fy, what="Steel.fy")
        if self.fyc is not None:
            check_positive(self.fyc, what="Steel.fyc", allow_zero=True)
        _optional_positive(self.Es, what="Steel.Es")
        _optional_positive(self.eps_u, what="Steel.eps_u")


@dataclass(frozen=True, slots=True, kw_only=True)
class MohrCoulomb(Material):
    """Mohr-Coulomb strength for soils and other frictional materials (FELA).

    ``phi = 0`` gives Tresca, the undrained (total stress) soil with ``c`` as the undrained shear
    strength. Whether the analysis is plane strain or plane stress is decided by the
    formulation, not by the material.

    Attributes:
        c: Cohesion, >= 0.
        phi: Friction angle in radians, in [0, pi/2).
        ft: Tension cut-off on the major principal stress, >= 0; ``None`` means no cut-off.
    """

    kind: ClassVar[str] = "mohr_coulomb"
    c: float
    phi: float
    ft: float | None = None

    def __post_init__(self) -> None:
        c = check_positive(self.c, what="MohrCoulomb.c", allow_zero=True)
        phi = check_positive(self.phi, what="MohrCoulomb.phi", allow_zero=True)
        if phi >= math.pi / 2:
            msg = f"MohrCoulomb.phi must be in radians and < pi/2, got {self.phi!r}"
            raise SpecError(msg)
        if c == 0.0 and phi == 0.0:
            msg = "MohrCoulomb needs c > 0 or phi > 0; with both zero it has no strength"
            raise SpecError(msg)
        if self.ft is not None:
            check_positive(self.ft, what="MohrCoulomb.ft", allow_zero=True)
