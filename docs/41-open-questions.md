# 41 Open questions

[Index](../README.md) | Prev: [roadmap](40-roadmap.md)

Record the decision inline when settled (`Decision: ...`, date).

| Q | Question | Leaning |
|---|---|---|
| Q1 | Package name | Decision: fespec (2026-12-05) |
| Q2 | Frozen dataclasses + own codec, or pydantic models? | dataclasses (no dependency, numpy-free spec); pydantic only if validation code grows large |
| Q3 | Registry: entry points, explicit `register_*` calls, or both? | both; entry points for discovery |
| Q4 | Smeared reinforcement: section layer or domain overlay? | Decision: overlay (2026-12-06, S2) |
| Q5 | Plate DOF convention: map plate theory `(w, theta_x, theta_y)` to `(uz, rx, ry)` with which signs? | document in plate formulation; core stays neutral |
| Q6 | Should resolve integrate loads to nodal vectors for standard Lagrange elements? | Decision: optional `fespec.integrate.nodal_loads` (2026-12-06, S6) |
| Q7 | Builder API on top of plain data (`spec.add_domain(...)`)? | yes, thin, after M1 |
| Q8 | Does shapemesh need entity adjacency / element-to-entity maps upstream? | likely yes for `Boundary` selector and per-entity data |
| Q9 | Where do result types live (shared result schema for viewers)? | separate package later |
| Q10 | Allow callables for distributions in-memory (non-serializable)? | no in v1 |
| Q11 | Carriers beyond nodes: identify edges/faces by sorted node rows, or ask shapemesh for edge/face tables? | Decision (2026-12-06): entity carriers `vertex edge face cell` with `Slots`, own tables in resolve from sorted vertex rows; upstream later if slow |
| Q12 | `Normal` frame at kinks: average, split per adjacent face, or error? | Decision: average + `frame.kink` warning above 30 deg (2026-12-06, S5) |
| Q13 | Are `un ut1 ut2` real layout components (local DOFs), or only constraint/load directions on global DOFs? | Decision: both (2026-12-06, S5): in the layout they are restrained directly, otherwise resolve emits a `Projection` |
| Q14 | Name of the DOF vocabulary enum | Decision: `Dof` (2026-12-06); docs explain it means kinematic component |
| Q15 | Trace declarations: are free labels per action (`traces: Mapping[str, str]`, default from the carriers that hold each core component) enough, or do some pairs need a compatibility table, e.g. "P1 is a subspace of P2, so allow it one way"? | free labels and equality first; add a subspace relation only when a consumer needs it |
| Q16 | `tie` shape: `source`/`target` selectors, or just the interface selector, with the two sides taken from the domains? Does it carry a material (interface capacity)? | interface selector plus optional material; sides from topology |
| Q17 | Local rotations `rn rt1 rt2` / moments `mn mt1 mt2`: should a formulation with `rx ry` (or `mx my`) accept the local names implicitly, as `un` is supported on global `ux uy uz`, or must it list `mn mt1 mt2` in `load_components`? | implicit for supports (as today for `un`); explicit in `load_components` for loads, so `load_components_by_per` still narrows them ([local rotations](impl/local-rotations.md)) |
| Q18 | Should edge-slope components of consumers (an equilibrium plate's `wn0 wn1`) become `rt1` edge slots (`count=2`), so traces and supports use core names? | not in the local rotations stage; revisit with `Formulation.traces` (S13) |
| Q19 | Default averaging width of bars in plates: the model has no units, so 1 m cannot be a plain default. Required, or a multiple of the thickness? | Decision: `EmbeddedBars.averaging_width`, required when a host is a plate, no default (2026-12-31, [reinforced sections](23-reinforced-sections.md)) |
| Q20 | Should `BeamBars.place` replace `z`, `y` and `spread`, or stand beside them? | Decision: replace (2026-12-31) |
