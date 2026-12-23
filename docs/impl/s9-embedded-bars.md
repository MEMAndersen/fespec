# S9 Embedded bars

[Plan](README.md) | Prev: [S8](s8-couplings.md) | Next: [later](s8-later.md)

Built (format 0.6). [Couplings](../18-couplings.md#embedded-bars) describes the result; the plan
below is kept as reviewed. What changed when building it:

- Bond is a material kind, `Bond(fb)`, not a registry of its own. It reuses names, JSON and
  partial factors. It is given per host: `hosts={"beam": "C30_bond"}`.
- The coupling is `EmbeddedBars`, a group of bars with one polyline each in `lines`.
- Bar ends are `start` and `end`, each free (default), anchored, or `Continued` into a kinematic
  coupling; no anchorage registry.
- Parts outside every host are always an error. The option to accept them waits for a case that
  needs it.
- `Bar` takes a diameter and count, or an area and perimeter; the bond limit needs both.
- Segments are compared with ReCoDeAn's in the analysis code that uses them, together with the results.

Reinforcement bars that cross host elements and
domains freely, as ReCoDeAn `TriEmbeddedBar` does.

## Spec

- `EmbeddedBar` coupling kind: the bar, the host domains it may lie in, a bond
  model and an anchorage per bar end.
- The bar is a polyline of points. A curved bar is discretised into a polyline by the user;
  no 1D bar mesh and no bar domain, so no gap or overlap questions for bars.
- `bond`: name of a registered bond model with parameters, like materials. fespec validates
  the reference and stores the parameters; the solver interprets them.
- `anchorage`: per end, e.g. `start="anchored", end="free"`, or a registered anchorage kind.
- `hosts` may name several domains; the bar may cross from one to the next.

## Resolve

- Split each bar into segments, each inside exactly one host element of one host domain.
- Per segment: end points, host element type and row (an `ElementTable` on the shared mesh
  table), and the parametric coordinates of both ends in the host element.
- Errors with tags: bar parts outside every host, bar along a host element boundary where the
  host is ambiguous (pick one deterministically, or report), bar ends not resolvable.
- A resolved model is never saved, so the segments are not saved either: they are computed
  again from the mesh and the spec, like everything else resolve produces. No new file format.

## Segmentation in shapemesh

A pure mesh function, e.g. `segment_path(mesh, points, host_rows) -> Segments`:

- Locate points in elements and find where the path crosses element edges and faces.
- Triangles and tetrahedra: barycentric coordinates, exact for straight-sided elements.
- Quads and hexahedra: Newton inversion of the element map; the same path works for any element
  with a mapping, so it can be general.
- Curved (isoparametric) hosts: Newton inversion too; crossings of curved edges are a later
  refinement.

## Decided (S8 review)

- Name `EmbeddedBar`.
- Bond and anchorage are registered kinds with parameters, like materials.
- A segment on a host element boundary (edge or face) keeps every host it touches, flagged as
  shared; the consumer picks its own rule (one host, or all). In 3D an edge can touch many
  tets, so hosts per segment are a variable-length list (offsets plus host rows).
- Bar parts outside every host are an error by default; an option accepts them as segments
  with no host.
- Hosts may have different formulations: the listed host domains decide; each segment reports
  its host domain and the solver decides what it supports.

- Bond DOFs: fespec gives segments plus bond and anchorage data; the solver owns any bar
  unknowns (slip or bar stresses), as ReCoDeAn does with `BarStressTensor`. A fespec carrier
  for segment points can come later if two solvers need the same.

## Implementation plan

Two PRs, shapemesh first.

**A. shapemesh: point location and polyline segmentation** (pure numpy, no gmsh, no file
format change; a minor release so fespec can depend on it).

1. Element geometry per type: reference cell, shape functions and their derivatives for
   TRI3/6, QUAD4/8/9, TET4/10, HEX8/20/27.
2. `ElementLocator(mesh, element_type, rows=None)`: a bounding-box bucket grid built once;
   `locate(points, tol)` returns every element containing each point (several on a shared
   edge or face) and the parametric coordinates. Simplices use barycentric coordinates;
   quads and hexes a few Newton steps.
3. `segment_polyline(locators, points, tol)`: for each straight piece, find the line
   parameters where it leaves the current element (barycentric zero crossings for simplices,
   Newton on edges/faces otherwise), sort them, and emit segments with start/end points,
   parametric ends, and a variable-length host list (offsets plus element type and row), a
   shared flag and an outside flag.
4. Tests: segment lengths sum to the polyline length, parametric ends map back to the points,
   bars on element edges get both hosts, parts outside get no host.

**B. fespec S9** (after S8 merges and the shapemesh release).

1. Spec: `EmbeddedBar(points, hosts, material, section, bond, anchorage, outside="error")`;
   registries `bonds` and `anchorages` with minimal built-ins (e.g. perfect bond, free and
   anchored ends); JSON format 0.4 with a golden file.
2. Spec rules: hosts exist and have dim 2 or 3, bond and anchorage kinds registered, at least
   two distinct points.
3. Resolve: one locator per host element type limited to the host domains' rows; segments
   with host domain per host entry; `coupling.outside` error with coordinates unless allowed.
4. Tests: R4 against ReCoDeAn's segment table, a bar crossing two host domains, a bar on an
   element edge, a bar leaving the host.

## Tests

R4 (R3 plus discrete bars, FESA) and the R6 bars, compared against ReCoDeAn segment tables.
