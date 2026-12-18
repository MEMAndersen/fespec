# 18 Couplings

[Index](../README.md) | Prev: [boundary-conditions](17-boundary-conditions.md) | Next: [analysis](19-analysis.md)

Couplings link parts of the model that are not plain shared-node continuity. Two domains that
share mesh nodes are already connected and need no coupling.

| kind | Data | Example |
|---|---|---|
| `kinematic` | `target` selector (curve or surface), `point` label, `components` | ReCoDeAn curve-to-point connection, column head, load introduction |
| `embedded_bar` | bar path or domain, `hosts`, bond, anchorage (S9, planned) | ReCoDeAn discrete bars crossing a disc |
| `distributing` | like `kinematic`, spreads point forces without stiffening (later) | Nastran RBE3 |
| `tie` | `source`, `target`, components | shell-to-solid, mesh tying, the fix for `interface.trace_mismatch` (later) |
| `interface` | `target` line/surface, material | joints, sliding planes (later) |

## Kinematic coupling

`KinematicCoupling(target, point, components)` ties the nodes of a curve or surface rigidly to
one point (rigid-body motion; the Abaqus term). The point node gets `components` (global, e.g.
`ux uy rz`) in the DOF layout, and their conjugate load components are accepted at it.
Supports and loads then target the point label like any point; a local frame goes on those
supports and loads, not on the coupling. `target` must be a selector because a plain label
cannot say whether the curve or the surface is meant.

Resolved (S8): `ResolvedKinematicCoupling(point, nodes, offsets, components)`; `nodes` are the
target nodes without the point node and `offsets` is `(n, 3)`, `x_node - x_point`.

Constraint rows: `fespec.constraints.kinematic_constraints(model)` returns sparse rows
`C @ u = 0` (COO: `rows, cols, values`, plus the coupling of each row), linearised for small
rotations:

```
u(node) = u(point) + theta(point) x r      for listed translations the node carries
c(node) = c(point)                         for any other listed component the node carries
```

Rotation terms enter only for rotations in `components`. A disc target node carries no `rz`,
so `(ux, uy, rz)` gives two rows per node with the lever arm in the `ux`/`uy` rows. Like
`fespec.integrate` it assumes a Lagrange layout (midside node DOFs on their edge).

## Embedded bars (S9, planned)

Non-conforming: the bar is not part of the host mesh and may cross elements and domains. See
[S9](impl/s9-embedded-bars.md). Two levels:

- Spec `EmbeddedBar`: the bar (a polyline), the host domains it may lie in, a bond
  model and an anchorage per bar end. fespec stores and validates these; it does not
  interpret bond laws.
- Resolved: the bar split into segments, each inside one host element, with the host
  element type and row and the parametric coordinates of the segment ends in that host. A
  segment on a host element boundary keeps every host it touches, flagged as shared.

A bar meshed into its host (shapemesh fragments a labelled line into the surface) is
conforming and needs no coupling: it is a 1D domain sharing vertex and edge slots with the host
([dofs](11-dofs.md#carriers)).

## Tie and trace mismatch (planned)

Two domains with incompatible [traces](12-formulations.md#traces-planned) on a shared edge or
face are an error (`interface.trace_mismatch`) unless a `tie` covers the interface. The tie
gives the consumer the interface: the entities, both adjacent elements per entity, and both
formulations. The consumer adds interface traction variables tested against both sides' traces.
The tie's exact fields are settled when it is staged ([Q16](41-open-questions.md)).

## Registry

Couplings are registered kinds (`registries.couplings`). fespec resolves its own kinds; a
consumer kind passes through with a `coupling.unresolved` warning.

## Material on a coupling

Couplings that carry force (connection capacity, interface) name a material like domains do.
