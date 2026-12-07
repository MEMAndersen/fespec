# S4 Resolve: mesh and domains

[Plan](README.md) | Prev: [S3](s3-json.md) | Next: [S5](s5-resolve-dofs.md)

## Build

- `resolve/mesh_index.py`: node table (3D), element tables per type, group lookups, entity per
  element row.
- `resolve/selection.py`: `entities` with issues; `MeshIndex.element_rows`, `node_rows`
  ([mesh-link](../10-mesh-link.md)).
- `resolve/domains.py`: `ResolvedDomain`, coverage (overlap/gap) checks with tags, accepted
  element types, planarity; overlays inside domains.
- `resolve()` returns a partial `ResolvedModel` (no DOFs, loads yet); `validate(spec, mesh)`.

## Tests

R1 (TRI3 plate) and R3 (TRI6 disc) tables. Compare R1 with plato `assemble_model` output.

## Pause

- Did shapemesh's API fit, or did we work around it (entity rows, adjacency)? List upstream
  asks ([Q8](../41-open-questions.md)).
- Is `ResolvedDomain` per element type the right shape for a consumer's loop?
