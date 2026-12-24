# 17 Boundary conditions

[Index](../README.md) | Prev: [loads](16-loads.md) | Next: [couplings](18-couplings.md)

## Support

```python
Support(
    target=Label("left", 1),
    restrained=("ux", "uy"),       # components held at zero
    prescribed={},                 # component -> value (FESA settlement), optional
    frame=None,                    # node frame name, None = global
    skip_missing=False,            # True: ignore components a node does not carry
)
```

Presets are classmethods that return plain `Support` data with `skip_missing=True`, so one
preset fits plates, discs and solids: `Support.clamped(t)`, `Support.pinned(t)`,
`Support.symmetry(t, "x")` (restrains `ux ry rz`). The preset is `clamped`, not `Fixed`, and the
field is `restrained`, not `fixed`, because "fixed" reads as a clamped boundary (N22). `Support.normal(t, frame)` comes in S5.
Planned with local rotations: `Support.symmetry_in(t, frame)`, which restrains `un rt1 rt2` and
is the frame version of `symmetry` ([local rotations](impl/local-rotations.md)).

## Frames

`frames: dict[str, Frame]` on the spec. Supports, loads and formulations can name a frame.
Components `un ut1 ut2` (and conjugates `fn ft1 ft2`) require one.

| Frame kind | Data | Resolved to |
|---|---|---|
| `Basis(e1, e2=None)`, `Basis.from_angle(deg)` | right-handed basis, axes normalized, third by cross product; without `e2` it is 2D: `e2` is `e1` turned +90 deg about z | one `(3, 3)` matrix |
| `Normal(of=selector, flip=False, ref=None, outward_from=None)` | curve (in XY) or surface selector | `(n_nodes, 3, 3)`: per node normal + tangents |

- `Normal` on a surface: node normal is the area-weighted average of adjacent face normals
  within the selector. On a curve in a plane: in-plane normal. Tangent `t1` follows a
  reference direction (global x, or projected `ref` vector if given) for determinism.
- Direction: the normal points away from the domain elements that `of` bounds (triangles and
  quads for a curve, tets for a surface), not along the direction the geometry was drawn in, so
  a label made of curves drawn in opposite directions still gets one consistent normal.
  - Elements on both sides (an interface between domains, or a line inside one): error
    `frame.ambiguous` unless `outward_from="<domain>"` names the side to point away from;
    `frame.outward_from` if some of `of` does not touch that domain.
  - No adjacent domain element (e.g. a plate surface, or a curve off the mesh): the normal
    follows the element winding; warning `frame.no_host` when other parts of `of` do have one.
  - `flip` reverses the result.
- For a pressure use `Load.pressure`, which takes the normal of each element
  ([loads](16-loads.md#pressure)). This frame averages at the nodes.
- Kinks (corners, edges of a box) give a poor averaged normal. Validation warns
  (`frame.kink`) when an element normal differs by more than 30 deg from the averaged one; the
  user can split the selector. See [open-questions](41-open-questions.md).
- `ResolvedFrame(name, nodes, axes)`: rows of each `(3, 3)` are the `un ut1 ut2` directions;
  `nodes=None` for a constant `Basis`. A curve frame has `ut2 = +z`.
- Edge and face carriers have their own canonical orientation ([dofs](11-dofs.md#carriers)); a
  support with a frame fixes their `un ut1 ut2` directly, and a prescribed value takes the
  sign of the frame axis against the canonical one.
- Global components hold them as well, without a frame, where the edge or face axis lies in the
  held directions. `Support.pinned` on a surface holds every `un`; `ux` alone holds the `un` of faces
  normal to x, so `Support.symmetry(t, "x")` works too. An axis that also has a part in a free
  direction (`uz` alone on a sloping face) stays free: use a frame there.
- Covers skew supports, normal-only supports on curved boundaries, and
  supports in a local frame.

## Rules

- A support reaches every entity inside its target: corner nodes (vertices), edges (line
  elements of the target, or edges of its surface elements) and faces. For each carrier whose
  layout has the component anywhere, every target entity of that carrier must carry it, else
  `support.component_missing` (one issue per support and component, with node tags).
- Supporting `un` on entities whose layout is global `ux uy uz` is allowed: resolve returns a
  `Projection` per carrier (`entities`, `slots`, `(m, 3)` global DOFs, `(m, 3)` directions,
  values) and the consumer adds one constraint row per entity slot. On edges and faces the
  frame is averaged over the entity's vertices. If the layout itself has `un` (Q13), it is
  restrained directly. Planned: `rn rt1 rt2` on global `rx ry rz` in the same way
  ([local rotations](impl/local-rotations.md)).
- Resolved form: `ResolvedSupports(restrained, prescribed, prescribed_values, projections)`.
- Two supports on one node: union of restrained components; conflicting prescribed values error.
- Restrained and prescribed on the same component: error.

## Later

- Springs (`Spring(target, stiffness={"uz": k})`): FESA only.
- Support capacity for FELA (section force support): a support with bounded
  reactions. Model as a [coupling](18-couplings.md) to a point with a material.
