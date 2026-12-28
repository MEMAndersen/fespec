"""Loads, distributions, load cases and combinations (see docs/16-loads.md)."""

from abc import ABC
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar

from fespec.errors import SpecError
from fespec.kinematics import LoadComp
from fespec.spec._checks import check_finite, check_vector, freeze_map, is_a
from fespec.spec.names import check_name, name_problem
from fespec.spec.selectors import Selector, Target, check_target

__all__ = [
    "WEIGHTS",
    "Combination",
    "Constant",
    "Distribution",
    "LinearAlongPath",
    "Load",
    "LoadCase",
    "Per",
]


WEIGHTS: Mapping[str, LoadComp] = MappingProxyType(
    {LoadComp.GX: LoadComp.FX, LoadComp.GY: LoadComp.FY, LoadComp.GZ: LoadComp.FZ}
)
"""The components for self weight, and the force that each of them gives."""


class Per(StrEnum):
    """What a load value is measured per; fixes the target dim."""

    POINT = "point"
    LENGTH = "length"
    AREA = "area"
    VOLUME = "volume"

    @property
    def dim(self) -> int:
        """Target dim: point 0, length 1, area 2, volume 3."""
        return list(Per).index(self)

    @classmethod
    def of_dim(cls, dim: int) -> "Per":
        """The measure for a target of dim ``dim``."""
        return list(Per)[dim]


@dataclass(frozen=True, slots=True, kw_only=True)
class Distribution(ABC):
    """Base class for how a load varies over its target."""

    kind: ClassVar[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Constant(Distribution):
    """The same value everywhere on the target."""

    kind: ClassVar[str] = "constant"


@dataclass(frozen=True, slots=True, kw_only=True)
class LinearAlongPath(Distribution):
    """Linear in arc length along an open line chain.

    ``Load.components`` are the values at ``path_start``; ``end`` gives the values at the
    other end. Components missing from ``end`` keep their start value.

    Attributes:
        path_start: Point matching one end of the chain (2D input gets z = 0).
        end: Component values at the far end.
    """

    kind: ClassVar[str] = "linear_along_path"
    path_start: tuple[float, ...]
    end: Mapping[str, float] = field(hash=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "path_start", check_vector(self.path_start, what="LinearAlongPath.path_start")
        )
        object.__setattr__(self, "end", _components(self.end, what="LinearAlongPath.end"))


def _components(values: Mapping[str, float], *, what: str) -> Mapping[str, float]:
    frozen = freeze_map(values, what=what)
    for comp, value in frozen.items():
        problem = name_problem(comp)
        if problem is not None:
            msg = f"{what} key {problem}"
            raise SpecError(msg)
        check_finite(value, what=f"{what}[{comp!r}]")
    return freeze_map({k: float(v) for k, v in frozen.items()}, what=what)


@dataclass(frozen=True, slots=True, kw_only=True)
class Load:
    """A distributed or concentrated load.

    Attributes:
        target: Region. A plain string takes its dim from ``per``, which is then required.
        components: Load component to value, e.g. ``{LoadComp.FZ: -2.0}``.
        per: Measure of the values; inferred from a selector target when omitted.
        distribution: How the values vary over the target.
        frame: Name of a spec frame for ``fn ft1 ft2``; None means global axes.
        into: Domain a pressure pushes into. Needed where the target has domain elements on
            both sides; otherwise it is the one the target bounds.
    """

    target: Target
    components: Mapping[str, float] = field(hash=False)
    per: Per | None = None
    distribution: Distribution = field(default_factory=Constant)
    frame: str | None = None
    into: str | None = None

    def __post_init__(self) -> None:
        check_target(self.target, what="Load.target")
        components = _components(self.components, what="Load.components")
        if not components:
            msg = "Load.components must not be empty"
            raise SpecError(msg)
        object.__setattr__(self, "components", components)
        per = None if self.per is None else _per(self.per)
        if isinstance(self.target, Selector):
            if per is None:
                per = Per.of_dim(self.target.dim)
            elif per.dim != self.target.dim:
                msg = f"Load.per={per.value!r} needs a dim {per.dim} target, got {self.target}"
                raise SpecError(msg)
        elif per is None:
            msg = (
                f"Load.target {self.target!r} is a plain label, so Load.per is required "
                "to fix its dim; or write Label(name, dim)"
            )
            raise SpecError(msg)
        object.__setattr__(self, "per", per)
        if not is_a(self.distribution, Distribution):
            msg = f"Load.distribution must be a Distribution, got {self.distribution!r}"
            raise SpecError(msg)
        if isinstance(self.distribution, LinearAlongPath) and per is not Per.LENGTH:
            msg = "LinearAlongPath needs per='length'"
            raise SpecError(msg)
        if self.frame is not None:
            check_name(self.frame, what="Load.frame")
        self._check_pressure()
        self._check_weight()

    def _check_pressure(self) -> None:
        if LoadComp.PRESSURE not in self.components:
            if self.into is not None:
                msg = "Load.into is only for a load with the component 'pressure'"
                raise SpecError(msg)
            return
        if self.into is not None:
            check_name(self.into, what="Load.into")
        if len(self.components) > 1:
            msg = f"a pressure needs a load of its own, got components {sorted(self.components)}"
            raise SpecError(msg)
        if self.frame is not None:
            msg = "a pressure follows the normal of each element; Load.frame must be None"
            raise SpecError(msg)
        if self.per not in {Per.LENGTH, Per.AREA}:
            msg = f"a pressure acts per length or per area, got per={self.per!r}"
            raise SpecError(msg)

    def _check_weight(self) -> None:
        if not WEIGHTS.keys() & self.components.keys():
            return
        if not self.components.keys() <= WEIGHTS.keys():
            msg = f"self weight needs a load of its own, got components {sorted(self.components)}"
            raise SpecError(msg)
        if self.frame is not None:
            msg = "self weight acts along the global axes; Load.frame must be None"
            raise SpecError(msg)
        if self.per is Per.POINT:
            msg = "a point has no self weight; got per='point'"
            raise SpecError(msg)
        if not isinstance(self.distribution, Constant):
            msg = "self weight takes its size from the domain; Load.distribution must be Constant()"
            raise SpecError(msg)

    @classmethod
    def pressure(
        cls,
        target: Target,
        value: float,
        *,
        into: str | None = None,
        per: Per | None = None,
        distribution: Distribution | None = None,
    ) -> "Load":
        """A load normal to a curve or surface; positive values push into the material.

        Every element is loaded along its own normal, so a target may turn a corner and a
        pressure all the way round a body is in balance. On a curve the value is a force per
        length: for a disc, the pressure on its edge times its thickness.

        Args:
            target: Curve or surface that bounds a domain.
            value: Pressure, at ``path_start`` for a `LinearAlongPath`.
            into: Domain to push into, where the target has elements on both sides.
            per: As in `Load`.
            distribution: As in `Load`, with ``end={"pressure": ...}``.
        """
        return cls(
            target=target,
            components={LoadComp.PRESSURE: value},
            per=per,
            distribution=distribution or Constant(),
            into=into,
        )

    @property
    def dim(self) -> int:
        """Target dim, from ``per``."""
        assert self.per is not None  # noqa: S101 - set in __post_init__
        return self.per.dim


def _per(value: object) -> Per:
    try:
        return Per(value)
    except ValueError:
        msg = f"Load.per must be one of {[p.value for p in Per]}, got {value!r}"
        raise SpecError(msg) from None


@dataclass(frozen=True, slots=True, kw_only=True)
class LoadCase:
    """Loads applied together.

    Attributes:
        scaled: Loads multiplied by the load factor in FELA; applied as is in FESA.
        constant: Loads never scaled (FELA dead load).
    """

    scaled: Mapping[str, Load] = field(default_factory=dict[str, Load], hash=False)
    constant: Mapping[str, Load] = field(default_factory=dict[str, Load], hash=False)

    def __post_init__(self) -> None:
        scaled = freeze_map(self.scaled, what="LoadCase.scaled")
        constant = freeze_map(self.constant, what="LoadCase.constant")
        for role, loads in (("scaled", scaled), ("constant", constant)):
            for load in loads.values():
                if not is_a(load, Load):
                    msg = f"LoadCase.{role} values must be Load, got {load!r}"
                    raise SpecError(msg)
        object.__setattr__(self, "scaled", scaled)
        object.__setattr__(self, "constant", constant)

    @property
    def loads(self) -> Mapping[str, Load]:
        """Scaled and constant loads in one mapping (names must not repeat)."""
        return {**self.scaled, **self.constant}


@dataclass(frozen=True, slots=True, kw_only=True)
class Combination:
    """A factored sum of load cases. FELA keeps each case's scaled/constant split.

    Attributes:
        factors: Load case name to factor.
    """

    factors: Mapping[str, float] = field(hash=False)

    def __post_init__(self) -> None:
        factors = freeze_map(self.factors, what="Combination.factors")
        if not factors:
            msg = "Combination.factors must not be empty"
            raise SpecError(msg)
        for case, factor in factors.items():
            check_name(case, what="Combination.factors key")
            check_finite(factor, what=f"Combination.factors[{case!r}]")
        object.__setattr__(self, "factors", factors)
