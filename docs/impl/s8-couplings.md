# S8 Couplings

[Plan](README.md) | Prev: [S7](s7-plato-port.md) | Next: [S9](s9-embedded-bars.md)

## Build

- `spec/couplings.py`: `Coupling` base (registered kind) and
  `KinematicCoupling(target, point, components)`.
- `Bar(area)` section for trusses and (S9) embedded bars.
- `ModelSpec.couplings`; JSON format 0.3 ([format history](../format-history.md)).
- `resolve/couplings.py`: one point node per kinematic coupling, whose components join the DOF
  layout and whose conjugate load components the node accepts; target nodes and their offsets
  from the point.
- `constraints.py`: `kinematic_constraints(model)` gives the rigid constraint rows `C @ u = 0`
  in `DofLayout` numbering. `node_dofs.py`: the Lagrange node-to-DOF map, shared with
  `integrate.py`.

## Tests

R5 (R3 edge tied to a point with support and load) as integration tests in
`tests/test_couplings.py`, including that a rigid motion satisfies the constraint rows and a
stretch does not.

## Pause

Embedded bars moved to [S9](s9-embedded-bars.md) after review: they need non-conforming
segmentation, bond and anchorage, not the conforming check S8 first had.
