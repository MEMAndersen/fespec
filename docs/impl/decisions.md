# Decision log

[Plan](README.md)

One line per settled decision. Newest last. Link the PR or thread where it was made.

| Date | Decision | Ref |
|---|---|---|
| 2026-12-05 | Package and repo name: `fespec` | Q1 |
| 2026-12-05 | "DOF" in docs means kinematic component (conjugate to a load), not an unknown | [11-dofs](../11-dofs.md) |
| 2026-12-05 | Closed vocabularies are `StrEnum`; open (registered) sets are `str` fields | [03-authoring](../03-authoring.md) |
| 2026-12-06 | Tooling: uv, ruff broad rules, pyright strict, CI on 3 OS | [04-tooling](../04-tooling.md), PR #1 |
| 2026-12-06 | D1: frozen dataclasses + own JSON codec, no pydantic | [S0](s0-decisions.md) |
| 2026-12-06 | D2: explicit `register_*` calls; reconsider entry points in S9 | [S0](s0-decisions.md) |
| 2026-12-06 | D3: every collection is `dict[str, Item]` keyed by stable name | [S0](s0-decisions.md) |
| 2026-12-06 | D4: constructors check own fields only; cross refs, kinds, mesh in `validate()` | [S0](s0-decisions.md) |
| 2026-12-06 | D5: `Issue.ref` tuple plus `labels`, `tags` | [S0](s0-decisions.md) |
| 2026-12-06 | D6: frozen items, copy-and-change helpers for edits | [S0](s0-decisions.md) |
| 2026-12-06 | D7: keyword-only constructors, except selectors | [S0](s0-decisions.md) |
| 2026-12-06 | D8: naming conventions in [naming](naming.md); ReCoDeAn names carry no weight | [S0](s0-decisions.md) |
| 2026-12-06 | DOF vocabulary enum named `Dof` | N5 |
| 2026-12-06 | Element declaration class named `Formulation` (was `FormulationInfo`) | N13 |
| 2026-12-06 | Selector set operations: operators `\| & -`, n-ary `AnyOf`/`AllOf`, one dim, structural equality | S1 |
| 2026-12-06 | `RegistryError` for unknown/duplicate names; message lists close matches and known names | S1 |
| 2026-12-06 | Registries are `Registry[T]` instances (`formulations.register(f)`), not `register_*` functions | S1, refines D2 |
| 2026-12-06 | Selector set operations renamed `AnyOf`, `AllOf`, `Minus(base, cut)` to avoid clashing with shapemesh `Union`/`Intersection`/`Difference` | S1 pause, PR #3 |
| 2026-12-06 | Kept `LoadComp`, lowercase `formulations` registry instance, `ValidationReport.under()` | S1 pause |
| 2026-12-06 | Settled N6 `Carrier`, N12 `Issue` | S1 pause |
| 2026-12-06 | S2 names: `Domain`, `Overlay`, `Support`, `target`, `components`, `per`, `Combination.factors`, `Analysis.kind/options`, `Basis` (N7-N9, N11, N14, N16-N18) | S2 |
| 2026-12-06 | Q4: smeared reinforcement is an overlay; formulations list accepted `overlay_kinds` | S2 |
| 2026-12-06 | Formulation fields take `str` only (consumer `StrEnum` fits); the object form was dropped | S2 |
| 2026-12-06 | Support presets are classmethods returning plain `Support` with `skip_missing=True` | S2 |
| 2026-12-06 | `LinearAlongPath(path_start, end)`: start values in `Load.components`, end values in `end` | S2 |
| 2026-12-06 | Plain-string overlay target takes the dim of the domains whose formulation accepts it | S2 |
| 2026-12-06 | `validate(spec, *, registries=None)`; `Registries` bundles all registries, `registries.default` is global | S2 |
| 2026-12-06 | N19: `fespec.io.save_spec/load_spec/spec_to_dict/spec_from_dict` free functions | S3 |
| 2026-12-06 | JSON format 0.1: `format` marker, defaults omitted, selectors as `label/dim`, `any_of`, `all_of`, `minus` | S3 |
| 2026-12-06 | Bundle deferred until shapemesh PR 11 merges; spec-only file for now | S3 |
| 2026-12-06 | `resolve(spec, mesh, *, registries=None)`; `validate(spec, mesh=None, *, registries=None)`; spec errors stop before the mesh stage | S4 |
| 2026-12-06 | `ElementTable` carries `rows` into the mesh-wide type table; overlays are split by host domain | S4 |
| 2026-12-08 | `ElementTable(source, rows)` references the shared `TypeTable`; connectivity, tags, entity tags and coordinates are gathered on first use and cached. Helpers `coordinates`, `subset`, `ResolvedDomain.count`, `ResolvedModel.elements()`. A `ResolvedModel` is never serialized (rebuilt from spec and mesh) | S4 review |
| 2026-12-06 | Planarity tolerance is relative (1e-9 of the mesh extent); issues list at most 20 tags | S4 |
| 2026-12-06 | Q11: DOFs live on mesh entities: `Carrier` is `vertex edge face cell`, `Formulation.dofs` maps carriers to `Slots(*components, count)`; higher-order nodes are geometry only; slots are shared; fespec fixes edge/face orientation from global vertex rows | S1 rework, thread discussion |
| 2026-12-07 | `Basis` normalizes its axes; `e2=None` means the 2D basis (`e2` = `e1` turned +90 deg); `Basis.from_angle(deg)` | S2 review |
| 2026-12-07 | A fixed load level is an analysis option (`load_factor`, `load_factors` reserved names), not a `LoadCase` field; `Analysis.with_options()` | S2 review |
| 2026-12-07 | Renamed `Support.fixed` to `restrained` and `LoadCase.fixed` to `constant`: "fixed" read as a clamped support and meant two things | S2 review |
| 2026-12-08 | One frozen golden spec file per format version in `tests/data`; tests for read compatibility, writer drift and coverage of every kind and optional field | S3 review |
