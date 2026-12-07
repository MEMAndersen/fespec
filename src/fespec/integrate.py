"""Optional reference integrator: consistent nodal loads for Lagrange elements (Q6).

Not part of `resolve`. Consumers with their own shape functions integrate `ResolvedLoad`
values themselves; this helper covers ``POINT1 LINE2 LINE3 TRI3 TRI6`` and core components.
It assumes a Lagrange layout: a corner node's DOF is its vertex DOF and a midside node's DOF
is the single slot of its edge.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from shapemesh import ElementType

from fespec.cells import reference_cell
from fespec.errors import FespecError
from fespec.kinematics import DOF_OF, Carrier, Dof, LoadComp
from fespec.resolve.loads import ResolvedLoad
from fespec.resolve.mesh_index import FloatArray, IntArray, frozen
from fespec.resolve.model import ResolvedModel

__all__ = ["NodalLoads", "nodal_loads"]

type _Shape = Callable[[FloatArray], tuple[FloatArray, FloatArray]]
"""Natural point(s) -> (N (q, k), dN (q, k, d))."""

_G = math.sqrt(3.0 / 5.0)
_LINE_QP = np.array([[-_G], [0.0], [_G]])
_LINE_W = np.array([5.0, 8.0, 5.0]) / 9.0
_A, _B = 0.445948490915965, 0.091576213509771
_WA, _WB = 0.223381589678011, 0.109951743655322
_TRI_QP = np.array(
    [[_A, _A], [1 - 2 * _A, _A], [_A, 1 - 2 * _A], [_B, _B], [1 - 2 * _B, _B], [_B, 1 - 2 * _B]]
)
_TRI_W = np.array([_WA, _WA, _WA, _WB, _WB, _WB]) / 2.0
_LOCAL = {LoadComp.FN: 0, LoadComp.FT1: 1, LoadComp.FT2: 2}
_GLOBAL_U = (Dof.UX, Dof.UY, Dof.UZ)
_ONE_NODE_PER_EDGE = frozenset(
    {ElementType.LINE3, ElementType.TRI6, ElementType.QUAD8, ElementType.QUAD9, ElementType.TET10}
)


def _line2(p: FloatArray) -> tuple[FloatArray, FloatArray]:
    x = p[:, 0]
    n = np.column_stack(((1 - x) / 2, (1 + x) / 2))
    dn = np.broadcast_to(np.array([[-0.5], [0.5]]), (len(x), 2, 1)).copy()
    return n, dn


def _line3(p: FloatArray) -> tuple[FloatArray, FloatArray]:
    x = p[:, 0]
    n = np.column_stack((x * (x - 1) / 2, x * (x + 1) / 2, 1 - x * x))
    dn = np.column_stack((x - 0.5, x + 0.5, -2 * x))[:, :, None]
    return n, dn


def _tri3(p: FloatArray) -> tuple[FloatArray, FloatArray]:
    r, s = p[:, 0], p[:, 1]
    n = np.column_stack((1 - r - s, r, s))
    dn = np.broadcast_to(np.array([[-1.0, -1.0], [1.0, 0.0], [0.0, 1.0]]), (len(r), 3, 2)).copy()
    return n, dn


def _tri6(p: FloatArray) -> tuple[FloatArray, FloatArray]:
    r, s = p[:, 0], p[:, 1]
    l0, l1, l2 = 1 - r - s, r, s
    n = np.column_stack(
        (
            l0 * (2 * l0 - 1),
            l1 * (2 * l1 - 1),
            l2 * (2 * l2 - 1),
            4 * l0 * l1,
            4 * l1 * l2,
            4 * l2 * l0,
        )
    )
    # d/dr and d/ds; dl0 = (-1, -1), dl1 = (1, 0), dl2 = (0, 1)
    dr = np.column_stack((1 - 4 * l0, 4 * l1 - 1, 0 * r, 4 * (l0 - l1), 4 * l2, -4 * l2))
    ds = np.column_stack((1 - 4 * l0, 0 * r, 4 * l2 - 1, -4 * l1, 4 * l1, 4 * (l0 - l2)))
    return n, np.stack((dr, ds), axis=2)


_RULES: dict[ElementType, tuple[_Shape, FloatArray, FloatArray]] = {
    ElementType.LINE2: (_line2, _LINE_QP, _LINE_W),
    ElementType.LINE3: (_line3, _LINE_QP, _LINE_W),
    ElementType.TRI3: (_tri3, _TRI_QP, _TRI_W),
    ElementType.TRI6: (_tri6, _TRI_QP, _TRI_W),
}


@dataclass(frozen=True, slots=True, eq=False)
class NodalLoads:
    """Global load vectors over `DofLayout` DOFs, combination factors applied.

    Attributes:
        scaled: ``(n_dofs,)`` loads multiplied by the load factor in FELA.
        constant: ``(n_dofs,)`` loads never scaled.
    """

    scaled: FloatArray
    constant: FloatArray


def nodal_loads(model: ResolvedModel, loading: str | None = None) -> NodalLoads:
    """Integrate a load case or combination to consistent nodal loads.

    Raises:
        FespecError: For element types, components or frames this helper does not handle.
    """
    case = model.loading(loading)
    size = model.dof_layout.size
    node_dofs = _NodeDofs(model)
    vectors: list[FloatArray] = []
    for loads in (case.scaled, case.constant):
        vector = np.zeros(size)
        for load in loads:
            _add(model, load, vector, node_dofs)
        vectors.append(frozen(vector))
    return NodalLoads(scaled=vectors[0], constant=vectors[1])


def _element_forces(model: ResolvedModel, load: ResolvedLoad) -> FloatArray:
    """``(m, k, c)`` consistent nodal forces per element."""
    if load.element_type is ElementType.POINT1:
        return load.values.copy()
    rule = _RULES.get(load.element_type)
    if rule is None:
        msg = f"nodal_loads cannot integrate {load.element_type.name} elements"
        raise FespecError(msg)
    shape, points, weights = rule
    n, dn = shape(points)
    x = model.nodes[load.connectivity]  # (m, k, 3)
    forces: FloatArray = np.zeros(load.values.shape)
    for q, w in enumerate(weights):
        jac = np.einsum("mkx,kd->mxd", x, dn[q])  # (m, 3, d)
        tangent: FloatArray = jac[:, :, 0]
        if jac.shape[2] == 2:
            tangent = np.asarray(np.cross(tangent, jac[:, :, 1]), dtype=np.float64)
        det: FloatArray = np.sqrt(np.einsum("mx,mx->m", tangent, tangent))
        v = np.einsum("mkc,k->mc", load.values, n[q])
        forces += w * det[:, None, None] * n[q][None, :, None] * v[:, None, :]
    return forces


class _NodeDofs:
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
        result = self._layout.dofs(Carrier.VERTEX, nodes, comp)[:, 0]
        edges = self._edge_of[nodes]
        mid = (result < 0) & (edges >= 0)
        if np.any(mid):
            result = result.copy()
            result[mid] = self._layout.dofs(Carrier.EDGE, edges[mid], comp)[:, 0]
        return result


def _add(
    model: ResolvedModel, load: ResolvedLoad, vector: FloatArray, node_dofs: _NodeDofs
) -> None:
    forces = _element_forces(model, load) * load.factor
    nodes = load.connectivity.ravel()
    layout = node_dofs
    for c, comp in enumerate(load.components):
        f = forces[:, :, c].ravel()
        if comp in _LOCAL:
            axes = _axes(model, load, nodes)[:, _LOCAL[LoadComp(comp)], :]
            for g, dof in enumerate(_GLOBAL_U):
                _scatter(vector, layout.dofs(nodes, dof), f * axes[:, g], comp)
            continue
        if comp not in DOF_OF:
            msg = f"nodal_loads handles core components only, got {comp!r}"
            raise FespecError(msg)
        _scatter(vector, layout.dofs(nodes, DOF_OF[LoadComp(comp)]), f, comp)


def _axes(model: ResolvedModel, load: ResolvedLoad, nodes: IntArray) -> FloatArray:
    frame = model.frames.get(load.frame) if load.frame else None
    if frame is None:
        msg = f"load {load.name!r} uses local components without a resolved frame"
        raise FespecError(msg)
    return frame.axes_at(nodes)


def _scatter(vector: FloatArray, dofs: IntArray, values: FloatArray, comp: str) -> None:
    active = values != 0.0
    if np.any(dofs[active] < 0):
        msg = f"a node with load component {comp!r} lacks the conjugate DOF"
        raise FespecError(msg)
    np.add.at(vector, dofs[active], values[active])
