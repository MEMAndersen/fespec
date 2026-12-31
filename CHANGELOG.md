# Changelog

All notable changes to fespec are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/). Before 1.0, a minor release may break the API.

## [Unreleased]

### Added

- `resolve` logs through Python's `logging` (logger `fespec`): each validation warning, which Python
  prints to standard error by default, and at level `INFO` the size of the model and the time.
- `Load.pressure(target, value, into=None)`: a load normal to a curve or surface that pushes into the
  material, along the normal of each element. Unlike `fn` in a `Normal` frame it is right at corners
  and on coarse curves. It resolves to `fx fy fz`, so consumers need no change.
- Beam sections `RectangularBeam`, `IBeam`, `TBeam` and `PolygonBeam` (with holes), with their shape as an
  `outline`, and the overlay `BeamBars` for bars along a beam, placed by `Row`, `Around`, `Between` or `At`. `fespec.beams.beam_axes` gives the local axes.
- `ResolvedOverlay.section`: the section that an overlay names.
- `SmearedReinforcement.direction`: the bars as a global vector instead of an angle, for solids, and
  `SmearedReinforcement.axis`, the unit vector along the bars.
- The overlay `PlateBars`: a layer of evenly spaced bars near the top or bottom of a plate.
- `Taper`: the section of a domain varies between named sections, for beams, plates and discs whose
  formulation declares `tapers`.
- `EmbeddedBars` in beams and plates, for formulations that declare `bars_in_section`. Plates need an
  `averaging_width`.
- `section_at`, `strip_at` and `layers_at`: the outline and bars of a cut through a beam or plate.
- `Concrete.curve` and `Steel.curve`: a `ParabolaRectangle` or `StressStrain` curve for section analysis.
- `Formulation.section_optional_for`: material kinds that may go without a section although the
  formulation takes one, such as a plate whose material gives its yield moments.

### Changed

- A support in global directions also holds the `un ut1 ut2` of edges and faces that lie in those
  directions, for example the face normals of a solid with `Support.pinned`. Before, they stayed
  free unless the support named them in a frame.

### Fixed

- A support on a surface of a solid also holds the displacements of the edges on it, for example the
  midside nodes of `TET10`. Before, it held only the vertices and the faces, without a warning.

The JSON format moves from 0.6 to 0.12; older documents still read.

## [0.3.0] - 2026-12-23

The JSON format moves from 0.5 to 0.6; older documents still read.

### Added

- `EmbeddedBars` coupling: a group of reinforcement bars, one polyline each, that cross their host
  elements freely. The group shares a material, a `Bar` section, an optional bond strength per
  host domain, and ends that are free (default), anchored, or `Continued` into a kinematic
  coupling. `resolve` splits the bars into segments with their host elements and parametric
  coordinates (`ResolvedModel.embedded_bars`).
- `Bond` material (`fb`) and `BondPartialFactors`.
- `Bar(diameter, count)` for round bars, or `area` and `perimeter` per bar for other shapes, with
  `total_area` and `total_perimeter`.
- `ResolvedModel.kinematic_couplings`.
- Modelling notes on bar ends, skewed bars, symmetry lines and loaded edges
  (`docs/05-bar-ends.md`).

### Changed

- `ResolvedModel.couplings` can also hold a `ResolvedEmbeddedBars`; use `kinematic_couplings` or
  `embedded_bars` for one kind.
- `Bar.area` can be None, when a diameter is given; use `total_area`.
- Needs shapemesh 0.4 or later.

## [0.2.0] - 2026-12-22

The JSON format moves from 0.3 to 0.5; documents written by 0.1.0 still read.

### Added

- FESA moduli: `Concrete.Hc`, `Concrete.Gc`, `Concrete.Hgc` and `Steel.Hs`, with
  `Gc = 0.5 Ec` and `Hgc = 0.5 Hc` filled in by `Material.with_defaults()` and `resolve`.
  JSON format version 0.5.
- `MohrCoulomb` material (`c`, `phi` in radians, optional tension cut-off `ft`) for soil
  limit analysis; `phi = 0` gives Tresca. JSON format version 0.4.
- `Concrete.k`, the friction parameter of the modified Coulomb criterion, default 4.0.
- Partial factors on material strengths: `ConcretePartialFactors`, `SteelPartialFactors`,
  `MohrCoulombPartialFactors` (each with `.uniform(gamma)`), collected in a `PartialFactorSet`
  under `ModelSpec.factors`. An `Analysis` names its set with `factors=`.
  `ResolvedModel.for_analysis(name)` returns a view that shares every array and holds design
  materials (`f_d = f_k / gamma`) on the domains, overlays and `materials`;
  `fespec.design_materials(spec, name)` gives them without a resolved model. Consumers
  register factors for their own material kinds in `registries.partial_factors`.
- `ResolvedDomain.material_name` and `ResolvedOverlay.material_name`.

### Changed

- Short reprs for `ResolvedModel` and the classes that hold arrays: counts and names instead
  of whole arrays.

## [0.1.0] - 2026-12-18

_First release._

### Added

- Core types: errors, validation issues and `ValidationReport`, name rules, selectors
  (`Label`, `AnyOf`, `AllOf`, `Minus` and the plain string shorthand), `Dof`, `LoadComp`,
  `Carrier` and `Slots`, and the `Registry` and `Formulation` registry.
- Spec items and `ModelSpec`: materials, sections, domains, overlays, supports, loads, load
  cases, combinations and couplings, with `validate(spec)` collecting every problem in one
  report.
- JSON codec with a format version, and golden files that keep older documents readable.
- `resolve(spec, mesh)` returning a `ResolvedModel`: mesh tables, selectors, domains and
  overlays.
- DOF layout on mesh entities, frames (including `Normal` frames that point away from the
  domain) and supports.
- Loads on points, lines, line paths and areas, load cases and combinations, with
  per-measure load components on a formulation.
- Kinematic couplings with constraint rows.
- `ResolvedModel.select` and `integrate.load_vector` for a subset of loads.

[0.3.0]: https://github.com/MEMAndersen/fespec/releases/tag/v0.3.0
[0.2.0]: https://github.com/MEMAndersen/fespec/releases/tag/v0.2.0
[0.1.0]: https://github.com/MEMAndersen/fespec/releases/tag/v0.1.0
