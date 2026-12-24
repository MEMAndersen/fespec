"""Shape functions of the straight and quadratic line and triangle, in gmsh node order."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from shapemesh import ElementType

__all__ = ["SHAPES", "ShapeFunctions", "node_normals"]

type FloatArray = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class ShapeFunctions:
    """Shape functions of one element type.

    Attributes:
        functions: Natural points ``(q, d)`` to ``N (q, k)`` and ``dN (q, k, d)``.
        nodes: ``(k, d)`` natural coordinates of the nodes.
    """

    functions: Callable[[FloatArray], tuple[FloatArray, FloatArray]]
    nodes: tuple[tuple[float, ...], ...]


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


_CORNERS = ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))
SHAPES: dict[ElementType, ShapeFunctions] = {
    ElementType.LINE2: ShapeFunctions(_line2, ((-1.0,), (1.0,))),
    ElementType.LINE3: ShapeFunctions(_line3, ((-1.0,), (1.0,), (0.0,))),
    ElementType.TRI3: ShapeFunctions(_tri3, _CORNERS),
    ElementType.TRI6: ShapeFunctions(_tri6, (*_CORNERS, (0.5, 0.0), (0.5, 0.5), (0.0, 0.5))),
}


def node_normals(element_type: ElementType, x: FloatArray) -> FloatArray:
    """Unit normals of each element at its own nodes.

    Args:
        element_type: A key of `SHAPES`.
        x: ``(m, k, 3)`` node coordinates; curves lie in the XY plane.

    Returns:
        ``(m, k, 3)``. The side follows the node order: the tangent of a curve turned clockwise
        about +z, or the cross product of the two tangents of a surface.
    """
    shape = SHAPES[element_type]
    _, dn = shape.functions(np.array(shape.nodes))
    jac = np.einsum("mkx,qkd->mqxd", x, dn)
    first: FloatArray = jac[..., 0]
    if jac.shape[3] == 2:
        normal = np.asarray(np.cross(first, jac[..., 1]), dtype=np.float64)
    else:
        normal = np.stack([first[..., 1], -first[..., 0], np.zeros(first.shape[:2])], axis=2)
    unit: FloatArray = normal / np.sqrt(np.einsum("mqx,mqx->mq", normal, normal))[..., None]
    return unit
