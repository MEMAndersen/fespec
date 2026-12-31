"""Material types (see docs/13-materials.md).

A material carries only its own parameters. Optional fields are ``None`` when not given;
formulations and analyses decide which are required.
"""

import math
from abc import ABC
from dataclasses import dataclass, replace
from typing import ClassVar, Self, override

from fespec.errors import SpecError
from fespec.spec._checks import check_finite, check_positive
from fespec.spec.curves import CURVES, Curve

__all__ = [
    "Bond",
    "Concrete",
    "LinearElastic",
    "Material",
    "MohrCoulomb",
    "PlateYieldMoments",
    "Steel",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Material(ABC):
    """Base class for material types. Subclasses set ``kind`` and register."""

    kind: ClassVar[str]

    def with_defaults(self) -> Self:
        """Return a copy with derived defaults filled in; ``resolve`` hands these out.

        The spec keeps fields as written (``None`` stays ``None`` in JSON). Subclasses with
        derived defaults override this; the base returns ``self``.
        """
        return self


def _check_curve(value: object, *, what: str) -> None:
    if value is not None and not isinstance(value, tuple(CURVES.values())):
        msg = f"{what} must be ParabolaRectangle or StressStrain, got {value!r}"
        raise SpecError(msg)


def _optional_positive(value: float | None, *, what: str) -> None:
    if value is not None:
        check_positive(value, what=what)


def _hardening(value: float, elastic_value: float | None, *, what: str, elastic: str) -> None:
    """Check ``0 < value < elastic_value``; the elastic modulus must be given."""
    check_positive(value, what=what)
    if elastic_value is None:
        msg = f"{what} needs {elastic}"
        raise SpecError(msg)
    if value >= elastic_value:
        msg = f"{what} must be < {elastic} ({elastic_value!r}), got {value!r}"
        raise SpecError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class LinearElastic(Material):
    """Isotropic linear elasticity.

    Attributes:
        E: Young's modulus.
        nu: Poisson's ratio, in (-1, 0.5).
        density: Mass density. Self weight takes ``unit_weight``.
        unit_weight: Weight per volume, for self weight (`LoadComp.GX`).
    """

    kind: ClassVar[str] = "linear_elastic"
    E: float
    nu: float
    density: float | None = None
    unit_weight: float | None = None

    def __post_init__(self) -> None:
        _optional_positive(self.unit_weight, what="LinearElastic.unit_weight")
        check_positive(self.E, what="LinearElastic.E")
        nu = check_finite(self.nu, what="LinearElastic.nu")
        if not -1.0 < nu < 0.5:
            msg = f"LinearElastic.nu must be in (-1, 0.5), got {self.nu!r}"
            raise SpecError(msg)
        _optional_positive(self.density, what="LinearElastic.density")


@dataclass(frozen=True, slots=True, kw_only=True)
class PlateYieldMoments(Material):
    """Plate yield moments per unit width.

    Attributes:
        mpx: Positive yield moment, x-direction.
        mpxn: Negative yield moment, x-direction, as a positive number.
        mpy: Positive yield moment, y direction.
        mpyn: Negative yield moment, y direction, as a positive number.
        unit_weight: Weight per volume, for self weight (`LoadComp.GX`).
    """

    kind: ClassVar[str] = "plate_yield_moments"
    mpx: float
    mpxn: float
    mpy: float
    mpyn: float
    unit_weight: float | None = None

    def __post_init__(self) -> None:
        _optional_positive(self.unit_weight, what="PlateYieldMoments.unit_weight")
        for field_name in ("mpx", "mpxn", "mpy", "mpyn"):
            check_positive(
                getattr(self, field_name), what=f"PlateYieldMoments.{field_name}", allow_zero=True
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class Concrete(Material):
    """Concrete for limit and serviceability analysis.

    Attributes:
        fc: Compressive strength, positive.
        ft: Tensile strength.
        nu_eff: Effectiveness factor on ``fc`` (FELA).
        Ec: Young's modulus (FESA).
        k: Friction parameter of the modified Coulomb criterion
            ``k * s1 - s3 <= nu_eff * fc`` (FELA), > 0.
        Hc: Hardening modulus (FESA); needs ``Ec`` and ``0 < Hc < Ec``.
        Gc: Shear elastic modulus (FESA), > 0; ``None`` means ``0.5 * Ec``.
        Hgc: Shear hardening modulus (FESA); ``None`` means ``0.5 * Hc``. The effective
            value must satisfy ``0 < Hgc < Gc`` (effective ``Gc``).
        unit_weight: Weight per volume, for self weight (`LoadComp.GX`).
        curve: Stress-strain curve, only for section analysis.

    ``with_defaults()`` returns the copy with ``Gc`` and ``Hgc`` filled in where they can be
    derived; ``resolve`` uses it.
    """

    kind: ClassVar[str] = "concrete"
    fc: float
    ft: float = 0.0
    nu_eff: float | None = None
    Ec: float | None = None
    k: float = 4.0
    Hc: float | None = None
    Gc: float | None = None
    Hgc: float | None = None
    unit_weight: float | None = None
    curve: Curve | None = None

    def __post_init__(self) -> None:
        _optional_positive(self.unit_weight, what="Concrete.unit_weight")
        _check_curve(self.curve, what="Concrete.curve")
        check_positive(self.fc, what="Concrete.fc")
        check_positive(self.k, what="Concrete.k")
        check_positive(self.ft, what="Concrete.ft", allow_zero=True)
        _optional_positive(self.nu_eff, what="Concrete.nu_eff")
        _optional_positive(self.Ec, what="Concrete.Ec")
        _optional_positive(self.Gc, what="Concrete.Gc")
        if self.Hc is not None:
            _hardening(self.Hc, self.Ec, what="Concrete.Hc", elastic="Ec")
        filled = self.with_defaults()
        if filled.Hgc is not None:
            if filled.Gc is None:
                msg = "Concrete.Hgc needs Gc or Ec to compare against"
                raise SpecError(msg)
            _hardening(filled.Hgc, filled.Gc, what="Concrete.Hgc", elastic="Gc")

    @override
    def with_defaults(self) -> Self:
        """Return a copy with ``Gc = 0.5 * Ec`` and ``Hgc = 0.5 * Hc`` where omitted."""
        gc = self.Gc if self.Gc is not None or self.Ec is None else 0.5 * self.Ec
        hgc = self.Hgc if self.Hgc is not None or self.Hc is None else 0.5 * self.Hc
        if gc == self.Gc and hgc == self.Hgc:
            return self
        return replace(self, Gc=gc, Hgc=hgc)


@dataclass(frozen=True, slots=True, kw_only=True)
class Steel(Material):
    """Reinforcing or structural steel.

    Attributes:
        fy: Tensile yield strength.
        fyc: Compressive yield strength; ``None`` means equal to ``fy``.
        Es: Young's modulus (FESA).
        eps_u: Ultimate strain.
        Hs: Hardening modulus (FESA); needs ``Es`` and ``0 < Hs < Es``.
        unit_weight: Weight per volume, for self weight (`LoadComp.GX`).
        curve: Stress-strain curve, only for section analysis.
    """

    kind: ClassVar[str] = "steel"
    fy: float
    fyc: float | None = None
    Es: float | None = None
    eps_u: float | None = None
    Hs: float | None = None
    unit_weight: float | None = None
    curve: Curve | None = None

    def __post_init__(self) -> None:
        _optional_positive(self.unit_weight, what="Steel.unit_weight")
        _check_curve(self.curve, what="Steel.curve")
        check_positive(self.fy, what="Steel.fy")
        if self.fyc is not None:
            check_positive(self.fyc, what="Steel.fyc", allow_zero=True)
        _optional_positive(self.Es, what="Steel.Es")
        _optional_positive(self.eps_u, what="Steel.eps_u")
        if self.Hs is not None:
            _hardening(self.Hs, self.Es, what="Steel.Hs", elastic="Es")


@dataclass(frozen=True, slots=True, kw_only=True)
class Bond(Material):
    """Bond that a host, such as concrete, offers the bars embedded in it (`EmbeddedBars`).

    The bond stress acts on the bar surface, so the bar force changes by at most
    ``fb * perimeter`` per unit length (`Bar.total_perimeter`).

    Attributes:
        fb: Bond strength, positive.
    """

    kind: ClassVar[str] = "bond"
    fb: float

    def __post_init__(self) -> None:
        check_positive(self.fb, what="Bond.fb")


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
        unit_weight: Weight per volume, for self weight (`LoadComp.GX`).
    """

    kind: ClassVar[str] = "mohr_coulomb"
    c: float
    phi: float
    ft: float | None = None
    unit_weight: float | None = None

    def __post_init__(self) -> None:
        _optional_positive(self.unit_weight, what="MohrCoulomb.unit_weight")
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
