"""Node row to global DOF for Lagrange layouts, shared by the optional helpers.

Used by `fespec.integrate` and `fespec.constraints`. It assumes a Lagrange layout: a corner
node's DOF is its vertex DOF and a midside node's DOF is the single slot of its edge.
"""

import numpy as np
from shapemesh import ElementType

from fespec.cells import reference_cell
from fespec.kinematics import Carrier
from fespec.resolve.mesh_index import IntArray
from fespec.resolve.model import ResolvedModel

__all__ = ["NodeDofs"]

_ONE_NODE_PER_EDGE = frozenset(
    {ElementType.LINE3, ElementType.TRI6, ElementType.QUAD8, ElementType.QUAD9, ElementType.TET10}
)


class NodeDofs:
    """Node row to DOF for a Lagrange layout: vertex DOF, else the midside node's edge slot."""

    def __init__(self, model: ResolvedModel) -> None:
        self._layout = model.dof_layout
        n = len(model.nodes)
        self._edge_of = np.full(n, -1, dtype=np.intp)
        for domain in model.domains:
            for element_type, table in domain.blocks.items():
                cell = reference_cell(element_type)
                ents = model.topology.elements.get(element_type)
                if ents is None or cell.edges is None:
                    continue
                ne, nv = len(cell.edges), cell.vertices
                if element_type not in _ONE_NODE_PER_EDGE:
                    continue  # linear, or more than one node per edge (cubic and up)
                mids = table.connectivity[:, nv : nv + ne]
                self._edge_of[mids.ravel()] = ents.edges[table.rows].ravel()

    def dofs(self, nodes: IntArray, comp: str) -> IntArray:
        """``(len(nodes),)`` global DOF of ``comp`` at each node; -1 where missing."""
        result = self._layout.dofs(Carrier.VERTEX, nodes, comp)[:, 0]
        edges = self._edge_of[nodes]
        mid = (result < 0) & (edges >= 0)
        if np.any(mid):
            result = result.copy()
            result[mid] = self._layout.dofs(Carrier.EDGE, edges[mid], comp)[:, 0]
        return result
