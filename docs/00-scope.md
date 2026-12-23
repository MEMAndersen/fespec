# 00 Scope

[Index](../README.md) | Next: [principles](01-principles.md)

## Goal

One spec language for FE models of any dimension, so a new FE code in Python only has to
write element kernels and a solver. Geometry and meshing come from shapemesh.

## In scope

- Model kinds: discs (plane stress/strain), plates, solids, shells, bars/beams, embedded
  reinforcement, and mixes of these in one model.
- Analysis families: FELA (limit analysis, lower/upper bound) and FESA (linear or
  nonlinear service analysis). Spec must not assume either.
- Materials, sections, loads, load cases and combinations, supports, couplings, analysis
  settings.
- Validation of spec against mesh, with all errors reported at once.
- `resolve(spec, mesh) -> ResolvedModel`: numpy tables keyed to mesh rows.
- JSON round trip of the spec.

## Out of scope

- Element kernels, assembly of stiffness/equilibrium matrices, solvers. These live in
  consumers (solver packages). The library only defines the contracts
  (see [formulations](12-formulations.md)).
- Geometry and meshing (shapemesh owns it).
- Result storage and visualization (possible later sibling package).
- Units handling. Units are consistent and user-chosen.

## Consumers

| Consumer | Uses |
|---|---|
| Plate solver | Plates, FELA, TRI3 |
| Reinforced concrete (RC) solver | Discs, FELA + FESA, TRI6, smeared + embedded reinforcement, connections |
| Future | Solids (TET4/TET10), shells |
