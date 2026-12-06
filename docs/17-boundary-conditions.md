# 17 Boundary conditions

[Index](../README.md) | Prev: [loads](16-loads.md) | Next: [couplings](18-couplings.md)

## Support

```python
Support(
    target=Label("left", 1),
    fixed=("ux", "uy"),            # components set to zero
    prescribed={},                 # component -> value (FESA settlement), optional
    frame=None,                    # node frame name, None = global
)
```

Presets as helpers only: `Fixed(target)`, `Pinned(target)`, `RollerX(target)`,
`Symmetry(target, "x")`, `NormalSupport(target)` (fixes `un` in a `Normal` frame).
They expand to plain `Support` data; no special types in JSON.

## Frames

`frames: dict[str, Frame]` on the spec. Supports, loads and formulations can name a frame.
Components `un ut1 ut2` (and conjugates `fn ft1 ft2`) require one.

| Frame kind | Data | Resolved to |
|---|---|---|
| `Fixed(e1, e2)` | orthonormal basis, third by cross product | one `(3, 3)` matrix |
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
- Two supports on one node: union of fixed components; conflicting prescribed values error.
- Fixed and prescribed on the same component: error.

## Later

- Springs (`Spring(target, stiffness={"uz": k})`): FESA only.
- Support capacity for FELA (ReCoDeAn `SectionForceSupport`): a support with bounded
  reactions. Model as a [coupling](18-couplings.md) to a reference node with a material.
