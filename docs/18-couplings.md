# 18 Couplings

[Index](../README.md) | Prev: [boundary-conditions](17-boundary-conditions.md) | Next: [analysis](19-analysis.md)

Couplings link parts of the model that are not plain shared-node continuity. Two domains that
share mesh nodes are already connected and need no coupling.

| kind | Data | Example |
|---|---|---|
| `kinematic` | `target` selector (curve or surface), `point` label, `components` | ReCoDeAn curve-to-point connection, column head, load introduction |
| `embedded_bars` | `lines` (one per bar), `hosts` with their bond, `material`, `section`, `start`, `end` | ReCoDeAn discrete bars crossing a disc |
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

## Embedded bars

`EmbeddedBars(lines, hosts, material, section, start="free", end="free")` is a group of equal
reinforcement bars that are not part of the mesh and cross their host elements freely.

```python
materials={"C30": Concrete(...), "B500": Steel(fy=500.0), "C30_bond": Bond(fb=3.0)},
sections={"t200": Thickness(t=0.2), "3d20": Bar(diameter=0.020, count=3),
          "2d10": Bar(diameter=0.010, count=2)},
couplings={
    "tie": EmbeddedBars(
        lines=[((0.05, 0.05), (4.0, 0.05))],
        hosts={"beam": "C30_bond"},
        material="B500",
        section="3d20",
        end=BarEnd.ANCHORED,  # a symmetry line
    ),
    "stirrups": EmbeddedBars(
        lines=[((x, 0.05), (x, 0.95)) for x in np.arange(0.1, 4.0, 0.15)],
        hosts={"beam": "C30_bond"},
        material="B500",
        section="2d10",
        start=BarEnd.ANCHORED,
        end=BarEnd.ANCHORED,
    ),
},
```

- `lines` holds one polyline per bar; everything else is shared by the group. A model with
  hundreds of bars then has one entry per kind of bar. Give a curved bar as enough short pieces.
- `hosts` maps each domain the bars lie in (dim 2 or 3) to the bond it offers them: the name of a
  [`Bond`](13-materials.md#bond) material, or None for a bond without limit. A part of a bar
  outside all of them is an error (`coupling.outside`).
- The bond stress acts on the bar surface, so along a segment of length `L` with a linear stress

  ```
  |sigma(end) - sigma(start)| * total_area <= fb * total_perimeter * L
  ```

  with the area and perimeter of the [section](14-sections.md). A section without a perimeter
  cannot have a bond strength (`section.perimeter`).
- `start` and `end` say what holds each bar at its first and last point:

  | End | Stress at the end | Where the end force goes |
  |---|---|---|
  | `BarEnd.FREE` (default) | zero, builds up through bond | nowhere |
  | `BarEnd.ANCHORED` | free | into the host at the tip |
  | `Continued("joint")` | free | to the point of the kinematic coupling `joint`, not into the host |

  Use anchored for a hook or loop, and where a bar goes on past a support or a symmetry line: the
  tip force on the edge nodes then goes into the reaction. An anchored end inside the model or on
  an unsupported edge presses on the concrete over about one element, so its effect depends on the
  mesh size; model an end plate as a coupling instead.

  Use continued where the bar goes on into a connection. The bar force `sigma * total_area` acts
  on the coupling point with the lever arm `x_tip - x_point`, next to what the host edge gives. The
  tip need not lie on the coupled edge. The coupling must carry every translation the bars pull in
  (`coupling.continued`).

  A free end on an edge that a support or coupling holds along the bar is usually a mistake and
  gives the warning `coupling.free_end`. Local-frame supports are not looked at.

fespec stores and validates these and finds the segments. The solver writes the constraints and
owns any bar unknowns.

Resolved: `ResolvedEmbeddedBars` (`model.embedded_bars`) has one item per group, with
its bars split into segments that each lie in one host element. The segments of a bar follow each
other, in order along it and without gaps:

```
offsets (n_bars + 1,)    # bar b has the segments offsets[b]:offsets[b + 1]
bars (s,)                # bar of each segment, a position in lines
points (s, 2, 3), lengths (s,), pieces (s,)
stations (s, 2)          # distance along the bar at the segment start and end
bonds[host domain]: Bond or None
bond_strengths (s,)      # fb of the host per segment, infinite without a limit
blocks[host domain][element type]: BarHosts
    segments (n,)        # segment of each (segment, host) pair
    elements             # ElementTable of the host elements, same order
    xi (n, 2, dim)       # parametric coordinates of the segment ends in the host
    primary (n,)         # True on one host per segment
```

A segment along an element edge or face touches several host elements and has one row for each.
`hosts.subset(hosts.primary)` puts every segment in exactly one. Which one does not matter when
the hosts share their DOFs on that edge; between two domains `bond_strengths` takes the lower
strength. Hosts count as straight-sided, as in
`shapemesh.segment_polylines`, which finds the segments. They are not saved: `resolve` computes
them from the mesh and the spec.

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
