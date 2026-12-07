# S5 Resolve: DOFs, frames, supports

[Plan](README.md) | Prev: [S4](s4-resolve-domains.md) | Next: [S6](s6-resolve-loads.md)

## Build

- `resolve/dofs.py`: `DofLayout` for the **node** carrier only, union over domains, global
  numbering, `dof(carrier, row, comp)`.
- `resolve/frames.py`: `Fixed`, `Normal(of=...)` with averaging and kink warning.
- `resolve/supports.py`: restrained and prescribed DOF arrays, conflicts, local-frame supports.

## Tests

R1 simply supported edges, R3 supports; a curved-boundary `NormalSupport` unit case.

## Pause

- Edge/face carriers are deferred to S8. Did anything in S5 need them already?
- `un` as local DOF or projected constraint ([Q13](../41-open-questions.md)): which did the
  tests want?
