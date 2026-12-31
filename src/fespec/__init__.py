"""fespec: a plain-data model specification for finite element models."""

from fespec import registries
from fespec.cuts import CutBar, PlateLayer, SectionCut, beam_cut, layers_at, section_at, strip_at
from fespec.errors import FespecError, RegistryError, SpecError, ValidationError
from fespec.kinematics import CONJUGATE, Carrier, Dof, LoadComp, Slots
from fespec.registries import Registries, formulations
from fespec.registry import AnalysisKind, Formulation, Registry
from fespec.resolve.couplings import ResolvedCoupling, ResolvedKinematicCoupling
from fespec.resolve.dofs import CarrierLayout, DofLayout
from fespec.resolve.domains import ElementTable, ResolvedDomain, ResolvedOverlay
from fespec.resolve.embedded import BarHosts, ResolvedEmbeddedBars
from fespec.resolve.frames import ResolvedFrame
from fespec.resolve.loads import ResolvedLoad, ResolvedLoadCase
from fespec.resolve.model import ResolvedModel, design_materials, resolve
from fespec.resolve.section_bars import ResolvedSectionBars
from fespec.resolve.supports import Projection, ResolvedSupports
from fespec.resolve.topology import ElementEntities, Topology
from fespec.spec.analysis import LOAD_FACTOR, LOAD_FACTORS, Analysis
from fespec.spec.couplings import BarEnd, Continued, Coupling, EmbeddedBars, KinematicCoupling
from fespec.spec.curves import Curve, ParabolaRectangle, StressStrain
from fespec.spec.domains import BeamBars, Domain, Overlay, PlateBars, SmearedReinforcement, Taper
from fespec.spec.factors import (
    BondPartialFactors,
    ConcretePartialFactors,
    MohrCoulombPartialFactors,
    PartialFactors,
    PartialFactorSet,
    SteelPartialFactors,
)
from fespec.spec.frames import Basis, Frame, Normal
from fespec.spec.loads import (
    Combination,
    Constant,
    Distribution,
    LinearAlongPath,
    Load,
    LoadCase,
    Per,
)
from fespec.spec.materials import (
    Bond,
    Concrete,
    LinearElastic,
    Material,
    MohrCoulomb,
    PlateYieldMoments,
    Steel,
)
from fespec.spec.model import ModelSpec
from fespec.spec.placement import Around, At, Between, Placement, Row
from fespec.spec.sections import (
    Bar,
    BeamSection,
    IBeam,
    Plate,
    PolygonBeam,
    RectangularBeam,
    Section,
    SectionPart,
    TBeam,
    Thickness,
)
from fespec.spec.selectors import AllOf, AnyOf, Label, Minus, Selector
from fespec.spec.supports import Support
from fespec.validate import validate
from fespec.validation.issues import Issue, Severity, ValidationReport

__version__ = "0.3.0"
__all__ = [
    "CONJUGATE",
    "LOAD_FACTOR",
    "LOAD_FACTORS",
    "AllOf",
    "Analysis",
    "AnalysisKind",
    "AnyOf",
    "Around",
    "At",
    "Bar",
    "BarEnd",
    "BarHosts",
    "Basis",
    "BeamBars",
    "BeamSection",
    "Between",
    "Bond",
    "BondPartialFactors",
    "Carrier",
    "CarrierLayout",
    "Combination",
    "Concrete",
    "ConcretePartialFactors",
    "Constant",
    "Continued",
    "Coupling",
    "Curve",
    "CutBar",
    "Distribution",
    "Dof",
    "DofLayout",
    "Domain",
    "ElementEntities",
    "ElementTable",
    "EmbeddedBars",
    "FespecError",
    "Formulation",
    "Frame",
    "IBeam",
    "Issue",
    "KinematicCoupling",
    "Label",
    "LinearAlongPath",
    "LinearElastic",
    "Load",
    "LoadCase",
    "LoadComp",
    "Material",
    "Minus",
    "ModelSpec",
    "MohrCoulomb",
    "MohrCoulombPartialFactors",
    "Normal",
    "Overlay",
    "ParabolaRectangle",
    "PartialFactorSet",
    "PartialFactors",
    "Per",
    "Placement",
    "Plate",
    "PlateBars",
    "PlateLayer",
    "PlateYieldMoments",
    "PolygonBeam",
    "Projection",
    "RectangularBeam",
    "Registries",
    "Registry",
    "RegistryError",
    "ResolvedCoupling",
    "ResolvedDomain",
    "ResolvedEmbeddedBars",
    "ResolvedFrame",
    "ResolvedKinematicCoupling",
    "ResolvedLoad",
    "ResolvedLoadCase",
    "ResolvedModel",
    "ResolvedOverlay",
    "ResolvedSectionBars",
    "ResolvedSupports",
    "Row",
    "Section",
    "SectionCut",
    "SectionPart",
    "Selector",
    "Severity",
    "Slots",
    "SmearedReinforcement",
    "SpecError",
    "Steel",
    "SteelPartialFactors",
    "StressStrain",
    "Support",
    "TBeam",
    "Taper",
    "Thickness",
    "Topology",
    "ValidationError",
    "ValidationReport",
    "__version__",
    "beam_cut",
    "design_materials",
    "formulations",
    "layers_at",
    "registries",
    "resolve",
    "section_at",
    "strip_at",
    "validate",
]
