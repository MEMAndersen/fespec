"""Couplings: links between model parts beyond shared-node continuity (docs/18-couplings.md)."""

from abc import ABC
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from typing import ClassVar

from fespec.errors import SpecError
from fespec.spec._checks import check_names, check_positive, check_vector, freeze_map, is_a
from fespec.spec.names import check_name
from fespec.spec.selectors import Selector, Target, check_target

__all__ = ["BarEnd", "Continued", "Coupling", "EmbeddedBars", "KinematicCoupling"]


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
    """What holds a bar end inside the model; see `Continued` for a bar that goes on.

    Skewed bars and symmetry lines need some care: see docs/05-bar-ends.md.

    ``FREE``: nothing, so the bar stress is zero there and builds up through bond.
    ``ANCHORED``: a hook, loop or plate, or a support or symmetry line. The bar can carry stress
    at the end itself, and hands that force to its host at the tip.
    """

    FREE = "free"
    ANCHORED = "anchored"


@dataclass(frozen=True, slots=True)
class Continued:
    """A bar end that goes on into a kinematic coupling.

    The end force acts on the point of the coupling, with its lever arm from the tip, and not on
    the host.

    Attributes:
        coupling: Name of a `KinematicCoupling` in the spec.
    """

    coupling: str

    def __post_init__(self) -> None:
        check_name(self.coupling, what="Continued.coupling")


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddedBars(Coupling):
    """A group of equal reinforcement bars that cross their host elements freely.

    The bars differ only in position, e.g. all stirrups of a beam. They are not part of the mesh:
    ``resolve`` splits them into segments that each lie in one host element
    (`ResolvedEmbeddedBars`). Give a curved bar as a polyline that is fine enough.

    Example::

        EmbeddedBars(
            lines=[((x, 0.05), (x, 0.95)) for x in (0.2, 0.4, 0.6)],
            hosts={"beam": "C30_bond"},
            material="B500",
            section="2d10",
        )

    Attributes:
        lines: One polyline per bar, each of two or more points (2D input gets z = 0). Stored as
            tuples.
        hosts: Name of each domain the bars lie in (discs and solids, or beams and plates), to the
            name of the `Bond` material it offers them, or None for a bond without limit. A bar may
            cross from one host to another.
        material: Name of the material of the bars in the spec, e.g. a `Steel`.
        section: Name of a `Bar` section in the spec, for each line.
        start: What holds each bar at its first point: a `BarEnd` or `Continued`.
        end: What holds each bar at its last point.
        averaging_width: Width over which the bars are averaged in plates, across their direction
            (docs/23-reinforced-sections.md). Needed if a host is a plate, and only then.
    """

    kind: ClassVar[str] = "embedded_bars"
    lines: Sequence[Sequence[Sequence[float]]]
    hosts: Mapping[str, str | None] = field(hash=False)
    material: str
    section: str
    start: BarEnd | Continued = BarEnd.FREE
    end: BarEnd | Continued = BarEnd.FREE
    averaging_width: float | None = None

    def __post_init__(self) -> None:
        if not is_a(self.lines, (tuple, list)) or not self.lines:
            msg = f"EmbeddedBars.lines must be one or more polylines, got {self.lines!r}"
            raise SpecError(msg)
        lines = tuple(
            _polyline(line, what=f"EmbeddedBars.lines[{i}]") for i, line in enumerate(self.lines)
        )
        object.__setattr__(self, "lines", lines)
        hosts = freeze_map(self.hosts, what="EmbeddedBars.hosts (domain name to bond name)")
        if not hosts:
            msg = "EmbeddedBars.hosts must not be empty"
            raise SpecError(msg)
        for host, bond in hosts.items():
            check_name(host, what="EmbeddedBars.hosts")
            if bond is not None:
                check_name(bond, what=f"EmbeddedBars.hosts[{host!r}]")
        object.__setattr__(self, "hosts", hosts)
        check_name(self.material, what="EmbeddedBars.material")
        check_name(self.section, what="EmbeddedBars.section")
        object.__setattr__(self, "start", _bar_end(self.start, what="EmbeddedBars.start"))
        object.__setattr__(self, "end", _bar_end(self.end, what="EmbeddedBars.end"))
        if self.averaging_width is not None:
            check_positive(self.averaging_width, what="EmbeddedBars.averaging_width")


def _polyline(points: Sequence[Sequence[float]], *, what: str) -> tuple[tuple[float, ...], ...]:
    if not is_a(points, (tuple, list)) or len(points) < 2:
        msg = f"{what} must be two or more points, got {points!r}"
        raise SpecError(msg)
    checked = tuple(check_vector(p, what=f"{what}[{i}]") for i, p in enumerate(points))
    for i, (a, b) in enumerate(pairwise(checked)):
        if a == b:
            msg = f"{what}: points {i} and {i + 1} are the same point {a}"
            raise SpecError(msg)
    return checked


def _bar_end(value: str | Continued, *, what: str) -> BarEnd | Continued:
    if isinstance(value, Continued):
        return value
    try:
        return BarEnd(value)
    except ValueError:
        ends = [e.value for e in BarEnd]
        msg = f"{what} must be one of {ends} or Continued(coupling), got {value!r}"
        raise SpecError(msg) from None
