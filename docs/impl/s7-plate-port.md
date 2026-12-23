# S7 Port the plate solver

[Plan](README.md) | Prev: [S6](s6-resolve-loads.md) | Next: [S8](s8-couplings.md)

## Build (in the plate solver's repo)

- Register its plate formulation and `PlateYieldMoments` with fespec.
- Replace its model specification and assembly with `fespec.resolve`; keep its
  public API as a thin facade if useful (`PlateModel`, see [authoring](../03-authoring.md)).
- Map `(w, theta_x, theta_y)` to `(uz, rx, ry)` and document the signs ([Q5](../41-open-questions.md)).

## Done when

Its tests and example pass unchanged in result values.

## Pause

The big one. What did the plate solver need that fespec made awkward? Decide outline changes before
starting S8.
