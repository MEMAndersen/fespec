# 10 Mesh link

[Index](../README.md) | Prev: [architecture](02-architecture.md) | Next: [dofs](11-dofs.md)

## Labels

shapemesh keys physical groups by `(label, dim)`. One fragment entity can sit in several
groups (overlaps). The spec uses this as its only link to the mesh.

## Selector

Every spec item that targets mesh points uses a `Selector`:

```python
Group("web", dim=2)              # one physical group
Union(a, b) / Intersection(a, b) / Difference(a, b)
Boundary(Group("web", 2))        # optional later: derived from topology
```

- `dim` is required on `Group`. No guessing between a surface and a volume with the same label.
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
