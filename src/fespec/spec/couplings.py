"""Couplings: links between model parts beyond shared-node continuity (docs/18-couplings.md)."""

from abc import ABC
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from typing import ClassVar

from fespec.errors import SpecError
from fespec.spec._checks import check_names, check_vector, freeze_map, is_a
from fespec.spec.names import check_name
from fespec.spec.selectors import Selector, Target, check_target

__all__ = ["BarEnd", "Coupling", "EmbeddedBar", "KinematicCoupling"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Coupling(ABC):
    """Base class for coupling kinds. Subclasses set ``kind`` and register."""

    kind: ClassVar[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class KinematicCoupling(Coupling):
    """Ties the nodes of a curve or surface rigidly to one point (rigid-body motion).

    The point's node gets ``components`` in the DOF layout, so supports and loads can target
    the point label like any other point. Each target node follows the point's translation
    and (small) rotation in those components; see `fespec.constraints`.

    Attributes:
        target: Coupled curve or surface; must be a selector (``Label(name, dim)``), since a
            plain string cannot say which dim is meant.
        point: Point label (dim 0) of the coupling node; a plain string means dim 0.
        components: Global components the point carries and couples, e.g. ``(ux, uy, rz)``.
    """

    kind: ClassVar[str] = "kinematic"
    target: Selector
    point: Target
    components: tuple[str, ...]

    def __post_init__(self) -> None:
        if not is_a(self.target, Selector):
            msg = (
                "KinematicCoupling.target must be a selector such as Label(name, dim), "
                f"got {self.target!r}"
            )
            raise SpecError(msg)
        check_target(self.point, what="KinematicCoupling.point")
        if isinstance(self.point, Selector) and self.point.dim != 0:
            msg = f"KinematicCoupling.point must have dim 0, got dim {self.point.dim}"
            raise SpecError(msg)
        comps = check_names(self.components, what="KinematicCoupling.components")
        if not comps:
            msg = "KinematicCoupling.components must not be empty"
            raise SpecError(msg)
        object.__setattr__(self, "components", comps)


class BarEnd(StrEnum):
    """What holds a bar end.

    ``FREE``: nothing, so the bar stress is zero there and builds up through bond.
    ``ANCHORED``: a hook, loop, plate or a lap outside the model, so the bar can carry stress at
    the end itself.
    """

    FREE = "free"
    ANCHORED = "anchored"


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddedBar(Coupling):
    """A reinforcement bar that crosses its host elements freely.

    The bar is not part of the mesh. ``resolve`` splits it into segments that each lie in one
    host element (`ResolvedEmbeddedBar`). Give a curved bar as a polyline that is fine enough.

    Attributes:
        points: Two or more points along the bar (2D input gets z = 0).
        hosts: Name of each domain the bar lies in, to the name of the `Bond` material it
            offers the bar, or None for a bond without limit. The bar may cross from one host
            to another.
        material: Name of the bar's material in the spec, e.g. a `Steel`.
        section: Name of a `Bar` section in the spec.
        start: What holds the bar at the first point.
        end: What holds the bar at the last point.
    """

    kind: ClassVar[str] = "embedded_bar"
    points: tuple[tuple[float, ...], ...]
    hosts: Mapping[str, str | None] = field(hash=False)
    material: str
    section: str
    start: BarEnd = BarEnd.FREE
    end: BarEnd = BarEnd.FREE

    def __post_init__(self) -> None:
        if not is_a(self.points, (tuple, list)) or len(self.points) < 2:
            msg = f"EmbeddedBar.points must be two or more points, got {self.points!r}"
            raise SpecError(msg)
        points = tuple(
            check_vector(p, what=f"EmbeddedBar.points[{i}]") for i, p in enumerate(self.points)
        )
        for i, (a, b) in enumerate(pairwise(points)):
            if a == b:
                msg = f"EmbeddedBar.points[{i}] and [{i + 1}] are the same point {a}"
                raise SpecError(msg)
        object.__setattr__(self, "points", points)
        hosts = freeze_map(self.hosts, what="EmbeddedBar.hosts (domain name to bond name)")
        if not hosts:
            msg = "EmbeddedBar.hosts must not be empty"
            raise SpecError(msg)
        for host, bond in hosts.items():
            check_name(host, what="EmbeddedBar.hosts")
            if bond is not None:
                check_name(bond, what=f"EmbeddedBar.hosts[{host!r}]")
        object.__setattr__(self, "hosts", hosts)
        check_name(self.material, what="EmbeddedBar.material")
        check_name(self.section, what="EmbeddedBar.section")
        object.__setattr__(self, "start", _bar_end(self.start, what="EmbeddedBar.start"))
        object.__setattr__(self, "end", _bar_end(self.end, what="EmbeddedBar.end"))


def _bar_end(value: str, *, what: str) -> BarEnd:
    try:
        return BarEnd(value)
    except ValueError:
        msg = f"{what} must be one of {[e.value for e in BarEnd]}, got {value!r}"
        raise SpecError(msg) from None
