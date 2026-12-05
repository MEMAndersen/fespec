# 17 Boundary conditions

[Index](../README.md) | Prev: [loads](16-loads.md) | Next: [couplings](18-couplings.md)

## Support

```python
Support(
    target=Group("left", 1),
    fixed=("ux", "uy"),            # components set to zero
    prescribed={},                 # component -> value (FESA settlement), optional
    frame=None,                    # node frame name, None = global
)
```

Presets as helpers only: `Fixed()`, `Pinned()`, `RollerX()`, `Symmetry(normal="x")`.
They expand to plain `Support` data; no special types in JSON.

## Frames

`frames: dict[str, Frame]` on the spec. A frame is an orthonormal basis (`e1, e2`, third by
cross product). Supports and loads can name a frame. Covers skew supports and ReCoDeAn local
`UXL UYL RZL`.

## Rules

- Components must exist in the node's DOF layout ([dofs](11-dofs.md)).
- Two supports on one node: union of fixed components; conflicting prescribed values error.
- Fixed and prescribed on the same component: error.

## Later

- Springs (`Spring(target, stiffness={"uz": k})`): FESA only.
- Support capacity for FELA (ReCoDeAn `SectionForceSupport`): a support with bounded
  reactions. Model as a [coupling](18-couplings.md) to a reference node with a material.
