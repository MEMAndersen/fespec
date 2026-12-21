"""DOF layout over mesh entities (docs/11-dofs.md#layout)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import override

import numpy as np

from fespec._repr import compact_repr
from fespec.kinematics import Carrier, Dof
from fespec.resolve.domains import ResolvedDomain
from fespec.resolve.mesh_index import IntArray, MeshIndex, frozen
from fespec.resolve.topology import Topology
from fespec.validation.collector import Collector

__all__ = ["CarrierLayout", "DofLayout", "build_layout"]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class CarrierLayout:
    """DOFs of one carrier.

    Attributes:
        carrier: The carrier.
        components: Components used on this carrier, core `Dof` order first, then extras.
        counts: ``(n_entities,)`` slots per entity; 0 where an entity carries nothing.
        table: ``(n_entities, max_count, len(components))`` global DOF, -1 where absent.
    """

    carrier: Carrier
    components: tuple[str, ...]
    counts: IntArray
    table: IntArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    def column(self, component: str) -> int:
        """Position of ``component`` in ``components``; -1 if no entity has it."""
        try:
            return self.components.index(component)
        except ValueError:
            return -1

    def dofs(self, rows: IntArray, component: str) -> IntArray:
        """``(len(rows), max_count)`` global DOFs of ``component``; -1 where missing."""
        col = self.column(component)
        if col < 0:
            return np.full((len(rows), self.table.shape[1]), -1, dtype=np.intp)
        return self.table[rows, :, col]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class DofLayout:
    """Components per entity and one global numbering.

    DOFs are numbered carrier by carrier (`Carrier` order), then entity, slot and component.
    Vertex rows are node rows; edge and face rows index `Topology.edges` / `Topology.faces`.

    Attributes:
        carriers: Layout per carrier that carries anything.
        size: Total number of DOFs.
    """

    carriers: Mapping[Carrier, CarrierLayout]
    size: int

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    @property
    def components(self) -> tuple[str, ...]:
        """Every component used on any carrier, vocabulary order."""
        used = {c for lay in self.carriers.values() for c in lay.components}
        return _ordered(used, [c for lay in self.carriers.values() for c in lay.components])

    def has_component(self, carrier: Carrier, component: str) -> bool:
        """True if some entity of ``carrier`` carries ``component``."""
        lay = self.carriers.get(carrier)
        return lay is not None and lay.column(component) >= 0

    def dofs(self, carrier: Carrier, rows: IntArray, component: str) -> IntArray:
        """``(len(rows), max_count)`` global DOFs; -1 where missing."""
        lay = self.carriers.get(carrier)
        if lay is None:
            return np.full((len(rows), 1), -1, dtype=np.intp)
        return lay.dofs(rows, component)

    def dof(self, carrier: Carrier, row: int, component: str, slot: int = 0) -> int:
        """Global DOF of one entity component.

        Raises:
            KeyError: If the entity does not carry the component in that slot.
        """
        lay = self.carriers.get(carrier)
        col = -1 if lay is None else lay.column(component)
        index = -1
        if lay is not None and col >= 0 and slot < lay.table.shape[1]:
            index = int(lay.table[row, slot, col])
        if index < 0:
            msg = f"{carrier.value} {row} slot {slot} has no component {component!r}"
            raise KeyError(msg)
        return index


def _ordered(used: set[str], seen: list[str]) -> tuple[str, ...]:
    extras = [c for c in dict.fromkeys(seen) if c not in Dof]
    return tuple(c for c in [*(d.value for d in Dof), *extras] if c in used)


@dataclass
class _Source:
    carrier: Carrier
    rows: IntArray
    components: tuple[str, ...]
    count: int
    domain: str


def _sources(
    index: MeshIndex, topology: Topology, domains: Sequence[ResolvedDomain]
) -> list[_Source]:
    sources: list[_Source] = []
    for domain in domains:
        rows = {t: b.rows for t, b in domain.blocks.items()}
        for carrier, slots in domain.formulation.dofs.items():
            ents = topology.entities_in(carrier, rows, index)
            sources.append(
                _Source(carrier, ents[ents >= 0], slots.components, slots.count, domain.name)
            )
    return sources


def build_layout(
    index: MeshIndex,
    topology: Topology,
    domains: Sequence[ResolvedDomain],
    out: Collector,
    extra: Sequence[tuple[IntArray, tuple[str, ...]]] = (),
) -> DofLayout:
    """Union of components over the formulations touching each entity, numbered globally.

    Args:
        index: Mesh tables.
        topology: Shared edges, faces and cells.
        domains: Resolved domains.
        out: Collects ``dof.count_conflict`` when formulations sharing an entity declare
            different slot counts.
        extra: ``(vertex rows, components)`` added on top, e.g. kinematic coupling points.
    """
    sources = _sources(index, topology, domains)
    sources += [_Source(Carrier.VERTEX, r, c, 1, "") for r, c in extra if c]
    n_nodes = len(index.nodes)
    carriers: dict[Carrier, CarrierLayout] = {}
    offset = 0
    for carrier in Carrier:
        mine = [s for s in sources if s.carrier is carrier]
        if not mine:
            continue
        lay = _carrier_layout(carrier, mine, topology.count(carrier, n_nodes), offset, out)
        carriers[carrier] = lay
        offset += int(np.count_nonzero(lay.table >= 0))
    return DofLayout(carriers=MappingProxyType(carriers), size=offset)


def _carrier_layout(
    carrier: Carrier, sources: list[_Source], n: int, offset: int, out: Collector
) -> CarrierLayout:
    components = _ordered(
        {c for s in sources for c in s.components}, [c for s in sources for c in s.components]
    )
    counts = np.zeros(n, dtype=np.intp)
    owner = np.full(n, -1, dtype=np.intp)
    for k, src in enumerate(sources):
        current = counts[src.rows]
        clash = (current > 0) & (current != src.count)
        if np.any(clash):
            other = {sources[int(i)].domain for i in owner[src.rows[clash]]}
            out.error(
                "dof.count_conflict",
                ("domains", src.domain),
                f"{int(clash.sum())} {carrier.value}(s) get {src.count} slot(s) here but a "
                f"different count from domain(s) {sorted(other)}",
            )
        counts[src.rows] = np.maximum(current, src.count)
        owner[src.rows] = k
    max_count = int(counts.max()) if n else 0
    mask = np.zeros((n, max_count, len(components)), dtype=bool)
    for src in sources:
        cols = [components.index(c) for c in src.components]
        mask[np.ix_(src.rows, np.arange(src.count), cols)] = True
    table = np.full(mask.shape, -1, dtype=np.intp)
    table[mask] = np.arange(offset, offset + int(mask.sum()), dtype=np.intp)
    return CarrierLayout(
        carrier=carrier, components=components, counts=frozen(counts), table=frozen(table)
    )
