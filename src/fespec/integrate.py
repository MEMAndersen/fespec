"""Optional reference integrator: consistent nodal loads for Lagrange elements (Q6).

Not part of `resolve`. Consumers with their own shape functions integrate `ResolvedLoad`
values themselves; this helper covers ``POINT1 LINE2 LINE3 TRI3 TRI6`` and core components.
It assumes a Lagrange layout: a corner node's DOF is its vertex DOF and a midside node's DOF
is the single slot of its edge.
"""

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import override

import numpy as np
from shapemesh import ElementType

from fespec._repr import compact_repr
from fespec.errors import FespecError
from fespec.kinematics import DOF_OF, Dof, LoadComp
from fespec.node_dofs import NodeDofs
from fespec.resolve.loads import ResolvedLoad
from fespec.resolve.mesh_index import FloatArray, IntArray, frozen
from fespec.resolve.model import ResolvedModel

__all__ = ["NodalLoads", "load_vector", "nodal_loads"]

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


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class NodalLoads:
    """Global load vectors over `DofLayout` DOFs, combination factors applied.

    Attributes:
        scaled: ``(n_dofs,)`` loads multiplied by the load factor in FELA.
        constant: ``(n_dofs,)`` loads never scaled.
    """

    scaled: FloatArray
    constant: FloatArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)


def nodal_loads(model: ResolvedModel, loading: str | None = None) -> NodalLoads:
    """Integrate a load case or combination to consistent nodal loads.

    Raises:
        FespecError: For element types, components or frames this helper does not handle.
    """
    case = model.loading(loading)
    node_dofs = NodeDofs(model)
    return NodalLoads(
        scaled=load_vector(model, case.scaled, node_dofs=node_dofs),
        constant=load_vector(model, case.constant, node_dofs=node_dofs),
    )


def load_vector(
    model: ResolvedModel, loads: Iterable[ResolvedLoad], *, node_dofs: NodeDofs | None = None
) -> FloatArray:
    """Consistent nodal loads of the given loads only, factors applied.

    For consumers that integrate some loads themselves (e.g. pressure through a particular
    moment field) and leave the rest to this helper: filter ``case.scaled`` or
    ``case.constant`` and pass what remains.

    Raises:
        FespecError: For element types, components or frames this helper does not handle.
    """
    node_dofs = node_dofs or NodeDofs(model)
    vector = np.zeros(model.dof_layout.size)
    for load in loads:
        _add(model, load, vector, node_dofs)
    return frozen(vector)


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


def _add(model: ResolvedModel, load: ResolvedLoad, vector: FloatArray, node_dofs: NodeDofs) -> None:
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
