# Naming register

[Plan](README.md)

Names for discussion. Settle each at the stage listed; then log it in [decisions](decisions.md).
"Clash" marks names that already mean something else in shapemesh or ReCoDeAn.

## Conventions (settle in S0)

- Classes nouns, functions verbs (`resolve`, `validate`, `save_spec`).
- Spec fields name the thing, not the type: `material="C30"`, not `material_name=`.
- References to other items are plain `str` names; no `_ref` / `_id` suffixes.
- Plurals for collections (`materials`, `load_cases`), singular `kind` for discriminators.
- Mesh words follow shapemesh: `label`, `dim`, `tag` (id), `row` (zero-based index).

## Register

| # | Current | Where | Alternatives | Leaning | Stage |
|---|---|---|---|---|---|
| N1 | `resolve(spec, mesh)` | entry function | `assemble_model` (plato), `build_model`, `bind` | `resolve` ("build" clashes with shapemesh `build()`) | S1 |
| N2 | `ModelSpec` | top container | `Spec`, `Model`, `ModelDefinition` (ReCoDeAn `ProblemDefinition`) | `ModelSpec` | S1 |
| N3 | `ResolvedModel` | resolve output | `Model`, `BoundModel`, `MeshedModel` | `ResolvedModel` | S1 |
| N4 | `Label(name, dim)` | selector | `Group`, `DimLabel` | Decision: `Label`, plus plain string where the item fixes dim (2026-12-06) | S1 |
| N5 | `Dof` | DOF vocabulary enum | `Kin`, `Component` | Decision: `Dof` (2026-12-06) | S1 |
| N6 | `Carrier` | node/edge/face/element | `Site`, `Host`, `On`; clash: gmsh "entity" | Decision: `Carrier` (2026-12-06) | S1 |
| N12 | `Issue` | validation item | `Diagnostic`, `Problem` (clash: ReCoDeAn `Problem`) | Decision: `Issue` (2026-12-06) | S1 |
| N13 | `Formulation` | element family | `ElementFamily`, `ElementKind`; clash: shapemesh `ElementType` | Decision: `Formulation` (2026-12-06), docs say "element formulation" | S1 |
| N7 | `Domain` | region assignment | `Part`, `Region`, `Assignment` | Decision: `Domain` (2026-12-06) | S2 |
| N8 | `Overlay` | additive region data | `Layer`, `Addition` | Decision: `Overlay` (2026-12-06); Q4 answered: overlay | S2 |
| N9 | `Support` | prescribed DOFs | `BoundaryCondition`, `Constraint` | Decision: `Support`; presets `Support.clamped/pinned/symmetry` (2026-12-06) | S2 |
| N10 | `Coupling` | kinematic, embedded bars, ties | `Connection` (ReCoDeAn), `Constraint`, `Link` | `Coupling` | S2 |
| N11 | `target=` | field on items | `region=` (ReCoDeAn), `on=`, `where=` | Decision: `target` (2026-12-06) | S2 |
| N14 | `Load.components`, `per=` | load values and measure | `values`, `measure=`, `intensity` | Decision: `components`, `per` (`Per` StrEnum) (2026-12-06) | S2 |
| N15 | `LoadCase.scaled` / `constant` | FELA split | `variable`/`permanent`, `scalable`/`constant` (plato) | Decision: `scaled` / `constant` (2026-12-07, S2 review; was `fixed`) | S2 |
| N22 | `Support.restrained` | components held at zero | `fixed` (reads as a clamped boundary), `zero`, `locked`, `constrained` | Decision: `restrained` (2026-12-07, S2 review) | S2 |
| N16 | `Combination.terms` | load combination | `factors`, `LoadCombination` | Decision: `Combination.factors` (2026-12-06) | S2 |
| N17 | `Analysis.kind`, `options` | analysis | `type`, `settings`, `solver_options` | Decision: `kind`, `options`; declaration `AnalysisKind` (2026-12-06) | S2 |
| N18 | `Frame`, `Fixed`, `Normal(of=)` | local axes | `CoordinateSystem`, `Basis`, `LocalAxes` | Decision: `Frame` base, `Basis(e1, e2)` for constant frames (2026-12-06) | S2 |
| N19 | `save_spec` / `load_spec` | JSON | `to_json`/`from_json` methods, `dump`/`load` | Decision: `save_spec` / `load_spec` free functions in `fespec.io` (2026-12-06) | S3 |
| N20 | `ResolvedDomain.blocks` | element tables | `tables`, `by_type` | `blocks` (shapemesh word) | S4 |
| N21 | `DofLayout`, `dof()` | numbering | `DofMap`, `Numbering` | `DofLayout` | S5 |
