"""Optional helper: linear constraint rows for kinematic couplings (docs/18-couplings.md).

Not part of `resolve`. Each target node of a `ResolvedKinematicCoupling` follows the rigid
motion of the coupling point, linearised for small rotations::

    u(node) = u(point) + theta(point) x r,    theta(node) = theta(point)

with ``r = x_node - x_point``. Only the coupling's ``components`` take part: a translation is
tied where the node carries it, and rotation terms enter only for rotations the coupling
lists. A rotation, or any other component, is tied as ``c(node) = c(point)`` where the node
carries it. Rows use `DofLayout` numbering with a Lagrange layout (see `fespec.node_dofs`).
"""

from dataclasses import dataclass
from typing import override

import numpy as np

from fespec._repr import compact_repr
from fespec.kinematics import Carrier, Dof
from fespec.node_dofs import NodeDofs
from fespec.resolve.couplings import ResolvedKinematicCoupling
from fespec.resolve.mesh_index import FloatArray, IntArray, frozen
from fespec.resolve.model import ResolvedModel

__all__ = ["ConstraintRows", "kinematic_constraints"]

_LEVER: dict[str, tuple[tuple[str, int, float], ...]] = {
    Dof.UX: ((Dof.RY, 2, 1.0), (Dof.RZ, 1, -1.0)),
    Dof.UY: ((Dof.RZ, 0, 1.0), (Dof.RX, 2, -1.0)),
    Dof.UZ: ((Dof.RX, 1, 1.0), (Dof.RY, 0, -1.0)),
}
"""Per translation, the rotation terms of ``theta x r``: (rotation, offset axis, sign)."""


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ConstraintRows:
    """Sparse homogeneous constraints ``C @ u = 0`` in COO form.

    Attributes:
        rows: ``(nnz,)`` row index of each entry.
        cols: ``(nnz,)`` global DOF of each entry.
        values: ``(nnz,)`` coefficient of each entry.
        n_rows: Number of constraint rows.
        n_cols: Number of DOFs (`DofLayout.size`).
        coupling: ``(n_rows,)`` index into ``model.couplings`` of the coupling behind each row.
    """

    rows: IntArray
    cols: IntArray
    values: FloatArray
    n_rows: int
    n_cols: int
    coupling: IntArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    def dense(self) -> FloatArray:
        """``(n_rows, n_cols)`` dense matrix; for small models and tests."""
        matrix = np.zeros((self.n_rows, self.n_cols))
        np.add.at(matrix, (self.rows, self.cols), self.values)
        return matrix


class _Rows:
    def __init__(self) -> None:
        self.rows: list[IntArray] = []
        self.cols: list[IntArray] = []
        self.values: list[FloatArray] = []
        self.owner: list[IntArray] = []
        self.n = 0

    def add(self, owner: int, terms: list[tuple[IntArray, FloatArray]]) -> None:
        """Add one row per entry of the first term's arrays; drop zero coefficients."""
        m = len(terms[0][0])
        if m == 0:
            return
        row = np.arange(self.n, self.n + m, dtype=np.intp)
        for cols, values in terms:
            keep = values != 0.0
            self.rows.append(row[keep])
            self.cols.append(cols[keep])
            self.values.append(values[keep])
        self.owner.append(np.full(m, owner, dtype=np.intp))
        self.n += m


def kinematic_constraints(model: ResolvedModel) -> ConstraintRows:
    """Constraint rows of every kinematic coupling in ``model``, in coupling order."""
    node_dofs = NodeDofs(model)
    out = _Rows()
    for k, coupling in enumerate(model.couplings):
        if isinstance(coupling, ResolvedKinematicCoupling):
            _add_coupling(model, coupling, k, node_dofs, out)
    empty_i = np.empty(0, dtype=np.intp)
    return ConstraintRows(
        rows=frozen(np.concatenate([empty_i, *out.rows])),
        cols=frozen(np.concatenate([empty_i, *out.cols])),
        values=frozen(np.concatenate([np.empty(0), *out.values])),
        n_rows=out.n,
        n_cols=model.dof_layout.size,
        coupling=frozen(np.concatenate([empty_i, *out.owner])),
    )


def _add_coupling(
    model: ResolvedModel,
    coupling: ResolvedKinematicCoupling,
    k: int,
    node_dofs: NodeDofs,
    out: _Rows,
) -> None:
    layout = model.dof_layout
    comps = set(coupling.components)
    for comp in coupling.components:
        dofs = node_dofs.dofs(coupling.nodes, comp)
        has = dofs >= 0
        m = int(has.sum())
        point = layout.dof(Carrier.VERTEX, coupling.point, comp)
        terms: list[tuple[IntArray, FloatArray]] = [
            (dofs[has], np.ones(m)),
            (np.full(m, point, dtype=np.intp), -np.ones(m)),
        ]
        for rot, axis, sign in _LEVER.get(comp, ()):
            if rot in comps:
                rot_dof = layout.dof(Carrier.VERTEX, coupling.point, rot)
                lever = -sign * coupling.offsets[has, axis]
                terms.append((np.full(m, rot_dof, dtype=np.intp), lever))
        out.add(k, terms)
