# S5 Resolve: DOFs, frames, supports

[Plan](README.md) | Prev: [S4](s4-resolve-domains.md) | Next: [S6](s6-resolve-loads.md)

## Build

- `cells.py`: reference cells (gmsh order) for point, line, tri, quad, tet; hex, prism and
  pyramid have vertices only for now.
- `resolve/topology.py`: shared edges and faces from domain connectivity, canonical
  orientation, per-element entity rows and flips, cells.
- `resolve/dofs.py`: `DofLayout` over all carriers with `Slots` counts, union over domains,
  global numbering carrier by carrier, `dof(carrier, row, comp, slot)`.
- `resolve/frames.py`: `Fixed`, `Normal(of=...)` with averaging and kink warning.
- `resolve/supports.py`: restrained and prescribed DOF arrays, conflicts, local-frame supports.

## Tests

R1 simply supported edges, R3 supports; a curved-boundary `NormalSupport` unit case.

## Pause

- Entity carriers were pulled forward into S5 after the S1 review (strict lower-bound TRI3,
  normal-traction TET4). Is the vertex-averaged frame on edge/face projections acceptable?
- `un` as local DOF or projected constraint ([Q13](../41-open-questions.md)): which did the
  tests want?
