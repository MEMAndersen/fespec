# S6 Resolve: loads

[Plan](README.md) | Prev: [S5](s5-resolve-dofs.md) | Next: [S7](s7-plato-port.md)

## Build

- `resolve/paths.py`: port plato line path resolution.
- `resolve/loads.py`: distributions evaluated at element nodes, `ResolvedLoad`,
  `ResolvedLoadCase` (scaled/constant), combinations.
- Optional helper: consistent nodal loads for linear Lagrange elements
  ([Q6](../41-open-questions.md)).

## Tests

R1, R2, R3 complete. Load totals (value x length/area) match by `assert_allclose`.

## Pause

- This closes M1-M3. Full outline review: reread every concept doc against the code and mark
  what changed. Update [roadmap](../40-roadmap.md).
