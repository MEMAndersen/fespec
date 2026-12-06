# 10 Mesh link

[Index](../README.md) | Prev: [tooling](04-tooling.md) | Next: [dofs](11-dofs.md)

## Labels

shapemesh keys physical groups by `(label, dim)`. One fragment entity can sit in several
groups (overlaps). The spec uses this as its only link to the mesh.

## Selector

Every spec item that targets mesh points uses a `Selector`:

```python
Label("web", dim=2)              # one physical group
Union(a, b) / Intersection(a, b) / Difference(a, b)
Boundary(Label("web", 2))        # optional later: derived from topology
```

- `Label(name, dim)` points to one shapemesh physical group. `dim` is required.
- Operators build set operations: `a | b`, `a & b`, `a - b`. `Union` and `Intersection` take
  two or more parts; all parts must share one dim (checked in the constructor).
- Equality is structural: `Union(a, b) != Union(b, a)`, so JSON round trips stay exact.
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
- An empty result is a validation error unless the item says `allow_empty=True`.

## Resolve helpers

| Helper | Returns | shapemesh API used |
|---|---|---|
| `element_rows(sel)` | `dict[ElementType, ndarray]` | `element_indices_in_group` |
| `node_rows(sel)` | `ndarray` (sorted, unique) | `node_indices_in_group` |
| `entities(sel)` | `set[(dim, tag)]` | `physical_group().entities` |

## Line paths

Line loads and bars sometimes need an ordered, oriented chain. Port plato's
`resolve_line_load_path`: build adjacency, require one open (or closed, if flagged) chain,
orient from `path_start`, return cumulative arc length. Branches are an error.

## Gaps in shapemesh to raise upstream

- Entity-level adjacency (which curve bounds which surface) for `Boundary`.
- Element-to-entity row map in one call (needed for per-entity params as in ReCoDeAn).
