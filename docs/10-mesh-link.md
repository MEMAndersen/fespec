# 10 Mesh link

[Index](../README.md) | Prev: [bar ends](05-bar-ends.md) | Next: [dofs](11-dofs.md)

## Labels

shapemesh keys physical groups by `(label, dim)`. One fragment entity can sit in several
groups (overlaps). The spec uses this as its only link to the mesh.

## Selector

Every spec item that targets mesh points uses a `Selector`:

```python
Label("web", dim=2)              # one physical group
AnyOf(a, b) / AllOf(a, b) / Minus(a, b)
Boundary(Label("web", 2))        # optional later: derived from topology
```

- `Label(name, dim)` points to one shapemesh physical group. `dim` is required.
- Operators build set operations: `a | b`, `a & b`, `a - b`. `AnyOf` and `AllOf` take
  two or more parts; all parts must share one dim (checked in the constructor).
- Equality is structural: `AnyOf(a, b) != AnyOf(b, a)`, so JSON round trips stay exact.
- Set operations take selectors only; a plain string gets a hint to write `Label(...)`.

## Plain string shorthand

`target="web"` is allowed where the item itself fixes the dim; the spec alone determines
meaning, never the mesh.

| Item | dim from |
|---|---|
| `Domain` | its formulation's `dim` (checked in `validate()`, needs the registry) |
| `Overlay` | its host domain's dim |
| `Load` | `per`: point 0, length 1, area 2, volume 3 |

- Supports, couplings and set operations need `Label(...)`.
- Never infer dim from the mesh ("the only dim this label exists in"): adding a shape later
  would silently change an old spec.
- JSON stores what was written; a string stays a string.
- Selectors resolve to element rows per element type, or to node rows (`nodes_of(selector)`).
- Set operations on selectors happen at resolve time, on entity sets first and element rows
  second.
- An empty result is a validation error (`selection.empty`). An `allow_empty` flag waits for a
  case that needs it.

## Resolve helpers

`resolve/mesh_index.py` builds a `MeshIndex` once per mesh from `blocks_by_type()` (its
`BlockSlice`s give the entity of every element row) and `groups`.

| Helper | Returns |
|---|---|
| `entities(sel, index, ...)` | `frozenset[(dim, tag)]`; set operations happen here |
| `index.element_rows(entities)` | `dict[ElementType, ndarray]`, rows into the mesh-wide type table |
| `index.node_rows(rows)` | `ndarray` (sorted, unique) |

A missing label is `label.missing`; a label that exists in another dim is `label.dim` and the
message lists the dims it has (plato's wrong-dim lookup).

## Line paths

Line loads and bars sometimes need an ordered, oriented chain. Port plato's
`resolve_line_load_path`: build adjacency, require one open (or closed, if flagged) chain,
orient from `path_start`, return cumulative arc length. Branches are an error.

## Gaps in shapemesh to raise upstream

- Entity-level adjacency (which curve bounds which surface) for `Boundary`.
- ~~Element-to-entity row map in one call~~: `TypeBlockView.slices` already gives it (S4).
