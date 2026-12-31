"""Process-wide registries and the built-in item types (D2: explicit registration).

Consumers register at import time::

    from fespec import registries

    registries.formulations.register(MY_PLATE)
    registries.materials.register(MyMaterial)
"""

from dataclasses import dataclass, field

from fespec.registry import AnalysisKind, Formulation, Registry
from fespec.spec.couplings import Coupling, EmbeddedBars, KinematicCoupling
from fespec.spec.domains import BeamBars, Overlay, PlateBars, SmearedReinforcement
from fespec.spec.factors import (
    BondPartialFactors,
    ConcretePartialFactors,
    MohrCoulombPartialFactors,
    PartialFactors,
    SteelPartialFactors,
)
from fespec.spec.frames import Basis, Frame, Normal
from fespec.spec.loads import Constant, Distribution, LinearAlongPath
from fespec.spec.materials import (
    Bond,
    Concrete,
    LinearElastic,
    Material,
    MohrCoulomb,
    PlateYieldMoments,
    Steel,
)
from fespec.spec.sections import (
    Bar,
    IBeam,
    Plate,
    PolygonBeam,
    RectangularBeam,
    Section,
    TBeam,
    Thickness,
)

__all__ = [
    "Registries",
    "analyses",
    "couplings",
    "default",
    "distributions",
    "formulations",
    "frames",
    "materials",
    "overlays",
    "partial_factors",
    "sections",
]


def _name(item: Formulation | AnalysisKind) -> str:
    return item.name


def _kind(
    cls: type[Material | Section | Overlay | Coupling | Frame | Distribution | PartialFactors],
) -> str:
    return cls.kind


def _formulations() -> Registry[Formulation]:
    return Registry("formulation", _name)


def _analyses() -> Registry[AnalysisKind]:
    return Registry("analysis kind", _name)


def _materials() -> Registry[type[Material]]:
    return Registry("material kind", _kind)


def _sections() -> Registry[type[Section]]:
    return Registry("section kind", _kind)


def _overlays() -> Registry[type[Overlay]]:
    return Registry("overlay kind", _kind)


def _couplings() -> Registry[type[Coupling]]:
    return Registry("coupling kind", _kind)


def _frames() -> Registry[type[Frame]]:
    return Registry("frame kind", _kind)


def _distributions() -> Registry[type[Distribution]]:
    return Registry("distribution kind", _kind)


def _partial_factors() -> Registry[type[PartialFactors]]:
    return Registry("partial factors kind", _kind)


@dataclass(frozen=True, slots=True, kw_only=True)
class Registries:
    """One set of registries. `validate` and the JSON codec take one; default is `default`.

    Use `Registries.with_builtins()` for an isolated set, e.g. in tests.
    """

    formulations: Registry[Formulation] = field(default_factory=_formulations)
    analyses: Registry[AnalysisKind] = field(default_factory=_analyses)
    materials: Registry[type[Material]] = field(default_factory=_materials)
    sections: Registry[type[Section]] = field(default_factory=_sections)
    overlays: Registry[type[Overlay]] = field(default_factory=_overlays)
    couplings: Registry[type[Coupling]] = field(default_factory=_couplings)
    frames: Registry[type[Frame]] = field(default_factory=_frames)
    distributions: Registry[type[Distribution]] = field(default_factory=_distributions)
    partial_factors: Registry[type[PartialFactors]] = field(default_factory=_partial_factors)

    @classmethod
    def with_builtins(cls) -> "Registries":
        """A fresh set holding only fespec's own item types."""
        regs = cls()
        for material in (LinearElastic, PlateYieldMoments, Concrete, Steel, Bond, MohrCoulomb):
            regs.materials.register(material)
        for section in (Thickness, Plate, Bar, RectangularBeam, IBeam, TBeam, PolygonBeam):
            regs.sections.register(section)
        regs.overlays.register(SmearedReinforcement)
        regs.overlays.register(BeamBars)
        regs.overlays.register(PlateBars)
        regs.couplings.register(KinematicCoupling)
        regs.couplings.register(EmbeddedBars)
        regs.frames.register(Basis)
        regs.frames.register(Normal)
        for distribution in (Constant, LinearAlongPath):
            regs.distributions.register(distribution)
        for factors in (
            ConcretePartialFactors,
            SteelPartialFactors,
            BondPartialFactors,
            MohrCoulombPartialFactors,
        ):
            regs.partial_factors.register(factors)
        return regs


default = Registries.with_builtins()
"""The process-wide registries."""

formulations = default.formulations
analyses = default.analyses
materials = default.materials
sections = default.sections
overlays = default.overlays
couplings = default.couplings
frames = default.frames
distributions = default.distributions
partial_factors = default.partial_factors
