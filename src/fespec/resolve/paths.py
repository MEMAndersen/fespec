"""Oriented line paths for `LinearAlongPath` loads (ported from plato's load_assembly)."""

from dataclasses import dataclass
from typing import override

import numpy as np

from fespec._repr import compact_repr
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, frozen

__all__ = ["PATH_START_ATOL", "PATH_START_RTOL", "LinePath", "PathError", "resolve_path"]

PATH_START_ATOL = 1e-12
PATH_START_RTOL = 1e-9
"""``path_start`` matches an endpoint within ``ATOL + RTOL * total_length``."""


class PathError(Exception):
    """The selected line elements do not form one open, oriented chain."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class LinePath:
    """An oriented chain of line elements.

    Attributes:
        order: Positions (into the given element arrays) in traversal order.
        reversed: Per element in traversal order, True if its node 0 is the far end.
        corner_s: ``(nel + 1,)`` arc length at the chain's corner nodes, from zero.
    """

    order: IntArray
    reversed: BoolArray
    corner_s: FloatArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    @property
    def length(self) -> float:
        """Total length."""
        return float(self.corner_s[-1])


def resolve_path(
    nodes: FloatArray, connectivity: IntArray, path_start: tuple[float, ...]
) -> LinePath:
    """Order and orient line elements from ``path_start``; corner nodes are columns 0 and 1.

    Raises:
        PathError: If the chain is empty, branched, closed, disconnected or degenerate, or
            ``path_start`` matches no endpoint or both.
    """
    if not len(connectivity):
        msg = "path has no line elements"
        raise PathError(msg, code="path.empty")
    edges = connectivity[:, :2]
    adjacency: dict[int, list[tuple[int, int]]] = {}
    for e, (a, b) in enumerate(edges.tolist()):
        if a == b:
            msg = "path has a zero-length element"
            raise PathError(msg, code="path.degenerate")
        adjacency.setdefault(a, []).append((e, b))
        adjacency.setdefault(b, []).append((e, a))
    if any(len(v) > 2 for v in adjacency.values()):
        msg = "path branches"
        raise PathError(msg, code="path.branched")
    ends = [n for n, v in adjacency.items() if len(v) == 1]
    if not ends:
        msg = "path is closed; LinearAlongPath needs an open chain"
        raise PathError(msg, code="path.closed")
    if len(ends) != 2:
        msg = "path has several pieces"
        raise PathError(msg, code="path.disconnected")
    lengths = np.linalg.norm(nodes[edges[:, 1]] - nodes[edges[:, 0]], axis=1)
    if np.any(lengths == 0.0):
        msg = "path has a zero-length element"
        raise PathError(msg, code="path.degenerate")
    total = float(lengths.sum())
    start = np.asarray(path_start, dtype=np.float64)
    distance = np.linalg.norm(nodes[ends] - start, axis=1)
    hits = np.flatnonzero(distance <= PATH_START_ATOL + PATH_START_RTOL * total)
    if len(hits) != 1:
        msg = (
            f"path_start {tuple(path_start)} must match exactly one path end; "
            f"ends are {nodes[ends].tolist()}"
        )
        raise PathError(msg, code="path.start")
    order: list[int] = []
    flipped: list[bool] = []
    used: set[int] = set()
    current = ends[int(hits[0])]
    while True:
        nxt = [(e, other) for e, other in adjacency[current] if e not in used]
        if not nxt:
            break
        e, other = nxt[0]
        used.add(e)
        order.append(e)
        flipped.append(int(edges[e, 0]) != current)
        current = other
    if len(order) != len(edges):
        msg = "path has several pieces"
        raise PathError(msg, code="path.disconnected")
    order_arr = np.asarray(order, dtype=np.intp)
    corner_s = np.concatenate(([0.0], np.cumsum(lengths[order_arr])))
    return LinePath(
        order=frozen(order_arr),
        reversed=frozen(np.asarray(flipped, dtype=bool)),
        corner_s=frozen(corner_s),
    )
