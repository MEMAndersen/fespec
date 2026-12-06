"""fespec: a plain-data model specification for finite element models."""

from fespec.errors import FespecError, RegistryError, SpecError, ValidationError
from fespec.kinematics import CONJUGATE, Carrier, Dof, LoadComp
from fespec.registry import Formulation, Registry, formulations
from fespec.spec.selectors import Difference, Intersection, Label, Selector, Union
from fespec.validation.issues import Issue, Severity, ValidationReport

__version__ = "0.0.0"
__all__ = [
    "CONJUGATE",
    "Carrier",
    "Difference",
    "Dof",
    "FespecError",
    "Formulation",
    "Intersection",
    "Issue",
    "Label",
    "LoadComp",
    "Registry",
    "RegistryError",
    "Selector",
    "Severity",
    "SpecError",
    "Union",
    "ValidationError",
    "ValidationReport",
    "__version__",
    "formulations",
]
