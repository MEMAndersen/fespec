"""Domains and overlays (see docs/15-domains.md)."""

from abc import ABC
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar

from fespec.spec._checks import JsonValue, check_finite, check_positive, freeze_map
from fespec.spec.names import check_name
from fespec.spec.selectors import Target, check_target

__all__ = ["Domain", "Overlay", "SmearedReinforcement"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Domain:
    """Assigns a formulation, material and section to a region.

    Attributes:
        target: Region; a plain string takes its dim from the formulation.
        formulation: Registered formulation name (a consumer `StrEnum` member fits).
        material: Name of a material in the spec.
        section: Name of a section in the spec, or None if the formulation needs none.
        options: Per-domain options, checked against ``Formulation.params``.
    """

    target: Target
    formulation: str
    material: str
    section: str | None = None
    options: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue], hash=False)

    def __post_init__(self) -> None:
        check_target(self.target, what="Domain.target")
        check_name(self.formulation, what="Domain.formulation")
        check_name(self.material, what="Domain.material")
        if self.section is not None:
            check_name(self.section, what="Domain.section")
        object.__setattr__(self, "options", freeze_map(self.options, what="Domain.options"))


@dataclass(frozen=True, slots=True, kw_only=True)
class Overlay(ABC):
    """Base class for additive region data, e.g. smeared reinforcement.

    A plain-string ``target`` takes the dim of the domains whose formulation accepts this
    overlay kind; they must agree.
    """

    kind: ClassVar[str]
    target: Target

    def __post_init__(self) -> None:
        check_target(self.target, what=f"{type(self).__name__}.target")


@dataclass(frozen=True, slots=True, kw_only=True)
class SmearedReinforcement(Overlay):
    """One layer of smeared reinforcement.

    Attributes:
        material: Name of the steel material.
        rho: Reinforcement ratio (area per unit width over thickness).
        angle: Bar direction in degrees from the global x axis, in the element plane.
    """

    kind: ClassVar[str] = "smeared_reinforcement"
    material: str
    rho: float
    angle: float = 0.0

    def __post_init__(self) -> None:
        Overlay.__post_init__(self)
        check_name(self.material, what="SmearedReinforcement.material")
        check_positive(self.rho, what="SmearedReinforcement.rho")
        check_finite(self.angle, what="SmearedReinforcement.angle")
