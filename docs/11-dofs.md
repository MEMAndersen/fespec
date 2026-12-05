# 11 DOFs and kinematics

[Index](../README.md) | Prev: [mesh-link](10-mesh-link.md) | Next: [formulations](12-formulations.md)

The core must not hard-wire `(w, theta_x, theta_y)` like plato does. Instead a small,
fixed vocabulary of **global DOF components**, and each formulation declares which it uses.

## Vocabulary

| Component | Meaning | Conjugate load |
|---|---|---|
| `ux uy uz` | translations | `fx fy fz` |
| `rx ry rz` | rotations about global axes | `mx my mz` |

Extra components (e.g. pore pressure, warping, generalized plate DOFs) are registered by
name with a conjugate load name. The core treats them as opaque strings.

## Per-node layout

- A node's DOF set is the union of components of all formulations whose elements touch it,
  plus components introduced by couplings (e.g. a reference node).
- Order within a node follows vocabulary order, so layouts are deterministic.
- Output: `node_dof_offsets (n_nodes+1,)` and `dof_components (n_dofs,)` (CSR style), plus a
  helper `dof(node_row, "uz") -> int`.

## Examples

| Model | Components |
|---|---|
| Disc in XY | `ux uy` |
| Kirchhoff plate in XY | `uz rx ry` (plato: `w theta_x theta_y`, mapping and sign convention documented in the formulation) |
| Solid | `ux uy uz` |
| Shell | `ux uy uz rx ry rz` (drilling `rz` optional per formulation) |
| Truss bar | `ux uy uz` |

## Notes

- Stress-based FELA codes may have no nodal displacement unknowns at all. Then DOFs are the
  rows of the equilibrium equations, which is the same thing (ReCoDeAn row DOFs). The layout
  is still useful.
- Local DOF systems (skew supports, ReCoDeAn `UXL UYL RZL`) are handled by a node frame,
  see [boundary-conditions](17-boundary-conditions.md), not by new components.
