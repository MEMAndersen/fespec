"""Registries of named, consumer-provided declarations (D2: explicit registration).

`Registry` is one generic class; the process-wide instances live in `fespec.registries`.
"""

import difflib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal, override

from shapemesh import ElementType

from fespec.cells import reference_cell
from fespec.errors import RegistryError, SpecError
from fespec.kinematics import CONJUGATE, Carrier, Dof, Slots
from fespec.spec.loads import Per
from fespec.spec.names import check_name, name_problem

__all__ = ["AnalysisKind", "Formulation", "Registry", "element_dim"]

_CLOSE_MATCHES = 3


class Registry[T]:
    """Named items of one kind, e.g. formulations.

    Args:
        kind: What the items are, for messages (``"formulation"``).
        key: Returns the registered name of an item.
    """

    def __init__(self, kind: str, key: Callable[[T], str]) -> None:
        self.kind = kind
        self._key = key
        self._items: dict[str, T] = {}

    def register(self, item: T, *, replace: bool = False) -> T:
        """Add ``item`` under its name and return it (usable as a decorator).

        Raises:
            RegistryError: If the name is taken and ``replace`` is False.
        """
        name = self._key(item)
        if not replace and name in self._items and self._items[name] != item:
            msg = f"{self.kind} {name!r} is already registered; pass replace=True to override"
            raise RegistryError(msg)
        self._items[name] = item
        return item

    def unregister(self, name: str) -> None:
        """Remove ``name``. Mainly for tests.

        Raises:
            RegistryError: If ``name`` is not registered.
        """
        self.get(name)
        del self._items[name]

    def get(self, name: str) -> T:
        """Return the item registered as ``name``.

        Raises:
            RegistryError: If unknown; the message lists close matches and known names.
        """
        try:
            return self._items[name]
        except KeyError:
            raise RegistryError(self.unknown_message(name)) from None

    def unknown_message(self, name: str) -> str:
        """Message for an unknown name, shared by `get` and validation issues."""
        known = self.names()
        msg = f"unknown {self.kind} {name!r}"
        close = difflib.get_close_matches(name, known, n=_CLOSE_MATCHES)
        if close:
            msg += f"; did you mean {' or '.join(map(repr, close))}?"
        return msg + (f" Known: {', '.join(known)}" if known else " Nothing is registered.")

    def names(self) -> tuple[str, ...]:
        """Registered names, sorted."""
        return tuple(sorted(self._items))

    def __contains__(self, name: object) -> bool:
        return name in self._items

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())

    def __len__(self) -> int:
        return len(self._items)

    @override
    def __repr__(self) -> str:
        return f"Registry({self.kind!r}, {len(self)} items)"


_DIM_BY_PREFIX = (("POINT", 0), ("LINE", 1), ("TRI", 2), ("QUAD", 2))


def element_dim(element_type: ElementType) -> int:
    """Topological dimension of a shapemesh element type."""
    for prefix, dim in _DIM_BY_PREFIX:
        if element_type.name.startswith(prefix):
            return dim
    return 3


@dataclass(frozen=True, slots=True, kw_only=True)
class Formulation:
    """Declaration of an element formulation implemented by a consumer.

    The spec refers to a formulation by ``name``; fespec never runs element code.

    Attributes:
        name: Registered name, e.g. ``"disc.stress.tri6"``.
        dim: Topological dim of host elements (1-3).
        element_types: shapemesh element types accepted.
        dofs: Slots per carrier, e.g. ``{Carrier.VERTEX: Slots(Dof.UX, Dof.UY)}``. Stored
            in `Carrier` order. Edges need dim >= 2 and faces dim 3; use `Carrier.CELL` for
            per-element components.
        load_components: Accepted load components. Empty means the conjugates of the core
            `Dof` members in ``dofs``; registered extras must be listed explicitly.
        load_components_by_per: Optional narrower lists per load measure, e.g. a plate that
            takes moments at points and on lines but only pressure on its area:
            ``{Per.AREA: ("fz",)}``. A measure not listed accepts all ``load_components``.
            Each list must be a subset of ``load_components``.
        section_kinds: Accepted section kinds; empty means no section.
        section_optional_for: Material kinds that may go without a section although
            ``section_kinds`` is not empty, e.g. a plate whose material gives its yield moments.
            A subset of ``material_kinds``.
        material_kinds: Accepted material kinds.
        overlay_kinds: Accepted overlay kinds, e.g. ``"smeared_reinforcement"``.
        tapers: Whether a domain may have a `Taper` as its section. A consumer that sets this must
            read the section with `ResolvedDomain.section_at`.
        bars_in_section: Whether `EmbeddedBars` may lie in its beams or plates. A consumer that sets
            this must read them with `fespec.cuts`.
        plane: ``"xy"`` if host elements must lie in the XY plane.
        params: Optional per-domain options dataclass.
    """

    name: str
    dim: int
    element_types: frozenset[ElementType]
    dofs: Mapping[Carrier, Slots] = field(hash=False)
    load_components: tuple[str, ...] = ()
    load_components_by_per: Mapping[Per, tuple[str, ...]] = field(
        default_factory=dict[Per, tuple[str, ...]], hash=False
    )
    section_kinds: frozenset[str] = frozenset()
    section_optional_for: frozenset[str] = frozenset()
    material_kinds: frozenset[str] = frozenset()
    overlay_kinds: frozenset[str] = frozenset()
    tapers: bool = False
    bars_in_section: bool = False
    plane: Literal["xy", "any"] = "any"
    params: type | None = None

    def __post_init__(self) -> None:
        check_name(self.name, what="Formulation.name")
        where = f"Formulation {self.name!r}"
        if isinstance(self.dim, bool) or self.dim not in {1, 2, 3}:
            msg = f"{where}: dim must be 1, 2 or 3, got {self.dim!r}"
            raise SpecError(msg)
        self._check_element_types(where)
        dofs = self._normalized_dofs(where)
        object.__setattr__(self, "dofs", MappingProxyType(dofs))
        if not self.load_components:
            conj = tuple(CONJUGATE[Dof(c)] for c in self.components if c in Dof)
            object.__setattr__(self, "load_components", tuple(dict.fromkeys(conj)))
        _check_names(self.load_components, what=f"{where}: load_components")
        object.__setattr__(
            self, "load_components_by_per", MappingProxyType(self._normalized_by_per(where))
        )
        _check_names(self.section_kinds, what=f"{where}: section_kinds")
        _check_names(self.material_kinds, what=f"{where}: material_kinds")
        if not self.section_optional_for <= self.material_kinds:
            unknown = sorted(self.section_optional_for - self.material_kinds)
            msg = f"{where}: section_optional_for has {unknown}, which are not in material_kinds"
            raise SpecError(msg)
        _check_names(self.overlay_kinds, what=f"{where}: overlay_kinds")
        if self.plane not in {"xy", "any"}:
            msg = f"{where}: plane must be 'xy' or 'any', got {self.plane!r}"
            raise SpecError(msg)

    def accepted_loads(self, per: Per) -> tuple[str, ...]:
        """Load components accepted on targets measured ``per``."""
        return self.load_components_by_per.get(per, self.load_components)

    def _normalized_by_per(self, where: str) -> dict[Per, tuple[str, ...]]:
        result: dict[Per, tuple[str, ...]] = {}
        for key, comps in self.load_components_by_per.items():
            try:
                per = Per(key)
            except ValueError:
                msg = f"{where}: load_components_by_per keys must be {[p.value for p in Per]}"
                raise SpecError(msg) from None
            names = tuple(comps)
            _check_names(names, what=f"{where}: load_components_by_per[{per.value!r}]")
            extra = sorted(set(names) - set(self.load_components))
            if extra:
                msg = (
                    f"{where}: load_components_by_per[{per.value!r}] has {extra}, which are "
                    "not in load_components"
                )
                raise SpecError(msg)
            result[per] = names
        return {p: result[p] for p in Per if p in result}

    def _check_element_types(self, where: str) -> None:
        if not self.element_types:
            msg = f"{where}: element_types must not be empty"
            raise SpecError(msg)
        wrong = sorted(t.name for t in self.element_types if element_dim(t) != self.dim)
        if wrong:
            msg = f"{where}: element types {wrong} do not have dim {self.dim}"
            raise SpecError(msg)

    def _normalized_dofs(self, where: str) -> dict[Carrier, Slots]:
        try:
            given = {Carrier(k): v for k, v in self.dofs.items()}
        except ValueError as exc:
            msg = f"{where}: dofs keys must be carriers {[c.value for c in Carrier]}: {exc}"
            raise SpecError(msg) from None
        if not given:
            msg = f"{where}: dofs must declare at least one carrier"
            raise SpecError(msg)
        for carrier, slots in given.items():
            if not isinstance(slots, Slots):  # pyright: ignore[reportUnnecessaryIsInstance]
                msg = f"{where}: dofs[{carrier.value!r}] must be Slots(...), got {slots!r}"
                raise SpecError(msg)
            if carrier.dim is not None and carrier.dim > self.dim:
                msg = (
                    f"{where}: carrier {carrier.value!r} needs a formulation dim of at least "
                    f"{carrier.dim}; use 'cell' for per-element components"
                )
                raise SpecError(msg)
        self._check_carrier_support(given, where)
        return {c: given[c] for c in Carrier if c in given}

    def _check_carrier_support(self, given: Mapping[Carrier, Slots], where: str) -> None:
        for carrier, attr in ((Carrier.EDGE, "edges"), (Carrier.FACE, "faces")):
            if carrier not in given:
                continue
            missing = sorted(
                t.name
                for t in self.element_types
                if getattr(reference_cell(t), attr) is None
                or (carrier is Carrier.FACE and reference_cell(t).family not in {"tri", "tet"})
            )
            if missing:
                msg = f"{where}: {carrier.value} carriers are not tabulated for {missing} yet"
                raise SpecError(msg)
        local = {Dof.UN, Dof.UT1, Dof.UT2}
        for carrier, entity_dim in ((Carrier.EDGE, 1), (Carrier.FACE, 2)):
            slots = given.get(carrier)
            wrong_dim = entity_dim != self.dim - 1 or (entity_dim == 1 and self.plane != "xy")
            if slots and wrong_dim and local & set(slots.components):
                msg = (
                    f"{where}: un/ut1/ut2 on {carrier.value}s need a dim {entity_dim + 1} "
                    "formulation (edges: in the XY plane), where the entity has a normal"
                )
                raise SpecError(msg)

    @property
    def components(self) -> tuple[str, ...]:
        """All components over all carriers, first appearance order."""
        return tuple(dict.fromkeys(c for s in self.dofs.values() for c in s.components))


def _check_names(values: tuple[str, ...] | frozenset[str], *, what: str) -> None:
    for value in values:
        problem = name_problem(value)
        if problem is not None:
            msg = f"{what}: {problem}"
            raise SpecError(msg)
    if isinstance(values, tuple) and len(set(values)) != len(values):
        msg = f"{what} has duplicates: {values!r}"
        raise SpecError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalysisKind:
    """Declaration of an analysis kind implemented by a consumer.

    Attributes:
        name: Registered name, e.g. ``"fela.lower_bound"``.
        formulations: Formulation names this analysis can run.
        options: Optional options dataclass; ``Analysis.options`` must construct it.
    """

    name: str
    formulations: frozenset[str]
    options: type | None = None

    def __post_init__(self) -> None:
        check_name(self.name, what="AnalysisKind.name")
        _check_names(self.formulations, what=f"AnalysisKind {self.name!r}: formulations")
