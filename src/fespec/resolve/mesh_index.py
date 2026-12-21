"""Read-only index over a shapemesh mesh: node table, element tables, groups, entities."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import override

import numpy as np
import numpy.typing as npt
from shapemesh import ElementType, Mesh

from fespec._repr import compact_repr, value_repr
from fespec.registry import element_dim

__all__ = ["BoolArray", "Entity", "FloatArray", "IntArray", "MeshIndex", "TypeTable", "frozen"]

type IntArray = npt.NDArray[np.intp]
type FloatArray = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]
type Entity = tuple[int, int]
"""A shapemesh entity ``(dim, tag)``."""


def frozen[A: np.ndarray](array: A) -> A:
    """Mark ``array`` read-only and return it."""
    array.flags.writeable = False
    return array


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class TypeTable:
    """All elements of one type in the mesh.

    Attributes:
        element_type: The shapemesh element type.
        connectivity: ``(m, k)`` node rows.
        tags: ``(m,)`` element tags.
        entity_tags: ``(m,)`` tag of the entity each element sits on.
        nodes: ``(n, 3)`` node coordinates of the whole mesh (shared, not copied).
    """

    element_type: ElementType
    connectivity: IntArray
    tags: IntArray
    entity_tags: IntArray
    nodes: FloatArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    @property
    def dim(self) -> int:
        """Topological dim of the element type."""
        return element_dim(self.element_type)


class MeshIndex:
    """Lookups that resolve needs, built once per mesh."""

    def __init__(self, mesh: Mesh) -> None:
        self.mesh = mesh
        coords: FloatArray = np.asarray(mesh.nodes.coords, dtype=np.float64)
        self.nodes: FloatArray = frozen(coords.reshape(-1, 3))
        self.node_tags: IntArray = frozen(np.asarray(mesh.nodes.tags, dtype=np.intp))
        tables: dict[ElementType, TypeTable] = {}
        slices: dict[Entity, list[tuple[ElementType, int, int]]] = {}
        for element_type, view in mesh.blocks_by_type().items():
            entity_tags = np.empty(len(view.element_tags), dtype=np.intp)
            for block in view.slices:
                entity_tags[block.start : block.stop] = block.entity_tag
                key = (block.entity_dim, block.entity_tag)
                slices.setdefault(key, []).append((element_type, block.start, block.stop))
            tables[element_type] = TypeTable(
                element_type=element_type,
                connectivity=frozen(np.asarray(view.connectivity, dtype=np.intp)),
                tags=frozen(np.asarray(view.element_tags, dtype=np.intp)),
                entity_tags=frozen(entity_tags),
                nodes=self.nodes,
            )
        self.tables: Mapping[ElementType, TypeTable] = MappingProxyType(tables)
        self._slices = slices
        self.groups: Mapping[tuple[str, int], frozenset[Entity]] = MappingProxyType(
            {(g.name, g.dim): frozenset(g.entities) for g in mesh.groups}
        )

    @override
    def __repr__(self) -> str:
        counts = value_repr({t: len(table.tags) for t, table in self.tables.items()})
        return f"MeshIndex(nodes={len(self.nodes)}, tables={counts}, groups={len(self.groups)})"

    def dims_of(self, name: str) -> list[int]:
        """Dims in which a label exists, sorted."""
        return sorted(dim for (label, dim) in self.groups if label == name)

    def element_rows(self, entities: frozenset[Entity]) -> dict[ElementType, IntArray]:
        """Rows per element type of all elements on ``entities``, ascending."""
        parts: dict[ElementType, list[IntArray]] = {}
        for entity in sorted(entities):
            for element_type, start, stop in self._slices.get(entity, ()):
                parts.setdefault(element_type, []).append(np.arange(start, stop, dtype=np.intp))
        return {
            t: frozen(np.sort(np.concatenate(p)))
            for t, p in sorted(parts.items(), key=lambda kv: kv[0].value)
        }

    def node_rows(self, rows: Mapping[ElementType, IntArray]) -> IntArray:
        """Sorted unique node rows used by the given element rows."""
        used = [self.tables[t].connectivity[r].ravel() for t, r in rows.items()]
        if not used:
            return frozen(np.empty(0, dtype=np.intp))
        return frozen(np.unique(np.concatenate(used)).astype(np.intp))
