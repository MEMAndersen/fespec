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
| 2026-12-06 | Q11: DOFs live on mesh entities: `Carrier` is `vertex edge face cell`, `Formulation.dofs` maps carriers to `Slots(*components, count)`; higher-order nodes are geometry only; slots are shared; fespec fixes edge/face orientation from global vertex rows | S1 rework, thread discussion |
