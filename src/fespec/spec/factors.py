"""Partial factors on material strengths (see docs/13-materials.md, docs/19-analysis.md).

A partial factor divides a characteristic strength: the design value is ``f_d = f_k / gamma``
(EN 1990 "partial factor for a material property", gamma_M). Every factor is >= 1, and each
field is named after the material field it divides. Only strengths are factored; stiffnesses
and other inputs such as ``Concrete.nu_eff`` pass through unchanged.

One `PartialFactors` class per material kind holds the factors for that kind. A
`PartialFactorSet` collects one entry per kind plus optional overrides per material name; an
`Analysis` names the set it uses, and ``ResolvedModel.for_analysis(name)`` hands the consumer
design materials.
"""

import math
from abc import ABC
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from typing import ClassVar, Self, override

from fespec.errors import SpecError
from fespec.spec._checks import check_finite, freeze_map, is_a
from fespec.spec.materials import Concrete, Material, MohrCoulomb, Steel
from fespec.spec.names import check_name

__all__ = [
    "BondPartialFactors",
    "ConcretePartialFactors",
    "MohrCoulombPartialFactors",
    "PartialFactorSet",
    "PartialFactors",
    "SteelPartialFactors",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class PartialFactors(ABC):
    """Base class: the partial factors for one material kind.

    Subclasses set ``kind`` to the material kind they apply to, declare one float field per
    factored strength (default 1.0) and register in ``registries.partial_factors``. The
    default `design` divides the material field of the same name; override it when a factor
    acts on something else (e.g. ``tan(phi)``).
    """

    kind: ClassVar[str]

    def __post_init__(self) -> None:
        for f in fields(self):
            value = check_finite(getattr(self, f.name), what=f"{type(self).__name__}.{f.name}")
            if value < 1.0:
                msg = (
                    f"{type(self).__name__}.{f.name} must be >= 1 (it divides the strength), "
                    f"got {value!r}"
                )
                raise SpecError(msg)

    @classmethod
    def uniform(cls, gamma: float) -> Self:
        """All factors equal to ``gamma``."""
        return cls(**{f.name: gamma for f in fields(cls)})

    def design(self, material: Material) -> Material:
        """Return ``material`` with each factored strength divided by its factor.

        Raises:
            SpecError: If ``material`` is not of this kind.
        """
        self._check_kind(material)
        changes: dict[str, float] = {}
        for f in fields(self):
            value: object = getattr(material, f.name)
            if isinstance(value, int | float):
                changes[f.name] = value / getattr(self, f.name)
        return replace(material, **changes)

    def _check_kind(self, material: Material) -> None:
        if material.kind != self.kind:
            msg = f"{type(self).__name__} applies to {self.kind!r}, got {material.kind!r}"
            raise SpecError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConcretePartialFactors(PartialFactors):
    """Partial factors for `Concrete`.

    Attributes:
        fc: Divides the compressive strength ``fc`` (gamma_C).
        ft: Divides the tensile strength ``ft``.
    """

    kind: ClassVar[str] = "concrete"
    fc: float = 1.0
    ft: float = 1.0

    @override
    def design(self, material: Material) -> Material:
        """Return the concrete with its strengths, and the stresses of its curve, divided."""
        design = PartialFactors.design(self, material)
        assert isinstance(design, Concrete)  # noqa: S101 - kind checked above
        if design.curve is None:
            return design
        return replace(design, curve=design.curve.scaled(1.0 / self.fc, 1.0 / self.ft))


@dataclass(frozen=True, slots=True, kw_only=True)
class SteelPartialFactors(PartialFactors):
    """Partial factors for `Steel`.

    Attributes:
        fy: Divides the tensile yield strength ``fy`` (gamma_S).
        fyc: Divides the compressive yield strength; when ``Steel.fyc`` is None it divides
            ``fy`` for the compressive side.
    """

    kind: ClassVar[str] = "steel"
    fy: float = 1.0
    fyc: float = 1.0

    @override
    def design(self, material: Material) -> Material:
        """Return the steel with ``fy``, ``fyc`` and its curve divided by their factors."""
        self._check_kind(material)
        assert isinstance(material, Steel)  # noqa: S101 - kind checked above
        fyc = material.fyc
        if fyc is not None:
            fyc = fyc / self.fyc
        elif self.fyc != self.fy:
            fyc = material.fy / self.fyc
        curve = material.curve
        if curve is not None:
            curve = curve.scaled(1.0 / self.fyc, 1.0 / self.fy)
        return replace(material, fy=material.fy / self.fy, fyc=fyc, curve=curve)


@dataclass(frozen=True, slots=True, kw_only=True)
class BondPartialFactors(PartialFactors):
    """Partial factors for `Bond`.

    Attributes:
        fb: Divides the bond strength ``fb``.
    """

    kind: ClassVar[str] = "bond"
    fb: float = 1.0


@dataclass(frozen=True, slots=True, kw_only=True)
class MohrCoulombPartialFactors(PartialFactors):
    """Partial factors for `MohrCoulomb` (EN 1997 style).

    Attributes:
        c: Divides the cohesion ``c`` (gamma_c').
        tan_phi: Divides ``tan(phi)`` (gamma_phi'): ``phi_d = atan(tan(phi) / tan_phi)``.
        ft: Divides the tension cut-off ``ft``.
    """

    kind: ClassVar[str] = "mohr_coulomb"
    c: float = 1.0
    tan_phi: float = 1.0
    ft: float = 1.0

    @override
    def design(self, material: Material) -> Material:
        """Return the soil with ``c``, ``tan(phi)`` and ``ft`` divided by their factors."""
        self._check_kind(material)
        assert isinstance(material, MohrCoulomb)  # noqa: S101 - kind checked above
        return replace(
            material,
            c=material.c / self.c,
            phi=math.atan(math.tan(material.phi) / self.tan_phi),
            ft=None if material.ft is None else material.ft / self.ft,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PartialFactorSet:
    """The partial factors one analysis uses, e.g. persistent ULS or accidental ALS.

    A material takes the entry in ``materials`` under its name, else the entry in ``kinds``
    for its kind, else no factors (1.0).

    Example::

        PartialFactorSet(
            kinds=(ConcretePartialFactors(fc=1.5, ft=1.5), SteelPartialFactors.uniform(1.15)),
        )

    Attributes:
        kinds: At most one entry per material kind.
        materials: Per material name, overriding the kind entry.
    """

    kinds: tuple[PartialFactors, ...] = ()
    materials: Mapping[str, PartialFactors] = field(
        default_factory=dict[str, PartialFactors], hash=False
    )

    def __post_init__(self) -> None:
        kinds = tuple(self.kinds)
        seen: set[str] = set()
        for entry in kinds:
            if not is_a(entry, PartialFactors):
                msg = f"PartialFactorSet.kinds must hold PartialFactors, got {entry!r}"
                raise SpecError(msg)
            if entry.kind in seen:
                msg = f"PartialFactorSet.kinds has two entries for kind {entry.kind!r}"
                raise SpecError(msg)
            seen.add(entry.kind)
        object.__setattr__(self, "kinds", kinds)
        materials = freeze_map(self.materials, what="PartialFactorSet.materials")
        for name, entry in materials.items():
            check_name(name, what="PartialFactorSet.materials")
            if not is_a(entry, PartialFactors):
                msg = f"PartialFactorSet.materials[{name!r}] must be PartialFactors"
                raise SpecError(msg)
        object.__setattr__(self, "materials", materials)

    def for_material(self, name: str, material: Material) -> PartialFactors | None:
        """The factors that apply to ``material`` called ``name``, or None for 1.0."""
        if name in self.materials:
            return self.materials[name]
        for entry in self.kinds:
            if entry.kind == material.kind:
                return entry
        return None

    def design(self, name: str, material: Material) -> Material:
        """Return the design material for ``material`` called ``name``."""
        factors = self.for_material(name, material)
        return material if factors is None else factors.design(material)
