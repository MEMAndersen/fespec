"""Resolve frames to axes (docs/17-boundary-conditions.md#frames)."""

from dataclasses import dataclass

import numpy as np

from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex, frozen
from fespec.resolve.selection import select_rows
from fespec.spec.frames import Basis, Frame, Normal
from fespec.spec.model import ModelSpec
from fespec.validation.collector import Collector

__all__ = ["KINK_ANGLE", "ResolvedFrame", "resolve_frames"]

KINK_ANGLE = 30.0
"""Degrees between an element normal and the averaged node normal that triggers a warning."""
_TINY = 1e-12


@dataclass(frozen=True, slots=True, eq=False)
class ResolvedFrame:
    """Axes of a frame. Rows of each ``(3, 3)`` matrix are ``un``, ``ut1``, ``ut2`` directions.

    Attributes:
        name: Frame name in the spec.
        nodes: Node rows the frame is defined at, sorted; None means everywhere (`Basis`).
        axes: ``(len(nodes), 3, 3)``, or ``(1, 3, 3)`` for a constant frame.
    """

    name: str
    nodes: IntArray | None
    axes: FloatArray

    def covers(self, rows: IntArray) -> BoolArray:
        """Which of ``rows`` the frame is defined at."""
        if self.nodes is None:
            return np.ones(len(rows), dtype=bool)
        return np.isin(rows, self.nodes)

    def axes_at(self, rows: IntArray) -> FloatArray:
        """``(len(rows), 3, 3)`` axes; rows must be covered."""
        if self.nodes is None:
            return np.broadcast_to(self.axes[0], (len(rows), 3, 3))
        return self.axes[np.searchsorted(self.nodes, rows)]


def resolve_frames(spec: ModelSpec, index: MeshIndex, out: Collector) -> dict[str, ResolvedFrame]:
    """Resolve every frame in the spec."""
    frames: dict[str, ResolvedFrame] = {}
    for name, frame in spec.frames.items():
        resolved = _resolve(name, frame, index, out)
        if resolved is not None:
            frames[name] = resolved
    return frames


def _resolve(name: str, frame: Frame, index: MeshIndex, out: Collector) -> ResolvedFrame | None:
    if isinstance(frame, Basis):
        axes = np.array(frame.axes, dtype=np.float64)
        return ResolvedFrame(name=name, nodes=None, axes=frozen(axes[None, :, :]))
    if isinstance(frame, Normal):
        return _normal(name, frame, index, out)
    out.error("frame.kind", ("frames", name), f"fespec cannot resolve frame kind {frame.kind!r}")
    return None


def _normal(name: str, frame: Normal, index: MeshIndex, out: Collector) -> ResolvedFrame | None:
    ref = ("frames", name)
    rows = select_rows(frame.of, index, out, (*ref, "of"))
    if rows is None:
        return None
    conn = [index.tables[t].connectivity[r] for t, r in rows.items()]
    x = index.nodes
    element_normals: list[FloatArray] = []
    for c in conn:
        if frame.of.dim == 2:
            # Corner nodes come first in every shapemesh element; quads use the diagonals.
            a, b = (x[c[:, 1]] - x[c[:, 0]], x[c[:, 2]] - x[c[:, 0]])
            if c.shape[1] in {4, 8, 9, 16, 25, 36}:
                a, b = (x[c[:, 2]] - x[c[:, 0]], x[c[:, 3]] - x[c[:, 1]])
            element_normals.append(np.cross(a, b))
        else:
            t = x[c[:, 1]] - x[c[:, 0]]
            if np.any(np.abs(t[:, 2]) > _TINY * (np.linalg.norm(t, axis=1) + _TINY)):
                out.error("frame.plane", (*ref, "of"), "a curve Normal frame needs a curve in XY")
                return None
            element_normals.append(np.column_stack((t[:, 1], -t[:, 0], np.zeros(len(t)))))
    nodes = np.unique(np.concatenate([c.ravel() for c in conn])).astype(np.intp)
    summed = np.zeros((len(x), 3))
    for c, n in zip(conn, element_normals, strict=True):
        for k in range(c.shape[1]):
            np.add.at(summed, c[:, k], n)
    normal = summed[nodes]
    length = np.linalg.norm(normal, axis=1)
    if np.any(length <= _TINY):
        out.error(
            "frame.degenerate",
            ref,
            "averaged normal is zero at some nodes (opposite normals cancel)",
            tags=tuple(int(t) for t in index.node_tags[nodes[length <= _TINY]][:20]),
        )
        return None
    normal /= length[:, None]
    if frame.flip:
        normal = -normal
    _kink_warning(
        name,
        conn,
        element_normals=element_normals,
        normal=normal,
        nodes=nodes,
        index=index,
        out=out,
    )
    e2 = (
        _tangent(normal, frame)
        if frame.of.dim == 2
        else np.column_stack((-normal[:, 1], normal[:, 0], np.zeros(len(normal))))
    )
    e3 = np.cross(normal, e2)
    axes = np.stack((normal, e2, e3), axis=1)
    return ResolvedFrame(name=name, nodes=frozen(nodes), axes=frozen(axes))


def _tangent(normal: FloatArray, frame: Normal) -> FloatArray:
    ref = np.array(frame.ref if frame.ref is not None else (1.0, 0.0, 0.0), dtype=np.float64)
    ref = np.broadcast_to(ref / np.linalg.norm(ref), normal.shape).copy()
    parallel = np.abs(np.einsum("ij,ij->i", ref, normal)) > 0.99
    ref[parallel] = (0.0, 1.0, 0.0)
    t: FloatArray = ref - np.einsum("ij,ij->i", ref, normal)[:, None] * normal
    unit: FloatArray = t / np.linalg.norm(t, axis=1)[:, None]
    return unit


def _kink_warning(
    name: str,
    conn: list[IntArray],
    *,
    element_normals: list[FloatArray],
    normal: FloatArray,
    nodes: IntArray,
    index: MeshIndex,
    out: Collector,
) -> None:
    worst = np.zeros(len(index.nodes))
    node_normal = np.zeros((len(index.nodes), 3))
    node_normal[nodes] = normal
    for c, n in zip(conn, element_normals, strict=True):
        unit = n / np.maximum(np.linalg.norm(n, axis=1), _TINY)[:, None]
        for k in range(c.shape[1]):
            cos = np.einsum("ij,ij->i", unit, node_normal[c[:, k]])
            np.maximum.at(worst, c[:, k], np.degrees(np.arccos(np.clip(np.abs(cos), -1, 1))))
    kinked = nodes[worst[nodes] > KINK_ANGLE]
    if len(kinked):
        out.warning(
            "frame.kink",
            ("frames", name),
            f"{len(kinked)} node(s) where element normals differ by more than {KINK_ANGLE} deg "
            "from the averaged normal; split the selector if this is a corner",
            tags=tuple(int(t) for t in index.node_tags[kinked][:20]),
        )
