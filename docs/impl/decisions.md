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
| 2026-12-06 | D8: naming conventions in [naming](naming.md); names from existing solvers carry no weight | [S0](s0-decisions.md) |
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
| 2026-12-06 | ~~`DofLayout`: `(n_nodes, n_comp)` table with -1 plus CSR offsets; DOFs numbered node by node~~ Superseded by the entity layout below (S5 rework) | S5 |
| 2026-12-06 | Q13: local components restrained directly when in the layout, otherwise a `Projection` constraint | S5 |
| 2026-12-06 | Q12: averaged normals with a 30 deg `frame.kink` warning; `Normal(of, flip, ref)`, curve frames in XY only | S5 |
| 2026-12-06 | `Support.normal(target, frame)` preset | S5 |
| 2026-12-06 | `ResolvedLoad` per load and element type with values at element nodes; combinations are `ResolvedLoadCase`s with factors on each load | S6 |
| 2026-12-06 | `model.loading(name=None)` default: the only analysis' loading, else the only case | S6 |
| 2026-12-06 | Q6: `fespec.integrate.nodal_loads` reference integrator for `POINT1 LINE2 LINE3 TRI3 TRI6` | S6 |
| 2026-12-06 | S7: the plate solver keeps its own model class as a facade with `to_fespec()`; plate-only checks (surface moments) stay there | S7 |
| 2026-12-06 | Couplings are registered kinds; fespec resolves its own kinds, consumer kinds pass through with a warning | S8 |
| 2026-12-06 | Point coupling: target must be a selector; no frame on the coupling (frames go on the supports/loads at the point) | S8 |
| 2026-12-06 | Coupling point components join the DOF layout and their conjugates count as accepted load components | S8 |
| 2026-12-06 | `Bar(area)` section, kind `bar` | S8 |
| 2026-12-06 | JSON format 0.3 (was 0.2 before `normal` took it): optional `couplings` collection | S8 |
| 2026-12-06 | Q11: DOFs live on mesh entities: `Carrier` is `vertex edge face cell`, `Formulation.dofs` maps carriers to `Slots(*components, count)`; higher-order nodes are geometry only; slots are shared; fespec fixes edge/face orientation from global vertex rows | S1 rework, thread discussion |
| 2026-12-06 | Layout over entities: one `CarrierLayout` per carrier with `(n, max_count, n_comp)` table; numbering carrier, entity, slot, component | S5 rework |
| 2026-12-06 | Supports reach vertices, edges and faces inside the target; per carrier that has the component, every target entity must carry it | S5 rework |
| 2026-12-06 | Projections are per carrier; on edges/faces the frame is averaged over the entity's vertices; prescribed local values on edge/face DOFs take the sign of frame vs canonical axis | S5 rework |
| 2026-12-06 | Edge/face tables for line, tri, quad, tet; hex, prism, pyramid support vertex and cell carriers only until tabulated | S5 rework |
| 2026-12-06 | `un ut1 ut2` on edges need a dim-2 XY formulation, on faces a dim-3 formulation | S5 rework |
| 2026-12-08 | Topology uses one int64 key per edge/face row (row sort only past 2M vertices) and a mask for unique entity ids. 1M TET10: resolve 4.5 s against 75 s meshing (was 14 s) | S5 review |
| 2026-12-08 | `Normal` points away from the domain elements it bounds, not along the drawn direction; `outward_from` picks the side where elements lie on both (`frame.ambiguous` otherwise); without adjacent elements it follows the winding (`frame.no_host` warning) | S5 review |
| 2026-12-06 | Load acceptance stays per node and formulation (`load_components`); `nodal_loads` maps midside nodes to edge slots | S6 rework |
| 2026-12-06 | A carrier may equal the formulation dim: a line element is an edge, a triangle a face, so bars share edge slots with their host (relaxes S1's strict rule) | S8 |
| 2026-12-07 | `Basis` normalizes its axes; `e2=None` means the 2D basis (`e2` = `e1` turned +90 deg); `Basis.from_angle(deg)` | S2 review |
| 2026-12-07 | A fixed load level is an analysis option (`load_factor`, `load_factors` reserved names), not a `LoadCase` field; `Analysis.with_options()` | S2 review |
| 2026-12-07 | Renamed `Support.fixed` to `restrained` and `LoadCase.fixed` to `constant`: "fixed" read as a clamped support and meant two things | S2 review |
| 2026-12-08 | One frozen golden spec file per format version in `tests/data`; tests for read compatibility, writer drift and coverage of every kind and optional field | S3 review |
| 2026-12-08 | JSON format 0.2 for the new frame kind `normal` (S5); couplings move to 0.3 (S8). Found by the golden-file coverage test | S3 review |
| 2026-12-09 | `ResolvedLoad` holds an `ElementTable` on the shared mesh table instead of copied connectivity; `values` is read only and a constant load is a broadcast view | S6 review |
| 2026-12-10 | Renamed `RigidToPoint` to `KinematicCoupling` (kind `kinematic`, the Abaqus term) and `reference` to `point`; leaves room for a `distributing` kind | S8 review |
| 2026-12-10 | fespec computes the kinematic constraint rows (`fespec.constraints`, small rotations, Lagrange layout); resolved couplings carry the offsets | S8 review |
| 2026-12-10 | Conforming `Embedded` dropped: shared nodes need no coupling. Embedded bars become S9: non-conforming, bond and anchorage in the spec, resolved as segments with one host element each | S8 review |
| 2026-12-10 | Gap check only in the highest dim used by any domain; lower-dim domains (bars, shells in solids) cover part of their dim by nature | S8 review |
| 2026-12-10 | S9 embedded bars are polylines; curved bars are discretised by the user | S8 review |
| 2026-12-10 | S9 plan: name `EmbeddedBar`; bond and anchorage as registered kinds; boundary segments keep all touching hosts, flagged shared; outside parts an error unless accepted (then no host); host formulations follow the listed domains | S8 review |
| 2026-12-11 | Formulations may narrow accepted load components per measure (`load_components_by_per`), e.g. a plate takes moments at points and on lines but only `fz` on its area. Found porting the plate solver | S7 follow-up |
| 2026-12-11 | `ResolvedModel.select(selector)` gives element tables for any selector, so consumers need no group tables of their own for results or reporting | S7 follow-up |
| 2026-12-13 | An interface where two formulations carry the same action with different traces is an error (`interface.trace_mismatch`) unless a `tie` covers it; not every formulation pair has to be compatible. Formulations declare `traces` per action, defaulting from their slots. Planned with mixed models | Stress-based library plan |
| 2026-12-22 | S9 built simpler than planned. Bond is a material kind (`Bond`, with `BondPartialFactors`) instead of its own registry; bar ends are `free` (default) or `anchored` instead of registered anchorage kinds; bar parts outside every host are always an error | S9 |
| 2026-12-22 | `Bar(diameter, count)` gives area and perimeter; `area` and `perimeter` per bar instead of `diameter` for other shapes. `total_area` and `total_perimeter` cover all bars | S9 review |
| 2026-12-22 | Bond strength belongs to the host, not the bar steel: `EmbeddedBars.hosts` maps each host domain to its `Bond` material, or None for no limit | S9 review |
| 2026-12-22 | `EmbeddedBars` holds a group: one polyline per bar in `lines`, with shared hosts, material, section and ends. Models can have hundreds of bars that differ only in position; one mesh search per group | S9 review |
| 2026-12-22 | A segment on an element boundary keeps every host, and one of them is `primary`, so a consumer that wants one host per segment needs no rule of its own | S9 |
| 2026-12-23 | A third bar end, `Continued(coupling)`: the end force goes to the point of a named kinematic coupling and not into the host. Same result as anchored for a rigid coupling with the tip on its edge, but right for partial couplings, bars that stop short, joints with their own capacity and strict elements | S9 review |
| 2026-12-23 | Warning `coupling.free_end` when a free end lies where a support or coupling holds the host along the bar, since free is the default | S9 review |
| 2026-12-24 | A pressure is a load component of its own (`Load.pressure`), resolved to `fx fy fz` along the normal of each element. Not a frame: a frame has one normal per node, which is wrong at corners and poor on coarse curves | pressure |
| 2026-12-24 | Beam sections give their shape as rectangles instead of `area, Iy, Iz, J`; bars in beams are an overlay with positions from the middle of the section; one deterministic rule for the local axes (`fespec.beams`) | beams |
| 2026-12-24 | `SmearedReinforcement` takes a global vector `direction` as an alternative to `angle`, needed in a solid, rather than a second overlay kind for solids | solids |
| 2026-12-28 | Self weight is a load with the components `gx gy gz`, multiples of the weight along an axis, resolved to `fx fy fz` per domain. It takes `unit_weight` (weight, not mass, so no `g` and no unit system is needed) from the material and `Section.volume` from the section | self weight (Mads) |
| 2026-12-31 | A section that varies is a `Taper` on the domain between named sections, not a varying number in the section; bars stay overlays, placed from a face ([plan](../23-reinforced-sections.md)) | sections plan |
| 2026-12-31 | Bars in space in beams are `EmbeddedBars` with beams as hosts, not a new kind | sections plan |
