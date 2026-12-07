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

## Frames

`frames: dict[str, Frame]` on the spec. Supports, loads and formulations can name a frame.
Components `un ut1 ut2` (and conjugates `fn ft1 ft2`) require one.

| Frame kind | Data | Resolved to |
|---|---|---|
| `Basis(e1, e2=None)`, `Basis.from_angle(deg)` | right-handed basis, axes normalized, third by cross product; without `e2` it is 2D: `e2` is `e1` turned +90 deg about z | one `(3, 3)` matrix |
| `Normal(of=selector, flip=False)` | curve or surface selector | `(n_nodes, 3, 3)`: per node normal + tangents |

- `Normal` on a surface: node normal is the area-weighted average of adjacent face normals
  within the selector. On a curve in a plane: in-plane normal. Tangent `t1` follows a
  reference direction (global x, or projected `ref` vector if given) for determinism.
- Kinks (corners, edges of a box) give a poor averaged normal. Validation warns above an angle
  tolerance; the user can split the selector. See [open-questions](41-open-questions.md).
- Edge and face carriers have their own canonical orientation ([dofs](11-dofs.md#carriers)); a
  support with a frame fixes their `un ut1 ut2` directly, and a prescribed value takes the
  sign of the frame axis against the canonical one.
- Covers skew supports, normal-only supports on curved boundaries, and ReCoDeAn
  `UN`, `UXL UYL RZL`.

## Rules

- Components must exist in the node's DOF layout ([dofs](11-dofs.md)), after applying the frame.
- Supporting `un` on a node whose layout is global `ux uy uz` is allowed: the consumer applies it
  as a constraint row (normal projection), not by deleting a DOF.
- Two supports on one node: union of restrained components; conflicting prescribed values error.
- Fixed and prescribed on the same component: error.

## Later

- Springs (`Spring(target, stiffness={"uz": k})`): FESA only.
- Support capacity for FELA (ReCoDeAn `SectionForceSupport`): a support with bounded
  reactions. Model as a [coupling](18-couplings.md) to a reference node with a material.
