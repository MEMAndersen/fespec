# S7 Port plato

[Plan](README.md) | Prev: [S6](s6-resolve-loads.md) | Next: [S8](s8-couplings.md)

## Build (in the plato repo)

- Register plato's plate formulation and `PlateYieldMoments` with fespec.
- Replace `model_specification.py` and `assemble_model` with `fespec.resolve`; keep plato's
  public API as a thin facade if useful (`PlateModel`, see [authoring](../03-authoring.md)).
- Map `(w, theta_x, theta_y)` to `(uz, rx, ry)` and document the signs ([Q5](../41-open-questions.md)).

## Done when

plato tests and example pass unchanged in result values.

## Pause

The big one. What did plato need that fespec made awkward? Decide outline changes before
starting S8.
