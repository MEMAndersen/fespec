"""fespec: a plain-data model specification for finite element models."""

from fespec import registries
from fespec.errors import FespecError, RegistryError, SpecError, ValidationError
from fespec.kinematics import CONJUGATE, Carrier, Dof, LoadComp, Slots
from fespec.registries import Registries, formulations
from fespec.registry import AnalysisKind, Formulation, Registry
from fespec.resolve.domains import ElementTable, ResolvedDomain, ResolvedOverlay
from fespec.resolve.model import ResolvedModel, resolve
from fespec.spec.analysis import LOAD_FACTOR, LOAD_FACTORS, Analysis
from fespec.spec.domains import Domain, Overlay, SmearedReinforcement
from fespec.spec.frames import Basis, Frame
from fespec.spec.loads import (
    Combination,
    Constant,
    Distribution,
    LinearAlongPath,
    Load,
    LoadCase,
    Per,
)
from fespec.spec.materials import Concrete, LinearElastic, Material, PlateYieldMoments, Steel
from fespec.spec.model import ModelSpec
from fespec.spec.sections import Plate, Section, Thickness
from fespec.spec.selectors import AllOf, AnyOf, Label, Minus, Selector
from fespec.spec.supports import Support
from fespec.validate import validate
from fespec.validation.issues import Issue, Severity, ValidationReport

__version__ = "0.0.0"
__all__ = [
    "CONJUGATE",
    "LOAD_FACTOR",
    "LOAD_FACTORS",
    "AllOf",
    "Analysis",
    "AnalysisKind",
    "AnyOf",
    "Basis",
    "Carrier",
    "Combination",
    "Concrete",
    "Constant",
    "Distribution",
    "Dof",
    "Domain",
    "ElementTable",
    "FespecError",
    "Formulation",
    "Frame",
    "Issue",
    "Label",
    "LinearAlongPath",
    "LinearElastic",
    "Load",
    "LoadCase",
    "LoadComp",
    "Material",
    "Minus",
    "ModelSpec",
    "Overlay",
    "Per",
    "Plate",
    "PlateYieldMoments",
    "Registries",
    "Registry",
    "RegistryError",
    "ResolvedDomain",
    "ResolvedModel",
    "ResolvedOverlay",
    "Section",
    "Selector",
    "Severity",
    "Slots",
    "SmearedReinforcement",
    "SpecError",
    "Steel",
    "Support",
    "Thickness",
    "ValidationError",
    "ValidationReport",
    "__version__",
    "formulations",
    "registries",
    "resolve",
    "validate",
]
