"""Evaluate selectors on a mesh: set operations on entity sets first (docs/10-mesh-link.md)."""

from shapemesh import ElementType

from fespec.resolve.mesh_index import Entity, IntArray, MeshIndex
from fespec.spec.selectors import AllOf, AnyOf, Label, Minus, Selector
from fespec.validation.collector import Collector
from fespec.validation.issues import Ref

__all__ = ["entities", "select_rows"]


def _labels_ok(selector: Selector, index: MeshIndex, out: Collector, ref: Ref) -> bool:
    ok = True
    for label in selector.labels():
        if (label.name, label.dim) in index.groups:
            continue
        ok = False
        dims = index.dims_of(label.name)
        if dims:
            message = f"label {label.name!r} exists in dims {dims}, not in dim {label.dim}"
            out.error("label.dim", ref, message, labels=(label.name,))
        else:
            message = f"label {label.name!r} is not in the mesh"
            out.error("label.missing", ref, message, labels=(label.name,))
    return ok


def entities(selector: Selector, index: MeshIndex) -> frozenset[Entity]:
    """Entities selected by ``selector``; labels must exist (see `select_rows`)."""
    match selector:
        case Label(name=name, dim=dim):
            return index.groups[(name, dim)]
        case AnyOf(parts=parts):
            empty: frozenset[Entity] = frozenset()
            return empty.union(*(entities(p, index) for p in parts))
        case AllOf(parts=parts):
            sets = [entities(p, index) for p in parts]
            return sets[0].intersection(*sets[1:])
        case Minus(base=base, cut=cut):
            return entities(base, index) - entities(cut, index)
        case _:
            msg = f"unknown selector type {type(selector).__name__}"
            raise TypeError(msg)


def select_rows(
    selector: Selector, index: MeshIndex, out: Collector, ref: Ref
) -> dict[ElementType, IntArray] | None:
    """Element rows of the selector's dim, per element type.

    Reports ``label.missing`` / ``label.dim`` for unknown labels, or ``selection.empty`` when
    nothing of that dim is selected, and returns None in both cases.
    """
    if not _labels_ok(selector, index, out, ref):
        return None
    rows = index.element_rows(entities(selector, index))
    rows = {t: r for t, r in rows.items() if index.tables[t].dim == selector.dim}
    if not rows:
        out.error("selection.empty", ref, f"selects no elements of dim {selector.dim}")
        return None
    return rows
