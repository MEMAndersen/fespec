"""fespec: a plain-data model specification for finite element models."""

from fespec.errors import FespecError, RegistryError, SpecError, ValidationError
from fespec.kinematics import CONJUGATE, Carrier, Dof, LoadComp, Slots
from fespec.registry import Formulation, Registry, formulations
from fespec.spec.selectors import AllOf, AnyOf, Label, Minus, Selector
from fespec.validation.issues import Issue, Severity, ValidationReport

__version__ = "0.0.0"
__all__ = [
    "CONJUGATE",
    "AllOf",
    "AnyOf",
    "Carrier",
    "Dof",
    "FespecError",
    "Formulation",
    "Issue",
    "Label",
    "LoadComp",
    "Minus",
    "Registry",
    "RegistryError",
    "Selector",
    "Severity",
    "Slots",
    "SpecError",
    "ValidationError",
    "ValidationReport",
    "__version__",
    "formulations",
]
