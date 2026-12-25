"""Shared mesh entities (edges, faces, cells) built from domain connectivity (docs/11-dofs.md).

Vertices are node rows. Edges and faces are identified by their sorted vertex rows; that
order is also their canonical orientation (Q11).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import override

import numpy as np
from shapemesh import ElementType

from fespec._repr import compact_repr
from fespec.cells import reference_cell
from fespec.kinematics import Carrier
from fespec.resolve.domains import ResolvedDomain
from fespec.resolve.mesh_index import BoolArray, FloatArray, IntArray, MeshIndex, frozen

__all__ = ["ElementEntities", "Topology", "build_topology"]


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ElementEntities:
    """Entity rows of every element of one type, indexed by mesh-wide row of that type.

    Rows of elements in no domain hold -1.

    Attributes:
        edges: ``(m, n_local_edges)`` edge rows in reference-cell order.
        edge_flips: ``(m, n_local_edges)`` True where the local edge runs against the canonical
            direction (from the lower to the higher vertex row).
        faces: ``(m, n_local_faces)`` face rows (TRI: its own face; TET: four faces).
        face_flips: ``(m, n_local_faces)`` True where the local (outward) face normal is
            opposite to the canonical normal.
        cells: ``(m,)`` cell rows.
    """

    edges: IntArray
    edge_flips: BoolArray
    faces: IntArray
    face_flips: BoolArray
    cells: IntArray

    @override
    def __repr__(self) -> str:
        return compact_repr(self)


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Topology:
    """Edges, faces and cells of the domains.

    Attributes:
        edges: ``(n_edges, 2)`` vertex rows, ascending: the canonical direction.
        faces: ``(n_faces, 3)`` vertex rows, ascending (triangles of TRI and TET elements).
        n_cells: Number of cells (domain elements).
        elements: Per element type, the entity rows of each element.
    """

    edges: IntArray
    faces: IntArray
    n_cells: int
    elements: Mapping[ElementType, ElementEntities]

    @override
    def __repr__(self) -> str:
        return compact_repr(self)

    def count(self, carrier: Carrier, n_nodes: int) -> int:
        """Number of entities of ``carrier``; vertices are numbered like nodes."""
        return {
            Carrier.VERTEX: n_nodes,
            Carrier.EDGE: len(self.edges),
            Carrier.FACE: len(self.faces),
            Carrier.CELL: self.n_cells,
        }[carrier]

    def edge_axes(self, nodes: FloatArray) -> FloatArray:
        """Canonical edge axes, ``(n_edges, 3, 3)`` with rows ``un ut1 ut2``.

        ``ut1`` runs from the lower to the higher vertex row, ``un`` is ``ut1`` turned
        clockwise about +z, and ``ut2 = +z`` (edges of 2D formulations in the XY plane).
        """
        t = nodes[self.edges[:, 1]] - nodes[self.edges[:, 0]]
        t /= np.sqrt(np.einsum("ij,ij->i", t, t))[:, None]
        z: FloatArray = np.zeros_like(t)
        z[:, 2] = 1.0
        n: FloatArray = np.column_stack([t[:, 1], -t[:, 0], np.zeros(len(t))])
        return frozen(np.stack([n, t, z], axis=1))

    def face_axes(self, nodes: FloatArray) -> FloatArray:
        """Canonical face axes, ``(n_faces, 3, 3)`` with rows ``un ut1 ut2``.

        For sorted vertices ``a b c``: ``un`` along ``(b - a) x (c - a)``, ``ut1`` from ``a``
        to ``b``, ``ut2 = un x ut1``.
        """
        a, b, c = (nodes[self.faces[:, k]] for k in range(3))
        t: FloatArray = b - a
        t /= np.sqrt(np.einsum("ij,ij->i", t, t))[:, None]
        n: FloatArray = np.cross(t, c - a)
        n /= np.sqrt(np.einsum("ij,ij->i", n, n))[:, None]
        t2: FloatArray = np.cross(n, t)
        return frozen(np.stack([n, t, t2], axis=1))

    def lookup(self, carrier: Carrier, vertices: IntArray) -> IntArray:
        """Rows of the edges or faces with these vertex rows (any order); -1 if absent."""
        table = self.edges if carrier is Carrier.EDGE else self.faces
        if len(vertices) == 0 or len(table) == 0:
            return np.full(len(vertices), -1, dtype=np.intp)
        base = int(max(table.max(), vertices.max())) + 1
        keys = _keys(table, base)
        wanted = _keys(np.sort(vertices, axis=1), base)
        pos = np.searchsorted(keys, wanted)
        pos = np.minimum(pos, len(keys) - 1)
        return np.where(keys[pos] == wanted, pos, -1).astype(np.intp)

    def entities_in(
        self, carrier: Carrier, rows: Mapping[ElementType, IntArray], index: MeshIndex
    ) -> IntArray:
        """Sorted unique rows of ``carrier`` entities inside the selected elements.

        Vertices are the corner nodes; an edge is inside if it is a selected line element or an
        edge of a selected surface or solid element, and likewise for faces. Entities that are
        not in the topology (e.g. a line on no domain edge) give -1 and are kept once, so the
        caller can report them.
        """
        found: list[IntArray] = []
        for element_type, type_rows in rows.items():
            cell = reference_cell(element_type)
            conn = index.tables[element_type].connectivity[type_rows]
            verts = conn[:, : cell.vertices]
            dim = index.tables[element_type].dim
            if carrier is Carrier.VERTEX:
                found.append(verts.ravel())
            elif carrier.dim == dim and carrier is not Carrier.CELL:
                found.append(self.lookup(carrier, verts))
            elif carrier is Carrier.EDGE and dim == 2 and cell.edges is not None:
                # Not from the element's own entities: a surface of a solid is in no domain.
                found.append(self.lookup(carrier, verts[:, cell.edges].reshape(-1, 2)))
            elif carrier is Carrier.CELL or (carrier.dim is not None and carrier.dim < dim):
                ents = self.elements.get(element_type)
                if ents is None:
                    continue
                table = {
                    Carrier.EDGE: ents.edges,
                    Carrier.FACE: ents.faces,
                    Carrier.CELL: ents.cells[:, None],
                }[carrier]
                found.append(table[type_rows].ravel())
        if not found:
            return np.empty(0, dtype=np.intp)
        return _unique_ids(np.concatenate(found), self.count(carrier, len(index.nodes)))


def _unique_ids(ids: IntArray, n: int) -> IntArray:
    """Sorted unique values of ``ids`` in ``-1 .. n-1``; a mask is O(n), unlike a sort."""
    seen = np.zeros(n + 1, dtype=bool)
    seen[ids + 1] = True
    return (np.flatnonzero(seen) - 1).astype(np.intp)


_MAX_KEY = np.iinfo(np.int64).max
"""Rows encode to one int64 key while ``base ** width`` stays below this (2M vertices for faces)."""


def _keys(sorted_rows: IntArray, base: int) -> IntArray:
    """One int64 key per row of ascending vertex rows (all below ``base``), in lexical order."""
    keys = np.zeros(len(sorted_rows), dtype=np.int64)
    for k in range(sorted_rows.shape[1]):
        keys = keys * np.int64(base) + sorted_rows[:, k].astype(np.int64)
    return keys


def _unique_rows(rows: IntArray) -> tuple[IntArray, IntArray]:
    """Unique ascending-vertex rows and the inverse map."""
    if len(rows) == 0:
        return np.empty((0, rows.shape[1]), dtype=np.intp), np.empty(0, dtype=np.intp)
    base = int(rows.max()) + 1
    if base ** rows.shape[1] > _MAX_KEY:
        unique, inverse = np.unique(rows, axis=0, return_inverse=True)
        return unique.astype(np.intp), inverse.reshape(-1).astype(np.intp)
    # One int64 key per row: a 1D unique is about 10x faster than ``unique(axis=0)``.
    keys, first, inverse = np.unique(_keys(rows, base), return_index=True, return_inverse=True)
    del keys
    return rows[first].astype(np.intp), inverse.reshape(-1).astype(np.intp)


def _parity(perm: IntArray) -> BoolArray:
    """True where each row of a permutation of 0..k-1 is odd."""
    k = perm.shape[1]
    odd = np.zeros(len(perm), dtype=bool)
    for i in range(k):
        for j in range(i + 1, k):
            odd ^= perm[:, i] > perm[:, j]
    return odd


@dataclass
class _Ents:
    edges: IntArray
    edge_flips: BoolArray
    faces: IntArray
    face_flips: BoolArray
    cells: IntArray


@dataclass
class _Block:
    element_type: ElementType
    rows: IntArray
    edges: IntArray  # (m, ne, 2) directed local edges as vertex rows
    faces: IntArray  # (m, nf, 3) local faces as vertex rows


def build_topology(index: MeshIndex, domains: Sequence[ResolvedDomain]) -> Topology:
    """Shared entities of the domains: edges, triangle faces and cells.

    Edges come from line, surface and solid elements; faces are the own faces of TRI elements
    and the faces of TET elements.

    A line element is itself an edge and a triangle is itself a face, so a bar shares its
    edge with the surface it lies in, and a shell triangle its face with a solid.
    """
    blocks: list[_Block] = []
    for domain in domains:
        for element_type, table in domain.blocks.items():
            cell = reference_cell(element_type)
            verts = table.connectivity[:, : cell.vertices]
            dim = index.tables[element_type].dim
            m = len(verts)
            edges = np.empty((m, 0, 2), dtype=np.intp)
            faces = np.empty((m, 0, 3), dtype=np.intp)
            if dim >= 1 and cell.edges is not None:
                edges = verts[:, np.array(cell.edges, dtype=np.intp)]
            if dim >= 2 and cell.faces is not None and cell.family in {"tri", "tet"}:
                faces = verts[:, np.array(cell.faces, dtype=np.intp)]
            blocks.append(_Block(element_type, table.rows, edges, faces))
    all_edges = np.concatenate([b.edges.reshape(-1, 2) for b in blocks]) if blocks else None
    all_faces = np.concatenate([b.faces.reshape(-1, 3) for b in blocks]) if blocks else None
    empty2 = np.empty((0, 2), dtype=np.intp)
    empty3 = np.empty((0, 3), dtype=np.intp)
    edge_table, edge_inv = _unique_rows(
        np.sort(all_edges, axis=1) if all_edges is not None else empty2
    )
    face_table, face_inv = _unique_rows(
        np.sort(all_faces, axis=1) if all_faces is not None else empty3
    )
    elements: dict[ElementType, _Ents] = {}
    e_at = f_at = c_at = 0
    for block in blocks:
        n_rows = len(index.tables[block.element_type].tags)
        m, ne, _ = block.edges.shape
        nf = block.faces.shape[1]
        ents = elements.get(block.element_type)
        if ents is None:
            ents = elements[block.element_type] = _Ents(
                edges=np.full((n_rows, ne), -1, dtype=np.intp),
                edge_flips=np.zeros((n_rows, ne), dtype=bool),
                faces=np.full((n_rows, nf), -1, dtype=np.intp),
                face_flips=np.zeros((n_rows, nf), dtype=bool),
                cells=np.full(n_rows, -1, dtype=np.intp),
            )
        ents.edges[block.rows] = edge_inv[e_at : e_at + m * ne].reshape(m, ne)
        ents.edge_flips[block.rows] = block.edges[:, :, 0] > block.edges[:, :, 1]
        e_at += m * ne
        ents.faces[block.rows] = face_inv[f_at : f_at + m * nf].reshape(m, nf)
        flips = _parity(np.argsort(block.faces.reshape(-1, 3), axis=1).astype(np.intp))
        ents.face_flips[block.rows] = flips.reshape(m, nf)
        f_at += m * nf
        ents.cells[block.rows] = np.arange(c_at, c_at + m, dtype=np.intp)
        c_at += m
    return Topology(
        edges=frozen(edge_table),
        faces=frozen(face_table),
        n_cells=c_at,
        elements=MappingProxyType(
            {
                t: ElementEntities(
                    edges=frozen(e.edges),
                    edge_flips=frozen(e.edge_flips),
                    faces=frozen(e.faces),
                    face_flips=frozen(e.face_flips),
                    cells=frozen(e.cells),
                )
                for t, e in elements.items()
            }
        ),
    )
