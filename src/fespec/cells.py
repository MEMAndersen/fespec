"""Reference cells: vertices, edges and faces of each element family (gmsh node order).

Local edges and faces follow gmsh's ordering of higher-order nodes, so local edge ``k`` of a
TRI6 is the edge of its node ``3 + k``. Faces of 3D cells are oriented outwards.
"""

from dataclasses import dataclass

from shapemesh import ElementType

__all__ = ["ReferenceCell", "reference_cell"]


@dataclass(frozen=True, slots=True)
class ReferenceCell:
    """Topology of one element family.

    Attributes:
        family: Lower-case family name, e.g. ``"tri"``.
        vertices: Number of corner nodes; they come first in the connectivity.
        edges: Local edges as directed vertex pairs; None where not tabulated yet.
        faces: Local faces as vertex tuples, outward for 3D cells; None where not tabulated.
    """

    family: str
    vertices: int
    edges: tuple[tuple[int, int], ...] | None
    faces: tuple[tuple[int, ...], ...] | None


_CELLS = {
    "POINT": ReferenceCell("point", 1, (), ()),
    "LINE": ReferenceCell("line", 2, ((0, 1),), ()),
    "TRI": ReferenceCell("tri", 3, ((0, 1), (1, 2), (2, 0)), ((0, 1, 2),)),
    "QUAD": ReferenceCell("quad", 4, ((0, 1), (1, 2), (2, 3), (3, 0)), ((0, 1, 2, 3),)),
    "TET": ReferenceCell(
        "tet",
        4,
        ((0, 1), (1, 2), (2, 0), (3, 0), (3, 2), (3, 1)),
        ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)),
    ),
    "HEX": ReferenceCell("hex", 8, None, None),
    "PRISM": ReferenceCell("prism", 6, None, None),
    "PYRAMID": ReferenceCell("pyramid", 5, None, None),
}


def reference_cell(element_type: ElementType) -> ReferenceCell:
    """The reference cell of ``element_type``. Hex, prism and pyramid have vertices only."""
    for prefix, cell in _CELLS.items():
        if element_type.name.startswith(prefix):
            return cell
    msg = f"no reference cell for {element_type.name}"
    raise ValueError(msg)
